"""Many tests replayed through the circuit model at once (v0.15.1), for the fit.

A fit replays its tests thousands of times. Sample by sample in Python (``CircuitModel.simulate_loop``) that
took 14 minutes for three temperatures. Every state of the model is a linear recurrence,

    x[k] = e[k] x[k-1] + g[k],

so a whole batch of tests is solved by one compiled call (a unit bidiagonal system), with e = 0 where a test
starts. One thing couples the samples: the cell's own warming inside (v0.6.19) depends on the voltage before
it. It is found by repeating the replay with the warming from the last one until it stops changing (TOL_K).

This is the same model on the same samples: the voltages agree with the loop's to well under a microvolt
(tests/test_replay.py). Nothing is thinned or approximated.
"""

from __future__ import annotations

import numpy as np
from scipy.linalg.blas import dtbsv

from ..ecm import BY_T_COLUMNS, ECM, EXCESS_SOFT_A, FULL_SOC, R_GAS, F

T_REF = 298.15
# The warming inside has settled. Close to rounding, on purpose: the fit finds its slopes from steps as small as
# 1e-8, and what is left here depends on the replay before. At 1e-9 K it hid the slope of the 280 Ah LFP's
# hysteresis rate, and the fit stayed where it started.
TOL_K = 1e-12
MAX_REPEATS = 60


def recur(e: np.ndarray, g: np.ndarray) -> np.ndarray:
    """x[k] = e[k] x[k-1] + g[k]; e[0] is not used."""
    a = np.empty((2, g.size), order="F")
    a[1, :-1] = -e[1:]
    return dtbsv(1, a, g, lower=1, diag=1)


class Batch:
    """Traces end to end, with what does not change from one replay to the next."""

    def __init__(self, traces: list, h0: float | None = None):
        sizes = [tr.t.size for tr in traces]
        self.starts = np.concatenate([[0], np.cumsum(sizes)[:-1]]).astype(int)
        self.n = int(sum(sizes))

        def col(name):
            return np.concatenate([np.asarray(getattr(tr, name), float) for tr in traces])

        self.t, self.Im, self.soc, self.T = col("t"), col("current"), col("soc"), col("T_K")
        self.In, self.V = col("now"), col("V")
        self.dt = np.diff(self.t, prepend=self.t[0])
        self.dt[self.starts] = np.inf  # e = exp(-dt/tau) = 0: nothing carries over from the trace before
        self.steady = np.array([bool(tr.steady_start) for tr in traces])
        self.soc_pos = np.maximum(self.soc, 0.0)
        self.out_m, self.out_n = self.Im > 0, self.In > 0
        # The last direction (held at rest), and the hysteresis state at each start.
        s0 = self.soc[self.starts]
        self.h0 = np.where(s0 >= FULL_SOC, 1.0, 0.0) if h0 is None else np.full(len(traces), float(h0))
        move = self.Im != 0
        move[self.starts] = True
        last = np.maximum.accumulate(np.where(move, np.arange(self.n), 0))
        d = np.where(self.Im < 0, 1.0, 0.0)
        d[self.starts] = self.h0
        self.sign = d[last]
        self.charging = np.where(self.Im < 0, 1.0, 0.0)
        # The next sample's step, for the warming inside: 0 into a new trace.
        self._dT = np.zeros(self.n)
        self._curves: tuple = ()

    def ocv(self, ecm: ECM, T: np.ndarray) -> np.ndarray:
        """ECM.ocv at each sample; the curves at each state of charge are kept while they don't change."""
        key = (ecm.ocv_by_T, ecm.ocv_soc, ecm.ocv_V)
        if not self._curves or any(a is not b and a != b for a, b in zip(self._curves[0], key)):
            if ecm.ocv_by_T:
                C = np.array([curve(s, v, self.soc) for s, v in ecm._ocv_curves])
            else:
                C = curve(ecm.ocv_soc, ecm.ocv_V, self.soc)[None]
            self._curves = (key, C)
        C = self._curves[1]
        if len(C) == 1:
            return C[0]
        Ts = np.array(ecm._ocv_T)
        k = np.clip(np.searchsorted(Ts, T, side="right") - 1, 0, Ts.size - 2)
        u = np.clip((T - Ts[k]) / (Ts[k + 1] - Ts[k]), 0.0, 1.0)
        i = np.arange(self.n)
        a = C[k, i]
        return a + (C[k + 1, i] - a) * u


def curve(s, v, soc: np.ndarray) -> np.ndarray:
    """packtherm.ecm.curve_value at each state of charge."""
    s, v = np.asarray(s, float), np.asarray(v, float)
    out = np.interp(soc, s, v)
    hi, lo = soc > s[-1], soc < s[0]
    if hi.any():
        k = min(s.size - 1, max(1, round(0.05 / (s[-1] - s[-2]))))
        out[hi] = v[-1] + (v[-1] - v[-1 - k]) / (s[-1] - s[-1 - k]) * (soc[hi] - s[-1])
    if lo.any():
        k = min(s.size - 1, max(1, round(0.05 / (s[1] - s[0]))))
        out[lo] = v[0] + (v[k] - v[0]) / (s[k] - s[0]) * (soc[lo] - s[0])
    return out


class _At:
    """The ECM's values at many temperatures: as its own methods, one temperature at a time, give them."""

    def __init__(self, ecm: ECM, T: np.ndarray):
        self.ecm, self.T, self.x = ecm, T, 1.0 / T
        self._arr: dict[float, np.ndarray] = {}
        if ecm.by_T:
            xs = np.array(ecm._x)
            self.xs = xs
            self.cold, self.warm = self.x >= xs[-1], self.x <= xs[0]
            self.any_out = bool(self.cold.any() or self.warm.any())
            self.k = np.clip(np.searchsorted(xs, self.x, side="right") - 1, 0, xs.size - 2)
            self.u = np.clip((self.x - xs[self.k]) / (xs[self.k + 1] - xs[self.k]), 0.0, 1.0)

    def _row(self, col: str, Ea: float | None = None, sign: float = 1.0):
        ys = np.array(self.ecm._cols[BY_T_COLUMNS.index(col)])
        if (ys == ys[0]).all() and (Ea is None or not Ea or ys[0] <= 0 or not self.any_out):
            return float(ys[0])
        both = (ys[:-1] > 0) & (ys[1:] > 0)
        a = ys[self.k]
        if both.all():
            ly = np.log(ys)
            la = ly[self.k]
            z = la + (ly[self.k + 1] - la) * self.u
            if Ea and self.any_out:
                z = z + sign * Ea / R_GAS * (
                    np.where(self.cold, self.x - self.xs[-1], 0.0) + np.where(self.warm, self.x - self.xs[0], 0.0)
                )
            return np.exp(z)
        with np.errstate(divide="ignore", invalid="ignore"):
            out = np.where(both[self.k], a * (ys[self.k + 1] / a) ** self.u, a + (ys[self.k + 1] - a) * self.u)
        for side, j in ((self.warm, 0), (self.cold, -1)):
            if side.any():
                y = ys[j]
                out[side] = y if Ea is None or y <= 0 else y * np.exp(sign * Ea / R_GAS * (self.x[side] - self.xs[j]))
        return out

    def arr(self, Ea: float):
        if not Ea:
            return 1.0
        if Ea not in self._arr:
            self._arr[Ea] = np.exp(Ea / R_GAS * (self.x - 1.0 / T_REF))
        return self._arr[Ea]

    def tau(self, name: str):
        return self._row(name) if self.ecm.by_T else getattr(self.ecm, name)

    def R0(self):
        e = self.ecm
        return self._row("R0", e.Ea_R0) if e.by_T else e.R0_25C * self.arr(e.Ea_R0)

    def I0(self):
        e = self.ecm
        return self._row("I0", e.Ea_I0, -1.0) if e.by_T else e.I0_25C * self.arr(-e.Ea_I0)

    def A(self):
        return (self._row("gamma") if self.ecm.by_T else self.ecm.gamma) * 2.0 * R_GAS * self.T / F

    def slow(self, name: str, R25: float, Ea_own: float | None):
        """Rm, Rd or Rk: their own law, the slow branch's, or the charge-transfer kinetics'."""
        e = self.ecm
        Ea = Ea_own if Ea_own is not None else e.Ea_Rd
        if e.by_T:
            return self._row(name, Ea if Ea is not None else e.Ea_I0)
        if R25 == 0.0:
            return 0.0
        if Ea is not None:
            return R25 * self.arr(Ea)
        return R25 * (self.A() / (2.0 * self.I0())) / e.R_ct_small_signal(T_REF)

    def soc_factor(self, soc_pos):
        e = self.ecm
        a, b = (self._row("soc_a", e.Ea_soc), self._row("soc_b")) if e.by_T else (e.soc_a * self.arr(e.Ea_soc), e.soc_b)
        return 1.0 + a * np.exp(-soc_pos / b)

    def hyst(self, i: int):
        rows = sorted(self.ecm.hyst)
        if len(rows[0]) <= i:
            return 0.0
        return rows[0][i] if len(rows) == 1 else np.interp(self.T, [r[0] for r in rows], [r[i] for r in rows])


def _once(ecm: ECM, b: Batch, dT: np.ndarray | None) -> tuple[np.ndarray, np.ndarray]:
    """The voltage and the open-circuit voltage at each sample, with the inside dT above the logged surface."""
    T = b.T if dT is None else b.T + dT
    at = _At(ecm, T)
    st = b.starts
    F_soc = at.soc_factor(b.soc_pos)
    fm = np.where(b.out_m, F_soc, 1.0)
    fn = np.where(b.out_n, F_soc, 1.0)
    A, I0 = at.A(), at.I0()
    ss = fm * A * np.arcsinh(b.Im / (2.0 * I0))
    In0 = b.In[st]
    at_start = np.where(
        b.steady, fn[st] * np.broadcast_to(A, b.n)[st] * np.arcsinh(In0 / (2.0 * np.broadcast_to(I0, b.n)[st])), 0.0
    )

    def branch(tau, target, x0):
        e = np.exp(-b.dt / tau)
        g = target * (1.0 - e)
        g[st] = x0
        return recur(e, g)

    ocv = b.ocv(ecm, T)
    V = ocv - b.In * fn * at.R0() - branch(at.tau("tau_ct"), ss, at_start)
    fmI = fm * b.Im
    fnI0 = np.where(b.steady, fn[st] * In0, 0.0)
    minutes = ecm.Rk_25C > 0 or (bool(ecm.by_T) and any(r[11] > 0 for r in ecm.by_T))
    for name, tau, R25, Ea in (
        ("Rm", "tau_m", ecm.Rm_25C, ecm.Ea_Rm),
        ("Rd", "tau_d", ecm.Rd_25C, None),
        ("Rk", "tau_k", ecm.Rk_25C, ecm.Ea_Rk),
    ):
        if name == "Rk" and not minutes:
            continue
        R = at.slow(name, R25, Ea)
        if np.ndim(R) == 0 and R == 0.0:
            continue
        V -= branch(at.tau(tau), fmI * R, fnI0 * np.broadcast_to(R, b.n)[st])
    if ecm.excess:
        e = np.exp(-b.dt / ecm.tau_x)
        g = b.Im * (1.0 - e)
        g[st] = np.where(b.steady, In0, 0.0)
        i_f = recur(e, g)
        z = np.clip((b.soc - ecm.soc_x) / ecm.w_x, -50.0, 50.0)
        Rx = ecm.Rx_cold * np.exp(ecm.Ea_x / R_GAS * (at.x - 1.0 / ecm.T_x)) / (1.0 + np.exp(z))
        V -= np.copysign(Rx * EXCESS_SOFT_A * np.logaddexp(0.0, (np.abs(i_f) - ecm.I_x) / EXCESS_SOFT_A), i_f)
    if ecm.hyst:
        dt = b.dt.copy()
        dt[st] = 0.0
        e = np.exp(-at.hyst(2) * np.abs(b.Im) * dt / 3600.0)
        g = b.charging * (1.0 - e)
        e[st], g[st] = 0.0, b.h0
        share = at.hyst(3)
        V += at.hyst(1) * ((1.0 - share) * recur(e, g) + share * b.sign)
    return V, ocv


def replay(ecm: ECM, b: Batch) -> tuple[np.ndarray, np.ndarray]:
    """Each sample's voltage, and the traces whose warming inside did not settle (the caller runs the loop on those)."""
    Rth, tau_i = ecm.Rth_int, ecm.tau_int
    if not (Rth > 0 and tau_i > 0):
        return _once(ecm, b, None)[0], np.zeros(0, int)
    a = np.exp(-b.dt / tau_i)  # 0 into each start, where the inside is at the surface's temperature
    dT = b._dT
    with np.errstate(over="ignore", invalid="ignore"):
        for _ in range(MAX_REPEATS):
            V, ocv = _once(ecm, b, dT)
            q = np.maximum(b.In * (ocv - V), 0.0)
            g = np.empty(b.n)
            g[1:] = Rth * q[:-1] * (1.0 - a[1:])
            g[b.starts] = 0.0
            new = recur(a, g)
            moving = ~(np.maximum.reduceat(np.abs(new - dT), b.starts) < TOL_K)  # not a number: still moving
            dT = new
            if not moving.any():
                b._dT = dT  # where the next replay, at nearby values, starts from
                return V, np.zeros(0, int)
    b._dT = np.zeros(b.n)
    return V, np.flatnonzero(moving)
