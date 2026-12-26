"""The charge map (v0.7.4): a charger that holds the current to what the datasheet allows."""

import dataclasses
import math

import pytest

from packtherm.cells import CELLS
from packtherm.design import DutyCycle
from packtherm.electrothermal import charge_map_notes, charge_map_summary, simulate_cell

LFP = CELLS["LFP280-LUMPED"]


def _charge(cell, T_C, charger, c_rate=1.0):
    duty = DutyCycle.constant(c_rate, mode="charge", soc_limits=(0.1, 0.9))
    res, load = simulate_cell(
        cell, duty.profile(cell), duty.event_duration() + 4 * 3600, 20.0, T_C + 273.15,
        pcm_thickness=0.0, soc0=0.1, soc_limits=(0.1, 0.9), T_initial=T_C + 273.15, charger=charger,
    )  # fmt: skip
    return res, load


def test_the_bands():
    cap = LFP.capacity_Ah
    assert LFP.charge_limit_A(-1.0) == 0.0  # below the map: not allowed
    assert LFP.charge_limit_A(5.0) == pytest.approx(0.2 * cap)
    assert LFP.charge_limit_A(25.0) == pytest.approx(1.0 * cap)
    assert LFP.charge_limit_A(47.0) == pytest.approx(0.2 * cap)
    assert LFP.charge_limit_A(55.0) == pytest.approx(0.1 * cap)  # the top edge is in its band
    assert LFP.charge_limit_A(56.0) == 0.0
    m50 = CELLS["M50"]  # no map: one band from its charging temperatures, any current in it
    assert m50.charge_bands == ((m50.T_min_charge_C, m50.T_max_charge_C, None),)
    assert m50.charge_limit_A(25.0) is None and m50.charge_limit_A(-1.0) == 0.0
    bare = dataclasses.replace(m50, T_min_charge_C=None, T_max_charge_C=None)
    assert bare.charge_bands is None and bare.charge_limit_A(-40.0) is None
    with pytest.raises(ValueError, match="charge-map band"):
        dataclasses.replace(m50, charge_map=((10.0, 0.0, 1.0),))


def test_off_by_default_so_measured_tests_replay_as_measured():
    _, load = _charge(LFP, 5.0, charger=False)
    s = charge_map_summary(LFP, load)
    assert {k: s[k] for k in ("charge_held_min", "charge_late_min", "charge_left_pct", "regen_lost_Wh", "regen_in_Wh")} == {
        "charge_held_min": 0.0,
        "charge_late_min": 0.0,
        "charge_left_pct": 0.0,
        "regen_lost_Wh": 0.0,
        "regen_in_Wh": 0.0,
    }
    assert math.isnan(s["regen_recovered_pct"])  # no braking in a charge
    assert load.arrays()["current_A"].min() == pytest.approx(-LFP.capacity_Ah)  # the 1C asked for, at 5 degC


def test_a_cold_charge_is_held_back_and_made_up():
    _, load = _charge(LFP, 5.0, charger=True)
    a = load.arrays()
    assert -a["current_A"][0] == pytest.approx(0.2 * LFP.capacity_Ah)  # 0.2C from 0 to 10 degC, until it warms
    assert -a["current_A"].min() <= LFP.capacity_Ah + 1e-9  # then the 1C asked for, from 10 degC
    s = charge_map_summary(LFP, load)
    assert s["charge_held_min"] > 30 and s["charge_late_min"] > 60 and s["charge_left_pct"] < 1.0
    assert load.soc == pytest.approx(0.9, abs=1e-6)  # the charge still reaches its target, later
    assert "held the current back" in charge_map_notes(LFP, load)[0]


def test_below_the_map_the_charge_is_left_undone():
    _, load = _charge(LFP, -5.0, charger=True)
    s = charge_map_summary(LFP, load)
    assert s["charge_left_pct"] > 70  # never warm enough to charge
    assert any("not charged at the end" in n for n in charge_map_notes(LFP, load))


def test_a_mild_charge_is_untouched():
    _, load = _charge(LFP, 20.0, charger=True, c_rate=0.5)
    assert charge_map_summary(LFP, load)["charge_held_min"] == 0.0


def test_braking_is_limited_but_not_owed():
    """v0.8.2: a drive cycle's braking current is held to the map, but nothing it holds back is owed or made up."""
    m50 = CELLS["M50"]
    steps = ((60.0, 1.0), (30.0, -0.5), (60.0, 0.0), (60.0, 1.0))  # drive, brake, stand, drive
    T = -5.0 + 273.15  # below the M50's charging range: braking is not allowed
    for regen, owed in ((False, True), (True, False)):
        duty = DutyCycle("cold drive", steps=steps, soc0=0.9, soc_limits=(0.1, 1.0), regen=regen)
        _, load = simulate_cell(
            m50, duty.profile(m50), duty.event_duration() + 600, 10.0, T,
            pcm_thickness=0.0, soc0=0.9, soc_limits=(0.1, 1.0), T_initial=T, charger=True, regen=regen,
        )  # fmt: skip
        a = load.arrays()
        assert a["current_A"].min() >= 0.0  # held back either way
        assert load.charge_held_s == pytest.approx(30.0, abs=1.0)
        assert (load.charge_owed_As > 0) is owed
        assert ("braking" in " ".join(charge_map_notes(m50, load))) is regen
    # A WLTC is braking, a road trip's charge is a charge.
    from packtherm.ev import Pack, Vehicle, road_trip_duty, wltc_duty

    pack = Pack.for_energy(m50, 75, 400)
    assert wltc_duty(m50, pack, Vehicle(), cycles=1).regen
    assert not road_trip_duty(m50, pack, Vehicle()).regen
