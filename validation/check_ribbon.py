"""PackTherm's side ribbon against a measured module (v0.14.2).

Khoharo et al. 2026, Applied Thermal Engineering 290, 130185 (doi 10.1016/j.applthermaleng.2026.130185): twenty
21700 NMC cells (5 Ah) in four rows of five, a wavy multi-port aluminium tube between the rows, thermal paste,
water at 300-600 ml/min. The ten inner cells touch the tube on both sides, the ten outer ones on one. The same
module was run without the tube. Numbers below are from the paper's text and Table 4; the uncooled temperatures
at a few times are read off its Figs 7 and 8 (to about 1 K) and averaged over the twelve cells measured.

The paper doesn't give the cells' heat. Its coolant warmed by about 1 K, no more than a thermocouple's own error,
so that can't give it either. The heat is taken from the uncooled module: how fast it warms, plus what it loses.
"""

import json
import math
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.optimize import brentq

from packtherm.cells import LG_M50, params_for_cell
from packtherm.channels import Fluid, Passage, channel_flow, fin_efficiency
from packtherm.model2d import Strip, simulate_rtheta
from packtherm.module import SideRibbon

KELVIN = 273.15
OUTER, INNER = (0, 1, 2, 10, 11), (3, 4, 5, 6, 7, 8, 9)  # T1-T3, T11, T12; T4-T10
TESTS = {
    # current [C], flow [ml/min], coolant in/out at the peak [degC], peak with the tube T1-T12 (Table 4),
    # uncooled: (time [s], mean of the twelve cells [degC])
    "1C discharge": {
        "flow": 300.0,
        "coolant": (33.14, 34.19),
        "cooled": (40.1, 38.6, 38.4, 35.5, 38.9, 36.1, 38.4, 35.8, 36.8, 40.0, 42.5, 44.9),
        "uncooled": ((2500.0, 47.3), (3550.0, 54.6)),
        "duration": 3550.0,
    },
    "2C discharge": {
        "flow": 400.0,
        "coolant": (32.60, 33.62),
        "cooled": (49.4, 46.0, 47.4, 39.4, 49.1, 39.6, 44.3, 41.7, 40.9, 49.5, 58.7, 62.9),
        "uncooled": ((540.0, 54.2), (1020.0, 62.5), (1500.0, 71.6)),
        "duration": 1800.0,
    },
    "3C discharge": {
        "flow": 600.0,
        "coolant": (33.14, 34.19),
        "cooled": (58.7, 55.6, 58.2, 42.6, 62.6, 43.9, 49.0, 48.2, 43.4, 60.2, 77.1, 75.9),
        "uncooled": ((540.0, 70.5), (1020.0, 93.3)),
        "duration": 1200.0,
    },
}
AMBIENT = 31.5
# The cell's heat capacity and what the uncooled module loses to the room, per cell: neither is given. 65 J/K is
# 68 g at 950 J/(kg K). The loss is at least what cools the module after its 2C charge (0.025 W/K); 0.05 is twice.
C_CELL, LOSS = 65.0, (0.025, 0.050)
# The tube: 2.4 mm wide, 50 mm high, 0.45 mm walls, 16 ports about 2.8 x 1.5 mm, 0.28 mm webs.
PORTS, PORT_H, PORT_W, WEB, HEIGHT = 16, 2.81e-3, 1.5e-3, 0.28e-3, 50e-3
PITCH, WEAVE = 23.0e-3, 1.1


def heat(test: dict, loss: float) -> float:
    """Heat per cell [W] in the uncooled test: warming rate x heat capacity + loss."""
    (t0, a), (t1, b) = test["uncooled"][0], test["uncooled"][-1]
    return C_CELL * (b - a) / (t1 - t0) + loss * (0.5 * (a + b) - AMBIENT)


def water(T_C: float) -> Fluid:
    return Fluid(995.0, 4180.0, 0.62, 0.00089 * math.exp(-0.0215 * (T_C - 25.0)))


def film(ribbon: SideRibbon, cell, flow_ml_min: float) -> float:
    """Joint plus coolant film [m^2 K/W] on the bonded strip, by the model's own formulas for this tube."""
    p = Passage(PORT_W, PORT_H, PORTS, 15 * PITCH * WEAVE)
    f = channel_flow(p, flow_ml_min / 60e6 * 995.0, water(33.5))
    eta = fin_efficiency(f.h_wall, WEB, 0.5 * PORT_W)
    # One strip has half of the tube's wetted wall: the other half faces the row on its other side.
    wetted = PORTS * (PORT_H + eta * PORT_W) * PITCH * WEAVE
    contact = ribbon.contact_fraction * math.pi * cell.diameter * HEIGHT
    return ribbon.tim.R + contact / (f.h_wall * wetted)


def run(Q: float, R_film: float, ribbon: SideRibbon, cell, both: bool, T_cool: float, t: float, loss: float) -> dict:
    """Peak can-surface temperature after ``t`` s of steady heat from the coolant's temperature [degC]."""

    class Load:
        def power(self, *_):
            return Q

    P = params_for_cell(cell, pcm_thickness=0.0, case_thickness=0.0, dr_target=5e-4)
    P = P.with_(T_initial=32.5 + KELVIN, solver=replace(P.solver, dt=5.0, store_every=10_000))
    wall = (math.pi * cell.diameter, loss / (math.pi * cell.diameter * cell.height))
    strip = Strip(n_theta=24, k_inplane_cell=cell.k_axial)
    res, T_can = simulate_rtheta(
        P,
        strip,
        ribbon.contact_fraction,
        1.0 / R_film,
        HEIGHT,
        t,
        Load(),
        lambda *_: T_cool + KELVIN,
        AMBIENT + KELVIN,
        wall,
        both,
    )
    skin = res.T[-1] - KELVIN  # round the can, from under the tube
    return {
        "T_can_max_C": float(T_can[-1] - KELVIN),
        "T_can_mean_C": float(skin.mean()),
        "to_tube_W": float(res.Q_sinks["coolant"][-1]),
    }


def implied(T_goal: float, Q: float, ribbon, cell, both, T_cool, t, loss) -> float | None:
    """The joint plus film [m^2 K/W] on the bonded strip that gives the measured peak; None if none does."""
    f = lambda R: run(Q, R, ribbon, cell, both, T_cool, t, loss)["T_can_max_C"] - T_goal
    lo, hi = 1e-4, 1.0
    return float(brentq(f, lo, hi, rtol=1e-3)) if f(lo) * f(hi) < 0 else None


def main() -> dict:
    cell = replace(LG_M50, diameter=0.021, height=0.070)
    cell = replace(cell, mass=C_CELL / cell.cp)
    ribbon = SideRibbon()
    out = {"tests": {}}
    for name, t in TESTS.items():
        T = np.array(t["cooled"])
        T_cool = float(np.mean(t["coolant"]))
        R = film(ribbon, cell, t["flow"])
        row = {"coolant_C": T_cool, "heat_W": [heat(t, x) for x in LOSS], "model_joint_and_film_cm2K_W": 1e4 * R}
        for side, both, idx in (("outer", False, OUTER), ("inner", True, INNER)):
            some = T[list(idx)]
            goal = float(some.mean())
            args = (ribbon, cell, both, T_cool, t["duration"])
            row[side] = {
                "measured_C": goal,
                "measured_range_C": [float(some.min()), float(some.max())],
                "model_C": [run(heat(t, x), R, *args, x)["T_can_max_C"] for x in LOSS],
                # What the joint and film would have to be; with half as much heat again, too.
                "implied_cm2K_W": [1e4 * implied(goal, heat(t, x), *args, x) for x in LOSS],
                "implied_if_heat_x1.5_cm2K_W": [1e4 * implied(goal, 1.5 * heat(t, x), *args, x) for x in LOSS],
                "implied_by_cell_cm2K_W": [
                    None if (r := implied(float(c), heat(t, LOSS[0]), *args, LOSS[0])) is None else 1e4 * r
                    for c in some
                ],
            }
        out["tests"][name] = row
    return out


if __name__ == "__main__":
    text = json.dumps(main(), indent=1)
    print(text)
    if "--json" in sys.argv:
        (Path(__file__).parent / "ribbon_checks.json").write_text(text + "\n")
