"""Cell profiles (v0.9.0): packtherm.profile, `packtherm profile`, the engine call and the API."""

import itertools
import json
import math
from pathlib import Path

import pytest

from packtherm.cells import CELLS
from packtherm.ecm import internal_rise
from packtherm.profile import HEAT_TEMPS_C, cell_profile, profile_html, profile_of

ROOT = Path(__file__).resolve().parents[1]
EVE = ROOT / "docs" / "examples" / "user_cell_eve_lf280k.yaml"


@pytest.fixture(scope="module")
def m50():
    return cell_profile(CELLS["M50"], "M50")


def test_profile_is_plain_data(m50):
    json.dumps(m50, allow_nan=False)
    assert m50["cell"]["key"] == "M50" and m50["cell"]["shape"] == "cylinder"
    assert m50["ocv"] is not None and m50["entropic"] is not None


def test_heat_rises_with_current_and_falls_with_temperature(m50):
    d = m50["heat"]["discharge"]
    row25 = d["W"][HEAT_TEMPS_C.index(25)]
    assert all(a < b for a, b in itertools.pairwise(row25))
    col1C = [row[d["C"].index(1.0)] for row in d["W"]]
    assert all(a > b for a, b in itertools.pairwise(col1C))  # -10 to 40 degC
    # The M50's 1C heat at 25 degC: about I^2 x its resistance after minutes (some tens of mOhm at 5 A).
    assert 0.8 < row25[d["C"].index(1.0)] < 2.0


def test_lumped_resistance_is_its_datasheet_value_plus_the_slow_branch_so_far():
    c = CELLS["M50-LUMPED"]
    r = cell_profile(c, "M50-LUMPED")["resistance"]
    i25 = r["T_C"].index(25)
    R0 = c.resistance(0.5, 298.15)
    slow = c.slow_resistance(0.5, 298.15)
    assert r["R_10s_mOhm"][i25] * 1e-3 == pytest.approx(R0 + slow * (1 - math.exp(-10 / c.slow_tau_s)), rel=0.05)
    assert r["R_10min_mOhm"][i25] > r["R_10s_mOhm"][i25]


def test_thermal_figures_follow_the_internal_rise(m50):
    c = CELLS["M50"]
    rise, settle = internal_rise(c.diameter, c.height, c.mass, c.cp, c.k_radial)
    t = m50["thermal"]
    assert t["rise_K_per_W"] == pytest.approx(rise, rel=1e-3) and t["settle_s"] == pytest.approx(settle, abs=0.1)
    assert t["rise_1C_25C_K"] == pytest.approx(rise * t["heat_1C_25C_W"], rel=1e-3)


def test_the_charge_map_and_the_cold_show():
    p = cell_profile(CELLS["LFP280"], "LFP280")
    assert p["charge_map"][0] == {"T_low_C": 0.0, "T_high_C": 10.0, "max_C": 0.2}
    allows = p["heat"]["charge"]["map_allows"]
    assert not any(allows[HEAT_TEMPS_C.index(-10)])  # no charging below 0 degC
    assert all(allows[HEAT_TEMPS_C.index(25)])
    # A circuit cell's voltage limit cuts a cold discharge short, and says so.
    d = p["heat"]["discharge"]
    assert min(d["current_share"][0]) < 0.98
    assert any("voltage limit" in n for n in p["notes"])
    assert any("Fitted from tests" in n for n in p["notes"]) and any(p["resistance"]["extrapolated"])


def test_your_own_flat_cell_marks_its_datasheet():
    p = profile_of(str(EVE))
    assert p["cell"]["shape"] == "flat" and p["cell"]["user_defined"] and p["cell"]["key"] is None
    marks = p["resistance"]["datasheet"]
    assert marks and marks[0]["T_C"] == 25.0
    i25 = p["resistance"]["T_C"].index(25)
    assert p["resistance"]["R_10s_mOhm"][i25] == pytest.approx(marks[0]["mOhm"], rel=0.1)
    assert p["ocv"] is None  # a lumped cell has no voltage


def test_page_and_command(tmp_path, capsys):
    from packtherm.cli import main

    html = profile_html(cell_profile(CELLS["CALB"], "CALB"))
    for h in (
        "Resistance against temperature",
        "Heat by C-rate and temperature",
        "Open-circuit voltage",
        "Thermal figures",
    ):
        assert h in html
    out = tmp_path / "calb.html"
    main(["profile", "CALB", "-o", str(out)])
    assert out.read_text(encoding="utf-8").startswith("<!doctype html>")
    main(["profile", str(EVE), "--json", "-o", str(tmp_path / "eve.json")])
    assert json.loads((tmp_path / "eve.json").read_text())["cell"]["name"].startswith("EVE LF280K")
    assert "Wrote" in capsys.readouterr().out


def test_engine_call():
    from packtherm import browser

    p = json.loads(browser.profile_cell(json.dumps("calb")))
    assert p["ok"] and p["cell"]["key"] == "CALB"
    import yaml

    p = json.loads(browser.profile_cell(json.dumps(yaml.safe_load(EVE.read_text(encoding="utf-8")))))
    assert p["ok"] and p["resistance"]["datasheet"]
    bad = json.loads(browser.profile_cell(json.dumps({"name": "x"})))
    assert not bad["ok"] and bad["errors"]
    assert not json.loads(browser.profile_cell(json.dumps("NOPE")))["ok"]


def test_api():
    pytest.importorskip("fastapi")
    import yaml
    from fastapi.testclient import TestClient

    from packtherm.api import Settings, create_app

    c = TestClient(create_app(Settings(), start_scheduler=False))
    r = c.get("/cells/m50/profile")
    assert r.status_code == 200 and r.json()["cell"]["key"] == "M50"
    assert c.get("/cells/nope/profile").status_code == 404
    r = c.post("/cells/profile", json=yaml.safe_load(EVE.read_text(encoding="utf-8")))
    assert r.status_code == 200 and r.json()["cell"]["shape"] == "flat"
    assert c.post("/cells/profile", json={"name": "x"}).status_code == 422
