"""The flat cells (v0.7.0): fitted from their own tests and shipped as fitted."""

from __future__ import annotations

from itertools import pairwise
from pathlib import Path

import pytest
import yaml

from packtherm.cells import CELLS
from packtherm.fitting.cellfile import dc_resistance

ROOT = Path(__file__).resolve().parents[1]
FLAT = {
    # key: (fitted file, lumped base, temperatures to check the resistance falls with, degC, coldest first)
    "CALB": ("calb_l148n58a_fitted.yaml", "CALB-LUMPED", (10, 25, 40)),
    "TURNIGY": ("turnigy_graphene_fitted.yaml", "TURNIGY-LUMPED", (-10, 0, 10, 25, 40)),
    "LFP280": ("tempest_lfp_280_fitted.yaml", "LFP280-LUMPED", (15, 20, 25, 30, 35)),
}


@pytest.mark.parametrize("key", FLAT)
def test_flat_cell_is_its_fitted_cell_file(key):
    file, base, temps = FLAT[key]
    cell, lumped = CELLS[key], CELLS[base]
    shipped = yaml.safe_load((ROOT / "src" / "packtherm" / "data" / file).read_text())
    example = yaml.safe_load((ROOT / "docs" / "examples" / "fitting" / file).read_text())
    assert shipped["model"] == example["model"] and shipped["open_circuit_voltage"] == example["open_circuit_voltage"]
    assert shipped["usable_in_studies"] is True and shipped["like"] == base
    assert cell.is_flat and cell.model_label == "circuit (fitted)" and not cell.user_defined
    for k in ("thickness", "width", "height", "mass", "cp", "k_radial", "form_factor"):
        assert getattr(cell, k) == getattr(lumped, k), k
    # The lumped cell's resistance is the fitted circuit's 10 s DC resistance, as for the cans.
    assert lumped.R0_25C == pytest.approx(dc_resistance(cell.ecm, capacity_Ah=cell.capacity_Ah), rel=0.02)
    # And it rises into the cold.
    R = [dc_resistance(cell.ecm, T=273.15 + T, capacity_Ah=cell.capacity_Ah) for T in temps]
    assert all(a > b for a, b in pairwise(R)), R
