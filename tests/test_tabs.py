"""Heat in the tabs and terminals (v0.7.3): part of the cell's heat, put in at the top."""

import dataclasses

import numpy as np
import pytest

from packtherm.cells import CELLS
from packtherm.electrothermal import constant_current
from packtherm.module import BottomPlate, Coolant, Layout, Module, simulate_module

CALB = CELLS["CALB"]


def _run(cell, cooling, c_rate=2.0, minutes=20.0):
    return simulate_module(
        cell, Module(Layout(gap_mm=2.0), None, cooling), constant_current(cell, c_rate), minutes * 60.0, 30.0, nz=6
    )


def test_tab_resistance_is_a_share_of_the_cells():
    assert CALB.R_tab == pytest.approx(0.05 * CALB.R0_25C)
    assert CELLS["M50"].R_tab == 0.0  # cans: none
    with pytest.raises(ValueError, match="tab_share"):
        dataclasses.replace(CALB, tab_share=0.6)


def test_tab_heat_is_moved_to_the_top_not_added():
    plate = BottomPlate(coolant=Coolant(0.5))
    none, tabs = (_run(dataclasses.replace(CALB, tab_share=s), plate) for s in (0.0, 0.10))
    # The same heat in total, step by step (to the 0.3 % the changed mean temperature moves the resistance) ...
    np.testing.assert_allclose(tabs.res.heat_W, none.res.heat_W, rtol=1e-2)
    # ... but more of it at the top, furthest from the plate: a hotter top and a wider spread.
    assert tabs.T_peak_C > none.T_peak_C + 0.1
    assert tabs.dT_cell_max > none.dT_cell_max + 0.1


def test_tab_heat_grows_with_the_share():
    plate = BottomPlate(coolant=Coolant(0.5))
    peaks = [_run(dataclasses.replace(CALB, tab_share=s), plate).T_peak_C for s in (0.0, 0.05, 0.10)]
    assert peaks[0] < peaks[1] < peaks[2]
    # Close to linear in the share: the second 5 % adds about what the first did.
    assert peaks[2] - peaks[1] == pytest.approx(peaks[1] - peaks[0], rel=0.2)


def test_the_load_reports_the_tab_heat():
    from packtherm.electrothermal import ElectroThermalLoad

    load = ElectroThermalLoad(CALB, constant_current(CALB, 1.0))
    load.power(0.0, 10.0, 298.15)
    assert load.tab_W == pytest.approx(CALB.R_tab * CALB.capacity_Ah**2, rel=1e-6)
