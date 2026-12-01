"""Prepare the 280 Ah LFP prismatic ('LIC') cell's tests for PackTherm's fit (v0.7.0).

Data: R. Gray and C. Vagg (University of Bath), "280 Ah prismatic LFP cell: characterisation and aging
data", EU Horizon project TEMPEST, Zenodo (2026), doi:10.5281/zenodo.20813753, CC BY 4.0. Only
capacity_hppc_entropy.zip is used (not the ageing data).

Usage:  python validation/prepare_tempest_lfp.py <folder with the XXC_capacity.csv and XXC_hppc.csv files>

At each of 15, 20, 25, 30 and 35 degC:

* XXC_capacity: a C/10 (28 A) charge from empty to 3.65 V, a 15 min rest, then a C/10 discharge to
  2.5 V. Written as two tests: the charge (the open-circuit voltage from below: LFP's hysteresis)
  and the discharge (from above).
* XXC_hppc: the pulse test: a C/10 charge from empty, then at each 10 % step down from full a 140 A
  (0.5C) 10 s discharge pulse and a 140 A 10 s charge pulse, 20 min apart. Written from the end of
  that charge, so it starts full.

The dataset counts charge as positive; written with discharge positive. Its temperature is the cell
surface, in the middle of a large face, in kelvin. Blank rows are dropped (the pulse tests have a
few). The ambient is the setpoint: the files begin after the cell has settled in the chamber, but
some first samples are logged before it had (the 25 degC pulse test starts at 6 degC), so the cell
temperature is not used. Written to validation/data/tempest_lfp_280/ as gzipped CSVs (t_s,
current_A, voltage_V, T_cell_C) with a manifest; the tester's 1 s (capacity) and its own rate
(pulse tests) are kept.
"""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import numpy as np

OUT = Path(__file__).parent / "data" / "tempest_lfp_280"
CITATION = (
    "R. Gray and C. Vagg, 280 Ah prismatic LFP cell: characterisation and aging data, EU Horizon project "
    "TEMPEST, Zenodo (2026), doi:10.5281/zenodo.20813753"
)
SETPOINTS = (15, 20, 25, 30, 35)
REST_A = 0.05


def read(path: Path) -> dict[str, np.ndarray]:
    import pandas as pd

    d = pd.read_csv(path).dropna()
    t, current, voltage, temp_K = (
        d.iloc[:, i].to_numpy(float) for i in range(4)
    )  # the 15 degC files name them otherwise
    return {"t": t - t[0], "current_A": -current, "voltage_V": voltage, "T_cell_C": temp_K - 273.15}


def cut(r: dict, a: int, b: int) -> dict:
    return {k: (v[a:b] - v[a] if k == "t" else v[a:b]) for k, v in r.items()}


def split_capacity(r: dict) -> tuple[dict, dict]:
    """The charge (with the rest before it) and the discharge (with the rest before it and after)."""
    on = np.abs(r["current_A"]) > REST_A
    charging = on & (r["current_A"] < 0)
    c0, c1 = np.flatnonzero(charging)[[0, -1]]
    rest_before = np.flatnonzero(~on[:c0])
    start = rest_before[max(0, len(rest_before) - 60)] if len(rest_before) else c0
    return cut(r, start, c1 + 600), cut(r, c1 + 1, len(r["t"]))  # the charge, then its rest and the discharge


def from_full(r: dict) -> dict:
    """The pulse test from the end of its opening C/10 charge (to 3.65 V, then held): it starts full.

    Each file first charges the cell from empty (the 25 degC one rests and empties it before that);
    the pulses then step down from full in 10 % steps.
    """
    charging = r["current_A"] < -REST_A
    starts = np.flatnonzero(charging[1:] & ~charging[:-1]) + 1
    if charging[0]:
        starts = np.r_[0, starts]
    for a in starts:
        b = a + int(np.argmax(~charging[a:]))
        if r["t"][b] - r["t"][a] > 3600:  # the long charge, not a charge pulse
            return cut(r, b, len(r["t"]))
    raise ValueError("no opening charge found")


def write(name: str, r: dict, meta: dict, manifest: list) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.csv.gz"
    text = "t_s,current_A,voltage_V,T_cell_C\n" + "".join(
        f"{row[0]:.1f},{row[1]:.3f},{row[2]:.4f},{row[3]:.2f}\n"
        for row in zip(r["t"], r["current_A"], r["voltage_V"], r["T_cell_C"])
    )
    if not (path.exists() and gzip.decompress(path.read_bytes()).decode() == text):
        path.write_bytes(gzip.compress(text.encode(), compresslevel=9, mtime=0))
    manifest.append({"name": name, "file": path.name, **meta})
    moved = float(np.trapezoid(r["current_A"], r["t"]) / 3600)
    print(
        f"{name:<20} {r['t'][-1] / 3600:6.2f} h  {meta['role']:<10} net discharged {moved:8.1f} Ah  soc0 {meta['soc0']}"
    )


def main(root: str) -> None:
    src = Path(root)
    manifest: list[dict] = []
    for sp in SETPOINTS:
        charge, discharge = split_capacity(read(src / f"{sp}C_capacity.csv"))
        hppc = from_full(read(src / f"{sp}C_hppc.csv"))
        base = {"setpoint_C": sp, "ambient_C": float(sp), "ambient_from": "the chamber's setpoint"}
        write(
            f"T{sp}_C10_charge",
            charge,
            {
                **base,
                "role": "hysteresis",
                "kind": "slow_charge",
                "soc0": 0.0,
                "soc0_from": "empty: after a discharge to 2.5 V and a rest",
            },
            manifest,
        )
        write(
            f"T{sp}_C10_discharge",
            discharge,
            {
                **base,
                "role": "fit",
                "kind": "slow",
                "soc0": 1.0,
                "soc0_from": "full: the C/10 charge to 3.65 V just before",
            },
            manifest,
        )
        write(
            f"T{sp}_HPPC",
            hppc,
            {
                **base,
                "role": "fit",
                "kind": "pulses",
                "soc0": 1.0,
                "soc0_from": "full: cut at the end of the test's opening C/10 charge to 3.65 V",
            },
            manifest,
        )
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    (OUT / "README.md").write_text(
        "# 280 Ah LFP prismatic ('LIC') cell test files\n\n"
        f"Processed from {CITATION}, licensed **CC BY 4.0**. Tested at the University of Bath for the TEMPEST "
        "project. At 15, 20, 25, 30 and 35 degC: the C/10 charge and discharge (split from each capacity test) "
        "and the pulse test, with discharge positive and blank rows dropped. Written by "
        "`validation/prepare_tempest_lfp.py`.\n"
    )


if __name__ == "__main__":
    main(sys.argv[1])
