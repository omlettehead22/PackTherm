"""PackTherm's air cooling against a detailed flow simulation and published tube-bank correlations (v0.14.1).

The simulation (OpenFOAM, 2D, laminar, time-dependent; validation/air_bank_cfd.py) needs OpenFOAM and gmsh to
run again. Its results are stored in air_bank_cfd.json; this script needs only PackTherm.
"""

import json
import math
import sys
from pathlib import Path

from packtherm.cells import LG_M50
from packtherm.channels import Fluid, tube_bank
from packtherm.module import AirFlow, Layout

HERE = Path(__file__).parent
CFD = json.loads((HERE / "air_bank_cfd.json").read_text())
NU, RHO, CP = 1.6e-5, 1.18, 1005.0  # the simulation's air
AIR = Fluid(RHO, CP, NU * RHO * CP / 0.707, NU * RHO)


def main() -> dict:
    out = {"cases": {}}
    for name, c in CFD.items():
        settled = c["h_W_m2K"][:-1]  # the last row is upset by the outlet
        d, pitch = c["can_mm"] * 1e-3, (c["can_mm"] + c["gap_mm"]) * 1e-3
        h, dp = tube_bank(d, pitch, False, c["rows"], c["speed_m_s"], AIR)
        out["cases"][name] = {
            "h_first": settled[0],
            "h_behind": sum(settled[1:]) / len(settled[1:]),
            "h_mean": sum(settled) / len(settled),
            "h_model": h,
            "dp_Pa": c["dp_Pa"],
            "dp_model_Pa": dp,
        }
    lo, hi = CFD["m50_low"], CFD["m50_ref"]
    x = math.log(hi["speed_m_s"] / lo["speed_m_s"])
    exp_dp = math.log(hi["dp_Pa"] / lo["dp_Pa"]) / x
    exp_h = math.log(hi["h_W_m2K"][3] / lo["h_W_m2K"][3]) / x
    out["exponents"] = {"dp": exp_dp, "h": exp_h}

    # The same air per cell (0.3 g/s, LG M50, 2 mm gap) through more rows: each stream serves every row it
    # crosses, so it is faster. Up to v0.14.0 the model had 30 W/(m^2 K) and 200 Pa for the whole pack.
    lay = Layout("hex", 2.0)
    out["rows"] = {}
    for n in (1, 2, 3, 4, 5, 6, 8):
        air = AirFlow(rows=n)
        h, dp = air.through_cells(LG_M50, lay, 25.0)
        out["rows"][n] = {
            "speed_m_s": air.speed_m_s(LG_M50, lay),
            "h": h,
            "dp_cells_Pa": dp,
            "dp_cells_simulation_extrapolated_Pa": hi["dp_Pa"] / 8 * n ** (1 + exp_dp),
            "dp_ducts_Pa": air.duct_dp_Pa(LG_M50),
            "fan_mW_per_cell": 1e3 * air.pump_power_W_per_cell(LG_M50, lay),
        }
    return out


if __name__ == "__main__":
    text = json.dumps(main(), indent=1)
    print(text)
    if "--json" in sys.argv:
        (HERE / "air_flow_checks.json").write_text(text + "\n")
