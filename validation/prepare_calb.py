"""Prepare the CALB L148N58A (58 Ah prismatic NMC) tests for PackTherm's fit (v0.7.0).

Data: S. Fasolato, N. Blasuttigh, G. Galuppini and D. M. Raimondo, "A Dataset for Large Prismatic
Lithium-Ion Battery Cells (CALB L148N58A): Comprehensive Characterization and Real-World Driving
Cycles", Mendeley Data v2 (2025), doi:10.17632/ycx459r5c3.2, CC BY 4.0. Tested at the University of
Trieste (ELISA laboratory); described in Data in Brief 58 (2025) 111301.

Usage:  python validation/prepare_calb.py <folder with the cell's processed .mat files>

The dataset holds eleven cells; PackTherm uses one, cell 59294, from "Processed Data". Its files are
all called 59294.mat, one per test folder; this script expects them renamed by test, as
T<setpoint>_<test>.mat (T25_HPPC_1C.mat, T10_WLTP.mat, ...). Tests used, at 10, 25 and 40 degC:

* C20_charge, C20_discharge: slow (C/20, 2.9 A) full charge and discharge.
* HPPC_1C, HPPC_C3: pulse tests from full to empty (58 A discharge and 37.7 A charge pulses, with
  1C and C/3 discharge steps between them).
* WLTP: the drive cycle repeated from full; UDDS and US06: repeated from part charge.

Each test starts at the chamber's temperature (the cell rested there first) and, but for UDDS, full:
the files begin at 4.20 V on the tail of the charge. The ambient is the cell temperature over the
first minute. A drive cycle that begins rested below 4.15 V (UDDS, at 4.00 V) has its starting
charge read off the mean of the C/20 charge and discharge at that temperature, an estimate of the
open-circuit voltage.

Written to validation/data/calb_l148n58a/ as gzipped CSVs (t_s, current_A positive on discharge,
voltage_V, T_cell_C), with a manifest. The pulse tests keep the tester's 0.1 s; the drive cycles
are 1 s bin means; the slow tests keep their own samples (1 s, or 60 s for the 25 degC discharge).
"""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import numpy as np

OUT = Path(__file__).parent / "data" / "calb_l148n58a"
CITATION = (
    "S. Fasolato, N. Blasuttigh, G. Galuppini and D. M. Raimondo, A Dataset for Large Prismatic "
    "Lithium-Ion Battery Cells (CALB L148N58A), Mendeley Data v2 (2025), doi:10.17632/ycx459r5c3.2"
)
SETPOINTS = (10, 25, 40)
# (test, role, kind)
TESTS = [
    ("C20_discharge", "fit", "slow"),
    ("C20_charge", "hysteresis", "slow_charge"),
    ("HPPC_1C", "fit", "pulses"),
    ("HPPC_C3", "validation", "pulses"),
    ("WLTP", "fit", "cycle"),
    ("UDDS", "validation", "cycle"),
    ("US06", "validation", "cycle"),
]


def load(path: Path) -> dict[str, np.ndarray]:
    import scipy.io as sio

    d = sio.loadmat(path, squeeze_me=True, struct_as_record=False)["Data"]
    t = np.asarray(d.Times, float)
    return {
        "t": t - t[0],
        "current_A": -np.asarray(d.CurrentA, float),  # dataset: discharge < 0; packtherm: discharge > 0
        "voltage_V": np.asarray(d.VoltageV, float),
        "T_cell_C": np.asarray(d.TempC, float),
    }


def bin_means(t: np.ndarray, y: np.ndarray, edges: np.ndarray) -> np.ndarray:
    """Exact means of the piecewise-linear signal y(t) over [edges[i], edges[i+1]]."""
    cum = np.concatenate([[0.0], np.cumsum(0.5 * (y[1:] + y[:-1]) * np.diff(t))])
    return np.diff(np.interp(edges, t, cum)) / np.diff(edges)


def resample(r: dict, dt: float = 1.0) -> dict[str, np.ndarray]:
    t = r["t"]
    edges = np.arange(0.0, t[-1] + 1e-9, dt)
    mids = 0.5 * (edges[1:] + edges[:-1])
    return {
        "t": edges[:-1],
        "current_A": bin_means(t, r["current_A"], edges),
        "voltage_V": bin_means(t, r["voltage_V"], edges),
        "T_cell_C": np.interp(mids, t, r["T_cell_C"]),
    }


def charged_Ah(r: dict) -> np.ndarray:
    """Charge discharged since the start [Ah] (trapezoids)."""
    return np.concatenate([[0.0], np.cumsum(0.5 * (r["current_A"][1:] + r["current_A"][:-1]) * np.diff(r["t"]))]) / 3600


def udds_soc0(r: dict, c20_dis: dict, c20_ch: dict) -> tuple[float, str]:
    """The UDDS start, from its rested voltage and the C/20 tests at the same temperature."""
    V0 = float(np.median(r["voltage_V"][r["t"] < 1.0]))
    q_dis, q_ch = charged_Ah(c20_dis), -charged_Ah(c20_ch)
    cap = q_dis[-1]
    soc_dis = 1 - q_dis / cap  # along the discharge
    soc_ch = q_ch / q_ch[-1]  # along the charge (from empty to full)
    grid = np.linspace(0.05, 0.98, 400)
    v_dis = np.interp(grid, soc_dis[::-1], c20_dis["voltage_V"][::-1])
    v_ch = np.interp(grid, soc_ch, c20_ch["voltage_V"])
    ocv = 0.5 * (v_dis + v_ch)
    soc0 = float(np.interp(V0, ocv, grid))
    return round(soc0, 4), f"from its rested {V0:.4f} V on the mean of the C/20 charge and discharge"


def write(name: str, r: dict, meta: dict, manifest: list, t_fmt: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.csv.gz"
    text = "t_s,current_A,voltage_V,T_cell_C\n" + "".join(
        f"{row[0]:{t_fmt}},{row[1]:.4f},{row[2]:.4f},{row[3]:.2f}\n"
        for row in zip(r["t"], r["current_A"], r["voltage_V"], r["T_cell_C"])
    )
    if not (path.exists() and gzip.decompress(path.read_bytes()).decode() == text):
        path.write_bytes(gzip.compress(text.encode(), compresslevel=9, mtime=0))
    manifest.append({"name": name, "file": path.name, **meta})
    print(
        f"{name:<20} {r['t'][-1] / 3600:6.2f} h  {meta['role']:<10} ambient {meta['ambient_C']:6.2f}  "
        f"soc0 {meta['soc0']:.4f}"
    )


def main(root: str) -> None:
    src = Path(root)
    manifest: list[dict] = []
    for sp in SETPOINTS:
        raw = {test: load(src / f"T{sp}_{test}.mat") for test, _, _ in TESTS}
        for test, role, kind in TESTS:
            r = raw[test]
            first = r["t"] < 60.0
            ambient = round(float(r["T_cell_C"][first].mean()), 2)
            if test in ("UDDS", "US06") and r["voltage_V"][0] < 4.15:
                soc0, soc_from = udds_soc0(r, raw["C20_discharge"], raw["C20_charge"])
            elif test == "C20_charge":
                soc0, soc_from = 0.0, "empty: after the C/20 discharge to 2.5 V and a rest"
            else:
                soc0, soc_from = 1.0, "full: the file begins at 4.20 V on the tail of the charge"
            out, t_fmt = r, ".0f"
            if kind == "cycle":
                out = resample(r)
            elif kind == "pulses":
                t_fmt = ".1f"
            meta = {
                "setpoint_C": sp,
                "role": role,
                "kind": kind,
                "source": f"Processed Data/Temperature_{sp}C/{test}/59294.mat",
                "ambient_C": ambient,
                "ambient_from": "cell temperature over the test's first minute, at the chamber after a rest",
                "soc0": soc0,
                "soc0_from": soc_from,
            }
            write(f"T{sp}_{test}", out, meta, manifest, t_fmt)
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    (OUT / "README.md").write_text(
        "# CALB L148N58A test files\n\n"
        f"Processed from {CITATION}, licensed **CC BY 4.0**. Tested at the University of Trieste (ELISA "
        "laboratory). Cell 59294 of the eleven, at 10, 25 and 40 degC: the C/20 charge and discharge, both "
        "pulse tests, and the WLTP and UDDS drive cycles. Written by `validation/prepare_calb.py`; "
        "`manifest.json` gives each test's ambient and starting charge.\n"
    )


if __name__ == "__main__":
    main(sys.argv[1])
