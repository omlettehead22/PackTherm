"""Module-level thermal model: one cell inside a packed array.

Unit cell
---------
In a large square or hexagonal array of identical cells, symmetry means no
heat crosses the boundary between one cell's share of the module and its
neighbour's. Each cell is therefore modelled with the area it owns, turned
into an equivalent annulus (same area, outer radius r_u) with an **adiabatic**
outer edge:

    square packing:   pi r_u^2 = p^2
    hexagonal:        pi r_u^2 = (sqrt(3)/2) p^2,    p = 2 r_cell + gap

The gap between cells holds the *filler*: air (nothing conducts; any heat
leaves through forced air on the can or through a cold plate), plain PCM, or
expanded-graphite composite PCM.

Heat leaves through one cooling topology:

* ``AirFlow``: forced air through the gaps, h on the can surface (air filler
  only). Flow and gap set h (cross-flow over the cans, h ~ (flow/gap)^0.6),
  the air's temperature rise and fan power.
* ``BottomPlate``: cells stand on a cold plate. Solved on a radius x height
  grid (``model2d.simulate_2d``): heat runs down the winding (``Cell.k_axial``),
  across the roll-to-can end resistance, the thermal interface and the coolant
  film; the top of the cell runs hottest. ``nz=0`` falls back to the radial
  model with a distributed sink and a quasi-steady axial estimate.
* ``SideRibbon``: a cooling tube bonded to a strip of each can (a share of the
  circumference over 75 % of the height). Solved on a radius x angle grid
  (``model2d.simulate_rtheta``), so the far side of the can runs warmer.
  ``n_theta=0`` falls back to the radial model with the contact spread evenly.
* No cooling: an interior cell of a packed, uncooled module is adiabatic.
  Free-air natural convection does not exist inside a pack.

Coolant (plate or ribbon) warms as it passes cells and holds heat itself: the
coolant in each cell's share of the channel (``coolant_holdup_kg``) is a lump
with heat capacity, solved implicitly each step together with the heat the
cell rejects. ``position`` picks the cell: "outlet" (hottest coolant, the
default), "inlet" (coldest) or "mean". Flow sets h (the channels are laminar,
so only weakly; see ``Coolant``) and pump power over the whole loop,
(flow/rho) (dp_module + dp_loop) / eta, with dp_module ~ flow (laminar) and
dp_loop ~ flow^2. A chiller (``Coolant.inlet_C`` below ambient) can hand back to the
radiator after ``chiller_until_s``; ``Chiller`` prices its electricity.

``edge=True`` puts the cell on the module wall (``Wall``): a share of its
boundary exchanges heat with ambient instead of with a neighbour.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import ClassVar

import numpy as np

from .cells import Cell, params_for_cell
from .electrothermal import CurrentProfile, ElectroThermalLoad
from .materials import get_pcm, inert_layer
from .model import CELL, PCM_REGION, SimulationResult, Sink, simulate
from .params import KELVIN, PCM, Params

# v0.7.1, fin plates: 6063 aluminium, and the gap filler of the interface (Interface.rho).
RHO_ALUMINIUM = 2700.0  # kg/m^3
CP_ALUMINIUM = 900.0  # J/(kg K)
CP_INTERFACE = 1000.0  # J/(kg K), ASSUMPTION: silicone gap filler (about 0.9-1.2 kJ/kg K)

# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Layout:
    """How the cells are laid out.

    Cans: in a hex or square array, ``gap_mm`` apart surface to surface. Flat cells
    (v0.7.1): in a stack, face to face, ``gap_mm`` apart (``packing`` is not used);
    a cell's share is its thickness plus one gap, by its width.
    """

    packing: str = "hex"  # "hex" | "square"
    gap_mm: float = 2.0  # surface-to-surface gap between neighbouring cells

    def __post_init__(self) -> None:
        if self.packing not in ("hex", "square"):
            raise ValueError("packing must be 'hex' or 'square'")
        if self.gap_mm < 0:
            raise ValueError("gap_mm must be >= 0")

    def pitch(self, cell: Cell) -> float:
        if cell.is_flat:
            return cell.thickness + self.gap_mm * 1e-3
        return cell.diameter + self.gap_mm * 1e-3

    def area_per_cell(self, cell: Cell) -> float:
        p = self.pitch(cell)
        if cell.is_flat:
            return p * cell.width
        return p * p if self.packing == "square" else math.sqrt(3) / 2 * p * p

    def unit_radius(self, cell: Cell) -> float:
        """The outer edge of a cell's share: a circle of its area, or half a flat cell's pitch."""
        if cell.is_flat:
            return self.pitch(cell) / 2
        return math.sqrt(self.area_per_cell(cell) / math.pi)

    def cells_per_m2(self, cell: Cell) -> float:
        return 1.0 / self.area_per_cell(cell)


# ---------------------------------------------------------------------------
# Coolant and cooling topologies
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Coolant:
    """Liquid coolant (50/50 water-glycol) shared along a channel.

    Since v0.6.12 the convective coefficient and the module channels' pressure
    drop come from the channel's shape (``PlateGeometry``, ``RibbonGeometry``),
    the flow and the coolant's properties at its temperature (packtherm.channels,
    with ht and fluids): ``BottomPlate.h_contact`` and ``SideRibbon.h_contact``.
    Up to v0.6.11 they were an assumed 1500 W/(m^2 K) and 20 kPa at 0.05 g/s per
    cell for every plate and ribbon. The channels are laminar (Re about 5-300):
    h hardly depends on flow, and the channel pressure drop is proportional to
    flow and to viscosity, which rises sevenfold from 25 to -20 degC.

    ASSUMPTIONS (all overridable): ``cells_per_channel`` cells in series along
    one coolant path (a module of two rows of ten under one ribbon or along one
    plate row), so the path's flow is that many cells' share; 30 kPa across the
    rest of the loop (hoses, manifolds, chiller and radiator) at 0.05 g/s per
    cell, scaling as flow^2 (hoses at Re ~ 4,000). Pump efficiency about 0.3
    (hydraulic over electrical input: Pierburg CWA50, Rheinmetall CWA 50 data).
    The radiator fan is charged at 3 % of the heat the radiator rejects.
    ``h_override`` (W/(m^2 K) per contact area) replaces the computed value.
    """

    flow_g_s_per_cell: float = 0.05
    inlet_C: float | None = None  # None = ambient (radiator); below ambient needs a chiller
    # The chiller holds inlet_C until this time [s], then the loop returns to
    # the radiator (inlet at ambient). None = chiller on throughout.
    chiller_until_s: float | None = None
    cp: float = 3338.0  # J/(kg K), 50/50 water-glycol at 25 degC (CoolProp MEG[0.5]; 3500 up to v0.6.11)
    rho: float = 1062.0  # kg/m^3, at 25 degC
    cells_per_channel: int = 20
    flow_ref_g_s: float = 0.05  # where dp_loop_ref_Pa applies
    dp_loop_ref_Pa: float = 30e3  # rest of the loop
    pump_efficiency: float = 0.3
    radiator_fan_W_per_W: float = 0.03
    h_override: float | None = None
    # Multiplies the coolant h (computed or overridden), for sensitivity studies (v0.6.15).
    h_scale: float = 1.0

    def __post_init__(self) -> None:
        if self.flow_g_s_per_cell <= 0:
            raise ValueError("Coolant flow must be positive.")
        if self.cells_per_channel < 1:
            raise ValueError("cells_per_channel must be at least 1.")

    @property
    def mdot(self) -> float:
        return self.flow_g_s_per_cell * 1e-3

    @property
    def mdot_channel(self) -> float:
        """The flow along one coolant path [kg/s]."""
        return self.mdot * self.cells_per_channel

    def property_T_C(self, T_amb_K: float) -> float:
        """The temperature the coolant's properties are taken at: the chiller set-point, else ambient."""
        return self.inlet_C if self.inlet_C is not None else T_amb_K - KELVIN

    def pump_power_W_per_cell(self, dp_channel_Pa: float) -> float:
        """Electrical pump power per cell for the whole loop, given the module channels' pressure drop."""
        f = self.flow_g_s_per_cell / self.flow_ref_g_s
        dp = dp_channel_Pa + self.dp_loop_ref_Pa * f * f
        return self.mdot / self.rho * dp / self.pump_efficiency

    def rise_K(self, Q_W_per_cell: float) -> float:
        """Inlet-to-outlet coolant temperature rise along the channel."""
        return Q_W_per_cell / (self.mdot * self.cp)

    def inlet_K(self, t: float, T_amb: float) -> float:
        """Inlet temperature at time t: the chiller set-point while it runs, else ambient."""
        if self.inlet_C is None or (self.chiller_until_s is not None and t >= self.chiller_until_s):
            return T_amb
        return self.inlet_C + KELVIN

    def chiller_on(self, t, T_amb: float):
        """Mask of times when the chiller holds the coolant below ambient."""
        t = np.asarray(t, dtype=float)
        if self.inlet_C is None or self.inlet_C + KELVIN >= T_amb:
            return np.zeros(t.shape, dtype=bool)
        if self.chiller_until_s is None:
            return np.ones(t.shape, dtype=bool)
        return t < self.chiller_until_s


@dataclass(frozen=True)
class Chiller:
    """Refrigerant chiller holding the coolant below ambient.

    COP: a fixed value, or (default) a share of the Carnot COP between an
    evaporator ``evap_approach_K`` below the coolant set-point and a condenser
    ``cond_approach_K`` above ambient, so it falls as the day gets hotter.
    ASSUMPTIONS: Carnot share 0.42, chosen so COP = 3.0 with a 15 degC set-point
    at 35 degC ambient (the value used up to v0.4.3); 5 K and 15 K approaches.
    Measured automotive air conditioning loses about 5 % of COP between 32.5 and
    37.5 degC outdoor air (R134a/R1234yf study, Entropy 2020); this model gives
    about 12 %, so it is on the cautious side.

    Heat leak: a chilled pack also gains heat from the hot day through its
    enclosure, and the chiller must remove that too. It is charged per cell as
    (cell heat capacity / tau) x (ambient - set-point), with tau the pack's
    thermal time constant to ambient. ASSUMPTION: tau = 9 h, an owner's
    measurement on a parked Nissan Leaf pack.
    """

    cop: float | None = None
    carnot_fraction: float = 0.42
    evap_approach_K: float = 5.0
    cond_approach_K: float = 15.0
    pack_time_constant_h: float = 9.0

    def cop_at(self, T_set: float, T_amb: float) -> float:
        """COP for coolant set-point and ambient [K]."""
        if self.cop is not None:
            return self.cop
        T_e = T_set - self.evap_approach_K
        T_c = T_amb + self.cond_approach_K
        return self.carnot_fraction * T_e / (T_c - T_e)

    def leak_W_per_cell(self, cell: Cell, T_set: float, T_amb: float) -> float:
        UA = cell.mass * cell.cp / (self.pack_time_constant_h * 3600.0)
        return UA * max(T_amb - T_set, 0.0)


@dataclass(frozen=True)
class Interface:
    """Thermal interface material: R = bond-line thickness / k.

    ASSUMPTION: 0.5 mm of 2 W/mK gap filler (EV gap fillers reach ~3.5 W/mK).
    Density 2.0 g/cm^3: low-density 2 W/mK EV gap fillers are 1.95-2.0
    (Dow TC-5515 LT; a 1K EV gap filler), the wider range 1.8-2.2 (Bostik).
    """

    bond_line_mm: float = 0.5
    k: float = 2.0
    rho: float = 2000.0  # kg/m^3

    @property
    def R(self) -> float:  # m^2 K / W
        return self.bond_line_mm * 1e-3 / self.k


@dataclass(frozen=True)
class AirFlow:
    """Forced air through the gaps between the cells.

    Flow is the design variable: it sets h on the cells, the air's temperature rise and the fan power
    (volume flow x pressure drop / efficiency). ``track_rise=False`` ignores the rise (every cell sees ambient
    air).

    v0.14.1: each stream of air crosses ``rows`` rows of cans, so it carries that many cells' air and moves that
    much faster. h (the mean over the rows) and the cells' pressure drop are both for that speed, from the
    published correlations for banks of cylinders (Zukauskas; ``channels.tube_bank``). Up to v0.14.0 h was
    30 W/m^2K at 0.3 g/s per cell, which fits one row, and the pressure drop 200 Pa, which fits six: two different
    packs. A flat cell's air goes along its faces (``flat_air_flow``) and ``rows`` isn't used.

    The ducts are apart from the cells. ASSUMPTIONS, all overridable: they are sized for ``duct_speed_m_s`` at the
    reference flow (0.3 g/s per M50-sized cell); they lose ``duct_loss_heads`` velocity heads (entry, bends, exit),
    88 Pa at that flow, growing as flow^2; and a tapered supply and return run along ``plenum_cells`` cells, which
    is the space they take. A slower duct saves fan power and takes more space. Fan efficiency 0.3.
    """

    flow_g_s_per_cell: float = 0.3
    flow_ref_g_s: float = 0.3  # the pack's ducts are sized for this
    rows: int = 4  # rows of cans each stream crosses; at 4 the cells take about as much pressure as the ducts
    h_scale: float = 1.0
    cp: float = 1005.0  # J/(kg K)
    rho: float = 1.18  # kg/m^3
    duct_speed_m_s: float = 10.0
    duct_loss_heads: float = 1.5
    plenum_cells: int = 10
    fan_efficiency: float = 0.3
    track_rise: bool = True
    # v0.14.0: share of the fan's air that goes round the cells instead of between them. It costs fan power and
    # cools nothing. 0 is a well-ducted pack, the best case; no measured value was found.
    bypass: float = 0.0
    name: str = "air"

    def __post_init__(self) -> None:
        if self.flow_g_s_per_cell <= 0:
            raise ValueError("Air flow must be positive.")
        if self.rows < 1 or self.rows != int(self.rows):
            raise ValueError("The rows each air stream crosses must be a whole number, 1 or more.")
        if self.duct_speed_m_s <= 0:
            raise ValueError("The air's speed in the ducts must be positive.")
        if not 0 <= self.bypass < 1:
            raise ValueError("The share of air that bypasses the cells must be from 0 to below 1.")

    @property
    def mdot(self) -> float:
        """Air passing between the cells [kg/s per cell]: what carries their heat."""
        return (1.0 - self.bypass) * self.mdot_fan

    @property
    def mdot_fan(self) -> float:
        """Air the fan moves [kg/s per cell], bypass included."""
        return self.flow_g_s_per_cell * 1e-3

    def speed_m_s(self, cell: Cell, layout: Layout) -> float:
        """Air speed in the gap between two cans."""
        return self.rows * self.mdot / (self.rho * layout.gap_mm * 1e-3 * cell.height)

    def through_cells(self, cell: Cell, layout: Layout, T_C: float = 25.0) -> tuple[float, float]:
        """h on the cells [W/(m^2 K)] and the pressure drop past them [Pa]."""
        if cell.is_flat:
            f = flat_air_flow(cell, layout, self, T_C)
            return self.h_scale * f.h_wall, f.dp_Pa
        from .channels import tube_bank

        speed = self.speed_m_s(cell, layout)
        h, dp = tube_bank(cell.diameter, layout.pitch(cell), layout.packing == "square", self.rows, speed, dry_air(T_C))
        return self.h_scale * h, dp

    def h_contact(self, cell: Cell, layout: Layout, T_C: float = 25.0) -> float:
        return self.through_cells(cell, layout, T_C)[0]

    def duct_dp_Pa(self, cell: Cell) -> float:
        speed = self.duct_speed_m_s * self.flow_g_s_per_cell / (self.flow_ref_g_s * pack_flow_scale(cell))
        return self.duct_loss_heads * 0.5 * self.rho * speed**2

    def duct_volume_m3(self, cell: Cell, layout: Layout) -> float:
        """The supply and return beside the cells, per cell. The fan and the ducts outside the modules aren't counted."""
        flow = self.flow_ref_g_s * pack_flow_scale(cell) * 1e-3 / self.rho
        return self.plenum_cells * layout.pitch(cell) * flow / self.duct_speed_m_s

    def pump_power_W_per_cell(self, cell: Cell, layout: Layout, T_C: float = 25.0) -> float:
        """Fan power. The bypass is beside the cells, so all the air sees the cells' pressure drop."""
        dp = self.through_cells(cell, layout, T_C)[1] + self.duct_dp_Pa(cell)
        return self.mdot_fan / self.rho * dp / self.fan_efficiency

    def rise_K(self, Q_W_per_cell: float) -> float:
        return Q_W_per_cell / (self.mdot * self.cp) if self.track_rise else 0.0


@dataclass(frozen=True)
class PlateGeometry:
    """Brazed aluminium cold plate under the cells.

    Sources: brazed battery plates are a flat base sheet of 1.5-2.0 mm and a
    formed channel sheet of 0.8-1.2 mm (AMAG); channel heights of 4-8 mm are
    typical (Boyd). ASSUMPTIONS: channels cover half the footprint; forming
    adds 10 % to the channel-sheet area; channels 10 mm wide (v0.6.12: the
    width sets the coolant's heat transfer).
    """

    base_mm: float = 1.5
    channel_sheet_mm: float = 1.0
    channel_height_mm: float = 4.0
    channel_coverage: float = 0.5
    forming_factor: float = 1.1
    channel_width_mm: float = 10.0


@dataclass(frozen=True)
class RibbonGeometry:
    """Extruded multi-port aluminium tube bonded along the cans.

    Sources: ribbons for 18650 cells are 2.2-3.2 mm thick and 48-50 mm tall
    (about 75 % of the 65 mm can) with 0.25-0.8 mm walls and 0.28-0.43 mm
    internal ribs (XD Thermal); micro-port walls are typically 0.3-0.6 mm.
    ASSUMPTIONS: one ribbon serves two rows of cells; weaving between the cans
    makes it 10 % longer than the row; one internal rib per 2.5 mm of height.
    """

    thickness_mm: float = 2.5
    wall_mm: float = 0.4
    rib_mm: float = 0.35
    rib_pitch_mm: float = 2.5
    height_fraction: float = 0.75  # share of the can height the ribbon covers
    rows_per_ribbon: int = 2
    weave_factor: float = 1.1

    def __post_init__(self) -> None:
        if not 0 < self.height_fraction <= 1:
            raise ValueError("height_fraction must be in (0, 1].")
        if self.thickness_mm <= 2 * self.wall_mm:
            raise ValueError("Ribbon thickness must exceed two walls.")


@dataclass(frozen=True)
class BottomPlate:
    coolant: Coolant = field(default_factory=Coolant)
    tim: Interface = field(default_factory=Interface)
    # Resistance between the roll's end and the outside of the cell's base [m^2 K/W]; None: R_END_CAN for a can,
    # R_END_FLAT for a flat cell.
    R_end: float | None = None
    plate: PlateGeometry = field(default_factory=PlateGeometry)
    name: str = "bottom plate"

    @property
    def R_joint(self) -> float:
        return self.tim.R

    # Cans (v0.12.0): set by measured base cooling. Marzook et al. 2022 (J. Energy Storage) pass 0.139 W/K through
    # the base of an LG M50T and 0.115 W/K through a Samsung 30Q's, which need 1.10e-3 and 0.92e-3 with the roll's
    # k_axial. A steady test can't split the two, so this also holds any error in k_axial. It was 5e-4, assumed.
    R_END_CAN: ClassVar[float] = 1.0e-3
    # ASSUMPTION: flat cells, about 0.1 mm of polymer under the stack. No base-cooling test found.
    R_END_FLAT: ClassVar[float] = 5e-4

    def end_resistance(self, cell: Cell) -> float:
        if self.R_end is not None:
            return self.R_end
        return self.R_END_FLAT if cell.is_flat else self.R_END_CAN

    def passage(self, cell: Cell, layout: Layout):
        """The channels under one row of cells along the coolant path (v0.6.12)."""
        from .channels import Passage

        g, pitch = self.plate, layout.pitch(cell)
        row_width = layout.area_per_cell(cell) / pitch
        w = g.channel_width_mm * 1e-3
        count = g.channel_coverage * row_width / w
        return Passage(w, g.channel_height_mm * 1e-3, count, self.coolant.cells_per_channel * pitch)

    def flow(self, cell: Cell, layout: Layout, T_C: float):
        from .channels import channel_flow, glycol50

        return channel_flow(self.passage(cell, layout), self.coolant.mdot_channel, glycol50(T_C))

    def h_contact(self, cell: Cell, layout: Layout, T_C: float = 25.0) -> float:
        """Coolant h per area of the can base [W/(m^2 K)] (v0.6.12).

        The channel's top wall, under the base sheet, is fully effective; its side
        walls and floor are a fin of the channel sheet's thickness.
        """
        if self.coolant.h_override is not None:
            return self.coolant.h_override * self.coolant.h_scale
        from .channels import fin_efficiency

        g, p = self.plate, self.passage(cell, layout)
        h = self.flow(cell, layout, T_C).h_wall
        eta = fin_efficiency(h, g.channel_sheet_mm * 1e-3, p.height_m + 0.5 * p.width_m)
        per_length = p.count * (p.width_m + eta * (2.0 * p.height_m + p.width_m))
        return self.coolant.h_scale * h * per_length * layout.pitch(cell) / cell.base_area

    def pump_power_W_per_cell(self, cell: Cell, layout: Layout, T_C: float = 25.0) -> float:
        return self.coolant.pump_power_W_per_cell(self.flow(cell, layout, T_C).dp_Pa)


@dataclass(frozen=True)
class SideRibbon:
    coolant: Coolant = field(default_factory=Coolant)
    tim: Interface = field(default_factory=Interface)
    # ASSUMPTION: share of the can circumference bonded to the ribbon.
    contact_fraction: float = 0.25
    tube: RibbonGeometry = field(default_factory=RibbonGeometry)
    name: str = "side ribbon"
    # v0.14.2: resistance the bond line doesn't count, on the bonded strip [m^2 K/W]: the cell's wrap, voids, a tube
    # that doesn't follow the can. 0 is a full, clean bond, the best case. A measured
    # module had about 50e-4 to 120e-4 (joint and coolant film together; validation/check_ribbon.py), against 6e-4 here.
    R_contact: float = 0.0

    @property
    def R_joint(self) -> float:
        return self.tim.R + self.R_contact

    def passage(self, cell: Cell, layout: Layout):
        """The ribbon's ports along the coolant path (v0.6.12)."""
        from .channels import Passage

        g = self.tube
        ports = max(1, math.floor(g.height_fraction * cell.height / (g.rib_pitch_mm * 1e-3)))
        length = self.coolant.cells_per_channel / g.rows_per_ribbon * layout.pitch(cell) * g.weave_factor
        return Passage((g.thickness_mm - 2.0 * g.wall_mm) * 1e-3, (g.rib_pitch_mm - g.rib_mm) * 1e-3, ports, length)

    def flow(self, cell: Cell, layout: Layout, T_C: float):
        from .channels import channel_flow, glycol50

        return channel_flow(self.passage(cell, layout), self.coolant.mdot_channel, glycol50(T_C))

    def h_contact(self, cell: Cell, layout: Layout, T_C: float = 25.0) -> float:
        """Coolant h per area of the bonded strip of can [W/(m^2 K)] (v0.6.12).

        Each port's two faces (one against each row of cells) are fully effective;
        its ribs are fins from both faces (half the port width each, rib thick).
        """
        if self.coolant.h_override is not None:
            return self.coolant.h_override * self.coolant.h_scale
        from .channels import fin_efficiency

        g, p = self.tube, self.passage(cell, layout)
        h = self.flow(cell, layout, T_C).h_wall
        eta = fin_efficiency(h, g.rib_mm * 1e-3, 0.5 * p.width_m)
        length_per_cell = layout.pitch(cell) * g.weave_factor / g.rows_per_ribbon
        wetted = p.count * (2.0 * p.height_m + eta * 2.0 * p.width_m) * length_per_cell
        contact = self.contact_fraction * 2.0 * math.pi * cell.radius * g.height_fraction * cell.height
        return self.coolant.h_scale * h * wetted / contact

    def pump_power_W_per_cell(self, cell: Cell, layout: Layout, T_C: float = 25.0) -> float:
        return self.coolant.pump_power_W_per_cell(self.flow(cell, layout, T_C).dp_Pa)

    @property
    def min_gap_mm(self) -> float:
        """The tube plus a bond line on each side must fit between the cans."""
        return self.tube.thickness_mm + 2.0 * self.tim.bond_line_mm


@dataclass(frozen=True)
class FinPlates(BottomPlate):
    """Aluminium plates between flat cells, standing on a cold plate (v0.7.1).

    One plate sits in each gap of the stack, bonded to the faces of the cells on
    both sides, and carries their heat down to the cold plate under the stack,
    which cools the cells' bases as well. Common in pouch modules. The gap holds
    the plate and a bond line on each side; it is modelled as one layer of their
    composite: across it the plate and bonds in series, along it (down to the
    plate) in parallel. ASSUMPTIONS: 1 mm plates of 6063 aluminium (200 W/m K);
    a cell's faces bonded over their whole area.
    """

    fin_mm: float = 1.0
    k_fin: float = 200.0  # W/(m K)
    name: str = "fins"

    @property
    def min_gap_mm(self) -> float:
        return self.fin_mm + 2.0 * self.tim.bond_line_mm

    def gap_material(self, gap_mm: float) -> PCM:
        """The gap as one layer: plate and bonds, with no phase change."""
        fin, tim = self.fin_mm, gap_mm - self.fin_mm  # tim: both bond lines (any extra gap is bond too)
        k_across = gap_mm / (fin / self.k_fin + tim / self.tim.k)
        k_along = (fin * self.k_fin + tim * self.tim.k) / gap_mm
        rho = (fin * RHO_ALUMINIUM + tim * self.tim.rho) / gap_mm
        cp = (fin * RHO_ALUMINIUM * CP_ALUMINIUM + tim * self.tim.rho * CP_INTERFACE) / (gap_mm * rho)
        return inert_layer(rho=rho, cp=cp, k=k_across, k_along=k_along)


def flat_air_flow(cell: Cell, layout: Layout, air: AirFlow, T_C: float = 25.0):
    """Air through the gap between two flat cells (v0.7.1): a flat duct the cell's width wide and the
    gap deep, along the cell's height. Its h and pressure drop by the same correlations as the coolant
    channels (packtherm.channels), with dry air's properties; the flow is per cell (per gap)."""
    from .channels import Passage, channel_flow

    return channel_flow(Passage(cell.width, layout.gap_mm * 1e-3, 1.0, cell.height), air.mdot, dry_air(T_C))


def dry_air(T_C: float):
    """Dry air at about 1 atm: rho by the ideal gas law; k and mu linear fits to tables, 0-60 degC."""
    from .channels import Fluid

    T = T_C + KELVIN
    return Fluid(rho=101325.0 / (287.05 * T), cp=1005.0, k=0.0241 + 7.3e-5 * T_C, mu=1.72e-5 + 4.8e-8 * T_C)


Cooling = AirFlow | BottomPlate | SideRibbon | None


@dataclass(frozen=True)
class Wall:
    """The module wall seen by a cell on the edge of the array.

    An edge cell in a hex array has 4 neighbours instead of 6, so a third of
    its share faces the wall; through it, the cell exchanges heat with the
    outside air. ASSUMPTION: U = 5 W/m^2K from the unit-cell boundary to
    ambient (module wall, air gap, pack housing and natural convection).
    Corner cells (half their boundary) can use fraction=0.5.
    """

    U: float = 5.0  # W/(m^2 K)
    fraction: float = 1.0 / 3.0

    def __post_init__(self) -> None:
        if not 0 <= self.fraction <= 1 or self.U < 0:
            raise ValueError("Wall fraction must be in [0, 1] and U >= 0.")


@dataclass(frozen=True)
class Module:
    layout: Layout = field(default_factory=Layout)
    filler: str | None = None  # PCM grade from packtherm.materials, or None for air
    cooling: Cooling = field(default_factory=BottomPlate)
    wall: Wall = field(default_factory=Wall)  # used for edge cells only

    def __post_init__(self) -> None:
        if isinstance(self.cooling, FinPlates) and self.filler is not None:
            raise ValueError("Fin plates fill the gaps between the cells: use no filler (filler=None).")
        if isinstance(self.cooling, FinPlates) and self.layout.gap_mm < self.cooling.min_gap_mm - 1e-9:
            raise ValueError(
                f"Fin plates need at least {self.cooling.min_gap_mm:g} mm between cells "
                f"(layout has {self.layout.gap_mm:g} mm)."
            )
        if isinstance(self.cooling, AirFlow) and self.layout.gap_mm <= 0:
            raise ValueError("Air gap must be positive.")
        if isinstance(self.cooling, AirFlow) and self.filler is not None:
            raise ValueError("Forced air needs open gaps between the cells: use no filler (filler=None).")
        if isinstance(self.cooling, SideRibbon) and self.layout.gap_mm < self.cooling.min_gap_mm:
            raise ValueError(
                f"A side ribbon needs at least {self.cooling.min_gap_mm:g} mm between cans "
                f"(layout has {self.layout.gap_mm:g} mm)."
            )

    def describe(self) -> str:
        cool = "uncooled" if self.cooling is None else self.cooling.name
        if isinstance(self.cooling, AirFlow):
            cool += f" {self.cooling.flow_g_s_per_cell:g} g/s/cell"
        elif self.cooling is not None:
            c = self.cooling.coolant
            cool += f" {c.flow_g_s_per_cell:g} g/s/cell"
            if c.inlet_C is not None:
                cool += f" @{c.inlet_C:g}°C"
        fill = self.filler or "air gaps"
        return f"{self.layout.packing} {self.layout.gap_mm:g} mm gap, {fill}, {cool}"


# ---------------------------------------------------------------------------
# Simulation
# ---------------------------------------------------------------------------


def module_params(
    cell: Cell, module: Module, base: Params | None = None, dr_mm: float = 0.1, exact_volumes: bool = False
) -> Params:
    """Model parameters for one cell's share of the module (radial spacing ``dr_mm``)."""
    base = base or Params()
    dr = dr_mm * 1e-3
    if isinstance(module.cooling, FinPlates):
        return params_for_cell(
            cell,
            pcm_thickness=module.layout.unit_radius(cell) - cell.radius,
            case_thickness=0.0,
            base=base.with_(pcm=module.cooling.gap_material(module.layout.gap_mm)),
            dr_target=dr,
            exact_volumes=exact_volumes,
        )
    if module.filler is None:
        P = params_for_cell(
            cell, pcm_thickness=0.0, case_thickness=0.0, base=base, dr_target=dr, exact_volumes=exact_volumes
        )
    else:
        r_u = module.layout.unit_radius(cell)
        P = params_for_cell(
            cell,
            pcm_thickness=r_u - cell.radius,
            case_thickness=0.0,
            base=base.with_(pcm=get_pcm(module.filler)),
            dr_target=dr,
            exact_volumes=exact_volumes,
        )
    return P


@dataclass
class ModuleResult:
    cell: Cell
    module: Module
    position: str
    res: SimulationResult
    load: ElectroThermalLoad
    T_ambient: float  # K
    T_coolant: np.ndarray | None  # K, coolant at this cell, every step
    Q_coolant: np.ndarray | None  # W per cell into the coolant
    T_top: np.ndarray  # K, estimated hottest point (top of cell for bottom cooling)
    dT_axial: np.ndarray  # K, estimated top-to-bottom difference inside the roll
    edge: bool = False  # cell on the module wall
    cold: ColdState | None = None  # v0.11.1: the heater and fans in a cold study

    @property
    def T_peak_C(self) -> float:
        return float(self.T_top.max() - KELVIN)

    @property
    def dT_cell_max(self) -> float:
        """Largest in-cell spread: radial (model) plus axial (estimate)."""
        return float(np.max(self.res.dT_cell + self.dT_axial))

    def chiller_energy_Wh(self, chiller: Chiller | float = 3.0, until_s: float | None = None) -> float:
        """Chiller electricity per cell while it runs: (heat taken from the cell
        + heat leaking in from ambient) / COP. A number is a fixed COP."""
        if not isinstance(chiller, Chiller):
            chiller = Chiller(cop=float(chiller))
        c = self.module.cooling
        if not isinstance(c, (BottomPlate, SideRibbon)) or self.Q_coolant is None:
            return 0.0
        t = self.res.t
        n = t.size if until_s is None else int(np.searchsorted(t, until_s, side="right"))
        on = c.coolant.chiller_on(t[:n], self.T_ambient)
        if not on.any():
            return 0.0
        dt = np.diff(t[:n], prepend=0.0)
        T_set = c.coolant.inlet_C + KELVIN
        heat_J = float(np.sum(np.clip(self.Q_coolant[:n], 0.0, None) * dt * on))
        heat_J += chiller.leak_W_per_cell(self.cell, T_set, self.T_ambient) * float(np.sum(dt * on))
        return heat_J / chiller.cop_at(T_set, self.T_ambient) / 3600.0

    def radiator_fan_energy_Wh(self, until_s: float | None = None) -> float:
        """Radiator fan electricity per cell: a share of the heat the coolant
        carries to the radiator (whenever the chiller is not running)."""
        c = self.module.cooling
        if not isinstance(c, (BottomPlate, SideRibbon)) or self.Q_coolant is None:
            return 0.0
        t = self.res.t
        n = t.size if until_s is None else int(np.searchsorted(t, until_s, side="right"))
        radiator = ~c.coolant.chiller_on(t[:n], self.T_ambient)
        dt = np.diff(t[:n], prepend=0.0)
        heat_J = float(np.sum(np.clip(self.Q_coolant[:n], 0.0, None) * dt * radiator))
        return c.coolant.radiator_fan_W_per_W * heat_J / 3600.0

    @property
    def pump_W_per_cell(self) -> float:
        c = self.module.cooling
        if isinstance(c, (BottomPlate, SideRibbon)):
            if self.cell.is_flat:  # the loop's reference flow is per M50-sized cell (pack_flow_scale)
                c = replace(
                    c, coolant=replace(c.coolant, flow_ref_g_s=c.coolant.flow_ref_g_s * pack_flow_scale(self.cell))
                )
            return c.pump_power_W_per_cell(self.cell, self.module.layout, c.coolant.property_T_C(self.T_ambient))
        if isinstance(c, AirFlow):
            return c.pump_power_W_per_cell(self.cell, self.module.layout, self.T_ambient - KELVIN)
        return 0.0


# v0.7.1: the reference flows (Coolant.flow_ref_g_s, AirFlow.flow_ref_g_s) are per M50-sized cell: a 60 kWh
# pack of LG M50s (5 Ah, 3.63 V) is about 3,300 cells. A pack of bigger cells has fewer, each carrying more of
# the flow, so for flat cells (much bigger) the references scale with the cell's energy: the loop and the
# ducting see the same pack flow. (Cans keep the per-cell references of v0.6.12, for every can size.)
REF_CELL_WH = 5.0 * 3.63


def pack_flow_scale(cell: Cell) -> float:
    """How many M50s of energy one cell holds: the factor on the per-cell reference flows (flat cells only)."""
    return cell.capacity_Ah * cell.V_nominal / REF_CELL_WH if cell.is_flat else 1.0


def coolant_holdup_kg(cell: Cell, module: Module) -> float:
    """Coolant held in one cell's share of the channel [kg] (zero for air)."""
    c = module.cooling
    if isinstance(c, BottomPlate):
        g = c.plate
        v = module.layout.area_per_cell(cell) * g.channel_coverage * g.channel_height_mm * 1e-3
    elif isinstance(c, SideRibbon):
        g = c.tube
        h = g.height_fraction * cell.height
        t, w = g.thickness_mm * 1e-3, g.wall_mm * 1e-3
        n_ribs = max(0, math.floor(h / (g.rib_pitch_mm * 1e-3)) - 1)
        a_al = 2.0 * (h + t) * w + n_ribs * (t - 2.0 * w) * g.rib_mm * 1e-3
        length = module.layout.pitch(cell) * g.weave_factor / g.rows_per_ribbon
        v = (h * t - a_al) * length
    else:
        return 0.0
    return c.coolant.rho * v


def _coolant_temperature(T_in, coolant, position: str, holdup_kg: float = 0.0):
    """Coolant temperature at this cell, in balance with the heat it absorbs.

    Energy balance on the coolant in this cell's share of the channel:
        M cp dTc/dt = (m cp / frac) (T_in - Tc) + sum G (T - Tc)
    with frac the share of the channel upstream of the cell (outlet 1, inlet
    0), M the coolant held per cell and m the flow per cell. Solved implicitly
    each step (stable for any ratio of contact conductance to flow):
        Tc = (b Tc_old + (m cp/frac) T_in + sum(G T)) / (b + m cp/frac + sum G),
    b = M cp / dt. With M = 0 this is the steady balance used up to v0.4.6.
    The outlet temperature then lags heat input by about M / m (the time the
    coolant takes to pass one cell's share of the channel per unit flow).
    """
    frac = {"outlet": 1.0, "inlet": 0.0, "mean": 0.5}[position]
    state = {"t": None, "Tc": None}

    def T(t: float, T_nodes: np.ndarray, G: np.ndarray) -> float:
        T0 = T_in(t) if callable(T_in) else T_in
        if frac == 0.0:
            Tc = float(T0)
        else:
            flow = coolant.mdot * coolant.cp / frac  # W/K
            gs, gt = float(G.sum()), float(np.dot(G, T_nodes))
            b = 0.0
            if holdup_kg > 0 and state["t"] is not None and t > state["t"]:
                b = holdup_kg * coolant.cp / (t - state["t"])
            Tc_old = state["Tc"] if state["Tc"] is not None else 0.0
            Tc = (b * Tc_old + flow * T0 + gt) / (b + flow + gs)
        state["t"], state["Tc"] = t, Tc
        return Tc

    return T


# ---------------------------------------------------------------------------
# v0.11.1: the cold. In a study colder than the warm-to temperature the pack keeps its heat: the liquid loop
# bypasses the radiator until the coolant passes ``cool_from_C`` (a thermostat valve) and the fans stay off until
# the cell does, instead of chilling a cold pack with the ambient. A heater, if the design has one, runs while the
# cell is below ``heat_to_C`` during the duty: a coolant heater in the loop (liquid designs, limited to its power
# and to ``heater_max_C`` at its outlet) or film heaters on the cells (air and sealed designs, their heat spread
# through the cell). ASSUMPTIONS, all overridable: 2 K of hysteresis; the valve and the fans at 30 degC; the
# coolant heater's outlet at most 40 degC; the loop's coolant outside the modules (1.5 kg in a 60 kWh pack,
# PackHardware.loop_coolant_kg) shared out per cell; heaters turn all their electricity into heat.
# ---------------------------------------------------------------------------

HEAT_BAND_K = 2.0


@dataclass(frozen=True)
class Cold:
    """How a pack keeps warm in a cold study (v0.11.1); per cell, as everything here."""

    heater_W: float = 0.0  # per cell; 0: no heater
    heater_kind: str = "coolant"  # "coolant" (liquid designs) or "film" (air and sealed)
    heat_to_C: float = 10.0
    until_s: float = math.inf  # heaters run only during the duty
    cool_from_C: float = 30.0
    heater_max_C: float = 40.0
    loop_coolant_kg: float = 0.0  # per cell, in the loop outside the modules
    # (t, on) of another cell's heater to follow: in a pack one controller switches every heater, so the inlet
    # and edge cells' runs replay the outlet cell's. None: decide from this cell's temperature.
    schedule: tuple[tuple[float, ...], tuple[bool, ...]] | None = None

    def __post_init__(self) -> None:
        if self.heater_kind not in ("coolant", "film"):
            raise ValueError("heater_kind must be 'coolant' or 'film'")
        if self.heater_W < 0 or self.loop_coolant_kg < 0:
            raise ValueError("heater power and loop coolant must be >= 0")


class ColdState:
    """One run's controller and record (v0.11.1): the heater and fans by step."""

    def __init__(self, cold: Cold):
        self.cold = cold
        self.T_cell: float | None = None  # K, the cell's mean, as the load last saw it
        self._heat = False
        self._fan = False
        self.t: list[float] = []  # each step's start
        self.on: list[bool] = []  # the heater asked to run
        self.P_W: list[float] = []  # heat the heater delivered
        self.fan: list[bool] = []  # air designs: the fans ran
        if cold.schedule is not None:
            self._sched_t = np.asarray(cold.schedule[0], float)
            self._sched_on = np.asarray(cold.schedule[1], bool)

    def heater_on(self, t: float) -> bool:
        c = self.cold
        if c.heater_W <= 0 or t >= c.until_s:
            on = False
        elif c.schedule is not None:
            k = int(np.searchsorted(self._sched_t, t, side="right")) - 1
            on = bool(self._sched_on[k]) if k >= 0 else False
        elif self.T_cell is None:
            on = False
        else:
            T_C = self.T_cell - KELVIN
            self._heat = T_C < c.heat_to_C if self._heat else T_C < c.heat_to_C - HEAT_BAND_K
            on = self._heat
        return on

    def fan_on(self) -> bool:
        if self.T_cell is None:
            return False
        T_C = self.T_cell - KELVIN
        c = self.cold.cool_from_C
        self._fan = T_C > c - HEAT_BAND_K if self._fan else T_C >= c
        return self._fan

    def record(self, t: float, on: bool, P_W: float, fan: bool = False) -> None:
        self.t.append(float(t))
        self.on.append(bool(on))
        self.P_W.append(float(P_W))
        self.fan.append(bool(fan))

    @property
    def schedule(self) -> tuple[tuple[float, ...], tuple[bool, ...]]:
        """This run's heater, for the other cells to follow."""
        return tuple(self.t), tuple(self.on)

    def energy_Wh(self, until_s: float | None = None, mask=None) -> float:
        """Heat delivered [Wh per cell], up to ``until_s``; ``mask(t)`` picks the steps to count."""
        if not self.t:
            return 0.0
        t = np.asarray(self.t)
        dt = np.diff(t, append=t[-1] + (t[-1] - t[-2] if t.size > 1 else 0.0))
        keep = np.ones(t.size, bool) if until_s is None else t < until_s
        if mask is not None:
            keep &= np.asarray([bool(mask(x)) for x in t])
        return float(np.sum(np.asarray(self.P_W) * dt * keep)) / 3600.0

    def fan_time_s(self, until_s: float | None = None) -> float:
        if not self.t:
            return 0.0
        t = np.asarray(self.t)
        dt = np.diff(t, append=t[-1] + (t[-1] - t[-2] if t.size > 1 else 0.0))
        keep = np.ones(t.size, bool) if until_s is None else t < until_s
        return float(np.sum(dt * keep * np.asarray(self.fan)))


class ColdLoad:
    """The cell's electrical load, telling the cold controller the cell's temperature each step, and adding a film
    heater's heat (spread through the cell, as its own heat is) (v0.11.1)."""

    def __init__(self, load, state: ColdState, air: bool):
        self._load, self._state, self._air = load, state, air

    def power(self, t: float, dt: float, T_cell: float) -> float:
        st = self._state
        st.T_cell = T_cell
        q = self._load.power(t, dt, T_cell)
        if st.cold.heater_kind == "film":
            on = st.heater_on(t)
            P = st.cold.heater_W if on else 0.0
            st.record(t, on, P, st.fan_on() if self._air else False)
            return q + P
        if self._air:  # air design without a film heater (no heater)
            st.record(t, False, 0.0, st.fan_on())
        return q

    def __getattr__(self, name):
        return getattr(self._load, name)


def _gated_air(inner, state: ColdState):
    """Air with the fans stopped while the cell is cool (v0.11.1): no heat moves through the gap then."""

    def T(t: float, T_nodes: np.ndarray, G: np.ndarray) -> float:
        if state.fan and state.fan[-1]:
            return inner(t, T_nodes, G)
        gs = float(G.sum())
        return float(np.dot(G, T_nodes) / gs) if gs > 0 else float(T_nodes[-1])

    return T


def _cold_loop_temperature(coolant, position: str, holdup_kg: float, state: ColdState, T_amb: float):
    """Coolant at this cell in a cold study (v0.11.1): the loop's coolant (inlet) is a node of its own with the
    loop's heat capacity, warmed by the coolant heater and by heat coming back from the cells, and the radiator
    only takes heat once the coolant passes ``cool_from_C``.

        M_loop cp dT_in/dt = P_heater - Q_cell

    with Q_cell the heat this cell takes from the coolant (every cell of the path taking the same), solved
    implicitly with the cell's channel balance of ``_coolant_temperature``.
    """
    frac = {"outlet": 1.0, "inlet": 0.0, "mean": 0.5}[position]
    c = state.cold
    cp = coolant.cp
    T_open, T_max = c.cool_from_C + KELVIN, c.heater_max_C + KELVIN
    st = {"t": None, "Tc": None, "Tin": T_amb}

    def T(t: float, T_nodes: np.ndarray, G: np.ndarray) -> float:
        dt = t - st["t"] if st["t"] is not None else 0.0
        gs, gt = float(G.sum()), float(np.dot(G, T_nodes))
        if frac == 0.0:
            alpha, beta = 1.0, 0.0
        else:
            flow = coolant.mdot * cp / frac
            b = holdup_kg * cp / dt if (holdup_kg > 0 and dt > 0) else 0.0
            Tc_old = st["Tc"] if st["Tc"] is not None else st["Tin"]
            den = b + flow + gs
            alpha, beta = flow / den, (b * Tc_old + gt) / den
        on = state.heater_on(t) if c.heater_kind == "coolant" else False
        P = c.heater_W if on else 0.0
        Tin_old = st["Tin"]
        if dt > 0:
            m = c.loop_coolant_kg * cp / dt
            k = gs * alpha  # Q_cell = k T_in + gs beta - gt
            if m + k > 0:
                Tin = (m * Tin_old + P - gs * beta + gt) / (m + k)
                if P > 0 and Tin > T_max:  # the heater holds its outlet at T_max
                    Tin = T_max
                    P = min(max((m + k) * T_max - m * Tin_old + gs * beta - gt, 0.0), c.heater_W)
                if P == 0.0 and Tin > max(T_open, T_amb):  # the radiator valve opens
                    Tin = max(T_open, T_amb)
            else:
                Tin = Tin_old
        else:
            Tin, P = Tin_old, 0.0
        Tc = alpha * Tin + beta
        if c.heater_kind == "coolant":
            state.record(t, on, P)
        st["t"], st["Tc"], st["Tin"] = t, Tc, Tin
        return Tc

    return T


def simulate_module(
    cell: Cell,
    module: Module,
    profile: CurrentProfile,
    duration: float,
    T_ambient_C: float = 25.0,
    *,
    position: str = "outlet",
    soc0: float = 1.0,
    soc_limits: tuple[float, float] = (0.0, 1.0),
    base: Params | None = None,
    entropic: bool = True,
    edge: bool = False,
    coolant_mass: bool = True,
    nz: int = 16,
    n_theta: int = 12,
    dr_mm: float = 0.1,
    electrical_dt: float | None = None,
    exact_volumes: bool = True,
    charger: bool = False,
    regen: bool = False,
    cold: Cold | None = None,
) -> ModuleResult:
    """Simulate one cell of the module (the coolant-outlet cell by default).

    ``edge=True`` puts the cell on the module wall: a share of its boundary
    exchanges heat with ambient through ``module.wall``. ``coolant_mass``
    gives the liquid coolant its heat capacity (the coolant held in the cell's
    share of the channel); False reproduces the steady balance of v0.4.6.
    Bottom plates are solved on a radius x height grid with ``nz`` layers
    (``nz=0``: the v0.4.7 radial model with a quasi-steady axial estimate).
    Side ribbons are solved on a radius x angle grid with ``n_theta`` slices
    over half the circumference (``n_theta=0``: the radial model with the
    contact spread evenly round the can). ``dr_mm`` is the radial spacing;
    ``electrical_dt`` caps the cell model's step inside a longer thermal step;
    ``exact_volumes`` gives each region its exact volume on a coarse mesh.
    ``cold`` (v0.11.1): run as a cold study, with this design's heater (see ``Cold``).
    """
    if cell.is_flat and isinstance(module.cooling, SideRibbon):
        raise ValueError(f"{cell.name} is a flat cell: a side ribbon is for cans (use fins between flat cells)")
    T_amb = T_ambient_C + KELVIN
    base = (base or Params()).with_(T_initial=T_amb)
    P = module_params(cell, module, base, dr_mm=dr_mm, exact_volumes=exact_volumes)
    L = cell.height
    cooling = module.cooling
    sinks: list[Sink] = []
    h_outer = 0.0
    cold_state = ColdState(cold) if cold is not None else None
    if cold is not None and isinstance(cooling, AirFlow) and not cooling.track_rise:
        raise ValueError("a cold study needs air that tracks its rise (track_rise=True)")
    if isinstance(cooling, AirFlow):
        h_air = cooling.h_contact(cell, module.layout, T_ambient_C)
        if cooling.track_rise:
            area = cell.surface_area

            def G_air(grid, params, h=h_air, area=area):
                G = np.zeros(grid.r.size)
                # Half-cell conduction to the can surface in series with convection,
                # as for the outer boundary of the bare-cell model.
                k_out = cell.k_radial
                G[-1] = area / (grid.dr / (2.0 * k_out) + 1.0 / h)
                return G

            T_air = _coolant_temperature(T_amb, cooling, position)
            sinks.append(Sink(G_air, _gated_air(T_air, cold_state) if cold_state else T_air, "coolant"))
        else:
            h_outer = h_air
    elif isinstance(cooling, (BottomPlate, SideRibbon)):
        c = cooling.coolant
        holdup = coolant_holdup_kg(cell, module) if coolant_mass else 0.0
        if cold_state is not None:
            T_sink = _cold_loop_temperature(c, position, holdup, cold_state, T_amb)
        else:
            T_sink = _coolant_temperature(lambda t, c=c: c.inlet_K(t, T_amb), c, position, holdup)
        R_path = cooling.R_joint + 1.0 / cooling.h_contact(cell, module.layout, c.property_T_C(T_amb))
        if isinstance(cooling, BottomPlate):
            k_fill = P.pcm.k_along or P.pcm.k
            R_roll = cooling.end_resistance(cell)

            def G_bottom(grid, params, R_end=R_roll, R_path=R_path):
                k_ax = np.where(grid.region == CELL, cell.k_axial, k_fill)
                R_e = np.where(grid.region == CELL, R_end, 0.0)
                g = 1.0 / (L * L / (3.0 * k_ax) + L * (R_e + R_path))
                return grid.volume * g

            sinks.append(Sink(G_bottom, T_sink, "coolant"))
        else:

            def G_ribbon(grid, params, f=cooling.contact_fraction, hf=cooling.tube.height_fraction, R_path=R_path):
                G = np.zeros(grid.r.size)
                i = int(np.flatnonzero(grid.region == CELL)[-1])
                # Bonded area: a share of the circumference over the ribbon's height.
                G[i] = f * 2.0 * math.pi * cell.radius * hf * L / R_path
                return G

            sinks.append(Sink(G_ribbon, T_sink, "coolant"))
    if edge and module.wall.fraction > 0 and module.wall.U > 0:
        k_out = P.pcm.k if (module.filler is not None or isinstance(cooling, FinPlates)) else cell.k_radial
        area = _wall_perimeter(cell, module) * L

        def G_wall(grid, params, area=area, U=module.wall.U, k_out=k_out):
            G = np.zeros(grid.r.size)
            G[-1] = area / (grid.dr / (2.0 * k_out) + 1.0 / U)
            return G

        sinks.append(Sink(G_wall, T_amb, "wall"))
    load = ElectroThermalLoad(
        cell,
        profile,
        soc0=soc0,
        soc_limits=soc_limits,
        entropic=entropic,
        max_substep=electrical_dt,
        charger=charger,
        regen=regen,
    )
    if cold_state is not None:
        load = ColdLoad(load, cold_state, air=isinstance(cooling, AirFlow))
    if isinstance(cooling, BottomPlate) and nz > 0:
        # Full radius x height field (v0.4.8): replaces the quasi-steady axial estimate.
        from .model2d import Axial, simulate_2d

        R_film = cooling.R_joint + 1.0 / cooling.h_contact(cell, module.layout, cooling.coolant.property_T_C(T_amb))
        axial = Axial(nz, cell.k_axial, cooling.end_resistance(cell) + R_film, R_film)
        wall = None
        if edge:
            wall = (_wall_perimeter(cell, module), module.wall.U)
        res, T_top = simulate_2d(P, axial, duration, load, T_sink, T_amb, wall)
        T_coolant = res.T_sinks["coolant"].copy()
        T_coolant[0] = T_coolant[1] if T_coolant.size > 1 else T_coolant[0]
        dT_axial = np.zeros_like(res.t)  # dT_cell already spans radius and height
        return ModuleResult(
            cell,
            module,
            position,
            res,
            load,
            T_amb,
            T_coolant,
            res.Q_sinks["coolant"],
            res.T_max.copy(),
            dT_axial,
            edge,
            cold_state,
        )
    if isinstance(cooling, SideRibbon) and n_theta > 0:
        # Radius x angle field (v0.4.9): the ribbon cools a strip of the can.
        from .model2d import Strip, simulate_rtheta

        strip = Strip(n_theta=n_theta, k_inplane_cell=cell.k_axial)
        R_film = cooling.R_joint + 1.0 / cooling.h_contact(cell, module.layout, cooling.coolant.property_T_C(T_amb))
        wall = None
        if edge:
            wall = (module.wall.fraction * 2.0 * math.pi * module.layout.unit_radius(cell), module.wall.U)
        res, _ = simulate_rtheta(
            P,
            strip,
            cooling.contact_fraction,
            1.0 / R_film,
            cooling.tube.height_fraction * L,
            duration,
            load,
            T_sink,
            T_amb,
            wall,
        )
        T_coolant = res.T_sinks["coolant"].copy()
        T_coolant[0] = T_coolant[1] if T_coolant.size > 1 else T_coolant[0]
        return ModuleResult(
            cell,
            module,
            position,
            res,
            load,
            T_amb,
            T_coolant,
            res.Q_sinks["coolant"],
            res.T_max.copy(),
            np.zeros_like(res.t),
            edge,
            cold_state,
        )
    res = simulate(P, duration=duration, h=h_outer, T_env=T_amb, load=load, sinks=sinks)

    T_coolant = res.T_sinks.get("coolant") if sinks else None
    Q_coolant = res.Q_sinks.get("coolant") if sinks else None
    if T_coolant is not None:
        T_coolant = T_coolant.copy()
        T_coolant[0] = T_coolant[1] if T_coolant.size > 1 else T_coolant[0]
    if isinstance(cooling, BottomPlate):
        # Quasi-steady axial profile for uniform generation q with a cooled base:
        # top - mean = q L^2/(6k), top - bottom = q L^2/(2k). The heat that
        # must run down the roll is at most what the cell generates and at
        # most what reaches the coolant (the rest is stored in the cell and
        # PCM), so q uses the smaller of the two. Still an upper bound: part
        # of the coolant heat comes through the filler, not the roll.
        V_cell = cell.volume
        Q_down = np.minimum(np.maximum(res.heat_W, 0.0), np.maximum(Q_coolant, 0.0))
        q = Q_down / V_cell
        dT_axial = q * L * L / (2.0 * cell.k_axial)
        T_top = res.T_max + q * L * L / (6.0 * cell.k_axial)
    else:
        dT_axial = np.zeros_like(res.t)
        T_top = res.T_max.copy()
    return ModuleResult(cell, module, position, res, load, T_amb, T_coolant, Q_coolant, T_top, dT_axial, edge, cold_state)


def _wall_perimeter(cell: Cell, module: Module) -> float:
    """The width of a cell's share that faces the module wall, per metre of height [m].

    A can on the edge: ``wall.fraction`` of its share's circle. A flat cell at the end of
    its stack (v0.7.1): one of its two faces, whatever the fraction.
    """
    if cell.is_flat:
        return cell.width
    return module.wall.fraction * 2.0 * math.pi * module.layout.unit_radius(cell)


def module_mass_per_cell_kg(cell: Cell, module: Module) -> float:
    """Filler mass per cell (gap volume x density); cooling hardware excluded.

    A side ribbon and its bonds sit in the gap, so their volume holds no filler.
    """
    if module.filler is None:
        return 0.0
    vol = (module.layout.area_per_cell(cell) - cell.base_area) * cell.height
    c = module.cooling
    if isinstance(c, SideRibbon):
        g = c.tube
        length = module.layout.pitch(cell) * g.weave_factor / g.rows_per_ribbon
        vol -= g.thickness_mm * 1e-3 * g.height_fraction * cell.height * length
        vol -= (
            c.contact_fraction
            * 2.0
            * math.pi
            * cell.radius
            * g.height_fraction
            * cell.height
            * c.tim.bond_line_mm
            * 1e-3
        )
    return get_pcm(module.filler).rho * max(vol, 0.0)


def pcm_volume_fraction(cell: Cell, module: Module) -> float:
    return 1.0 - cell.base_area / module.layout.area_per_cell(cell)


__all__ = [
    "PCM_REGION",
    "RESOLUTIONS",
    "AirFlow",
    "BottomPlate",
    "Chiller",
    "Coolant",
    "Interface",
    "Layout",
    "Module",
    "ModuleResult",
    "PlateGeometry",
    "Resolution",
    "RibbonGeometry",
    "SideRibbon",
    "Wall",
    "compare_modules",
    "coolant_holdup_kg",
    "module_mass_per_cell_kg",
    "module_params",
    "pcm_volume_fraction",
    "simulate_module",
]


@dataclass(frozen=True)
class Resolution:
    """Numerical resolution of a module study.

    dt            thermal time step [s]
    electrical_dt longest step of the cell's electrical model inside a thermal
                  step [s] (None: the thermal step)
    dr_mm         radial spacing; nz plate layers; n_theta ribbon slices
    exact_volumes scale each region to its exact volume (needed on a coarse mesh)
    """

    name: str
    dt: float
    electrical_dt: float | None
    dr_mm: float
    nz: int
    n_theta: int
    exact_volumes: bool = False


# "normal" is the resolution every result up to v0.4.13 used. "fast" is about
# ten times quicker for a small accuracy cost (see docs/FAST_MODE.md).
RESOLUTIONS = {
    "normal": Resolution("normal", dt=2.0, electrical_dt=None, dr_mm=0.1, nz=16, n_theta=12, exact_volumes=True),
    "fast": Resolution("fast", dt=5.0, electrical_dt=2.0, dr_mm=0.3, nz=12, n_theta=8, exact_volumes=True),
}


def compare_modules(
    cell: Cell,
    modules: list[Module],
    duty,
    T_ambient_C: float = 25.0,
    dt: float | None = None,
    edge: bool = False,
    mode: str = "normal",
) -> list[dict]:
    """Inlet and outlet cell of each module design for one duty cycle (a design.DutyCycle).

    ``edge=True`` runs the cells on the module wall instead of interior cells.
    ``mode`` picks the numerical resolution (RESOLUTIONS); ``dt`` overrides its step.
    """
    from dataclasses import replace as _replace

    if mode not in RESOLUTIONS:
        raise ValueError(f"Unknown mode {mode!r}; choose from {', '.join(RESOLUTIONS)}")
    res_ = RESOLUTIONS[mode]
    dt = res_.dt if dt is None else dt
    base = Params()
    base = base.with_(solver=_replace(base.solver, dt=dt, store_every=max(1, int(60 / dt))))
    duration = duty.event_duration()
    rows = []
    for m in modules:
        out = {
            "module": m.describe(),
            "cooling": m.cooling.name if m.cooling else "none",
            "filler": m.filler or "air",
            "gap_mm": m.layout.gap_mm,
        }
        runs = {}
        for pos in ("inlet", "outlet"):
            r = runs[pos] = simulate_module(
                cell,
                m,
                duty.profile(cell),
                duration,
                T_ambient_C,
                position=pos,
                soc0=duty.soc0,
                soc_limits=duty.soc_limits,
                base=base,
                edge=edge,
                dr_mm=res_.dr_mm,
                nz=res_.nz,
                n_theta=res_.n_theta,
                electrical_dt=res_.electrical_dt,
                exact_volumes=res_.exact_volumes,
            )
            out[f"T_peak_{pos}_C"] = r.T_peak_C
            out[f"dT_cell_{pos}_K"] = r.dT_cell_max
            if pos == "outlet":
                out["coolant_rise_max_K"] = _coolant_rise_max(r)
                out["pump_mW_per_cell"] = 1e3 * r.pump_W_per_cell
                out["filler_g_per_cell"] = 1e3 * module_mass_per_cell_kg(cell, m)
                out["filler_mass_pct"] = 100 * module_mass_per_cell_kg(cell, m) / cell.mass
        # At the same moment (v0.6.15.1), not the difference of the two peaks.
        out["cell_to_cell_K"] = _same_moment_spread(runs["outlet"], runs["inlet"])
        rows.append(out)
    return rows


def _same_moment_spread(hot: ModuleResult, cold: ModuleResult) -> float:
    """Largest difference between two cells' peak temperatures at the same time [K]."""
    t = hot.res.t[hot.res.t <= cold.res.t[-1] + 1e-9]
    T_hot = np.interp(t, hot.res.t, hot.res.T_max)
    return float(np.max(np.abs(T_hot - np.interp(t, cold.res.t, cold.res.T_max))))


def _coolant_rise_max(r: ModuleResult) -> float:
    """Largest coolant temperature above its inlet at this cell [K]."""
    c = r.module.cooling
    if r.T_coolant is None:
        return 0.0
    t = r.res.t
    if isinstance(c, (BottomPlate, SideRibbon)):
        T_in = np.array([c.coolant.inlet_K(x, r.T_ambient) for x in t])
    else:
        T_in = np.full(t.size, r.T_ambient)
    return float(np.max(r.T_coolant - T_in))
