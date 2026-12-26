# Cost per pack (from v0.11.0)

Every design in a module study gets a cost: what its cooling parts cost for the whole pack, and what its fans, pumps and chiller cost to run over the years of the battery-life estimate. Each is a **low–high range in pounds**, never a single number, because the public prices behind it are thin in places. Where no public price was found, the range is a labelled assumption and kept wide.

Use it to compare designs within a study. It is not a quote: real prices depend on volume, supplier and design, and a study file can replace any price (`options.prices`, below).

## What is counted

| Part | Priced from | Notes |
|---|---|---|
| Aluminium | the cold plate, ribbon or fin plates' mass (the mass model's) | per kg, formed |
| Coolant | the coolant held in the module's channels | 50/50 glycol and water |
| Interface | the gap filler or bond between cells and the cooling | per kg |
| Filler | the PCM, PCM-graphite composite or foam between the cells | per kg |
| Pack units | the liquid loop (pump, heat exchanger, valves), the air system (fan, plenum, ducts) or the chiller additions | per pack |
| Heater | a cold study's heater (v0.11.1, [COLD.md](COLD.md)): in the coolant for liquid designs, film on the cells otherwise | per kW |
| Running | fan, pump and chiller energy of the duty, once a day for `life_years` | per kWh |

Not counted: the cells, the module and pack housing, assembly labour and the compressor, which the cabin's air conditioning shares (as in the mass model). With `life_years: 0` there is no running cost.

The running cost repeats the study's duty once a day, as the battery-life estimate does, and charges only the energy until the pack is ready again (the same energy as the running-energy column). A hot-day study makes every day hot, so like the life estimate it is pessimistic as an absolute figure.

## The prices

Pounds; dollar and euro figures converted at the Bank of England December 2026 averages to date (£0.7687 per US dollar, £0.8340 per euro). BatPaC's figures are 2022 dollars, not adjusted for inflation.

| Name | Low | High | Source |
|---|---|---|---|
| `aluminium_kg` | £2.20/kg | £11/kg | Low: raw aluminium, LME cash price in December 2026 (about $2,720–3,000 per tonne). High: **assumption**, five times raw for forming, brazing and scrap. No public cost for a made cold plate was found. |
| `coolant_kg` | £0.44/kg | £2.00/kg | Low: monoethylene glycol at the December 2026 West European contract price (€1,050 per tonne, Wood Mackenzie), half the mix by mass. High: **assumption**, inhibited ready-mixed coolant. |
| `interface_kg` | £8.30/kg | £15/kg | Low: thermal gap filler at about €10/kg (Atlas Copco). High: **assumption**, premium silicone fillers. |
| `pcm_kg` | £1.16/kg | £10/kg | Low: commodity fully refined paraffin wax, Europe, April 2026 ($1,510 per tonne, Intratec); that is 58–60 °C wax, and the low-melting grades a battery uses cost more. High: **assumption**; commercial grades (Rubitherm, PLUSS) publish no price, and £10/kg sits inside ORNL's range for single-chain paraffins ($15–500 per kWh of latent heat, about £0.80–26/kg at 244 kJ/kg). |
| `graphite_kg` | £3.20/kg | £15/kg | The 10 % expanded graphite in a `-EG` composite. Low: high-expansion flake graphite ($4,200–4,800 per tonne, market reports). High: **assumption**, expanded graphite itself has no public bulk price. The 4 % LDPE is charged at the paraffin price. |
| `foam_kg` | £5/kg | £20/kg | **Assumption**: microcellular polyurethane pads; no public bulk price was found. |
| `liquid_loop_pack` | £23 | £92 | BatPaC v5.0 (Argonne, 2022): coolant system per pack (coolant, pump, heat exchanger, valving), $30 at 0.5 kW to $120 at 3 kW. |
| `chiller_pack` | £15 | £61 | BatPaC: air-conditioning additions $20–40 at the low end; the high end adds the step from a 3 kW to a 6 kW coolant system ($80 more), as fast charging needs. |
| `heater_coolant_kW` | £15/kW | £40/kW | From v0.11.1. Low: BatPaC's heating system, about $20 a pack for its default 1 kW heater (the manual's table reads unclearly in extraction, so treat it as approximate). High: **assumption**, an automotive high-voltage coolant heater. |
| `heater_film_kW` | £10/kW | £60/kW | From v0.11.1. **Assumption**: silicone-rubber film heaters on the cells; no public high-volume price was found. |
| `air_system_pack` | £20 | £60 | **Assumption**: fan, plenum and ducts; no public high-volume price was found. |
| `electricity_kWh` | 6.5 p/kWh | 32.69 p/kWh | Low: overnight EV tariffs (6.5–7.9 p/kWh, Fleet News). High: the Ofgem price cap for January–March 2027 (32.69 p/kWh, Direct Debit). Set your own with `options.electricity_p_kWh`. |

Where the ranges are wide, it says so about the evidence, not the model. The parts with the weakest public prices are the made cold plate, the commercial PCM grades and the air system. A PCM's range runs almost nine to one, so a PCM design's cost is the least certain of all; compare PCM designs with each other at your supplier's price.

### Your own prices

Any price above can be replaced in the study file, by name, with one number or `[low, high]`:

```yaml
options:
  electricity_p_kWh: 24.5           # one price; or [7, 24.5]
  prices:
    aluminium_kg: [4, 7]            # your cold-plate supplier's range
    pcm_kg: 6.5                     # a quote for your grade
    chiller_pack: [40, 70]
```

## In the results

| Column | Meaning |
|---|---|
| `cost_low_gbp`, `cost_high_gbp` | The parts for the pack, low and high |
| `cost_gbp` | The middle of that range |
| `cost_aluminium_gbp`, `cost_coolant_gbp`, `cost_interface_gbp`, `cost_filler_gbp`, `cost_pack_units_gbp`, `cost_heater_gbp` (v0.11.1) | Each part, the middle of its range |
| `running_kWh` | Fan, pump, chiller and (v0.11.1) heater energy over `running_years` (the study's `life_years`), for the pack |
| `running_low_gbp`, `running_high_gbp` | Its cost at the low and high electricity price |
| `lifetime_cost_low_gbp`, `lifetime_cost_high_gbp`, `lifetime_cost_gbp` | Parts plus running: low, high and the middle |

The site shows the parts and lifetime ranges on the pick cards and in the table, and the trade-off chart can put the parts cost across instead of the mass added. A search can minimise `cost` (the middle of the lifetime range). The three picks are unchanged: lightest, lowest energy and balanced.

## Found: the cheapest pack to own (v0.11.2)

The hot road trip, searched for the least lifetime cost against the least mass ([example](examples/m50_roadtrip_35c_cost_search.yaml); 171 designs simulated):

- **Cheapest found: a side ribbon at 0.03 g/s,** £80–300 over 8 years with £63–217 of parts. Below the grid's balanced pick (0.05 g/s, £87–336) and still passing at worst-case resistance. The grid's 0.02 g/s ribbon is cheaper again (£78–291) but fails that check.
- **Air gets cheap by opening the gap.** At 3.6 mm and 0.245 g/s the fans use about 1,060 kWh over 8 years, against 5,010 kWh for the grid's air pick (2 mm, 0.3 g/s): £89–405 instead of £346–1,699, for the same mass and more space (51 % added volume against 32 %).
- **The ranges overlap.** The ribbon is cheaper by the middle of each range, but either range covers most of the other, so at your own prices either can win. Put your quotes in `options.prices` before you choose on cost.

A search with `objectives: [mass, cost]` writes its files under its own name (`..._search_mass_cost_...`) from v0.11.2, so it doesn't overwrite a mass-and-energy search of the same study.

## Sources

- K. W. Knehr, J. J. Kubal, P. A. Nelson, S. Ahmed, *Battery Performance and Cost Modeling for Electric-Drive Vehicles: A Manual for BatPaC v5.0*, ANL-22/27, Argonne National Laboratory, July 2022. <https://publications.anl.gov/anlpubs/2022/07/176234.pdf>
- London Metal Exchange aluminium cash price, December 2026.
- Wood Mackenzie, MEG European contract prices conclude for December '26.
- Atlas Copco, thermal gap filler pricing remarks (Atlas Copco SCA).
- Intratec, paraffin wax prices, April 2026.
- K. Hirschey et al., review of phase-change material costs, Oak Ridge National Laboratory.
- Ofgem, energy price cap, 1 January to 31 March 2027.
- Fleet News, overnight EV tariffs, 2026.
- Bank of England exchange rates (via Pound Sterling Live), December 2026.
