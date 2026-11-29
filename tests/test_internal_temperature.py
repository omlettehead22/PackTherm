"""The volume-average temperature in replays (v0.6.19): a test logs the surface, the cell works inside."""

import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from packtherm.cells import LG_HG2_LUMPED, LG_M50, get_cell
from packtherm.ecm import internal_rise
from packtherm.fitting.cellfile import ecm_doc, ecm_from_doc
from packtherm.fitting.circuit import CircuitModel
from packtherm.fitting.testlist import TestListError, _internal, read_test_list


def test_rise_by_hand():
    c = LG_HG2_LUMPED
    Rth, tau = internal_rise(c.diameter, c.height, c.mass, c.cp, c.k_radial)
    r = c.diameter / 2
    rho = c.mass / (math.pi * r * r * c.height)
    assert Rth == pytest.approx(1 / (8 * math.pi * c.k_radial * c.height))
    assert tau == pytest.approx(r * r / (2.405**2 * c.k_radial / (rho * c.cp)), rel=1e-3)
    assert 0.3 < Rth < 0.7 and 15 < tau < 40  # an 18650 at 1.2 W/(m K): about half a kelvin per watt


def _replay(ecm, T_C=-20.0, amps=4.0, n=1800):
    t = np.arange(0.0, n, 1.0)
    I = np.full(t.size, amps)
    I[0] = 0.0
    soc = 0.9 - np.concatenate([[0.0], np.cumsum(I[1:])]) / 3600 / 3.0
    return CircuitModel().simulate(ecm, t, I, soc, np.full(t.size, T_C + 273.15), I), soc


def test_off_unless_set_and_warmer_inside_when_set():
    e = LG_M50.ecm
    assert e.Rth_int == 0.0
    cold, soc = _replay(e)
    warm, _ = _replay(replace(e, Rth_int=0.5, tau_int=26.0))
    # Warmer inside: less resistance, a higher voltage under the same current, from the first interval on.
    assert np.all(warm[2:] > cold[2:])
    # Settled (tau_int 26 s, a steady current), as if replayed at the surface plus Rth x its own heat.
    warm, soc = _replay(replace(e, Rth_int=0.5, tau_int=26.0), T_C=0.0, amps=1.0, n=600)
    q = 1.0 * (e.ocv(float(soc[-1]), 273.15 + 0.5 * 0.1) - warm[-1])
    hot, _ = _replay(e, T_C=0.5 * q, amps=1.0, n=600)
    assert 0.0 < q < 0.5
    assert warm[-1] == pytest.approx(hot[-1], abs=1e-3)


def test_cell_file_round_trip():
    from importlib import resources

    import yaml

    doc = yaml.safe_load((resources.files("packtherm") / "data" / "lg_hg2_fitted.yaml").read_text())
    x = replace(ecm_from_doc(doc), Rth_int=0.4997, tau_int=26.2)
    doc["model"]["ecm"] = ecm_doc(x)
    assert doc["model"]["ecm"]["internal_temperature"] == {"K_per_W": 0.4997, "tau_s": 26.2}
    back = ecm_from_doc(doc)
    assert (back.Rth_int, back.tau_int) == pytest.approx((0.4997, 26.2))


def test_test_lists_turn_it_on_from_the_like_cell(tmp_path):
    tl = read_test_list("docs/examples/fitting/lg_hg2_tests.yaml")
    assert tl.internal_temperature
    c = get_cell(tl.like)
    assert _internal(tl) == pytest.approx(internal_rise(c.diameter, c.height, c.mass, c.cp, c.k_radial))
    src = Path("docs/examples/fitting/lg_hg2_tests.yaml").read_text()
    for value, ok in (("false", True), ('"yes"', False)):
        # Beside the real one, so its relative paths to the data still resolve.
        p = Path("docs/examples/fitting") / f"_{tmp_path.name}.yaml"
        p.write_text(src.replace("like: HG2-LUMPED", f"like: HG2-LUMPED\ninternal_temperature: {value}"))
        try:
            if ok:
                assert _internal(read_test_list(p)) is None
            else:
                with pytest.raises(TestListError, match="internal_temperature"):
                    read_test_list(p)
        finally:
            p.unlink()
