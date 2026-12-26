"""The cold (v0.11.1): heaters, a pack that keeps its heat, pre-warming on the plug, and the cold limits."""

import math

import numpy as np
import pytest

from packtherm.cells import LG_M50
from packtherm.cost import Prices, pack_cost
from packtherm.design import DutyCycle
from packtherm.hardware import PackHardware, hardware_mass_per_cell, heater_kind
from packtherm.module import AirFlow, BottomPlate, Cold, Layout, Module, simulate_module
from packtherm.module_design import ModuleDesign, evaluate_module_design
from packtherm.params import KELVIN
from packtherm.study import StudyError, StudySpec, file_stem, validate

CELL = LG_M50
PACK = PackHardware()
N = PACK.cells(CELL)
REST = lambda t: 0.0
MASS_HEAT = CELL.mass * CELL.cp  # J/K, the cell's heat capacity


def _rest(module, cold, minutes=40.0, T_amb=-10.0, position="outlet"):
    return simulate_module(
        CELL, module, REST, minutes * 60.0, T_amb, position=position, cold=cold, charger=True, nz=8, n_theta=6
    )


def _mean_C(r):
    return 0.5 * (r.res.T_max + r.res.T_min) - KELVIN


def test_film_heater_warms_a_sealed_cell_by_its_energy():
    """No cooling, no wall: every joule of the film heater ends up in the cell."""
    sealed = Module(Layout("hex", 2.0), None, None)
    cold = Cold(heater_W=1.0, heater_kind="film", heat_to_C=50.0, until_s=1200.0)  # never reaches heat_to
    r = _rest(sealed, cold, minutes=30)
    E = r.cold.energy_Wh() * 3600.0
    assert E == pytest.approx(1.0 * 1200.0, rel=0.01)  # on for the 20 min window only
    stored = MASS_HEAT * (_mean_C(r)[-1] + 10.0)
    assert stored == pytest.approx(E, rel=0.05)


def test_heater_stops_at_the_warm_to_temperature():
    sealed = Module(Layout("hex", 2.0), None, None)
    cold = Cold(heater_W=2.0, heater_kind="film", heat_to_C=10.0, until_s=3600.0)
    r = _rest(sealed, cold, minutes=60)
    T = _mean_C(r)
    warm = np.flatnonzero(T >= 10.0)
    assert warm.size, "the heater should reach 10 degC"
    after = T[warm[0] :]
    assert after.max() < 10.5 and after.min() > 10.0 - 2.0 - 0.5  # held within the 2 K band
    assert any(r.cold.on) and not all(r.cold.on)


def test_coolant_heater_holds_its_outlet_and_conserves_energy():
    plate = Module(Layout("hex", 2.0), None, BottomPlate())
    loop_kg = PACK.loop_coolant_kg / N
    cold = Cold(heater_W=3.0, heater_kind="coolant", heat_to_C=60.0, until_s=1800.0, loop_coolant_kg=loop_kg)
    r = _rest(plate, cold, minutes=30, position="inlet")
    # the inlet cell's coolant is the heater's outlet: never above heater_max_C
    assert r.T_coolant.max() - KELVIN <= cold.heater_max_C + 1e-6
    assert r.T_coolant.max() - KELVIN > 30.0  # and the heater got it well up
    # what the heater gave went into the cell, the loop's coolant and the channel's (no radiator, no wall)
    E = r.cold.energy_Wh() * 3600.0
    cell_J = MASS_HEAT * (_mean_C(r)[-1] + 10.0)
    loop_J = loop_kg * plate.cooling.coolant.cp * (r.T_coolant[-1] - KELVIN + 10.0)
    assert cell_J + loop_J == pytest.approx(E, rel=0.1)


def test_cold_pack_keeps_its_heat_without_a_heater():
    """In a cold study the loop bypasses the radiator and the fans stay off: a resting cell loses nothing to them."""
    for module in (Module(Layout("hex", 2.0), None, BottomPlate()), Module(Layout("hex", 2.0), None, AirFlow())):
        cold = Cold(
            heater_W=1.0,
            heater_kind=heater_kind(module),
            heat_to_C=50.0,
            until_s=600.0,
            loop_coolant_kg=PACK.loop_coolant_kg / N,
        )
        r = _rest(module, cold, minutes=60)
        T = _mean_C(r)
        k = np.searchsorted(r.res.t, 600.0)
        assert T[-1] >= T[k] - 0.3, f"{module.cooling.name}: the cell cooled after the heater stopped"


def test_air_fans_are_off_while_the_cell_is_cool():
    air = Module(Layout("hex", 2.0), None, AirFlow(flow_g_s_per_cell=0.3))
    sealed = Module(Layout("hex", 2.0), None, None)
    cold = Cold(heater_W=1.5, heater_kind="film", heat_to_C=20.0, until_s=1800.0)
    a, s = _rest(air, cold, minutes=30), _rest(sealed, cold, minutes=30)
    assert not any(a.cold.fan) and a.cold.fan_time_s() == 0.0
    assert _mean_C(a)[-1] == pytest.approx(_mean_C(s)[-1], abs=0.2)


def test_other_cells_follow_the_first_cells_heater():
    plate = Module(Layout("hex", 2.0), None, BottomPlate())
    cold = Cold(
        heater_W=2.0, heater_kind="coolant", heat_to_C=5.0, until_s=2400.0, loop_coolant_kg=PACK.loop_coolant_kg / N
    )
    first = _rest(plate, cold, minutes=40)
    from dataclasses import replace

    other = _rest(plate, replace(cold, schedule=first.cold.schedule), minutes=40, position="inlet")
    t1, on1 = np.asarray(first.cold.t), np.asarray(first.cold.on)
    for t, on in zip(other.cold.t, other.cold.on):
        k = int(np.searchsorted(t1, t, side="right")) - 1
        assert on == bool(on1[k])


def test_heater_mass_and_cost():
    plate = Module(Layout("hex", 2.0), None, BottomPlate())
    air = Module(Layout("hex", 2.0), None, AirFlow())
    assert heater_kind(plate) == "coolant" and heater_kind(air) == "film"
    assert hardware_mass_per_cell(CELL, plate, PACK, heater_kW=5)["heater"] * N == pytest.approx(5 * 0.2)
    assert hardware_mass_per_cell(CELL, air, PACK, heater_kW=5)["heater"] * N == pytest.approx(5 * 1.0)
    assert hardware_mass_per_cell(CELL, plate, PACK)["heater"] == 0.0
    p = Prices()
    hw = hardware_mass_per_cell(CELL, plate, PACK, heater_kW=4)
    c = pack_cost(CELL, hw, 0.0, None, "liquid", False, PACK, p, heater_kW=4)
    assert c["heater"] == pytest.approx((4 * p.heater_coolant_kW[0], 4 * p.heater_coolant_kW[1]))
    c = pack_cost(CELL, hardware_mass_per_cell(CELL, air, PACK, heater_kW=4), 0.0, None, "air", False, PACK, p, 4)
    assert c["heater"] == pytest.approx((4 * p.heater_film_kW[0], 4 * p.heater_film_kW[1]))


def test_prewarm_opens_the_duty_at_rest():
    d = DutyCycle("trip", steps=((600.0, 0.5), (300.0, -0.5)), prewarm_s=900.0)
    assert d.event_duration() == 1800.0
    prof = d.profile(CELL)
    assert prof(0.0) == 0.0 and prof(899.0) == 0.0 and prof(901.0) > 0 and prof(1600.0) < 0
    c = DutyCycle.constant(1.0, prewarm_s=300.0)
    assert c.event_duration() == pytest.approx(300.0 + DutyCycle.constant(1.0).event_duration())
    with pytest.raises(ValueError):
        DutyCycle("x", steps=((60.0, 1.0),), repeat=True, prewarm_s=60.0)


def _doc(ambient=-10.0, duty=None, space=None, options=None):
    return {
        "packtherm_study": 1,
        "cell": "M50",
        "ambient_C": ambient,
        "mode": "fast",
        "duty": duty or {"type": "roadtrip", "soc_start": 0.15, "soc_arrive": 0.1},
        "design_space": {
            "topologies": ["none", "bottom"],
            "fillers": ["none"],
            "coolant_flows_g_s": [0.05],
            "chiller_C": [],
            **(space or {}),
        },
        "options": options or {},
    }


def test_study_files():
    st = StudySpec(validate(_doc(space={"heaters_kW": [0, 3]}))).build()
    assert st.is_cold and st.heaters_kW == (0.0, 3.0)
    ds = st.designs()
    assert len(ds) == 4 and sorted({d.heater_kW for d in ds}) == [0.0, 3.0]
    assert "3 kW heater" in ModuleDesign("bottom", 0.05, None, None, 2.0, 3.0).cooling_label()
    # a warm study ignores heaters
    warm = StudySpec(validate(_doc(ambient=25.0, space={"heaters_kW": [0, 3]}))).build()
    assert not warm.is_cold and {d.heater_kW for d in warm.designs()} == {0.0}
    # pre-warm and a short drive name the file
    spec = validate(_doc(duty={"type": "roadtrip", "soc_start": 0.3, "soc_arrive": 0.1, "prewarm_min": 20}))
    assert file_stem(spec) == "module_m50_roadtrip_130kmh_30to10_prewarm20min_m10c"
    assert StudySpec(spec).build().duty.prewarm_s == 1200.0
    for bad in (
        _doc(duty={"type": "roadtrip", "soc_start": 0.1, "soc_arrive": 0.3}),
        _doc(options={"heat_to_C": 10, "cool_from_C": 5}),
        _doc(options={"heater_max_C": 0}),
        _doc(space={"heaters_kW": [-1]}),
        _doc(duty={"type": "daily", "prewarm_min": 10}),
    ):
        with pytest.raises(StudyError):
            validate(bad)


@pytest.fixture(scope="module")
def cold_charge():
    """A cold soak, a five-minute drive and a rapid charge at -10 degC, with and without a heater."""
    st = StudySpec(validate(_doc(space={"heaters_kW": [0, 3]}))).build()
    rows = {(d.topology, d.heater_kW): evaluate_module_design(st, d) for d in st.designs()}
    return st, rows


def test_without_a_heater_a_cold_pack_cannot_take_its_charge(cold_charge):
    _st, rows = cold_charge
    for topo in ("none", "bottom"):
        bare, heated = rows[(topo, 0.0)], rows[(topo, 3.0)]
        assert "not charged" in bare["fail_reason"] and bare["charge_left_pct"] > 50
        assert heated["charge_left_pct"] < 1 and heated["charge_held_min"] < bare["charge_held_min"]
        assert math.isnan(bare["warm_min"]) and 0 < heated["warm_min"] < 30
        assert bare["heater_Wh"] == 0.0 and heated["heater_Wh"] > 0
        assert 0 < heated["heater_grid_Wh"] < heated["heater_Wh"]  # some while driving, some while charging
        assert heated["heating_kWh"] == pytest.approx(heated["heater_Wh"] * N / 1e3)
        assert heated["aux_energy_Wh"] >= heated["heater_Wh"]
        assert heated["mass_hw_heater_g"] > 0 and heated["cost_heater_gbp"] > 0
        assert "slow" not in heated["fail_reason"]  # recovery is reported, not required, in the cold


def test_discharging_below_the_datasheet_limit_fails():
    st = StudySpec(
        validate(
            _doc(
                ambient=-25.0,
                duty={"type": "constant", "c_rate": 0.2, "soc_min": 0.6},
                space={"topologies": ["none"], "heaters_kW": [0, 5]},
                options={"edge_cells": False},
            )
        )
    ).build()
    bare, heated = (evaluate_module_design(st, d, inlet=False) for d in st.designs())
    assert bare["T_low_discharging_C"] < CELL.T_min_discharge_C and "cold" in bare["fail_reason"]
    assert heated["T_low_discharging_C"] < CELL.T_min_discharge_C  # no pre-warm: it starts at -25 too
    st = StudySpec(
        validate(
            _doc(
                ambient=-25.0,
                duty={"type": "constant", "c_rate": 0.2, "soc_min": 0.6, "prewarm_min": 30},
                space={"topologies": ["none"], "heaters_kW": [5]},
                options={"edge_cells": False},
            )
        )
    ).build()
    warmed = evaluate_module_design(st, st.designs()[0], inlet=False)
    assert warmed["T_low_discharging_C"] > CELL.T_min_discharge_C and "cold" not in warmed["fail_reason"]
    assert warmed["heater_grid_Wh"] > 0


def test_cold_braking_is_refused_and_counted():
    """v0.11.2: below 0 degC the charge map refuses braking current; the friction brakes take it, and the
    results say how much. A heater that warms the cells wins some of it back."""
    st = StudySpec(
        validate(
            _doc(
                duty={"type": "wltc", "cycles": 1},
                space={"topologies": ["none"], "heaters_kW": [0, 3]},
                options={"edge_cells": False},
            )
        )
    ).build()
    bare, heated = (evaluate_module_design(st, d, inlet=False) for d in st.designs())
    assert bare["regen_lost_Wh"] > 0 and bare["charge_held_min"] > 0
    assert heated["regen_lost_Wh"] < bare["regen_lost_Wh"]
    assert bare["regen_lost_kWh"] == pytest.approx(bare["regen_lost_Wh"] * N / 1e3)
    # v0.11.3: what the heater wins back is braking taken back, and refused braking is energy the design costs
    assert heated["regen_in_Wh"] > bare["regen_in_Wh"] >= 0.0
    assert heated["regen_in_kWh"] == pytest.approx(heated["regen_in_Wh"] * N / 1e3)
    assert 0 <= bare["regen_recovered_pct"] < heated["regen_recovered_pct"] < 100
    for r in (bare, heated):
        parts = r["fan_pump_Wh"] + r["chiller_Wh"] + r["heater_Wh"] + r["regen_lost_Wh"]
        assert r["aux_energy_Wh"] == pytest.approx(parts)
    # A warm study refuses nothing
    warm = StudySpec(
        validate(
            _doc(
                ambient=25.0,
                duty={"type": "wltc", "cycles": 1},
                space={"topologies": ["none"]},
                options={"edge_cells": False},
            )
        )
    ).build()
    w = evaluate_module_design(warm, warm.designs()[0], inlet=False)
    assert w["regen_lost_Wh"] == 0.0 and w["regen_in_Wh"] > 0 and w["regen_recovered_pct"] == pytest.approx(100.0)
