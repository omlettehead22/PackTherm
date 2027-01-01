"""Test files read, sorted and checked for a fit (v0.15.0), as the site's page does it."""

import json
from pathlib import Path

import numpy as np
import pytest
import yaml

from packtherm import browser
from packtherm.fitting.circuit import MIN_PULSES as FIT_MIN_PULSES
from packtherm.fitting.circuit import STEP_C as FIT_STEP_C
from packtherm.fitting.testlist import read_test_list
from packtherm.intake import MIN_PULSES, ROLES, STEP_C, _temperature, assess, describe
from packtherm.testdata import TestDataError, TestRecord, load_test_data

ROOT = Path(__file__).parents[1]
T30 = ROOT / "tests/data/samsung_30t"
V30 = ROOT / "validation/data/samsung_30t"


def read(path):
    out = json.loads(browser.read_test(path.name, path.read_bytes()))
    assert out["ok"], out
    return out["test"]


def check(tests, **kw):
    return json.loads(browser.check_tests(json.dumps({"tests": tests, "name": "Cell", **kw})))


@pytest.fixture(scope="module")
def samsung():
    files = sorted(T30.glob("*.mat")) + [
        V30 / f"{p}_{k}.csv.gz"
        for p in ("40C", "25C", "10C", "0C", "m10C", "m20C")
        for k in ("1C_discharge_1", "Mixed1")
    ]
    return [read(f) for f in files]


def test_the_limits_are_the_fits_own():
    assert (MIN_PULSES, STEP_C) == (FIT_MIN_PULSES, FIT_STEP_C)


def test_the_page_offers_the_same_roles():
    page = (ROOT / "web/src/components/TestFiles.tsx").read_text(encoding="utf-8")
    assert all(f'["{k}", "{label}"]' in page for k, label in ROLES.items())


def test_the_samsungs_files_are_sorted_as_its_hand_written_test_list(samsung, tmp_path):
    """Every part and temperature of docs/examples/fitting/samsung_30t_tests.yaml, from the files alone."""
    out = check(samsung, rated_capacity_Ah=3.0)
    assert out["ready"] and out["studies"] and not out["missing"]
    mine = yaml.safe_load(out["test_list"])
    ours = yaml.safe_load((ROOT / "docs/examples/fitting/samsung_30t_tests.yaml").read_text())

    def names(x):
        return [names(v) for v in x] if isinstance(x, list) else x if not isinstance(x, str) else Path(x).name

    assert mine["slow"] == names(ours["slow"])
    assert sorted(mine["temperatures"], key=lambda r: r["at"]) == sorted(
        ({k: names(v) for k, v in r.items()} for r in ours["temperatures"]), key=lambda r: r["at"]
    )
    # and packtherm fit reads it, with the files beside it
    for t in samsung:
        (tmp_path / t["name"]).write_bytes(b"")
    (tmp_path / "tests.yaml").write_text(out["test_list"], encoding="utf-8")
    assert len(read_test_list(tmp_path / "tests.yaml").sets) == 6


def test_what_is_missing_is_said(samsung):
    pulses = [t for t in samsung if t["role"] == "pulses"]
    slow = [t for t in samsung if t["role"] == "slow"]
    out = check(pulses)
    assert not out["ready"] and out["test_list"] is None
    assert any("slow full discharge" in m for m in out["missing"])
    out = check(slow)
    assert any("pulse test or a drive cycle" in m for m in out["missing"])
    two = [t for t in samsung if t["at_C"] in (25, 40)]
    out = check(two)
    assert out["ready"] and not out["studies"] and any("Add 1 more" in a for a in out["advice"])
    # a steady discharge alone has too few changes in current to show the resistance
    out = check([t for t in two if t["role"] in ("slow", "discharge")])
    assert not out["ready"] and any("fewer than 5 sudden changes" in m for m in out["missing"])
    out = check([{**t, "at_C": None} if t["role"] == "cycle" else t for t in two])
    assert any("give its temperature" in m for m in out["missing"])
    out = check([{**t, "at_C": 25.0} for t in slow] + pulses)
    assert any("a fit takes one" in m for m in out["missing"])
    # a role that the file can't fill is refused, not fitted
    out = check(
        [
            {**t, "role": "pulses"} if t["role"] == "discharge" and t["at_C"] == 25 else t
            for t in two
            if t["role"] != "pulses"
        ]
    )
    assert any("the fit needs 5 or more" in m for m in out["missing"])


def test_other_testers_and_cells_are_sorted_too():
    want = {
        "panasonic_18650pf/03-11-17_10.10 3390_dis5_10p.mat": "steps",
        "panasonic_18650pf/05-08-17_13.26 C20 OCV Test_C20_25dC.mat": "slow",
        "panasonic_18650pf/07-22-17_22.44 4020_Dis1C_1.mat": "discharge",
        "panasonic_18650pf/07-22-17_23.40 4020_Charge2.mat": "skip",
    }
    for f, role in want.items():
        assert read(ROOT / "tests/data" / f)["role"] == role, f
    a123 = ROOT / "validation/data/a123_26650"
    assert read(a123 / "P25_C30_charge.csv.gz")["role"] == "slow_charge"
    assert read(a123 / "P25_DYN20.csv.gz")["role"] == "cycle"


def test_every_role_has_a_name_and_the_trace_keeps_the_extremes(samsung):
    t = next(t for t in samsung if t["role"] == "pulses" and t["at_C"] == 25)
    assert set(t["problems"]) == set(ROLES) - {"skip", "check"}
    v = t["trace"]["voltage_V"]
    assert len(v) <= 602 and (min(v), max(v)) == pytest.approx(t["voltage_V"], abs=1e-4)


@pytest.mark.parametrize(
    "name, start, want",
    [
        ("25degC_1C.csv", 24.0, 25.0),
        ("1C_n10degC.csv", -9.5, -10.0),
        ("cell_1C.csv", 24.0, 25.0),  # a rate, not 1 degC: the data disagrees
        ("cell_1C.csv", None, None),
        ("40degC.csv", None, 40.0),
        ("m20C_US06.csv", -18.8, -20.0),
        ("run7.csv", 11.2, 10.0),
    ],
)
def test_temperature_from_name_and_data(name, start, want):
    t = np.arange(100.0)
    rec = TestRecord(t, t * 0 + 1, t * 0 + 3.7, None if start is None else t * 0 + start, None, None, name)
    assert _temperature(rec)[0] == want


# -- the reader, for what testers export


def rows(n=200):
    t = np.arange(n) * 1.0
    I = np.where((t > 50) & (t < 150), -2.0, 0.0)
    return t, I, 3.7 + 0.03 * I - 0.0002 * np.clip(t - 50, 0, 100)


def test_a_table_below_lines_about_the_test(tmp_path):
    t, I, V = rows()
    p = tmp_path / "tester.txt"
    head = "Tester: X200\nOperator:\tA. Person\n\nTemperature 25 °C\n"
    body = "Test Time (s)\tCurrent (mA)\tVoltage (V)\n" + "\n".join(
        f"{a}\t{b * 1e3}\t{c:.4f}" for a, b, c in zip(t, I, V)
    )
    p.write_bytes((head + body).encode("cp1252"))
    rec = load_test_data(p)
    assert len(rec) == 200 and rec.current_A.max() == pytest.approx(2.0)
    assert any("line 5" in c for c in rec.conversions)


def test_a_units_row_and_decimal_commas(tmp_path):
    t, I, V = rows()
    p = tmp_path / "t.csv"
    p.write_text("Time,Current,Voltage\ns,mA,V\n" + "\n".join(f"{a},{b * 1e3},{c:.4f}" for a, b, c in zip(t, I, V)))
    rec = load_test_data(p)
    assert len(rec) == 200 and rec.current_A.max() == pytest.approx(2.0) and not rec.warnings
    text = "Time (s);Current (A);Voltage (V)\n" + "\n".join(f"{a};{b};{c:.4f}" for a, b, c in zip(t, I, V))
    p.write_text(text.replace(".", ","))
    rec = load_test_data(p)
    assert len(rec) == 200 and rec.voltage_V.max() == pytest.approx(3.7)
    assert any("decimal commas" in c for c in rec.conversions)


def test_unknown_columns_are_asked_about(tmp_path):
    t, I, V = rows()
    text = "secs,flow,volts_x\n" + "\n".join(f"{a},{b},{c:.4f}" for a, b, c in zip(t, I, V))
    out = json.loads(browser.read_test("odd.csv", text.encode()))
    assert not out["ok"] and out["columns"] == ["secs", "flow", "volts_x"]
    assert out["missing"] == ["time", "current", "voltage"]
    cols = {"time": "secs", "current": "flow", "voltage": "volts_x"}
    out = json.loads(browser.read_test("odd.csv", text.encode(), json.dumps({"columns": cols})))
    assert out["ok"] and out["test"]["samples"] == 200


@pytest.mark.parametrize(
    "name, data, says",
    [
        ("empty.csv", b"", "is empty"),
        ("book.xlsx", b"PK", "save the sheet as CSV"),
        ("broken.mat", b"not matlab", "MATLAB"),
        ("notes.docx", b"PK", "unknown file type"),
        ("cut.csv.gz", b"\x1f\x8b\x08\x00", "could not be read"),
        ("text.csv", b"just some words\nand more\n", "column"),
    ],
)
def test_a_bad_file_is_said_not_raised(name, data, says):
    out = json.loads(browser.read_test(name, data))
    assert not out["ok"] and says in out["error"] and "/tmp" not in out["error"]


def test_no_temperature_in_the_file(tmp_path):
    t, I, V = rows()
    p = tmp_path / "x.csv"
    p.write_text("Time,Current,Voltage\n" + "\n".join(f"{a},{b},{c:.4f}" for a, b, c in zip(t, I, V)))
    d = describe(load_test_data(p))
    assert d["at_C"] is None and d["temperature_C"] is None
    assert "No cell temperature" in d["problems"]["pulses"][0]["text"]
    assert not assess([{**d, "role": "pulses"}])["ready"]
    with pytest.raises(TestDataError):
        load_test_data(tmp_path / "gone.csv")


def _pages():
    import importlib.util

    spec = importlib.util.spec_from_file_location("build_pages", ROOT / "web/scripts/build_pages.py")
    pages = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pages)
    return pages


def test_the_sites_sample_set_makes_a_fit(tmp_path):
    pages = _pages()
    pages.write_samples(tmp_path)
    index = json.loads((tmp_path / "index.json").read_text())
    assert "CC BY 4.0" in index["credit"] and "10.17632/9xyvy2njj3.2" in index["credit"]
    tests = []
    for f in index["files"]:
        t = read(tmp_path / f["file"])
        assert not t["problems"].get(t["role"]), f
        tests.append({**t, "role": f.get("role", t["role"])})
    out = check(tests)
    assert out["ready"] and out["studies"] and out["temperatures"] == [40, 25, 0] and out["advice"] == []
    assert sum((tmp_path / f["file"]).stat().st_size for f in index["files"]) < 6e6


def test_a_cell_is_fitted_from_the_sample_as_the_site_does_it(tmp_path):
    """Two temperatures of the sample set through the worker's calls (v0.15.1)."""
    pages = _pages()
    pages.write_samples(tmp_path)
    tests, steps = [], []
    for at in (25, 40):
        for kind in ("slow_discharge.mat", "drive_cycle.csv", "discharge.csv"):
            f = tmp_path / f"30T_{at}degC_{kind}"
            tests.append(read(f))
            assert json.loads(browser.keep_test(f.name, f.read_bytes()))["ok"]
    doc = json.dumps({"tests": tests, "name": "Mine", "rated_capacity_Ah": 3, "like": "30T-LUMPED"})
    out = json.loads(browser.fit_tests(doc, lambda a, b: steps.append((a, b))))
    assert out["ok"], out
    assert out["cell"]["name"] == "Mine" and not out["cell"]["usable_in_studies"]  # two temperatures
    assert steps == [(i, 6) for i in range(1, 7)]
    out = json.loads(browser.fit_tests(doc))  # the files went with the first fit
    assert not out["ok"] and "no test files" in out["error"]
    # files that don't add up are said, not raised
    browser.keep_test(tests[0]["name"], b"x")
    out = json.loads(browser.fit_tests(json.dumps({"tests": tests[:1], "name": "Mine"})))
    assert not out["ok"] and "not ready for a fit" in out["error"]
