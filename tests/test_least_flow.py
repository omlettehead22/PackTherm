"""The least flow each pick passes at (v0.7.5): a bisection in log flow at worst-case resistance."""

import pandas as pd
import pytest

from packtherm.module_design import FLOW_FLOOR, FLOW_STEPS, ModuleDesign, design_of_row, least_flows


def _table():
    rows = [
        {"topology": "air", "flow_g_s_per_cell": 1.6, "chilled": False, "inlet_C": 35.0, "filler": "none",
         "gap_mm": 2.0, "robust": True, "aux_energy_pct": 0.4, "T_peak_worst_C": 43.0},
        {"topology": "bottom", "flow_g_s_per_cell": 0.54, "chilled": True, "inlet_C": 15.0, "filler": "RT42",
         "gap_mm": 2.0, "robust": True, "aux_energy_pct": 1.2, "T_peak_worst_C": 40.0},
        {"topology": "none", "flow_g_s_per_cell": 0.0, "chilled": False, "inlet_C": 35.0, "filler": "RT42",
         "gap_mm": 2.0, "robust": True, "aux_energy_pct": 0.0, "T_peak_worst_C": 44.0},
    ]  # fmt: skip
    return pd.DataFrame(rows)


def _picks(t):
    return {"lightest": t.loc[0], "lowest_energy": t.loc[2], "balanced": t.loc[1]}


def test_a_row_gives_back_its_design():
    t = _table()
    assert design_of_row(t.loc[0]) == ModuleDesign("air", 1.6, None, None, 2.0)
    assert design_of_row(t.loc[1], 0.3) == ModuleDesign("bottom", 0.3, 15.0, "RT42", 2.0)


def test_the_bisection_finds_the_least_flow():
    need = {"air": 0.61, "bottom": 0.2}  # what each passes at, unknown to the search
    asked = []

    def probe(ds):
        asked.append(len(ds))
        return [{"feasible": d.flow_g_s >= need[d.topology], "aux_energy_pct": d.flow_g_s, "T_peak_C": 45.0}
                for d in ds]  # fmt: skip

    t = _table()
    least_flows(t, _picks(t), probe)
    for i, topo in ((0, "air"), (1, "bottom")):
        f = t.at[i, "flow_min_g_s_per_cell"]
        assert need[topo] <= f <= need[topo] * 1.05  # passes, and within about 4 % of the least
        assert t.at[i, "aux_min_pct"] == f and t.at[i, "T_peak_min_flow_C"] == 45.0
    assert pd.isna(t.at[2, "flow_min_g_s_per_cell"])  # no flow to look for
    assert asked == [2] * (FLOW_STEPS + 1)  # the floor, then the halvings: both picks side by side


def test_passing_at_the_floor_ends_the_search():
    t = _table()
    least_flows(t, _picks(t), lambda ds: [{"feasible": True, "aux_energy_pct": 0.0, "T_peak_C": 30.0} for _ in ds])
    assert t.at[0, "flow_min_g_s_per_cell"] == pytest.approx(1.6 * FLOW_FLOOR)


def test_only_its_own_flow_passing_keeps_the_worst_case_recheck():
    t = _table()
    least_flows(t, _picks(t), lambda ds: [{"feasible": False, "aux_energy_pct": 9.0, "T_peak_C": 50.0} for _ in ds])
    assert t.at[0, "flow_min_g_s_per_cell"] == 1.6
    assert t.at[0, "aux_min_pct"] == 0.4 and t.at[0, "T_peak_min_flow_C"] == 43.0


def test_a_fragile_pick_is_not_searched():
    t = _table()
    t.loc[0, "robust"] = False
    least_flows(t, _picks(t), lambda ds: [{"feasible": True, "aux_energy_pct": 0.0, "T_peak_C": 30.0} for _ in ds])
    assert pd.isna(t.at[0, "flow_min_g_s_per_cell"])
