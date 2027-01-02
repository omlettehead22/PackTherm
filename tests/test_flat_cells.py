"""The flat cells (v0.7.0): fitted from their own tests and shipped as fitted."""

from __future__ import annotations

from itertools import pairwise
from pathlib import Path

import numpy as np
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


def test_near_empty_lift_does_not_flatten_the_curve():
    """v0.15.1.1: the cell's own drop, 24 times larger near empty, lifted the curve's empty end above its plateau,
    and the curve, made to rise with charge, came out flat."""
    from packtherm.fitting.ocv import _grid, _own_drop_back

    soc = np.linspace(1.0, 0.0, 2001)
    true = 3.2 + 0.08 * soc - 0.6 * np.exp(-soc / 0.02)

    def rise(s):
        return 1.0 + 24.0 * np.exp(-s / 0.026)

    def small(s):
        return 1.0 + 2.0 * np.exp(-s / 0.05)

    V = true - 0.032 * np.minimum(1.0 + 3.0 * np.exp(-soc / 0.026), rise(soc))  # the cell's own rise is smaller
    got = _grid(soc, _own_drop_back(soc, V, 0.032, rise))
    want = np.interp(np.linspace(0, 1, 101), soc[::-1], true[::-1])
    assert np.max(np.abs(got - want)[20:]) < 2e-3  # was 110 mV and more, at every state of charge
    assert np.all(np.diff(got) >= 0)
    # a drop that lifts nothing above the curve is added as it is
    assert np.array_equal(_own_drop_back(soc, V, 0.01, small), V + 0.01 * small(soc))


def test_the_280_ah_cell_runs_in_the_cold_as_it_does_warm():
    """Its 15 degC curve was flat at 3.348 V until v0.15.1.1: it stopped at once at 0 degC."""
    from packtherm.ecm import ECMState

    c = CELLS["LFP280"]
    heat = []
    for T in (273.15, 283.15, 288.15, 293.15, 298.15):
        assert abs(c.ecm.ocv(0.5, T) - c.ecm.ocv(0.5, 298.15)) < 0.01
        assert c.ecm.ocv(0.9, T) - c.ecm.ocv(0.05, T) > 0.1
        s, soc, q, n = ECMState(), 1.0, 0.0, 0
        I = 0.25 * c.capacity_Ah
        while soc > 0.1:
            i, V = s.apply(c.ecm, I, soc, T, 20.0)
            assert i == I, f"stopped at {soc:.0%} at {T - 273.15:.0f} degC"
            q, n, soc = q + I * (c.ecm.ocv(soc, T) - V), n + 1, soc - I * 20.0 / 3600 / c.capacity_Ah
        heat.append(q / n)
    assert all(a > b for a, b in pairwise(heat)) and heat[0] < 2 * heat[-1]
