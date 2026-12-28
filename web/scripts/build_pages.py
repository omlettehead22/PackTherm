"""Build the public site: the web app with the in-browser engine, and the PackTherm wheel it loads.

    python web/scripts/build_pages.py [--base /packtherm/] [--out web/dist-pages]

The site is static files (GitHub Pages serves it): the app, built with
VITE_ENGINE=browser, and py/<the PackTherm wheel> with py/manifest.json
naming it, and the pure-Python wheels it needs that Pyodide does not ship
(ht and fluids, v0.6.12), and samples/, a set of cell tests to try (v0.15.0). Each visitor's browser downloads Python (Pyodide, from its CDN)
and runs PackTherm itself.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
BROWSER_DEPS = ("ht", "fluids")

# The sample tests of the "Your cell's tests" page (v0.15.0): Samsung 30T at three temperatures, CC BY 4.0.
SAMPLE_CREDIT = (
    "P. Kollmeyer and M. Skells, Samsung INR21700 30T 3Ah Li-ion Battery Data, Mendeley Data v2 (2023), "
    "doi:10.17632/9xyvy2njj3.2, CC BY 4.0. Thirteen of its tests, renamed; the discharges and drive cycles "
    "resampled to 1 s and tidied."
)
SAMPLES = [
    (name.format(at=at), src, role)
    for at, slow, pulses in (
        (25, "03-16-19_04.00 729_C20DisCh_25degC", "03-14-19_17.34 729_HPPC_25degC"),
        (40, "02-24-19_17.19 697_C20DisCh_40degC", "03-01-19_19.23 705_HPPC_40degC"),
        (0, "05-31-19_14.26 819_C20DisCh_0degC", "05-28-19_19.04 814_HPPC_0degC"),
    )
    for name, src, role in (
        ("30T_{at}degC_slow_discharge.mat", f"tests/data/samsung_30t/{slow}_IN21700_30T.mat", None),
        ("30T_{at}degC_pulses.mat", f"tests/data/samsung_30t/{pulses}_IN21700_30T.mat", None),
        ("30T_{at}degC_discharge.csv", f"validation/data/samsung_30t/{at}C_1C_discharge_1.csv.gz", None),
        ("30T_{at}degC_drive_cycle.csv", f"validation/data/samsung_30t/{at}C_Mixed1.csv.gz", None),
    )
] + [("30T_25degC_US06_check.csv", "validation/data/samsung_30t/25C_US06.csv.gz", "check")]


def write_samples(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, src, _ in SAMPLES:
        raw = (ROOT / src).read_bytes()
        (out / name).write_bytes(gzip.decompress(raw) if src.endswith(".gz") else raw)
    index = {
        "name": "Samsung INR21700 30T (sample)",
        "rated_capacity_Ah": 3.0,
        "credit": SAMPLE_CREDIT,
        "files": [{"file": n, **({"role": r} if r else {})} for n, _, r in SAMPLES],
    }
    (out / "index.json").write_text(json.dumps(index, indent=1) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    # Relative paths, so the site works wherever it is served (GitHub serves it under the
    # repository's name, /PackTherm/, with its capital letters).
    ap.add_argument("--base", default="./", help="the path the site is served under (default ./: any)")
    ap.add_argument("--out", type=Path, default=WEB / "dist-pages")
    args = ap.parse_args()
    out = args.out.resolve()

    env = {**os.environ, "VITE_ENGINE": "browser"}
    npx = "npx.cmd" if os.name == "nt" else "npx"
    subprocess.run([npx, "tsc", "--noEmit"], cwd=WEB, check=True)
    subprocess.run([npx, "vite", "build", "--base", args.base, "--outDir", str(out)], cwd=WEB, env=env, check=True)

    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(
            [sys.executable, "-m", "pip", "wheel", str(ROOT), "--no-deps", "-q", "-w", tmp],
            check=True,
        )
        shutil.rmtree(ROOT / "build", ignore_errors=True)  # setuptools' scratch folder from the wheel build
        (wheel,) = Path(tmp).glob("packtherm-*.whl")
        (out / "py").mkdir(exist_ok=True)
        shutil.copy(wheel, out / "py" / wheel.name)
        # Pure-Python dependencies Pyodide does not ship (v0.6.12): the versions installed here.
        deps = []
        for name in BROWSER_DEPS:
            spec = f"{name}=={metadata.version(name)}"
            subprocess.run(
                [sys.executable, "-m", "pip", "download", spec, "--no-deps", "--only-binary=:all:", "-q", "-d", tmp],
                check=True,
            )
            (dep,) = Path(tmp).glob(f"{name}-*.whl")
            shutil.copy(dep, out / "py" / dep.name)
            deps.append(dep.name)
    manifest = {"wheel": wheel.name, "deps": deps}
    (out / "py" / "manifest.json").write_text(json.dumps(manifest) + "\n", encoding="utf-8")
    write_samples(out / "samples")
    # GitHub Pages: serve files as they are (no Jekyll).
    (out / ".nojekyll").write_text("", encoding="utf-8")
    print(f"site in {out} (served under {args.base}); engine package py/{wheel.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
