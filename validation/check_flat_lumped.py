"""How far the lumped model is from the fitted circuits on the flat cells (v0.8.0).

A flat cell of your own, from its datasheet, gets the lumped model with the slow branch tuned in v0.6.11
on cans (validation/tune_lumped_slow.py). This runs that comparison, never tuned on, for the three fitted
flat cells: each circuit at a held temperature over the same duties (steady 0.5, 1 and 2C, 2C pulses, a
drive cycle, a 0.5C charge from 10 %) at 25, 10, 0 and -10 degC, and a lumped model of it (R0 = the
circuit's 10 s DC resistance, Ea 20 kJ/mol, the chemistry's slow branch) on the circuit's own current.
It reports the lumped heat over the circuit's at the end of each run, twice: with the datasheet default
Ea (20 kJ/mol) and with Ea from the circuit's own 10 s DC resistance at 0 degC (as from a datasheet that
gives a cold DCIR: the DCIR_cold_mOhm key). Runs where the circuit cuts off at once (no heat) are left out.

Usage:  python validation/check_flat_lumped.py [--json PATH]     (a few minutes)
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

import numpy as np
from tune_lumped_slow import R_GAS, T_REF, _drive, lumped_heat, traces_for

from packtherm.cells import CELLS, LUMPED_SLOW
from packtherm.fitting.cellfile import dc_resistance

FLAT = {"CALB": "NMC", "TURNIGY": "NMC", "LFP280": "LFP"}


def ends(traces: dict, R0: float, p: dict, Ea: float) -> dict:
    """The lumped heat over the circuit's at the end of each run."""
    out = {}
    for (key, duty, Tc), a in traces.items():
        Cc = float(np.sum(a[:, 2])) if len(a) else 0.0
        if Cc <= 0:
            continue  # the circuit cut off at once
        Cl = float(np.sum(lumped_heat(R0, a, Tc + 273.15, p["slow_share"], p["slow_tau_s"], p["slow_Ea_R"], Ea)))
        out[f"{duty} {Tc} degC"] = Cl / Cc
    return out


def main() -> dict:
    drv = _drive()
    out = {}
    for key, fam in FLAT.items():
        cell = CELLS[key]
        tr = traces_for((key,), drv)
        R0 = dc_resistance(cell.ecm, capacity_Ah=cell.capacity_Ah)
        R_cold = dc_resistance(cell.ecm, capacity_Ah=cell.capacity_Ah, T=273.15)
        Ea_cold = R_GAS * math.log(R_cold / R0) / (1 / 273.15 - 1 / T_REF)
        p = LUMPED_SLOW[fam]
        default, cold = ends(tr, R0, p, 20e3), ends(tr, R0, p, Ea_cold)
        out[key] = {
            "family": fam,
            "R0_mOhm": R0 * 1e3,
            "R0_0C_mOhm": R_cold * 1e3,
            "Ea_from_0C_kJ_mol": Ea_cold / 1e3,
            "lumped_over_circuit": {"Ea 20 kJ/mol": default, "Ea from 0 degC": cold},
        }
        for label, e in (("Ea 20", default), ("Ea from 0 degC", cold)):
            warm = [v for k, v in e.items() if k.endswith(" 25 degC")]
            print(f"{key} ({fam}, {label}): all {min(e.values()):.2f}-{max(e.values()):.2f}, "
                  f"25 degC {min(warm):.2f}-{max(warm):.2f}")
        print(f"  Ea from the 0 degC resistance ({R_cold * 1e3:.2f} mOhm): {Ea_cold / 1e3:.0f} kJ/mol")
    return out


if __name__ == "__main__":
    res = main()
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
