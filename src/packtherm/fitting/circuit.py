"""Fitting PackTherm's circuit model (``packtherm.ecm.ECM``) to test data at one temperature.

The model: the open-circuit voltage, an instant resistance R0, a charge-transfer
branch (exchange current I0, shape gamma, time constant tau_ct), a slow
diffusion branch (Rd, tau_d), and a rise of all of them near empty
(1 + soc_a exp(-SOC/soc_b)). See ``packtherm.ecm``.

What fits what:

- the slow test: the open-circuit voltage and the capacity (``ocv``);
- the pulses: R0, I0, gamma and tau_ct, from how the voltage jumps and settles
  through each pulse and the rest after it; the near-empty rise from the
  pulses at low charge;
- a test with long steps and rests (optional): Rd and tau_d, from the slow
  recovery in the rests.

The fit is through time: each pulse window and the slow test are replayed
through the same model PackTherm runs, and the parameters fit the voltage
there, not one point per pulse. The temperature behaviour is not fitted (one
temperature): it is the library NCR18650PF's, labelled as such, until v0.6.2.

A model is a ``CellModel``: parameters with bounds, a simulator, and a way to
build what PackTherm runs. A generic circuit model can be another.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from itertools import pairwise

import numpy as np
from scipy.optimize import least_squares

from ..ecm import ECM, EXCESS_SEEN_V, FULL_SOC
from ..testdata import TestRecord
from .ocv import OCVCurve, hysteresis_mV, ocv_from_slow_test
from .replay import Batch, replay
from .soc import start_soc_from_end, track_soc

T_REF = 298.15
# The temperature behaviour used until v0.6.2 fits it: the library NCR18650PF's.
DEFAULT_TEMPERATURE_LAWS = {"Ea_R0": 0.0, "Ea_I0": 45.2e3, "Ea_Rm": 26.8e3, "Ea_Rd": 26.8e3, "Ea_soc": 20.7e3}
MID_SOC = (0.2, 0.95)  # the kinetics fit on these pulses; the near-empty rise then on all
PRE_S, POST_S = 5.0, 40.0  # each pulse window: this long before, and after the pulse
ROUNDS = 3
MIN_STEP_S = 5 * 60  # a steady step this long has settled by its end
SETTLED_REST_S = 10 * 60  # a rest this long leaves the cell settled enough to replay a pulse from
# With no pulse test (v0.6.6), the kinetics are fitted on the long tests' sudden changes in current
# (STEP_C or more, in C, from one sample to the next: a start of load after a rest, or a step within a
# drive cycle), each from PRE_S before it to LOAD_S after.
STEP_C = 0.5
LOAD_S = 60.0
MIN_PULSES = 5


@dataclass(frozen=True)
class Param:
    name: str
    unit: str
    lo: float
    hi: float
    start: float
    what: str  # in words, for the cell file and report
    scale: float = 1.0  # fitted in these units (an energy in kJ/mol), so finite differences are a sensible size


class CellModel:
    """The interface a fitted model gives: its parameters, a simulator, and what PackTherm runs."""

    form: str = ""
    params: tuple[Param, ...] = ()

    def ecm(self, values: dict[str, float], ocv: OCVCurve) -> ECM:  # pragma: no cover - interface
        raise NotImplementedError

    def simulate(
        self, ecm: ECM, t, current, soc, T_K, current_now=None, steady_start=False
    ) -> np.ndarray:  # pragma: no cover
        raise NotImplementedError


class CircuitModel(CellModel):
    """PackTherm's circuit model, as ``packtherm.ecm.ECM`` runs it.

    internal: (Rth_int, tau_int) from the cell's size and conductivity (v0.6.19), given to every ECM
    it makes, so each test is replayed at the volume-average temperature, as studies run it.
    """

    form = "packtherm-circuit-1"

    def __init__(self, internal: tuple[float, float] | None = None, minutes: bool = False):
        self.internal = internal
        self.minutes = minutes
        if minutes:
            # v0.6.19.1: a third branch for minutes, between the middle (to 120 s) and the slow branch,
            # which then starts at 1000 s: three timescales, three branches, none overlapping.
            self.params = tuple(
                replace(p, lo=MINUTES_TAU[1]) if p.name == "tau_d" else p for p in type(self).params
            ) + (
                Param("Rk_25C", "Ohm", 1e-4, 0.5, 0.02, "resistance of the minutes branch"),
                Param("tau_k", "s", MINUTES_TAU[0], MINUTES_TAU[1], 300.0, "time constant of the minutes branch"),
            )
            self.temperature_params = type(self).temperature_params + (
                Param(
                    "Ea_Rk", "J/mol", -20e3, 150e3, 27e3, "how the minutes branch's resistance grows in the cold", 1e3
                ),
            )
        # The excess branch's values (v0.6.19: fitted between rounds, so the other branches are fitted with it).
        self.excess_values: dict[str, float] = {}

    params = (
        Param("R0_25C", "Ohm", 1e-4, 0.5, 0.03, "instant (ohmic) resistance"),
        Param("I0_25C", "A", 0.05, 500.0, 5.0, "exchange current of the charge-transfer branch"),
        Param("gamma", "-", 0.1, 30.0, 2.0, "shape of the charge-transfer branch (multiplies 2RT/F)"),
        Param("tau_ct", "s", 0.1, 10.0, 2.0, "time constant of the charge-transfer branch (seconds)"),
        Param("Rm_25C", "Ohm", 1e-5, 0.5, 0.01, "resistance of the middle branch"),
        # Up to the slow branch's floor (v0.6.5; was 300 s): above it the two overlap, and on the LG HG2 at 10
        # and 0 degC the middle branch took the slow branch's place (235-300 s, with no slow branch left).
        Param("tau_m", "s", 5.0, 120.0, 30.0, "time constant of the middle branch (tens of seconds)"),
        Param("Rd_25C", "Ohm", 1e-4, 0.5, 0.02, "resistance of the slow (diffusion) branch"),
        Param("tau_d", "s", 120.0, 10000.0, 600.0, "time constant of the slow branch (minutes)"),
        Param("soc_a", "-", 0.0, 50.0, 1.0, "size of the rise near empty"),
        Param("soc_b", "-", 0.01, 0.5, 0.08, "how far up from empty the rise reaches (SOC)"),
    )
    # The temperature laws (Arrhenius, about 25 degC): fitted only from tests at several temperatures.
    temperature_params = (
        Param("Ea_R0", "J/mol", -20e3, 120e3, 0.0, "how the instant resistance grows in the cold", 1e3),
        Param(
            "Ea_I0",
            "J/mol",
            -20e3,
            150e3,
            45e3,
            "how the charge-transfer branch's exchange current falls in the cold",
            1e3,
        ),
        Param("Ea_Rm", "J/mol", -20e3, 150e3, 27e3, "how the middle branch's resistance grows in the cold", 1e3),
        Param("Ea_Rd", "J/mol", -20e3, 150e3, 27e3, "how the slow branch's resistance grows in the cold", 1e3),
        Param("Ea_soc", "J/mol", -40e3, 120e3, 20e3, "how the rise near empty grows in the cold", 1e3),
    )

    # Hysteresis (v0.6.7): from the slow charges, where a cell is given them (_hysteresis_gap).
    hysteresis_params = (
        Param("hyst_rate", "1/Ah", 1.0, 100.0, 20.0, "how quickly a change of direction crosses the hysteresis gap"),
    )

    def param(self, name: str) -> Param:
        return next(q for q in (*self.params, *self.temperature_params, *self.hysteresis_params) if q.name == name)

    def ecm(
        self,
        values: dict[str, float],
        ocv: OCVCurve,
        V_max: float = 4.2,
        cv_cutoff_A: float = 0.05,
        by_T=(),
        hyst=None,
    ) -> ECM:
        # Hysteresis (v0.6.7): rows (T_K, gap, rate) for several temperatures, else one from the values.
        if hyst is None:
            hyst = (
                ((T_REF, values["hyst_G"], values.get("hyst_rate", 20.0), values.get("hyst_share", 0.0)),)
                if values.get("hyst_G")
                else ()
            )
        return ECM(
            ocv_soc=tuple(float(x) for x in ocv.soc),
            ocv_V=tuple(float(x) for x in ocv.V),
            R0_25C=values["R0_25C"],
            Ea_R0=values.get("Ea_R0", DEFAULT_TEMPERATURE_LAWS["Ea_R0"]),
            I0_25C=values["I0_25C"],
            Ea_I0=values.get("Ea_I0", DEFAULT_TEMPERATURE_LAWS["Ea_I0"]),
            gamma=values["gamma"],
            tau_ct=values["tau_ct"],
            Rd_25C=values["Rd_25C"],
            tau_d=values["tau_d"],
            Rk_25C=values.get("Rk_25C", 0.0),
            tau_k=values.get("tau_k", 300.0),
            Ea_Rk=values.get("Ea_Rk", DEFAULT_TEMPERATURE_LAWS["Ea_Rd"]) if values.get("Rk_25C") else None,
            V_max=V_max,
            V_min=ocv.V_min,
            cv_cutoff_A=cv_cutoff_A,
            soc_a=values["soc_a"],
            soc_b=values["soc_b"],
            Ea_soc=values.get("Ea_soc", DEFAULT_TEMPERATURE_LAWS["Ea_soc"]),
            Ea_Rd=values.get("Ea_Rd", DEFAULT_TEMPERATURE_LAWS["Ea_Rd"]),
            Rm_25C=values.get("Rm_25C", 0.0),
            tau_m=values.get("tau_m", 30.0),
            Ea_Rm=values.get("Ea_Rm", DEFAULT_TEMPERATURE_LAWS["Ea_Rm"]),
            sources=("fitted by packtherm.fitting",),
            by_T=tuple(by_T),
            ocv_by_T=tuple(ocv.by_T),
            hyst=tuple(hyst),
            Rth_int=self.internal[0] if self.internal else 0.0,
            tau_int=self.internal[1] if self.internal else 0.0,
            **self.excess_values,
        )

    def simulate(self, ecm: ECM, t, current, soc, T_K, current_now=None, steady_start=False, h0=None) -> np.ndarray:
        """Replay a test: ``simulate_loop``'s answer, all samples at once (v0.15.1, packtherm.fitting.replay)."""
        now = current if current_now is None else current_now
        return self.simulate_many(ecm, Batch([Trace(t, current, soc, T_K, np.zeros(len(t)), now, steady_start)], h0))

    def simulate_many(self, ecm: ECM, batch: Batch) -> np.ndarray:
        """Every trace of a batch, end to end."""
        V, unsettled = replay(ecm, batch)
        ends = [*batch.starts[1:], batch.n]
        for i in unsettled:
            sl = slice(batch.starts[i], ends[i])
            V[sl] = self.simulate_loop(
                ecm, batch.t[sl], batch.Im[sl], batch.soc[sl], batch.T[sl], batch.In[sl], batch.steady[i], batch.h0[i]
            )
        return V

    def simulate_loop(
        self, ecm: ECM, t, current, soc, T_K, current_now=None, steady_start=False, h0=None
    ) -> np.ndarray:
        """Replay a test, sample by sample: the voltage at each sample.

        It starts settled (no polarisation), or with steady_start in the
        steady state for the first sample's current: a step that was already
        running when logging resumed after a gap.

        current: the mean current over each interval, ending at each sample
        (it moves the slow states). current_now: the current logged at each
        sample (the instant drop there); the mean if not given. These are the
        equations of ``ECMState.step``, with the two currents kept apart: in a
        record sampled every few minutes a step can fall anywhere inside an
        interval.

        h0: the hysteresis state at the start (0 on the discharge branch, 1 on
        the charge's); by default 1 from full (FULL_SOC: just charged), else 0.
        """
        now = current if current_now is None else current_now
        out = np.empty(t.size)
        R0, Rd, Rm, Rk = ecm.R0, ecm.Rd, ecm.Rm, ecm.Rk
        eta = vd = vm = vk = 0.0
        minutes = ecm.Rk_25C > 0 or (bool(ecm.by_T) and any(r[11] > 0 for r in ecm.by_T))  # v0.6.19.1
        h = (1.0 if float(soc[0]) >= FULL_SOC else 0.0) if h0 is None else h0
        sgn = h
        excess, i_f = ecm.excess, 0.0  # v0.6.17: the excess branch's smoothed current
        Rth, tau_i = ecm.Rth_int, ecm.tau_int  # v0.6.19: the volume average above the logged surface
        warm = Rth > 0 and tau_i > 0
        dT = 0.0
        if steady_start:
            I0, T0 = float(now[0]), float(T_K[0])
            f0 = ecm.factor(float(soc[0]), I0, T0)
            eta, vd, vm = f0 * ecm.eta_ss(I0, T0), f0 * Rd(T0) * I0, f0 * Rm(T0) * I0
            vk = f0 * Rk(T0) * I0 if minutes else 0.0
            i_f = I0
        for k in range(t.size):
            Tk = float(T_K[k]) + dT
            if k:
                Im = float(current[k])
                dt = float(t[k] - t[k - 1])
                e1, e2 = math.exp(-dt / ecm.tau_ct_at(Tk)), math.exp(-dt / ecm.tau_d_at(Tk))
                f = ecm.factor(float(soc[k]), Im, Tk)
                eta = eta * e1 + f * ecm.eta_ss(Im, Tk) * (1.0 - e1)
                vd = vd * e2 + f * Rd(Tk) * Im * (1.0 - e2)
                e3 = math.exp(-dt / ecm.tau_m_at(Tk))
                vm = vm * e3 + f * Rm(Tk) * Im * (1.0 - e3)
                if minutes:
                    e4 = math.exp(-dt / ecm.tau_k_at(Tk))
                    vk = vk * e4 + f * Rk(Tk) * Im * (1.0 - e4)
                h = ecm.hyst_step(h, Im, dt, Tk)
                sgn = ecm.hyst_sign(sgn, Im)
                if excess:
                    i_f = ecm.excess_step(i_f, Im, dt)
            In = float(now[k])
            fn = ecm.factor(float(soc[k]), In, Tk)
            out[k] = ecm.ocv(float(soc[k]), Tk) - In * fn * R0(Tk) - eta - vm - vd - vk
            if excess:
                out[k] -= ecm.excess_V(i_f, float(soc[k]), Tk)
            if ecm.hyst:
                out[k] += ecm.hyst_offset(h, sgn, Tk)
            if warm and k + 1 < t.size:
                # The heat here (the drop below the open-circuit voltage, times the current) warms
                # the inside towards Rth x heat over the next interval.
                q = max(In * (ecm.ocv(float(soc[k]), Tk) - out[k]), 0.0)
                a = math.exp(-float(t[k + 1] - t[k]) / tau_i)
                dT = dT * a + Rth * q * (1.0 - a)
        return out


def interval_current(rec: TestRecord) -> np.ndarray:
    """The mean current over each interval, ending at each sample; 0 before the first.

    From the charge counted (``TestRecord.charge_Ah``): across gaps, and steps
    between two samples, the tester's charge counter says what moved.
    """
    dt = np.diff(rec.t)
    return np.concatenate([[0.0], np.diff(rec.charge_Ah()) * 3600.0 / np.where(dt > 0, dt, 1.0)])


def temperature_K(rec: TestRecord) -> np.ndarray:
    for x in (rec.temperature_C, rec.ambient_C):
        if x is not None and np.isfinite(x).all():
            return x + 273.15
    return np.full(rec.t.size, T_REF)


@dataclass
class Trace:
    """A stretch of a test the fit replays, from a known start."""

    t: np.ndarray
    current: np.ndarray  # mean over each interval, ending at each sample
    soc: np.ndarray
    T_K: np.ndarray
    V: np.ndarray
    now: np.ndarray  # the current logged at each sample
    steady_start: bool = False  # starts in the steady state for its first current, not settled

    def simulate(self, model: CellModel, ecm: ECM) -> np.ndarray:
        return model.simulate(ecm, self.t, self.current, self.soc, self.T_K, self.now, self.steady_start)


@dataclass
class Window:
    """A part of a trace the fit is scored on: a pulse with the rest after it, or the rest after a step.

    Short windows are scored on the voltage's change from their first sample,
    so an error in the open-circuit voltage's level does not count, only its
    slope; long tests on the voltage itself.
    """

    kind: str  # pulse or step
    trace: Trace
    k0: int  # the window's samples in its trace
    k1: int
    c_rate: float
    soc0: float
    # Scored on the change from its first sample (pulses, rests after steps: short, so an error in the
    # open-circuit voltage's level should not count), or on the voltage itself (long tests: over hours,
    # one sample's error carried through every other would dominate).
    relative: bool = True
    end: int | None = None  # a long test's last sample, past the knee (k1 stops at the knee)

    def to_end(self) -> Window:
        """The whole of a long test, through the knee: what the rise near empty is fitted on."""
        return replace(self, k1=self.end) if self.end is not None else self

    @property
    def t(self) -> np.ndarray:
        return self.trace.t[self.k0 : self.k1]

    @property
    def V(self) -> np.ndarray:
        return self.trace.V[self.k0 : self.k1]

    def model_V(self, Vm_trace: np.ndarray) -> np.ndarray:
        return Vm_trace[self.k0 : self.k1]

    def simulate(self, model: CellModel, ecm: ECM) -> np.ndarray:
        return self.model_V(self.trace.simulate(model, ecm))


def _trace(rec: TestRecord, I, soc, T, a: int, b: int, steady: bool = False) -> Trace:
    sl = slice(a, b)
    return Trace(rec.t[sl], I[sl], soc[sl], T[sl], rec.voltage_V[sl], rec.current_A[sl], steady)


def pulse_windows(rec: TestRecord, soc: np.ndarray, capacity: float) -> list[Window]:
    """Each pulse, from PRE_S before it to POST_S into the rest after it.

    A pulse can follow the one before by under a minute, while that one's
    slow recovery is still under way. So each is replayed from the end of the
    last long rest before it (SETTLED_REST_S), through any pulses between, and
    pulses that share that start share one replay.
    """
    I = interval_current(rec)
    T = temperature_K(rec)
    segs = rec.segments()
    spans = []
    for i, s in enumerate(segs):
        if s.kind != "pulse" or s.stop - s.start < 3:
            continue
        a = int(np.searchsorted(rec.t, s.t0 - PRE_S))
        nxt = segs[i + 1] if i + 1 < len(segs) else None
        end_t = s.t1 + (min(POST_S, nxt.duration_s) if nxt is not None and nxt.kind == "rest" else 0.0)
        b = int(np.searchsorted(rec.t, end_t, side="right"))
        if b - a < 5:
            continue
        start = a
        for prev in reversed(segs[:i]):
            if prev.kind == "rest" and prev.duration_s >= SETTLED_REST_S:
                start = min(prev.stop - 1, a)
                break
            if prev.kind == "unlogged":
                break  # nothing to replay through: start at the window, as if settled
        spans.append((start, a, b, s))
    ends: dict[int, int] = {}
    for start, _, b, _ in spans:
        ends[start] = max(ends.get(start, 0), b)
    traces = {start: _trace(rec, I, soc, T, start, end) for start, end in ends.items()}
    return [
        Window("pulse", traces[start], a - start, b - start, s.current_A / capacity, float(soc[s.start]))
        for start, a, b, s in spans
    ]


def step_windows(rec: TestRecord, soc: np.ndarray, capacity: float) -> list[Window]:
    """The recovery in the rest after each steady step: it fits the slow branch.

    Each window runs from the step's last sample under load through the rest
    after it, and starts in the steady state for the step's current. How the
    step itself started is often unknown (logging can resume part-way into
    it, after a gap), but a step of several minutes has settled into its
    steady state by its end, whatever its start.
    """
    I = interval_current(rec)
    T = temperature_K(rec)
    segs = rec.segments()
    out = []
    for s, nxt in pairwise(segs):
        if s.kind != "constant" or nxt.kind != "rest" or nxt.duration_s < 5 * 60 or abs(s.current_A) < 1e-3:
            continue
        if s.duration_s < MIN_STEP_S:
            continue
        a = s.stop - 1
        if nxt.stop - a < 3:
            continue
        tr = _trace(rec, I, soc, T, a, nxt.stop, steady=True)
        out.append(Window("step", tr, 0, tr.t.size, s.current_A / capacity, float(soc[s.start])))
    return out


@dataclass
class ParamResult:
    name: str
    unit: str
    value: float
    source: str  # fitted, data, default, not fitted
    what: str
    ci95: tuple[float, float] | None = None
    rel_sd: float | None = None
    note: str = ""


@dataclass
class FitResult:
    """Everything a fit produced: values, how certain, errors, where it is valid, and what it came from."""

    model: CellModel
    ocv: OCVCurve
    ecm: ECM
    params: list[ParamResult]
    capacity_Ah: float
    errors: dict[str, dict]  # name -> {"rmse_mV", "max_mV", "samples"}
    checks: list[dict]  # held-out tests: file, rmse/max for the fit and any library model
    validity: dict
    correlated: list[tuple[str, str, float]]
    notes: list[str]
    records: dict[str, list[TestRecord]]  # role -> records
    soc_anchors: dict[str, str]
    settings: dict = field(default_factory=dict)
    plot_data: dict = field(default_factory=dict)
    temperatures: list = field(default_factory=list)  # the sets' temperatures, with several
    ocv_curves: list = field(default_factory=list)  # the other slow tests' curves (v0.6.5), on ocv's state of charge
    per_temperature: list = field(default_factory=list)  # each temperature's own fit, against the laws


def _vec_to_values(model: CellModel, x: np.ndarray, names: list[str], fixed: dict[str, float]) -> dict[str, float]:
    v = dict(fixed)
    for n, xi in zip(names, x):
        p = model.param(n)
        v[n] = float(np.exp(xi)) if p.lo > 0 else float(xi) * p.scale
    return v


def _x0(model: CellModel, names: list[str], values: dict[str, float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    x, lo, hi = [], [], []
    for n in names:
        p = model.param(n)
        if p.lo > 0:  # positive: fit its logarithm
            x.append(math.log(min(max(values[n], p.lo * 1.0001), p.hi * 0.9999)))
            lo.append(math.log(p.lo))
            hi.append(math.log(p.hi))
        else:
            x.append(min(max(values[n], p.lo), p.hi) / p.scale)
            lo.append(p.lo / p.scale)
            hi.append(p.hi / p.scale)
    return np.array(x), np.array(lo), np.array(hi)


def _weight(w: Window) -> float:
    """Each window counts equally, however densely it was logged.

    A pulse logged every 0.1 s has hundreds of samples; the rest after a step,
    logged every few minutes, a handful. Weighted by sample, the pulses decide
    everything and the slow branch fits their tens of seconds, not the minutes
    a rest (and a drive cycle's heat) shows.
    """
    return 1.0 / math.sqrt(max(w.k1 - w.k0 - 1, 1))


class _Scored:
    """Windows scored together: their traces replayed in one batch, each trace once (v0.15.1)."""

    def __init__(self, windows: list[Window], weighted: bool = True):
        self.empty = not windows  # a stage with nothing to score it on leaves its values as they are
        if self.empty:
            return
        traces = {id(w.trace): w.trace for w in windows}
        self.batch = Batch(list(traces.values()))
        at = dict(zip(traces, self.batch.starts))
        runs = [(w, at[id(w.trace)] + w.k0, max(w.k1 - w.k0 - 1, 0)) for w in windows]
        self.idx = np.concatenate([np.arange(a + 1, a + 1 + n) for _, a, n in runs])
        sizes = [n for *_, n in runs]
        self.first = np.repeat([a for _, a, _ in runs], sizes)
        self.relative = np.repeat([1.0 if w.relative else 0.0 for w, *_ in runs], sizes)
        self.weight = np.repeat([_weight(w) for w, *_ in runs], sizes) if weighted else 1.0
        V = self.batch.V
        self.V = V[self.idx] - self.relative * V[self.first]

    def residuals(self, model, ecm: ECM) -> np.ndarray:
        if self.empty:
            return np.zeros(0)
        Vm = model.simulate_many(ecm, self.batch)
        return (Vm[self.idx] - self.relative * Vm[self.first] - self.V) * self.weight


def _residuals(model, ocv, values, windows: list[Window], V_max, weighted: bool = True) -> np.ndarray:
    """Model minus measured change in voltage through each window, from its first sample (weighted for the fit)."""
    return _residuals_ecm(model, model.ecm(values, ocv, V_max), windows, weighted)


def _residuals_ecm(model, ecm: ECM, windows: list[Window], weighted: bool = False) -> np.ndarray:
    return _Scored(windows, weighted).residuals(model, ecm)


def _fit(model, ocv, values, names, windows, V_max):
    fixed = {k: v for k, v in values.items() if k not in names}
    x0, lo, hi = _x0(model, names, values)
    scored = _Scored(windows)

    def f(x):
        return scored.residuals(model, model.ecm(_vec_to_values(model, x, names, fixed), ocv, V_max))

    res = least_squares(f, x0, bounds=(lo, hi), x_scale="jac", diff_step=1e-4, max_nfev=200)
    return _vec_to_values(model, res.x, names, fixed), res


def _rms_mV(r: np.ndarray) -> tuple[float, float]:
    return float(1e3 * np.sqrt(np.mean(r**2))), float(1e3 * np.max(np.abs(r)))


@dataclass
class TestSet:
    """The tests at one temperature: a pulse test or long tests (or both), and optionally steps with rests."""

    __test__ = False  # not a pytest class

    # The pulse test (HPPC). Optional from v0.6.6: without one, the kinetics are fitted on the start of
    # load after each quiet spell in the discharges and cycles (load_windows).
    pulses: TestRecord | None
    steps: TestRecord | None = None
    at_C: float | None = None  # the chamber's setpoint, as a label; the fit uses the measured cell temperature
    # Full discharges at a working rate (1C, say), each starting rested at a known state of charge
    # (full, straight after a charge and a rest): the slow branch and the rise near empty over minutes.
    discharges: list[TestRecord] = field(default_factory=list)
    # Drive cycles (or any dynamic test) to fit on, each starting rested at a known state of charge.
    cycles: list[TestRecord] = field(default_factory=list)
    discharge_soc0: float = 1.0  # where the discharges and cycles start (full, straight after a charge)
    # A slow discharge at this temperature (v0.6.5), starting full: its open-circuit curve, on the
    # reference capacity's state of charge (the top-level slow test's), for when capacity moves with T.
    slow: TestRecord | None = None
    # A slow charge at this temperature (v0.6.7), starting empty: the gap to the discharge branch is the
    # hysteresis. With one at any temperature the model has hysteresis.
    slow_charge: TestRecord | None = None
    slow_charge_soc0: float = 0.0  # where it starts (empty, straight after a slow discharge)

    def label(self) -> str:
        return f"{self.at_C:g} degC" if self.at_C is not None else ""


@dataclass
class _SetFit:
    """One temperature's own fit, and its windows."""

    test: TestSet
    wins: list[Window]
    step_wins: list[Window]
    values: dict[str, float]
    names: list[str]
    res: object
    T_C: float  # the median measured cell temperature in its windows
    stages: dict = field(default_factory=dict)  # the slow branch's and the rise's stages: names, result, windows

    @property
    def slow(self):
        return self.stages.get("slow")


BASE_NAMES = ["R0_25C", "I0_25C", "gamma", "tau_ct", "Rm_25C", "tau_m", "soc_a", "soc_b"]
SLOW_NAMES = ["Rd_25C", "tau_d"]
MINUTES_NAMES = ["Rk_25C", "tau_k"]  # v0.6.19.1: fitted with the slow branch, on the long tests
MINUTES_TAU = (120.0, 1000.0)  # s


def _slow_names(model) -> list[str]:
    """The names fitted on the long tests: the slow branch, and the minutes branch when the model has it."""
    return SLOW_NAMES + (MINUTES_NAMES if getattr(model, "minutes", False) else [])


def _scored(wins: list[Window], step_wins: list[Window]) -> list[Window]:
    """What the final fit is scored on: every pulse and every long test (steps, discharges)."""
    return list(wins) + list(step_wins)


def _long_for_slow(step_wins: list[Window]) -> list[Window]:
    """What the slow branch is fitted on: discharges, and steps at 20-95% SOC (all steps if none are)."""
    mid = [w for w in step_wins if w.kind in ("discharge", "cycle") or MID_SOC[0] <= w.soc0 <= MID_SOC[1]]
    return mid or list(step_wins)


LONG_DT_S = 1.0  # long tests logged faster than this are thinned to it for the fit
# Long tests are scored down to the knee: 40% of the way up from the cut-off to full (3.18 V on a
# 2.5-4.2 V cell). Below it the voltage collapses within minutes; a few minutes of large errors there
# would decide the whole fit (the rise near empty comes from the pulses and steps instead).
KNEE_SHARE = 0.4

KNEE_HOLD_S = 60.0  # the knee is where the voltage stays below it this long (v0.6.8)
# The slow branch is fitted on long tests down to here at least (v0.6.8); below, the rise near empty is,
# on the tests run to their end. Without it, a drive cycle fitted to 20% let the low charge the model
# handles worst set the 25 degC middle branch (the HG2's checks 36.6 -> 39.0 mV).
KNEE_SOC_FLOOR = 0.3


def _knee_index(tr: Trace, knee: float) -> int:
    """Where a long test reaches its knee: the first sample from which the voltage stays below it for KNEE_HOLD_S.

    Not the first sample below it: in the cold a drive cycle's peaks dip
    under the knee within seconds and the voltage comes back up between them
    (v0.6.8: the 30T's and the HG2's -20 degC Mixed1 were cut to their first
    15 s, and the HG2's 0 and -10 degC ones to a quarter of their charge). A
    discharge's end, from the knee to its cut-off, takes minutes.
    """
    below = tr.V < knee
    if not below.any():
        return tr.t.size
    # For each sample: the time to the next sample at or above the knee (inf if none).
    nxt = np.full(tr.t.size, np.inf)
    t_next = np.inf
    for k in range(tr.t.size - 1, -1, -1):
        if not below[k]:
            t_next = tr.t[k]
        nxt[k] = t_next
    held = np.flatnonzero(below & (nxt - tr.t >= KNEE_HOLD_S))
    return int(held[0]) if held.size else tr.t.size


def discharge_windows(
    rec: TestRecord, soc0: float, ocv: OCVCurve, cap: float, kind: str = "discharge"
) -> tuple[Window, str]:
    """A whole long test (a discharge, a drive cycle, and any rest after it), replayed from a rested start.

    A test logged every 0.1 s for hours is thinned to about LONG_DT_S: every
    n-th sample, with the mean current over each interval from the charge
    counted between them, so no charge is lost.
    """
    soc, how = track_soc(rec, ocv, cap, soc0=soc0)
    I = interval_current(rec)
    T = temperature_K(rec)
    dt = float(np.median(np.diff(rec.t))) if len(rec) > 1 else LONG_DT_S
    n = max(1, int(LONG_DT_S / max(dt, 1e-9)))
    if n > 1:
        keep = np.arange(0, len(rec), n)
        t = rec.t[keep]
        q = rec.charge_Ah()[keep]
        dtk = np.diff(t)
        Im = np.concatenate([[0.0], np.diff(q) * 3600.0 / np.where(dtk > 0, dtk, 1.0)])
        tr = Trace(t, Im, soc[keep], T[keep], rec.voltage_V[keep], rec.current_A[keep])
    else:
        tr = _trace(rec, I, soc, T, 0, len(rec))
    rate = float(np.max(np.abs(rec.current_A))) / cap
    knee = ocv.V_min + KNEE_SHARE * (ocv.V_top - ocv.V_min)
    # Or where the charge counted reaches the knee's state of charge on the open-circuit curve (and 30% at
    # least), if sooner: a drive cycle that ends at its cut-off comes back above the knee between its peaks.
    soc_knee = max(ocv.soc_at(knee, float(np.median(tr.T_K))), KNEE_SOC_FLOOR)
    by_soc = np.flatnonzero(tr.soc <= soc_knee)
    k1 = min(_knee_index(tr, knee), int(by_soc[0]) if by_soc.size else tr.t.size)
    return Window(kind, tr, 0, max(k1, 2), rate, soc0, relative=False, end=tr.t.size), how


def load_windows(long_w: Window, capacity: float) -> list[Window]:
    """The long test's sudden changes in current: the kinetics, with no pulse test.

    Each runs from PRE_S before the change to LOAD_S after it, whatever the
    test does then (a rest, a step, a drive cycle's varying current), and is
    scored on the change from its first sample, as a pulse is. It is a part
    of the long test's own replay, which runs from the test's rested start,
    so it needs no settled rest before it: what is still relaxing from the
    load before is in the replay. The windows don't overlap: a change inside
    one window starts none of its own.
    """
    tr = long_w.trace
    n = min(tr.t.size, long_w.end or tr.t.size)
    jumps = np.flatnonzero(np.abs(np.diff(tr.now[:n])) >= STEP_C * capacity) + 1
    out: list[Window] = []
    last = 0
    for k in jumps:
        if tr.t[k] - PRE_S < tr.t[last] and out:
            continue
        a = max(int(np.searchsorted(tr.t, tr.t[k] - PRE_S)), last)
        b = min(int(np.searchsorted(tr.t, tr.t[k] + LOAD_S, side="right")), n)
        if b - a < 5:
            continue
        rate = float(np.max(np.abs(tr.now[k:b]))) / capacity
        out.append(Window("load", tr, a, b, rate, float(tr.soc[k])))
        last = b
    return out


def _windows(test: TestSet, ocv: OCVCurve, cap: float, anchors: dict[str, str]) -> tuple[list[Window], list[Window]]:
    tag = f" at {test.label()}" if test.at_C is not None else ""
    wins: list[Window] = []
    if test.pulses is not None:
        soc_p, anchors["pulses" + tag] = track_soc(test.pulses, ocv, cap)
        wins = pulse_windows(test.pulses, soc_p, cap)
        if len(wins) < MIN_PULSES:
            raise ValueError(f"{test.pulses.source}: only {len(wins)} pulses found; a pulse test needs at least 5")
    elif not (test.discharges or test.cycles):
        raise ValueError(f"tests{tag}: give a pulse test, or discharges or cycles to fit the kinetics on")
    step_wins: list[Window] = []
    if test.steps is not None:
        soc_s, anchors["steps" + tag] = track_soc(test.steps, ocv, cap)
        step_wins = step_windows(test.steps, soc_s, cap)
        if len(step_wins) < 2:
            raise ValueError(
                f"{test.steps.source}: {len(step_wins)} steady steps followed by a rest of 5 min or more; needs 2"
            )
    for kind, recs in (("discharge", test.discharges), ("cycle", test.cycles)):
        for i, rec in enumerate(recs):
            w, anchors[f"{kind} {i + 1}{tag}"] = discharge_windows(rec, test.discharge_soc0, ocv, cap, kind)
            step_wins.append(w)  # the long tests: they fit the slow branch together
    if test.pulses is None:
        wins = [lw for w in step_wins if w.kind in ("discharge", "cycle") for lw in load_windows(w, cap)]
        if len(wins) < MIN_PULSES:
            raise ValueError(
                f"tests{tag}: no pulse test, and only {len(wins)} sudden changes in current ({STEP_C:g}C or more) "
                f"in the discharges and cycles; the kinetics need at least {MIN_PULSES}"
            )
    return wins, step_wins


def _fit_one(model, ocv, values, wins, step_wins, V_max):
    """The staged fit at one temperature, each part of the model on the tests that show it.

    1. The kinetics (R0, the charge-transfer branch I0, gamma, tau_ct, and the
       middle branch Rm, tau_m) on pulses at 20-95% SOC.
    2. The slow branch (Rd, tau_d) on the long tests only: steps, discharges
       and drive cycles (down to the knee). Fitted with the pulses, both
       branches go to the pulses' seconds and tens of seconds, and the minutes
       a drive cycle's heat builds over are lost: predicted cycles ran cold.
    3. The rise near empty (soc_a, soc_b) on the pulses and the long tests
       run to their end: the knee at the end of a discharge is that rise.
    4. The kinetics again, on all the pulses, with the rest held (with no
       pulse test, on the long tests' changes in current at 20-95% SOC, as
       in step 1). Not on the long tests as a whole: there the middle branch's resistance can take over the slow
       branch's part, and the two drift apart round after round (on tests made
       by a known cell, the slow branch's time constant ran to 10x).

    The middle branch's time constant (tau_m) is fitted both ways when there
    are long tests: with the kinetics, on the pulses (as above), and with the
    slow branch, on the long tests (stage 2; held in stage 4). Pulses can leave
    it loose: the Samsung 30T's at 25 degC fit as well (10 mV) with it at 30 s
    as at 290 s, where a middle branch four times too strong held its 1C
    discharge 50-60 mV low. The way that fits the discharges and drive cycles
    better is kept (the steps, if there are none), as long as the pulses at
    20-95% SOC still fit within PULSE_SLACK of the other way. Not the steps
    when there are discharges or cycles: on the Panasonic at 0 degC, the
    steps' rests favoured the long tests' tau_m while its drive cycle fitted
    on went from 31 to 56 mV.

    Returns the values, the names fitted in the last stage and its result, and
    the stages for the slow branch and the rise (names, result, windows), for
    their ranges; stages["middle"] says which way tau_m was set.
    """
    values = dict(values)
    mid = [w for w in wins if MID_SOC[0] <= w.soc0 <= MID_SOC[1]]
    # Stage 4 on every pulse, but on the long tests' changes in current at 20-95% SOC only: a test run
    # to empty has as many below 20% as above, and their slope there would set the kinetics.
    last = mid if any(w.kind == "load" for w in wins) else list(wins)
    kin = ["R0_25C", "I0_25C", "gamma", "tau_ct", "Rm_25C", "tau_m"]
    values, _ = _fit(model, ocv, values, kin, mid, V_max)
    if not step_wins:
        rise_w = list(wins)
        values, r = _fit(model, ocv, values, ["soc_a", "soc_b"], rise_w, V_max)
        values, res = _fit(model, ocv, values, kin, last, V_max)
        return values, kin, res, {"rise": (["soc_a", "soc_b"], r, rise_w), "middle": "pulses"}

    long_w = _long_for_slow(step_wins)
    rise_w = list(wins) + [w.to_end() for w in step_wins]
    # Judged on what a study runs: the discharges and drive cycles (the steps if there are none).
    judge = [w for w in long_w if w.kind in ("discharge", "cycle")] or long_w
    ways = {}
    for way in ("pulses", "long tests"):
        own = ["tau_m"] if way == "long tests" else []
        slow, k = [*_slow_names(model), *own], [n for n in kin if n not in own]
        v, r_slow = _fit(model, ocv, dict(values), slow, long_w, V_max)
        v, r_rise = _fit(model, ocv, v, ["soc_a", "soc_b"], rise_w, V_max)
        v, res = _fit(model, ocv, v, k, last, V_max)
        stages = {"slow": (slow, r_slow, long_w), "rise": (["soc_a", "soc_b"], r_rise, rise_w), "middle": way}
        score = (_rms(_residuals(model, ocv, v, judge, V_max)), _rms(_residuals(model, ocv, v, mid, V_max)))
        ways[way] = (v, k, res, stages, score)
    a, b = ways["pulses"], ways["long tests"]
    better_long = b[4][0] < a[4][0]
    pulses_hold = b[4][1] <= (1.0 + PULSE_SLACK) * a[4][1]
    return (b if better_long and pulses_hold else a)[:4]


PULSE_SLACK = 0.1  # the pulses may fit up to 10% worse for the long tests to set tau_m
HYST_SOC = (0.2, 0.85)  # where a slow charge gives the gap: past the change of branch, before the charge's end
# 1/Ah: the change of branch from 1 Ah of charge down to 10 mAh. Faster, a regen pulse of a few mAh
# crosses the whole gap, and the hysteresis takes the place of the middle and charge-transfer branches
# (the A123 at 25 degC, v0.6.7: both went to their floors with 500).
HYST_RATE = (1.0, 100.0)


EXCESS_FLOOR_V = 0.05  # the excess stage scores long tests down to this far above the cut-off
EXCESS_THIN = 5  # and thins them to every n-th sample (the branch relaxes over minutes)


def _thin(tr: Trace, n: int) -> Trace:
    """Every n-th sample, with the mean current over each new interval (no charge lost)."""
    if n <= 1 or tr.t.size <= 2 * n:
        return tr
    keep = np.arange(0, tr.t.size, n)
    q = np.concatenate([[0.0], np.cumsum(tr.current[1:] * np.diff(tr.t))])[keep]
    dt = np.diff(tr.t[keep])
    Im = np.concatenate([[0.0], np.diff(q) / np.where(dt > 0, dt, 1.0)])
    return Trace(tr.t[keep], Im, tr.soc[keep], tr.T_K[keep], tr.V[keep], tr.now[keep], tr.steady_start)


EXCESS_FIELDS = ("Rx_cold", "Ea_x", "soc_x", "w_x", "tau_x", "I_x", "T_x")


def _fit_excess(model, ecm: ECM, fits: list, ocv: OCVCurve, cap: float) -> tuple[ECM, dict]:
    """The excess polarisation branch (v0.6.17), fitted on every long test and slow charge, whole.

    The other stages score long tests down to the knee; this one goes to the cut-off, where the cold
    losses are. Everything else is held. Two starts (a milder and a steeper temperature law); the better.
    """
    traces = []
    for f in fits:
        traces += [w.trace for w in f.step_wins if w.kind in ("discharge", "cycle")]
        if f.test.slow_charge is not None:
            # Anchored at its full end, as the trial was: from 0 % the branch went to patching the
            # charge's start at every temperature (Rx at its cap, no temperature law, below 9 % only).
            tr = _charge_trace(f.test, cap)
            try:
                soc0 = start_soc_from_end(f.test.slow_charge, cap, ecm.V_max)
                tr = replace(tr, soc=tr.soc - tr.soc[0] + soc0)
            except ValueError:
                pass
            traces.append(tr)
        if f.test.slow is not None:
            rec = f.test.slow
            soc = 1.0 - rec.charge_Ah() / ocv.capacity_Ah
            traces.append(Trace(rec.t, interval_current(rec), soc, temperature_K(rec), rec.voltage_V, rec.current_A))
    traces = [_thin(tr, EXCESS_THIN) for tr in traces]
    floor = ocv.V_min + EXCESS_FLOOR_V
    use = [tr.V > floor for tr in traces]
    I_x = abs(float(ocv.current_A))
    T_x = min(float(np.median(tr.T_K)) for tr in traces)  # anchored at the coldest set's temperature

    def with_q(q) -> ECM:
        return replace(
            ecm, Rx_cold=math.exp(q[0]), Ea_x=q[1], soc_x=q[2], w_x=q[3], tau_x=math.exp(q[4]), I_x=I_x, T_x=T_x
        )

    batch = Batch(traces)
    scored = np.concatenate(use)
    weight = np.concatenate([np.full(u.size, 1.0 / math.sqrt(max(u.sum(), 1))) for u in use])[scored]

    def resid(q):
        return (model.simulate_many(with_q(q), batch) - batch.V)[scored] * weight

    lo = [math.log(1e-3), 0.0, 0.0, 0.01, math.log(30.0)]
    hi = [math.log(20.0), 400e3, 0.7, 0.3, math.log(3000.0)]
    best = None
    for Ea0 in (60e3, 150e3):
        r = least_squares(
            resid,
            [math.log(1.5), Ea0, 0.3, 0.06, math.log(300.0)],
            bounds=(lo, hi),
            x_scale=[0.3, 3e4, 0.05, 0.02, 0.3],
            diff_step=1e-2,
            max_nfev=200,
        )
        if best is None or r.cost < best.cost:
            best = r
    before = float(np.sqrt(np.mean(resid([math.log(1e-9), 0.0, 0.3, 0.06, math.log(300.0)]) ** 2)))
    out = with_q(best.x)
    after = float(np.sqrt(np.mean(resid(best.x) ** 2)))
    out = replace(out, I_x_tested=_excess_tested(out, traces, use))
    return out, {"tests": len(traces), "rms_before": before, "rms_after": after, "I_x": I_x, "T_x": T_x}


def _excess_tested(ecm: ECM, traces: list, use: list) -> float:
    """The largest smoothed current at which the branch adds EXCESS_SEEN_V or more on the scored tests."""
    seen = 0.0
    for tr, u in zip(traces, use):
        i_f = float(tr.now[0]) if tr.steady_start else 0.0  # as the replay starts it
        for k in range(tr.t.size):
            if k:
                i_f = ecm.excess_step(i_f, float(tr.current[k]), float(tr.t[k] - tr.t[k - 1]))
            if u[k] and abs(ecm.excess_V(i_f, float(tr.soc[k]), float(tr.T_K[k]))) >= EXCESS_SEEN_V:
                seen = max(seen, abs(i_f))
    return seen


def _charge_trace(test: TestSet, cap: float) -> Trace:
    """A slow charge as a trace, its state of charge counted from its start (empty, by default)."""
    rec = test.slow_charge
    soc = test.slow_charge_soc0 - rec.charge_Ah() / cap
    return Trace(rec.t, interval_current(rec), soc, temperature_K(rec), rec.voltage_V, rec.current_A)


def _off_charge_branch(ocv: OCVCurve, curves: list[OCVCurve], ecm: ECM, cap: float) -> None:
    """Take the hysteresis out of the top of the slow discharges' curves.

    Each slow discharge starts just charged, on the charge branch, and its
    voltage comes down the gap over its first part (about 1/hyst_rate Ah). The
    curve is the discharge branch's, so that part is taken off it; the model
    adds it back for any test starting full.
    """
    for c in (ocv, *curves):
        T = c.T_K if c.T_K is not None else T_REF
        out = np.clip(1.0 - c.soc, 0.0, None) * cap  # charge out from full, Ah
        c.V = c.V - ecm.hyst_V(T) * np.exp(-ecm.hyst_rate(T) * out)
    if curves:
        ocv.by_T = (ocv.as_row(), *(c.as_row() for c in curves))


CHARGE_SOC = (0.1, 0.95)  # a slow charge is scored here: off the empty end and before its CV end


def _charge_window(test: TestSet, cap: float) -> Window:
    """The slow charge's constant-current part at 10-95% state of charge (replayed from its start)."""
    tr = _charge_trace(test, cap)
    on = np.flatnonzero((tr.now < 0) & (tr.soc >= CHARGE_SOC[0]) & (tr.soc <= CHARGE_SOC[1]))
    k0, k1 = (int(on[0]), int(on[-1]) + 1) if on.size else (0, tr.t.size)
    return Window("charge", tr, k0, k1, float(np.min(tr.now)) / cap, float(tr.soc[k0]), relative=False)


def _hysteresis_gap(
    model: CellModel, ocv: OCVCurve, values: dict, test: TestSet, cap: float, V_max: float
) -> tuple[float, float]:
    """The gap between the branches at a temperature, and how quickly a change of direction crosses it.

    From the slow charge: the model replays it on its discharge branch, and
    what is left at 20-85% state of charge (median) is the gap; its own drops
    at the charge's current are in the replay. Then the rate: how quickly, from
    empty, the charge climbs onto its branch (fitted on its first 40%, with the
    gap held). Tests that start full can't give the rate: the curve's top and
    the test's start come down the gap together.

    Returns (gap, rate).
    """
    tr = _charge_trace(test, cap)
    v = {k: x for k, x in values.items() if k not in HYST_KEYS}
    V = tr.simulate(model, model.ecm(v, ocv, V_max))
    m = (tr.soc >= HYST_SOC[0]) & (tr.soc <= HYST_SOC[1]) & (tr.now < 0)
    if not m.any():
        return 0.0, model.param("hyst_rate").start
    G = max(float(np.median(tr.V[m] - V[m])), 0.0)
    early = np.flatnonzero((tr.soc >= EMPTY_CHARGE_SOC[0]) & (tr.soc <= 0.4) & (tr.now < 0))
    early = early[:: max(1, early.size // 400)]

    batch = Batch([tr])

    def resid(x) -> np.ndarray:
        e = model.ecm({**v, "hyst_G": G, "hyst_rate": math.exp(x[0])}, ocv, V_max)
        return model.simulate_many(e, batch)[early] - tr.V[early]

    lo, hi = (math.log(x) for x in HYST_RATE)
    x = least_squares(resid, [math.log(20.0)], bounds=([lo], [hi])).x
    return G, math.exp(float(x[0]))


def _fit_hysteresis(model, ocv, fits, cap, V_max) -> None:
    """Each temperature's gap and rate from its slow charge, into its fit's values (the next round fits with them).

    A temperature without a slow charge takes the nearest one's.
    """
    with_charge = [f for f in fits if f.test.slow_charge is not None]
    found = {}
    for f in with_charge:
        G, rate = _hysteresis_gap(model, ocv, f.values, f.test, cap, V_max)
        v = {**f.values, "hyst_G": G, "hyst_rate": rate}
        v["hyst_share"] = _hyst_share(model, ocv, v, f.step_wins, V_max)
        found[id(f)] = {k: v[k] for k in HYST_KEYS}
    for f in fits:
        near = min(with_charge, key=lambda g: abs(g.T_C - f.T_C))
        f.values.update(found[id(near)])


HYST_KEYS = ("hyst_G", "hyst_rate", "hyst_share")
HYST_SHARES = (0.0, 0.25, 0.5, 0.75, 1.0)
EMPTY_CHARGE_SOC = (0.01, 0.15)  # where a slow charge from empty sets the rise near empty on charge


def _hyst_share(model, ocv, v: dict, step_wins: list[Window], V_max: float) -> float:
    """The share of the gap that changes branch at once (v0.6.8), from the drive cycles' changes of direction.

    A slow charge can't tell it: its one change of direction is at its start.
    The drive cycles' regen pulses can. The best of a few shares, on the
    cycles fitted on (with the rest held); 0, all gradual, without cycles.
    """
    cyc = [w for w in step_wins if w.kind == "cycle"]
    if not cyc:
        return 0.0

    def cost(share: float) -> float:
        e = model.ecm({**v, "hyst_share": share}, ocv, V_max)
        return float(sum(np.mean((w.simulate(model, e) - w.V) ** 2) for w in cyc))

    return min(HYST_SHARES, key=cost)


def _rms(r: np.ndarray) -> float:
    return float(np.sqrt(np.mean(r**2))) if r.size else 0.0


def _steady_R(ecm: ECM, T: float, I: float, have_steps: bool) -> float:
    """The model's steady resistance at a slow test's current: its drop, added back to give the curve."""
    return ecm.R0(T) + ecm.eta_ss(I, T) / I + ecm.Rm(T) + ((ecm.Rd(T) + ecm.Rk(T)) if have_steps else 0.0)


def _curves_by_T(ocv: OCVCurve, sets: list[TestSet], ecm0: ECM | None, have_steps: bool) -> list[OCVCurve]:
    """Each set's slow test as an open-circuit curve on the reference's state of charge; set on ocv.by_T."""
    out = []
    for t in sets:
        c = ocv_from_slow_test(t.slow, reference_Ah=ocv.capacity_Ah)
        if c.T_K is None:
            raise ValueError(f"{t.slow.source}: no cell temperature, so its curve can't be placed by temperature")
        if ecm0 is not None:
            T = c.T_K
            c = ocv_from_slow_test(
                t.slow,
                _steady_R(ecm0, T, c.current_A, have_steps),
                factor=lambda soc, e=ecm0, T=T: e.soc_factor(soc, T),
                reference_Ah=ocv.capacity_Ah,
            )
        out.append(c)
    ocv.by_T = (ocv.as_row(), *(c.as_row() for c in out)) if out else ()
    return out


def _median_T_C(wins: list[Window]) -> float:
    return float(np.median(np.concatenate([w.trace.T_K[w.k0 : w.k1] for w in wins]))) - 273.15


ARRHENIUS = {  # value -> (its law, sign: +1 grows in the cold, -1 falls)
    "R0_25C": ("Ea_R0", 1.0),
    "I0_25C": ("Ea_I0", -1.0),
    "Rm_25C": ("Ea_Rm", 1.0),
    "Rd_25C": ("Ea_Rd", 1.0),
    "Rk_25C": ("Ea_Rk", 1.0),  # v0.6.19.1, with the minutes branch
    "soc_a": ("Ea_soc", 1.0),
}
R_GAS = 8.314462618


def _row(f: _SetFit) -> tuple[float, ...]:
    """One temperature's own values as a row of the table (see ecm.BY_T_COLUMNS)."""
    v = f.values
    return (
        f.T_C + 273.15,
        v["R0_25C"],
        v["I0_25C"],
        v["gamma"],
        v["tau_ct"],
        v["Rm_25C"],
        v["tau_m"],
        v["Rd_25C"],
        v["tau_d"],
        v["soc_a"],
        v["soc_b"],
        v.get("Rk_25C", 0.0),
        v.get("tau_k", 300.0),
    )


# v0.9.2: which way each loss goes as the cell warms. Fitted one temperature at a time, a branch can come out
# larger at a warmer temperature than at a cooler one where the tests don't pin how the loss splits between the
# branches (the A123's middle branch: 7.3 mOhm at 25 degC, 11.3 at 35). Where that makes the cell's resistance
# rise as it warms (as it does on the A123 and the HG2, and no cell does), each loss is made to run one way
# through the temperatures, keeping as close as it can to the values fitted (least squares in log, values at the
# edge of their range counting a tenth). Where the total falls anyway, or rises by less than 3 %, the fit is left
# as it is.
MONOTONE_AFTER_S = 600.0  # the resistance compared: 10 minutes into a steady current, as the profiles show it
MONOTONE_RISE = 1.03  # a rise the step acts on (the A123's was 13 %, the HG2's 5 and 9 %)
MONOTONE = {"R0_25C": -1, "Rm_25C": -1, "Rd_25C": -1, "Rk_25C": -1, "I0_25C": +1}


def _isotonic(y: np.ndarray, w: np.ndarray, sign: int) -> np.ndarray:
    """The closest non-decreasing (sign +1) or non-increasing (-1) sequence to y, weighted (pool adjacent violators)."""
    v = list(sign * y)
    wt = list(w)
    size = [1] * len(v)
    i = 0
    while i < len(v) - 1:
        if v[i] > v[i + 1] + 1e-15:
            m = (v[i] * wt[i] + v[i + 1] * wt[i + 1]) / (wt[i] + wt[i + 1])
            v[i : i + 2], wt[i : i + 2], size[i : i + 2] = [m], [wt[i] + wt[i + 1]], [size[i] + size[i + 1]]
            i = max(i - 1, 0)
        else:
            i += 1
    out = np.concatenate([np.full(n, x) for x, n in zip(v, size)])
    return sign * out


def _R_after(model, ecm: ECM, T_K: float, cap: float) -> float:
    """The resistance the cell shows 10 minutes into a 1C discharge from half charge, at a held temperature T_K:
    (open-circuit voltage - voltage) / current, by the model's own replay (as the profiles show it, v0.9.0)."""
    t = np.arange(0.0, MONOTONE_AFTER_S + 1e-9, 10.0)
    soc = 0.5 - t / 3600.0
    V = model.simulate(ecm, t, np.full(t.size, cap), soc, np.full(t.size, T_K), h0=0.0)
    return float((ecm.ocv(float(soc[-1]), T_K) - V[-1]) / cap)


def _rises(model, fits: list[_SetFit], ecm: ECM, cap: float) -> bool:
    """Whether the cell's resistance at 1C, 10 minutes in, rises anywhere from one fitted temperature to the next
    warmer one, or at any 5 degC between them."""
    lo, hi = min(f.T_C for f in fits), max(f.T_C for f in fits)
    Ts = np.unique(np.r_[[f.T_C for f in fits], np.arange(5 * math.ceil(lo / 5), hi, 5.0)])
    R = [_R_after(model, ecm, T + 273.15, cap) for T in Ts]
    return any(b > a * MONOTONE_RISE for a, b in pairwise(R))


def _monotone(fits: list[_SetFit], model) -> dict[str, list]:
    """Each temperature's resistances made to fall (and I0 to rise) as the cell warms; in place, with what changed.
    Called only where the cell's resistance rises as it warms (``_rises``)."""
    order = sorted(range(len(fits)), key=lambda i: fits[i].T_C)
    changed: dict[str, list] = {}
    for name, sign in MONOTONE.items():
        if not all(name in fits[i].values for i in order):
            continue
        vp = model.param(name)
        y = np.log([max(fits[i].values[name], 1e-12) for i in order])
        w = np.array([0.1 if _at_edge(fits[i].values[name], vp) else 1.0 for i in order])
        z = _isotonic(y, w, sign)
        for i, a, b in zip(order, y, z):
            if abs(a - b) > 1e-9:
                new = float(np.clip(np.exp(b), vp.lo, vp.hi))
                changed.setdefault(name, []).append((round(fits[i].T_C, 1), fits[i].values[name], new))
                fits[i].values[name] = new
    return changed


def _laws_through(fits: list[_SetFit], model) -> list[ParamResult]:
    """Arrhenius laws through each temperature's own values (log value against 1/T), with 95% ranges.

    They carry the table beyond the coldest and warmest temperatures fitted,
    and show how far a single law would describe the cell. The slow branch's
    law uses only the temperatures with long tests.
    """
    from scipy import stats

    out = []
    for name, (law, sign) in ARRHENIUS.items():
        if name == "Rk_25C" and not getattr(model, "minutes", False):
            continue
        use = [f for f in fits if f.slow is not None] if name in ("Rd_25C", "Rk_25C") else fits
        # A value at the edge of its range was not determined by its tests: it does not set a law.
        vp = model.param(name)
        use = [f for f in use if not _at_edge(f.values[name], vp)]
        prm = model.param(law)
        if len(use) < 2:
            continue
        x = np.array([(1.0 / (f.T_C + 273.15) - 1.0 / T_REF) / R_GAS for f in use])
        y = np.log([max(f.values[name], 1e-6) for f in use])
        slope, icpt = np.polyfit(x, y, 1)
        Ea = float(np.clip(sign * slope, prm.lo, prm.hi))
        ci, note = None, ""
        if len(use) > 2:
            resid = y - (slope * x + icpt)
            se = math.sqrt(float(np.sum(resid**2)) / (len(use) - 2) / float(np.sum((x - x.mean()) ** 2)))
            q = float(stats.t.ppf(0.975, len(use) - 2))
            ci = (Ea - q * se, Ea + q * se)
            # How far the temperatures' own values sit off the line (a factor, at worst).
            off = float(np.exp(np.max(np.abs(resid))))
            if off > 1.25:
                note = f"the temperatures' own values sit up to {off:.2g}x off this law: the table follows them"
        else:
            note = "a law through two temperatures: not checked by a third"
        what = prm.what + " (through the temperatures' own values; used beyond the coldest and warmest)"
        out.append(ParamResult(law, "J/mol", Ea, "fitted", what, ci, None, note))
    return out


def _at_edge(v: float, p: Param) -> bool:
    return abs(v - p.lo) <= 1e-3 * max(abs(p.lo), 1e-9) or abs(v - p.hi) <= 1e-3 * abs(p.hi)


def _laws_only(model, values, ocv, V_max) -> ECM:
    return model.ecm(values, ocv, V_max)


def fit_cell(
    slow: TestRecord,
    pulses: TestRecord | None = None,
    steps: TestRecord | None = None,
    checks: list[TestRecord] | None = None,
    compare_ecm: tuple[str, ECM, float] | None = None,
    V_max: float | None = None,
    sets: list[TestSet] | None = None,
    check_soc0: list[float | None] | None = None,
    excess: bool = False,
    internal: tuple[float, float] | None = None,
    minutes: bool = False,
    progress=None,
) -> FitResult:
    """Fit the circuit model, at one temperature or several.

    slow: a slow full discharge (C/20) from full to the cut-off: the open-circuit voltage and capacity.
    pulses, steps: the tests at one temperature (see TestSet); or sets: the tests at several.
      A pulse (HPPC) test fits R0, the charge-transfer branch and the near-empty rise;
      steps with rests after them fit the slow branch (Rd, tau_d).
    checks: tests the fit does not see, predicted afterwards (a drive cycle, say); check_soc0, where each
      starts, if known (otherwise a rest in it, or its first voltage, anchors it).
    progress: called with (done, total) as each temperature is fitted, in each round (v0.15.1).
    compare_ecm: (name, ECM, capacity) of a model to predict the checks with too, such as a library cell's.

    With tests at several temperatures, each is first fitted on its own (its
    values at its temperature), straight lines through those (log value
    against 1/T) start the temperature laws, and a joint fit over every test,
    each replayed at its measured cell temperature, gives the model. With one,
    the temperature laws are the library NCR18650PF's, and the fitted cell
    file says so.
    """
    if sets is None:
        if pulses is None:
            raise ValueError("give the pulse test (pulses) or the tests by temperature (sets)")
        sets = [TestSet(pulses, steps)]
    elif pulses is not None or steps is not None:
        raise ValueError("give either pulses and steps, or sets, not both")
    multi = len(sets) > 1
    if multi and any(t.at_C is None for t in sets):
        raise ValueError("with tests at several temperatures, give each set its temperature (at_C)")
    long_at = [t.steps is not None or bool(t.discharges) or bool(t.cycles) for t in sets]
    have_steps = any(long_at)  # long tests (steps or discharges): the slow branch is fitted

    model = CircuitModel(internal, minutes)
    notes: list[str] = []
    if internal:
        notes.append(
            f"Each test is replayed at the cell's volume-average temperature: the logged surface plus "
            f"{internal[0]:.2f} K per watt of the model's heat, settling over {internal[1]:.0f} s (from the "
            "cell's size and radial conductivity), as studies run it."
        )
    ocv = ocv_from_slow_test(slow)
    cap = ocv.capacity_Ah
    notes += ocv.notes
    others = [t for t in sets if t.slow is not None and t.slow is not slow and t.slow.source != slow.source]
    if others and ocv.T_K is None:
        raise ValueError(f"{slow.source}: no cell temperature, so its curve can't be placed among those by temperature")
    curves = _curves_by_T(ocv, others, None, False)
    records = [slow, *(r for t in sets for r in (t.pulses, t.steps, *t.discharges, *t.cycles) if r is not None)]
    if V_max is None:
        V_max = round(float(max(np.max(r.voltage_V) for r in records)), 2)
        V_max = min(max(V_max, 3.4), 4.5)
    T_slow = T_REF
    if slow.temperature_C is not None and ocv.discharge_span is not None:
        a, b = ocv.discharge_span
        Ts = slow.temperature_C[a:b]
        if np.isfinite(Ts).any():
            T_slow = float(np.nanmedian(Ts)) + 273.15

    start = {p.name: p.start for p in model.params}
    if multi:  # each temperature's own values: no law inside one set
        start.update({p.name: 0.0 for p in model.temperature_params})
    anchors: dict[str, str] = {}
    fits: list[_SetFit] = []
    values = dict(start)
    laws: list[ParamResult] = []
    rows: tuple = ()
    hyst: tuple = ()
    starts: dict[int, dict[str, float]] = {}
    # In rounds: the open-circuit voltage needs the model's steady resistance (for the slow
    # test's own drop), the state of charge in each test needs the curve, and each stage of
    # the fit holds the others' values from the round before. Three rounds bring tests made
    # by a known cell to within a few percent (two left the slow branch 17% off).
    monotone_changes: dict[str, list] = {}
    lost: dict[str, int] = {}  # a round in which a temperature had no pulses at 20-95% SOC
    for rnd in range(ROUNDS):
        fits = []
        for t in sets:
            wins, step_wins = _windows(t, ocv, cap, anchors)
            if t.pulses is not None and not any(MID_SOC[0] <= w.soc0 <= MID_SOC[1] for w in wins):
                # v0.15.1.1: it used to go on, with nothing to fit the quick resistance to.
                lost[t.label() or "its temperature"] = rnd + 1
            v, nm, res, stages = _fit_one(model, ocv, starts.get(id(t), start), wins, step_wins, V_max)
            fits.append(_SetFit(t, wins, step_wins, v, nm, res, _median_T_C(wins), stages))
            starts[id(t)] = v
            if progress:
                progress(rnd * len(sets) + len(fits), ROUNDS * len(sets))
        if any(t.slow_charge is not None for t in sets):
            _fit_hysteresis(model, ocv, fits, cap, V_max)  # into each fit's values: the next round fits with it
        if multi:

            def table(fits=fits, ocv=ocv):
                # Each temperature's own values become a row; laws through them go beyond the coldest and warmest.
                laws = _laws_through(fits, model)
                values = {**min(fits, key=lambda f: abs(f.T_C - 25.0)).values, **{p.name: p.value for p in laws}}
                rows = tuple(_row(f) for f in fits)
                hyst = tuple(
                    (
                        f.T_C + 273.15,
                        f.values["hyst_G"],
                        f.values.get("hyst_rate", 20.0),
                        f.values.get("hyst_share", 0.0),
                    )
                    for f in fits
                    if f.values.get("hyst_G")
                )
                return laws, values, rows, hyst, model.ecm(values, ocv, V_max, by_T=rows, hyst=hyst)

            laws, values, rows, hyst, ecm0 = table()
            values.update({n: _law_value(ecm0, n, T_REF) for n in BASE_NAMES + _slow_names(model)})  # 25 degC values
        else:
            values = fits[0].values
            ecm0 = model.ecm(values, ocv, V_max)
        if excess and rnd < ROUNDS - 1:
            # v0.6.19: the branch between rounds, so the next round fits the slow branch (and the rest) with
            # it there. Fitted only at the end (v0.6.17), it came on top of a slow branch that had already
            # taken the same loss: on the LG HG2 the cold checks gained 17 % and the steps lost.
            e_round = model.ecm(values, ocv, V_max, by_T=rows, hyst=hyst if multi else None)
            e_x, _ = _fit_excess(model, e_round, fits, ocv, cap)
            model.excess_values = {k: getattr(e_x, k) for k in EXCESS_FIELDS}
        I_s = ocv.current_A
        R_ss = (
            ecm0.R0(T_slow)
            + ecm0.eta_ss(I_s, T_slow) / I_s
            + ecm0.Rm(T_slow)
            + ((ecm0.Rd(T_slow) + ecm0.Rk(T_slow)) if have_steps else 0.0)
        )
        ocv = ocv_from_slow_test(slow, R_ss, factor=lambda soc, e=ecm0, T=T_slow: e.soc_factor(soc, T))
        curves = _curves_by_T(ocv, others, ecm0, have_steps)
        if ecm0.hyst:
            _off_charge_branch(ocv, curves, ecm0, cap)

    if multi and _rises(model, fits, ecm0, cap):
        # v0.9.2: where the finished table's resistance rises as the cell warms, its losses made to fall, once, and
        # the table remade. Done in every round instead, a round's passing rise (the 280 Ah LFP's 20 to 25 degC slow
        # branch) set the fit on a worse course.
        monotone_changes = _monotone(fits, model)
        laws, values, rows, hyst, ecm0 = table(fits, ocv)
        values.update({n: _law_value(ecm0, n, T_REF) for n in BASE_NAMES + _slow_names(model)})
    ecm = model.ecm(values, ocv, V_max, by_T=rows, hyst=hyst if multi else None)
    excess_info = None
    if excess:  # v0.6.17: losses beyond the open-circuit curves' rate, to the cut-off
        ecm, excess_info = _fit_excess(model, ecm, fits, ocv, cap)
    correlated: list[tuple[str, str, float]] = []
    if multi:
        params = list(laws)
    else:
        f = fits[0]
        sizes = [w.k1 - w.k0 - 1 for w in f.wins]  # the kinetics stage: the pulses
        params, correlated = _uncertainty(model, f.names, f.values, f.res, sizes)
        params += _stage_params(model, f.values, f.stages.get("rise"))
        params += _slow_params(model, f.values, f.slow)
    if excess_info is not None:
        src = "fitted"
        for name, unit, v, what in (
            ("Rx_cold", "ohm", ecm.Rx_cold, f"excess polarisation at {ecm.T_x - 273.15:.1f} degC and empty"),
            ("Ea_x", "J/mol", ecm.Ea_x, "how the excess polarisation grows in the cold"),
            ("soc_x", "-", ecm.soc_x, "where the excess polarisation's rise is half way (SOC)"),
            ("w_x", "-", ecm.w_x, "how sharply it rises as the charge runs down (SOC)"),
            ("tau_x", "s", ecm.tau_x, "over how long the current that drives it is smoothed"),
        ):
            params.append(ParamResult(name, unit, v, src, what))
        params.append(
            ParamResult("I_x", "A", ecm.I_x, "data", "the excess polarisation's threshold: the slow tests' current")
        )
        notes.append(
            f"excess polarisation (v0.6.17) fitted on {excess_info['tests']} long tests and slow charges to the "
            f"cut-off: {1e3 * excess_info['rms_before']:.1f} -> {1e3 * excess_info['rms_after']:.1f} mV RMS on them"
        )
    params.append(ParamResult("capacity_Ah", "Ah", cap, "data", "capacity: the slow discharge's charge"))
    params.append(ParamResult("V_min", "V", ocv.V_min, "data", "discharge cut-off: where the slow discharge stopped"))
    params.append(ParamResult("V_max", "V", V_max, "data", "charge limit: the highest voltage in the tests"))
    for k, v in DEFAULT_TEMPERATURE_LAWS.items():
        if multi and any(p.name == k for p in laws):
            continue
        what = f"temperature behaviour ({k}): the library NCR18650PF's, not fitted"
        note = (
            "give long tests (steps, discharges or cycles) at two temperatures or more to fit it"
            if multi
            else "fitted from tests at several temperatures (see docs/FITTING.md)"
        )
        params.append(ParamResult(k, "J/mol", v, "default", what, note=note))

    # Errors on what the fit saw, with the model as fitted (with several temperatures: the table).
    errors: dict[str, dict] = {}
    per_temperature = []
    for f in fits:
        tag = f", {f.test.label()}" if multi else ""
        steps_only = [w for w in f.step_wins if w.kind == "step"]
        kin = "pulses" if f.test.pulses is not None else "changes in current"
        for label, ws in (
            (f"{kin} at 20-95% SOC", [w for w in f.wins if MID_SOC[0] <= w.soc0 <= MID_SOC[1]]),
            (f"{kin} below 20% SOC", [w for w in f.wins if w.soc0 < MID_SOC[0]]),
            ("steps at 20-95% SOC", [w for w in steps_only if MID_SOC[0] <= w.soc0 <= MID_SOC[1]]),
            ("steps below 20% SOC", [w for w in steps_only if w.soc0 < MID_SOC[0]]),
            ("discharges", [w for w in f.step_wins if w.kind == "discharge"]),
            ("drive cycles fitted on", [w for w in f.step_wins if w.kind == "cycle"]),
            ("slow charge at 10-95% SOC", [_charge_window(f.test, cap)] if f.test.slow_charge is not None else []),
        ):
            if not ws:
                continue
            r = _residuals_ecm(model, ecm, ws)
            rms, mx = _rms_mV(r)
            errors[label + tag] = {"rmse_mV": rms, "max_mV": mx, "samples": int(r.size), "parts": len(ws)}
        if multi:
            sizes = [w.k1 - w.k0 - 1 for w in f.wins]  # the kinetics stage: the pulses
            own_params, own_corr = _uncertainty(model, f.names, f.values, f.res, sizes)
            own_params += _stage_params(model, f.values, f.stages.get("rise"))
            own_params += _slow_params(model, f.values, f.slow)
            correlated += [(a, b, c) for a, b, c in own_corr if (a, b) not in {(x, y) for x, y, _ in correlated}]
            per_temperature.append(
                {
                    "at_C": f.test.at_C,
                    "cell_C": round(f.T_C, 1),
                    "pulses": len(f.wins),
                    # What the kinetic windows are: pulses, or the long tests' changes in current (v0.6.6).
                    "kinetics_from": "pulses" if f.test.pulses is not None else "changes in current",
                    "params": own_params,
                    "tau_m_from": (
                        f.stages.get("middle", "pulses")
                        if f.test.pulses is not None or f.stages.get("middle") == "long tests"
                        else "changes in current"
                    ),
                    "slow_capacity_Ah": next(
                        (c.capacity_Ah for c, t in zip(curves, others) if t is f.test),
                        cap if f.test.slow is not None else None,
                    ),
                    "law": {n: _law_value(_laws_only(model, values, ocv, V_max), n, f.T_C + 273.15) for n in ARRHENIUS},
                }
            )

    check_out, plot_checks = _checks(model, ecm, ocv, cap, checks or [], compare_ecm, check_soc0)

    wins_all = [w for f in fits for w in f.wins]
    steps_all = [w for f in fits for w in f.step_wins]
    validity = _validity(slow, ocv, wins_all, steps_all, multi)
    h = hysteresis_mV(ocv)
    if h is not None:
        notes.append(
            f"the slow charge and discharge differ by about {2 * h:.0f} mV beyond their drops (hysteresis): "
            "the curve follows the discharge, as the library's does"
        )
    if not have_steps:
        notes.append("no test with long steps and rests: the slow branch (Rd, tau_d) is not fitted")
    for name, rows_changed in (monotone_changes or {}).items():  # v0.9.2
        where = ", ".join(f"{a:g} degC {b:.3g} -> {c:.3g}" for a, b, c in rows_changed)
        what = "rise" if MONOTONE[name] > 0 else "fall"
        notes.append(
            f"{name.removesuffix('_25C')} made to {what} as the cell warms (fitted one temperature at a time, it didn't): {where}"
        )
    from_long = [f for f in fits if f.stages.get("middle") == "long tests"]
    if from_long:
        at = ", ".join(f"{f.T_C:.0f}" for f in from_long)
        kin = (
            "pulses"
            if all(f.test.pulses is not None for f in fits)
            else "kinetic windows (pulses, or changes in current)"
        )
        notes.append(
            f"the middle branch's time constant (tau_m) set by the long tests at {at} degC, where they fit "
            f"better that way and the {kin} still fit (elsewhere by the {kin})"
        )
    # v0.6.8: say plainly where the tests don't pin the split between the branches (two or more of a
    # temperature's branch values at the edge of their ranges); the total they give is still fitted.
    branch = ["I0_25C", "gamma", "tau_ct", "Rm_25C", "tau_m", "Rd_25C", "tau_d"]
    loose = [(f, [n for n in branch if _at_edge(f.values[n], model.param(n))]) for f in fits]
    loose = [(f, ns) for f, ns in loose if len(ns) >= 2]
    if loose:
        at = "; ".join(f"{round(f.T_C) + 0:d} degC ({', '.join(ns)})" for f, ns in loose)
        notes.append(
            f"the split between the branches is not pinned by these tests at {at}: those values sit at the edge "
            "of their ranges. The voltage and the 10 s DC resistance are fitted; take the branch values one by "
            "one with care (a pulse test pins them)"
        )
    for where, rnd in lost.items():
        notes.append(
            f"no pulses between {MID_SOC[0]:.0%} and {MID_SOC[1]:.0%} charge at {where} in round {rnd} of the fit: its "
            "resistance there is not to be trusted. Check the pulse test's first rest and the slow discharge, which "
            "set how full the cell is taken to be"
        )
    for rec in (*records, *(checks or [])):
        for w in rec.warnings:
            notes.append(f"{rec.source}: {w}")

    sims: dict[int, np.ndarray] = {}  # one replay per trace: windows from the long tests share theirs

    def sim(w: Window) -> np.ndarray:
        if id(w.trace) not in sims:
            sims[id(w.trace)] = w.trace.simulate(model, ecm)
        return w.model_V(sims[id(w.trace)])

    plot_data = {
        "ocv": ocv,
        "pulses": [(w, sim(w)) for w in fits[0].wins] if not multi else [],
        "steps": [(w, sim(w)) for w in fits[0].step_wins] if not multi else [],
        "pulses_by_T": {f.test.label(): [(w, sim(w)) for w in f.wins] for f in fits} if multi else {},
        "checks": plot_checks,
    }
    temps = sorted({f.test.at_C for f in fits if f.test.at_C is not None})
    return FitResult(
        ocv_curves=curves,
        model=model,
        ocv=ocv,
        ecm=ecm,
        params=params,
        capacity_Ah=cap,
        errors=errors,
        checks=check_out,
        validity=validity,
        correlated=correlated,
        notes=notes,
        records={
            "slow": [slow, *(t.slow for t in others)],
            "pulses": [t.pulses for t in sets if t.pulses is not None],
            "steps": [t.steps for t in sets if t.steps is not None],
            "checks": list(checks or []),
        },
        soc_anchors=anchors,
        settings={
            "pulse window": f"{PRE_S:g} s before each pulse to {POST_S:g} s after",
            "kinetics fitted on": f"pulses at {MID_SOC[0]:.0%}-{MID_SOC[1]:.0%} SOC, then the near-empty rise on all"
            + (
                f"; with no pulse test (at {', '.join(t.label() or 'its temperature' for t in sets if t.pulses is None)}), "
                f"on the discharges' and cycles' changes in current of {STEP_C:g}C or more from one sample to the "
                f"next, each from {PRE_S:g} s before to {LOAD_S:g} s after, at {MID_SOC[0]:.0%}-{MID_SOC[1]:.0%} SOC"
                if any(t.pulses is None for t in sets)
                else ""
            ),
            "temperature behaviour": (
                "Arrhenius laws fitted jointly over tests at "
                + ", ".join(f"{x:g}" for x in temps)
                + " degC, each replayed at its measured cell temperature; the time constants, gamma and soc_b "
                "do not change with temperature, as in PackTherm's model"
                if multi
                else "the library NCR18650PF's (not fitted at one temperature)"
            ),
            "uncertainty": (
                "95% ranges counting each pulse and step as one piece of evidence (cluster-robust): they show how "
                "far the tests disagree, not a guarantee; a value the tests barely touch is flagged"
            ),
        },
        plot_data=plot_data,
        temperatures=temps,
        per_temperature=per_temperature,
    )


def _stage_params(model, values, stage) -> list[ParamResult]:
    """Values fitted in a stage of their own, with ranges from it."""
    if stage is None:
        return []
    nms, res, wins = stage
    out, _ = _uncertainty(model, nms, values, res, [w.k1 - w.k0 - 1 for w in wins])
    return out


def _slow_params(model, values, stage) -> list[ParamResult]:
    """The slow branch's values, with ranges from its own stage (fitted on long tests), or marked not fitted."""
    if stage is None:
        out = []
        for nme in _slow_names(model):
            prm = model.param(nme)
            out.append(
                ParamResult(
                    nme, prm.unit, values[nme], "not fitted", prm.what, note="a starting value: give a steps test"
                )
            )
        return out
    nms, res, wins = stage
    out, _ = _uncertainty(model, nms, values, res, [w.k1 - w.k0 - 1 for w in wins])
    for p in out:
        p.what += " (fitted on the long tests: steps and discharges)"
    return out


def _law_value(ecm: ECM, name: str, T: float) -> float:
    """A value as the fitted laws give it at temperature T (what each temperature's own fit is compared with)."""
    return {
        "R0_25C": lambda: ecm.R0(T),
        "I0_25C": lambda: ecm.I0(T),
        "Rd_25C": lambda: ecm.Rd(T),
        "Rm_25C": lambda: ecm.Rm(T),
        "tau_m": lambda: ecm.tau_m_at(T),
        "soc_a": lambda: ecm.soc_factor(0.0, T) - 1.0,
        "gamma": lambda: ecm.gamma_at(T),
        "tau_ct": lambda: ecm.tau_ct_at(T),
        "tau_d": lambda: ecm.tau_d_at(T),
        "Rk_25C": lambda: ecm.Rk(T),
        "tau_k": lambda: ecm.tau_k_at(T),
        "soc_b": lambda: ecm.soc_b,
    }[name]()


def _checks(model, ecm, ocv, cap, checks, compare_ecm, soc0s=None):
    """Tests the fit never saw: replayed with their measured cell temperature, voltage against measured."""
    check_out, plot_checks = [], []
    soc0s = list(soc0s or []) + [None] * len(checks)
    for rec, soc0 in zip(checks, soc0s):
        if soc0 == "end":  # v0.6.17: counted back from a test that ends full
            soc0 = start_soc_from_end(rec, cap, ecm.V_max)
        row = {"file": rec.source}
        soc_c, how = track_soc(rec, ocv, cap, soc0=soc0)
        I = interval_current(rec)
        T = temperature_K(rec)
        Vm = model.simulate(ecm, rec.t, I, soc_c, T, rec.current_A)
        # Down to the knee near empty, as the fit scores its long tests; the whole record beside it.
        knee = ocv.V_min + KNEE_SHARE * (ocv.V_top - ocv.V_min)
        use = (rec.voltage_V > knee)[1:]
        r_all = (Vm - rec.voltage_V)[1:]
        r = r_all[use] if use.any() else r_all
        row["rmse_mV"], row["max_mV"] = _rms_mV(r)
        row["rmse_whole_mV"] = _rms_mV(r_all)[0]
        row["cell_C"] = round(float(np.median(T)) - 273.15, 1)
        row["soc_start"] = float(soc_c[0])
        row["anchored"] = how
        plot = {"file": rec.source, "t": rec.t, "V": rec.voltage_V, "fit": Vm}
        if compare_ecm is not None:
            name, lib, lib_cap = compare_ecm
            lib_curve = OCVCurve(np.array(lib.ocv_soc), np.array(lib.ocv_V), lib_cap, lib.V_min, 0, 0, "library")
            soc_l, _ = track_soc(rec, lib_curve, lib_cap, soc0=soc0)
            Vl = model.simulate(lib, rec.t, I, soc_l, T, rec.current_A)
            rl_all = (Vl - rec.voltage_V)[1:]
            rl = rl_all[use] if use.any() else rl_all
            row["compare"] = name
            row["compare_rmse_mV"], row["compare_max_mV"] = _rms_mV(rl)
            plot["compare"], plot["compare_name"] = Vl, name
        check_out.append(row)
        plot_checks.append(plot)
    return check_out, plot_checks


def _uncertainty(model, names, values, res, sizes: list[int]) -> tuple[list[ParamResult], list[tuple[str, str, float]]]:
    """95% ranges and correlations, counting each window (a pulse, a step) as one piece of evidence.

    The usual ranges from a least-squares fit assume every sample's error is
    independent noise. Here they are not: what is left after a fit like this
    is mostly the model's own misfit, the same shape through a whole pulse.
    Treated as independent, ten thousand samples would claim a precision the
    tests cannot give (on noise-free test data, every true value fell outside
    those ranges). So the covariance is the cluster-robust ("sandwich") one,
    with each window a cluster: the spread is how far the windows disagree.
    """
    J = res.jac
    p = J.shape[1]
    r = res.fun
    try:
        B = np.linalg.pinv(J.T @ J)
        M = np.zeros((p, p))
        a = 0
        for m in sizes:
            g = J[a : a + m].T @ r[a : a + m]
            M += np.outer(g, g)
            a += m
        G = len(sizes)
        cov = B @ M @ B * (G / max(G - p, 1))
    except np.linalg.LinAlgError:  # pragma: no cover
        cov = np.full((p, p), np.nan)
    sd = np.sqrt(np.clip(np.diag(cov), 0, None))
    with np.errstate(invalid="ignore", divide="ignore"):
        corr = cov / np.outer(sd, sd)
    out = []
    for i, nme in enumerate(names):
        prm = model.param(nme)
        v = values[nme]
        if not np.isfinite(sd[i]) or (prm.lo > 0 and sd[i] > 5):  # a range of more than e^10: the tests do not pin it
            ci, rel = None, None
        elif prm.lo > 0:  # fitted in logs: a multiplicative range
            ci = (v * math.exp(-1.96 * sd[i]), v * math.exp(1.96 * sd[i]))
            rel = float(sd[i])
        else:
            sd_i = sd[i] * prm.scale
            ci = (v - 1.96 * sd_i, v + 1.96 * sd_i)
            rel = float(sd_i / abs(v)) if v else None
        ci = None if ci is None else (float(ci[0]), float(ci[1]))
        note = ""
        if ci is None:
            note = "not determined by these tests: no usable range"
        elif rel is not None and rel > 0.5:
            note = "poorly determined by these tests"
        at_bound = abs(v - prm.lo) <= 1e-3 * max(abs(prm.lo), 1e-12) or abs(v - prm.hi) <= 1e-3 * abs(prm.hi)
        if at_bound:
            note = "at the edge of its allowed range: not determined by these tests"
        out.append(ParamResult(nme, prm.unit, v, "fitted", prm.what, ci, rel, note))
    pairs = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            if np.isfinite(corr[i, j]) and abs(corr[i, j]) > 0.95:
                pairs.append((names[i], names[j], float(corr[i, j])))
    return out, pairs


def _validity(
    slow: TestRecord, ocv: OCVCurve, wins: list[Window], step_wins: list[Window], multi: bool = False
) -> dict:
    """What the fit saw: the cell temperatures in the parts it used, the state of charge and rates of its pulses."""
    temps = [w.trace.T_K[w.k0 : w.k1] - 273.15 for w in (*wins, *step_wins)]
    if slow.temperature_C is not None and ocv.discharge_span is not None:
        a, b = ocv.discharge_span
        temps.append(slow.temperature_C[a:b])
    T = np.concatenate(temps) if temps else np.zeros(0)
    T = T[np.isfinite(T)]
    dis = [w.c_rate for w in wins if w.kind != "load" and w.c_rate > 0]
    chg = [-w.c_rate for w in wins if w.kind != "load" and w.c_rate < 0]
    # A change in current (no pulse test) can hold both: its peak each way, where it has one of 0.05C or more,
    # over 30 s as a study's check of the range takes it (electrothermal.check_fitted_range).
    for w in wins:
        if w.kind == "load":
            i = w.trace.now[w.k0 : w.k1] / ocv.capacity_Ah
            n = max(1, min(i.size, round(30.0 / float(np.median(np.diff(w.t))))))
            i = np.convolve(i, np.ones(n) / n, mode="valid")
            dis += [float(i.max())] if i.max() >= 0.05 else []
            chg += [float(-i.min())] if i.min() <= -0.05 else []
    ends = [float(e.trace.soc[e.k1 - 1]) for e in (w.to_end() for w in step_wins)]
    return {
        "temperature_C": [round(float(T.min()), 1), round(float(T.max()), 1)] if T.size else None,
        # Down to where the pulses start, or the long tests end (to their end, past the knee), if lower.
        "soc": [round(min([w.soc0 for w in wins] + ends), 3), round(float(max(w.soc0 for w in wins)), 3)],
        "discharge_C": [round(float(min(dis)), 2), round(float(max(dis)), 2)] if dis else None,
        "charge_C": [round(float(min(chg)), 2), round(float(max(chg)), 2)] if chg else None,
        "pulse_s": round(float(np.median([w.t[-1] - w.t[0] for w in wins])), 1),
        "note": (
            "the tests covered these; outside them the model is extrapolating"
            + (
                " (beyond the coldest and warmest, by the fitted laws)."
                if multi
                else ". One temperature only: the temperature behaviour is not fitted."
            )
        ),
    }


def replace_ocv(ecm: ECM, ocv: OCVCurve) -> ECM:  # used by tests
    return replace(ecm, ocv_soc=tuple(ocv.soc), ocv_V=tuple(ocv.V))
