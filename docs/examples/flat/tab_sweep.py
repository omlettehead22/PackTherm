"""How much the tabs' share of the heat moves a cold-plate stack (v0.7.3).

Each flat library cell on a cold plate at the studies' upper default flow (0.05 g/s per M50 of energy),
2 mm gaps and nothing in them, from 30 degC: a 1C discharge for 50 min and a 2C one for 25 min, with
0, 5 (the default) and 10 % of its resistance in the tabs and terminals. Writes tab_sweep.json beside it.

    PYTHONPATH=src python docs/examples/flat/tab_sweep.py
"""

import dataclasses
import json
from pathlib import Path

from packtherm.cells import CELLS
from packtherm.electrothermal import constant_current
from packtherm.module import BottomPlate, Coolant, Layout, Module, pack_flow_scale, simulate_module

SHARES = (0.0, 0.05, 0.10)
rows = []
for key in ("CALB", "TURNIGY", "LFP280"):
    for c_rate in (1.0, 2.0):
        for share in SHARES:
            cell = dataclasses.replace(CELLS[key], tab_share=share)
            plate = BottomPlate(coolant=Coolant(0.05 * pack_flow_scale(cell)))
            r = simulate_module(
                cell, Module(Layout(gap_mm=2.0), None, plate), constant_current(cell, c_rate), 3000.0 / c_rate, 30.0
            )
            rows.append(
                {"cell": key, "c_rate": c_rate, "tab_share": share, "T_peak_C": r.T_peak_C, "dT_cell_K": r.dT_cell_max}
            )
            print(f"{key:<8} {c_rate:.0f}C  {share:4.0%}  peak {r.T_peak_C:6.2f} degC  across {r.dT_cell_max:5.2f} K")
(Path(__file__).parent / "tab_sweep.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
