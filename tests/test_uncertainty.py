"""How sure the picks are (v0.13.0): every design under many draws of the uncertain inputs."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from packtherm.cells import LG_M50
from packtherm.design import DutyCycle, Requirements
from packtherm.module import BottomPlate
from packtherm.module_design import ModuleDesign, ModuleStudy, evaluate_module_design
from packtherm.study import StudyError, StudySpec, file_stem, validate
from packtherm.uncertainty import (
    INPUTS,
    UncertaintySettings,
    draw,
    drawn_study,
    latin_hypercube,
    picks_of,
    run_uncertainty,
    summarise,
)

DUTY = DutyCycle.constant(1.0, "discharge", soc0=1.0, soc_limits=(0.7, 1.0), rest_after_s=3600)


def study(**kw):
    kw = {"topologies": ("air", "ribbon"), "fillers": (None,), "chiller_inlets_C": (), **kw}
    return ModuleStudy(LG_M50, DUTY, Requirements(T_env_C=25.0), mode="fast", dt=10.0, **kw)


def test_draws_cover_each_range_evenly_and_repeat():
    u = latin_hypercube(20, ["a", "b"], 3)
    for col in u:  # one draw in each twentieth
        assert sorted(np.floor(u[col] * 20).astype(int)) == list(range(20))
    s = UncertaintySettings(samples=40, seed=2)
    d = draw(s)
    pd.testing.assert_frame_equal(d, draw(s))
    assert not d.equals(draw(UncertaintySettings(samples=40, seed=3)))
    for name, (_, _, (lo, hi), kind) in INPUTS.items():
        if name == "part_prices":
            continue
        assert d[name].between(lo, hi).all()
        if kind == "scale" and lo * hi == 1.0:  # half to double is as likely below 1 as above
            assert d[name].median() == pytest.approx(1.0, rel=0.05)
    assert "price_pcm_kg" in d and "price_electricity_kWh" not in d
    only = draw(UncertaintySettings(samples=10, inputs=("ambient",), ranges={"ambient": (1.0, 2.0)}))
    assert list(only) == ["ambient"] and only.ambient.between(1.0, 2.0).all()


def test_nothing_drawn_changes_nothing_and_each_input_moves_what_it_names():
    s, d = study(), ModuleDesign("bottom", 0.05)
    st, dd, R0 = drawn_study(s, d, {})
    assert (st, dd, R0) == (s, d, None)
    st, dd, R0 = drawn_study(
        s,
        d,
        {
            "air_heat_transfer": 0.5,
            "coolant_heat_transfer": 0.8,
            "fan_power": 2.0,
            "pump_power": 2.0,
            "roll_end": 1.5,
            "electricity": 0.0,
            "price_pcm_kg": 1.0,
            "flow": 1.2,
            "resistance": 1.0,
        },
    )
    assert st.air.h_scale == pytest.approx(0.5 * s.air.h_scale)
    assert st.coolant.h_scale == pytest.approx(0.8)
    lo = s.prices.electricity_kWh[0]
    assert st.prices.electricity_kWh == pytest.approx((lo, lo))
    assert st.prices.pcm_kg == pytest.approx((s.prices.pcm_kg[1],) * 2)
    assert st.prices.foam_kg == s.prices.foam_kg
    assert dd.flow_g_s == pytest.approx(0.06) and R0 == pytest.approx(s.R0_worst)
    assert st.module(d).cooling.end_resistance(LG_M50) == pytest.approx(1.5 * BottomPlate.R_END_CAN)
    assert s.module(d).cooling.R_end is None
    # v0.14.3: the ribbon's joint, on top of the study's own.
    worse = drawn_study(study(ribbon_R_contact=1e-3), ModuleDesign("ribbon", 0.05), {"ribbon_joint": 40.0})[0]
    assert worse.ribbon_R_contact == pytest.approx(50e-4)
    with_joint, without = (
        draw(UncertaintySettings(inputs=tuple(n for n in INPUTS if n not in drop))) for drop in ((), ("ribbon_joint",))
    )
    pd.testing.assert_frame_equal(with_joint.drop(columns="ribbon_joint"), without)
    # Twice the fan power at the same flow is twice the fan energy, and nothing else.
    air = ModuleDesign("air", 0.3)
    base = evaluate_module_design(s, air, inlet=False)
    loud = evaluate_module_design(*drawn_study(s, air, {"fan_power": 2.0})[:2], inlet=False)
    assert loud["aux_energy_pct"] == pytest.approx(2 * base["aux_energy_pct"], rel=1e-6)
    assert loud["T_peak_C"] == pytest.approx(base["T_peak_C"])


def _row(i, mass, aux, cost, ok=True, draw=0):
    return {
        "draw": draw,
        "design_id": i,
        "feasible": ok,
        "fail_reason": "" if ok else "hot",
        "T_peak_C": 40.0,
        "T_margin_C": 5.0,
        "mass_overhead_pct": mass,
        "aux_energy_pct": aux,
        "lifetime_cost_gbp": cost,
    }


def test_wins_follow_the_studys_rules_and_leave_out_designs_that_often_fail():
    rows = pd.DataFrame([_row(0, 1.0, 2.0, 500), _row(1, 5.0, 0.2, 100), _row(2, 20.0, 0.1, 300)])
    assert picks_of(rows) == {"lightest": 0, "lowest_energy": 2, "balanced": 1, "cheapest": 1}
    # Design 0 fails one draw in two: it is not a contender, so the next lightest wins every draw.
    second = pd.DataFrame(
        [_row(0, 1.0, 2.0, 500, False, 1), _row(1, 5.0, 0.2, 100, draw=1), _row(2, 20.0, 0.1, 50, draw=1)]
    )
    t = summarise(pd.concat([rows, second]), ["a", "b", "c"], UncertaintySettings(samples=2)).set_index("design")
    assert list(t.pass_pct) == [50.0, 100.0, 100.0] and list(t.contender) == [False, True, True]
    assert t.main_fail["a"] == "hot" and t.wins_lightest_pct["b"] == 100.0
    assert t.wins_cheapest_pct["b"] == 50.0 and t.wins_cheapest_pct["c"] == 50.0


def test_a_small_run_end_to_end(tmp_path):
    r = run_uncertainty(study(), UncertaintySettings(samples=10), workers=1)
    n = len(r.designs)
    assert n >= 2 and len(r.samples) == 10 * n and len(r.draws) == 10
    for col in (c for c in r.designs if c.startswith("wins_")):
        assert r.designs[col].sum() <= 100.0 + 1e-9
    assert set(r.grid_picks.values()) <= set(r.designs.design)
    assert "draws of" in r.summary()


def test_uncertainty_section_in_study_files(tmp_path):
    base = {"packtherm_study": 1, "cell": "M50", "duty": {"type": "constant", "c_rate": 1.0}}
    spec = validate({**base, "uncertainty": {}})
    assert spec["uncertainty"]["samples"] == 60 and spec["uncertainty"]["min_pass_pct"] == 90.0
    assert validate(spec) == spec and file_stem(spec).endswith("_uncertainty")
    bad = {
        "samples": 5,
        "min_pass_pct": 120,
        "inputs": ["ambient", "luck"],
        "ranges": {"flow": [1.2, 0.8], "fan_power": [0, 2], "electricity": [0, 3], "luck": [0, 1]},
    }
    with pytest.raises(StudyError) as e:
        validate({**base, "uncertainty": bad, "search": {}})
    for word in (
        "uncertainty.samples",
        "uncertainty.min_pass_pct",
        "uncertainty.inputs[1]",
        "uncertainty.ranges.flow",
        "uncertainty.ranges.fan_power",
        "uncertainty.ranges.electricity",
        "uncertainty.ranges.luck",
        "search or uncertainty, not both",
    ):
        assert word in str(e.value)
    doc = {
        **base,
        "mode": "fast",
        "duty": {"type": "constant", "c_rate": 1.0, "soc_min": 0.8},
        "design_space": {"topologies": ["air"], "fillers": ["none"], "air_flows_g_s": [0.3, 0.6]},
        "uncertainty": {"samples": 10, "inputs": ["ambient", "electricity"]},
    }
    run = StudySpec(validate(doc)).run(workers=1)
    paths = run.write(tmp_path)
    out = json.loads(paths["json"].read_text(encoding="utf-8"))
    assert out["summary"]["simulations"] == 20 and [i["name"] for i in out["inputs"]] == ["ambient", "electricity"]
    assert all(p.exists() for p in paths.values())


def test_no_passing_design_is_an_error():
    hot = ModuleStudy(
        LG_M50,
        DUTY,
        Requirements(T_env_C=25.0, T_max_C=26.0),
        topologies=("none",),
        fillers=(None,),
        mode="fast",
        dt=10.0,
    )
    with pytest.raises(ValueError, match="no design passes"):
        run_uncertainty(hot, UncertaintySettings(samples=10), workers=1)


def test_readme_quotes_the_road_trip_example():
    root = Path(__file__).resolve().parents[1]
    readme = (root / "README.md").read_text(encoding="utf-8")
    stem = root / "docs" / "examples" / "module_m50_roadtrip_130kmh_35c_uncertainty_"
    doc = json.loads(Path(f"{stem}results.json").read_text(encoding="utf-8"))
    t = pd.DataFrame(doc["ranking"]).set_index("design")
    picks = doc["picks"]
    assert f"{len(t)} passing designs were run again under {doc['study']['uncertainty']['samples']} draws" in readme
    assert f"{len(doc['inputs'])} uncertain inputs" in readme
    bal, low, light = (t.loc[picks[k]] for k in ("balanced", "lowest_energy", "lightest"))
    assert f"the 0.05 g/s ribbon passes {bal.pass_pct:.0f} % of the draws" in readme
    assert (
        f"keeps the balanced pick in {bal.wins_balanced_pct:.0f} % of the draws "
        f"and air takes it in {light.wins_balanced_pct:.0f} %" in readme
    )
    assert f"RT42 fails {100 - low.pass_pct:.0f} % of the draws" in readme
    assert picks["cheapest"] == picks["lightest"]
    assert (
        f"passes {light.pass_pct:.0f} % of the draws and stays the cheapest to own in {light.wins_cheapest_pct:.0f} %"
        in readme
    )
    assert t.wins_lowest_energy_pct.idxmax() == picks["balanced"]
    s = pd.read_csv(f"{stem}samples.csv").pivot(index="draw", columns="design", values="lifetime_cost_gbp")
    lo, mid, hi = (s[picks["balanced"]] / s[picks["lightest"]]).quantile([0.05, 0.5, 0.95])
    assert f"{mid:.1f} times as much in the middle draw, {lo:.1f} to {hi:.1f} times in nine draws out of ten" in readme
