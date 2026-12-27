"""The README quotes numbers from the example studies and validation; check they agree.

If one of these fails, the model changed and the README (or the committed
examples, regenerated with `packtherm run docs/examples/<study>.yaml`) is stale.
"""

import json
import math
import re
from pathlib import Path

import pandas as pd
import pytest

import packtherm

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
EX = ROOT / "docs" / "examples"


def _results(stem: str) -> dict:
    return json.loads((EX / f"module_m50_{stem}_results.json").read_text(encoding="utf-8"))


def _table(header: str) -> list[list[str]]:
    """Rows of the markdown table whose header line starts with ``header``."""
    lines = README.splitlines()
    i = next(k for k, line in enumerate(lines) if line.startswith(header))
    rows = []
    for line in lines[i + 2 :]:
        if not line.startswith("|"):
            break
        rows.append([c.replace("**", "").strip() for c in line.strip("|").split("|")])
    return rows


def _num(text: str) -> float:
    return float(re.search(r"[-+]?\d+(?:\.\d+)?", text.replace("−", "-")).group())


def test_version_matches_roadmap_and_changelog():
    current = [r for r in _table("| Version | Scope |") if "(current)" in r[0]]
    assert len(current) == 1
    assert current[0][0].split()[0] == f"v{packtherm.__version__}"
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.search(r"^## (\S+)", changelog, re.MULTILINE).group(1) == packtherm.__version__


def test_headline_picks_match_the_road_trip_results():
    res = _results("roadtrip_130kmh_35c")
    s = res["summary"]
    assert f"**{s['designs']} designs, {s['feasible']} feasible**" in README
    picks = {p["pick"]: p for p in res["picks"]}
    names = {"Lightest": "lightest", "Lowest energy": "lowest_energy", "Balanced": "balanced"}
    rows = _table("| Pick | Design |")
    assert [r[0] for r in rows] == list(names)
    for label, design, hottest, mass, energy in rows:
        p = picks[names[label]]
        flow = re.search(r"\d+(?:\.\d+)? g/s", p["design"]).group()
        assert flow in design, (label, design, p["design"])
        assert _num(hottest) == pytest.approx(round(p["T_peak_C"], 1)), label
        assert _num(mass) == pytest.approx(round(p["mass_overhead_pct"], 1)), label
        assert _num(energy) == pytest.approx(round(p["aux_energy_pct"], 2)), label


def test_road_trip_claims():
    d = pd.DataFrame(_results("roadtrip_130kmh_35c")["designs"]).set_index("design")
    sealed = d.loc["sealed (no cooling), no filler", "T_peak_C"]
    assert f"the motorway alone takes it to {sealed:.0f} °C" in README
    # v0.7.4: then too hot for the charger, which never charges it (from 10 % to 80 %).
    assert d.loc["sealed (no cooling), no filler", "charge_left_pct"] == pytest.approx(70.0, abs=1.0)
    chilled = d[d.chilled]
    assert f"costs {chilled.aux_energy_pct.min():.1f}–{chilled.aux_energy_pct.max():.1f} %" in README
    rt31 = d[d.filler == "RT31"]
    assert not rt31[~rt31.chilled].feasible.any()  # "every RT31 design without a chiller fails"


def test_road_trip_costs():
    """v0.11.0: the pick costs the README quotes, as low-high ranges in pounds."""
    picks = {p["pick"]: p for p in _results("roadtrip_130kmh_35c")["picks"]}

    def rng(p, stem):
        return f"£{p[stem + '_low_gbp']:,.0f}–{p[stem + '_high_gbp']:,.0f}"

    light, low, bal = picks["lightest"], picks["lowest_energy"], picks["balanced"]
    assert f"cost {rng(light, 'cost')} for the pack" in README
    assert f"about {round(light['running_kWh'], -1):,.0f} kWh over {light['running_years']:g} years" in README
    assert f"{rng(light, 'lifetime_cost')} with the parts" in README
    assert f"costs {rng(bal, 'cost')} in parts and {rng(bal, 'lifetime_cost')} over the 8 years" in README
    assert f"takes its parts to {rng(low, 'cost')}" in README
    # "now also the cheapest to own", "and takes the most space"
    assert light["lifetime_cost_gbp"] == min(p["lifetime_cost_gbp"] for p in picks.values())
    assert light["volume_overhead_pct"] == max(p["volume_overhead_pct"] for p in picks.values())
    assert f"adds {light['volume_overhead_pct']:.0f} % to the cells' volume" in README
    assert f"against the ribbon's {bal['volume_overhead_pct']:.0f} %" in README


def test_cold_morning_claims():
    """v0.11.1: the README's cold-morning bullets, from the 30T example's results."""
    import pandas as pd

    doc = json.loads((EX / "cold" / "module_30t_roadtrip_130kmh_15to10_m10c_results.json").read_text(encoding="utf-8"))
    t = pd.DataFrame(doc["designs"])
    bare, heated = t[t.heater_kW == 0], t[t.heater_kW > 0]
    assert f"all {len(bare)} designs leave {bare.charge_left_pct.min():.0f} % of it undone" in README
    assert not bare.feasible.any() and (bare.charge_left_pct.max() - bare.charge_left_pct.min()) < 0.5
    assert heated[heated.heater_kW == 3].feasible.all()
    picks = {p["pick"]: p for p in doc["picks"]}
    p = picks["lightest"]
    assert all(q["design"] == p["design"] for q in picks.values())
    assert p["design"].startswith("sealed") and p["heater_kW"] == 3 and p["filler"] == "none"
    assert (
        f"{p['heating_kWh']:.2f} kWh of warming, {p['heating_grid_kWh']:.2f} kWh of it from the charger, "
        f"warm after {p['warm_min']:.0f} min, and the charger holding back for {p['charge_held_min']:.0f} min"
    ) in README
    six = t[(t.heater_kW == 6) & (t.filler == "none")]
    assert six.charge_held_min.max() <= 1.0  # "no design without PCM waits more than 1 min"
    three = t[t.heater_kW == 3]
    pcm, none = three[three.filler != "none"], three[three.filler == "none"]
    assert (
        f"holds back for {pcm.charge_held_min.min():.0f}–{pcm.charge_held_min.max():.0f} min with PCM, "
        f"{none.charge_held_min.min():.0f}–{none.charge_held_min.max():.0f} min without"
    ) in README
    b6 = t[(t.topology == "bottom") & (t.heater_kW == 6)]
    r6 = t[(t.topology == "ribbon") & (t.heater_kW == 6)]
    assert f"{b6.dT_cell_C.min():.1f}–{b6.dT_cell_C.max():.1f} K at 6 kW" in README
    assert f"against {r6.dT_cell_C.min():.1f}–{r6.dT_cell_C.max():.1f} K with a side ribbon" in README


def test_cheapest_to_own_and_cold_commute_claims():
    """v0.11.2: the README's cost-search and cold-commute figures, from their example results."""
    import pandas as pd

    def rng(lo, hi):
        return f"£{lo:,.0f}–{hi:,.0f}"

    srch = pd.DataFrame(_results("roadtrip_130kmh_35c_search_mass_cost")["designs"])
    grid = pd.DataFrame(_results("roadtrip_130kmh_35c")["designs"]).set_index("design")
    ok = srch[srch.feasible & ~srch.fragile.astype(bool)]
    cheap = ok.loc[ok.lifetime_cost_gbp.idxmin()]
    assert cheap.design == "air 0.113 g/s, 3.6 mm gap, no filler"
    assert f"{rng(cheap.lifetime_cost_low_gbp, cheap.lifetime_cost_high_gbp)} over the 8 years" in README
    assert f"({rng(cheap.cost_low_gbp, cheap.cost_high_gbp)} of parts)" in README
    air, bal = grid.loc["air 0.15 g/s, no filler"], grid.loc["ribbon 0.05 g/s, 3.5 mm gap, no filler"]
    assert f"against {rng(air.lifetime_cost_low_gbp, air.lifetime_cost_high_gbp)} for the grid's air pick" in README
    assert f"{rng(bal.lifetime_cost_low_gbp, bal.lifetime_cost_high_gbp)} for its balanced ribbon" in README
    assert f"({cheap.T_peak_worst_C:.1f} °C against 45)" in README
    assert (
        f"{cheap.volume_overhead_pct:.0f} % added volume with its ducts, against {air.volume_overhead_pct:.0f} %"
        in README
    )

    t = pd.DataFrame(
        json.loads((EX / "cold" / "module_30t_wltc3_m10c_results.json").read_text(encoding="utf-8"))["designs"]
    ).set_index("design")
    bare, heated = t.loc["sealed (no cooling), no filler"], t.loc["sealed (no cooling), 3 kW heater, no filler"]
    assert bare.regen_in_kWh == 0.0  # "takes back none"
    assert f"takes back none of its {bare.regen_lost_kWh:.2f} kWh of braking" in README
    assert (
        f"spends {heated.heating_kWh:.2f} kWh warming the cells and the pack then takes back "
        f"{heated.regen_in_kWh:.2f} kWh, {heated.regen_recovered_pct:.0f} % of it"
    ) in README
    assert heated.heating_kWh < bare.regen_lost_kWh - heated.regen_lost_kWh  # "pays for itself"
    picks = {
        p["pick"]: p
        for p in json.loads((EX / "cold" / "module_30t_wltc3_m10c_results.json").read_text(encoding="utf-8"))["picks"]
    }
    assert picks["lowest_energy"]["design"] == heated.name and picks["balanced"]["design"] == bare.name
    assert f"{heated.aux_energy_pct:.1f} % of the energy moved against {bare.aux_energy_pct:.1f} %" in README
    assert (
        f"£{heated.lifetime_cost_low_gbp:,.0f}–{heated.lifetime_cost_high_gbp:,.0f} over 8 years against "
        f"£{bare.lifetime_cost_low_gbp:,.0f}–{bare.lifetime_cost_high_gbp:,.0f}"
    ) in README
    assert f"for its {heated.mass_overhead_pct:.1f} % of mass" in README


def test_wltc_claims():
    d = pd.DataFrame(_results("wltc3_35c")["designs"])
    cooled = d[d.cooling_kind != "natural"]
    sealed = d[d.cooling_kind == "natural"]
    rise = (cooled.T_peak_C.max() - 35.0) * 10
    assert f"within {math.ceil(rise - 1e-9) / 10:.1f} K of the 35 °C ambient" in README
    assert f"even a sealed pack peaks at {sealed.T_peak_C.max():.0f} °C" in README


def test_module_table_matches_the_comparison_csv():
    c = pd.read_csv(EX / "m50_module_1.5c_25c.csv").set_index(["cooling", "filler"])
    rows = _table("| Cooling | Filler |")
    assert len(rows) >= 5
    for row in rows:  # the README shows a selection of the rows
        ref = c.loc[(row[0].split(",")[0].replace("forced air", "air"), row[1])]
        for text, col in zip(
            row[2:7], ["T_peak_inlet_C", "T_peak_outlet_C", "cell_to_cell_K", "dT_cell_outlet_K", "pump_mW_per_cell"]
        ):
            want = round(ref[col], 0 if col == "pump_mW_per_cell" and ref[col] >= 100 else 1)
            assert _num(text) == pytest.approx(want, abs=1e-9), (row, col)


def test_validation_numbers_match_the_per_test_results():
    v = pd.read_csv(ROOT / "docs" / "validation" / "summary.csv")
    blind = v[v.role != "calibration"]
    pred, therm = blind[blind["mode"] == "predictive"], blind[blind["mode"] == "thermal"]
    assert len(pred) == 48 and "48 blind tests" in README
    assert f"**{pred.T_rmse_K.median():.2f} K RMSE**" in README
    assert f"{(pred.T_rmse_K <= 1).mean() * 100:.0f} % of tests within 1 K" in README
    assert (
        f"**{therm.T_rmse_K.median():.2f} K** median, {(therm.T_rmse_K <= 1).mean() * 100:.0f} % within 1 K" in README
    )


def test_m50_heat_check_claims():
    """The README's M50 range and the old lumped model's worst error, from the committed check."""
    m = pd.read_csv(ROOT / "validation" / "m50_vs_dfn.csv")
    lo, hi = (m.ratio_circuit.min() - 1) * 100, (m.ratio_circuit.max() - 1) * 100
    assert f"within −{abs(lo):.0f} % to +{hi:.0f} %" in README
    assert f"up to {(m.ratio_lumped.max() - 1) * 100:.0f} % high" in README


def test_pcm_page_tables_match_the_pcm_studies():
    """docs/PCM.md (v0.6.21): every row of its study tables against the committed results."""
    text = (ROOT / "docs" / "PCM.md").read_text(encoding="utf-8")
    checked = 0
    for section in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
        m = re.search(r"\(examples/pcm/(module_m50_\S+_results\.json)\)", section)
        if not m:
            continue
        rows = {r["design"]: r for r in json.loads((EX / "pcm" / m.group(1)).read_text(encoding="utf-8"))["designs"]}
        for line in section.splitlines():
            cells = [c.strip() for c in line.strip("|").split("|")]
            if not line.startswith("| ") or cells[0] not in rows:
                continue
            r = rows[cells[0]]
            assert _num(cells[1]) == pytest.approx(r["T_peak_C"], abs=0.051), cells[0]
            if r["filler"] != "none":
                assert _num(cells[2]) == pytest.approx(abs(r["pcm_dT_peak_K"]), abs=0.051), cells[0]
                assert _num(cells[3]) == pytest.approx(100 * r["pcm_peak_liquid_fraction"], abs=0.51), cells[0]
            assert _num(cells[-3]) == pytest.approx(r["mass_overhead_pct"], abs=0.051), cells[0]
            assert cells[-1].startswith("yes") == bool(r["feasible"]), cells[0]
            checked += 1
    assert checked >= 40


def test_flat_cell_example_matches_its_study():
    """docs/FLAT_CELLS.md (v0.7.1): the CALB stack table against the committed results."""
    text = (ROOT / "docs" / "FLAT_CELLS.md").read_text(encoding="utf-8")
    m = re.search(r"\(examples/flat/(module_calb_\S+_results\.json)\)", text)
    rows = {r["design"]: r for r in json.loads((EX / "flat" / m.group(1)).read_text(encoding="utf-8"))["designs"]}
    checked = 0
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not line.startswith("| ") or cells[0] not in rows:
            continue
        r = rows[cells[0]]
        assert _num(cells[1]) == pytest.approx(r["T_peak_C"], abs=0.051), cells[0]
        assert _num(cells[2]) == pytest.approx(r["dT_cell_C"], abs=0.051), cells[0]
        assert _num(cells[4]) == pytest.approx(r["mass_overhead_pct"], abs=0.051), cells[0]
        assert cells[-1].startswith("yes") == bool(r["feasible"]), cells[0]
        checked += 1
    assert checked == len(rows)


def test_tab_sweep_table_matches_its_results():
    """docs/FLAT_CELLS.md (v0.7.3): the tab-share table against tab_sweep.json."""
    text = (ROOT / "docs" / "FLAT_CELLS.md").read_text(encoding="utf-8")
    rows = json.loads((EX / "flat" / "tab_sweep.json").read_text(encoding="utf-8"))
    names = {"CALB L148N58A": "CALB", "Turnigy pouch": "TURNIGY", "280 Ah LFP": "LFP280"}
    checked = 0
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not line.startswith("| ") or cells[0] not in names or not re.fullmatch(r"\dC", cells[1]):
            continue  # the cells' own table shares their names
        c_rate = _num(cells[1])
        for share, col in zip((0.0, 0.05, 0.10), cells[2:5]):
            r = next(x for x in rows if x["cell"] == names[cells[0]] and x["c_rate"] == c_rate and x["tab_share"] == share)
            assert _num(col) == pytest.approx(r["T_peak_C"], abs=0.051), (cells[0], c_rate, share)
        checked += 1
    assert checked == 6


def test_storage_example_matches_its_study():
    """docs/STORAGE.md (v0.8.1): the LFP peak-shaving table against the committed results."""
    text = (ROOT / "docs" / "STORAGE.md").read_text(encoding="utf-8")
    m = re.search(r"\(examples/storage/(module_\S+_results\.json)\)", text)
    rows = {r["design"]: r for r in json.loads((EX / "storage" / m.group(1)).read_text(encoding="utf-8"))["designs"]}
    checked = 0
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not line.startswith("| ") or cells[0] not in rows:
            continue
        r = rows[cells[0]]
        assert _num(cells[1]) == pytest.approx(r["T_peak_C"], abs=0.051), cells[0]
        assert _num(cells[4]) == pytest.approx(r["mass_overhead_pct"], abs=0.051), cells[0]
        assert _num(cells[6]) == pytest.approx(r["capacity_after_pct"], abs=0.051), cells[0]
        assert cells[-1].startswith("yes") == bool(r["feasible"]), cells[0]
        checked += 1
    assert checked == len(rows)


def test_readme_inside_the_picks():
    """README (v0.9.1): the road trip's picks are hottest at the end of the charge, from their committed traces."""
    import json

    d = json.loads((ROOT / "docs" / "examples" / "module_m50_roadtrip_130kmh_35c_results.json").read_text())
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "module_m50_roadtrip_130kmh_35c_picks.png" in readme
    above, spread = [], {}
    # v0.10.2: a pick that is an earlier pick's design leaves its trace out: take that one's
    first = {q["design"]: q["trace"] for q in reversed(d["picks"]) if "trace" in q}
    for p in d["picks"]:
        tr = p.get("trace") or first[p["design"]]
        s = tr["series"]
        hot = s["T_hot_C"]
        i = max(range(len(hot)), key=hot.__getitem__)
        assert round(s["t_min"][i]) == 166
        above.append(hot[i] - max(h for t, h in zip(s["t_min"], hot) if t < 106))
        f = tr["field"]
        cell = [k for k, g in enumerate(f["region"]) if g == "cell"]
        vals = [row[k] for row in f["T_C"] for k in cell]
        spread[p["pick"]] = max(vals) - min(vals)
        if "pcm_melted" in s:
            assert round(100 * max(s["pcm_melted"])) == 34
    assert f"{min(above):.1f}–{max(above):.1f} K above their motorway peak" in readme
    assert round(spread["lightest"], 1) == 0.4
    assert {round(spread["lowest_energy"], 1), round(spread["balanced"], 1)} == {0.6, 0.8}


def test_air_page_matches_the_checks():
    """v0.14.1: docs/AIR.md's tables, from validation/air_flow_checks.json and air_path_sweep.csv."""
    page = (ROOT / "docs" / "AIR.md").read_text(encoding="utf-8")
    now = json.loads((ROOT / "validation" / "air_flow_checks.json").read_text(encoding="utf-8"))
    for n in ("1", "2", "4", "6"):
        r = now["rows"][n]
        cells = f"{r['speed_m_s']:.1f} m/s | {r['h']:.0f} W/m²K | {r['dp_cells_Pa']:.0f} Pa | {r['dp_ducts_Pa']:.0f} Pa"
        assert cells in page and f"{r['fan_mW_per_cell']:.0f} mW" in page, n
    for name in ("m50_ref", "m50_low", "m50_gap36", "lfp32700", "wide_check"):
        c = now["cases"][name]
        assert (
            f"{c['h_mean']:.0f} → {c['h_model']:.0f} W/m²K | {c['dp_Pa']:.1f} → {c['dp_model_Pa']:.1f} Pa" in page
        ), name
    sweep = pd.read_csv(ROOT / "validation" / "air_path_sweep.csv")
    picked = sweep[sweep.picked]
    assert len(picked) == 7
    assert f"{picked.aux_energy_pct.min():.2f}–{picked.aux_energy_pct.max():.2f} % of the energy" in page
