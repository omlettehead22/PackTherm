"""Module-level design advisor: cooling topology, flow, chiller, filler and gap.

This is the v0.4.1 successor of the single-cell advisor in :mod:`packtherm.design`.
Each design is a :class:`packtherm.module.Module`, scored on the hottest of four
cells: interior and edge (on the module wall), at the coolant inlet and outlet.
The cell-to-cell spread along the channel is known and can be limited.

Design variables
----------------
* topology: ``none`` (sealed module, no cooling), ``air`` (forced air between
  the cans), ``bottom`` (cold plate under the cells), ``ribbon`` (serpentine
  tube along the cans); for flat cells (v0.7.1) ``fins`` (aluminium plates in
  the gaps between them, on a cold plate) instead of ``ribbon``
* flow per cell (air or coolant): sets h, the coolant temperature rise along
  the channel and the fan/pump power, all from :mod:`packtherm.module`
* coolant inlet: ambient (radiator) or a chiller set-point below ambient
* filler between the cans: none, a PCM grade or a PCM/expanded-graphite
  composite (``-EG``)
* gap between cans (a side ribbon widens it to fit the tube and its bonds)

Cells simulated per design: the interior cell at the coolant outlet (scored,
with recovery), the interior inlet cell, and edge cells on the module wall at
both ends (``edge_cells``). Feasibility uses the hottest of them; the
cell-to-cell spread is hottest minus coolest.

Costs, per cell:

* **mass overhead**: filler + cooling hardware built up from geometry
  (:mod:`packtherm.hardware`) as % of cell mass
* **auxiliary energy**: fan or pump electricity computed from flow and
  pressure drop, plus chiller electricity (heat taken by sub-ambient coolant /
  COP), until the cell is ready again, as % of the energy the cell moves

Feasibility: peak and in-cell spread of the hottest of those cells within the
requirements (plate and ribbon designs from their 2D fields), recovery in time
(interior outlet cell), and optionally the cell-to-cell spread within a limit. The front,
worst-case-resistance re-check and picks are shared with the single-cell
advisor (:func:`packtherm.design.select_front`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Any, ClassVar

import numpy as np
import pandas as pd

from .cells import Cell, with_R0
from .cost import Prices, mid, pack_cost, running_cost
from .design import (
    DutyCycle,
    Requirements,
    StudyResult,
    _map,
    ready_again,
    select_front,
)
from .electrothermal import (
    CHARGE_LEFT_MAX,
    LOW_T_SLACK_K,
    MIN_DELIVERED,
    charge_map_notes,
    charge_map_summary,
    check_fitted_range,
    check_limits,
    delivered_share,
    shortfall_warning,
)
from .hardware import PackHardware, hardware_mass_per_cell, heater_kind
from .materials import get_pcm, melt_midpoint_C
from .module import (
    RESOLUTIONS,
    AirFlow,
    BottomPlate,
    Chiller,
    Cold,
    Coolant,
    FinPlates,
    Interface,
    Layout,
    Module,
    PlateGeometry,
    Resolution,
    RibbonGeometry,
    SideRibbon,
    Wall,
    module_mass_per_cell_kg,
    simulate_module,
)
from .params import KELVIN, Params

TOPOLOGIES = ("none", "air", "bottom", "ribbon", "fins")
KIND = {"none": "natural", "air": "air", "bottom": "liquid", "ribbon": "liquid", "fins": "liquid"}
CAN_ONLY, FLAT_ONLY = {"ribbon"}, {"fins"}  # v0.7.1


@dataclass(frozen=True)
class ModuleDesign:
    """One point of the sweep."""

    topology: str
    flow_g_s: float = 0.0  # per cell; air or coolant
    inlet_C: float | None = None  # coolant inlet; None = ambient
    filler: str | None = None
    gap_mm: float = 2.0
    heater_kW: float = 0.0  # v0.11.1: per pack; in the coolant (liquid) or film on the cells (air, sealed)

    @property
    def chilled(self) -> bool:
        return self.inlet_C is not None

    def cooling_label(self, show_gap: bool = False) -> str:
        """Row label: cooling, plus the gap when it varies (rows keep fillers aligned)."""
        if self.topology == "none":
            s = "sealed (no cooling)"
        else:
            s = f"{self.topology} {self.flow_g_s:g} g/s"
            s += f", chiller {self.inlet_C:g} °C" if self.chilled else ""
        s += f", {self.heater_kW:g} kW heater" if self.heater_kW > 0 else ""
        return s + (f", {self.gap_mm:g} mm gap" if show_gap else "")

    def filler_label(self) -> str:
        return self.filler or "no filler"


@dataclass(frozen=True)
class ModuleStudy:
    cell: Cell
    duty: DutyCycle
    requirements: Requirements = field(default_factory=Requirements)
    topologies: tuple[str, ...] | None = None  # None: every layout the cell's shape takes (v0.7.1)
    air_flows_g_s: tuple[float, ...] = (0.15, 0.3, 0.6)
    coolant_flows_g_s: tuple[float, ...] = (0.02, 0.05)
    # Chiller set-points; only those below ambient are used. Empty = no chiller.
    chiller_inlets_C: tuple[float, ...] = (15.0,)
    fillers: tuple[str | None, ...] = (None, "RT31", "RT42", "RT31-EG")
    gaps_mm: tuple[float, ...] = (2.0,)
    packing: str = "hex"
    coolant: Coolant = field(default_factory=Coolant)  # flow and inlet are swept
    air: AirFlow = field(default_factory=AirFlow)  # flow is swept
    tim: Interface = field(default_factory=Interface)
    contact_fraction: float = 0.25
    ribbon_R_contact: float = 0.0  # m^2 K/W (SideRibbon.R_contact, v0.14.2)
    # Hottest-to-coolest cell peak difference; None = report only.
    cell_to_cell_max_K: float | None = None
    # Also simulate cells on the module wall (edge cells) at both ends of the
    # channel; the hottest and coolest cells then include them.
    edge_cells: bool = True
    wall: Wall = field(default_factory=Wall)
    plate: PlateGeometry = field(default_factory=PlateGeometry)
    ribbon: RibbonGeometry = field(default_factory=RibbonGeometry)
    pack: PackHardware = field(default_factory=PackHardware)
    chiller: Chiller = field(default_factory=Chiller)
    # "event": the chiller runs while the duty runs, then the loop returns to the
    # radiator for recovery. "always": the chiller keeps running through the rest.
    chiller_runs: str = "event"
    resistance_margin: float = 0.2
    # v0.6.13: battery life (packtherm.life): capacity left after life_years of this duty once a
    # day, parked at life_park_C (None: the study's ambient) in between. 0 years: not estimated.
    life_years: float = 8.0
    life_park_C: float | None = None
    capacity_min_pct: float | None = None  # a design keeping less fails ("ages"); None: report only
    prices: Prices = field(default_factory=Prices)  # v0.11.0: cost per pack (packtherm.cost)
    # v0.11.1: the cold. A study colder than heat_to_C keeps its heat (packtherm.module.Cold) and tries each design
    # with each heater power (kW per pack; 0: none). Heaters run while the cell is below heat_to_C, during the
    # duty; cool_from_C opens the radiator valve and starts the fans. A warmer study ignores heaters.
    heaters_kW: tuple[float, ...] = (0.0,)
    heat_to_C: float = 10.0
    cool_from_C: float = 30.0
    heater_max_C: float = 40.0
    mode: str = "normal"  # numerical resolution: "normal" or "fast" (RESOLUTIONS)
    dt: float | None = None  # thermal step [s]; None = the mode's
    roll_end_scale: float = 1.0  # v0.13.0: multiplies a cold plate's roll-end resistance (packtherm.uncertainty)
    fins: FinPlates = field(default_factory=FinPlates)  # v0.7.1: its fin_mm and k_fin (coolant, plate set per design)
    remarks: tuple[str, ...] = ()  # v0.7.1: notes the study file's reading adds to the results

    def __post_init__(self) -> None:
        if self.mode not in RESOLUTIONS:
            raise ValueError(f"Unknown mode {self.mode!r}; choose from {', '.join(RESOLUTIONS)}")
        other = CAN_ONLY if self.cell.is_flat else FLAT_ONLY
        if self.topologies is None:
            object.__setattr__(self, "topologies", tuple(t for t in TOPOLOGIES if t not in other))
        wrong = other & set(self.topologies)
        if wrong:
            kind = "flat (pouch or prismatic)" if self.cell.is_flat else "cylindrical"
            raise ValueError(f"{', '.join(sorted(wrong))}: not for a {kind} cell such as {self.cell.name}")

    def fin_gap_mm(self) -> float:
        return replace(self.fins, tim=self.tim).min_gap_mm

    @property
    def resolution(self) -> Resolution:
        return RESOLUTIONS[self.mode]

    @property
    def time_step(self) -> float:
        return self.resolution.dt if self.dt is None else self.dt

    @property
    def R0_worst(self) -> float:
        return max(self.cell.R0_range[1], self.cell.R0_25C) * (1.0 + self.resistance_margin)

    @property
    def is_cold(self) -> bool:
        """A cold study (v0.11.1): ambient below the warm-to temperature."""
        return self.requirements.T_env_C < self.heat_to_C

    def cold_for(self, d: ModuleDesign, cell: Cell | None = None) -> Cold | None:
        """The cold settings of one design's runs (v0.11.1); None in a warm study."""
        if not self.is_cold:
            return None
        cell = cell or self.cell
        n = self.pack.cells(cell)
        module = self.module(d)
        return Cold(
            heater_W=d.heater_kW * 1e3 / n,
            heater_kind=heater_kind(module),
            heat_to_C=self.heat_to_C,
            until_s=self.duty.event_duration(),
            cool_from_C=self.cool_from_C,
            heater_max_C=self.heater_max_C,
            loop_coolant_kg=self.pack.loop_coolant_kg / n,
        )

    def designs(self) -> list[ModuleDesign]:
        base = self._designs()
        heaters = tuple(dict.fromkeys(self.heaters_kW)) if self.is_cold else (0.0,)
        if heaters == (0.0,):
            return base
        return [replace(d, heater_kW=float(h)) for d in base for h in heaters]

    def _designs(self) -> list[ModuleDesign]:
        out: list[ModuleDesign] = []
        inlets = [None] + [c for c in self.chiller_inlets_C if c < self.requirements.T_env_C]
        ribbon_gap = SideRibbon(tim=self.tim, tube=self.ribbon).min_gap_mm
        for gap in self.gaps_mm:
            for topo in self.topologies:
                if topo == "none":
                    out += [ModuleDesign("none", 0.0, None, f, gap) for f in self.fillers]
                elif topo == "air":
                    # Air needs open gaps: no filler.
                    out += [ModuleDesign("air", q, None, None, gap) for q in self.air_flows_g_s]
                elif topo == "fins":
                    # The plates fill the gaps: no filler; the gap widens to fit a plate and its bonds.
                    g = max(gap, self.fin_gap_mm())
                    out += [ModuleDesign("fins", q, t, None, g) for q in self.coolant_flows_g_s for t in inlets]
                elif topo in ("bottom", "ribbon"):
                    # The ribbon needs room between the cans: widen the gap to fit it.
                    g = max(gap, ribbon_gap) if topo == "ribbon" else gap
                    out += [
                        ModuleDesign(topo, q, t, f, g)
                        for q in self.coolant_flows_g_s
                        for t in inlets
                        for f in self.fillers
                    ]
                else:
                    raise ValueError(f"Unknown topology {topo!r}; choose from {TOPOLOGIES}")
        # Gaps below the ribbon's minimum all widen to it: keep one of each design.
        return list(dict.fromkeys(out))

    def module(self, d: ModuleDesign) -> Module:
        gap = d.gap_mm
        if d.topology == "ribbon":
            gap = max(gap, SideRibbon(tim=self.tim, tube=self.ribbon).min_gap_mm)
        elif d.topology == "fins":
            gap = max(gap, self.fin_gap_mm())
        layout = Layout(self.packing, gap)
        if d.topology == "none":
            cooling = None
        elif d.topology == "air":
            cooling = replace(self.air, flow_g_s_per_cell=d.flow_g_s)
        else:
            until = self.duty.event_duration() if (d.chilled and self.chiller_runs == "event") else None
            coolant = replace(self.coolant, flow_g_s_per_cell=d.flow_g_s, inlet_C=d.inlet_C, chiller_until_s=until)
            if d.topology == "bottom":
                cooling = BottomPlate(coolant=coolant, tim=self.tim, plate=self.plate)
                if self.roll_end_scale != 1.0:
                    cooling = replace(cooling, R_end=self.roll_end_scale * cooling.end_resistance(self.cell))
            elif d.topology == "fins":
                cooling = replace(self.fins, coolant=coolant, tim=self.tim, plate=self.plate)
            else:
                cooling = SideRibbon(
                    coolant=coolant,
                    tim=self.tim,
                    contact_fraction=self.contact_fraction,
                    tube=self.ribbon,
                    R_contact=self.ribbon_R_contact,
                )
        return Module(layout, d.filler, cooling, self.wall)


def _base(study: ModuleStudy) -> Params:
    base = Params()
    return base.with_(solver=replace(base.solver, dt=study.time_step, store_every=max(1, int(60 / study.time_step))))


def cell_to_cell_spread(hot: list, cold: list) -> float:
    """The largest difference between cells at the same moment (v0.6.15.1).

    At each time, the hottest of the ``hot`` cells' peak temperatures minus the
    coolest of the ``cold`` cells' peaks, over the time all of them were
    simulated. Up to v0.6.15 this was the hottest cell's peak minus the coolest
    cell's peak, which can come at different times: with a chiller, the inlet
    cell's peak is its starting temperature.
    """
    t_end = min(float(x.res.t[-1]) for x in hot + cold)
    t = hot[0].res.t
    t = t[t <= t_end + 1e-9]
    T_hot = np.max([np.interp(t, x.res.t, x.res.T_max) for x in hot], axis=0)
    T_cold = np.min([np.interp(t, x.res.t, x.res.T_max) for x in cold], axis=0)
    return float(np.max(np.abs(T_hot - T_cold)))


TRACE_POINTS = 160  # v0.9.1: a pick's run over time, at most this many moments
EVENT_POINTS = 80  # v0.10.1: and at least this many over the event, for the 3D view's slider
FIELD_FRAMES = 16  # v0.10.1: the field across the outlet cell, at most this many moments over the event
FIELD_FRAME_POINTS = 32  # v0.10.1: and at most this many points across it in each (the peak field keeps them all)


def _r(xs, nd: int = 2) -> list:
    return [None if not np.isfinite(x) else round(float(x), nd) for x in np.asarray(xs, float)]


def module_geometry(study: ModuleStudy, d: ModuleDesign) -> dict:
    """What a design looks like (v0.10), for the 3D view: the cell, how the cells are laid out, and the
    cooling hardware, in mm. PackTherm models one cell's share at four places (interior and edge, at the
    coolant inlet and outlet), not a whole module: the view draws a block of cells to show the layout, and
    takes each cell's temperature from those four (the row's T_peak_interior_C and the like)."""
    cell, module = study.cell, study.module(d)
    lay = module.layout
    shape = (
        {"shape": "flat", "thickness_mm": cell.thickness * 1e3, "width_mm": cell.width * 1e3}
        if cell.is_flat
        else {"shape": "can", "diameter_mm": cell.diameter * 1e3}
    )
    cooling = module.cooling
    hw: dict = {"topology": d.topology}
    if isinstance(cooling, BottomPlate):  # bottom plate and fins (FinPlates is one)
        p = cooling.plate
        hw.update(
            plate_mm=p.base_mm + p.channel_height_mm + p.channel_sheet_mm,
            channel_height_mm=p.channel_height_mm,
            channel_width_mm=p.channel_width_mm,
            channel_coverage=p.channel_coverage,
            bond_mm=cooling.tim.bond_line_mm,
        )
        if isinstance(cooling, FinPlates):
            hw["fin_mm"] = cooling.fin_mm
    elif isinstance(cooling, SideRibbon):
        t = cooling.tube
        hw.update(
            ribbon_mm=t.thickness_mm,
            height_fraction=t.height_fraction,
            rows_per_ribbon=t.rows_per_ribbon,
            bond_mm=cooling.tim.bond_line_mm,
        )
    mm = lambda v: round(float(v), 3)
    shape = {k: mm(v) if isinstance(v, float) else v for k, v in shape.items()}
    hw = {k: mm(v) if isinstance(v, float) else v for k, v in hw.items()}
    return {
        **shape,
        "height_mm": mm(cell.height * 1e3),
        "packing": "stack" if cell.is_flat else lay.packing,
        "gap_mm": mm(lay.gap_mm),
        "pitch_mm": mm(lay.pitch(cell) * 1e3),
        "filler": d.filler,
        "cooling": hw,
        "flows": d.topology != "none",  # inlet and outlet cells differ only with a flow
        "edge_cells": study.edge_cells,
    }


def design_trace(
    study: ModuleStudy, d: ModuleDesign, r, ri=None, re=None, rei=None, event_s: float | None = None
) -> dict:
    """Inside one design (v0.9.1): its outlet cell's run over time, and the temperature across that cell at its
    hottest moment, as plain data. ``r``: the outlet cell's ModuleResult; ``ri``: the inlet cell's, if it differs.

    v0.10.1, for the 3D view's time slider: ``re`` and ``rei``, the edge cells' runs at the outlet and inlet; and the
    field across the outlet cell at up to FIELD_FRAMES moments over the event (``event_s``). Only the interior
    outlet cell is run past the event, so the other three places' series stop there."""
    from .model import CASE, CELL, PCM_REGION

    res, cell = r.res, study.cell
    t = res.t
    n = t.size
    keep = np.r_[np.round(np.linspace(0, n - 1, min(n, TRACE_POINTS))).astype(int), int(np.argmax(r.T_top))]
    if event_s is not None:  # v0.10.1: the event gets moments of its own, for the 3D view's slider
        in_event = np.flatnonzero(t <= float(event_s) + 1e-9)
        if in_event.size:
            pick = np.round(np.linspace(0, in_event.size - 1, min(in_event.size, EVENT_POINTS))).astype(int)
            keep = np.r_[keep, in_event[pick]]
    keep = np.unique(keep)
    a = r.load.arrays()
    current = np.interp(t, a["t"], a["current_A"]) if a["t"].size else np.zeros(n)
    series = {
        "t_min": _r(t[keep] / 60.0, 2),
        "T_hot_C": _r(r.T_top[keep] - KELVIN),
        "T_cool_C": _r(res.T_min[keep] - KELVIN),
        "C_rate": _r(current[keep] / cell.capacity_Ah, 3),
    }

    def over_event(x):  # a run over the event only: nothing after it
        Tx = np.interp(t[keep], x.res.t, x.T_top) - KELVIN
        return _r(np.where(t[keep] <= x.res.t[-1] + 1e-9, Tx, np.nan))

    if ri is not None and ri is not r:
        series["T_inlet_hot_C"] = over_event(ri)
    if re is not None:  # v0.10.1
        series["T_edge_hot_C"] = over_event(re)
        if rei is not None and rei is not re:
            series["T_edge_inlet_hot_C"] = over_event(rei)
    if r.T_coolant is not None:
        series["T_coolant_C"] = _r(r.T_coolant[keep] - KELVIN)
        if ri is not None and ri is not r and ri.T_coolant is not None:  # v0.10.2: the coolant at the inlet cell
            Tc = np.interp(t[keep], ri.res.t, ri.T_coolant) - KELVIN
            series["T_coolant_inlet_C"] = _r(np.where(t[keep] <= ri.res.t[-1] + 1e-9, Tc, np.nan))
    if d.filler and float(res.pcm_fraction.max()) > 0:
        series["pcm_melted"] = _r(res.pcm_fraction[keep], 3)
    field_ = None
    F = res.T_peak_field
    if F is not None:
        cooling = r.module.cooling
        layers = F.shape[1]
        if layers > 1 and isinstance(cooling, SideRibbon):
            axis, y = "angle_deg", (np.arange(layers) + 0.5) * 180.0 / layers
        elif layers > 1:
            axis, y = "height_mm", (np.arange(layers) + 0.5) * cell.height * 1e3 / layers
        else:
            axis, y = None, np.zeros(1)
        names = {CELL: "cell", PCM_REGION: "filler", CASE: "case"}
        field_ = {
            "across": "thickness" if cell.is_flat else "radius",
            "x_mm": _r(res.r * 1e3, 3),  # from the cell's centre (or mid-plane) outwards
            "region": [names.get(int(g), "other") for g in res.region],
            "axis": axis,  # the second direction: height from the cooled base, or angle from the ribbon's centre
            "y": _r(y, 2),
            "T_C": [_r(F[:, j] - KELVIN) for j in range(layers)],  # by layer, then outwards
            "t_min": round(float(res.t_peak_field or 0.0) / 60.0, 2),
            "frames": _field_frames(res, layers, event_s),  # v0.10.1
        }
    return {
        "cell": "interior, at the coolant outlet",
        "event_min": None if event_s is None else round(float(event_s) / 60.0, 2),  # v0.10.1
        "series": series,
        "field": field_,
        "module": module_geometry(study, d),  # v0.10
    }


def _field_frames(res, layers: int, event_s: float | None) -> dict | None:
    """The field across the cell at up to FIELD_FRAMES moments over the event, at 0.1 K and at most
    FIELD_FRAME_POINTS points across (v0.10.1): from the 2D models' snapshots, or the 1D model's stored profiles."""
    if res.field_hist is not None and res.field_t is not None:
        ts, Fs = np.asarray(res.field_t, float), np.asarray(res.field_hist, float)  # moments x radius x layers
    elif res.t_T is not None and res.T is not None and res.T.ndim == 2 and res.T.shape[1] == np.size(res.t_T):
        ts, Fs = np.asarray(res.t_T, float), np.asarray(res.T, float).T[:, :, None]  # moments x radius x 1
    else:
        return None
    if Fs.ndim != 3 or Fs.shape[2] != layers or ts.size == 0:
        return None
    end = float(event_s) if event_s is not None else float(ts[-1])
    idx = np.flatnonzero(ts <= end + 1e-6)
    if idx.size == 0:
        return None
    pick = idx[np.unique(np.round(np.linspace(0, idx.size - 1, min(idx.size, FIELD_FRAMES))).astype(int))]
    nx = Fs.shape[1]
    xs = np.unique(np.round(np.linspace(0, nx - 1, min(nx, FIELD_FRAME_POINTS))).astype(int))
    return {
        "t_min": _r(ts[pick] / 60.0, 2),
        "x_mm": _r(np.asarray(res.r, float)[xs] * 1e3, 3),  # the points kept, from the centre outwards
        "T_C": [[_r(Fs[k, xs, j] - KELVIN, 1) for j in range(layers)] for k in pick],  # by moment, layer, outwards
    }


def evaluate_module_design(
    study: ModuleStudy, d: ModuleDesign, R0: float | None = None, inlet: bool = True, trace: bool = False
) -> dict:
    """Simulate the outlet cell (and the inlet cell if ``inlet``) of one design. ``trace`` (v0.9.1): add its run
    over time and its temperature field at the peak (``design_trace``) as the row's ``trace``."""
    cell = study.cell if R0 is None else with_R0(study.cell, R0)
    duty, req = study.duty, study.requirements
    T_amb = req.T_env_C + KELVIN
    module = study.module(d)
    event = duty.event_duration()
    duration = event + (0.0 if duty.repeat else duty.rest_after_s)
    res_ = study.resolution
    kw = {
        "soc0": duty.soc0,
        "soc_limits": duty.soc_limits,
        "base": _base(study),
        "dr_mm": res_.dr_mm,
        "nz": res_.nz,
        "n_theta": res_.n_theta,
        "electrical_dt": res_.electrical_dt,
        "exact_volumes": res_.exact_volumes,
        "charger": True,  # v0.7.4: the charge map
        "regen": duty.regen,
    }
    cold = study.cold_for(d, cell)
    r = simulate_module(cell, module, duty.profile(cell), duration, req.T_env_C, position="outlet", cold=cold, **kw)
    # v0.11.1: the other cells' heaters follow this one's (one controller switches them all)
    cold_others = replace(cold, schedule=r.cold.schedule) if cold is not None else None
    res = r.res
    a = r.load.arrays()
    dt = np.diff(res.t)
    throughput_Wh = float(np.sum(a["I_abs_A"] * dt)) * cell.V_nominal / 3600.0

    # Recovery: as in the single-cell advisor, on the outlet cell.
    active = np.flatnonzero(a["I_abs_A"] > 0)
    melted_at_restart = pcm_melted_at_restart(a["t"], a["I_abs_A"], res.t, res.pcm_fraction)
    t_stop = float(a["t"][active[-1]] + study.time_step) if active.size else 0.0
    after = res.t >= t_stop - 1e-9
    T_limit = req.T_limit(study.cell, duty.is_charge)
    ready = after & ready_again(r.T_top, T_amb, r.T_peak_C, T_limit) & (res.pcm_fraction < 0.01)
    recovered = bool(ready.any()) and not duty.repeat
    recovery_min = float((res.t[ready][0] - t_stop) / 60.0) if recovered else np.nan
    t_ready = t_stop + recovery_min * 60.0 if recovered else float(res.t[-1])

    radiator_fan_Wh = r.radiator_fan_energy_Wh(until_s=t_ready)
    # v0.11.1: in a cold study the fans run only while the cell is warm
    fan_s = r.cold.fan_time_s(until_s=t_ready) if (cold is not None and isinstance(module.cooling, AirFlow)) else t_ready
    fan_pump_Wh = r.pump_W_per_cell * fan_s / 3600.0 + radiator_fan_Wh
    chiller_Wh = r.chiller_energy_Wh(study.chiller, until_s=t_ready)
    heater_Wh = heater_grid_Wh = 0.0
    warm_min = np.nan
    if cold is not None:
        prof = duty.profile(cell)
        prewarm = duty.prewarm_s

        def plugged(t, prof=prof, prewarm=prewarm):  # warming on the plug: before the duty, or while charging
            return t < prewarm or (not duty.regen and float(prof(t)) < 0.0)

        heater_Wh = r.cold.energy_Wh(until_s=t_ready)
        heater_grid_Wh = r.cold.energy_Wh(until_s=t_ready, mask=plugged)
        T_mean = 0.5 * (res.T_max + res.T_min) - KELVIN
        warm = np.flatnonzero(T_mean >= study.heat_to_C)
        warm_min = float(res.t[warm[0]] / 60.0) if warm.size else np.nan
    # v0.11.3: braking the charge map refused (the friction brakes took it) is energy the design costs the car, as
    # the fans' is: a design that keeps the cells able to take braking is credited for it
    braking_lost_Wh = getattr(r.load, "regen_lost_Ws", 0.0) / 3600.0
    aux_Wh = fan_pump_Wh + chiller_Wh + heater_Wh + braking_lost_Wh

    hw = hardware_mass_per_cell(cell, module, study.pack, chilled=d.chilled, heater_kW=d.heater_kW)
    m_hw = hw["total"]
    m_fill = module_mass_per_cell_kg(cell, module)
    m_over = m_hw + m_fill
    cost = pack_cost(
        cell, hw, m_fill, d.filler, KIND[d.topology], d.chilled, study.pack, study.prices, heater_kW=d.heater_kW
    )
    run_kWh, run_gbp = running_cost(
        aux_Wh, study.pack.cells(cell), float(res.t[-1] - res.t[0]), study.life_years, study.prices
    )
    life_gbp = (cost["total"][0] + run_gbp[0], cost["total"][1] + run_gbp[1])
    pitch_area = module.layout.area_per_cell(cell)
    # v0.14.1: the space of the air's supply and return beside the cells counts too.
    ducts = module.cooling.duct_volume_m3(cell, module.layout) if isinstance(module.cooling, AirFlow) else 0.0
    vol_over_pct = 100.0 * ((pitch_area + ducts / cell.height) / cell.base_area - 1.0)

    T_interior = r.T_peak_C
    dT = r.dT_cell_max
    sim = lambda pos, edge: simulate_module(
        cell, module, duty.profile(cell), event, req.T_env_C, position=pos, edge=edge, cold=cold_others, **kw
    )
    flows = d.topology != "none"  # without a coolant, inlet and outlet cells are the same
    hot, cold_runs = [r], []  # simulations of the hottest and coolest candidate cells
    T_peak_inlet = np.nan
    ri = re = rei = None  # the inlet and edge cells' runs, kept for the trace (v0.10.1)
    if inlet:
        ri = sim("inlet", False) if flows else r
        T_peak_inlet = ri.T_peak_C
        cold_runs.append(ri)
    T_edge_out = T_edge_in = np.nan
    if study.edge_cells:
        re = sim("outlet", True)
        T_edge_out, dT = re.T_peak_C, max(dT, re.dT_cell_max)
        hot.append(re)
        if inlet:
            rei = sim("inlet", True) if flows else re
            T_edge_in = rei.T_peak_C
            cold_runs.append(rei)
    T_peak = float(np.nanmax([T_interior, T_edge_out]))
    c2c = cell_to_cell_spread(hot, cold_runs) if inlet else np.nan
    c2c_lim = study.cell_to_cell_max_K
    c2c_ok = c2c_lim is None or not np.isfinite(c2c) or c2c <= c2c_lim

    if duty.repeat or req.recovery_max_min == math.inf or study.is_cold:
        # v0.11.1: in the cold, a pack that stays warm is the point, so recovery is reported, not required
        rec_ok = True
    elif req.recovery_max_min is None:
        rec_ok = recovered
    else:
        rec_ok = recovered and recovery_min <= req.recovery_max_min
    share = delivered_share(r.load, event)
    life = None
    if study.life_years > 0:
        from .life import capacity_after

        park = req.T_env_C if study.life_park_C is None else study.life_park_C
        T_cell = 0.5 * (res.T_max + res.T_min) - KELVIN  # the cell's mean, roughly
        life = capacity_after(cell, res.t, np.interp(res.t, a["t"], a["soc"]), T_cell, park, years=study.life_years)
    charged = charge_map_summary(cell, r.load)
    # v0.11.1: the coldest any modelled cell got while discharging, against its datasheet's lower limit
    T_low_dis = min(_coldest_discharging(x) for x in {id(x): x for x in [r, *hot, *cold_runs]}.values())
    too_cold = cell.T_min_discharge_C is not None and T_low_dis < cell.T_min_discharge_C - LOW_T_SLACK_K
    cap_min = study.capacity_min_pct
    life_ok = cap_min is None or life is None or life.capacity_pct >= cap_min
    fails = (
        ("hot", T_peak > T_limit),
        ("uneven", dT > req.dT_cell_max_C),
        ("slow", not rec_ok),
        ("spread", not c2c_ok),
        ("short", share < MIN_DELIVERED),
        ("ages", not life_ok),
        ("not charged", charged["charge_left_pct"] > 100.0 * CHARGE_LEFT_MAX),  # v0.7.4
        ("cold", too_cold),  # v0.11.1: discharged below the datasheet's lower limit
    )
    # Current ratings, and the lower temperature limits (v0.6.7); the upper ones are the peak criterion.
    rating = [w for w in check_limits(cell, r.load, res) if "rating" in w or "below the" in w]
    rating += check_fitted_range(cell, r.load, res)
    rating += charge_map_notes(cell, r.load)
    if share < MIN_DELIVERED:
        rating.insert(0, shortfall_warning(share))
    show_gap = len(study.gaps_mm) > 1 or d.gap_mm not in study.gaps_mm
    cooling = d.cooling_label(show_gap)
    filler = d.filler_label()
    coolant_max = float(r.T_coolant.max() - KELVIN) if r.T_coolant is not None else req.T_env_C
    return {
        "design": f"{cooling}, {filler}",
        "cooling": cooling,
        "topology": d.topology,
        "cooling_kind": KIND[d.topology],
        "chilled": d.chilled,
        "flow_g_s_per_cell": d.flow_g_s,
        "inlet_C": d.inlet_C if d.chilled else req.T_env_C,
        "h_W_m2K": module.cooling.h_contact(cell, module.layout, req.T_env_C)
        if isinstance(module.cooling, AirFlow)
        else (
            module.cooling.h_contact(cell, module.layout, module.cooling.coolant.property_T_C(req.T_env_C + KELVIN))
            if module.cooling is not None
            else 0.0
        ),
        "filler": d.filler or "none",
        "pcm": filler,
        "pcm_melt_C": melt_midpoint_C(get_pcm(d.filler)) if d.filler else np.nan,
        "gap_mm": d.gap_mm,
        "R0_mOhm": cell.R0_25C * 1e3,
        "T_peak_C": T_peak,
        "T_peak_interior_C": T_interior,
        "T_peak_inlet_C": T_peak_inlet,
        "T_peak_edge_outlet_C": T_edge_out,
        "T_peak_edge_inlet_C": T_edge_in,
        "hottest_cell": "edge" if np.isfinite(T_edge_out) and T_edge_out > T_interior else "interior",
        "cell_to_cell_K": c2c,
        "cell_to_cell_limit_K": np.inf if c2c_lim is None else c2c_lim,
        "dT_cell_C": dT,
        "coolant_out_max_C": coolant_max,
        "pcm_peak_liquid_fraction": float(res.pcm_fraction.max()),
        "pcm_melted_at_restart": melted_at_restart if d.filler else np.nan,
        "heat_kJ": res.E_generated / 1e3,
        "throughput_Wh": throughput_Wh,
        "pump_mW_per_cell": 1e3 * r.pump_W_per_cell,
        "capacity_after_pct": life.capacity_pct if life else np.nan,
        "life_years": life.years if life else np.nan,
        "life_model": life.note if life else "",
        "fan_pump_Wh": fan_pump_Wh,
        "radiator_fan_Wh": radiator_fan_Wh,
        "chiller_Wh": chiller_Wh,
        "heater_kW": d.heater_kW,  # v0.11.1
        "heater_Wh": heater_Wh,
        "heater_grid_Wh": heater_grid_Wh,
        "heating_kWh": heater_Wh * study.pack.cells(cell) / 1e3,
        "heating_grid_kWh": heater_grid_Wh * study.pack.cells(cell) / 1e3,
        "warm_min": warm_min,
        "T_low_discharging_C": T_low_dis,
        "aux_energy_Wh": aux_Wh,
        "aux_energy_pct": 100.0 * aux_Wh / throughput_Wh if throughput_Wh > 0 else np.nan,
        "mass_filler_g": 1e3 * m_fill,
        "mass_hardware_g": 1e3 * m_hw,
        "mass_hw_aluminium_g": 1e3 * hw["aluminium"],
        "mass_hw_coolant_g": 1e3 * hw["coolant"],
        "mass_hw_interface_g": 1e3 * hw["interface"],
        "mass_hw_pack_share_g": 1e3 * hw["pack_share"],
        "mass_hw_heater_g": 1e3 * hw["heater"],
        "mass_overhead_g": 1e3 * m_over,
        "mass_overhead_pct": 100.0 * m_over / cell.mass,
        "volume_overhead_pct": vol_over_pct,
        "cost_gbp": mid(cost["total"]),
        "cost_low_gbp": cost["total"][0],
        "cost_high_gbp": cost["total"][1],
        **{f"cost_{k}_gbp": mid(v) for k, v in cost.items() if k != "total"},
        "running_years": study.life_years,
        "running_kWh": run_kWh,
        "running_low_gbp": run_gbp[0],
        "running_high_gbp": run_gbp[1],
        "lifetime_cost_gbp": mid(life_gbp),
        "lifetime_cost_low_gbp": life_gbp[0],
        "lifetime_cost_high_gbp": life_gbp[1],
        "recovery_min": recovery_min,
        **charged,
        "regen_lost_kWh": charged["regen_lost_Wh"] * study.pack.cells(cell) / 1e3,  # v0.11.2, for the pack
        "regen_in_kWh": charged["regen_in_Wh"] * study.pack.cells(cell) / 1e3,  # v0.11.3
        "T_limit_C": T_limit,
        "T_margin_C": T_limit - T_peak,
        "feasible": not any(bad for _, bad in fails),
        # hot = peak over limit, uneven = in-cell spread over limit,
        # slow = not ready in time, spread = inlet-to-outlet over limit,
        # short = the cell could not deliver the duty's current (voltage cut-off),
        # cold = discharged below the datasheet's lower limit (v0.11.1)
        "fail_reason": " · ".join(r_ for r_, bad in fails if bad),
        "rating_warning": "; ".join(rating),
        **({"trace": design_trace(study, d, r, ri, re, rei, event_s=event)} if trace else {}),
    }


def _coldest_discharging(run) -> float:
    """The coldest the cell got while discharging [degC] (v0.11.1); inf if it never discharged."""
    a = run.load.arrays()
    on = np.asarray(a["current_A"]) > 0
    if not on.any():
        return math.inf
    T_low = np.interp(np.asarray(a["t"])[on], run.res.t, run.res.T_min)
    return float(T_low.min() - KELVIN)


def _eval_args(args):
    return evaluate_module_design(*args)


@dataclass
class ModuleStudyResult(StudyResult):
    mass_axis_label: ClassVar[str] = "Mass added per cell (filler + cooling hardware), % of cell mass"
    filler_axis_label: ClassVar[str] = "Filler between the cells"
    kind_names: ClassVar[dict[str, str]] = {"natural": "no cooling", "air": "forced air", "liquid": "liquid"}
    search: Any = None  # packtherm.search.SearchLog when the designs came from a search (v0.6.14)
    traces: Any = None  # v0.9.1: pick -> its run over time and field at the peak (design_trace), when kept

    def _chiller_text(self) -> str:
        s = self.study
        when = "during the event" if s.chiller_runs == "event" else "throughout"
        if s.chiller.cop is not None:
            return f"chiller COP {s.chiller.cop:g}, on {when}"
        cops = sorted(
            {
                s.chiller.cop_at(t + KELVIN, s.requirements.T_env_C + KELVIN)
                for t in s.chiller_inlets_C
                if t < s.requirements.T_env_C
            }
        )
        cop = f"COP {cops[0]:.1f}" if len(cops) == 1 else "COP from temperatures"
        return f"chiller {cop} at this ambient, on {when}, incl. heat leak"

    def footnote(self) -> str:
        s = self.study
        return (
            f"Scored on the hottest cell ({'interior and edge' if s.edge_cells else 'interior'}), {s.packing} packing. Picks re-checked at worst-case "
            f"R0 = {s.R0_worst * 1e3:.0f} mΩ. Fan/pump power from flow and pressure drop; {self._chiller_text()}."
        )

    def notes(self) -> list[str]:
        t = self.table
        out = [f"NOTE: {r}" for r in self.study.remarks]
        pulled = t.chilled & (t.topology == "bottom") & t.fail_reason.fillna("").str.contains("uneven")
        if pulled.any():
            across = "thickness" if self.study.cell.is_flat else "radius"
            out.append(
                f"NOTE: bottom plates are solved in 2D ({across} x height). A chiller pulling a hot-soaked pack down "
                "through its base opens large top-to-bottom gradients while it does so."
            )
        cell, duty = self.study.cell, self.study.duty
        if cell.max_charge_C is None and duty.is_charge:
            rates = [-c for _, c in duty.steps if c < 0] or [duty.c_rate]
            trip = (
                " The road trip charges at 1C by default; set its charge rate to change it."
                if "km/h" in duty.name
                else ""
            )
            out.append(
                f"NOTE: {cell.name} has no datasheet charge limit, so the {max(rates):.2g}C charge is not checked "
                f"against one.{trip}"
            )
        if self.study.cell.user_defined:
            out.append(
                "NOTE: user-defined cell: lumped resistance from datasheet values, with no voltage model (no cut-off "
                "or constant-voltage charge taper). Less accurate than the validated cells."
            )
        liquid = t[t.cooling_kind == "liquid"]
        if len(liquid):
            out.append(
                f"NOTE: liquid pump power covers the whole loop ({liquid.pump_mW_per_cell.max():.1f} mW/cell at most) "
                "and the radiator fan is charged at 3 % of the heat it rejects; chiller idle losses are not included."
            )
        if (t.cooling_kind == "air").any():  # v0.14.1
            air = self.study.air
            ducts = f"the ducts are sized for {air.duct_speed_m_s:g} m/s (options.air_duct_speed_m_s)"
            out.append(
                f"NOTE: air designs assume that {ducts}, which sets what the fan uses and the space the air takes: "
                "set it to your pack's."
                if cell.is_flat
                else f"NOTE: air designs assume that each stream of air crosses {air.rows} rows of cells "
                f"(options.air_rows) and {ducts}. Both set how well air cools, what its fan uses and the space it "
                "takes: set them to your pack's."
            )
        st = self.study
        if st.is_cold:  # v0.11.1
            heaters = sorted({h for h in st.heaters_kW if h > 0})
            heat = (
                f"Heaters ({', '.join(f'{h:g}' for h in heaters)} kW per pack) warm the cells to {st.heat_to_C:g} degC "
                "during the duty: in the coolant for liquid designs, film on the cells otherwise. "
                if heaters
                else "No heaters were tried (design_space.heaters_kW). "
            )
            pre = f"The duty opens with {st.duty.prewarm_s / 60:g} min on the plug. " if st.duty.prewarm_s > 0 else ""
            out.append(
                f"NOTE: a cold study (ambient below {st.heat_to_C:g} degC): the pack keeps its heat, the liquid loop "
                f"bypassing the radiator and the fans off until {st.cool_from_C:g} degC. {heat}{pre}Recovery is "
                "reported, not required."
            )
        elif any(h > 0 for h in st.heaters_kW):
            out.append(
                f"NOTE: heaters are tried only in a cold study (ambient below heat_to_C, {st.heat_to_C:g} degC); "
                "this one ignores them."
            )
        if self.search is not None:
            from .search import search_note

            out.append(search_note(self.search, self.study))
        return out


REST_MIN_S = 60.0  # a pause in the current this long counts as a rest between peaks


def pcm_melted_at_restart(t_load, I_abs, t, fraction) -> float:
    """The most PCM still melted when the current starts again after a rest (v0.6.21).

    0: the PCM froze again during every rest; 1: it was still fully melted. NaN
    when the duty has no rest of REST_MIN_S or more before more current.
    """
    t_load, I_abs = np.asarray(t_load, float), np.asarray(I_abs, float)
    on = I_abs > 0
    starts = []
    last_on = None
    for k in np.flatnonzero(on):
        if last_on is not None and t_load[k] - t_load[last_on] >= REST_MIN_S:
            starts.append(t_load[k])
        last_on = k
    if not starts:
        return float("nan")
    return float(np.max(np.interp(starts, t, fraction)))


PCM_TWIN_KEYS = ("topology", "chilled", "flow_g_s_per_cell", "inlet_C", "gap_mm")


def pcm_effect(table: pd.DataFrame) -> pd.DataFrame:
    """Compare each PCM design with the same cooling and gap filled with air (v0.6.21).

    Adds pcm_twin (the air design's name, "" when the study has none) and the
    PCM design minus its twin: pcm_dT_peak_K (negative: the PCM keeps the cells
    cooler), pcm_dmass_g, pcm_drecovery_min and pcm_daux_pct. Air designs get
    NaN. The twin has the same cooling, flow, chiller and gap, so the
    difference is what the PCM itself does.
    """
    t = table.copy()
    t["pcm_twin"] = ""
    for c in ("pcm_dT_peak_K", "pcm_dmass_g", "pcm_drecovery_min", "pcm_daux_pct"):
        t[c] = np.nan
    if t.empty or "filler" not in t:
        return t
    air = t[t.filler == "none"]

    def key(r):
        return tuple("nan" if isinstance(r[k], float) and np.isnan(r[k]) else r[k] for k in PCM_TWIN_KEYS)

    twins = {key(r): i for i, r in air.iterrows()}
    for i, r in t[t.filler != "none"].iterrows():
        j = twins.get(key(r))
        if j is None:
            continue
        a = t.loc[j]
        t.at[i, "pcm_twin"] = a.design
        t.at[i, "pcm_dT_peak_K"] = r.T_peak_C - a.T_peak_C
        t.at[i, "pcm_dmass_g"] = r.mass_overhead_g - a.mass_overhead_g
        t.at[i, "pcm_drecovery_min"] = r.recovery_min - a.recovery_min
        t.at[i, "pcm_daux_pct"] = r.aux_energy_pct - a.aux_energy_pct
    return t


def run_module_study(
    study: ModuleStudy, workers: int | None = None, robustness: bool = True, progress=None, least_flow: bool = True
) -> ModuleStudyResult:
    """Simulate every design, then re-check the picks at worst-case resistance, and find the least flow
    each pick passes at (least_flow, v0.7.5).

    progress(stage, done, total), if given, is called as designs finish; stage
    is "designs" for the sweep, "re-check" for the worst-case runs and "least
    flow" for the flow search.
    """
    designs = study.designs()

    def report(stage):
        return (lambda done, total: progress(stage, done, total)) if progress else None

    # v0.9.1: each design keeps its trace; the picks' go in the result
    rows = _map(_eval_args, [(study, d, None, True, True) for d in designs], workers, report("designs"))

    def recheck(idx):
        return _map(_eval_args, [recheck_args(study, designs[i]) for i in idx], workers, report("re-check"))

    def probe(ds):
        return _map(_eval_args, [recheck_args(study, d) for d in ds], workers, report("least flow"))

    return module_study_result(study, rows, recheck, robustness, probe if least_flow else None)


def recheck_args(study: ModuleStudy, d: ModuleDesign) -> tuple:
    """The arguments for re-checking a design at worst-case resistance (for _eval_args)."""
    # The inlet cell only matters for the spread limit.
    return (study, d, study.R0_worst, study.cell_to_cell_max_K is not None)


def module_study_result(
    study: ModuleStudy, rows: list[dict], recheck, robustness: bool = True, probe=None
) -> ModuleStudyResult:
    """The study's result from its evaluated designs (in study.designs() order).

    recheck(indices) evaluates designs at worst-case resistance. probe(designs),
    if given, evaluates any designs at worst-case resistance, for the least
    flow each pick passes at (v0.7.5). Shared by run_module_study, the search
    and the in-browser engine (packtherm.browser), which runs the designs
    elsewhere and passes their rows in.
    """
    traces = [r.get("trace") for r in rows]  # v0.9.1: kept apart from the table
    table = pcm_effect(pd.DataFrame([{k: v for k, v in r.items() if k != "trace"} for r in rows]))
    check = robustness and study.R0_worst > study.cell.R0_25C
    picks = select_front(table, recheck, check)
    if probe is not None and check:
        least_flows(table, picks, probe)
        picks = {k: table.loc[p.name] for k, p in picks.items()}
    out = ModuleStudyResult(study, table, picks)
    out.traces = {k: traces[p.name] for k, p in picks.items() if p.name < len(traces) and traces[p.name]}
    return out


FLOW_FLOOR = 0.1  # the least flow is looked for down to this share of the pick's (v0.7.5)
FLOW_STEPS = 6  # halvings of the bracket in log flow: within about 4 % of the least flow


def design_of_row(row, flow_g_s: float | None = None) -> ModuleDesign:
    """The design a results row came from, at another flow if given."""
    return ModuleDesign(
        topology=row["topology"],
        flow_g_s=float(row["flow_g_s_per_cell"] if flow_g_s is None else flow_g_s),
        inlet_C=float(row["inlet_C"]) if row["chilled"] else None,
        filler=None if row["filler"] == "none" else row["filler"],
        gap_mm=float(row["gap_mm"]),
        heater_kW=float(row.get("heater_kW", 0.0) or 0.0),  # v0.12.0: the least flow used to drop the heater
    )


def least_flows(table: pd.DataFrame, picks: dict, probe) -> None:
    """For each pick cooled by a flow, the least flow (per cell) at which it still passes every limit at
    worst-case resistance, by bisection in log flow from FLOW_FLOOR times its flow (v0.7.5).

    Adds flow_min_g_s_per_cell, and at that flow aux_min_pct (fan, pump and chiller energy) and
    T_peak_min_flow_C (at worst case), to the picks' rows of ``table`` in place. probe(designs) returns
    their rows at worst-case resistance. The picks are bisected side by side, one probe per pick per
    round, so a caller that evaluates elsewhere (the browser) needs few round trips.
    """
    for col in ("flow_min_g_s_per_cell", "aux_min_pct", "T_peak_min_flow_C"):
        table[col] = np.nan
    todo = {}
    for p in picks.values():
        i = p.name
        if i in todo or not table.at[i, "flow_g_s_per_cell"] > 0 or not table.at[i, "robust"]:
            continue
        f = float(table.at[i, "flow_g_s_per_cell"])
        todo[i] = {"lo": f * FLOW_FLOOR, "hi": f, "best": None, "step": -1}
    while todo:
        asks = []
        for i, st in todo.items():
            f = st["lo"] if st["step"] < 0 else math.sqrt(st["lo"] * st["hi"])
            st["f"] = float(f"{f:.4g}")
            asks.append(design_of_row(table.loc[i], st["f"]))
        rows = probe(asks)
        for (i, st), r in zip(list(todo.items()), rows):
            if r["feasible"]:
                st["hi"], st["best"] = st["f"], r
            else:
                st["lo"] = st["f"]
            st["step"] += 1
            # Passing at the floor ends the search: the least flow is the floor or less.
            if (st["step"] == 0 and r["feasible"]) or st["step"] >= FLOW_STEPS:
                best = st["best"]
                table.at[i, "flow_min_g_s_per_cell"] = st["hi"]
                if best is not None:
                    table.at[i, "aux_min_pct"] = best["aux_energy_pct"]
                    table.at[i, "T_peak_min_flow_C"] = best["T_peak_C"]
                else:  # only the pick's own flow passed: its worst-case re-check
                    table.at[i, "aux_min_pct"] = table.at[i, "aux_energy_pct"]
                    table.at[i, "T_peak_min_flow_C"] = table.at[i, "T_peak_worst_C"]
                del todo[i]


__all__ = [
    "RESOLUTIONS",
    "TOPOLOGIES",
    "ModuleDesign",
    "ModuleStudy",
    "ModuleStudyResult",
    "Resolution",
    "design_of_row",
    "design_trace",
    "evaluate_module_design",
    "least_flows",
    "module_geometry",
    "module_study_result",
    "recheck_args",
    "run_module_study",
]
