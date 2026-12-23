"""Cost of the cooling system per pack, in pounds, as a low-high range (v0.11.0).

The parts are the ones :mod:`packtherm.hardware` weighs (aluminium, coolant,
interface, the pack-level loop / fan / chiller) plus the filler between the
cells, so a design's cost moves with the same geometry as its mass. On top of
the parts comes the running cost: the fan, pump and chiller energy of the
duty, repeated once a day (or once per duty, if longer) for ``life_years``,
at an electricity price.

What is counted: materials of the cooling parts and the pack-level cooling
units. What is not: the cells, the module and pack housing, assembly labour,
and the compressor, which the cabin air conditioning shares (as in the mass
model). From v0.11.1 a design's heater is counted too.

Every price below is a (low, high) pair in GBP with its source. Where no
public source was found the pair is marked ASSUMPTION, and the range is kept
wide rather than made to look precise. Dollar and euro figures are converted
at the Bank of England December 2026 averages to date: GBP 0.7687 per US
dollar and GBP 0.8340 per euro. BatPaC figures are 2022 US dollars and
are not adjusted for inflation, which makes their low end lower still.

Sources
-------
[BatPaC] Knehr, Kubal, Nelson, Ahmed. Battery Performance and Cost Modeling
    for Electric-Drive Vehicles (BatPaC v5.0), ANL-22/27, Argonne, 2022.
    Coolant-management system per pack (coolant, pump, heat exchanger,
    valving, added refrigerant): $30 at 0.5 kW, $80 at 1 kW, $120 at 3 kW,
    $200 at 6 kW (used for fast charging); air-conditioning additions $20-40;
    heaters 0.2 kg per kW, a 1 kW heater by default, its heating system about
    $20 a pack for an EV (Section 8.5, Table 9.3).
[LME] Aluminium cash price, December 2026: about $2,720-3,000 per tonne.
[WoodMac] MEG West European contract price, December 2026 settlement:
    EUR 1,050 per tonne.
[AtlasCopco] Thermal gap filler about EUR 10 per kg (Atlas Copco SCA).
[Wax] Fully refined paraffin wax, Europe, April 2026: $1,510 per tonne
    (Intratec). That is commodity 58-60 degC wax; the low-melting grades a
    battery uses are blends of narrower cuts and cost more.
[ORNL] Hirschey et al., review of PCM costs (ORNL): single-chain paraffins
    $15-500 per kWh of latent storage.
[Graphite] Natural flake graphite, high-expansion grades, $4,200-4,800 per
    tonne (market reports, 2026). Expanded graphite itself has no public
    bulk price; the high end is an assumption.
[Ofgem] Default tariff cap, 1 January - 31 March 2027: 32.69 p/kWh
    (Direct Debit). [FleetNews] Overnight EV tariffs 6.5-7.9 p/kWh.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, fields, replace

from .cells import Cell
from .hardware import PackHardware

USD = 0.7687  # GBP per US dollar, Bank of England December 2026 average to date
EUR = 0.8340  # GBP per euro, same
DAY_S = 86400.0
YEAR_DAYS = 365.25

# Composite PCM recipe (materials.composite_pcm, [Yu2023]): 86 % paraffin, 10 % EG, 4 % LDPE.
EG_FRACTION = 0.10


@dataclass(frozen=True)
class Prices:
    """(low, high) prices in GBP. Per kg unless the name says otherwise."""

    aluminium_kg: tuple[float, float] = (2.2, 11.0)
    coolant_kg: tuple[float, float] = (0.44, 2.0)
    interface_kg: tuple[float, float] = (8.3, 15.0)
    pcm_kg: tuple[float, float] = (1.16, 10.0)
    graphite_kg: tuple[float, float] = (3.2, 15.0)
    foam_kg: tuple[float, float] = (5.0, 20.0)
    liquid_loop_pack: tuple[float, float] = (30.0 * USD, 120.0 * USD)
    chiller_pack: tuple[float, float] = (20.0 * USD, 80.0 * USD)
    air_system_pack: tuple[float, float] = (20.0, 60.0)
    heater_coolant_kW: tuple[float, float] = (20.0 * USD, 40.0)  # v0.11.1
    heater_film_kW: tuple[float, float] = (10.0, 60.0)  # v0.11.1
    electricity_kWh: tuple[float, float] = (0.065, 0.3269)


PRICE_SOURCES: dict[str, str] = {
    "aluminium_kg": "low: raw aluminium [LME] at the BoE rate; high: ASSUMPTION, 5x raw for forming, "
    "brazing and scrap (no public cold-plate cost was found)",
    "coolant_kg": "low: MEG [WoodMac] at 50 % in water; high: ASSUMPTION, inhibited ready-mixed coolant",
    "interface_kg": "low: gap filler about EUR 10/kg [AtlasCopco]; high: ASSUMPTION, premium silicone fillers",
    "pcm_kg": "low: commodity fully refined paraffin wax [Wax]; high: ASSUMPTION, a commercial PCM grade "
    "(Rubitherm, PLUSS) has no public price, and GBP 10/kg sits inside the single-chain paraffin range "
    "[ORNL] (about GBP 0.8-26/kg at 244 kJ/kg)",
    "graphite_kg": "low: high-expansion flake graphite [Graphite]; high: ASSUMPTION, expanded graphite",
    "foam_kg": "ASSUMPTION: microcellular polyurethane pads; no public bulk price was found",
    "liquid_loop_pack": "coolant system per pack, 0.5-3 kW sizes [BatPaC]",
    "chiller_pack": "low: air-conditioning additions [BatPaC]; high: also the step from a 3 kW to a 6 kW "
    "coolant system, as fast charging needs [BatPaC]",
    "air_system_pack": "ASSUMPTION: fan, plenum and ducts; no public high-volume price was found",
    "heater_coolant_kW": "low: BatPaC's heating system, about $20 a pack for its default 1 kW heater [BatPaC] "
    "(the table's layout reads unclearly); high: ASSUMPTION, an automotive high-voltage coolant heater at GBP 40/kW",
    "heater_film_kW": "ASSUMPTION: silicone-rubber film heaters on the cells, GBP 10-60 per kW; "
    "no public high-volume price was found",
    "electricity_kWh": "low: overnight EV tariff 6.5 p/kWh [FleetNews]; high: Ofgem cap 32.69 p/kWh "
    "for January-March 2027 [Ofgem]",
}

PRICE_KEYS = tuple(f.name for f in fields(Prices))


def with_overrides(prices: Prices, overrides: dict) -> Prices:
    """Prices with some replaced: a number sets both ends, [low, high] sets each."""
    out = {}
    for k, v in overrides.items():
        if k not in PRICE_KEYS:
            raise ValueError(f"unknown price {k!r}; choose from {', '.join(PRICE_KEYS)}")
        pair = (v, v) if isinstance(v, (int, float)) else tuple(v)
        if len(pair) != 2 or not all(isinstance(x, (int, float)) and x >= 0 for x in pair) or pair[0] > pair[1]:
            raise ValueError(f"price {k} must be a number or [low, high] with 0 <= low <= high")
        out[k] = (float(pair[0]), float(pair[1]))
    return replace(prices, **out)


def filler_kg(name: str | None, prices: Prices) -> tuple[float, float]:
    """(low, high) GBP per kg of the filler between the cells."""
    if not name:
        return (0.0, 0.0)
    if name == "FOAM":
        return prices.foam_kg
    from .materials import PCM_LIBRARY

    if name.removesuffix("-EG") not in PCM_LIBRARY:
        raise ValueError(f"no price for filler {name!r}")
    p = prices.pcm_kg
    if not name.endswith("-EG"):
        return p
    # The LDPE share is charged at the paraffin price (it is a few percent, and cheaper than the grade).
    g = prices.graphite_kg
    return tuple((1.0 - EG_FRACTION) * a + EG_FRACTION * b for a, b in zip(p, g))


def pack_cost(
    cell: Cell,
    hw: dict,
    filler_mass_kg: float,
    filler: str | None,
    cooling_kind: str,
    chilled: bool,
    pack: PackHardware | None = None,
    prices: Prices | None = None,
    heater_kW: float = 0.0,
) -> dict[str, tuple[float, float]]:
    """Cooling system parts per pack [GBP], (low, high) each, and ``total``.

    ``hw`` is :func:`packtherm.hardware.hardware_mass_per_cell`'s result for the
    design (kg per cell); ``cooling_kind`` is "liquid", "air" or "none".
    ``heater_kW`` (v0.11.1): the design's heater, in the coolant for "liquid", film on the cells otherwise.
    """
    pack = pack or PackHardware()
    prices = prices or Prices()
    n = pack.cells(cell)

    def per_cell(kg: float, price: tuple[float, float]) -> tuple[float, float]:
        return (n * kg * price[0], n * kg * price[1])

    parts = {
        "aluminium": per_cell(hw["aluminium"], prices.aluminium_kg),
        "coolant": per_cell(hw["coolant"], prices.coolant_kg),
        "interface": per_cell(hw["interface"], prices.interface_kg),
        "filler": per_cell(filler_mass_kg, filler_kg(filler, prices)),
    }
    unit = {"liquid": prices.liquid_loop_pack, "air": prices.air_system_pack}.get(cooling_kind, (0.0, 0.0))
    if chilled:
        unit = (unit[0] + prices.chiller_pack[0], unit[1] + prices.chiller_pack[1])
    parts["pack_units"] = unit
    per_kW = prices.heater_coolant_kW if cooling_kind == "liquid" else prices.heater_film_kW
    parts["heater"] = (heater_kW * per_kW[0], heater_kW * per_kW[1])
    parts["total"] = (sum(v[0] for v in parts.values()), sum(v[1] for v in parts.values()))
    return parts


def repeats_per_year(duty_s: float) -> float:
    """How often the duty runs in a year: once a day, or once per whole number of days if longer."""
    period_days = max(1, math.ceil(max(duty_s, 0.0) / DAY_S - 1e-9))
    return YEAR_DAYS / period_days


def running_cost(
    aux_Wh_per_cell: float, n_cells: float, duty_s: float, years: float, prices: Prices | None = None
) -> tuple[float, tuple[float, float]]:
    """Lifetime fan/pump/chiller energy per pack [kWh] and its cost (low, high) [GBP]."""
    prices = prices or Prices()
    kWh = aux_Wh_per_cell * n_cells * repeats_per_year(duty_s) * years / 1e3
    return kWh, (kWh * prices.electricity_kWh[0], kWh * prices.electricity_kWh[1])


def mid(pair: tuple[float, float]) -> float:
    return 0.5 * (pair[0] + pair[1])


__all__ = [
    "EUR",
    "PRICE_KEYS",
    "PRICE_SOURCES",
    "USD",
    "Prices",
    "filler_kg",
    "mid",
    "pack_cost",
    "repeats_per_year",
    "running_cost",
    "with_overrides",
]
