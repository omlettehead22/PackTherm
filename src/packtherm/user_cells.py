"""User-defined cells from datasheet values: cylindrical, and from v0.8.0 prismatic and pouch.

A cell is described by what a datasheet gives: size, mass, capacity, nominal
voltage, DC resistance and limits. It uses the lumped resistance model (as the
library's LG MJ1): heat I^2 R(SOC, T) plus entropic heat, with no voltage
model, so no voltage cut-off or constant-voltage charge taper. Results on it
are labelled "user-defined, lumped DCIR" and are less accurate than the
validated cells.

Chemistries (v0.5.2):

* ``NMC``: NMC/graphite. Jelly-roll heat capacity and conductivities from the
  layer properties behind the LG M50 (O'Regan 2022), NMC811/graphite entropic
  heat.
* ``NCA``: NCA/graphite. The same jelly-roll properties (an assumption); no
  entropic heat, as for the validated Panasonic NCA cell, because published
  NCA entropic profiles disagree even on sign.
* ``LFP`` (v0.5.4): LFP/graphite. Heat capacity and conductivities measured on
  whole cylindrical LFP cells (``cells.LFP_*``, from a meta-analysis and
  Drake 2014): radial conduction about a third of NMC's. Graphite-dominated
  entropic heat (``cells.lfp_graphite_dUdT``). Literature values from cells
  other than yours: lower confidence than the NMC values.

Values are checked for plausibility so a unit slip (mass in kg, resistance in
ohms) fails loudly; values that are possible but unusual give warnings.

YAML example::

    name: My 21700 cell
    format: 21700
    chemistry: NMC
    capacity_Ah: 5.0
    V_nominal: 3.6
    mass_g: 69
    DCIR_mOhm: 22
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from .cells import (
    LFP_CP,
    LFP_K_AXIAL,
    LFP_K_RADIAL,
    Cell,
    lfp_graphite_dUdT,
    nmc811_graphite_dUdT,
    nmc811_jellyroll_k_axial,
    nmc811_jellyroll_properties,
)

# Nominal can sizes [mm] (diameter, height). Override with diameter_mm and height_mm.
FORMATS = {"18650": (18.4, 65.0), "21700": (21.1, 70.1), "26650": (26.2, 65.2), "4680": (46.0, 80.0)}
# Flat cells (v0.8.0): no nominal size; give thickness_mm, width_mm and height_mm.
FLAT_FORMATS = ("prismatic", "pouch")
FLAT_SIZE = ("thickness_mm", "width_mm", "height_mm")
TAB_SHARE_FLAT = 0.05  # the library's flat cells' assumption (v0.7.3)
CHEMISTRIES = ("NMC", "NCA", "LFP")
ENTROPIC = ("NMC", "LFP")  # chemistries with an entropic heat profile
# Plausibility per chemistry: nominal voltage error band and usual band [V],
# usual density band [g/cm3], energy density error and warning limits [Wh/L].
CHECKS = {
    "NMC": {"V_err": (3.3, 4.2), "V_ok": (3.4, 3.8), "rho_ok": (2.2, 3.2), "whl_err": 1000, "whl_warn": 800},
    "NCA": {"V_err": (3.3, 4.2), "V_ok": (3.4, 3.8), "rho_ok": (2.2, 3.2), "whl_err": 1000, "whl_warn": 800},
    "LFP": {"V_err": (2.9, 3.45), "V_ok": (3.1, 3.35), "rho_ok": (1.9, 2.7), "whl_err": 600, "whl_warn": 500},
}


class CellError(ValueError):
    """A cell definition that cannot be used; the message lists every problem."""


from .study import _nonneg, _optional, _pos, _rule

NUM = (int, float)
OPT_NUM = (int, float, type(None))
_opt_pos = _optional(_pos)


@_rule(choices=[*FORMATS, *FLAT_FORMATS])
def _format(x):
    """A format name; YAML reads an unquoted 21700 as a number, so numbers count too."""
    ok = x is None or str(x) in FORMATS or str(x).lower() in FLAT_FORMATS
    return None if ok else f"must be one of: {', '.join([*FORMATS, *FLAT_FORMATS])}"


def _share(x):
    return None if x is None or 0 <= x < 0.5 else "must be from 0 up to (not including) 0.5"


@_rule(choices=list(CHEMISTRIES))
def _chemistry(x):
    return None if x.upper() in CHEMISTRIES else f"must be one of: {', '.join(CHEMISTRIES)}"


CELL_KEYS = {
    "name": (str, None, None),
    # (int, str): YAML reads an unquoted 21700 as a number
    "format": ((str, int, type(None)), None, _format),
    "diameter_mm": (OPT_NUM, None, _opt_pos),
    "height_mm": (OPT_NUM, None, _opt_pos),
    # v0.8.0: flat cells (format: prismatic or pouch)
    "thickness_mm": (OPT_NUM, None, _opt_pos),
    "width_mm": (OPT_NUM, None, _opt_pos),
    # v0.8.0: the tabs' share of the resistance (flat cells; v0.7.3) and the charge map (v0.7.4)
    "tab_share": (OPT_NUM, None, _share),
    "charge_map": ((list, type(None)), None, None),
    "chemistry": (str, "NMC", _chemistry),
    "capacity_Ah": (NUM, None, _pos),
    "V_nominal": (NUM, None, _pos),
    "mass_g": (NUM, None, _pos),
    "DCIR_mOhm": (NUM, None, _pos),
    "DCIR_max_mOhm": (OPT_NUM, None, _opt_pos),
    "max_discharge_A": (OPT_NUM, None, _opt_pos),
    "max_charge_A": (OPT_NUM, None, _opt_pos),
    "T_max_charge_C": (OPT_NUM, None, None),
    "T_max_discharge_C": (OPT_NUM, None, None),
    "T_min_charge_C": (OPT_NUM, None, None),
    "T_min_discharge_C": (OPT_NUM, None, None),
    # Optional overrides for anyone with better data
    "cp_J_kgK": (OPT_NUM, None, _opt_pos),
    "k_radial_W_mK": (OPT_NUM, None, _opt_pos),
    "k_axial_W_mK": (OPT_NUM, None, _opt_pos),
    "Ea_kJ_mol": (OPT_NUM, None, _optional(_nonneg)),
    # v0.8.0: a DC resistance in the cold (at T_cold_C), from which the rise in the cold is worked out
    "DCIR_cold_mOhm": (OPT_NUM, None, _opt_pos),
    "T_cold_C": (NUM, 0.0, None),
    "entropic": (bool, True, None),
    # v0.6.16: the cell's own reversible heat, dU/dT by state of charge (e.g. from a BPX file),
    # instead of the chemistry's
    "entropic_soc": ((list, type(None)), None, None),
    "entropic_mV_K": ((list, type(None)), None, None),
    "source": ((str, type(None)), None, None),
}
REQUIRED = ("name", "capacity_Ah", "V_nominal", "mass_g", "DCIR_mOhm")


def validate_cell(doc: Any, where: str = "cell.") -> tuple[dict, list[str]]:
    """Check a cell definition; return it with defaults filled in, and warnings.

    Raises CellError listing every problem, each naming its field.
    """
    from .study import _check_section

    errors: list[str] = []
    if not isinstance(doc, dict):
        raise CellError(f"{where.rstrip('.')}: a cell definition must be a mapping of keys to values")
    if "packtherm_fitted_cell" in doc:
        from .fitting.cellfile import refusal

        why = refusal(doc, where)
        if why:
            raise CellError("Fitted cell file, not usable in studies:\n  " + why)
        like = doc.get("like")
        if not isinstance(like, str) or not like:
            raise CellError(f"Fitted cell file:\n  {where}like: name the cell for size, mass and thermal properties")
        return doc, []
    spec = _check_section(doc, CELL_KEYS, where, errors)
    for k in REQUIRED:
        if k not in doc:
            errors.append(f"{where}{k}: required")
    flat = str(spec.get("format") or "").lower() in FLAT_FORMATS
    if flat:
        for k in FLAT_SIZE:
            if spec.get(k) is None:
                errors.append(f"{where}{k}: required for a {str(spec['format']).lower()} cell")
        if spec.get("diameter_mm") is not None:
            errors.append(f"{where}diameter_mm: a flat cell has no diameter (give thickness_mm and width_mm)")
    elif spec.get("format") is None and (spec.get("diameter_mm") is None or spec.get("height_mm") is None):
        errors.append(
            f"{where}format: give a format ({', '.join(FORMATS)}) or both diameter_mm and height_mm; "
            f"or {' or '.join(FLAT_FORMATS)} with {', '.join(FLAT_SIZE)}"
        )
    else:
        for k in ("thickness_mm", "width_mm", "tab_share"):
            if spec.get(k) is not None:
                errors.append(f"{where}{k}: only for flat cells (format: {' or '.join(FLAT_FORMATS)})")
    _check_entropic_table(spec, where, errors)
    _check_charge_map(spec, where, errors)
    if errors:
        raise CellError("Invalid cell:\n  " + "\n  ".join(errors))

    spec["chemistry"] = spec["chemistry"].upper()
    if spec["format"] is not None:
        spec["format"] = str(spec["format"])
    if flat:
        spec["format"] = spec["format"].lower()
        if spec["tab_share"] is None:
            spec["tab_share"] = TAB_SHARE_FLAT
        warnings = _plausibility_flat(spec, where, errors)
        if errors:
            raise CellError("Implausible cell (check the units):\n  " + "\n  ".join(errors))
        return spec, warnings
    d, h = FORMATS.get(spec["format"] or "", (None, None))
    spec["diameter_mm"] = spec["diameter_mm"] if spec["diameter_mm"] is not None else d
    spec["height_mm"] = spec["height_mm"] if spec["height_mm"] is not None else h
    warnings = _plausibility(spec, where, errors)
    if errors:
        raise CellError("Implausible cell (check the units):\n  " + "\n  ".join(errors))
    return spec, warnings


def _check_entropic_table(s: dict, where: str, errors: list[str]) -> None:
    soc, dudt = s.get("entropic_soc"), s.get("entropic_mV_K")
    if soc is None and dudt is None:
        return
    if soc is None or dudt is None:
        errors.append(f"{where}entropic_soc, entropic_mV_K: give both or neither")
        return
    if len(soc) != len(dudt) or len(soc) < 2:
        errors.append(f"{where}entropic_mV_K: as many values as entropic_soc, two or more")
        return
    if not all(isinstance(x, NUM) and not isinstance(x, bool) for x in soc + dudt):
        errors.append(f"{where}entropic_soc, entropic_mV_K: numbers only")
        return
    if any(soc[i + 1] <= soc[i] for i in range(len(soc) - 1)) or soc[0] < 0 or soc[-1] > 1:
        errors.append(f"{where}entropic_soc: rising, from 0 to 1")
    if max(abs(x) for x in dudt) > 2.0:
        errors.append(f"{where}entropic_mV_K: dU/dT is within about +-1 mV/K for lithium-ion cells (check the units)")


class TableDUdT:
    """dU/dT from a table by state of charge [V/K]; a class so worker processes can take it."""

    def __init__(self, soc, mV_K):
        self.soc, self.V_K = tuple(float(x) for x in soc), tuple(1e-3 * float(x) for x in mV_K)

    def __call__(self, soc: float) -> float:
        from bisect import bisect_right

        s = min(max(float(soc), self.soc[0]), self.soc[-1])
        k = min(bisect_right(self.soc, s), len(self.soc) - 1)
        a, b = self.soc[k - 1], self.soc[k]
        return self.V_K[k - 1] + (self.V_K[k] - self.V_K[k - 1]) * (s - a) / (b - a)


def _check_charge_map(s: dict, where: str, errors: list[str]) -> None:
    """The charge map (v0.8.0 in cell files; v0.7.4): [from degC, to degC, max C or null] bands."""
    m = s.get("charge_map")
    if m is None:
        return
    ok = isinstance(m, list) and m and all(
        isinstance(b, list)
        and len(b) == 3
        and all(isinstance(v, NUM) and not isinstance(v, bool) for v in b[:2])
        and (b[2] is None or (isinstance(b[2], NUM) and not isinstance(b[2], bool) and b[2] >= 0))
        and b[0] < b[1]
        for b in m
    )
    if not ok:
        errors.append(
            f"{where}charge_map: a list of [from degC, to degC, max C] bands, from below to above, "
            "max C at least 0 or null for any current (e.g. [[0, 10, 0.2], [10, 45, 1.0]])"
        )


# Flat cells (v0.8.0): sizes [mm] no prismatic or pouch Li-ion cell is outside. Width covers blade cells
# (about 960 mm long, standing on a long edge); the resistance goes lower than for cans, as big
# prismatic cells reach 0.1-0.3 mOhm.
FLAT_RANGE = {"thickness_mm": (2.0, 100.0), "width_mm": (20.0, 1200.0), "height_mm": (20.0, 400.0)}
R_RANGE = {"can": (0.5, 500.0), "flat": (0.05, 500.0)}


def _plausibility_flat(s: dict, where: str, errors: list[str]) -> list[str]:
    """As _plausibility, for a prismatic or pouch cell (v0.8.0)."""
    for k, (lo, hi) in FLAT_RANGE.items():
        if not lo <= s[k] <= hi:
            hint = " (sizes are in millimetres)" if s[k] < lo else ""
            errors.append(f"{where}{k}: {s[k]:g} mm is outside {lo:g}-{hi:g} mm for a flat cell{hint}")
    if s["thickness_mm"] > min(s["width_mm"], s["height_mm"]):
        errors.append(f"{where}thickness_mm: {s['thickness_mm']:g} mm is more than the width or height (swapped?)")
    if errors:
        return []
    vol_cm3 = s["thickness_mm"] * s["width_mm"] * s["height_mm"] / 1000.0
    return _plausibility_common(s, vol_cm3, "flat", where, errors)


def _plausibility(s: dict, where: str, errors: list[str]) -> list[str]:
    """Errors for values no real cylindrical Li-ion cell has (usually a unit slip); warnings for unusual ones."""
    dia, hgt = s["diameter_mm"], s["height_mm"]
    if not 8 <= dia <= 60:
        errors.append(f"{where}diameter_mm: {dia:g} mm is outside 8-60 mm for a cylindrical cell")
    if not 30 <= hgt <= 200:
        errors.append(f"{where}height_mm: {hgt:g} mm is outside 30-200 mm for a cylindrical cell")
    if errors:
        return []
    vol_cm3 = math.pi * (dia / 20) ** 2 * (hgt / 10)
    return _plausibility_common(s, vol_cm3, "can", where, errors)


def _plausibility_common(s: dict, vol_cm3: float, shape: str, where: str, errors: list[str]) -> list[str]:
    """The checks a can and a flat cell share, on the cell's outer volume."""
    warn: list[str] = []
    rho = s["mass_g"] / vol_cm3
    if not 1.5 <= rho <= 4.0:
        hint = " (mass_g is in grams)" if rho < 1.5 else ""
        errors.append(f"{where}mass_g: gives a density of {rho:.2f} g/cm3, outside 1.5-4.0{hint}")
    elif not CHECKS[s["chemistry"]]["rho_ok"][0] <= rho <= CHECKS[s["chemistry"]]["rho_ok"][1]:
        lo, hi = CHECKS[s["chemistry"]]["rho_ok"]
        warn.append(f"{where}mass_g: density {rho:.2f} g/cm3 is unusual for {s['chemistry']} (most {lo:g}-{hi:g})")
    chem, ck = s["chemistry"], CHECKS[s["chemistry"]]
    V, (v_lo, v_hi), (ok_lo, ok_hi) = s["V_nominal"], ck["V_err"], ck["V_ok"]
    if not v_lo <= V <= v_hi:
        hint = ""
        if chem != "LFP" and 2.9 <= V < v_lo:
            hint = " (LFP cells are about 3.2 V: is this chemistry: LFP?)"
        elif chem == "LFP" and V > v_hi:
            hint = " (NMC and NCA cells are about 3.6 V: is the chemistry right?)"
        errors.append(f"{where}V_nominal: {V:g} V is outside {v_lo:g}-{v_hi:g} V for {chem}{hint}")
    elif not ok_lo <= V <= ok_hi:
        warn.append(f"{where}V_nominal: {V:g} V is unusual for {chem} (most {ok_lo:g}-{ok_hi:g} V)")
    wh_l = s["capacity_Ah"] * s["V_nominal"] / (vol_cm3 / 1000)
    if not 100 <= wh_l <= ck["whl_err"]:
        hint = " (capacity_Ah is in amp-hours, not mAh)" if wh_l > 10_000 else ""
        errors.append(f"{where}capacity_Ah: gives {wh_l:.0f} Wh/L, outside 100-{ck['whl_err']} Wh/L for {chem}{hint}")
    elif wh_l > ck["whl_warn"]:
        warn.append(f"{where}capacity_Ah: {wh_l:.0f} Wh/L is above any production {chem} cell (about {ck['whl_warn']})")
    if s.get("DCIR_cold_mOhm") is not None:
        if s.get("Ea_kJ_mol") is not None:
            errors.append(f"{where}DCIR_cold_mOhm: give this or Ea_kJ_mol, not both")
        if not -40 <= s["T_cold_C"] <= 15:
            errors.append(f"{where}T_cold_C: {s['T_cold_C']:g} degC is outside -40 to 15 degC")
        elif s["DCIR_cold_mOhm"] <= s["DCIR_mOhm"]:
            errors.append(f"{where}DCIR_cold_mOhm: {s['DCIR_cold_mOhm']:g} is not above DCIR_mOhm at 25 degC")
        elif cold_Ea(s) / 1e3 > 80:
            errors.append(f"{where}DCIR_cold_mOhm: gives {cold_Ea(s) / 1e3:.0f} kJ/mol, above 80 (in milliohms?)")
    r = s["DCIR_mOhm"]
    r_lo, r_hi = R_RANGE[shape]
    if not r_lo <= r <= r_hi:
        hint = " (DCIR_mOhm is in milliohms)" if r < r_lo else ""
        errors.append(f"{where}DCIR_mOhm: {r:g} mOhm is outside {r_lo:g}-{r_hi:g}{hint}")
    rmax = s["DCIR_max_mOhm"]
    if rmax is not None and rmax < r:
        errors.append(f"{where}DCIR_max_mOhm: {rmax:g} is below DCIR_mOhm ({r:g})")
    for k in ("max_discharge_A", "max_charge_A"):
        if s[k] is not None and s[k] / s["capacity_Ah"] > 20:
            warn.append(f"{where}{k}: {s[k] / s['capacity_Ah']:.0f}C is very high")
    for k in ("T_max_charge_C", "T_max_discharge_C"):
        if s[k] is not None and not 20 <= s[k] <= 90:
            errors.append(f"{where}{k}: {s[k]:g} degC is outside 20-90 degC")
    for k in ("T_min_charge_C", "T_min_discharge_C"):
        if s[k] is not None and not -60 <= s[k] <= 20:
            errors.append(f"{where}{k}: {s[k]:g} degC is outside -60-20 degC")
    if s["chemistry"] == "NCA" and s["entropic"]:
        warn.append(
            f"{where}chemistry: NCA has no entropic heat in PackTherm (published profiles disagree); "
            "set entropic: false to silence this"
        )
    return warn


def cold_Ea(s: dict) -> float:
    """Ea (J/mol) from the DC resistance at 25 degC and at T_cold_C (v0.8.0): R(T) = R25 exp(Ea/R (1/T - 1/T25))."""
    T = s["T_cold_C"] + 273.15
    return 8.314462618 * math.log(s["DCIR_cold_mOhm"] / s["DCIR_mOhm"]) / (1 / T - 1 / 298.15)


def _milli(x: float) -> float:
    """x / 1000, by moving the decimal point: float("65.1e-3") is exactly the literal
    65.1e-3, where 65.1 / 1000 is one unit in the last place off."""
    return float(f"{float(x)!r}e-3")


def _zero(_soc: float) -> float:
    return 0.0


def resolve_like(doc: dict, base: str | Path) -> dict:
    """A fitted cell file read from disk: its ``like`` cell file, if relative, is relative to it."""
    like = doc.get("like")
    if (
        "packtherm_fitted_cell" in doc
        and isinstance(like, str)
        and like.lower().endswith((".yaml", ".yml", ".json"))
        and not Path(like).is_absolute()
    ):
        doc = {**doc, "like": str(Path(base) / like)}
    return doc


def cell_from_spec(spec: dict, base: str | Path | None = None) -> Cell:
    """Build a Cell from a validated definition (see ``validate_cell``): a datasheet one or a fitted cell file."""
    if "packtherm_fitted_cell" in spec:
        from .fitting.cellfile import cell_from_doc

        try:
            return cell_from_doc(spec, base)
        except KeyError as e:
            raise CellError(f"Fitted cell file:\n  cell.like: {e.args[0]}") from None
    chem = spec["chemistry"]
    if chem == "LFP":
        cp_jr, k_jr, k_ax, dudt = LFP_CP, LFP_K_RADIAL, LFP_K_AXIAL, lfp_graphite_dUdT
    else:
        _, cp_jr, k_jr = nmc811_jellyroll_properties()
        k_ax, dudt = nmc811_jellyroll_k_axial(), nmc811_graphite_dUdT
    entropic = spec["entropic"] and chem in ENTROPIC
    if spec.get("entropic_soc") is not None:  # the cell's own table (v0.6.16)
        dudt, entropic = TableDUdT(spec["entropic_soc"], spec["entropic_mV_K"]), spec["entropic"]
    cap = float(spec["capacity_Ah"])
    r0 = _milli(spec["DCIR_mOhm"])
    rmax = _milli(spec["DCIR_max_mOhm"] or spec["DCIR_mOhm"])
    from .cells import LUMPED_SLOW

    kw = dict(LUMPED_SLOW["LFP" if chem == "LFP" else "NMC"])  # the slow losses (v0.6.11)
    if spec["Ea_kJ_mol"] is not None:
        kw["Ea_R"] = spec["Ea_kJ_mol"] * 1e3
    elif spec.get("DCIR_cold_mOhm") is not None:  # v0.8.0
        kw["Ea_R"] = cold_Ea(spec)
    if spec["format"] in FLAT_FORMATS:  # v0.8.0: a slab, its layers across the thickness
        kw |= {
            "diameter": 0.0,
            "thickness": _milli(spec["thickness_mm"]),
            "width": _milli(spec["width_mm"]),
            "tab_share": float(spec["tab_share"]),
        }
        form = spec["format"]
    else:
        kw["diameter"] = _milli(spec["diameter_mm"])
        form = spec["format"] or f"{spec['diameter_mm']:g} x {spec['height_mm']:g} mm"
    if spec.get("charge_map") is not None:
        kw["charge_map"] = tuple((float(lo), float(hi), None if c is None else float(c)) for lo, hi, c in spec["charge_map"])
    return Cell(
        name=spec["name"],
        form_factor=form,
        chemistry=f"{spec['chemistry']} / graphite",
        capacity_Ah=cap,
        V_nominal=float(spec["V_nominal"]),
        height=_milli(spec["height_mm"]),
        mass=_milli(spec["mass_g"]),
        R0_25C=r0,
        R0_range=(r0, rmax),
        cp=spec["cp_J_kgK"] or cp_jr,
        k_radial=spec["k_radial_W_mK"] or k_jr,
        k_axial=spec["k_axial_W_mK"] or k_ax,
        dUdT=dudt if entropic else _zero,
        max_charge_C=None if spec["max_charge_A"] is None else spec["max_charge_A"] / cap,
        max_discharge_C=None if spec["max_discharge_A"] is None else spec["max_discharge_A"] / cap,
        T_max_charge_C=spec["T_max_charge_C"],
        T_max_discharge_C=spec["T_max_discharge_C"],
        T_min_charge_C=spec["T_min_charge_C"],
        T_min_discharge_C=spec["T_min_discharge_C"],
        sources=(spec["source"] or "user datasheet",),
        model_label="user-defined, lumped DCIR",
        user_defined=True,
        **kw,
    )


def read_cell_file(path: str | Path) -> dict:
    """The raw definition in a .yaml/.yml/.json cell file."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise CellError(f"{path}: not valid JSON: {e}") from None
    import yaml

    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise CellError(f"{path}: not valid YAML: {e}") from None


def load_cell(path: str | Path) -> Cell:
    """A user-defined cell from a file (warnings are ignored; ``validate_cell`` returns them)."""
    spec, _ = validate_cell(read_cell_file(path))
    return cell_from_spec(spec, Path(path).parent)


def from_datasheet(**values) -> Cell:
    """A user-defined cell from keyword arguments, e.g. ``from_datasheet(name=..., format="21700", ...)``."""
    spec, _ = validate_cell(values)
    return cell_from_spec(spec)


def cell_summary(spec: dict) -> dict:
    """What PackTherm derives from a validated definition (``packtherm cells my_cell.yaml`` as data)."""
    c = cell_from_spec(spec)
    wh = c.capacity_Ah * c.V_nominal
    return {
        "name": c.name,
        "model": c.model_label,
        **(
            {"shape": "flat", "thickness_mm": c.thickness * 1e3, "width_mm": c.width * 1e3, "tab_share": c.tab_share}
            if c.is_flat
            else {"shape": "cylinder", "diameter_mm": c.diameter * 1e3}
        ),
        "height_mm": c.height * 1e3,
        "energy_Wh": wh,
        "energy_density_Wh_L": wh / (c.volume * 1e3),
        "specific_energy_Wh_kg": wh / c.mass,
        "density_g_cm3": c.density / 1e3,
        "DCIR_worst_case_mOhm": c.R0_range[1] * 1e3,
        "resistance_rise_at_0C": math.exp(c.Ea_R / 8.314462618 * (1 / 273.15 - 1 / 298.15)),
        # v0.6.11: the slow losses a DC resistance misses, by chemistry (cells.LUMPED_SLOW)
        "slow_resistance_share": c.slow_share,
        "slow_time_constant_s": c.slow_tau_s,
        "cp_J_kgK": c.cp,
        "k_radial_W_mK": c.k_radial,
        "k_axial_W_mK": c.k_axial,
        "entropic_heat": spec["entropic"] and spec["chemistry"] in ENTROPIC,
        "max_charge_C": c.max_charge_C,
        "max_discharge_C": c.max_discharge_C,
        "charge_map": c.charge_bands,  # v0.8.0: the datasheet's, or one band from its charging temperatures
    }
