"""Flat cells (v0.7.0): the finite-volume line through a slab, against exact solutions."""

import math

import numpy as np
import pytest

from packtherm.model import build_grid, simulate
from packtherm.params import Geometry, Material, Params

A = 6.5e-3  # m, half the thickness of a 13 mm cell
CELL = Material(rho=2400.0, cp=1000.0, k=1.0)  # through the layers: k about 1 W/m K
THIN_CASE = Material(rho=2700.0, cp=900.0, k=1e4)  # a 50 um wall with no resistance or mass to speak of


def slab(n=130, case=50e-6, width=0.1, length=0.2):
    g = Geometry(
        r_cell=A, r_pcm=A, r_case=A + case, length=length, n_cells=n, shape="slab", width=width, exact_volumes=True
    )
    return Params().with_(geometry=g, cell=CELL, case=THIN_CASE)


def test_slab_volumes_and_areas():
    P = slab(width=0.1, length=0.2)
    g = build_grid(P)
    cell = g.region == 1
    # The two mirrored halves: the whole cell, 13 mm x 100 mm x 200 mm.
    assert g.volume[cell].sum() == pytest.approx(2 * A * 0.1 * 0.2, rel=1e-9)
    assert g.outer_area == pytest.approx(2 * 0.1 * 0.2)  # both faces
    with pytest.raises(ValueError):
        Geometry(r_cell=A, r_pcm=A, r_case=A + 1e-3, shape="slab")  # no width
    with pytest.raises(ValueError):
        Geometry(r_cell=A, r_pcm=A, r_case=A + 1e-3, shape="prism", width=0.1)


def test_steady_parabola_through_the_thickness():
    """Uniform heat q, both faces cooled by h: mid-plane rise q a^2/(2k) + q a/h."""
    q, h = 2.0e4, 200.0  # W/m^3 (about 5 W in this cell), W/m^2 K
    P = slab()
    res = simulate(P, heat_source=lambda t: q, duration=8000.0, h=h)
    T_env = P.T_initial
    expected = q * A**2 / (2 * CELL.k) + q * A / h
    assert res.T_max[-1] - T_env == pytest.approx(expected, rel=2e-3)
    # The spread is between node centres, half a node in from the mid-plane and from the face.
    dr = build_grid(P).dr
    assert res.dT_cell[-1] == pytest.approx(q / (2 * CELL.k) * ((A - dr / 2) ** 2 - (dr / 2) ** 2), rel=1e-3)
    assert abs(res.balance_error_pct) < 1e-6


def test_adiabatic_slab_warms_uniformly():
    q, t_end = 2.0e4, 600.0
    P = slab(case=1e-3)
    res = simulate(P, heat_source=lambda t: q, duration=t_end, h=0.0)
    g = build_grid(P)
    heat_capacity = (g.volume * np.where(g.region == 1, CELL.rho * CELL.cp, THIN_CASE.rho * THIN_CASE.cp)).sum()
    rise = q * g.volume[g.region == 1].sum() * t_end / heat_capacity
    T_mean = (
        res.T[:, -1] * g.volume * np.where(g.region == 1, CELL.rho * CELL.cp, THIN_CASE.rho * THIN_CASE.cp)
    ).sum() / heat_capacity
    assert T_mean - P.T_initial == pytest.approx(rise, rel=1e-6)


def test_transient_mid_plane_after_a_step_in_face_temperature():
    """Faces held at T_env from t = 0 (h very large): the classic series for the mid-plane."""
    P = slab(n=260)
    dT0 = -10.0  # the cell starts 10 K above the faces
    res = simulate(
        P.with_(T_initial=P.T_initial), heat_source=lambda t: 0.0, duration=400.0, h=1e7, T_env=P.T_initial + dT0
    )
    alpha = CELL.k / (CELL.rho * CELL.cp)

    def theta(t):  # (T_mid - T_face) / (T_0 - T_face)
        return sum(
            4
            * (-1) ** n
            / ((2 * n + 1) * math.pi)
            * math.exp(-((2 * n + 1) ** 2) * math.pi**2 * alpha * t / (4 * A**2))
            for n in range(60)
        )

    for t in (60.0, 150.0, 300.0):
        i = int(np.argmin(abs(res.t - t)))
        T_mid = res.T_max[i]  # the hottest cell node is the one at the mid-plane
        assert (T_mid - (P.T_initial + dT0)) / (-dT0) == pytest.approx(theta(res.t[i]), abs=5e-3)


class ConstantHeat:
    """A load giving the cell a fixed heat [W]."""

    def __init__(self, Q):
        self.Q = Q

    def power(self, t, dt, T_cell):
        return self.Q


def test_flat_cell_on_a_cold_plate_conducts_down_its_layers():
    """Thickness x height, base held at the coolant, faces adiabatic: the 1D answer along the height,
    a rise of q z (2H - z) / (2 k_along) above the base."""
    from packtherm.model2d import Axial, simulate_2d

    H, k_along, Q = 0.1, 25.0, 5.0
    P = slab(n=40, length=H)
    V = 2 * A * 0.1 * H
    q = Q / V
    nz = 40
    dz = H / nz
    T_c = P.T_initial
    res, T_top = simulate_2d(P, Axial(nz=nz, k_axial_cell=k_along), 6000.0, ConstantHeat(Q), lambda t, T, G: T_c, T_c)
    z_top = H - dz / 2  # the top layer's centre
    assert T_top[-1] - T_c == pytest.approx(q * z_top * (2 * H - z_top) / (2 * k_along), rel=2e-3)
    assert abs(res.balance_error_pct) < 1e-6


def _flat_cell(**kw):
    """A prismatic NMC cell of about the CALB L148N58A's size, lumped, with a flat resistance."""
    from packtherm.cells import Cell

    values = {
        "name": "flat test cell",
        "form_factor": "prismatic",
        "chemistry": "NMC811",
        "capacity_Ah": 58.0,
        "V_nominal": 3.67,
        "diameter": 0.0,
        "thickness": 26.66e-3,
        "width": 148.24e-3,
        "height": 100e-3,
        "mass": 0.926,
        "R0_25C": 0.8e-3,
        "R0_range": (0.6e-3, 1.0e-3),
        "cp": 1000.0,
        "k_radial": 1.0,
        "Ea_R": 0.0,
        "soc_factor": lambda soc: 1.0,
        "dUdT": lambda soc: 0.0,
    }
    values.update(kw)
    return Cell(**values)


def test_flat_cell_geometry_and_params():
    from packtherm.cells import params_for_cell

    c = _flat_cell()
    assert c.is_flat and c.radius == pytest.approx(13.33e-3)
    assert c.volume == pytest.approx(26.66e-3 * 148.24e-3 * 100e-3)
    assert c.surface_area == pytest.approx(2 * 148.24e-3 * 100e-3)
    P = params_for_cell(c, pcm_thickness=0.0, case_thickness=0.5e-3)
    g = build_grid(P)
    assert P.geometry.shape == "slab"
    assert g.volume[g.region == 1].sum() == pytest.approx(c.volume, rel=1e-2)  # to half a node
    with pytest.raises(ValueError):
        _flat_cell(width=0.0)
    with pytest.raises(ValueError):
        _flat_cell(diameter=21e-3)


def test_flat_cell_heats_and_conducts_like_its_slab():
    """1C through a flat cell with both faces cooled: heat I^2 R, mid-plane rise about q a^2 / (2k) + q a / h."""
    from packtherm.electrothermal import constant_current, simulate_cell

    c = _flat_cell()
    h = 300.0
    res, _load = simulate_cell(
        c,
        constant_current(c, 1.0),
        2400.0,
        h,
        298.15,
        pcm_thickness=0.0,
        case_thickness=50e-6,
        soc0=1.0,
        entropic=False,
    )
    Q = (58.0) ** 2 * 0.8e-3  # 2.69 W
    assert res.heat_W[-1] == pytest.approx(Q, rel=1e-6)
    q, a = Q / c.volume, c.thickness / 2
    # Not yet steady after 40 minutes (the cell's time constant is about half an hour), but the
    # through-thickness spread settles within minutes.
    assert res.dT_cell[-1] == pytest.approx(q * a**2 / (2 * c.k_radial), rel=0.02)
    assert abs(res.balance_error_pct) < 1e-6
