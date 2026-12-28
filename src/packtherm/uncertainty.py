"""How sure the picks are (v0.13.0): a study's designs under many draws of its uncertain inputs.

A grid study judges every design at one set of inputs and re-checks its front at worst-case
resistance. Here the inputs the model is least sure of all move together, each across its range
(Latin hypercube: every input's range is covered evenly), and every design meets the same draws, so
two designs differ by the design and not by luck. That gives, for each design:

- the share of draws in which it passes every limit;
- the spread of its peak temperature, running energy and cost;
- how often it would be the study's lightest, lowest-energy, balanced or cheapest pick.

A design counts as a contender for a pick only if it passes in at least ``min_pass_pct`` of the
draws: a design that is cheapest whenever it works, but often doesn't, is not a pick. Contenders
that fail a draw are out of that draw.

The ranges are judgements, not measured distributions, so a share is "of the draws", not a
probability that a real pack passes.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from .cost import PRICE_KEYS, with_overrides
from .design import _map, pareto_mask
from .module_design import ModuleStudy, evaluate_module_design
from .sensitivity import design_from_row, perturbed

# name: (label, unit, default range, kind): "add" shifts, "scale" multiplies (drawn evenly in log),
# "share" goes from the first value to the second.
INPUTS: dict[str, tuple[str, str, tuple[float, float], str]] = {
    "ambient": ("Ambient temperature", "K", (-3.0, 3.0), "add"),
    "resistance": ("Cell resistance (nominal to worst case)", "share", (0.0, 1.0), "share"),
    "cell_heat_capacity": ("Cell heat capacity", "x", (0.9, 1.1), "scale"),
    "cell_conductivity": ("Cell thermal conductivity", "x", (0.7, 1.3), "scale"),
    "entropic_heat": ("Reversible heat (dU/dT)", "x", (0.5, 1.5), "scale"),
    "tim_conductivity": ("Interface (TIM) conductivity", "x", (0.5, 1.5), "scale"),
    # v0.14.1: tube-bank correlations are good to about 25 %; a flow simulation at the cans' spacing gives up to
    # 34 % more (docs/VALIDATION.md). Was 0.5 to 1.3, on an air test that had been compared wrongly.
    "air_heat_transfer": ("Air heat transfer", "x", (0.75, 1.35), "scale"),
    "coolant_heat_transfer": ("Coolant heat transfer", "x", (0.7, 1.3), "scale"),
    "flow": ("Air or coolant flow", "x", (0.8, 1.2), "scale"),
    "roll_end": ("Roll-end resistance (cold plate)", "x", (0.7, 1.5), "scale"),
    "fan_power": ("Fan power at a given flow", "x", (0.5, 2.0), "scale"),
    "pump_power": ("Pump power at a given flow", "x", (0.5, 2.0), "scale"),
    "electricity": ("Electricity price", "share", (0.0, 1.0), "share"),
    "part_prices": ("Prices of parts (each drawn on its own)", "share", (0.0, 1.0), "share"),
    # v0.14.3: from the study's own joint (0: a full bond) to the average of the one measured module, about 70 with
    # the bond line and coolant film taken off (docs/VALIDATION.md, v0.14.2). Drawn evenly between.
    "ribbon_joint": ("Extra resistance in the ribbon's joint", "cm2K/W", (0.0, 70.0), "add"),
}
PRICE_INPUTS = ("electricity", "part_prices")
PICKS = {
    "lightest": "Lightest",
    "lowest_energy": "Lowest energy",
    "balanced": "Balanced",
    "cheapest": "Cheapest to own",
}
RESULTS = {
    "T_peak_C": "Peak temperature (degC)",
    "aux_energy_pct": "Running energy (% of energy moved)",
    "lifetime_cost_gbp": "Cost over the life (GBP per pack)",
}


@dataclass(frozen=True)
class UncertaintySettings:
    samples: int = 60
    seed: int = 1
    mode: str = "fast"
    min_pass_pct: float = 90.0
    inputs: tuple[str, ...] | None = None  # None: all of them
    ranges: dict = field(default_factory=dict)  # name -> (low, high), replacing the default


def latin_hypercube(n: int, names: list[str], seed: int) -> pd.DataFrame:
    """n draws in 0..1 for each name, one in each of n equal slices of its range, in random order."""
    rng = np.random.default_rng(seed)
    return pd.DataFrame({k: (rng.permutation(n) + rng.random(n)) / n for k in names})


def draw(settings: UncertaintySettings) -> pd.DataFrame:
    """The draws, in each input's own units; part prices as one 0..1 column per price."""
    names = list(settings.inputs or INPUTS)
    parts = [f"price_{k}" for k in PRICE_KEYS if k != "electricity_kWh"] if "part_prices" in names else []
    # The joint last, so that adding it left the other inputs' draws as they were.
    order = [n for n in names if n not in ("part_prices", "ribbon_joint")] + parts
    order += [n for n in names if n == "ribbon_joint"]
    u = latin_hypercube(settings.samples, order, settings.seed)
    for col in u:
        name = "part_prices" if col.startswith("price_") else col
        lo, hi = settings.ranges.get(name, INPUTS[name][2])
        if INPUTS[name][3] == "scale":
            u[col] = lo * (hi / lo) ** u[col]
        else:
            u[col] = lo + (hi - lo) * u[col]
    return u


def drawn_study(study: ModuleStudy, design, x: dict[str, float]) -> tuple:
    """The study, design and resistance for one draw."""
    air, liquid = study.air, study.coolant
    st = replace(
        study,
        air=replace(
            air,
            h_scale=air.h_scale * x.get("air_heat_transfer", 1.0),
            fan_efficiency=air.fan_efficiency / x.get("fan_power", 1.0),
        ),
        coolant=replace(
            liquid,
            h_scale=liquid.h_scale * x.get("coolant_heat_transfer", 1.0),
            pump_efficiency=liquid.pump_efficiency / x.get("pump_power", 1.0),
        ),
        roll_end_scale=study.roll_end_scale * x.get("roll_end", 1.0),
        ribbon_R_contact=study.ribbon_R_contact + 1e-4 * x.get("ribbon_joint", 0.0),
    )
    prices = {}
    for k in PRICE_KEYS:
        u = x.get("electricity") if k == "electricity_kWh" else x.get(f"price_{k}")
        if u is not None:
            lo, hi = getattr(study.prices, k)
            prices[k] = lo + (hi - lo) * u
    if prices:
        st = replace(st, prices=with_overrides(study.prices, prices))
    shared = ("ambient", "resistance", "cell_heat_capacity", "cell_conductivity", "entropic_heat")
    return perturbed(st, design, {k: x[k] for k in (*shared, "tim_conductivity", "flow") if k in x})


KEEP = ("feasible", "fail_reason", "T_peak_C", "dT_cell_C", "aux_energy_pct", "mass_overhead_pct", "T_margin_C")


def _eval(args) -> dict:
    study, design, x = args
    st, d, R0 = drawn_study(study, design, x)
    # The inlet cell only matters for a spread limit, as in the study's worst-case re-check.
    r = evaluate_module_design(st, d, R0=R0, inlet=study.cell_to_cell_max_K is not None)
    return {k: r[k] for k in (*KEEP, "lifetime_cost_gbp", "running_kWh") if k in r}


def picks_of(rows: pd.DataFrame) -> dict[str, int]:
    """The picks among one draw's passing contenders, by the study's own rules, and the cheapest."""
    if rows.empty:
        return {}
    front = rows[pareto_mask(rows.mass_overhead_pct.to_numpy(float), rows.aux_energy_pct.to_numpy(float))]
    m, e = front.mass_overhead_pct, front.aux_energy_pct

    def norm(v):
        return (v - v.min()) / (v.max() - v.min()) if v.max() > v.min() else v * 0.0

    dist = np.hypot(norm(m), norm(e)).round(9)
    ranked = front.assign(_d=dist).sort_values(["_d", "T_margin_C"], ascending=[True, False])
    out = {
        "lightest": int(front.sort_values(["mass_overhead_pct", "aux_energy_pct"]).design_id.iloc[0]),
        "lowest_energy": int(front.sort_values(["aux_energy_pct", "mass_overhead_pct"]).design_id.iloc[0]),
        "balanced": int(ranked.design_id.iloc[0]),
    }
    if "lifetime_cost_gbp" in rows and rows.lifetime_cost_gbp.notna().any():
        out["cheapest"] = int(rows.sort_values("lifetime_cost_gbp").design_id.iloc[0])
    return out


@dataclass
class UncertaintyResult:
    study: ModuleStudy
    settings: UncertaintySettings
    grid: object  # the grid study's result
    draws: pd.DataFrame  # one row per draw: the inputs
    samples: pd.DataFrame  # one row per design and draw: the results
    designs: pd.DataFrame  # one row per design: pass share, spreads, win shares
    grid_picks: dict[str, str]  # pick -> design label, as the grid study chose
    inputs: list[str]
    bounds: list[tuple[float, float]]

    uncertainty = True  # how study.py tells this result from the others

    def summary(self) -> str:
        t = self.designs
        n_in = int(t.contender.sum())
        head = (
            f"{len(t)} designs under {self.settings.samples} draws of {len(self.inputs)} uncertain inputs "
            f"({len(self.samples)} simulations, {self.settings.mode} mode). {n_in} pass in at least "
            f"{self.settings.min_pass_pct:g} % of the draws."
        )
        lines = [head]
        for pick, label in PICKS.items():
            col = f"wins_{pick}_pct"
            if col not in t:
                continue
            chosen = self.grid_picks.get(pick)
            top = t.sort_values(col, ascending=False).iloc[0]
            if chosen is None:
                lines.append(f"{label}: no pick in the study; {top.design} wins {top[col]:.0f} % of the draws")
                continue
            own = t[t.design == chosen].iloc[0]
            text = f"{label}: {chosen} passes {own.pass_pct:.0f} % and wins {own[col]:.0f} %"
            if top.design != chosen and top[col] > 0:
                text += f"; {top.design} wins {top[col]:.0f} %"
            lines.append(text)
        return "\n".join(lines)


def summarise(samples: pd.DataFrame, labels: list[str], settings: UncertaintySettings) -> pd.DataFrame:
    """One row per design from every simulation: pass share, spreads, and how often it wins each pick."""
    n = settings.samples
    rows = []
    for i, label in enumerate(labels):
        s = samples[samples.design_id == i]
        row = {"design": label, "pass_pct": 100.0 * float(s.feasible.mean())}
        fails = s.fail_reason[~s.feasible.astype(bool)]
        row["main_fail"] = fails.mode().iloc[0] if len(fails) else ""
        row["mass_overhead_pct"] = float(s.mass_overhead_pct.median())
        for col in RESULTS:
            if col in s and s[col].notna().all():
                for q, name in ((0.05, "p5"), (0.5, "p50"), (0.95, "p95")):
                    row[f"{col}_{name}"] = float(s[col].quantile(q))
        rows.append(row)
    t = pd.DataFrame(rows)
    t["contender"] = t.pass_pct >= settings.min_pass_pct
    wins = {k: np.zeros(len(labels)) for k in PICKS}
    pool = samples[samples.design_id.isin(np.flatnonzero(t.contender)) & samples.feasible.astype(bool)]
    for _, rows_s in pool.groupby("draw"):
        for pick, i in picks_of(rows_s).items():
            wins[pick][i] += 1
    for pick, w in wins.items():
        if pick != "cheapest" or "lifetime_cost_gbp" in samples:
            t[f"wins_{pick}_pct"] = 100.0 * w / n
    return t


def run_uncertainty(
    study: ModuleStudy, settings: UncertaintySettings | None = None, workers: int | None = None, progress=None
) -> UncertaintyResult:
    """The grid study, then every design that passes it under every draw."""
    from .module_design import run_module_study

    settings = settings or UncertaintySettings()
    grid = run_module_study(
        study,
        workers=workers,
        progress=(lambda stage, done, total: progress(f"grid {stage}", done, total)) if progress else None,
        least_flow=False,
    )
    table = grid.table[grid.table.feasible.astype(bool)].reset_index(drop=True)
    if table.empty:
        raise ValueError("no design passes the study at its own inputs, so there are no picks to test")
    designs = [design_from_row(r) for _, r in table.iterrows()]
    draws = draw(settings)
    s_study = replace(study, mode=settings.mode, dt=None) if settings.mode != study.mode else study
    xs = draws.to_dict("records")
    jobs = [(s_study, d, x) for x in xs for d in designs]
    rows = _map(_eval, jobs, workers, (lambda done, total: progress("uncertainty", done, total)) if progress else None)
    samples = pd.DataFrame(rows)
    samples.insert(0, "draw", np.repeat(np.arange(len(xs)), len(designs)))
    samples.insert(1, "design_id", np.tile(np.arange(len(designs)), len(xs)))
    labels = [str(x) for x in table.design]
    samples.insert(2, "design", np.tile(labels, len(xs)))

    grid_picks = {k: str(p["design"]) for k, p in grid.picks.items()}
    robust = table[table.robust.astype(bool) & table.pareto.astype(bool)]
    if "lifetime_cost_gbp" in table and robust.lifetime_cost_gbp.notna().any():
        grid_picks["cheapest"] = str(robust.sort_values("lifetime_cost_gbp").design.iloc[0])
    names = list(settings.inputs or INPUTS)
    bounds = [tuple(settings.ranges.get(k, INPUTS[k][2])) for k in names]
    return UncertaintyResult(
        study, settings, grid, draws, samples, summarise(samples, labels, settings), grid_picks, names, bounds
    )


def plot(result: UncertaintyResult, path) -> None:
    """How often each contender wins each pick, and the spread of its cost."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = result.designs
    win_cols = [f"wins_{p}_pct" for p in PICKS if f"wins_{p}_pct" in t]
    show = t[(t[win_cols].max(axis=1) > 0) | t.design.isin(result.grid_picks.values())]
    show = show.sort_values("mass_overhead_pct", ascending=False).reset_index(drop=True)
    y = np.arange(len(show))
    fig, axes = plt.subplots(1, len(win_cols) + 1, figsize=(13, 1.6 + 0.42 * len(show)), sharey=True, squeeze=False)
    panels = [("pass_pct", "Passes every limit")] + [(c, PICKS[c[5:-4]]) for c in win_cols]
    for ax, (col, title) in zip(axes[0], panels):
        chosen = result.grid_picks.get(col[5:-4]) if col.startswith("wins_") else None
        colors = ["#2a6f97" if d == chosen or col == "pass_pct" else "#b8c2ca" for d in show.design]
        ax.barh(y, show[col], color=colors, height=0.62)
        for yi, v in zip(y, show[col]):
            ax.text(v + 2, yi, f"{v:.0f}", va="center", fontsize=8, color="#333333")
        ax.set_title(title, fontsize=9, loc="left")
        ax.set_xlim(0, 118)
        ax.set_xticks([0, 50, 100])
        ax.tick_params(axis="both", labelsize=8, length=0)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
    axes[0, 0].set_yticks(y, show.design)
    fig.supxlabel("% of the draws (blue: the study's own pick)", fontsize=8)
    fig.suptitle(
        f"How sure the picks are: {result.settings.samples} draws of {len(result.inputs)} uncertain inputs",
        fontsize=10,
        x=0.01,
        ha="left",
    )
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


__all__ = ["INPUTS", "PICKS", "UncertaintyResult", "UncertaintySettings", "draw", "drawn_study", "run_uncertainty"]
