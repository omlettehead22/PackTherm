"""PackTherm's air cooling against a detailed flow simulation and published tube-bank correlations (v0.14.1).

The simulation (OpenFOAM, 2D, laminar, time-dependent; validation/air_bank_cfd.py) needs OpenFOAM and gmsh to
run again. Its results are stored in air_bank_cfd.json; this script needs only PackTherm.
"""

import json
import math
import sys
from pathlib import Path

import ht

from packtherm.module import AirFlow

HERE = Path(__file__).parent
CFD = json.loads((HERE / "air_bank_cfd.json").read_text())
NU, PR, K, RHO = 1.6e-5, 0.707, 1.6e-5 * 1.18 * 1005.0 / 0.707, 1.18
D, L, GAP = 0.021, 0.070, 2.0e-3  # LG M50 at the reference gap


def bank(speed: float, rows: int, d: float = D, gap: float = GAP) -> dict:
    """Published correlations (Zukauskas) for a hexagonal bank: mean h over the rows and pressure drop."""
    pitch = d + gap
    row = pitch * math.sqrt(3) / 2
    Re = speed * d / NU
    Nu = ht.Nu_Zukauskas_Bejan(Re=Re, Pr=PR, tube_rows=rows, pitch_parallel=row, pitch_normal=pitch)
    dp = ht.dP_Zukauskas(Re=Re, n=rows, ST=pitch, SL=row, D=d, rho=RHO, Vmax=speed)
    return {"Re": Re, "h": Nu * K / d, "dp_Pa": dp}


def main() -> dict:
    out = {"cases": {}}
    for name, c in CFD.items():
        settled = c["h_W_m2K"][:-1]  # the last row is upset by the outlet
        z = bank(c["speed_m_s"], c["rows"], c["can_mm"] * 1e-3, c["gap_mm"] * 1e-3)
        out["cases"][name] = {
            "h_first": settled[0],
            "h_behind": sum(settled[1:]) / len(settled[1:]),
            "h_mean": sum(settled) / len(settled),
            "h_correlation": z["h"],
            "dp_Pa": c["dp_Pa"],
            "dp_correlation_Pa": z["dp_Pa"],
        }
    lo, hi = CFD["m50_low"], CFD["m50_ref"]
    x = math.log(hi["speed_m_s"] / lo["speed_m_s"])
    exp_dp = math.log(hi["dp_Pa"] / lo["dp_Pa"]) / x
    exp_h = math.log(hi["h_W_m2K"][3] / lo["h_W_m2K"][3]) / x
    out["exponents"] = {"dp": exp_dp, "h": exp_h, "model_dp": AirFlow.DP_EXP, "model_h": AirFlow.H_EXP}

    # The same air per cell through more rows: each gap's stream serves every row it crosses, so it is faster.
    ref = AirFlow()
    v1 = ref.mdot / RHO / (GAP * L)
    out["model"] = {"h": ref.h, "dp_Pa": ref.dp_ref_Pa, "speed_m_s": v1}
    out["rows"] = {}
    for n in (1, 2, 3, 4, 5, 6, 8, 10):
        z = bank(n * v1, n)
        out["rows"][n] = {"speed_m_s": n * v1, **z, "dp_from_simulation_Pa": hi["dp_Pa"] / 8 * n * n**exp_dp}
    return out


if __name__ == "__main__":
    text = json.dumps(main(), indent=1)
    print(text)
    if "--json" in sys.argv:
        (HERE / "air_flow_checks.json").write_text(text + "\n")
