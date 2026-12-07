"""Cell profiles (v0.9.0): how a cell behaves, worked out by running PackTherm's own model of it.

One profile per cell, library, fitted or your own from a datasheet, with:

- its open-circuit voltage against state of charge (circuit cells; a lumped cell has no voltage);
- its resistance against temperature, as the heat sees it: 10 s and 10 min into a 1C discharge
  from half charge (q_irr / I^2), with the datasheet's values marked for your own cells;
- the heat it makes by C-rate and temperature, discharging (80 to 30 %) and charging (30 to 80 %),
  each the mean over the half window at a constant cell temperature;
- its reversible heat against state of charge (dU/dT);
- its charge map, as bands;
- its thermal figures: what it stores per kelvin, how its middle sits above its surface per watt and
  how quickly that settles, and the two together at 1C and 25 degC.

Everything here comes from the same model the studies run, so a profile shows the model, good and bad:
where a fitted cell is used beyond its tests, the profile says so. ``profile_html`` draws the same
data as one self-contained page (``packtherm profile CELL``); the site draws it as charts.
"""

from __future__ import annotations

import math
from typing import Any

from .cells import Cell
from .ecm import internal_rise, internal_rise_flat

KELVIN = 273.15
R_TEMPS_C = tuple(range(-20, 51, 5))  # the resistance curve
HEAT_TEMPS_C = (-10, 0, 10, 25, 40)  # the heat maps
C_GRID = (0.2, 0.5, 1.0, 2.0, 3.0)
SOC_HI, SOC_LO = 0.8, 0.3  # the half window the heat maps run over
OCV_TEMPS_C = (0, 25, 45)
PROFILE_VERSION = 1


def _rates(max_C: float | None) -> list[float]:
    """The C-rates to map: the grid up to the datasheet's most, and that most if it falls between."""
    if max_C is None:
        return list(C_GRID)
    out = [c for c in C_GRID if c <= max_C + 1e-9]
    if max_C < C_GRID[-1] and (not out or max_C > out[-1] + 1e-9):
        out.append(round(max_C, 3))
    return out


def _run(cell: Cell, current: float, soc0: float, T_C: float, seconds: float, dt: float):
    """Drive the cell's electrical model at a constant current and a constant cell temperature."""
    from .electrothermal import ElectroThermalLoad

    load = ElectroThermalLoad(cell, lambda t: current, soc0=soc0, soc_limits=(0.0, 1.0), entropic=False)
    T = T_C + KELVIN
    t = 0.0
    n = max(1, math.ceil(seconds / dt - 1e-9))
    h = seconds / n
    for _ in range(n):
        load.power(t, h, T)
        t += h
    return load.log


def _resistance(cell: Cell) -> dict:
    """The resistance the heat sees, 10 s and 10 min into a 1C discharge from half charge [mOhm]."""
    I = cell.current(1.0)
    r10, r600 = [], []
    for T_C in R_TEMPS_C:
        a = _run(cell, I, 0.5, T_C, 10.0, 1.0)
        b = _run(cell, I, 0.5, T_C, 600.0, 10.0)
        ok_a = a["current_A"][-1] > 0.5 * I
        ok_b = b["current_A"][-1] > 0.5 * I
        r10.append(round(a["Q_irr_W"][-1] / a["current_A"][-1] ** 2 * 1e3, 4) if ok_a else None)
        r600.append(round(b["Q_irr_W"][-1] / b["current_A"][-1] ** 2 * 1e3, 4) if ok_b else None)
    return {
        "T_C": list(R_TEMPS_C),
        "R_10s_mOhm": r10,
        "R_10min_mOhm": r600,
        "R_25C_lumped_mOhm": round(cell.R0_25C * 1e3, 4),
        "R_range_mOhm": [round(x * 1e3, 4) for x in cell.R0_range],
    }


def _heat_map(cell: Cell, direction: str) -> dict:
    """Mean irreversible heat [W] over the half window at each C-rate and constant temperature."""
    charge = direction == "charge"
    rates = _rates(cell.max_charge_C if charge else cell.max_discharge_C)
    W, share, allowed = [], [], []
    for T_C in HEAT_TEMPS_C:
        row_W, row_share, row_ok = [], [], []
        for c in rates:
            I = cell.current(c) * (-1 if charge else 1)
            seconds = 3600.0 * (SOC_HI - SOC_LO) / c
            log = _run(cell, I, SOC_LO if charge else SOC_HI, T_C, seconds, min(10.0, seconds / 120))
            moved = abs(sum(log["current_A"])) / len(log["current_A"]) / abs(I)  # share of the current that flowed
            q = sum(log["Q_irr_W"]) / len(log["Q_irr_W"])
            row_W.append(round(q, 4))
            row_share.append(round(moved, 3))
            if charge:
                lim = cell.charge_limit_A(T_C)
                row_ok.append(lim is None or lim >= abs(I) * (1 - 1e-9))
        W.append(row_W)
        share.append(row_share)
        if charge:
            allowed.append(row_ok)
    out = {"C": rates, "W": W, "current_share": share}
    if charge:
        out["map_allows"] = allowed
    return out


def _ocv(cell: Cell) -> dict | None:
    ecm = cell.ecm
    if ecm is None:
        return None
    soc = [round(i / 50, 2) for i in range(51)]
    temps = OCV_TEMPS_C
    if cell.validity:  # within what it was tested at: beyond, a fitted curve is only the nearest one held
        lo, hi = cell.validity["temperature_C"]
        a, b = max(temps[0], 5 * math.ceil(lo / 5)), min(temps[-1], 5 * math.floor(hi / 5))
        temps = tuple(dict.fromkeys(t for t in (a, 25, b) if a <= t <= b)) or (25,)
    curves = []
    for T_C in temps:
        T = T_C + KELVIN
        half = 0.5 * ecm.hyst_V(T)
        curves.append(
            {"T_C": T_C, "V": [round(ecm.ocv(s, T) + half, 5) for s in soc], "hysteresis_V": round(2 * half, 5)}
        )
    by_T = len({tuple(c["V"]) for c in curves}) > 1
    mid = [c for c in curves if c["T_C"] == 25] or curves[:1]
    return {"soc": soc, "curves": curves if by_T else mid, "by_temperature": by_T}


def _entropic(cell: Cell) -> dict | None:
    soc = [round(i / 50, 2) for i in range(51)]
    dudt = [cell.dUdT(s) for s in soc]
    if not any(dudt):
        return None
    I = cell.current(1.0)
    return {
        "soc": soc,
        "dUdT_mV_K": [round(x * 1e3, 5) for x in dudt],
        # On a 1C discharge at 25 degC: -I T dU/dT (W), the sign the cell gets (+ heats).
        "rev_W_1C_discharge_25C": [round(-I * (25 + KELVIN) * x, 4) for x in dudt],
    }


def _thermal(cell: Cell, heat_1C_25C: float | None) -> dict:
    if cell.is_flat:
        rise, settle = internal_rise_flat(cell.thickness, cell.width, cell.height, cell.mass, cell.cp, cell.k_radial)
    else:
        rise, settle = internal_rise(cell.diameter, cell.height, cell.mass, cell.cp, cell.k_radial)
    return {
        "cp_J_kgK": round(cell.cp, 1),
        "heat_capacity_J_K": round(cell.cp * cell.mass, 2),
        "density_kg_m3": round(cell.density, 1),
        "k_across_W_mK": round(cell.k_radial, 4),
        "k_along_W_mK": round(cell.k_axial, 4),
        "rise_K_per_W": round(rise, 5),
        "settle_s": round(settle, 1),
        "heat_1C_25C_W": None if heat_1C_25C is None else round(heat_1C_25C, 4),
        "rise_1C_25C_K": None if heat_1C_25C is None else round(rise * heat_1C_25C, 4),
    }


def _identity(cell: Cell, key: str | None) -> dict:
    wh = cell.capacity_Ah * cell.V_nominal
    sizes = (
        {"thickness_mm": cell.thickness * 1e3, "width_mm": cell.width * 1e3}
        if cell.is_flat
        else {"diameter_mm": cell.diameter * 1e3}
    ) | {"height_mm": cell.height * 1e3}
    return {
        "key": key,
        "name": cell.name,
        "model": cell.model_label,
        "chemistry": cell.chemistry,
        "form_factor": cell.form_factor,
        "shape": "flat" if cell.is_flat else "cylinder",
        **{k: round(v, 3) for k, v in sizes.items()},
        "capacity_Ah": round(cell.capacity_Ah, 4),
        "V_nominal": cell.V_nominal,
        "energy_Wh": round(wh, 3),
        "mass_g": round(cell.mass * 1e3, 2),
        "specific_energy_Wh_kg": round(wh / cell.mass, 1),
        "energy_density_Wh_L": round(wh / (cell.volume * 1e3), 1),
        "max_charge_C": None if cell.max_charge_C is None else round(cell.max_charge_C, 3),
        "max_discharge_C": None if cell.max_discharge_C is None else round(cell.max_discharge_C, 3),
        "T_charge_C": [cell.T_min_charge_C, cell.T_max_charge_C],
        "T_discharge_C": [cell.T_min_discharge_C, cell.T_max_discharge_C],
        "tab_share": cell.tab_share,
        "user_defined": cell.user_defined,
        "validity": cell.validity,
        "sources": list(cell.sources),
    }


def _datasheet_marks(spec: dict | None) -> list[dict]:
    """Your own cell's datasheet resistances, to mark on the resistance curve."""
    if not spec or "DCIR_mOhm" not in spec:
        return []
    out = [{"T_C": 25.0, "mOhm": float(spec["DCIR_mOhm"]), "what": "DC resistance (datasheet)"}]
    if spec.get("DCIR_max_mOhm"):
        out.append({"T_C": 25.0, "mOhm": float(spec["DCIR_max_mOhm"]), "what": "most (datasheet)"})
    if spec.get("DCIR_cold_mOhm") is not None:
        T = float(spec.get("T_cold_C", 0.0) if spec.get("T_cold_C") is not None else 0.0)
        out.append({"T_C": T, "mOhm": float(spec["DCIR_cold_mOhm"]), "what": f"at {T:g} °C (datasheet)"})
    return out


def _span(r) -> str:
    lo, hi = (float(f"{x:.2g}") for x in r)
    return f"{lo:g}C" if lo == hi else f"{lo:g}–{hi:g}C"


def _notes(cell: Cell, p: dict) -> list[str]:
    notes = []
    if cell.ecm is None:
        notes.append(
            "A lumped model: a resistance that rises in the cold, with a slow branch for the losses a 10 s "
            "resistance misses. It has no voltage, so no voltage limits: in the cold it keeps the current a "
            "circuit model or a real cell would cut."
        )
    v = cell.validity
    if v:
        lo, hi = v["temperature_C"]
        notes.append(
            f"Fitted from tests between {lo:.0f} and {hi:.0f} °C, at {_span(v['discharge_C'])} discharging and "
            f"{_span(v['charge_C'])} charging. Values beyond that are the model carried on (marked)."
        )
    for direction in ("discharge", "charge"):
        m = p["heat"][direction]
        short = [(T, c) for T, row in zip(HEAT_TEMPS_C, m["current_share"]) for c, s in zip(m["C"], row) if s < 0.98]
        if short:
            T, c = short[0]
            notes.append(
                f"Some {direction} runs stopped at a voltage limit before the half window was through (first: "
                f"{c:g}C at {T} °C): their heat is the mean over what ran, with the share of the current that "
                "flowed alongside."
            )
    if p["resistance"]["datasheet"]:
        notes.append(
            "The datasheet's resistances are marked on the curve. The 10 s curve should pass just above them: it "
            "adds the first 10 s of the slow losses."
        )
    return notes


def _extrapolated(cell: Cell, T_C: float, c_rate: float | None = None, direction: str = "discharge") -> bool:
    v = cell.validity
    if not v:
        return False
    lo, hi = v["temperature_C"]
    if not lo - 2.5 <= T_C <= hi + 2.5:
        return True
    if c_rate is None:
        return False
    clo, chi = v["discharge_C" if direction == "discharge" else "charge_C"]
    return not clo * 0.8 <= c_rate <= chi * 1.25


def cell_profile(cell: Cell, key: str | None = None, spec: dict | None = None) -> dict[str, Any]:
    """The profile of ``cell`` as plain data (JSON-safe). ``spec``: your own cell's validated definition,
    for the datasheet values to mark."""
    from . import __version__

    p: dict[str, Any] = {"packtherm_profile": PROFILE_VERSION, "packtherm": __version__}
    p["cell"] = _identity(cell, key)
    p["ocv"] = _ocv(cell)
    p["resistance"] = _resistance(cell) | {"datasheet": _datasheet_marks(spec)}
    p["resistance"]["extrapolated"] = [_extrapolated(cell, T) for T in R_TEMPS_C]
    p["heat"] = {
        "T_C": list(HEAT_TEMPS_C),
        "soc_window": [SOC_LO, SOC_HI],
        "discharge": _heat_map(cell, "discharge"),
        "charge": _heat_map(cell, "charge"),
    }
    for d in ("discharge", "charge"):
        m = p["heat"][d]
        m["extrapolated"] = [[_extrapolated(cell, T, c, d) for c in m["C"]] for T in HEAT_TEMPS_C]
    p["entropic"] = _entropic(cell)
    bands = cell.charge_bands
    p["charge_map"] = (
        None
        if bands is None
        else [
            {
                "T_low_C": None if math.isinf(lo) else lo,
                "T_high_C": None if math.isinf(hi) else hi,
                "max_C": c,
            }
            for lo, hi, c in bands
        ]
    )
    dis = p["heat"]["discharge"]
    q1 = None
    if 1.0 in dis["C"]:
        q1 = dis["W"][HEAT_TEMPS_C.index(25)][dis["C"].index(1.0)]
    p["thermal"] = _thermal(cell, q1)
    p["notes"] = _notes(cell, p)
    return p


# ---------------------------------------------------------------------------------------------------------------
# The page (``packtherm profile CELL``): the fit report's style, charts as PNGs inside it, so it stands alone.


def _figs(p: dict) -> dict[str, str]:
    import matplotlib
    import matplotlib.ticker

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    from .fitting.report import FIT, GRID, OTHER, SURFACE, TEXT, TEXT_2, _axes, _png

    out: dict[str, str] = {}
    if p["ocv"]:
        fig, ax = plt.subplots(figsize=(6.2, 3.2), facecolor=SURFACE)
        o = p["ocv"]
        shades = [OTHER, FIT, TEXT] if len(o["curves"]) == 3 else [FIT]
        for c, col in zip(o["curves"], shades):
            ax.plot(o["soc"], c["V"], color=col, lw=1.6, label=f"{c['T_C']} °C")
        ax.set_xlabel("State of charge", fontsize=8.5)
        ax.set_ylabel("Open-circuit voltage (V)", fontsize=8.5)
        if len(o["curves"]) > 1:
            ax.legend(frameon=False, fontsize=7.5)
        _axes(ax)
        fig.tight_layout()
        out["ocv"] = _png(fig)

    r = p["resistance"]
    fig, ax = plt.subplots(figsize=(6.2, 3.4), facecolor=SURFACE)
    for k, col, lab in (("R_10s_mOhm", FIT, "10 s into 1C"), ("R_10min_mOhm", OTHER, "10 min into 1C")):
        xs = [T for T, v in zip(r["T_C"], r[k]) if v is not None]
        ys = [v for v in r[k] if v is not None]
        ax.plot(xs, ys, color=col, lw=1.8, label=lab, marker="o", ms=3)
        ex = [(T, v) for T, v, e in zip(r["T_C"], r[k], r["extrapolated"]) if e and v is not None]
        if ex:
            ax.plot(*zip(*ex), ls="none", marker="o", ms=6, mfc=SURFACE, mec=col, mew=1.2)
    for m in r["datasheet"]:
        ax.plot([m["T_C"]], [m["mOhm"]], marker="D", ms=6, color=TEXT, ls="none")
        ax.annotate(m["what"], (m["T_C"], m["mOhm"]), xytext=(6, 4), textcoords="offset points", fontsize=7, color=TEXT)
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda y, _: f"{y:g}"))
    ax.yaxis.set_minor_formatter(
        matplotlib.ticker.FuncFormatter(
            lambda y, _: f"{y:g}" if y > 0 and round(y / 10 ** math.floor(math.log10(y)), 6) in (2.0, 5.0) else ""
        )
    )
    ax.set_xlabel("Cell temperature (°C)", fontsize=8.5)
    ax.set_ylabel("Resistance the heat sees (mΩ)", fontsize=8.5)
    ax.legend(frameon=False, fontsize=7.5)
    _axes(ax)
    fig.tight_layout()
    out["resistance"] = _png(fig)

    h = p["heat"]
    cmap = LinearSegmentedColormap.from_list("pt", ["#f4f7fc", "#a9c7ef", FIT, "#0f3f7a"])
    fig, axs = plt.subplots(1, 2, figsize=(9.4, 3.3), facecolor=SURFACE)
    import numpy as np

    vmax = max(max(max(row) for row in h[d]["W"]) for d in ("discharge", "charge")) or 1.0
    for ax, d in zip(axs, ("discharge", "charge")):
        m = h[d]
        W = np.array(m["W"], float)
        ax.imshow(
            W, cmap=cmap, aspect="auto", origin="lower", norm=matplotlib.colors.LogNorm(vmin=vmax / 300, vmax=vmax)
        )
        for i, T in enumerate(h["T_C"]):
            for j, _c in enumerate(m["C"]):
                w = W[i, j]
                dark = w > vmax / 6
                txt = _w(w)
                if m["current_share"][i][j] < 0.98:
                    txt += "*"
                if m["extrapolated"][i][j]:
                    txt += "†"
                if d == "charge" and not m["map_allows"][i][j]:
                    ax.add_patch(plt.Rectangle((j - 0.5, i - 0.5), 1, 1, fill=False, hatch="///", ec=TEXT_2, lw=0))
                ax.text(j, i, txt, ha="center", va="center", fontsize=7.5, color="white" if dark else TEXT)
        ax.set_xticks(range(len(m["C"])), [f"{c:g}C" for c in m["C"]], fontsize=8)
        ax.set_yticks(range(len(h["T_C"])), [f"{T} °C" for T in h["T_C"]], fontsize=8)
        ax.set_title(f"{d.capitalize()}, W per cell", fontsize=9, loc="left", color=TEXT_2)
        for s in ax.spines.values():
            s.set_color(GRID)
        ax.tick_params(colors=TEXT_2, length=0)
    fig.tight_layout()
    out["heat"] = _png(fig)

    if p["entropic"]:
        e = p["entropic"]
        fig, ax = plt.subplots(figsize=(6.2, 3.0), facecolor=SURFACE)
        ax.axhline(0, color=GRID, lw=1)
        ax.plot(e["soc"], e["dUdT_mV_K"], color=FIT, lw=1.8)
        ax.set_xlabel("State of charge", fontsize=8.5)
        ax.set_ylabel("dU/dT (mV/K)", fontsize=8.5)
        sec = ax.secondary_yaxis(
            "right",
            functions=(
                lambda y: -p["cell"]["capacity_Ah"] * 298.15 * y * 1e-3,
                lambda w: -w / (p["cell"]["capacity_Ah"] * 298.15) * 1e3,
            ),
        )
        sec.set_ylabel("Heat at 1C discharge, 25 °C (W)", fontsize=8, color=TEXT_2)
        sec.tick_params(colors=TEXT_2, labelsize=8)
        _axes(ax)
        fig.tight_layout()
        out["entropic"] = _png(fig)

    if p["charge_map"]:
        fig, ax = plt.subplots(figsize=(6.2, 1.9), facecolor=SURFACE)
        bands = p["charge_map"]
        lo_all = min([b["T_low_C"] for b in bands if b["T_low_C"] is not None] + [-20]) - 10
        hi_all = max([b["T_high_C"] for b in bands if b["T_high_C"] is not None] + [60]) + 10
        top = max([b["max_C"] for b in bands if b["max_C"] is not None] + [1.0])
        for b in bands:
            lo = lo_all if b["T_low_C"] is None else b["T_low_C"]
            hi = hi_all if b["T_high_C"] is None else b["T_high_C"]
            c = b["max_C"]
            ax.bar(
                (lo + hi) / 2,
                top * 1.1 if c is None else c,
                width=hi - lo,
                color=FIT,
                alpha=0.35 if c is None else 0.8,
                ec=SURFACE,
                lw=2,
            )
            ax.text(
                (lo + hi) / 2,
                (top * 1.1 if c is None else c),
                "any" if c is None else f"{c:g}C",
                ha="center",
                va="bottom",
                fontsize=7.5,
                color=TEXT,
            )
        ax.set_xlim(lo_all, hi_all)
        ax.set_ylim(0, top * 1.4)
        ax.set_xlabel("Cell temperature (°C)", fontsize=8.5)
        ax.set_ylabel("Most charge (C)", fontsize=8.5)
        _axes(ax)
        fig.tight_layout()
        out["charge_map"] = _png(fig)
    return out


def _w(w: float) -> str:
    """A heat in W for a map cell: two figures, whole watts from 10 W."""
    if w == 0:
        return "0"
    return f"{w:.0f}" if w >= 9.95 else f"{w:.2g}"


def _fmt(x, nd=3) -> str:
    return "–" if x is None else f"{x:.{nd}g}"


def profile_html(p: dict) -> str:
    """One self-contained page for a profile from :func:`cell_profile`."""
    import html

    from .fitting.report import CSS

    e = html.escape
    c, t = p["cell"], p["thermal"]
    figs = _figs(p)
    size = (
        f"{c['thickness_mm']:g} × {c['width_mm']:g} × {c['height_mm']:g} mm (thickness × width × height)"
        if c["shape"] == "flat"
        else f"{c['diameter_mm']:g} × {c['height_mm']:g} mm"
    )
    kpis = [
        (f"{c['energy_Wh']:.3g} Wh", f"{c['capacity_Ah']:g} Ah at {c['V_nominal']:g} V"),
        (f"{c['specific_energy_Wh_kg']:.0f} Wh/kg", f"{c['mass_g']:g} g"),
        (f"{c['energy_density_Wh_L']:.0f} Wh/L", size),
    ]
    if t["heat_1C_25C_W"] is not None:
        kpis.append((f"{t['heat_1C_25C_W']:.3g} W", "at 1C discharge, 25 °C (mean over 80 to 30 %)"))
    parts = [
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width, initial-scale=1'>",
        f"<title>PackTherm cell profile: {e(c['name'])}</title><style>{CSS}</style></head><body>",
        f"<h1>{e(c['name'])}</h1>",
        (
            f"<p class='sub'>{e(c['chemistry'])}, {e(c['form_factor'])}. Model: {e(c['model'])}. "
            f"Cell profile from PackTherm {e(p['packtherm'])}, worked out by running the same model the studies use.</p>"
        ),
        "<div class='kpi'>" + "".join(f"<div><b>{e(a)}</b>{e(b)}</div>" for a, b in kpis) + "</div>",
    ]
    if p["notes"]:
        parts.append("<ul>" + "".join(f"<li>{e(n)}</li>" for n in p["notes"]) + "</ul>")
    if "ocv" in figs:
        parts += [
            "<h2>Open-circuit voltage</h2>",
            (
                "<p>The voltage at rest, midway between the charge and discharge branches where the cell has "
                "hysteresis.</p>"
            ),
            figs["ocv"],
        ]
    r = p["resistance"]
    parts += [
        "<h2>Resistance against temperature</h2>",
        (
            "<p>The resistance the heat sees (heat over current squared) 10 s and 10 minutes into a 1C discharge from "
            "half charge, at a held cell temperature. The 10 s value is close to a datasheet's DC resistance; by 10 "
            "minutes the slower losses have built up, and those set most of a drive's heat. Hollow points: beyond the "
            f"temperatures the cell was fitted on. Missing points: the voltage limit stopped the current. Studies' "
            f"worst-case re-check takes {_fmt(r['R_range_mOhm'][1])} mΩ at 25 °C against {_fmt(r['R_25C_lumped_mOhm'])}.</p>"
        ),
        figs["resistance"],
        "<h2>Heat by C-rate and temperature</h2>",
        (
            f"<p>The mean heat the cell makes, over half its window ({p['heat']['soc_window'][1]:.0%} to "
            f"{p['heat']['soc_window'][0]:.0%} discharging, the other way charging), at a held cell temperature: the "
            "irreversible heat only (the reversible heat is below). * the voltage limit cut the current before the "
            "half window was through: the mean of what ran. † beyond the cell's fitted range. Hatched: the charge map "
            "does not allow that charge at that temperature (a study holds it back).</p>"
        ),
        figs["heat"],
    ]
    if "entropic" in figs:
        parts += [
            "<h2>Reversible heat</h2>",
            (
                "<p>The entropic coefficient dU/dT: on discharge the cell takes −I T dU/dT of heat (warming where dU/dT is "
                "negative), the opposite on charge. Right axis: what that is on a 1C discharge at 25 °C.</p>"
            ),
            figs["entropic"],
        ]
    if "charge_map" in figs:
        parts += [
            "<h2>Charge map</h2>",
            (
                "<p>The most charge current allowed at each cell temperature; outside every band, none. Studies follow "
                "it as a battery management system would.</p>"
            ),
            figs["charge_map"],
        ]
    rows = [
        ("Heat capacity", f"{t['heat_capacity_J_K']:.4g} J/K ({t['cp_J_kgK']:.4g} J/kg K)"),
        ("Density", f"{t['density_kg_m3']:.4g} kg/m³"),
        ("Conductivity across the layers", f"{t['k_across_W_mK']:.3g} W/m K"),
        ("Conductivity along the layers", f"{t['k_along_W_mK']:.3g} W/m K"),
        (
            "Middle above surface, per watt",
            f"{t['rise_K_per_W']:.3g} K/W, settling in {t['settle_s'] / 60:.3g} min"
            + (" (cooled on both large faces)" if c["shape"] == "flat" else " (cooled on its side)"),
        ),
    ]
    if t["rise_1C_25C_K"] is not None:
        rows.append(("At 1C, 25 °C", f"{t['rise_1C_25C_K']:.3g} K once settled"))
    lim = [
        ("Most charge", f"{_fmt(c['max_charge_C'])}C"),
        ("Most discharge", f"{_fmt(c['max_discharge_C'])}C"),
        ("Charging between", " and ".join(_fmt(x) + " °C" for x in c["T_charge_C"])),
        ("Discharging between", " and ".join(_fmt(x) + " °C" for x in c["T_discharge_C"])),
    ]
    tab = lambda rs: (
        "<table>" + "".join(f"<tr><th>{e(a)}</th><td class='n'>{e(b)}</td></tr>" for a, b in rs) + "</table>"
    )
    parts += ["<h2>Thermal figures</h2>", tab(rows), "<h2>Datasheet limits</h2>", tab(lim)]
    parts += [
        "<h2>Sources</h2>",
        "<ul>" + "".join(f"<li>{e(s)}</li>" for s in c["sources"]) + "</ul>",
        "</body></html>",
    ]
    return "\n".join(parts)


def write_profile(path, p: dict) -> None:
    from pathlib import Path

    Path(path).write_text(profile_html(p), encoding="utf-8")


def profile_of(name: str) -> dict[str, Any]:
    """The profile of a library cell (its key) or of a cell file (.yaml, .yml or .json)."""
    from pathlib import Path

    from .cells import get_cell

    if Path(name).suffix.lower() in (".yaml", ".yml", ".json"):
        from .user_cells import cell_from_spec, read_cell_file, validate_cell

        spec, _ = validate_cell(read_cell_file(name))
        return cell_profile(cell_from_spec(spec, Path(name).parent), None, spec)
    return cell_profile(get_cell(name), name.upper())
