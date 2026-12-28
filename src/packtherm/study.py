"""Study files: one YAML or JSON document that fully describes a module design study.

The command line (``packtherm run study.yaml``), Python (``load_study``) and,
later, the HTTP API and web app all run the same file, so they cannot drift
apart. ``packtherm design --level module`` builds the same document from its
flags, then runs it.

Format version 1 (``packtherm template`` prints a commented example)::

    packtherm_study: 1
    cell: M50
    mode: normal                    # or fast
    ambient_C: 35
    duty: {type: roadtrip, speed_kmh: 130}
    requirements: {T_max_C: 45}
    design_space: {topologies: [air, bottom, ribbon]}
    options: {edge_cells: true}

Every key is optional except ``packtherm_study``, ``cell`` and ``duty.type``;
defaults are those of ``packtherm design``. Unknown keys, wrong types and
out-of-range values are rejected before anything runs, naming the field.
"""

from __future__ import annotations

import json
import math
import re
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

FORMAT_VERSION = 1


_FLAT_LIST = re.compile(r"\[\s*([^\[\]{}\"]*?)\s*\]")


def results_json(doc) -> str:
    """A results file's text (v0.10.1): indented as before, but each list of numbers on one line. Read back, it is
    the same JSON; written one number to a line, a pick's runs and fields made most of a results file."""
    text = json.dumps(doc, indent=1, allow_nan=False)
    return _FLAT_LIST.sub(lambda m: "[" + ", ".join(x.strip() for x in m.group(1).split(",")) + "]", text)


class StudyError(ValueError):
    """A study document that cannot be run; the message lists every problem."""


# ---------------------------------------------------------------------------
# Schema: (type, default, check) per key. A check returns an error or None.
# ---------------------------------------------------------------------------


def _rule(**info):
    """Attach a machine-readable description to a check (used by ``schema()``)."""

    def wrap(check):
        check.info = info
        return check

    return wrap


@_rule(min=0, exclusive=True)
def _pos(x):
    return None if x > 0 else "must be > 0"


@_rule(min=0)
def _nonneg(x):
    return None if x >= 0 else "must be >= 0"


@_rule(min=0, max=1)
def _fraction(x):
    return None if 0 <= x <= 1 else "must be between 0 and 1"


def _choice(*opts):
    @_rule(choices=list(opts))
    def check(x):
        return None if x in opts else f"must be one of: {', '.join(map(str, opts))}"

    return check


def _optional(check):
    """The same check, with null allowed."""

    @_rule(**getattr(check, "info", {}))
    def opt(x):
        return None if x is None else check(x)

    return opt


def _price_range(x):
    """A number, or [low, high] with 0 <= low <= high (v0.11.0 prices). [x] is read as x, [] as unset."""
    if x == []:
        return None
    pair = [x, x] if isinstance(x, (int, float)) and not isinstance(x, bool) else x
    if isinstance(pair, list) and len(pair) == 1:
        pair = pair * 2
    ok = (
        isinstance(pair, list)
        and len(pair) == 2
        and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0 for v in pair)
        and pair[0] <= pair[1]
    )
    return None if ok else "must be a number >= 0 or [low, high] with 0 <= low <= high"


def _prices(x):
    from .cost import Prices, with_overrides

    try:
        with_overrides(Prices(), x)
    except (ValueError, TypeError) as e:
        return str(e)
    return None


def _study_prices(o: dict):
    from .cost import Prices, with_overrides

    over = dict(o.get("prices") or {})
    e = o.get("electricity_p_kWh")
    if e is not None and e != []:  # [] is what the site's cleared field sends: the default range
        lo, hi = (e, e) if isinstance(e, (int, float)) else (e[0], e[-1])
        over["electricity_kWh"] = [lo / 100.0, hi / 100.0]
    return with_overrides(Prices(), over)


NUM = (int, float)
OPT_NUM = (int, float, type(None))

DUTY_KEYS = {
    "type": (str, None, _choice("constant", "wltc", "roadtrip", "segments", "peak_shaving", "daily")),
    # constant
    "c_rate": (NUM, 1.0, _pos),
    "direction": (str, "discharge", _choice("discharge", "charge")),
    "soc0": (OPT_NUM, None, _optional(_fraction)),
    "soc_min": (NUM, 0.0, _fraction),
    "soc_max": (NUM, 1.0, _fraction),
    # wltc
    "cycles": (int, 3, _pos),
    # roadtrip
    "speed_kmh": (NUM, 130.0, _pos),
    "charge_c_rate": (OPT_NUM, None, _optional(_pos)),
    # EV duties
    "pack_kWh": (NUM, 60.0, _pos),
    "pack_V": (NUM, 350.0, _pos),
    # segments: [[duration_s, c_rate], ...], positive C-rate discharges
    "steps": (list, None, None),
    "name": (str, None, None),
    # v0.8.1: storage (packtherm.storage)
    "cycle": (str, "A", _choice("A", "B", "C")),
    "days": (int, 3, _pos),
    "cycles_per_day": (int, 1, _choice(1, 2)),
    # v0.11.1, roadtrip: where the drive starts and ends (a short one makes a cold morning: drive, then charge)
    "soc_start": (NUM, 0.9, _fraction),
    "soc_arrive": (NUM, 0.1, _fraction),
    # all
    "rest_h": (NUM, 3.0, _nonneg),
    # v0.11.1: minutes on the plug at rest before the duty, for heaters to warm the pack from the grid
    "prewarm_min": (NUM, 0.0, _nonneg),
}
# pack_kWh is allowed everywhere: it also sizes the pack-level cooling hardware.
DUTY_USES = {
    "constant": {"c_rate", "direction", "soc0", "soc_min", "soc_max", "pack_kWh", "prewarm_min"},
    "wltc": {"cycles", "pack_kWh", "pack_V", "prewarm_min"},
    "roadtrip": {"speed_kmh", "charge_c_rate", "soc_start", "soc_arrive", "pack_kWh", "pack_V", "prewarm_min"},
    "segments": {"steps", "name", "soc0", "soc_min", "soc_max", "pack_kWh", "prewarm_min"},
    "peak_shaving": {"cycle", "days", "soc_min", "soc_max", "pack_kWh"},
    "daily": {"c_rate", "cycles_per_day", "days", "soc_min", "soc_max", "pack_kWh"},
}

REQ_KEYS = {
    "T_max_C": (OPT_NUM, None, None),  # None: min(45, datasheet)
    "dT_cell_max_C": (NUM, 5.0, _pos),
    "recovery_max_min": (OPT_NUM, None, _optional(_nonneg)),
    "cell_to_cell_max_K": (OPT_NUM, None, _optional(_pos)),
    "capacity_min_pct": (OPT_NUM, None, _optional(_pos)),  # v0.6.13: after life_years; null = report only
}

SPACE_KEYS = {
    "topologies": (list, ["none", "air", "bottom", "ribbon"], None),
    "air_flows_g_s": (list, [0.15, 0.3, 0.6], None),
    "coolant_flows_g_s": (list, [0.02, 0.05], None),
    "chiller_C": (list, [15.0], None),
    "fillers": (list, ["none", "RT31", "RT42", "RT31-EG"], None),
    "gaps_mm": (list, [2.0], None),
    "packing": (str, "hex", _choice("hex", "square")),
    # v0.11.1: heater powers to try, kW per pack (0: none); only a cold study (ambient below heat_to_C) uses them
    "heaters_kW": (list, [0.0], None),
}


def _flat_cell_space(cell, sp: dict) -> tuple[dict, tuple[str, ...]]:
    """A flat cell's design space (v0.7.1): the defaults made for cans, fitted to it.

    Left at their defaults, the topologies swap the side ribbon (for cans) for fin plates, and the
    flows (per cell) scale with the cell's energy against an M50's (packtherm.module.pack_flow_scale),
    so the pack's total flow is about what the defaults give a pack of M50s. Flows given in the study
    are used as given.
    """
    if not cell.is_flat:
        return sp, ()
    from .module import pack_flow_scale

    sp, notes = dict(sp), []
    if sp["topologies"] == SPACE_KEYS["topologies"][1]:
        sp["topologies"] = ["none", "air", "bottom", "fins"]
    scale = pack_flow_scale(cell)
    for key, what in (("air_flows_g_s", "air"), ("coolant_flows_g_s", "coolant")):
        if sp[key] == SPACE_KEYS[key][1]:
            sp[key] = [float(f"{q * scale:.2g}") for q in sp[key]]
            notes.append(
                f"{cell.name} holds {scale:.3g} times an LG M50's energy, so the default {what} flows are scaled "
                f"to it: {', '.join(f'{q:g}' for q in sp[key])} g/s per cell."
            )
    return sp, tuple(notes)


STORAGE_FLOW_FLOOR = 0.1  # of the defaults: the least a gentle storage duty scales them to (v0.8.1)


def _storage_scale(duty) -> tuple[float, float]:
    """A storage duty's RMS current [C] and what it scales the default flows by (``_storage_space``)."""
    steps = duty.steps
    total = sum(d for d, _ in steps)
    rms = (sum(d * c * c for d, c in steps) / total) ** 0.5 if total > 0 else 1.0
    return rms, max(min(rms, 1.0), STORAGE_FLOW_FLOOR)


def _storage_space(duty, sp: dict, defaults: dict) -> tuple[dict, tuple[str, ...]]:
    """A storage duty's default flows (v0.8.1): scaled by its RMS current against the 1C the defaults
    were chosen for (with EV duties in mind), down to STORAGE_FLOW_FLOOR of them.

    The heat to carry away grows with the current squared, but the flow it takes grows more slowly
    (a slower flow also leaves the coolant more time to warm): scaling by the current itself keeps
    the grid around the least flow a 0.1-0.5C duty needs. Flows given in the study are used as given.
    """
    rms, scale = _storage_scale(duty)
    if scale >= 1.0:
        return sp, ()
    sp, notes = dict(sp), []
    for key, what in (("air_flows_g_s", "air"), ("coolant_flows_g_s", "coolant")):
        if sp[key] == defaults[key]:
            sp[key] = [float(f"{q * scale:.2g}") for q in sp[key]]
            notes.append(
                f"The duty's RMS current is {rms:.2g}C, so the default {what} flows are scaled by "
                f"{scale:.2g} for it: {', '.join(f'{q:g}' for q in sp[key])} g/s per cell."
            )
    return sp, tuple(notes)


SPACE_ITEMS = {  # per-item type and check for the lists
    "topologies": (str, _choice("none", "air", "bottom", "ribbon", "fins")),
    "air_flows_g_s": (NUM, _pos),
    "coolant_flows_g_s": (NUM, _pos),
    "chiller_C": (NUM, None),
    "fillers": (str, None),  # checked against the PCM library
    "gaps_mm": (NUM, _nonneg),
    "heaters_kW": (NUM, _nonneg),
}

OPTION_KEYS = {
    "edge_cells": (bool, True, None),
    "wall_U": (NUM, 5.0, _nonneg),
    # v0.14.2: the ribbon's joint beyond its bond line (packtherm.module.SideRibbon.R_contact), 1 cm2K/W = 1e-4 m2K/W
    "ribbon_contact_cm2K_W": (NUM, 0.0, _nonneg),
    # v0.14.1: the air's path (packtherm.module.AirFlow)
    "air_rows": (int, 4, _rule(min=1, max=20)(lambda x: None if 1 <= x <= 20 else "must be from 1 to 20")),
    "air_duct_speed_m_s": (NUM, 10.0, _pos),
    # v0.14.0: share of the fan's air that goes round the cells (packtherm.module.AirFlow.bypass)
    "air_bypass_pct": (NUM, 0.0, _rule(min=0, max=90)(lambda x: None if 0 <= x <= 90 else "must be from 0 to 90")),
    "r_margin": (NUM, 0.2, _nonneg),
    "chiller_cop": (OPT_NUM, None, _optional(_pos)),
    "chiller_runs": (str, "event", _choice("event", "always")),
    "liquid_loop_kg": (NUM, 3.0, _nonneg),
    "air_system_kg": (NUM, 4.0, _nonneg),
    "chiller_kg": (NUM, 4.0, _nonneg),
    "life_years": (NUM, 8.0, _nonneg),  # v0.6.13: 0 = no life estimate
    "life_park_C": (OPT_NUM, None, None),  # null = ambient_C
    # v0.11.0: cost per pack (packtherm.cost). Electricity for the running cost, p/kWh: a number or
    # [low, high]; null = 6.5-32.69. prices: any packtherm.cost.Prices field, GBP, a number or [low, high].
    "electricity_p_kWh": ((int, float, list), None, _optional(_price_range)),
    # v0.11.1: the cold (packtherm.module.Cold). A study colder than heat_to_C keeps its heat and tries the heaters:
    # they run while the cell is below heat_to_C; the radiator valve opens and the fans start at cool_from_C; a
    # coolant heater holds its outlet at or below heater_max_C.
    "heat_to_C": (NUM, 10.0, None),
    "cool_from_C": (NUM, 30.0, None),
    "heater_max_C": (NUM, 40.0, None),
    "prices": (dict, None, _optional(_prices)),
}

TOP_KEYS = {
    "packtherm_study": (int, None, None),
    "name": (str, None, None),
    "cell": ((str, dict), None, None),  # library key, cell file, or an inline definition
    "mode": (str, "normal", _choice("normal", "fast")),
    "ambient_C": (NUM, 25.0, None),
}
SECTIONS = {"duty": DUTY_KEYS, "requirements": REQ_KEYS, "design_space": SPACE_KEYS, "options": OPTION_KEYS}
# v0.6.14: an optional section. With it the study searches the design space (packtherm.search,
# needs the pymoo extra) instead of simulating the grid. Left out of a study without it, so
# grid studies and their results read as before; the web app does not offer it yet.
SEARCH_KEYS = {
    "evaluations": (int, 200, _rule(min=10)(lambda x: None if x >= 10 else "must be at least 10")),
    "population": (int, 20, _rule(min=4)(lambda x: None if x >= 4 else "must be at least 4")),
    "seed": (int, 1, None),
    "mode": (str, "fast", _choice("normal", "fast")),
    "final_designs": (int, 12, _rule(min=1)(lambda x: None if x >= 1 else "must be at least 1")),
    "objectives": (list, ["mass", "energy"], None),  # checked below
    "worst_case": (bool, True, None),
}
# v0.6.15: an optional section. With it the study ranks which inputs matter most for one design
# (packtherm.sensitivity, needs the sensitivity extra). Command line only, like search.
SENSITIVITY_KEYS = {
    "design": ((str, dict), "balanced", None),  # checked below
    "trajectories": (int, 10, _rule(min=2)(lambda x: None if x >= 2 else "must be at least 2")),
    "levels": (int, 4, _rule(min=2)(lambda x: None if x >= 2 and x % 2 == 0 else "must be an even number, 2 or more")),
    "seed": (int, 1, None),
    "mode": (str, "fast", _choice("normal", "fast")),
    "factors": (list, None, None),  # null: every input that applies to the design
    "ranges": (dict, {}, None),
}
# v0.13.0: an optional section. With it the study's designs are run under many draws of its uncertain
# inputs, to see how often each pick still wins (packtherm.uncertainty). Command line only, like search.
UNCERTAINTY_KEYS = {
    "samples": (int, 60, _rule(min=10)(lambda x: None if x >= 10 else "must be at least 10")),
    "seed": (int, 1, _rule(min=0)(lambda x: None if x >= 0 else "must be 0 or more")),
    "mode": (str, "fast", _choice("normal", "fast")),
    "min_pass_pct": (
        (int, float),
        90.0,
        _rule(min=0, max=100)(lambda x: None if 0 <= x <= 100 else "must be between 0 and 100"),
    ),
    "inputs": (list, None, None),  # null: every input
    "ranges": (dict, {}, None),
}
SENSITIVITY_DESIGN_KEYS = ("topology", "flow_g_s", "chiller_C", "filler", "gap_mm", "heater_kW")


def _type_ok(value, types) -> bool:
    if isinstance(value, bool) and bool not in (types if isinstance(types, tuple) else (types,)):
        return False  # true/false is not a number
    return isinstance(value, types)


def _type_name(types) -> str:
    names = {
        int: "an integer",
        float: "a number",
        str: "text",
        list: "a list",
        bool: "true or false",
        dict: "a mapping",
    }
    ts = types if isinstance(types, tuple) else (types,)
    if float in ts:
        base = "a number"
    else:
        base = " or ".join(names.get(t, t.__name__) for t in ts if t is not type(None))
    return base + (" or null" if type(None) in ts else "")


def _check_section(doc: dict, keys: dict, where: str, errors: list[str]) -> dict:
    out = {}
    for k in doc:
        if k not in keys:
            errors.append(f"{where}{k}: unknown key (allowed: {', '.join(keys)})")
    for k, (types, default, check) in keys.items():
        if k not in doc:
            out[k] = default
            continue
        v = doc[k]
        if v is None and default is None:  # null for a key whose default is null: not set
            out[k] = None
            continue
        if not _type_ok(v, types):
            errors.append(f"{where}{k}: must be {_type_name(types)}, got {v!r}")
            continue
        if isinstance(v, float) and not math.isfinite(v):
            errors.append(f"{where}{k}: must be finite")
            continue
        msg = check(v) if check else None
        if msg:
            errors.append(f"{where}{k}: {msg}, got {v!r}")
            continue
        out[k] = float(v) if isinstance(v, int) and float in (types if isinstance(types, tuple) else ()) else v
    return out


def validate(doc: Any, base_dir: str | Path | None = None) -> dict:
    """Check a study document and return it with every default filled in.

    ``cell`` may be a library key, a cell file (.yaml/.yml/.json, relative to
    ``base_dir``) or an inline definition; a file is read and inlined, so the
    results carry the full cell. Raises StudyError listing every problem,
    each naming its field.
    """
    from .cells import CELLS as CELL_LIBRARY
    from .materials import PADS, PCM_LIBRARY

    errors: list[str] = []
    if not isinstance(doc, dict):
        raise StudyError("A study must be a mapping of keys to values (YAML or a JSON object).")
    top = {k: v for k, v in doc.items() if k not in SECTIONS and k not in ("search", "sensitivity", "uncertainty")}
    spec = _check_section(top, TOP_KEYS, "", errors)
    for k in ("packtherm_study", "cell"):
        if k not in doc:
            errors.append(f"{k}: required")
    if "packtherm_study" in doc and doc["packtherm_study"] != FORMAT_VERSION:
        errors.append(f"packtherm_study: this version reads format {FORMAT_VERSION}, got {doc['packtherm_study']!r}")
    cell = spec.get("cell")
    if isinstance(cell, str) and cell.lower().endswith((".yaml", ".yml", ".json")):
        from .user_cells import read_cell_file

        path = Path(cell) if base_dir is None or Path(cell).is_absolute() else Path(base_dir) / cell
        try:
            from .user_cells import resolve_like

            cell = spec["cell"] = resolve_like(read_cell_file(path), path.parent)
        except FileNotFoundError:
            errors.append(f"cell: cell file not found: {path}")
            cell = None
        except ValueError as e:
            errors.append(f"cell: {e}")
            cell = None
    if isinstance(cell, dict):
        from .user_cells import CellError, validate_cell

        try:
            spec["cell"], _ = validate_cell(cell, "cell.")
        except CellError as e:
            errors.extend(line.strip() for line in str(e).splitlines()[1:])
    elif isinstance(cell, str) and cell.upper() not in {c.upper() for c in CELL_LIBRARY}:
        errors.append(
            f"cell: unknown cell {cell!r} (choose from {', '.join(CELL_LIBRARY)}, a cell file, or a definition)"
        )

    for name, keys in SECTIONS.items():
        sec = doc.get(name, {})
        if sec is None:
            sec = {}
        if not isinstance(sec, dict):
            errors.append(f"{name}: must be a mapping")
            sec = {}
        spec[name] = _check_section(sec, keys, f"{name}.", errors)
    o = spec.get("options", {})
    if all(isinstance(o.get(k), (int, float)) for k in ("heat_to_C", "cool_from_C", "heater_max_C")):  # v0.11.1
        if o["cool_from_C"] <= o["heat_to_C"]:
            errors.append("options.cool_from_C: must be above heat_to_C")
        if o["heater_max_C"] <= o["heat_to_C"]:
            errors.append("options.heater_max_C: must be above heat_to_C")

    if "search" in doc:
        sec = doc["search"] if doc["search"] is not None else {}
        if not isinstance(sec, dict):
            errors.append("search: must be a mapping")
            sec = {}
        spec["search"] = _check_section(sec, SEARCH_KEYS, "search.", errors)
        objs = spec["search"].get("objectives")
        if isinstance(objs, list):
            allowed = ("mass", "energy", "volume", "life", "cost")
            if not objs:
                errors.append("search.objectives: must not be empty")
            for i, o in enumerate(objs):
                if o not in allowed:
                    errors.append(f"search.objectives[{i}]: one of {', '.join(allowed)}, got {o!r}")
            if len(set(map(str, objs))) < len(objs):
                errors.append("search.objectives: each objective once")
        if spec["search"].get("population", 0) > spec["search"].get("evaluations", 0):
            errors.append("search.population: must not be more than search.evaluations")
    if "sensitivity" in doc:
        if "search" in doc:
            errors.append("sensitivity: a study can search or rank its inputs, not both")
        sec = doc["sensitivity"] if doc["sensitivity"] is not None else {}
        if not isinstance(sec, dict):
            errors.append("sensitivity: must be a mapping")
            sec = {}
        spec["sensitivity"] = _check_sensitivity(_check_section(sec, SENSITIVITY_KEYS, "sensitivity.", errors), errors)
    if "uncertainty" in doc:
        for other in ("search", "sensitivity"):
            if other in doc:
                errors.append(f"uncertainty: a study can have {other} or uncertainty, not both")
        sec = doc["uncertainty"] if doc["uncertainty"] is not None else {}
        if not isinstance(sec, dict):
            errors.append("uncertainty: must be a mapping")
            sec = {}
        spec["uncertainty"] = _check_uncertainty(_check_section(sec, UNCERTAINTY_KEYS, "uncertainty.", errors), errors)

    duty, raw_duty = spec["duty"], doc.get("duty") or {}
    if isinstance(raw_duty, dict):
        if "type" not in raw_duty:
            errors.append("duty.type: required (constant, wltc, roadtrip, segments, peak_shaving or daily)")
        elif duty.get("type") in DUTY_USES:
            # A key left at its default (null included) sets nothing, so it is not flagged: results
            # files list every duty key, and must read back as the same study.
            unused = (
                {k for k, v in raw_duty.items() if not (k in DUTY_KEYS and v == DUTY_KEYS[k][1])}
                - DUTY_USES[duty["type"]]
                - {"type", "rest_h"}
            )
            for k in sorted(unused & set(DUTY_KEYS)):
                errors.append(f"duty.{k}: not used by a {duty['type']} duty")
            if duty["type"] == "segments":
                _check_steps(raw_duty.get("steps"), errors)
            if duty["type"] == "roadtrip" and duty["soc_arrive"] >= duty["soc_start"]:  # v0.11.1
                errors.append("duty.soc_arrive: must be below soc_start")
            if duty["type"] == "daily" and not errors:
                from .storage import daily_steps

                try:
                    daily_steps(duty["c_rate"], duty["cycles_per_day"], duty["soc_max"] - duty["soc_min"])
                except ValueError as e:
                    errors.append(f"duty.c_rate: {e}")
        if duty.get("soc_min", 0) >= duty.get("soc_max", 1):
            errors.append("duty.soc_min: must be below duty.soc_max")

    space, raw_space = spec["design_space"], doc.get("design_space") or {}
    for k, (types, check) in SPACE_ITEMS.items():
        v = space.get(k)
        if not isinstance(v, list):
            continue
        if k != "chiller_C" and not v:
            errors.append(f"design_space.{k}: must not be empty")
        for i, x in enumerate(v):
            if not _type_ok(x, types):
                errors.append(f"design_space.{k}[{i}]: must be {_type_name(types)}, got {x!r}")
            elif check and (msg := check(x)):
                errors.append(f"design_space.{k}[{i}]: {msg}, got {x!r}")
            elif k == "fillers" and x not in ("none", "air") and x not in PCM_LIBRARY and x not in PADS:
                errors.append(
                    f"design_space.fillers[{i}]: unknown filler {x!r} (none or {', '.join([*PCM_LIBRARY, *PADS])})"
                )
        if all(_type_ok(x, types) for x in v) and types is NUM:
            space[k] = [float(x) for x in v]
    del raw_space

    if errors:
        raise StudyError("Invalid study:\n  " + "\n  ".join(errors))
    if isinstance(spec["cell"], str):
        spec["cell"] = next(c for c in CELL_LIBRARY if c.upper() == spec["cell"].upper())
    return spec


def _check_steps(steps, errors: list[str]) -> None:
    if not isinstance(steps, list) or not steps:
        errors.append("duty.steps: required for a segments duty: a list of [duration_s, c_rate]")
        return
    for i, s in enumerate(steps):
        ok = isinstance(s, list) and len(s) == 2 and all(_type_ok(x, NUM) for x in s)
        if not ok:
            errors.append(f"duty.steps[{i}]: must be [duration_s, c_rate], got {s!r}")
        elif s[0] <= 0:
            errors.append(f"duty.steps[{i}]: duration must be > 0, got {s[0]!r}")


# ---------------------------------------------------------------------------
# Machine-readable description of the format (the web app builds forms from it)
# ---------------------------------------------------------------------------


def _type_names(types) -> list[str]:
    ts = types if isinstance(types, tuple) else (types,)
    names = {int: "integer", float: "number", str: "string", list: "list", bool: "boolean", dict: "object"}
    out = [names[t] for t in ts if t is not type(None)]
    if "number" in out:
        out = [t for t in out if t != "integer"]
    return out + (["null"] if type(None) in ts else [])


def _describe(keys: dict) -> dict:
    out = {}
    for k, (types, default, check) in keys.items():
        d = {"type": _type_names(types), "default": default}
        d.update(getattr(check, "info", {}) if check else {})
        out[k] = d
    return out


def schema() -> dict:
    """The study format as data: every key's type, default and allowed values.

    ``required`` lists the keys without a default; ``duty.uses`` says which
    duty keys each duty type reads; ``design_space.items`` describes list items;
    ``cell`` describes an inline user-defined cell; ``library`` lists the cells
    and filler grades that names may refer to.
    """
    from .cells import CELLS as CELL_LIBRARY
    from .materials import PADS, PCM_LIBRARY
    from .user_cells import CELL_KEYS, FORMATS, REQUIRED

    top = _describe(TOP_KEYS)
    top["cell"]["type"] = ["string", "object"]
    space = _describe(SPACE_KEYS)
    for k, (types, check) in SPACE_ITEMS.items():
        space[k]["items"] = {"type": _type_names(types), **(getattr(check, "info", {}) if check else {})}
    space["fillers"]["items"]["choices"] = ["none", *PCM_LIBRARY, *PADS]
    return {
        "packtherm_study": FORMAT_VERSION,
        "required": ["packtherm_study", "cell", "duty.type"],
        "top": top,
        "duty": {"keys": _describe(DUTY_KEYS), "uses": {t: sorted(u | {"rest_h"}) for t, u in DUTY_USES.items()}},
        "requirements": _describe(REQ_KEYS),
        "design_space": space,
        "options": _describe(OPTION_KEYS),
        "cell": {
            "keys": _describe(CELL_KEYS),
            "required": list(REQUIRED),
            "formats_mm": {k: {"diameter": d, "height": h} for k, (d, h) in FORMATS.items()},
        },
        "library": {
            "cells": {k: {"name": c.name, "model": c.model_label} for k, c in CELL_LIBRARY.items()},
            "fillers": list(PCM_LIBRARY),
        },
    }


# ---------------------------------------------------------------------------
# Loading and building
# ---------------------------------------------------------------------------


def parse(text: str, fmt: str = "yaml", base_dir: str | Path | None = None) -> dict:
    """Parse YAML (a superset of JSON) or JSON text into a validated study."""
    if fmt == "json":
        try:
            doc = json.loads(text)
        except json.JSONDecodeError as e:
            raise StudyError(f"Not valid JSON: {e}") from None
    else:
        import yaml

        try:
            doc = yaml.safe_load(text)
        except yaml.YAMLError as e:
            raise StudyError(f"Not valid YAML: {e}") from None
    return validate(doc, base_dir)


def load_study(path: str | Path) -> StudySpec:
    """Read a study file (.yaml, .yml or .json)."""
    path = Path(path)
    fmt = "json" if path.suffix.lower() == ".json" else "yaml"
    return StudySpec(parse(path.read_text(encoding="utf-8"), fmt, base_dir=path.parent))


def _duty(spec: dict, cell):
    duty = _duty_itself(spec, cell)
    pre = spec["duty"].get("prewarm_min", 0.0) * 60.0  # v0.11.1
    if pre > 0:
        duty = replace(duty, prewarm_s=pre, name=f"{pre / 60:g} min warming on the plug, then {duty.name}")
    return duty


def _duty_itself(spec: dict, cell):
    from .design import DutyCycle
    from .ev import Pack, Vehicle, road_trip_duty, wltc_duty

    d = spec["duty"]
    rest = d["rest_h"] * 3600
    if d["type"] == "constant":
        return DutyCycle.constant(
            d["c_rate"], d["direction"], soc0=d["soc0"], soc_limits=(d["soc_min"], d["soc_max"]), rest_after_s=rest
        )
    if d["type"] == "segments":
        steps = tuple((float(a), float(b)) for a, b in d["steps"])
        soc0 = 1.0 if d["soc0"] is None else d["soc0"]
        return DutyCycle(
            d["name"] or "custom segments",
            steps=steps,
            soc0=soc0,
            soc_limits=(d["soc_min"], d["soc_max"]),
            rest_after_s=rest,
        )
    if d["type"] in ("peak_shaving", "daily"):  # v0.8.1
        from .storage import daily_duty, peak_shaving_duty

        window = (d["soc_min"], d["soc_max"])
        if d["type"] == "peak_shaving":
            return peak_shaving_duty(d["cycle"], d["days"], window, rest_after_s=rest)
        return daily_duty(d["c_rate"], d["cycles_per_day"], d["days"], window, rest_after_s=rest)
    pack = Pack.for_energy(cell, d["pack_kWh"], d["pack_V"])
    if d["type"] == "wltc":
        return wltc_duty(cell, pack, Vehicle(), cycles=d["cycles"], rest_after_s=rest)
    return road_trip_duty(
        cell,
        pack,
        Vehicle(),
        speed_kmh=d["speed_kmh"],
        soc_start=d["soc_start"],
        soc_arrive=d["soc_arrive"],
        charge_c_rate=d["charge_c_rate"],
        rest_after_s=rest,
    )


def file_stem(spec: dict) -> str:
    """Output file stem, the same as ``packtherm design`` uses."""
    d = spec["duty"]
    cell = (
        spec["cell"].lower()
        if isinstance(spec["cell"], str)
        else re.sub(r"\W+", "_", spec["cell"]["name"].lower()).strip("_")
    )
    if d["type"] == "constant":
        stem = f"{cell}_{d['direction']}_{d['c_rate']:g}C"
    elif d["type"] == "wltc":
        stem = f"{cell}_wltc{d['cycles']}"
    elif d["type"] == "roadtrip":
        stem = f"{cell}_roadtrip_{d['speed_kmh']:g}kmh"
        if (d.get("soc_start", 0.9), d.get("soc_arrive", 0.1)) != (0.9, 0.1):  # v0.11.1: a shorter drive
            stem += f"_{100 * d['soc_start']:g}to{100 * d['soc_arrive']:g}"
    elif d["type"] == "peak_shaving":
        stem = f"{cell}_peak_shaving_{d['cycle']}_{d['days']}d"
    elif d["type"] == "daily":
        stem = f"{cell}_daily_{d['c_rate']:g}C_x{d['cycles_per_day']}_{d['days']}d"
    else:  # v0.6.21: a named segments duty is named in the file, so two such studies don't collide
        stem = f"{cell}_{d['name']}" if d.get("name") else f"{cell}_segments"
    if d.get("prewarm_min", 0.0) > 0:  # v0.11.1
        stem += f"_prewarm{d['prewarm_min']:g}min"
    a = spec["ambient_C"]  # v0.8.2: "m5C" below freezing, so -5 and 5 degC don't share a name
    stem = f"module_{stem}_{'m' if a < 0 else ''}{abs(a):g}C" + ("_search" if "search" in spec else "")
    objs = list((spec.get("search") or {}).get("objectives") or ["mass", "energy"])
    if "search" in spec and objs != ["mass", "energy"]:  # v0.11.2: another search's files don't overwrite these
        stem += "_" + "_".join(objs)
    stem += "_sensitivity" if "sensitivity" in spec else ""
    stem += "_uncertainty" if "uncertainty" in spec else ""
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9_.]+", "_", stem.lower()))


@dataclass
class StudySpec:
    """A validated study document."""

    spec: dict

    def build(self):
        """The ModuleStudy this document describes."""
        from .cells import get_cell
        from .design import Requirements
        from .hardware import PackHardware
        from .module import AirFlow, Chiller, Wall
        from .module_design import ModuleStudy

        s = self.spec
        cell = get_cell(s["cell"]) if isinstance(s["cell"], str) else self.cell()
        r, sp, o = s["requirements"], s["design_space"], s["options"]
        flat_sp, remarks = _flat_cell_space(cell, sp)
        duty = _duty(s, cell)
        air = AirFlow(rows=o["air_rows"], duct_speed_m_s=o["air_duct_speed_m_s"], bypass=o["air_bypass_pct"] / 100.0)
        if s["duty"]["type"] in ("peak_shaving", "daily"):  # v0.8.1
            defaults = {
                k: flat_sp[k] if sp[k] == SPACE_KEYS[k][1] else None for k in ("air_flows_g_s", "coolant_flows_g_s")
            }
            flat_sp, more = _storage_space(duty, flat_sp, defaults)
            remarks += more
            # v0.14.1: a gentle duty's air ducts are sized for its flows, not an EV's.
            air = replace(air, flow_ref_g_s=air.flow_ref_g_s * _storage_scale(duty)[1])
        sp = flat_sp
        req = Requirements(
            T_max_C=r["T_max_C"],
            dT_cell_max_C=r["dT_cell_max_C"],
            T_env_C=s["ambient_C"],
            recovery_max_min=r["recovery_max_min"],
        )
        return ModuleStudy(
            cell,
            duty,
            req,
            topologies=tuple(sp["topologies"]),
            air_flows_g_s=tuple(sp["air_flows_g_s"]),
            coolant_flows_g_s=tuple(sp["coolant_flows_g_s"]),
            chiller_inlets_C=tuple(sp["chiller_C"]),
            fillers=tuple(None if f in ("none", "air") else f for f in sp["fillers"]),
            gaps_mm=tuple(sp["gaps_mm"]),
            packing=sp["packing"],
            heaters_kW=tuple(float(h) for h in sp["heaters_kW"]),
            heat_to_C=o["heat_to_C"],
            cool_from_C=o["cool_from_C"],
            heater_max_C=o["heater_max_C"],
            cell_to_cell_max_K=r["cell_to_cell_max_K"],
            capacity_min_pct=r["capacity_min_pct"],
            life_years=o["life_years"],
            life_park_C=o["life_park_C"],
            edge_cells=o["edge_cells"],
            wall=Wall(U=o["wall_U"]),
            air=air,
            ribbon_R_contact=o["ribbon_contact_cm2K_W"] * 1e-4,
            pack=PackHardware(
                pack_kWh=s["duty"]["pack_kWh"],
                liquid_loop_kg=o["liquid_loop_kg"],
                air_system_kg=o["air_system_kg"],
                chiller_kg=o["chiller_kg"],
            ),
            chiller=Chiller(cop=o["chiller_cop"]),
            prices=_study_prices(o),
            chiller_runs=o["chiller_runs"],
            resistance_margin=o["r_margin"],
            mode=s["mode"],
            remarks=remarks,
        )

    @property
    def is_search(self) -> bool:
        return "search" in self.spec

    @property
    def is_sensitivity(self) -> bool:
        return "sensitivity" in self.spec

    @property
    def is_uncertainty(self) -> bool:
        return "uncertainty" in self.spec

    def uncertainty_settings(self):
        from .uncertainty import UncertaintySettings

        se = dict(self.spec["uncertainty"])
        se["inputs"] = tuple(se["inputs"]) if se["inputs"] else None
        se["ranges"] = {k: tuple(v) for k, v in (se["ranges"] or {}).items()}
        return UncertaintySettings(**se)

    def sensitivity_settings(self):
        from .sensitivity import SensitivitySettings

        se = dict(self.spec["sensitivity"])
        se["factors"] = tuple(se["factors"]) if se["factors"] else None
        se["ranges"] = {k: tuple(v) for k, v in (se["ranges"] or {}).items()}
        return SensitivitySettings(**se)

    def search_settings(self):
        from .search import SearchSettings

        se = dict(self.spec["search"])
        se["objectives"] = tuple(se["objectives"])
        return SearchSettings(**se)

    def cell(self):
        """The study's cell (a library cell, or the user-defined one)."""
        from .cells import get_cell
        from .user_cells import cell_from_spec

        c = self.spec["cell"]
        return get_cell(c) if isinstance(c, str) else cell_from_spec(c)

    def cell_warnings(self) -> list[str]:
        """Plausibility warnings for a user-defined cell (none for a library cell)."""
        from .user_cells import validate_cell

        c = self.spec["cell"]
        return [] if isinstance(c, str) else validate_cell(c, "cell.")[1]

    def run(self, workers: int | None = None, progress=None) -> StudyRun:
        """Run the study. progress(stage, done, total) is called as designs finish."""
        from .module_design import run_module_study

        study = self.build()
        t0 = time.perf_counter()
        if self.is_sensitivity:
            from .sensitivity import run_sensitivity

            result = run_sensitivity(study, self.sensitivity_settings(), workers=workers, progress=progress)
        elif self.is_uncertainty:
            from .uncertainty import run_uncertainty

            result = run_uncertainty(study, self.uncertainty_settings(), workers=workers, progress=progress)
        elif self.is_search:
            from .search import run_module_search

            result = run_module_search(study, self.search_settings(), workers=workers, progress=progress)
        else:
            result = run_module_study(study, workers=workers, progress=progress)
        return StudyRun(self, study, result, time.perf_counter() - t0)


@dataclass
class StudyRun:
    """A study and its result, with the JSON results document."""

    spec: StudySpec
    study: Any
    result: Any
    elapsed_s: float
    created: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))

    def to_json(self) -> dict:
        """The results document (also the API's response format)."""
        from . import __version__

        res, st = self.result, self.study
        if hasattr(res, "ranking"):
            return self._sensitivity_json()
        if hasattr(res, "uncertainty"):
            return self._uncertainty_json()
        t = res.table
        picks = []
        traces = getattr(res, "traces", None) or {}
        traced: set[str] = set()
        for key, row in res.picks.items():
            # v0.9.1: inside the pick, its run over time and its temperature field at the peak. v0.10.2: once per
            # design: a pick that is the same design as an earlier one leaves it out (the site reads the first).
            entry = {"pick": key, **_row(row)}
            if key in traces and entry.get("design") not in traced:
                entry["trace"] = traces[key]
                traced.add(entry.get("design"))
            picks.append(entry)
        n_feasible = int(t.feasible.sum())
        return {
            "packtherm_results": FORMAT_VERSION,
            "packtherm_version": __version__,
            "created": self.created,
            "elapsed_s": round(self.elapsed_s, 2),
            "study": self.spec.spec,
            "summary": {
                "cell": st.cell.name,
                "cell_model": st.cell.model_label,
                "duty": st.duty.name,
                "mode": st.mode,
                "designs": len(t),
                "feasible": n_feasible,
                "on_front": len(res.front),
                "T_limit_C": _num(t.T_limit_C.iloc[0]) if len(t) else None,
                "text": res.summary(),
            },
            "labels": {
                "mass_axis": res.mass_axis_label,
                "energy_axis": "Fan, pump and chiller energy, % of energy moved by the cell",
                "filler": res.filler_axis_label,
                "kinds": dict(res.kind_names),
            },
            "picks": picks,
            "notes": [f"WARNING: {w}" for w in res.warnings]
            + list(res.notes())
            + [f"WARNING: {w}" for w in self.spec.cell_warnings()],
            "assumptions": _assumptions(st),
            **({"search": _search_block(res.search)} if getattr(res, "search", None) is not None else {}),
            "designs": [_row(r) for _, r in t.iterrows()],
        }

    def _uncertainty_json(self) -> dict:
        from . import __version__
        from .uncertainty import INPUTS, PICKS, RESULTS

        res, st = self.result, self.study
        return {
            "packtherm_results": FORMAT_VERSION,
            "packtherm_version": __version__,
            "created": self.created,
            "elapsed_s": round(self.elapsed_s, 2),
            "study": self.spec.spec,
            "summary": {
                "cell": st.cell.name,
                "cell_model": st.cell.model_label,
                "duty": st.duty.name,
                "mode": res.settings.mode,
                "designs": len(res.designs),
                "contenders": int(res.designs.contender.sum()),
                "simulations": len(res.samples),
                "text": res.summary(),
            },
            "inputs": [
                {"name": n, "label": INPUTS[n][0], "unit": INPUTS[n][1], "low": lo, "high": hi}
                for n, (lo, hi) in zip(res.inputs, res.bounds)
            ],
            "outputs": dict(RESULTS),
            "pick_names": dict(PICKS),
            "picks": dict(res.grid_picks),
            "ranking": [_row(r) for _, r in res.designs.iterrows()],
            "notes": [
                "The ranges are judgements, so a share is of the draws, not a real pack's chance of passing.",
                f"Only designs passing in at least {res.settings.min_pass_pct:g} % of the draws compete for the picks.",
            ]
            + [f"WARNING: {w}" for w in self.spec.cell_warnings()],
            "assumptions": _assumptions(st),
        }

    def _sensitivity_json(self) -> dict:
        from . import __version__
        from .sensitivity import FACTORS, OUTPUTS

        res, st = self.result, self.study
        d = res.design
        grid = res.grid
        return {
            "packtherm_results": FORMAT_VERSION,
            "packtherm_version": __version__,
            "created": self.created,
            "elapsed_s": round(self.elapsed_s, 2),
            "study": self.spec.spec,
            "summary": {
                "cell": st.cell.name,
                "cell_model": st.cell.model_label,
                "duty": st.duty.name,
                "mode": res.settings.mode,
                "design": res.design_label,
                "simulations": len(res.samples),
                "feasible_share": _num(float(res.samples.feasible.mean())),
                "text": res.summary(),
            },
            "design": {
                "topology": d.topology,
                "flow_g_s": d.flow_g_s,
                "chiller_C": d.inlet_C,
                "filler": d.filler,
                "gap_mm": d.gap_mm,
                **({"heater_kW": d.heater_kW} if d.heater_kW > 0 else {}),  # v0.11.1
            },
            "inputs": [
                {"name": n, "label": FACTORS[n][0], "unit": FACTORS[n][1], "low": lo, "high": hi}
                for n, (lo, hi) in zip(res.factors, res.bounds)
            ],
            "outputs": dict(OUTPUTS),
            "ranking": [{k: _num(v) for k, v in r.items()} for r in res.ranking.to_dict("records")],
            "notes": (
                [f"The design is the grid study's {res.settings.design} pick ({len(grid.table)} designs run first)."]
                if grid is not None
                else []
            )
            + [
                (
                    "mu_star: about how much a result changes as the input goes from the low to the high end of "
                    "its range (the mean absolute Morris elementary effect, SALib); sigma large against mu_star: "
                    "the effect depends on the other inputs."
                ),
            ]
            + [f"WARNING: {w}" for w in self.spec.cell_warnings()],
            "assumptions": _assumptions(st),
        }

    def write(self, out_dir: str | Path) -> dict[str, Path]:
        """Write results.json, the designs CSV and the trade-off chart."""
        from .report import plot_tradeoff

        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        stem = file_stem(self.spec.spec)
        if hasattr(self.result, "ranking"):  # v0.6.15: a sensitivity study
            from .sensitivity import plot

            paths = {
                "json": out / f"{stem}_results.json",
                "csv": out / f"{stem}_ranking.csv",
                "samples": out / f"{stem}_samples.csv",
                "chart": out / f"{stem}_ranking.png",
            }
            paths["json"].write_text(results_json(self.to_json()), encoding="utf-8")
            self.result.ranking.to_csv(paths["csv"], index=False)
            self.result.samples.to_csv(paths["samples"], index=False)
            plot(self.result, paths["chart"])
            return paths
        if hasattr(self.result, "uncertainty"):  # v0.13.0
            from .uncertainty import plot as plot_wins

            paths = {
                "json": out / f"{stem}_results.json",
                "csv": out / f"{stem}_designs.csv",
                "samples": out / f"{stem}_samples.csv",
                "draws": out / f"{stem}_draws.csv",
                "chart": out / f"{stem}_picks.png",
            }
            paths["json"].write_text(results_json(self.to_json()), encoding="utf-8")
            self.result.designs.to_csv(paths["csv"], index=False, float_format="%.6g")
            self.result.samples.to_csv(paths["samples"], index=False, float_format="%.6g")
            self.result.draws.to_csv(paths["draws"], index=False, float_format="%.6g")
            plot_wins(self.result, paths["chart"])
            return paths
        paths = {
            "json": out / f"{stem}_results.json",
            "csv": out / f"{stem}_designs.csv",
            "chart": out / f"{stem}_tradeoff.png",
        }
        paths["json"].write_text(results_json(self.to_json()), encoding="utf-8")
        self.result.table.to_csv(paths["csv"], index=False)
        if getattr(self.result, "search", None) is not None:  # every design the search simulated
            paths["search"] = out / f"{stem}_simulated.csv"
            self.result.search.history.to_csv(paths["search"], index=False)
        plot_tradeoff(self.result, paths["chart"])
        from .report import plot_pick_traces

        picks_png = out / f"{stem}_picks.png"  # v0.9.1: inside the picks
        if plot_pick_traces(self.result, picks_png) is not None:
            paths["picks"] = picks_png
        return paths


def _num(x):
    """JSON-safe value: NaN and infinities become null, numpy scalars plain."""
    if x is None:
        return None
    if hasattr(x, "item"):
        x = x.item()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


def _check_sensitivity(sec: dict, errors: list[str]) -> dict:
    from .materials import PADS, PCM_LIBRARY
    from .module_design import KIND
    from .sensitivity import FACTORS

    d = sec.get("design")
    if isinstance(d, str) and d not in ("lightest", "lowest_energy", "balanced"):
        errors.append(f"sensitivity.design: lightest, lowest_energy, balanced or a design, got {d!r}")
    elif isinstance(d, dict):
        for k in d:
            if k not in SENSITIVITY_DESIGN_KEYS:
                errors.append(f"sensitivity.design.{k}: unknown key (allowed: {', '.join(SENSITIVITY_DESIGN_KEYS)})")
        topo = d.get("topology")
        if topo not in KIND:
            errors.append(f"sensitivity.design.topology: one of {', '.join(KIND)}, got {topo!r}")
        flow = d.get("flow_g_s", 0.0)
        if not _type_ok(flow, (int, float)) or (topo not in (None, "none") and not flow > 0):
            errors.append(f"sensitivity.design.flow_g_s: a positive number for {topo}, got {flow!r}")
        ch = d.get("chiller_C")
        if ch is not None and (not _type_ok(ch, (int, float)) or KIND.get(topo) != "liquid"):
            errors.append(f"sensitivity.design.chiller_C: a number, for liquid cooling only, got {ch!r}")
        f = d.get("filler")
        if f not in (None, "none") and f not in PCM_LIBRARY and f not in PADS:
            errors.append(f"sensitivity.design.filler: none or one of {', '.join([*PCM_LIBRARY, *PADS])}, got {f!r}")
        gap = d.get("gap_mm", 2.0)
        if not _type_ok(gap, (int, float)) or not gap > 0:
            errors.append(f"sensitivity.design.gap_mm: a positive number, got {gap!r}")
        hk = d.get("heater_kW", 0.0)
        if not _type_ok(hk, (int, float)) or hk < 0:
            errors.append(f"sensitivity.design.heater_kW: a number >= 0, got {hk!r}")
    if isinstance(sec.get("factors"), list):
        for i, n in enumerate(sec["factors"]):
            if n not in FACTORS:
                errors.append(f"sensitivity.factors[{i}]: one of {', '.join(FACTORS)}, got {n!r}")
    for n, r in (sec.get("ranges") or {}).items():
        if n not in FACTORS:
            errors.append(f"sensitivity.ranges.{n}: one of {', '.join(FACTORS)}")
        elif not (isinstance(r, list) and len(r) == 2 and all(_type_ok(v, (int, float)) for v in r) and r[0] < r[1]):
            errors.append(f"sensitivity.ranges.{n}: [low, high] with low below high, got {r!r}")
    return sec


def _check_uncertainty(sec: dict, errors: list[str]) -> dict:
    from .uncertainty import INPUTS

    if isinstance(sec.get("inputs"), list):
        if not sec["inputs"]:
            errors.append("uncertainty.inputs: must not be empty (null: every input)")
        for i, n in enumerate(sec["inputs"]):
            if n not in INPUTS:
                errors.append(f"uncertainty.inputs[{i}]: one of {', '.join(INPUTS)}, got {n!r}")
    for n, r in (sec.get("ranges") or {}).items():
        if n not in INPUTS:
            errors.append(f"uncertainty.ranges.{n}: one of {', '.join(INPUTS)}")
        elif not (isinstance(r, list) and len(r) == 2 and all(_type_ok(v, (int, float)) for v in r) and r[0] < r[1]):
            errors.append(f"uncertainty.ranges.{n}: [low, high] with low below high, got {r!r}")
        elif INPUTS[n][3] == "scale" and not r[0] > 0:
            errors.append(f"uncertainty.ranges.{n}: a multiplier, so above 0, got {r!r}")
        elif INPUTS[n][3] == "share" and not (0 <= r[0] and r[1] <= 1):
            errors.append(f"uncertainty.ranges.{n}: a share, so between 0 and 1, got {r!r}")
        elif n == "ribbon_joint" and r[0] < 0:
            errors.append(f"uncertainty.ranges.{n}: added resistance, so 0 or more, got {r!r}")
    return sec


def _search_block(log) -> dict:
    """How a search ran (v0.6.14); its designs are in the search CSV."""
    return {
        "method": "NSGA-II for mixed variables (pymoo)",
        "settings": dict(vars(log.settings)),
        "simulated": len(log.history),
        "asked": log.evaluations,
        "generations": log.generations,
        "judged_at_worst_case": log.worst_case,
        "feasible_found": int(log.history.feasible.sum()) if len(log.history) else 0,
    }


def _row(row) -> dict:
    return {k: _num(v) for k, v in row.items()}


def _assumptions(st) -> dict:
    """The labelled assumptions behind every number, so a results file carries them."""
    c, a = st.coolant, st.air
    return {
        "resolution": {k: v for k, v in vars(st.resolution).items()},
        "coolant": {
            # v0.6.12: h and the module channels' pressure drop come from the channel shape
            # (each design's h_W_m2K); these set the flow path and the rest of the loop.
            "cells_per_channel": c.cells_per_channel,
            "flow_ref_g_s_per_cell": c.flow_ref_g_s,
            "dp_loop_ref_Pa": c.dp_loop_ref_Pa,
            "pump_efficiency": c.pump_efficiency,
            "radiator_fan_W_per_W": c.radiator_fan_W_per_W,
        },
        "air": {
            "flow_ref_g_s_per_cell": a.flow_ref_g_s,
            "rows": a.rows,
            "duct_speed_m_s": a.duct_speed_m_s,
            "duct_loss_heads": a.duct_loss_heads,
            "plenum_cells": a.plenum_cells,
            "fan_efficiency": a.fan_efficiency,
            "bypass": a.bypass,
        },
        "chiller": {k: v for k, v in vars(st.chiller).items()},
        "wall_U_W_m2K": st.wall.U,
        "resistance_margin": st.resistance_margin,
        "pack_hardware": {k: v for k, v in vars(st.pack).items()},
    }


TEMPLATE = """\
# PackTherm study file, format 1. Every key below shows its default;
# delete what you don't need. Run with: packtherm run study.yaml --out-dir results/
packtherm_study: 1
name: my study                  # optional label
cell: M50                       # packtherm cells lists the library
mode: normal                    # normal, or fast (about 5x quicker; docs/FAST_MODE.md)
ambient_C: 25

duty:
  type: roadtrip                # constant, wltc, roadtrip or segments
  speed_kmh: 130                # roadtrip: motorway speed, 90% -> 10%, then a rapid charge
  charge_c_rate: null           # roadtrip: null = the cell's maximum charge rate
  pack_kWh: 60                  # pack size: sets the EV duties' current and sizes pack hardware
  pack_V: 350
  rest_h: 3                     # rest simulated after the event, for recovery
  prewarm_min: 0                # minutes warming on the plug before the duty (heaters, in a cold study)
  # constant: c_rate: 1.0, direction: discharge, soc0: null, soc_min: 0, soc_max: 1
  # wltc: cycles: 3
  # roadtrip: soc_start: 0.9, soc_arrive: 0.1   (a short drive, e.g. 0.3 to 0.1, makes a cold morning)
  # segments: steps: [[600, 1.0], [300, -0.5]]   (seconds, C-rate; negative charges)

requirements:
  T_max_C: null                 # null = min(45 degC, datasheet limit)
  dT_cell_max_C: 5              # in-cell spread
  recovery_max_min: null        # null = within the rest window
  cell_to_cell_max_K: null      # null = report only
  capacity_min_pct: null        # capacity left after life_years; null = report only

design_space:
  topologies: [none, air, bottom, ribbon]
  air_flows_g_s: [0.15, 0.3, 0.6]       # per cell
  coolant_flows_g_s: [0.02, 0.05]       # per cell
  chiller_C: [15]                       # chiller set-points; [] = no chiller
  fillers: [none, RT31, RT42, RT31-EG]  # between the cans
  gaps_mm: [2]                          # ribbons widen to their minimum
  packing: hex                          # or square
  heaters_kW: [0]                       # heater powers per pack to try in a cold study; 0 = none

options:
  edge_cells: true              # also simulate cells on the module wall
  wall_U: 5                     # module wall, W/m2K
  ribbon_contact_cm2K_W: 0      # extra resistance in the ribbon's joint; 0 = a full bond, a hand-built module: 40-110
  air_rows: 4                   # rows of cans each stream of air crosses: more cools better, costs fan power
  air_duct_speed_m_s: 10        # in the air ducts: slower saves fan power, takes space
  air_bypass_pct: 0             # air that goes round the cells, % of the fan's flow; 0 = well ducted
  r_margin: 0.2                 # worst-case resistance margin above the datasheet maximum
  chiller_cop: null             # null = from ambient (Carnot fraction)
  chiller_runs: event           # event (then radiator) or always
  liquid_loop_kg: 3
  air_system_kg: 4
  chiller_kg: 4
  life_years: 8                 # battery life estimate: the duty once a day; 0 = none
  life_park_C: null             # parked between duties at; null = ambient_C
  electricity_p_kWh: null       # running cost, p/kWh: a number or [low, high]; null = [6.5, 32.69]
  prices: null                  # part price overrides, GBP: e.g. {aluminium_kg: [3, 8]} (docs/COST.md)
  heat_to_C: 10                 # a study colder than this keeps its heat; heaters warm the cells to it
  cool_from_C: 30               # cold study: the radiator valve opens and the fans start here
  heater_max_C: 40              # cold study: the coolant heater's outlet stays at or below this
"""
