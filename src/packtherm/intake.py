"""Test files for a fit, read and sorted (v0.15.0): what each one is, and whether together they make a fit.

For someone with a folder of tester exports who has never used ``packtherm fit``:

- ``describe(record)`` says what a file holds, guesses its part in a fit and its temperature, and gives a trace
  small enough to draw;
- ``assess(tests)`` takes the files with their parts and temperatures (as guessed, or corrected by the user) and
  says what is missing, what would help, and whether studies could use the fit;
- ``test_list(tests, name, ...)`` writes the test list ``packtherm fit`` reads.

Nothing is fitted here. The guesses are only a starting point: each comes with its reason.
"""

from __future__ import annotations

import itertools
import math
import re

import numpy as np

from .testdata import TestRecord

ROLES: dict[str, str] = {
    "slow": "Slow discharge",
    "pulses": "Pulse test (HPPC)",
    "steps": "Discharge in steps",
    "discharge": "Steady discharge",
    "cycle": "Drive cycle",
    "slow_charge": "Slow charge",
    "check": "Keep for checking",
    "skip": "Leave out",
}
MIN_PULSES = 5  # as packtherm.fitting.circuit: the least the quick resistance can be fitted to
STEP_C = 0.5  # and the least change in current (as a C-rate) that shows it
STUDY_TEMPERATURES = 3  # studies refuse a cell fitted at fewer (packtherm.fitting.cellfile)
TRACE_BINS = 300


_NAMED = re.compile(r"(?<![A-Za-z0-9.])(m|n|-|minus)?_?(\d{1,2})[ _]?(deg|°)?_?c(?![A-Za-z0-9/])", re.IGNORECASE)


def _temperature(rec: TestRecord) -> tuple[float | None, str]:
    """The test's temperature: its name's, if the data agrees, or the start's to the nearest 5 degC."""
    start, whose = None, "cell"
    for v, w in ((rec.temperature_C, "cell"), (rec.ambient_C, "chamber")):
        if v is not None:
            first = v[: max(1, int(np.searchsorted(rec.t, rec.t[0] + 60.0)))]
            first = first[np.isfinite(first)]
            if first.size:
                start, whose = float(np.median(first)), w
                break
    for m in _NAMED.finditer(rec.source):
        named = float(m.group(2)) * (-1.0 if m.group(1) else 1.0) + 0.0
        if start is None and m.group(3):  # "25degC", not "1C": that may be a rate
            return named, "from the file's name"
        if start is not None and abs(named - start) <= 6.0:
            return named, f"from the file's name; the {whose} starts at {start:.1f} °C"
    if start is not None:
        return 5.0 * round(start / 5.0) + 0.0, f"the {whose} starts at {start:.1f} °C"
    return None, "the file has no temperature: give the chamber's"


def _slow(rec: TestRecord, discharge: bool):
    """The record's slow discharge (or charge), as the fit finds it, or None."""
    from .fitting.ocv import _slow_parts

    parts = _slow_parts(rec, discharge)
    return max(parts, key=lambda s: abs(s.charge_Ah)) if parts else None


def _rested_steps(segs: list) -> int:
    """Steady discharges each followed by 5 minutes' rest or more: they show the slow losses."""
    return sum(
        a.kind == "constant" and a.current_A > 0 and b.kind == "rest" and b.duration_s >= 300
        for a, b in itertools.pairwise(segs)
    )


def _role(rec: TestRecord, segs: list) -> tuple[str, str]:
    """What the test is for, from its parts, and why."""
    moved = sum(abs(s.charge_Ah) for s in segs) or 1.0
    pulses = sum(s.kind == "pulse" for s in segs)
    dynamic = sum(abs(s.charge_Ah) for s in segs if s.kind == "dynamic")
    if dynamic > 0.5 * moved:
        return "cycle", "its current varies throughout"
    if pulses >= MIN_PULSES:
        return "pulses", f"it has {pulses} pulses"
    steps = _rested_steps(segs)
    if steps >= 3:
        return "steps", f"it has {steps} steady discharges, each followed by a rest"
    for discharge, role, word in ((True, "slow", "discharge"), (False, "slow_charge", "charge")):
        s = _slow(rec, discharge)
        # A file with a slow discharge and its charge is the slow discharge: the fit takes both from it.
        if s is not None and abs(s.charge_Ah) > 0.35 * moved:
            return role, f"it has a steady {word} over {s.duration_s / 3600:.0f} hours"
    out = [s for s in segs if s.kind == "constant" and s.current_A > 0]
    if out:
        s = max(out, key=lambda s: s.charge_Ah)
        if s.charge_Ah > 0.35 * moved:
            return "discharge", f"it has one steady discharge over {s.duration_s / 60:.0f} min"
    if any(s.kind in ("constant", "cc-cv") and s.current_A < 0 for s in segs):
        return "skip", "it is a charge at a working rate, which a fit doesn't use"
    return "skip", "no full discharge, pulses or drive cycle was found in it"


def _trace(rec: TestRecord) -> dict:
    """Current, voltage and temperature at no more than 2 points per bin: each bin's lowest and highest voltage
    sample, so short pulses and dips stay visible."""
    n = len(rec)
    if n <= 2 * TRACE_BINS:
        keep = np.arange(n)
    else:
        edges = np.linspace(rec.t[0], rec.t[-1], TRACE_BINS + 1)
        lo = np.searchsorted(rec.t, edges[:-1])
        hi = np.append(lo[1:], n)
        picked = {0, n - 1}
        for a, b in zip(lo, hi):
            if b > a:
                v = rec.voltage_V[a:b]
                picked |= {a + int(np.argmin(v)), a + int(np.argmax(v))}
        keep = np.array(sorted(picked))

    def col(v, digits):
        return None if v is None else [round(float(x), digits) if math.isfinite(x) else None for x in v[keep]]

    return {
        "t_h": [round(float(x), 5) for x in (rec.t[keep] - rec.t[0]) / 3600.0],
        "current_A": col(rec.current_A, 4),
        "voltage_V": col(rec.voltage_V, 4),
        "temperature_C": col(rec.temperature_C, 2),
    }


def _span(v) -> list[float] | None:
    if v is None:
        return None
    v = v[np.isfinite(v)]
    return [float(v.min()), float(v.max())] if v.size else None


def _problems(rec: TestRecord, role: str, segs: list) -> list[dict]:
    """What would stop a fit to this test, given its part in it (``stops``), or weaken it."""
    out = []

    def add(text: str, stops: bool = False):
        out.append({"text": text, "stops": stops})

    step = float(np.median(np.diff(rec.t)))
    if rec.temperature_C is None:
        add(
            "No cell temperature in it. The fit then takes the chamber's, or 25 °C if there is none either, "
            "which is wrong once the cell warms."
        )
    if role == "slow" and _slow(rec, True) is None:
        add("No slow discharge in it: a steady current of C/10 or less, from full to the cut-off voltage.", True)
    if role == "slow_charge" and _slow(rec, False) is None:
        add("No slow charge in it: a steady current of C/10 or less.", True)
    if role in ("pulses", "steps"):
        rests = [s.duration_s for s in segs if s.kind == "rest"]
        if not rests:
            add("No rest in it, so the fit can't tell how full the cell was.", True)
        elif max(rests) < 1200:
            add("No rest of 20 minutes or more: how full the cell was is known only to a few percent.")
    if role == "pulses":
        n = sum(s.kind == "pulse" for s in segs)
        if n < MIN_PULSES:
            add(f"{n} pulse{'' if n == 1 else 's'} found in it; the fit needs {MIN_PULSES} or more.", True)
        if step > 2.0:
            add(f"Logged every {step:.3g} s, too coarse for pulses: their first second matters most.")
    if role == "steps" and _rested_steps(segs) < 2:
        add("It needs two or more steady discharges, each followed by a rest of 5 minutes or more.", True)
    if role in ("discharge", "cycle") and step > 10.0:
        add(f"Logged every {step:.3g} s: coarse, so sudden changes are blurred.")
    return out


def describe(rec: TestRecord) -> dict:
    """A file as the site shows it: what it holds, its likely part in a fit, its temperature, and a trace."""
    segs = rec.segments()
    guess, why = _role(rec, segs)
    at, at_why = _temperature(rec)
    q = rec.charge_Ah()
    counts: dict[str, int] = {}
    for s in segs:
        counts[s.kind] = counts.get(s.kind, 0) + 1
    steps = np.diff(rec.t)
    return {
        "name": rec.source,
        "role": guess,
        "role_why": why,
        "at_C": at,
        "at_why": at_why,
        "samples": len(rec),
        "duration_h": rec.duration_s / 3600.0,
        "step_s": float(np.median(steps)) if steps.size else 0.0,
        "current_A": _span(rec.current_A),
        "voltage_V": _span(rec.voltage_V),
        "temperature_C": _span(rec.temperature_C),
        "charge_Ah": float(q.max() - q.min()),
        "rested_steps": _rested_steps(segs),
        "jumps_A": [float(x) for x in np.sort(np.abs(np.diff(rec.current_A)))[::-1][:MIN_PULSES]],
        "parts": counts,
        "columns": dict(rec.columns),
        "conversions": list(rec.conversions),
        "warnings": list(rec.warnings),
        # by the part it plays, so the user can change it without the file being read again
        "problems": {r: _problems(rec, r, segs) for r in ROLES if r not in ("skip", "check")},
        "trace": _trace(rec),
    }


def assess(tests: list[dict]) -> dict:
    """Whether these tests make a fit. Each is describe()'s dict, with its role and at_C as the user has them.

    ``missing`` must be put right before a fit; ``advice`` would make it better; ``studies`` says whether design
    studies could use the fitted cell (three temperatures or more)."""
    used = [t for t in tests if t["role"] not in ("skip", "check")]
    missing: list[str] = []
    advice: list[str] = []
    for t in used:
        if t.get("at_C") is None:
            missing.append(f"{t['name']}: give its temperature.")
        missing += [f"{t['name']}: {p['text']}" for p in t["problems"].get(t["role"], []) if p["stops"]]
    by: dict[float, list[dict]] = {}
    for t in used:
        if t.get("at_C") is not None:
            by.setdefault(float(t["at_C"]), []).append(t)
    for at, here in sorted(by.items(), reverse=True):
        for role in ("slow", "slow_charge", "pulses", "steps"):
            same = [t["name"] for t in here if t["role"] == role]
            if len(same) > 1:
                missing.append(
                    f'{len(same)} files are down as "{ROLES[role]}" at {at:g} °C, and a fit takes one: '
                    f"{', '.join(same)}."
                )

    ref = _reference(tests)
    if not any(t["role"] == "slow" for t in used):
        missing.append(
            "A slow full discharge (C/10 or slower, from full to the cut-off voltage) at one temperature, best near "
            "25 °C. It gives the capacity and the open-circuit voltage."
        )
    slow = [t for t in used if t["role"] in ("slow", "slow_charge")]
    if len(slow) > 1:
        missing += [
            f"{t['name']}: no cell temperature, which slow tests at several temperatures need."
            for t in slow
            if t["temperature_C"] is None
        ]

    working = {at: h for at, h in by.items() if any(t["role"] in ("pulses", "discharge", "cycle") for t in h)}
    if not working:
        missing.append("A pulse test or a drive cycle: they show the cell's resistance.")
    if ref:
        for at, here in sorted(working.items(), reverse=True):
            jumps = [j for t in here if t["role"] in ("discharge", "cycle") for j in t["jumps_A"]]
            if not any(t["role"] == "pulses" for t in here) and (
                sum(j >= STEP_C * ref["charge_Ah"] for j in jumps) < MIN_PULSES
            ):
                missing.append(
                    f"A pulse test or a livelier drive cycle at {at:g} °C: the tests there have fewer than "
                    f"{MIN_PULSES} sudden changes in current of {STEP_C:g}C or more, too few to show the resistance."
                )

    lonely = sorted(at for at in by if at not in working)
    if working and lonely:
        advice.append(
            f"There is no pulse test, discharge or drive cycle at {_and(lonely)}, so the cell's resistance there "
            "stays unknown. If a test there belongs with others a few degrees away, give them all one temperature."
        )
    n = len(working)
    if n and n < STUDY_TEMPERATURES:
        more = STUDY_TEMPERATURES - n
        advice.append(
            f"Design studies need tests at {STUDY_TEMPERATURES} temperatures or more, because a cell's losses change "
            f"several-fold from hot to cold. These cover {n}: {_and(sorted(working))}. Add {more} more."
        )
    short = sorted(at for at, h in working.items() if all(t["role"] in ("pulses", "slow", "slow_charge") for t in h))
    if short:
        advice.append(
            f"A full discharge or a drive cycle at {_and(short)} would show the slow losses that build up over "
            "minutes, which matter for heat."
        )
    if ref and abs(ref["at_C"] - 25.0) > 7.5:
        advice.append(f"The capacity is best measured near 25 °C; here it comes from {ref['at_C']:g} °C.")
    if ref:
        for t in used:
            if t["role"] in ("discharge", "cycle") and t["charge_Ah"] > 1.25 * ref["charge_Ah"]:
                advice.append(
                    f"{t['name']} moves {t['charge_Ah']:.3g} Ah, but the slow discharge only {ref['charge_Ah']:.3g} Ah. "
                    "Are they the same cell, and did the slow discharge run from full to the cut-off?"
                )
    if used and not any(t["role"] == "check" for t in tests):
        advice.append(
            "Keep a test or two for checking: how well the fit predicts tests it never saw is its real error."
        )
    return {
        "ready": not missing,
        "studies": not missing and n >= STUDY_TEMPERATURES,
        "missing": missing,
        "advice": advice,
        "temperatures": sorted(working, reverse=True),
    }


def _reference(tests: list[dict]) -> dict | None:
    """The slow discharge that sets the capacity: the one nearest 25 degC."""
    slow = [t for t in tests if t["role"] == "slow" and t.get("at_C") is not None]
    return min(slow, key=lambda t: abs(t["at_C"] - 25.0)) if slow else None


def _and(ats: list[float]) -> str:
    words = [f"{a:g} °C" for a in ats]
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def test_list(tests: list[dict], name: str, rated_capacity_Ah: float | None = None, like: str | None = None) -> str:
    """The test list (YAML) for ``packtherm fit``, with the files beside it."""
    import yaml

    a = assess(tests)
    if a["missing"]:
        raise ValueError("not ready for a fit: " + " ".join(a["missing"]))
    ref = _reference(tests)
    doc: dict = {"packtherm_fit": 1, "name": name or "My cell"}
    if like:
        doc["like"] = like
    if rated_capacity_Ah:
        doc["rated_capacity_Ah"] = float(rated_capacity_Ah)
    doc["slow"] = ref["name"]
    doc["temperatures"] = []
    for at in a["temperatures"]:
        here = [t for t in tests if t.get("at_C") is not None and float(t["at_C"]) == at]
        row: dict = {"at": at}
        for t in here:
            if t["role"] == "pulses":
                row["pulses"] = t["name"]
                if t["rested_steps"] >= 2:  # the discharges between its pulse levels, each with a rest
                    row.setdefault("steps", t["name"])
            elif t["role"] == "steps":
                row["steps"] = t["name"]
            elif t["role"] in ("discharge", "cycle"):
                row.setdefault({"discharge": "discharges", "cycle": "cycles"}[t["role"]], []).append(t["name"])
            elif t["role"] == "slow_charge" or (t["role"] == "slow" and t is not ref):
                row[t["role"]] = t["name"]
        doc["temperatures"].append(row)
    checks = [t for t in tests if t["role"] == "check"]
    if checks:
        doc["checks"] = [
            {"file": t["name"], "start_soc": 1.0, **({"ambient_C": t["at_C"]} if t.get("at_C") is not None else {})}
            for t in checks
        ]
    head = (
        "# Written by PackTherm's site. Put it in the folder with the test files, then: packtherm fit tests.yaml\n"
        "# Discharges, drive cycles and checks are taken to start full: give start_soc if they don't.\n"
        "# To use the fitted cell in studies, add  like: <a library cell of the same size and mass>  (docs/FITTING.md).\n"
    )
    return head + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=1000)


test_list.__test__ = False  # type: ignore[attr-defined]  # not a pytest test

__all__ = ["ROLES", "assess", "describe", "test_list"]
