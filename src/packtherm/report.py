"""Static trade-off chart for a design study (matplotlib, PNG/SVG).

Panel A: every design on mass overhead vs auxiliary energy. Feasible designs
are filled, infeasible ones hollow; chilled-liquid designs are squares. The
trade-off front is drawn through the feasible non-dominated designs and the
picks are labelled.
Panel B: peak cell temperature for every cooling option x PCM choice, so
each point in panel A can be traced to its design.

Colours follow the dataviz reference palette: categorical slots 1-3 for the
three cooling kinds (validated all-pairs), a one-hue blue ramp for temperature.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import numpy as np

from .design import StudyResult

SURFACE = "#fcfcfb"
TEXT = "#0b0b0b"
TEXT_2 = "#52514e"
GRID = "#e1e0d9"
KIND_COLOR = {"natural": "#2a78d6", "air": "#eb6834", "liquid": "#1baf7a"}
BLUE_RAMP = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
PICK_LABEL = {"lightest": "Lightest", "lowest_energy": "Lowest energy", "balanced": "Balanced"}


def _design_name(row) -> str:
    return f"{row.cooling}, {row.pcm}"


def plot_tradeoff(result: StudyResult, path: str | Path | None = None):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.lines import Line2D
    from matplotlib.patches import Rectangle

    t = result.table
    s = result.study
    plt.rcParams.update(
        {
            "font.size": 10,
            "axes.edgecolor": GRID,
            "axes.labelcolor": TEXT_2,
            "xtick.color": TEXT_2,
            "ytick.color": TEXT_2,
            "axes.titlecolor": TEXT,
        }
    )
    rows = list(dict.fromkeys(t.cooling))
    cols = list(dict.fromkeys(t.pcm))
    grid_w = max(6.5, 0.9 * len(cols) + 1.5)
    height = max(6.4, 0.34 * len(rows) + 2.6) + 1.5  # room for the legend and pick key
    fig, (ax, hx) = plt.subplots(1, 2, figsize=(8.0 + grid_w, height), gridspec_kw={"width_ratios": [8.0, grid_w]})
    fig.patch.set_facecolor(SURFACE)
    for a in (ax, hx):
        a.set_facecolor(SURFACE)

    # ---- Panel A: trade-off scatter -------------------------------------
    ax.grid(True, color=GRID, linewidth=1)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    chilled = t.chilled.to_numpy() if "chilled" in t else np.zeros(len(t), dtype=bool)
    for kind, color in KIND_COLOR.items():
        for is_chilled, marker in ((False, "o"), (True, "s")):
            sub = t[(t.cooling_kind == kind).to_numpy() & (chilled == is_chilled)]
            ok, bad = sub[sub.feasible], sub[~sub.feasible]
            kw = {"s": 55, "marker": marker, "zorder": 3}
            ax.scatter(ok.mass_overhead_pct, ok.aux_energy_pct, color=color, edgecolors=SURFACE, linewidths=2, **kw)
            ax.scatter(
                bad.mass_overhead_pct, bad.aux_energy_pct, facecolors=SURFACE, edgecolors=color, linewidths=1.4, **kw
            )
    front = result.front.sort_values("mass_overhead_pct")
    if len(front) > 1:
        # Staircase: everything above-right of it is dominated.
        xs, ys = [], []
        for _, r in front.iterrows():
            if xs:
                xs.append(r.mass_overhead_pct)
                ys.append(ys[-1])
            xs.append(r.mass_overhead_pct)
            ys.append(r.aux_energy_pct)
        ax.plot(xs, ys, color=TEXT_2, linewidth=2, zorder=2)
    # Label each distinct pick once.
    ax.set_xlabel(result.mass_axis_label)
    ax.set_ylabel("Fan, pump and chiller energy, % of energy moved by the cell")
    pos = t.aux_energy_pct[t.aux_energy_pct > 0]
    if len(pos) and t.aux_energy_pct.max() > 20 * max(pos.min(), 1e-4):
        lin = 10.0 ** np.floor(np.log10(max(pos.min(), 1e-4)))
        ax.set_yscale("symlog", linthresh=lin)
        ax.set_ylabel(ax.get_ylabel() + f" (log above {lin:g})")
    labelled: dict[int, list[str]] = {}
    for key, row in result.picks.items():
        labelled.setdefault(row.name, []).append(PICK_LABEL[key])
    key = []
    for n, (i, names) in enumerate(labelled.items(), start=1):
        r = t.loc[i]
        ax.scatter(
            [r.mass_overhead_pct], [r.aux_energy_pct], s=240, facecolors="none", edgecolors=TEXT, linewidths=2, zorder=4
        )
        # A numbered badge beside each pick, with the names in a key under the plot:
        # free text labels collide when picks sit close together.
        ax.annotate(
            str(n),
            (r.mass_overhead_pct, r.aux_energy_pct),
            xytext=(-13, 13),
            textcoords="offset points",
            ha="center",
            va="center",
            fontsize=9,
            fontweight="bold",
            color=TEXT,
            bbox={"boxstyle": "round,pad=0.25", "facecolor": SURFACE, "edgecolor": TEXT, "linewidth": 1},
            zorder=6,
        )
        key.append(f"{n}  {' / '.join(names)}: {_design_name(r)}, {r.T_peak_C:.1f} °C peak")
    ax.set_title("A  Trade-off: lower-left is better", loc="left", fontweight="bold")
    names = result.kind_names
    handles = [
        Line2D([], [], marker="o", linestyle="", markersize=8, color=c, label=names.get(k, k))
        for k, c in KIND_COLOR.items()
        if (t.cooling_kind == k).any()
    ]
    if chilled.any():
        handles.append(
            Line2D([], [], marker="s", linestyle="", markersize=8, color=KIND_COLOR["liquid"], label="liquid + chiller")
        )
    handles += [
        Line2D([], [], marker="o", linestyle="", markersize=8, color=TEXT_2, label="meets limits"),
        Line2D(
            [],
            [],
            marker="o",
            linestyle="",
            markersize=8,
            markerfacecolor=SURFACE,
            markeredgecolor=TEXT_2,
            label="fails limits",
        ),
        Line2D([], [], color=TEXT_2, linewidth=2, label="trade-off front"),
    ]
    ax.legend(
        handles=handles,
        loc="upper left",
        bbox_to_anchor=(0.0, -0.11),
        ncol=4,
        frameon=False,
        fontsize=8.5,
        labelcolor=TEXT,
        handletextpad=0.3,
        columnspacing=1.2,
    )
    if key:
        ax.text(
            0.0,
            -0.25,
            "Picks\n" + "\n".join(key),
            transform=ax.transAxes,
            va="top",
            fontsize=9,
            color=TEXT,
            linespacing=1.5,
        )

    # ---- Panel B: peak temperature grid ----------------------------------
    grid = t.pivot(index="cooling", columns="pcm", values="T_peak_C").loc[rows, cols]
    feas = t.pivot(index="cooling", columns="pcm", values="feasible").loc[rows, cols]
    reason = t.pivot(index="cooling", columns="pcm", values="fail_reason").loc[rows, cols]
    cmap = LinearSegmentedColormap.from_list("blue", BLUE_RAMP)
    vmin = min(s.requirements.T_env_C, float(np.nanmin(grid.values)))
    vmax = max(float(np.nanmax(grid.values)), t.T_limit_C.iloc[0] + 1)
    hx.imshow(grid.values.astype(float), cmap=cmap, vmin=vmin, vmax=vmax, aspect="auto")
    # 2px surface gaps between cells.
    hx.set_xticks(np.arange(-0.5, len(cols)), minor=True)
    hx.set_yticks(np.arange(-0.5, len(rows)), minor=True)
    hx.grid(which="minor", color=SURFACE, linewidth=2)
    hx.tick_params(which="minor", length=0)
    for sp in hx.spines.values():
        sp.set_visible(False)
    compact = len(rows) > 9
    for yi in range(len(rows)):
        for xi in range(len(cols)):
            val = grid.iat[yi, xi]
            if not np.isfinite(val):
                hx.add_patch(Rectangle((xi - 0.5, yi - 0.5), 1, 1, color=SURFACE, zorder=2))
                hx.text(xi, yi, "n/a", ha="center", va="center", fontsize=7.5, color=TEXT_2, zorder=3)
                continue
            ink = "#ffffff" if (val - vmin) / (vmax - vmin) > 0.45 else TEXT
            if feas.iat[yi, xi]:
                hx.text(xi, yi, f"{val:.1f}", ha="center", va="center", fontsize=8 if compact else 9, color=ink)
            elif compact:
                hx.text(xi, yi, f"{val:.1f} ✕ {reason.iat[yi, xi]}", ha="center", va="center", fontsize=6.5, color=ink)
            else:
                hx.text(xi, yi - 0.12, f"{val:.1f} ✕", ha="center", va="center", fontsize=9, color=ink)
                hx.text(xi, yi + 0.2, reason.iat[yi, xi], ha="center", va="center", fontsize=7, color=ink)
    for i in labelled:
        r = t.loc[i]
        yi, xi = rows.index(r.cooling), cols.index(r.pcm)
        hx.add_patch(Rectangle((xi - 0.47, yi - 0.47), 0.94, 0.94, fill=False, edgecolor=TEXT, linewidth=2))
    hx.set_xticks(range(len(cols)), cols, rotation=35, ha="right")
    hx.set_yticks(range(len(rows)), rows)
    hx.set_xlabel(
        f"{result.filler_axis_label}\n✕ fails: hot = peak over limit · uneven = in-cell ΔT over limit\n"
        "slow = not ready in time"
        + (" · spread = inlet-to-outlet over limit" if "spread" in "".join(t.fail_reason) else "")
    )
    hx.set_title("B  Peak cell temperature, °C", loc="left", fontweight="bold")

    fig.suptitle(
        f"{s.cell.name}: {s.duty.name}, {s.requirements.T_env_C:g} °C ambient",
        x=0.01,
        ha="left",
        fontsize=13,
        fontweight="bold",
        color=TEXT,
    )
    note = (
        f"Limits: peak ≤ {t.T_limit_C.iloc[0]:g} °C, in-cell ΔT ≤ {s.requirements.dT_cell_max_C:g} °C, "
        f"{result._recovery_text()}. {result.footnote()}"
    )
    note = textwrap.fill(note, width=int(fig.get_figwidth() * 15))
    fig.text(0.01, 0.008, note, fontsize=8.5, color=TEXT_2, va="bottom")
    fig.tight_layout(rect=(0, 0.02 + 0.022 * note.count("\n") + 0.02, 1, 0.96))
    if path is not None:
        fig.savefig(path, dpi=140, facecolor=SURFACE)
    return fig


# v0.9.1: inside the picks. One row per pick: its run over time (temperatures above, the current below, and the
# PCM melted where there is PCM) and the temperature across its cell at the hottest moment.
SERIES = ("#2a78d6", "#eb6834", "#1baf7a")
WARM_RAMP = ["#fdf0e8", "#f9cfb6", "#f3a47e", "#eb6834", "#c24e1f", "#8f3612", "#5c2008"]


def _none_to_nan(xs) -> np.ndarray:
    return np.array([np.nan if x is None else x for x in xs], float)


def plot_pick_traces(result, path: str | Path | None = None):
    """The picks' runs over time and their temperature fields at the peak; None when no pick kept a trace."""
    traces = getattr(result, "traces", None) or {}
    # One row per design: a design that is two picks shows once, with both names.
    names: dict[str, list[str]] = {}
    keys = []
    for k in result.picks:
        if k not in traces:
            continue
        d = result.picks[k]["design"]
        if d not in names:
            keys.append(k)
            names[d] = []
        names[d].append(PICK_LABEL.get(k, k))
    if not keys:
        return None
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    cmap = LinearSegmentedColormap.from_list("warm", WARM_RAMP)
    T_limit = float(result.table.T_limit_C.iloc[0])
    T_amb = float(result.study.requirements.T_env_C)
    fig = plt.figure(figsize=(11, 3.6 * len(keys)), facecolor=SURFACE)
    outer = fig.add_gridspec(len(keys), 2, width_ratios=[1.7, 1], hspace=0.55, wspace=0.25)
    for n, key in enumerate(keys):
        tr, row = traces[key], result.picks[key]
        s = tr["series"]
        t = _none_to_nan(s["t_min"])
        has_pcm = "pcm_melted" in s
        left = outer[n, 0].subgridspec(
            3 if has_pcm else 2, 1, height_ratios=[3, 1, 1][: 3 if has_pcm else 2], hspace=0.12
        )
        ax = fig.add_subplot(left[0])
        ax.plot(t, _none_to_nan(s["T_hot_C"]), color=SERIES[0], lw=1.8, label="hottest point")
        ax.plot(t, _none_to_nan(s["T_cool_C"]), color=SERIES[0], lw=1.2, ls="--", label="coolest point")
        if "T_inlet_hot_C" in s:
            ax.plot(t, _none_to_nan(s["T_inlet_hot_C"]), color=SERIES[1], lw=1.4, label="coolant-inlet cell, hottest")
        if "T_coolant_C" in s:
            air = row.get("cooling_kind") == "air"
            ax.plot(
                t,
                _none_to_nan(s["T_coolant_C"]),
                color=SERIES[2],
                lw=1.2,
                label="air at the cell" if air else "coolant",
            )
        ax.axhline(T_limit, color=TEXT, lw=0.9, ls=(0, (5, 3)))
        ax.text(t[-1], T_limit, f" limit {T_limit:g} °C", va="center", ha="left", fontsize=7.5, color=TEXT)
        ax.axhline(T_amb, color="#52514e", lw=0.8, ls=":")
        ax.text(t[-1], T_amb, f" ambient {T_amb:g} °C", va="center", ha="left", fontsize=7.5, color="#52514e")
        if tr.get("field"):
            ax.axvline(tr["field"]["t_min"], color=GRID, lw=1.2)
        ax.set_title(
            f"{' and '.join(names[row['design']])}: {row['design']} (peak {row['T_peak_C']:.1f} °C)",
            loc="left", fontsize=9.5, color=TEXT,
        )  # fmt: skip
        ax.set_ylabel("°C", fontsize=8)
        ax.legend(frameon=False, fontsize=7, ncol=2, loc="upper left")
        ax.tick_params(labelbottom=False)
        axc = fig.add_subplot(left[1], sharex=ax)
        axc.plot(t, _none_to_nan(s["C_rate"]), color=TEXT, lw=1.1, drawstyle="steps-post")
        axc.axhline(0, color=GRID, lw=0.8)
        axc.set_ylabel("C-rate", fontsize=8)
        axes = [ax, axc]
        if has_pcm:
            axc.tick_params(labelbottom=False)
            axp = fig.add_subplot(left[2], sharex=ax)
            axp.fill_between(t, 0, 100 * _none_to_nan(s["pcm_melted"]), color=SERIES[1], alpha=0.35, lw=0)
            axp.set_ylim(0, 100)
            axp.set_ylabel("PCM\nmelted %", fontsize=8)
            axes.append(axp)
        axes[-1].set_xlabel("Time (min)", fontsize=8)
        for a in axes:
            a.set_facecolor(SURFACE)
            a.grid(color=GRID, lw=0.6)
            a.spines[["top", "right"]].set_visible(False)
            a.tick_params(labelsize=7.5)

        axf = fig.add_subplot(outer[n, 1])
        f = tr.get("field")
        if f:
            x = _none_to_nan(f["x_mm"])
            T = np.array([_none_to_nan(r) for r in f["T_C"]])
            across = "Across the thickness from the middle (mm)" if f["across"] == "thickness" else "Radius (mm)"
            if f["axis"] is None:
                axf.plot(x, T[0], color=SERIES[1], lw=1.8)
                cell = np.array([g == "cell" for g in f["region"]])
                if cell.any() and not cell.all():
                    axf.axvspan(x[cell].max(), x.max(), color=GRID, alpha=0.6, lw=0)
                    axf.text(x.max(), np.nanmin(T[0]), "filler ", ha="right", va="bottom", fontsize=7, color="#52514e")
                axf.set_ylabel("°C", fontsize=8)
                axf.set_xlabel(across, fontsize=8)
            else:
                y = _none_to_nan(f["y"])
                m = axf.pcolormesh(x, y, T, cmap=cmap, shading="nearest")
                cb = fig.colorbar(m, ax=axf, pad=0.02)
                cb.set_label("°C", fontsize=8)
                cb.ax.tick_params(labelsize=7)
                axf.set_xlabel(across, fontsize=8)
                axf.set_ylabel(
                    "Height above the cooled base (mm)" if f["axis"] == "height_mm" else "Angle from the ribbon (°)",
                    fontsize=8,
                )
                edge = [i for i, g in enumerate(f["region"]) if g == "cell"]
                if edge and edge[-1] < len(x) - 1:
                    axf.axvline(0.5 * (x[edge[-1]] + x[edge[-1] + 1]), color=TEXT, lw=0.8)
            axf.set_title(f"Across the cell at its hottest ({f['t_min']:.0f} min)", loc="left", fontsize=9, color=TEXT)
            axf.tick_params(labelsize=7.5)
            for sp_ in axf.spines.values():
                sp_.set_color(GRID)
        else:
            axf.axis("off")
    if path is not None:
        fig.savefig(path, dpi=110, bbox_inches="tight", facecolor=SURFACE)
        plt.close(fig)
    return fig
