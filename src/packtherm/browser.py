"""PackTherm in the browser: the web app's engine when there is no server.

The web app runs this module under Pyodide (Python compiled to WebAssembly),
in several Web Workers at once. Every function takes and returns JSON text, so
the JavaScript side passes strings and never has to understand the numbers.

A study runs in steps that JavaScript schedules across the workers:

1. ``check_study(doc)``: validate it and count its designs.
2. ``evaluate(doc, i)`` for each design, in any worker, in any order.
3. ``finish(doc, rows, rechecks, elapsed_s)`` with every design's row. It
   either returns the results document, or asks for more runs at worst-case
   resistance (``{"need": [...]}``): a number is a design to re-check, run
   with ``evaluate(doc, i, worst=True)``; a text is a design at another flow,
   for the least flow a pick passes at (v0.7.5), run with
   ``evaluate_design(doc, key)``. JavaScript adds each answer to ``rechecks``
   under its number or text and calls ``finish`` again. The answer is the
   same as run_module_study's, since both end in module_study_result.

Rows cross between workers as JSON text written by Python's json module,
which round-trips floats exactly (NaN included), so the results document is
identical to the one ``packtherm run`` writes for the same study.
"""

from __future__ import annotations

import json
import math

_built: dict[str, tuple] = {}  # study JSON -> (spec, study, designs); one study at a time per worker


def _plain(x):
    """numpy scalars to Python ones, for json.dumps."""
    try:
        import numpy as np
    except ImportError:  # pragma: no cover
        raise TypeError(type(x)) from None
    if isinstance(x, np.bool_):
        return bool(x)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.floating):
        return float(x)
    raise TypeError(f"not JSON serialisable: {type(x).__name__}")


def _dump(obj) -> str:
    return json.dumps(obj, default=_plain)


def _error(message: str, errors: list[str] | None = None) -> str:
    return _dump({"ok": False, "error": message, "errors": errors or []})


def _clean(obj):
    """NaN and infinity to None, as the API sends them (JSON has no NaN)."""
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_clean(v) for v in obj]
    return obj


def _build(doc_json: str):
    if doc_json not in _built:
        from .study import StudySpec, validate

        spec = StudySpec(validate(json.loads(doc_json)))
        study = spec.build()
        _built.clear()
        _built[doc_json] = (spec, study, study.designs())
    return _built[doc_json]


def read_test(name: str, data, options: str = "{}") -> str:
    """One test file (its bytes) read and described (v0.15.0): packtherm.intake.describe.

    options: {"columns": {"time": ...}} names columns that were not recognised. When some are not, the answer
    carries the file's ``columns`` and which are ``missing``, for the page to ask."""
    import tempfile
    from pathlib import Path

    from .intake import describe
    from .testdata import TestDataError, load_test_data

    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / Path(name).name
        p.write_bytes(_bytes(data))
        try:
            test = describe(load_test_data(p, columns=json.loads(options).get("columns") or None))
        except TestDataError as e:
            if e.missing:
                what = " and ".join(e.missing)
                return _dump(
                    {
                        "ok": False,
                        "error": f"Which column is the {what}?",
                        "errors": [],
                        "columns": list(e.names),
                        "missing": list(e.missing),
                    }
                )
            return _error(str(e).removeprefix(f"{p.name}: "))
        except Exception as e:  # noqa: BLE001 - a damaged file can fail anywhere in a reader: say so, whatever it was
            return _error(f"could not be read ({type(e).__name__}: {e})")
    return _dump({"ok": True, "test": _clean(test)})


def check_tests(doc: str) -> str:
    """Whether a set of described tests makes a fit, and its test list if so: {tests, name, rated_capacity_Ah}."""
    from .intake import assess, test_list

    d = json.loads(doc)
    a = assess(d["tests"])
    listed = test_list(d["tests"], d.get("name") or "", d.get("rated_capacity_Ah")) if a["ready"] else None
    return _dump({"ok": True, **a, "test_list": listed})


_kept: list = []  # the folder a fit's files are kept in, in this worker (v0.15.1)


def _bytes(data) -> bytes:
    return bytes(data.to_py() if hasattr(data, "to_py") else data)  # a JavaScript array, under Pyodide


def keep_test(name: str, data) -> str:
    """A test file kept for fit_tests, in this worker's memory."""
    import tempfile
    from pathlib import Path

    if not _kept:
        _kept.append(Path(tempfile.mkdtemp()))
    (_kept[0] / Path(name).name).write_bytes(_bytes(data))
    return _dump({"ok": True})


def fit_tests(doc: str, progress=None) -> str:
    """Fit a cell to the files kept (v0.15.1), as ``packtherm fit`` does with their test list.

    doc: check_tests' {tests, name, rated_capacity_Ah}, and ``like``, the library cell of its size and mass.
    progress: called with (done, total). Returns the cell file's document."""
    import shutil

    from .fitting.testlist import TestListError, read_test_list, run_test_list
    from .intake import test_list

    d = json.loads(doc)
    try:
        if not _kept:
            raise ValueError("no test files were given")
        path = _kept[0] / "tests.yaml"
        path.write_text(
            test_list(d["tests"], d.get("name") or "", d.get("rated_capacity_Ah"), d.get("like")), encoding="utf-8"
        )
        _, cell, _ = run_test_list(read_test_list(path), progress=lambda _: None, steps=progress)
    except (ValueError, TestListError) as e:
        return _error(str(e).replace(f"{_kept[0]}/", "") if _kept else str(e))
    finally:
        while _kept:
            shutil.rmtree(_kept.pop(), ignore_errors=True)
    return _dump({"ok": True, "cell": _clean(cell)})


def version() -> str:
    from . import __version__

    return __version__


def library() -> str:
    """The cell library, as GET /cells gives it."""
    from .cells import library_summary

    return _dump(library_summary())


def check_cell(cell_json: str) -> str:
    """A user-defined cell checked, as POST /cells/check gives it."""
    from .user_cells import CellError, cell_summary, validate_cell

    try:
        spec, warnings = validate_cell(json.loads(cell_json), "")
    except CellError as e:
        lines = str(e).splitlines()
        return _error(lines[0].rstrip(":"), [x.strip() for x in lines[1:]])
    except ValueError as e:
        return _error(str(e))
    return _dump({"ok": True, "cell": spec, "derived": _clean(cell_summary(spec)), "warnings": warnings})


def profile_cell(cell_json: str) -> str:
    """A cell's profile (v0.9.0), as POST /cells/profile gives it: your own cell's definition, or a library key
    as a JSON string."""
    from .profile import cell_profile
    from .user_cells import CellError, cell_from_spec, validate_cell

    doc = json.loads(cell_json)
    if isinstance(doc, str):
        from .cells import get_cell

        try:
            return _dump({"ok": True, **cell_profile(get_cell(doc), doc.upper())})
        except (KeyError, ValueError) as e:
            return _error(str(e.args[0] if e.args else e))
    try:
        spec, _ = validate_cell(doc, "")
    except CellError as e:
        lines = str(e).splitlines()
        return _error(lines[0].rstrip(":"), [x.strip() for x in lines[1:]])
    except ValueError as e:
        return _error(str(e))
    return _dump({"ok": True, **cell_profile(cell_from_spec(spec), None, spec)})


def check_study(doc_json: str) -> str:
    """A study validated and its designs counted, as POST /studies/check gives it (no limits here)."""
    from .study import StudyError

    try:
        _spec, study, designs = _build(doc_json)
        if _spec.is_search or _spec.is_sensitivity or _spec.is_uncertainty:
            what = "Search" if _spec.is_search else "Sensitivity" if _spec.is_sensitivity else "Uncertainty"
            return _error(f"{what} runs from the command line (packtherm run), not in the browser yet.")
    except StudyError as e:
        lines = str(e).splitlines()
        return _error("Invalid study", [x.strip() for x in lines[1:]] or [str(e)])
    except (ValueError, TypeError) as e:
        return _error(str(e))
    return _dump({"ok": True, "designs": len(designs), "mode": study.mode, "within_limits": True, "problems": []})


def evaluate(doc_json: str, i: int, worst: bool = False) -> str:
    """One design's row: at nominal resistance, or re-checked at worst case."""
    from .module_design import _eval_args, recheck_args

    _spec, study, designs = _build(doc_json)
    # v0.9.1: at nominal resistance, a design keeps its trace (the picks' go in the results)
    args = recheck_args(study, designs[i]) if worst else (study, designs[i], None, True, True)
    return _dump(_eval_args(args))


def _design_key(d) -> str:
    """A design at another flow as text: the key JavaScript files its row under."""
    return "flow:" + json.dumps(
        {"topology": d.topology, "flow_g_s": d.flow_g_s, "inlet_C": d.inlet_C, "filler": d.filler, "gap_mm": d.gap_mm},
        sort_keys=True,
    )


def evaluate_design(doc_json: str, key: str) -> str:
    """A design at another flow (a key from finish's "need"), at worst-case resistance (v0.7.5)."""
    from .module_design import ModuleDesign, _eval_args, recheck_args

    _spec, study, _designs = _build(doc_json)
    d = ModuleDesign(**json.loads(key.removeprefix("flow:")))
    return _dump(_eval_args(recheck_args(study, d)))


class _NeedRecheck(Exception):
    def __init__(self, idx):
        self.idx = [i if isinstance(i, str) else int(i) for i in idx]


def finish(doc_json: str, rows_json, rechecks_json, elapsed_s: float) -> str:
    """The results document, or {"need": [...]} for designs to re-check first.

    rows_json: every design's row (JSON text), in design order.
    rechecks_json: re-checked rows so far, keyed by design index (as text or number).
    Either may also arrive as one JSON text (the web app sends them that way).
    """
    if isinstance(rows_json, str):
        rows_json = json.loads(rows_json)
    if isinstance(rechecks_json, str):
        rechecks_json = json.loads(rechecks_json)
    from .module_design import module_study_result
    from .study import StudyRun

    spec, study, designs = _build(doc_json)
    if len(rows_json) != len(designs):
        return _error(f"expected {len(designs)} designs, got {len(rows_json)}")
    rows = [json.loads(r) for r in rows_json]
    got = dict(rechecks_json)
    done = {int(k): json.loads(v) for k, v in got.items() if not str(k).startswith("flow:")}
    probed = {k: json.loads(v) for k, v in got.items() if str(k).startswith("flow:")}

    def recheck(idx):
        missing = [i for i in idx if int(i) not in done]
        if missing:
            raise _NeedRecheck(missing)
        return [done[int(i)] for i in idx]

    def probe(ds):
        keys = [_design_key(d) for d in ds]
        missing = [k for k in keys if k not in probed]
        if missing:
            raise _NeedRecheck(missing)
        return [probed[k] for k in keys]

    try:
        result = module_study_result(study, rows, recheck, probe=probe)
    except _NeedRecheck as e:
        return _dump({"ok": True, "need": e.idx})
    doc = StudyRun(spec, study, result, float(elapsed_s)).to_json()
    return json.dumps({"ok": True, "results": doc}, allow_nan=False, default=_plain)


__all__ = [
    "check_cell",
    "check_study",
    "check_tests",
    "evaluate",
    "evaluate_design",
    "finish",
    "fit_tests",
    "keep_test",
    "library",
    "profile_cell",
    "read_test",
    "version",
]
