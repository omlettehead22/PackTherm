"""Cost per pack (v0.11.0): parts priced from the hardware masses, plus running cost."""

import math

import pytest

from packtherm.cells import LG_M50
from packtherm.cost import (
    PRICE_KEYS,
    PRICE_SOURCES,
    Prices,
    filler_kg,
    pack_cost,
    repeats_per_year,
    running_cost,
    with_overrides,
)
from packtherm.hardware import PackHardware, hardware_mass_per_cell
from packtherm.module import AirFlow, BottomPlate, Layout, Module, module_mass_per_cell_kg
from packtherm.study import StudyError, validate

CELL = LG_M50
PACK = PackHardware()
N = PACK.cells(CELL)


def test_every_price_has_a_source_and_a_sane_range():
    p = Prices()
    assert set(PRICE_SOURCES) == set(PRICE_KEYS)
    for k in PRICE_KEYS:
        lo, hi = getattr(p, k)
        assert 0 < lo <= hi, k
        assert PRICE_SOURCES[k].strip()


def test_cold_plate_cost_by_hand():
    m = Module(Layout("hex", 2.0), "RT42", BottomPlate())
    hw = hardware_mass_per_cell(CELL, m, PACK)
    m_fill = module_mass_per_cell_kg(CELL, m)
    p = Prices()
    c = pack_cost(CELL, hw, m_fill, "RT42", "liquid", False, PACK, p)
    for end in (0, 1):
        assert c["aluminium"][end] == pytest.approx(N * hw["aluminium"] * p.aluminium_kg[end])
        assert c["coolant"][end] == pytest.approx(N * hw["coolant"] * p.coolant_kg[end])
        assert c["interface"][end] == pytest.approx(N * hw["interface"] * p.interface_kg[end])
        assert c["filler"][end] == pytest.approx(N * m_fill * p.pcm_kg[end])
        assert c["pack_units"][end] == pytest.approx(p.liquid_loop_pack[end])
        assert c["total"][end] == pytest.approx(sum(v[end] for k, v in c.items() if k != "total"))
    # A chiller adds its unit, and nothing else.
    chilled = pack_cost(CELL, hw, m_fill, "RT42", "liquid", True, PACK, p)
    assert chilled["total"][1] - c["total"][1] == pytest.approx(p.chiller_pack[1])


def test_air_and_sealed_designs():
    p = Prices()
    air = Module(Layout("hex", 2.0), None, AirFlow())
    c = pack_cost(CELL, hardware_mass_per_cell(CELL, air, PACK), 0.0, None, "air", False, PACK, p)
    assert c["total"] == pytest.approx(p.air_system_pack)
    sealed = Module(Layout("hex", 2.0), None, None)
    c = pack_cost(CELL, hardware_mass_per_cell(CELL, sealed, PACK), 0.0, None, "natural", False, PACK, p)
    assert c["total"] == (0.0, 0.0)


def test_filler_prices():
    p = Prices()
    assert filler_kg(None, p) == (0.0, 0.0)
    assert filler_kg("FOAM", p) == p.foam_kg
    assert filler_kg("RT31", p) == p.pcm_kg
    eg = filler_kg("RT31-EG", p)
    assert eg == pytest.approx(tuple(0.9 * a + 0.1 * b for a, b in zip(p.pcm_kg, p.graphite_kg)))
    with pytest.raises(ValueError, match="no price"):
        filler_kg("WAX99", p)


def test_running_cost_repeats_the_duty_once_a_day():
    assert repeats_per_year(3600.0) == pytest.approx(365.25)
    assert repeats_per_year(86400.0) == pytest.approx(365.25)  # exactly a day is still once a day
    assert repeats_per_year(2.5 * 86400) == pytest.approx(365.25 / 3)
    p = Prices()
    kWh, gbp = running_cost(2.0, 1000, 3600.0, 8.0, p)
    assert kWh == pytest.approx(2.0 * 1000 * 365.25 * 8 / 1e3)
    assert gbp == pytest.approx((kWh * p.electricity_kWh[0], kWh * p.electricity_kWh[1]))
    assert running_cost(2.0, 1000, 3600.0, 0.0, p)[0] == 0.0


def test_overrides():
    p = with_overrides(Prices(), {"aluminium_kg": 4, "chiller_pack": [10, 30]})
    assert p.aluminium_kg == (4.0, 4.0)
    assert p.chiller_pack == (10.0, 30.0)
    for bad in ({"gold_kg": 1}, {"aluminium_kg": [5, 2]}, {"aluminium_kg": -1}, {"aluminium_kg": [1, 2, 3]}):
        with pytest.raises(ValueError):
            with_overrides(Prices(), bad)


def _doc(**options):
    return {"packtherm_study": 1, "cell": "M50", "duty": {"type": "constant"}, "options": options}


def test_study_options_set_prices():
    from packtherm.study import StudySpec

    st = StudySpec(validate(_doc(electricity_p_kWh=20, prices={"pcm_kg": [2, 4]})))
    p = st.build().prices
    assert p.electricity_kWh == pytest.approx((0.2, 0.2))
    assert p.pcm_kg == (2.0, 4.0)
    p = StudySpec(validate(_doc(electricity_p_kWh=[7, 30]))).build().prices
    assert p.electricity_kWh == pytest.approx((0.07, 0.30))
    assert StudySpec(validate(_doc())).build().prices == Prices()
    assert StudySpec(validate(_doc(electricity_p_kWh=[]))).build().prices == Prices()  # the site's cleared field
    assert StudySpec(validate(_doc(electricity_p_kWh=[12]))).build().prices.electricity_kWh == pytest.approx((0.12, 0.12))
    for bad in (_doc(electricity_p_kWh=[30, 7]), _doc(electricity_p_kWh=-1), _doc(prices={"gold_kg": 1})):
        with pytest.raises(StudyError):
            validate(bad)


def test_published_scale():
    """A 60 kWh pack's cold plate, interface and loop land in BatPaC's order of magnitude."""
    m = Module(Layout("hex", 2.0), None, BottomPlate())
    c = pack_cost(CELL, hardware_mass_per_cell(CELL, m, PACK), 0.0, None, "liquid", False, PACK)
    lo, hi = c["total"]
    assert 20 < lo < hi < 1000
    assert math.isfinite(hi)
