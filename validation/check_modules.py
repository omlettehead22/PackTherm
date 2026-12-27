"""The module model against published cooling tests (v0.12.0).

Every other check in this folder is one cell in a chamber. These are the cooling hardware itself:

1. ``base``: a cell cooled through its base alone. Marzook et al. 2022 measured the heat an LG M50T and
   a Samsung 30Q pass through the base per kelvin between base and cap. Tests the roll's axial
   conductivity with the roll-end resistance (``BottomPlate.R_end``), on the 2D model a study uses.
2. ``plate``: a 252-cell module (12s21p Molicel P42A) on a cold plate. The difference between its upper and
   lower faces at 1C, against the 2D model.
3. ``air``: a 6s1p module of 32700 LFP cells in a 2.5 m/s stream. The heat is taken from the authors' own
   uncooled cell, so only the cooled run is tested.

The measured numbers are typed in from the papers (tables and text), with the source beside each.

Usage:  python validation/check_modules.py [--json]
"""

from __future__ import annotations

import json
import math
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

from packtherm.cells import LG_M50, params_for_cell
from packtherm.model import Sink, simulate
from packtherm.model2d import Axial, simulate_2d
from packtherm.module import AirFlow, BottomPlate, _coolant_temperature

KELVIN = 273.15
OLD_R_END = 5e-4  # m^2 K/W, the assumption up to v0.11.3

# M. Marzook et al., "Thermal evaluation of lithium-ion batteries: Defining the cylindrical cell cooling
# coefficient", J. Energy Storage (2022), CC BY 4.0: base cooling, all other surfaces insulated. W/K from
# the base to the positive cap, and the stated uncertainty.
BASE = {
    "LG M50T": {"diameter": 0.021, "height": 0.070, "W_K": 0.139, "pct": 2.8},
    "Samsung 30Q": {"diameter": 0.018, "height": 0.065, "W_K": 0.115, "pct": 1.5},
}

# Batteries 2026, 12(3), 107 (CC BY): 12s21p Molicel P42A on a cold plate, 20 degC coolant, 25 degC chamber.
# Thermistors on the busbars, seven on each face. Heat: the paper assumes 5 % of the module's power
# (222.5 W at 1C, 2225 W at 10C); it was not measured.
PLATE = {
    "cells": 252,
    "heat_W": {"1C": 222.5, "10C": 2225.0},
    "lower_C": {
        "1C": [20.9, 21.0, 21.3, 21.4, 21.6, 21.6, 21.7],
        "10C": [27.9, 28.2, 29.4, 31.4, 32.6, 33.5, 33.7],
    },
    "upper_C": {
        "1C": [24.9, 24.9, 25.0, 25.1, 25.1, 25.2, 25.2],
        "10C": [58.0, 58.2, 59.2, 59.3, 59.6, 59.8, 60.2],
    },
    "duration_s": {"1C": 0.8 * 3600.0, "10C": 0.7 * 360.0},  # to 20 % and to 30 % charge
}

# ASME J. Thermal Sci. Eng. Appl. 16(12) 121004: 6s1p 32700 LFP, 32 x 70 mm, 145 g, 2 mm apart, 900 s at 4C, 27 degC.
AIR = {
    "diameter": 0.032,
    "height": 0.070,
    "mass": 0.145,
    "heat_W_m3": 95_000.0,
    "duration_s": 900.0,
    "ambient_C": 27.0,
    "speed_m_s": 2.5,
    "gap_mm": 2.0,
    "uncooled_C": 58.1,
    "cooled_max_C": 55.8,
    "cooled_min_C": 54.4,
}


class Steady:
    """A constant heat."""

    def __init__(self, W: float):
        self.W = W

    def power(self, t: float, dt: float, T_cell: float) -> float:
        return self.W


def can(diameter: float, height: float, **kw):
    return replace(LG_M50, diameter=diameter, height=height, **kw)


def base_run(cell, R_end: float, heat_W: float, duration: float, dt: float = 10.0, nz: int = 32) -> dict:
    """A bare cell, insulated but for its base, on a sink at 20 degC: its top and its can base."""
    P = params_for_cell(cell, pcm_thickness=0.0, case_thickness=0.0, dr_target=5e-4)
    P = P.with_(T_initial=20.0 + KELVIN, solver=replace(P.solver, dt=dt, store_every=100_000))
    T_sink = 20.0 + KELVIN
    axial = Axial(nz, cell.k_axial, R_end, R_end)
    res, T_top = simulate_2d(P, axial, duration, Steady(heat_W), lambda t, T, G: T_sink, T_sink)
    return {"top_K": float(T_top[-1] - T_sink), "out_W": float(res.Q_sinks["coolant"][-1])}


def base(R_end: float) -> dict:
    out = {}
    for name, m in BASE.items():
        r = base_run(can(m["diameter"], m["height"]), R_end, 2.0, 7200.0)
        got = r["out_W"] / r["top_K"]
        out[name] = {"model_W_K": got, "measured_W_K": m["W_K"], "error_pct": 100 * (got / m["W_K"] - 1)}
    return out


def plate(R_end: float) -> dict:
    out = {}
    cell = can(0.021, 0.070)
    for rate, W in PLATE["heat_W"].items():
        r = base_run(cell, R_end, W / PLATE["cells"], PLATE["duration_s"][rate], dt=2.0)
        measured = float(np.mean(PLATE["upper_C"][rate]) - np.mean(PLATE["lower_C"][rate]))
        out[rate] = {"model_K": r["top_K"], "measured_K": measured}
    return out


def in_air(cell, heat_W: float, h: float, air: AirFlow | None = None, position: str = "outlet") -> float:
    """The cell's surface after the test [degC]. With ``air``, the air warms as it takes the cells' heat, as in
    a study: "inlet" is a cell in fresh air, "outlet" one behind the rows the air has already crossed."""
    P = params_for_cell(cell, pcm_thickness=0.0, case_thickness=0.0, dr_target=2e-4)
    T0 = AIR["ambient_C"] + KELVIN
    P = P.with_(T_initial=T0, solver=replace(P.solver, dt=5.0, store_every=100_000))

    def G(grid, params):
        g = np.zeros(grid.r.size)
        g[-1] = cell.surface_area / (grid.dr / (2 * cell.k_radial) + 1 / h)
        return g

    T_air = T0 if air is None else _coolant_temperature(T0, air, position)
    res = simulate(P, duration=AIR["duration_s"], load=Steady(heat_W), h=0.0, T_env=T0, sinks=[Sink(G, T_air, "air")])
    return float(res.T_surface[-1] - KELVIN)


def air() -> dict:
    """The uncooled cell sets the heat (still air, h 5-12 W/(m2 K)); the model then cools it.

    v0.14.0: up to v0.13.1 this gave every cell unlimited fresh air (``fresh_air_C`` here), which PackTherm's
    studies never do, and so found the module 9-13 K hotter than the model. At 2.5 m/s a 2 mm gap carries 0.42 g/s
    of air, which warms by over 10 K on one cell's heat. How many rows the air crossed isn't stated.
    """
    volume = math.pi * AIR["diameter"] ** 2 / 4 * AIR["height"]
    cell = can(AIR["diameter"], AIR["height"], mass=AIR["mass"], cp=1100.0, k_radial=0.35)
    gap_area = AIR["gap_mm"] * 1e-3 * AIR["height"]
    ref = AirFlow()
    stream = AIR["speed_m_s"] * gap_area * ref.rho * 1e3  # g/s through one gap
    h = AirFlow(flow_g_s_per_cell=stream, flow_ref_g_s=ref.flow_ref_g_s * AIR["height"] / 0.070).h
    stated = AIR["heat_W_m3"] * volume
    out = {
        "h_model": h,
        "stream_g_s": stream,
        "stated_heat_W": stated,
        "measured_C": [AIR["cooled_min_C"], AIR["cooled_max_C"]],
    }
    for h_still in (5.0, 12.0):
        a, b = (in_air(cell, W, h_still) for W in (4.0, 8.0))
        W = 4.0 + 4.0 * (AIR["uncooled_C"] - a) / (b - a)
        # The stream is shared by the rows it crosses, so each cell's share is stream / rows.
        hottest = {f"{n}_rows": in_air(cell, W, h, AirFlow(flow_g_s_per_cell=stream / n), "outlet") for n in (1, 2, 3)}
        out[f"still_h_{h_still:g}"] = {"heat_W": W, "fresh_air_C": in_air(cell, W, h), "hottest_C": hottest}
    return out


def correlations(diameter: float, speed: float, pitch: float) -> dict:
    """Published h for the same air: one cylinder alone (Churchill-Bernstein) and a staggered bank (Zukauskas)."""
    k, nu, Pr = 0.0263, 1.6e-5, 0.707
    Re = speed * diameter / nu
    one = 0.3 + 0.62 * Re**0.5 * Pr ** (1 / 3) / (1 + (0.4 / Pr) ** (2 / 3)) ** 0.25 * (
        1 + (Re / 282_000) ** (5 / 8)
    ) ** (4 / 5)
    long = pitch * math.sqrt(3) / 2  # row to row, hexagonal
    bank = 0.35 * (pitch / long) ** 0.2 * Re**0.6 * Pr**0.36
    return {"Re": Re, "one_cylinder": one * k / diameter, "staggered_bank": bank * k / diameter}


def main() -> dict:
    now = BottomPlate.R_END_CAN
    out = {"R_end": now, "base": base(now), "base_v0.11.3": base(OLD_R_END)}
    out |= {"plate": plate(now), "plate_v0.11.3": plate(OLD_R_END), "air": air()}
    ref = AirFlow()
    speed = ref.flow_ref_g_s * 1e-3 / ref.rho / (ref.gap_ref_mm * 1e-3 * 0.070)
    out["air_h"] = {
        "M50 at 0.3 g/s, 2 mm": {"model": ref.h, **correlations(0.021, speed, 0.023)},
        "32700 at 2.5 m/s, 2 mm": {"model": out["air"]["h_model"], **correlations(0.032, 2.5, 0.034)},
    }
    return out


if __name__ == "__main__":
    result = main()
    text = json.dumps(result, indent=1, default=float)
    print(text)
    if "--json" in sys.argv:
        (Path(__file__).parent / "module_checks.json").write_text(text + "\n")
