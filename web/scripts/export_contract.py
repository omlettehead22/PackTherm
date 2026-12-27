"""Write the files the web app shares with the Python package.

    python web/scripts/export_contract.py

src/generated/schema.json   the study format (packtherm.study.schema()), which
                            the setup form is built from
src/generated/presets.json  the example studies in docs/examples, offered as presets
src/generated/cells.json    the example cell files in docs/examples, offered as
                            starting points for your own cell
src/generated/library.json  the cell library (GET /cells), so the public site's
                            form shows before the in-browser engine has loaded
src/generated/pcm.json      the phase-change materials (packtherm.materials), shown
                            in the setup's PCM section
src/generated/uncertainty.json how often the road trip example's picks hold (v0.13.1), from the
                            committed results of docs/examples/m50_roadtrip_35c_uncertainty.yaml
src/generated/profiles.json every library cell's profile (packtherm.profile, v0.9.0),
                            loaded when the cell's profile is opened

tests/test_web.py fails if these are out of date, so the app cannot drift from
the study format.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "web" / "src" / "generated"
# v0.9.1.2: an example whose result could look like a fault says so when it is picked.
PRESET_NOTES = {
    "m50_discharge_1.5c_25c.yaml": (
        "No design passes this one, and that is the finding: run to empty at its rated 1.5C, the M50 passes "
        "45 °C somewhere whatever cools it (its measured resistance doubled its heat, v0.6.9). The results "
        "still compare the designs, and name the coolest. To see designs pass, lower the current to 1C or "
        "raise the peak limit."
    ),
}
PRESETS = [  # (file, label), in the order the app shows them
    ("m50_roadtrip_35c.yaml", "Hot motorway road trip"),
    ("m50_discharge_1.5c_25c.yaml", "1.5C discharge (none passes)"),
    ("m50_wltc3_35c.yaml", "WLTC city driving"),
    # v0.6.21: the PCM studies (docs/PCM.md)
    ("pcm/m50_pcm_vs_cooling_35c.yaml", "PCM or more cooling?"),
    ("pcm/m50_pcm_sizing_25c.yaml", "How much PCM, which melting point?"),
    ("pcm/m50_pcm_no_chiller_30c.yaml", "PCM instead of a chiller?"),
    ("pcm/m50_pcm_repeated_peaks_30c.yaml", "PCM between repeated peaks"),
    ("flat/calb_roadtrip_35c.yaml", "Prismatic cells in a stack"),  # v0.7.1
    # v0.11.2: the cold (docs/COLD.md)
    ("cold/30t_cold_charge_m10c.yaml", "Cold morning: heater or not?"),
    ("cold/30t_cold_commute_m10c.yaml", "Cold commute: does a heater pay?"),
]
CELLS = [
    ("user_cell_mj1.yaml", "LG MJ1 (NMC 18650)"),
    ("user_cell_lfp_26650.yaml", "ANR26650M1-B (LFP 26650)"),
    ("user_cell_eve_lf280k.yaml", "EVE LF280K (LFP prismatic)"),  # v0.8.0
]


def _unversioned(p: dict) -> dict:
    """A profile without the version that made it, so a version bump alone leaves the file as it is."""
    return {k: v for k, v in p.items() if k != "packtherm"}


def _uncertainty() -> dict:
    """The finished uncertainty example, cut down to what the site shows (v0.13.1)."""
    name = "module_m50_roadtrip_130kmh_35c_uncertainty_results.json"
    doc = json.loads((ROOT / "docs" / "examples" / name).read_text(encoding="utf-8"))
    ranking = {r["design"]: r for r in doc["ranking"]}
    n = doc["study"]["uncertainty"]["samples"]
    picks = []
    for key, design in doc["picks"].items():
        r = ranking[design]
        best = max(doc["ranking"], key=lambda x: x[f"wins_{key}_pct"])
        picks.append(
            {
                "pick": key,
                "design": design,
                "pass_pct": round(r["pass_pct"], 1),
                "wins_pct": round(r[f"wins_{key}_pct"], 1),
                "competes": r["contender"],
                "main_fail": r["main_fail"],
                "cost_gbp": [round(r[f"lifetime_cost_gbp_{q}"]) for q in ("p5", "p50", "p95")],
                "best": best["design"],
                "best_wins_pct": round(best[f"wins_{key}_pct"], 1),
            }
        )
    keys = ("cell", "ambient_C", "duty", "requirements", "design_space", "options")
    return {
        "version": doc["packtherm_version"],
        "samples": n,
        "designs": len(ranking),
        "min_pass_pct": doc["study"]["uncertainty"]["min_pass_pct"],
        "study": {k: doc["study"][k] for k in keys},
        "inputs": doc["inputs"],
        "picks": picks,
    }


def contract() -> dict[str, str]:
    """File name -> its text."""
    import yaml

    from packtherm.cells import CELLS as LIBRARY
    from packtherm.cells import library_summary
    from packtherm.materials import pcm_summary
    from packtherm.profile import cell_profile
    from packtherm.study import schema

    presets = []
    for name, label in PRESETS:
        doc = yaml.safe_load((ROOT / "docs" / "examples" / name).read_text(encoding="utf-8"))
        presets.append(
            {
                "label": label,
                "file": name,
                "study": doc,
                **({"note": PRESET_NOTES[name]} if name in PRESET_NOTES else {}),
            }
        )
    cells = []
    for name, label in CELLS:
        doc = yaml.safe_load((ROOT / "docs" / "examples" / name).read_text(encoding="utf-8"))
        cells.append({"label": label, "file": name, "cell": doc})
    dump = lambda d: json.dumps(d, indent=1, ensure_ascii=False) + "\n"
    return {
        "schema.json": dump(schema()),
        "presets.json": dump(presets),
        "cells.json": dump(cells),
        "library.json": dump(library_summary()),
        "pcm.json": dump(pcm_summary()),
        "uncertainty.json": dump(_uncertainty()),
        "profiles.json": json.dumps(
            {k: _unversioned(cell_profile(c, k)) for k, c in LIBRARY.items()}, separators=(",", ":"), ensure_ascii=False
        )
        + "\n",
    }


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, text in contract().items():
        (OUT / name).write_text(text, encoding="utf-8")
        print(f"wrote {OUT / name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
