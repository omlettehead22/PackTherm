"""The library in brief (v0.9.0.1): each cell's type, and what its model rests on."""

from packtherm.cells import CELLS, COMPARISON, EVIDENCE, library_summary


def test_every_cell_has_a_type_and_its_evidence():
    s = library_summary()
    assert set(s) == set(CELLS)
    assert {k for k in CELLS if k not in COMPARISON} == set(EVIDENCE)  # a new design cell needs its line
    types = {k: v["type"] for k, v in s.items() if v["group"] == "design"}
    assert types["CALB"] == types["LFP280"] == "prismatic" and types["TURNIGY"] == "pouch"
    assert types["M50"] == "cylindrical"
    assert s["CALB-LUMPED"]["evidence"].startswith("For comparison: the lumped model of the CALB")
