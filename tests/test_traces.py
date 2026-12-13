"""Inside the picks (v0.9.1): each design's run over time and its temperature field at the peak."""

import json

import numpy as np
import pytest

from packtherm.cells import CELLS, LG_M50
from packtherm.design import DutyCycle, Requirements
from packtherm.module_design import ModuleDesign, ModuleStudy, evaluate_module_design, run_module_study
from packtherm.report import plot_pick_traces

DUTY = DutyCycle.constant(1.0, "discharge", soc0=1.0, soc_limits=(0.5, 1.0), rest_after_s=1800)


def study(cell=LG_M50, **kw):
    base = {"topologies": ("none", "air", "ribbon"), "air_flows_g_s": (0.3,), "coolant_flows_g_s": (0.05,), "dt": 4.0}
    base.update(kw)
    return ModuleStudy(cell, DUTY, Requirements(T_env_C=25.0), **base)


def nums(xs):
    return np.array([np.nan if x is None else x for x in xs], float)


@pytest.mark.parametrize(
    ("topology", "flow", "filler", "axis"),
    [("bottom", 0.05, None, "height_mm"), ("ribbon", 0.05, "RT31", "angle_deg"), ("air", 0.3, None, None)],
)
def test_trace_matches_the_row(topology, flow, filler, axis):
    s = study(topologies=(topology,))
    row = evaluate_module_design(s, ModuleDesign(topology, flow, None, filler), trace=True)
    tr = row["trace"]
    json.dumps(tr, allow_nan=False)
    ser, f = tr["series"], tr["field"]
    assert len(ser["t_min"]) <= 245 and len(ser["t_min"]) == len(ser["T_hot_C"]) == len(ser["C_rate"])
    # the hottest point over the run is the row's interior peak, kept at its moment
    assert np.nanmax(nums(ser["T_hot_C"])) == pytest.approx(row["T_peak_interior_C"], abs=0.01)
    assert np.nanmax(nums(ser["C_rate"])) == pytest.approx(1.0, abs=1e-3)
    assert "T_coolant_C" in ser and "T_inlet_hot_C" in ser
    assert ("pcm_melted" in ser) == bool(filler)
    assert f["axis"] == axis and len(f["T_C"]) == len(f["y"]) and len(f["T_C"][0]) == len(f["x_mm"])
    cell = [i for i, g in enumerate(f["region"]) if g == "cell"]
    field_max = max(max(nums(layer)[cell]) for layer in f["T_C"])
    # the field is taken when the cell is hottest anywhere: at or above its hottest top or surface point
    assert field_max >= row["T_peak_interior_C"] - 0.05
    assert 0 < f["t_min"] <= ser["t_min"][-1]


def test_flat_cell_field_runs_through_the_thickness():
    s = study(CELLS["CALB"], topologies=("bottom",))
    tr = evaluate_module_design(s, ModuleDesign("bottom", 0.5, None, None), trace=True)["trace"]
    assert tr["field"]["across"] == "thickness" and tr["field"]["axis"] == "height_mm"
    assert tr["field"]["x_mm"][-1] < CELLS["CALB"].thickness * 1e3  # half the cell, from its middle plane


def test_without_trace_rows_are_as_before():
    s = study(topologies=("air",))
    assert "trace" not in evaluate_module_design(s, ModuleDesign("air", 0.3))


def test_picks_keep_their_traces_and_draw(tmp_path):
    r = run_module_study(study(), workers=1)
    assert r.picks and set(r.traces) == set(r.picks)
    assert "trace" not in r.table.columns
    for k, p in r.picks.items():
        assert np.nanmax(nums(r.traces[k]["series"]["T_hot_C"])) == pytest.approx(p["T_peak_interior_C"], abs=0.01)
    assert plot_pick_traces(r, tmp_path / "p.png") is not None and (tmp_path / "p.png").stat().st_size > 20_000


def test_engine_keeps_traces_at_nominal_only():
    from packtherm import browser

    doc = json.dumps(
        {
            "packtherm_study": 1,
            "cell": "M50",
            "mode": "fast",
            "duty": {"type": "constant", "c_rate": 1},
            "design_space": {"topologies": ["air"], "fillers": ["none"], "air_flows_g_s": [0.3]},
        }
    )
    assert "trace" in json.loads(browser.evaluate(doc, 0))
    assert "trace" not in json.loads(browser.evaluate(doc, 0, True))


def test_geometry_for_the_3d_view():
    """v0.10: each trace says what the design looks like, and the ribbon and fins widen the gap as the model does."""
    from packtherm.module_design import module_geometry

    s = study(topologies=("ribbon", "air", "bottom"))
    g = module_geometry(s, ModuleDesign("ribbon", 0.05, None, "RT31", 2.0))
    assert g["shape"] == "can" and g["diameter_mm"] == pytest.approx(LG_M50.diameter * 1e3)
    assert g["packing"] == "hex" and g["filler"] == "RT31" and g["flows"]
    assert g["gap_mm"] == pytest.approx(3.5) and g["pitch_mm"] == pytest.approx(LG_M50.diameter * 1e3 + 3.5)
    assert g["cooling"]["topology"] == "ribbon" and g["cooling"]["ribbon_mm"] == 2.5
    assert module_geometry(s, ModuleDesign("none", 0.0, None, "RT31"))["flows"] is False
    f = study(CELLS["CALB"], topologies=("fins",))
    g = module_geometry(f, ModuleDesign("fins", 0.5, None, None, 2.0))
    assert g["shape"] == "flat" and g["packing"] == "stack" and g["cooling"]["fin_mm"] == 1.0
    assert g["width_mm"] == pytest.approx(CELLS["CALB"].width * 1e3) and g["cooling"]["plate_mm"] > 0
    tr = evaluate_module_design(s, ModuleDesign("air", 0.3), trace=True)["trace"]
    json.dumps(tr["module"], allow_nan=False)
    assert tr["module"]["cooling"] == {"topology": "air"}


@pytest.mark.parametrize(("topology", "flow", "layers"), [("bottom", 0.05, None), ("ribbon", 0.05, None), ("air", 0.3, 1)])
def test_the_run_over_time_for_the_3d_view(topology, flow, layers):
    """v0.10.1: the four places' runs over the event, and the field across the outlet cell over it."""
    s = study(topologies=(topology,))
    row = evaluate_module_design(s, ModuleDesign(topology, flow, None, None), trace=True)
    tr = row["trace"]
    json.dumps(tr, allow_nan=False)
    ser, ev = tr["series"], tr["event_min"]
    t = nums(ser["t_min"])
    assert ev == pytest.approx(DUTY.event_duration() / 60.0, abs=0.01)
    during, after = t <= ev + 1e-6, t > ev + 0.5
    assert during.sum() >= 60  # the event's own moments (v0.10.1)
    # every place's peak over its run is the row's own value
    for key, col in (("T_inlet_hot_C", "T_peak_inlet_C"), ("T_edge_hot_C", "T_peak_edge_outlet_C"), ("T_edge_inlet_hot_C", "T_peak_edge_inlet_C")):
        v = nums(ser[key])
        assert np.isfinite(v[during]).all(), key
        assert np.isnan(v[after]).all(), key  # run over the event only
        assert np.nanmax(v) == pytest.approx(row[col], abs=0.6), key  # sampled, so within a step's warming
    fr = tr["field"]["frames"]
    n_layers = len(tr["field"]["T_C"])
    assert 2 <= len(fr["t_min"]) <= 16 and len(fr["T_C"]) == len(fr["t_min"])
    assert fr["t_min"][0] == 0.0 and fr["t_min"][-1] <= ev + 1e-6
    assert len(fr["x_mm"]) <= 32 and fr["x_mm"][0] == tr["field"]["x_mm"][0] and fr["x_mm"][-1] == tr["field"]["x_mm"][-1]
    assert set(fr["x_mm"]) <= set(tr["field"]["x_mm"])  # points of the field, not new ones
    assert all(len(f) == n_layers and all(len(row_) == len(fr["x_mm"]) for row_ in f) for f in fr["T_C"])
    if layers:
        assert n_layers == layers
    # each frame's hottest cell point never passes the run's peak
    peak = max(x for lay in tr["field"]["T_C"] for x in lay if x is not None)
    assert max(x for f in fr["T_C"] for lay in f for x in lay if x is not None) <= peak + 0.1


def test_no_edge_series_without_edge_cells():
    s = study(topologies=("bottom",), edge_cells=False)
    tr = evaluate_module_design(s, ModuleDesign("bottom", 0.05, None, None), trace=True)["trace"]
    assert "T_edge_hot_C" not in tr["series"] and "T_inlet_hot_C" in tr["series"]
