"""The minutes branch (v0.6.19.1): a third RC branch between the middle branch's seconds and the slow branch's hours."""

from dataclasses import replace

import numpy as np
import pytest

from packtherm.cells import A123_26650, get_cell
from packtherm.ecm import BY_T_COLUMNS, BY_T_COLUMNS_0619, ECMState
from packtherm.fitting.cellfile import ecm_doc, ecm_from_doc
from packtherm.fitting.circuit import MINUTES_TAU, CircuitModel


def _on(ecm, Rk=0.03, tau=400.0):
    rows = tuple(r[: len(BY_T_COLUMNS_0619)] + (Rk, tau) for r in ecm.by_T)
    return replace(ecm, Rth_int=0.0, Rk_25C=Rk, tau_k=tau, Ea_Rk=30e3, by_T=rows)


def test_off_in_every_shipped_cell_and_old_rows_read_with_it_off():
    for key in ("HG2", "30T", "A123"):
        e = get_cell(key).ecm
        assert e.Rk_25C == 0.0 and e.Rk(253.15) == 0.0
        assert all(len(r) == len(BY_T_COLUMNS) and r[11] == 0.0 for r in e.by_T)


def test_replay_and_study_stepping_agree_with_it_on():
    x = _on(A123_26650.ecm)
    t = np.arange(0.0, 3600.0, 5.0)
    I = np.where((t // 600) % 2 == 0, 1.0, 0.0)
    soc = 0.8 - np.concatenate([[0.0], np.cumsum(I[1:] * np.diff(t))]) / 3600 / A123_26650.capacity_Ah
    T = np.full(t.size, 283.15)
    V_fit = CircuitModel().simulate(x, t, I, soc, T, I)
    st, V_step = ECMState(), [V_fit[0]]
    for k in range(1, t.size):
        st.apply(x, float(I[k]), float(soc[k]), 283.15, float(t[k] - t[k - 1]))
        V_step.append(st.step(x, float(I[k]), float(soc[k]), 283.15, 0.0)[0])
    assert np.allclose(V_fit[1:], V_step[1:], atol=1e-9)
    off = CircuitModel().simulate(_on(A123_26650.ecm, Rk=0.0), t, I, soc, T, I)
    # 1 A for 10 minutes into a 400 s branch: most of Rk x 1 A (the rise near empty adds under 1 %).
    gap = off - V_fit
    assert 0.6 * x.Rk(283.15) < gap.max() <= x.Rk(283.15) * 1.02  # times the rise near empty, about 1


def test_the_three_ranges_do_not_overlap_when_on():
    on, off = CircuitModel(minutes=True), CircuitModel()
    tm, tk, td = (on.param(n) for n in ("tau_m", "tau_k", "tau_d"))
    assert tm.hi <= tk.lo and tk.hi <= td.lo and (tk.lo, tk.hi) == MINUTES_TAU
    assert off.param("tau_d").lo == 120.0 and not any(p.name == "Rk_25C" for p in off.params)


def test_cell_file_writes_it_only_when_used():
    from importlib import resources

    import yaml

    doc = yaml.safe_load((resources.files("packtherm") / "data" / "lg_hg2_fitted.yaml").read_text())
    base = ecm_from_doc(doc)
    plain = ecm_doc(base)
    assert plain["by_temperature"]["columns"] == list(BY_T_COLUMNS_0619) and "minutes_branch" not in plain
    used = ecm_doc(_on(base))
    assert used["by_temperature"]["columns"] == list(BY_T_COLUMNS)
    assert used["minutes_branch"]["tau_k"] == pytest.approx(400.0)
    doc["model"]["ecm"] = used
    back = ecm_from_doc(doc)
    assert back.Rk_25C == pytest.approx(0.03) and back.Rk(298.15) > 0
