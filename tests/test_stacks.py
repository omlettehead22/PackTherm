"""Stacks of flat cells (v0.7.1): layout, fin plates, air in a flat gap, pads and the design study."""

import math

import pytest

from packtherm.cells import CELLS
from packtherm.electrothermal import constant_current
from packtherm.hardware import hardware_mass_per_cell
from packtherm.materials import PADS, get_pcm
from packtherm.module import (
    REF_CELL_WH,
    AirFlow,
    BottomPlate,
    Coolant,
    FinPlates,
    Interface,
    Layout,
    Module,
    SideRibbon,
    flat_air_flow,
    module_mass_per_cell_kg,
    pack_flow_scale,
    simulate_module,
)

CALB = CELLS["CALB-LUMPED"]
M50 = CELLS["M50"]


def test_stack_layout():
    lay = Layout(gap_mm=2.0)
    assert lay.pitch(CALB) == pytest.approx(CALB.thickness + 2e-3)
    assert lay.area_per_cell(CALB) == pytest.approx((CALB.thickness + 2e-3) * CALB.width)
    assert lay.unit_radius(CALB) == pytest.approx(CALB.thickness / 2 + 1e-3)  # half a pitch
    assert CALB.base_area == pytest.approx(CALB.thickness * CALB.width)
    # Cans are unchanged.
    assert lay.pitch(M50) == pytest.approx(M50.diameter + 2e-3)
    assert M50.base_area == pytest.approx(math.pi * M50.radius**2)


def test_filler_mass_fills_the_gaps_between_flat_cells():
    m = Module(Layout(gap_mm=2.0), "RT31", None)
    gap_volume = 2e-3 * CALB.width * CALB.height  # one gap per cell
    assert module_mass_per_cell_kg(CALB, m) == pytest.approx(get_pcm("RT31").rho * gap_volume)
    assert "FOAM" in PADS and get_pcm("FOAM").latent_heat == 0.0


def test_fin_gap_is_plate_and_bonds_in_series_across_and_in_parallel_along():
    fins = FinPlates(fin_mm=1.0, k_fin=200.0, tim=Interface(bond_line_mm=0.5, k=2.0))
    assert fins.min_gap_mm == pytest.approx(2.0)
    mat = fins.gap_material(2.0)
    assert mat.k == pytest.approx(2.0 / (1.0 / 200.0 + 1.0 / 2.0))  # about 3.96 W/m K across
    assert mat.k_along == pytest.approx((1.0 * 200.0 + 1.0 * 2.0) / 2.0)  # 101 W/m K along
    assert mat.latent_heat == 0.0
    with pytest.raises(ValueError):
        Module(Layout(gap_mm=1.5), None, fins)  # too narrow for the plate and its bonds
    with pytest.raises(ValueError):
        Module(Layout(gap_mm=2.0), "RT31", fins)  # the plate fills the gap
    # Hardware: the plate and its bond lines over the face, on top of the cold plate's parts.
    plate = hardware_mass_per_cell(CALB, Module(Layout(gap_mm=2.0), None, BottomPlate()))
    finned = hardware_mass_per_cell(CALB, Module(Layout(gap_mm=2.0), None, fins))
    face = CALB.width * CALB.height
    assert finned["aluminium"] - plate["aluminium"] == pytest.approx(2700.0 * 1e-3 * face)
    assert finned["interface"] - plate["interface"] == pytest.approx(fins.tim.rho * 1e-3 * face)


def test_air_in_a_long_flat_gap_reaches_the_parallel_plate_limit():
    """Slow air in a narrow gap, fully developed: Nu on Dh = 2 x gap near 8.2 (uniform flux, plates)."""
    f = flat_air_flow(CALB, Layout(gap_mm=1.0), AirFlow(flow_g_s_per_cell=0.05))
    assert f.regime == "laminar"
    assert 7.5 < f.Nu < 9.5


def test_reference_flows_scale_with_a_flat_cells_energy():
    """The loop and ducting see the same pack flow: a flat cell's references are per M50 of energy."""
    assert pack_flow_scale(M50) == 1.0
    assert pack_flow_scale(CALB) == pytest.approx(58.0 * 3.67 / REF_CELL_WH)
    s = pack_flow_scale(CALB)
    # A CALB at s times an M50's flow pays s times the M50's loop pressure work.
    m50 = simulate_module(
        M50, Module(Layout(), None, BottomPlate(coolant=Coolant(0.05))), constant_current(M50, 0.0), 60.0, 25.0, nz=4
    )
    calb = simulate_module(
        CALB,
        Module(Layout(), None, BottomPlate(coolant=Coolant(0.05 * s))),
        constant_current(CALB, 0.0),
        60.0,
        25.0,
        nz=4,
    )
    loop_only = lambda r: r.module.cooling.coolant.pump_power_W_per_cell(0.0)
    assert loop_only(m50) == pytest.approx(Coolant(0.05).pump_power_W_per_cell(0.0))
    assert calb.pump_W_per_cell > 0
    # The loop share alone: s x flow at the same pressure drop, so s times the M50's.
    from dataclasses import replace

    c = Coolant(0.05 * s)
    scaled = replace(c, flow_ref_g_s=c.flow_ref_g_s * s)
    assert scaled.pump_power_W_per_cell(0.0) == pytest.approx(s * Coolant(0.05).pump_power_W_per_cell(0.0))


@pytest.mark.parametrize(
    "module",
    [
        Module(Layout(gap_mm=2.0), None, None),
        Module(Layout(gap_mm=2.0), "RT31", BottomPlate(coolant=Coolant(0.6))),
        Module(Layout(gap_mm=2.0), None, FinPlates(coolant=Coolant(0.6))),
        Module(Layout(gap_mm=3.0), None, AirFlow(flow_g_s_per_cell=2.0)),
    ],
    ids=["sealed", "plate+RT31", "fins", "air"],
)
def test_flat_stacks_conserve_energy(module):
    r = simulate_module(CALB, module, constant_current(CALB, 1.0), 1800.0, 25.0, nz=6, edge=True)
    assert abs(r.res.balance_error_pct) < 1e-5
    assert 25.0 < r.T_peak_C < 70.0


def test_fins_cool_a_thin_pouch_better_than_its_base_alone():
    """A 10.5 mm pouch 144 mm tall conducts poorly down its height: plates along its faces help."""
    pouch = CELLS["TURNIGY-LUMPED"]
    run = lambda m: simulate_module(pouch, m, constant_current(pouch, 3.0), 1200.0, 25.0, nz=8)
    base = run(Module(Layout(gap_mm=2.0), None, BottomPlate(coolant=Coolant(0.1))))
    fins = run(Module(Layout(gap_mm=2.0), None, FinPlates(coolant=Coolant(0.1))))
    assert fins.T_peak_C < base.T_peak_C - 1.0


def test_side_ribbons_are_for_cans_and_fins_for_flat_cells():
    from packtherm.design import DutyCycle
    from packtherm.module_design import ModuleStudy

    duty = DutyCycle.constant(1.0)
    with pytest.raises(ValueError, match="ribbon"):
        ModuleStudy(CALB, duty, topologies=("bottom", "ribbon"))
    with pytest.raises(ValueError, match="fins"):
        ModuleStudy(M50, duty, topologies=("bottom", "fins"))
    with pytest.raises(ValueError):
        simulate_module(CALB, Module(Layout(gap_mm=5.0), None, SideRibbon()), constant_current(CALB, 1.0), 60.0, 25.0)


def test_study_files_fit_their_defaults_to_a_flat_cell():
    from packtherm.study import StudySpec, validate

    load_study = lambda doc: StudySpec(validate(doc))
    spec = {"packtherm_study": 1, "cell": "CALB-LUMPED", "ambient_C": 25, "duty": {"type": "constant", "c_rate": 1}}
    st = load_study(spec).build()
    assert "ribbon" not in st.topologies and "fins" in st.topologies
    s = pack_flow_scale(CALB)
    assert st.coolant_flows_g_s == tuple(float(f"{q * s:.2g}") for q in (0.02, 0.05))
    assert any("default coolant flows are scaled" in r for r in st.remarks)
    given = load_study({**spec, "design_space": {"coolant_flows_g_s": [0.3]}}).build()
    assert given.coolant_flows_g_s == (0.3,)  # given flows are used as given
