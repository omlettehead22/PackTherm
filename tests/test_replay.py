"""The batch replay (v0.15.1) gives the sample-by-sample loop's voltages, whatever part of the model is on."""

from dataclasses import replace

import numpy as np
import pytest

from packtherm.ecm import ECM
from packtherm.fitting import replay as rp
from packtherm.fitting.circuit import CircuitModel, Trace

S = np.linspace(0, 1, 101)
V = 3.0 + 1.1 * S + 0.15 * np.tanh((S - 0.1) * 12)
BASE = ECM(
    ocv_soc=tuple(S), ocv_V=tuple(V), R0_25C=0.014, Ea_R0=9e3, I0_25C=6.0, Ea_I0=42e3, gamma=1.7, tau_ct=1.3,
    Rd_25C=0.011, tau_d=700.0, soc_a=1.4, soc_b=0.07, Ea_soc=18e3, Ea_Rd=27e3, Rm_25C=0.006, tau_m=28.0, Ea_Rm=25e3,
)  # fmt: skip
# T, R0, I0, gamma, tau_ct, Rm, tau_m, Rd, tau_d, soc_a, soc_b, Rk, tau_k
ROWS = (
    (258.0, 0.040, 0.4, 2.4, 2.9, 0.050, 60.0, 0.080, 1500.0, 2.5, 0.12, 0.03, 400.0),
    (273.0, 0.022, 1.6, 2.0, 1.9, 0.020, 41.0, 0.030, 1000.0, 1.9, 0.09, 0.0, 300.0),
    (298.0, 0.014, 6.0, 1.7, 1.3, 0.006, 28.0, 0.011, 700.0, 0.0, 0.07, 0.01, 250.0),
    (313.0, 0.012, 12.0, 1.5, 0.9, 0.004, 22.0, 0.008, 600.0, 1.0, 0.06, 0.01, 200.0),
)
CURVES = tuple((T, tuple(S), tuple(V + d * (1 - S))) for T, d in ((263.0, -0.05), (283.0, -0.02), (298.0, 0.0)))
CASES = {
    "one temperature": BASE,
    "follows the kinetics": replace(BASE, Ea_Rd=None, Ea_Rm=None, Rk_25C=0.01, Ea_Rk=None),
    "warms inside": replace(BASE, Rth_int=1.6, tau_int=45.0),
    "table": replace(BASE, by_T=ROWS),
    "table, warms": replace(BASE, by_T=ROWS, Rth_int=1.6, tau_int=45.0),
    "curves by temperature": replace(BASE, by_T=ROWS, ocv_by_T=CURVES, Rth_int=1.0, tau_int=60.0),
    "hysteresis": replace(BASE, hyst=((273.0, 0.05, 30.0, 0.3), (298.0, 0.03, 20.0, 0.25)), Rth_int=1.0, tau_int=60.0),
    "hysteresis, old rows": replace(BASE, hyst=((298.0, 0.03, 20.0),)),
    "excess": replace(BASE, by_T=ROWS, Rx_cold=0.3, Ea_x=60e3, soc_x=0.3, w_x=0.06, tau_x=250.0, I_x=0.15, T_x=258.0,
                      Rth_int=1.6, tau_int=45.0),
}  # fmt: skip


def trace(seed, n=900, steady=False, top_A=5.0, T_min=262.0):
    r = np.random.default_rng(seed)
    t = np.cumsum(r.choice([0.1, 1.0, 1.0, 10.0, 200.0], n))
    now = np.repeat(r.choice([0.0, 3.0, 9.0, -4.0, top_A], n // 30 + 1), 30)[:n]
    mean = 0.5 * (now + np.concatenate([[now[0]], now[:-1]]))
    soc = np.linspace(1.0 if seed % 2 else 0.6, -0.02, n)
    T = T_min + 12 * (seed % 5) + np.cumsum(r.normal(0, 0.05, n))
    return Trace(t, mean, soc, T, np.zeros(n), now, steady)


def loop(ecm, tr):
    return CircuitModel().simulate_loop(ecm, tr.t, tr.current, tr.soc, tr.T_K, tr.now, tr.steady_start)


@pytest.mark.parametrize("case", CASES)
def test_a_batch_gives_the_loops_voltages(case):
    traces = [trace(i, steady=i % 3 == 0) for i in range(6)] + [trace(9, n=1), trace(10, n=2)]
    batch = rp.Batch(traces)
    assert rp.replay(CASES[case], batch)[1].size == 0  # it settled: the loop was not needed
    for _ in range(2):  # again, from where the first left the warming
        got = CircuitModel().simulate_many(CASES[case], batch)
        want = np.concatenate([loop(CASES[case], tr) for tr in traces])
        assert np.max(np.abs(got - want)) < 1e-8


def test_a_trace_that_does_not_settle_goes_through_the_loop():
    e = CASES["table, warms"]
    traces = [trace(1), trace(0, top_A=60.0, T_min=245.0), trace(3)]  # 20C on a frozen cell
    batch = rp.Batch(traces)
    assert list(rp.replay(e, batch)[1]) == [1]
    want = np.concatenate([loop(e, tr) for tr in traces])
    assert np.max(np.abs(CircuitModel().simulate_many(e, batch) - want)) < 1e-8


def test_one_trace_and_its_start(monkeypatch):
    e = CASES["hysteresis"]
    tr = trace(3)
    m = CircuitModel()
    for h0 in (None, 0.0, 1.0):
        a = m.simulate(e, tr.t, tr.current, tr.soc, tr.T_K, tr.now, h0=h0)
        b = m.simulate_loop(e, tr.t, tr.current, tr.soc, tr.T_K, tr.now, h0=h0)
        assert np.max(np.abs(a - b)) < 1e-8
    # when the warming does not settle, the loop answers
    monkeypatch.setattr(rp, "MAX_REPEATS", 1)
    a = m.simulate(CASES["warms inside"], tr.t, tr.current, tr.soc, tr.T_K, tr.now)
    assert np.array_equal(a, loop(CASES["warms inside"], tr))


def test_a_stage_with_no_windows_scores_nothing():
    """The 280 Ah LFP has no pulses at 20-95% SOC at one temperature: its stage leaves the values alone."""
    from packtherm.fitting.circuit import _residuals_ecm

    assert _residuals_ecm(CircuitModel(), BASE, []).size == 0


def test_small_steps_are_seen_whatever_was_replayed_before():
    """A slope from a 1e-8 step, as the hysteresis rate's fit takes it, is the loop's: no trace of the last replay."""
    tr = trace(2)
    m, batch = CircuitModel(), rp.Batch([tr])
    e = replace(CASES["hysteresis"], hyst=((298.0, 0.03, 20.0, 0.25),))
    step = replace(e, hyst=((298.0, 0.03, 20.0 * (1 + 4.5e-8), 0.25),))
    m.simulate_many(replace(e, R0_25C=0.03), batch)  # somewhere else first
    a = (m.simulate_many(step, batch) - m.simulate_many(e, batch)) / 4.5e-8
    b = (loop(step, tr) - loop(e, tr)) / 4.5e-8
    assert np.max(np.abs(b)) > 1e-4 and np.max(np.abs(a - b)) < 1e-3 * np.max(np.abs(b))
