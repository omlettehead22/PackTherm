"""The module model against published cooling tests (validation/check_modules.py, v0.12.0)."""

import json
import runpy
from dataclasses import replace
from pathlib import Path

import pytest

from packtherm.cells import CELLS, LG_M50
from packtherm.module import BottomPlate
from packtherm.module_design import design_of_row

ROOT = Path(__file__).resolve().parents[1]
CHECKS = runpy.run_path(str(ROOT / "validation" / "check_modules.py"))
STORED = json.loads((ROOT / "validation" / "module_checks.json").read_text(encoding="utf-8"))


def test_base_cooling_matches_the_measured_cells():
    """Heat through the base per kelvin, base to cap: within 5 % of both measured cells."""
    now = CHECKS["base"](BottomPlate.R_END_CAN)
    for name, r in now.items():
        assert abs(r["error_pct"]) < 5.0, name
        assert r["model_W_K"] == pytest.approx(STORED["base"][name]["model_W_K"], rel=1e-3)
    # The assumption up to v0.11.3 let through a quarter to a third too much.
    assert all(r["error_pct"] > 20.0 for r in CHECKS["base"](CHECKS["OLD_R_END"]).values())


def test_end_resistance_cans_flat_cells_and_your_own():
    flat = next(c for c in CELLS.values() if c.is_flat)
    assert BottomPlate().end_resistance(LG_M50) == BottomPlate.R_END_CAN
    assert BottomPlate().end_resistance(flat) == BottomPlate.R_END_FLAT
    assert replace(BottomPlate(), R_end=2e-3).end_resistance(LG_M50) == 2e-3


def test_least_flow_keeps_the_heater():
    """v0.12.0: a heated pick's least flow used to be looked for without its heater."""
    row = {"topology": "ribbon", "flow_g_s_per_cell": 0.05, "chilled": False, "inlet_C": -10.0, "filler": "none"}
    d = design_of_row({**row, "gap_mm": 3.5, "heater_kW": 3.0}, 0.02)
    assert d.heater_kW == 3.0 and d.flow_g_s == 0.02
    assert design_of_row({**row, "gap_mm": 3.5}).heater_kW == 0.0


def test_air_model_against_the_flow_simulation():
    """v0.14.1: at the cans' own spacing the model's h is at or a little below the simulated one, never far off."""
    path = ROOT / "validation"
    now = runpy.run_path(str(path / "check_air_flow.py"))["main"]()
    stored = json.loads((path / "air_flow_checks.json").read_text(encoding="utf-8"))
    for name, c in now["cases"].items():
        assert c == pytest.approx(stored["cases"][name], rel=1e-6)
        assert 0.7 < c["h_model"] / c["h_mean"] < 1.1, name
        assert 0.55 < c["dp_model_Pa"] / c["dp_Pa"] < 1.15, name


def test_docs_quote_the_checks():
    page = (ROOT / "docs" / "VALIDATION.md").read_text(encoding="utf-8")
    for name in ("LG M50T", "Samsung 30Q"):
        now, old = STORED["base"][name], STORED["base_v0.11.3"][name]
        assert f"{now['model_W_K']:.3f} W/K ({now['error_pct']:+.0f} %)".replace("-", "−") in page
        assert f"{old['model_W_K']:.3f} ({old['error_pct']:+.0f} %) before v0.12.0" in page
    air = [STORED["air"][k] for k in ("still_h_5", "still_h_12")]
    for rows in ("1_rows", "2_rows", "3_rows"):
        assert "–".join(f"{a['hottest_C'][rows]:.0f}" for a in air) + " °C" in page
    assert "–".join(f"{a['fresh_air_C']:.0f}" for a in air) + " °C with unlimited fresh air" in page


def test_the_air_test_is_compared_with_air_that_warms():
    """v0.14.0: v0.12.0 gave every cell fresh air and found the module 9-13 K hotter than the model."""
    now, low, high = CHECKS["air"](), *STORED["air"]["measured_C"]
    a, b = now["still_h_5"], now["still_h_12"]
    assert b["fresh_air_C"] < low - 5.0
    assert a["hottest_C"]["2_rows"] < high and b["hottest_C"]["2_rows"] > low
    for k in ("still_h_5", "still_h_12"):
        assert now[k]["hottest_C"] == pytest.approx(STORED["air"][k]["hottest_C"], rel=1e-3)
