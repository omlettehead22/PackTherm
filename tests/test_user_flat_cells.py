"""Your own prismatic and pouch cells from their datasheets (v0.8.0)."""

import math
from pathlib import Path

import pytest

from packtherm.cells import CELLS
from packtherm.study import StudySpec, parse
from packtherm.user_cells import CellError, cell_from_spec, cell_summary, load_cell, validate_cell

EX = Path(__file__).resolve().parents[1] / "docs" / "examples"
CALB = {
    "name": "CALB",
    "format": "prismatic",
    "thickness_mm": 26.66,
    "width_mm": 148.24,
    "height_mm": 105.9,
    "capacity_Ah": 58,
    "V_nominal": 3.67,
    "mass_g": 926,
    "DCIR_mOhm": 1.55,
}


def test_the_calb_from_its_datasheet_is_the_library_lumped_calb():
    """Every value the model uses is the library's lumped CALB's, so every result is."""
    u, lib = cell_from_spec(validate_cell(CALB)[0]), CELLS["CALB-LUMPED"]
    assert u.is_flat and u.form_factor == "prismatic"
    for f in ("capacity_Ah", "thickness", "width", "height", "mass", "R0_25C", "cp", "k_radial", "k_axial",
              "Ea_R", "slow_share", "slow_tau_s", "slow_Ea_R", "tab_share"):  # fmt: skip
        assert getattr(u, f) == getattr(lib, f), f
    assert u.dUdT(0.5) == lib.dUdT(0.5)
    assert u.model_label == "user-defined, lumped DCIR"


def test_the_lf280k_example():
    spec, warnings = validate_cell(__import__("yaml").safe_load((EX / "user_cell_eve_lf280k.yaml").read_text()))
    assert warnings == []
    c = load_cell(EX / "user_cell_eve_lf280k.yaml")
    assert (c.thickness, c.width, c.height) == (72.0e-3, 173.6e-3, 204.6e-3)
    assert c.charge_map == ((0.0, 45.0, 1.0), (45.0, 55.0, 0.5))
    assert c.charge_limit_A(50.0) == pytest.approx(140.0) and c.charge_limit_A(-1.0) == 0.0
    s = cell_summary(spec)
    assert s["shape"] == "flat" and s["energy_density_Wh_L"] == pytest.approx(350, abs=1)


@pytest.mark.parametrize(
    "change, err",
    [
        ({"thickness_mm": None}, "thickness_mm: required for a prismatic cell"),
        ({"diameter_mm": 20}, "a flat cell has no diameter"),
        ({"thickness_mm": 200}, "outside 2-100 mm"),
        ({"thickness_mm": 0.0267}, "sizes are in millimetres"),
        ({"thickness_mm": 120, "width_mm": 100}, "swapped"),
        ({"DCIR_mOhm": 0.00155}, "milliohms"),
        ({"mass_g": 0.926}, "grams"),
        ({"capacity_Ah": 58000}, "not mAh"),
        ({"tab_share": 0.6}, "tab_share"),
        ({"charge_map": [[10, 0, 1.0]]}, "charge_map"),
        ({"charge_map": [[0, 10]]}, "charge_map"),
        ({"DCIR_cold_mOhm": 1.0}, "not above DCIR_mOhm"),
        ({"DCIR_cold_mOhm": 3.0, "Ea_kJ_mol": 25}, "not both"),
    ],
)
def test_implausible_or_invalid_flat_cells_are_rejected(change, err):
    doc = {k: v for k, v in {**CALB, **change}.items() if v is not None}
    with pytest.raises(CellError, match=err):
        validate_cell(doc)


def test_flat_keys_on_a_can_are_rejected():
    can = {"name": "t", "format": 21700, "capacity_Ah": 5.0, "V_nominal": 3.6, "mass_g": 69, "DCIR_mOhm": 22}
    for k, v in (("thickness_mm", 10), ("width_mm", 50), ("tab_share", 0.1)):
        with pytest.raises(CellError, match="only for flat cells"):
            validate_cell({**can, k: v})
    # A charge map and a cold resistance are for any cell.
    c = cell_from_spec(validate_cell({**can, "charge_map": [[0, 45, 1.0]], "DCIR_cold_mOhm": 44})[0])
    assert c.charge_map == ((0.0, 45.0, 1.0),)


def test_a_cold_resistance_sets_the_rise_in_the_cold():
    c = cell_from_spec(validate_cell({**CALB, "DCIR_cold_mOhm": 3.1, "T_cold_C": 0})[0])
    assert c.resistance(0.5, 273.15) / c.resistance(0.5, 298.15) == pytest.approx(3.1 / 1.55, rel=1e-9)
    assert c.Ea_R / 1e3 == pytest.approx(8.314462618 * math.log(2.0) / (1 / 273.15 - 1 / 298.15) / 1e3)


def test_a_study_with_your_own_flat_cell():
    s = parse(
        "packtherm_study: 1\nduty: {type: constant, c_rate: 1}\ncell:\n"
        + "".join(f"  {k}: {v}\n" for k, v in CALB.items())
    )
    st = StudySpec(s).build()
    assert st.cell.is_flat and st.cell.user_defined
    assert "fins" in st.topologies and "ribbon" not in st.topologies  # a flat cell's layouts (v0.7.1)
