# The cold (from v0.11.1)

PackTherm could already run a study in the cold: set `ambient_C` below zero and the pack starts soaked at that temperature, with the cells' resistance rising as fitted and the charger holding the current back where each cell's charge map forbids it (most cells must not be charged below 0 °C). What it could not do was warm the pack. A cold study can now try heaters, and the pack keeps its heat as a real one does.

## A cold study

A study is cold when `ambient_C` is below `options.heat_to_C` (10 °C by default). Then, for every design:

- **The pack keeps its heat.** The liquid loop bypasses the radiator until its coolant passes `options.cool_from_C` (30 °C), as a thermostat valve does, and the fans of an air design stay off until the cell passes it. A warm study keeps the radiator and fans on throughout, as before. Without this, a cold study would chill a cold pack with the ambient air or coolant.
- **The loop's coolant has its own heat capacity:** the coolant outside the modules (1.5 kg in a 60 kWh pack, half the liquid loop's 3 kg; an assumption, `PackHardware.loop_coolant_kg`), warmed by the heater and by the heat coming back from the cells.
- **Recovery is reported, not required.** "Ready again" means cooled back towards ambient, and in the cold a pack that stays warm is the point.
- **A new limit, `cold`:** a design fails if any modelled cell is discharged below its datasheet's lower discharge limit (−20 °C for the library's NMC cells).

The charge map was already in force, and stays so: a design whose cells are too cold to charge fails `not charged` when more than 1 % of the charge is left undone, and `charge_held_min` and `charge_late_min` say how long the charger held back and how late it finished.

## Heaters

`design_space.heaters_kW` lists the heater powers to try, per pack (`[0]` by default: none). Each design is tried with each, so `[0, 3, 6]` triples the designs. A warm study ignores them, and says so in its notes.

- **Liquid designs** (bottom plate, side ribbon, fin plates) get an electric coolant heater in the loop. It is limited to its power, and holds its outlet at or below `options.heater_max_C` (40 °C).
- **Air and sealed designs** get film heaters on the cells. Their heat is spread through the cell, as the cell's own heat is: for the tens of minutes a warm-up takes, a cell evens out inside.
- **When:** while the cell is below `heat_to_C`, during the duty, with 2 K of hysteresis. The modelled outlet cell's temperature switches the heater, and the inlet and edge cells' heaters follow it, as one controller switches a whole pack.
- **Electricity:** all of it becomes heat. It counts in the running energy (`aux_energy_Wh`, and so the running-energy share, the picks, a search's `energy` and the cost), as does any braking the charge map refused (v0.11.3), and is reported on its own as `heater_Wh` per cell and `heating_kWh` for the pack.
- **From the grid:** energy spent before the duty (a pre-warm, below) or while charging is `heater_grid_Wh` and `heating_grid_kWh`; the rest came from the pack.
- **Mass:** 0.2 kg per kW for a coolant heater (BatPaC v5.0, Argonne), 1 kg per kW for film heaters (an assumption: silicone-rubber pads at about 1 kW per square metre of cell, 1 kg per square metre; no public figure was found).
- **Cost** ([COST.md](COST.md)): a coolant heater £15–40 per kW (the low end is BatPaC's heating system, about $20 a pack for its default 1 kW heater; the high end an assumption), film heaters £10–60 per kW (an assumption).

## Pre-warming on the plug

`duty.prewarm_min` opens the duty with that many minutes at rest on the plug, so a heater can warm the pack from the grid before it is driven or charged. It works with the constant, WLTC, road-trip and segments duties.

## A cold morning

The road trip's drive can now be shortened with `duty.soc_start` and `duty.soc_arrive`. From 15 % to 10 % it is a few minutes on the motorway, and then the rapid charge: the cold morning, when a pack soaked overnight reaches a charger still cold. The example is [`examples/cold/30t_cold_charge_m10c.yaml`](examples/cold/30t_cold_charge_m10c.yaml), on the Samsung 30T, a cell fitted to tests down to −23 °C. It and the cold commute below are presets on the site (v0.11.2).

## Found: a cold morning on the Samsung 30T

At −10 °C, a few minutes' drive and a rapid charge to 80 % (the example above, every default design with no heater, 3 kW and 6 kW):

- Without a heater, all 23 designs fail: the cells stay below 0 °C and 70 % of the charge is left undone.
- With 3 kW, all 23 pass. The picks are a sealed module with film heaters: 1.02 kWh of warming (0.69 kWh while charging), warm after 20 min, the charger holding back for 6 min while the cells warm. It adds 0.8 % to the cells' mass and £30–180 to the pack.
- At 6 kW the designs without PCM wait under a minute; with PCM, up to 4 min. PCM's heat capacity is more to warm: at 3 kW it waits 9–13 min against 6–7 without.
- A coolant heater warms a bottom plate's cells from the base: at 6 kW their in-cell spread is 4.1–4.3 K, near the 5 K limit, against 1.4–1.7 K for a side ribbon.

## Found: a cold commute on the Samsung 30T (v0.11.2, braking counted from v0.11.3)

Three WLTC cycles of city and suburban driving at −10 °C, no charging ([example](examples/cold/30t_cold_commute_m10c.yaml)), with no heater and with 3 kW:

- **Braking is the cost of a cold pack.** Below 0 °C the charge map refuses the braking current and the friction brakes take it: without a heater the pack takes back none of its 2.65 kWh of braking over the 90 minutes (`regen_lost_kWh`). The cells barely warm themselves (to −6.5 °C at most): at a commute's currents they make little heat.
- **A 3 kW heater pays for itself.** Without PCM it spends 1.62 kWh warming the cells (warm after 32 min), and the pack then takes back 2.21 kWh of braking, 82 % of what the drive offers (`regen_in_kWh`, `regen_recovered_pct`); 0.48 kWh is still refused before the cells are warm. Both are measured at the cell's terminals, so the energy taken back includes the losses of charging cold cells.
- **The picks credit it (v0.11.3).** Refused braking counts in the running energy, so the heated sealed pack is the lowest-energy pick: 14.4 % of the energy the cells move, against 21.1 % without a heater, and £429–2,185 over 8 years against £503–2,532. The balanced pick still has no heater, which costs 0.8 % of mass. In v0.11.2, before braking was counted, every pick had no heater.

## In the results

| Column | Meaning |
|---|---|
| `heater_kW` | The design's heater, per pack (0: none) |
| `heater_Wh`, `heater_grid_Wh` | Its heat, per cell: all of it, and the part from the grid |
| `heating_kWh`, `heating_grid_kWh` | The same for the pack |
| `warm_min` | Minutes from the start until the cell's mean first reached `heat_to_C`; blank if it never did |
| `T_low_discharging_C` | The coldest any modelled cell got while discharging |
| `regen_lost_Wh`, `regen_lost_kWh` | Braking energy the charge map refused (the friction brakes took it), per cell and for the pack (v0.11.2; at the cell's terminal voltage from v0.11.3). It counts in the running energy from v0.11.3 |
| `regen_in_Wh`, `regen_in_kWh`, `regen_recovered_pct` | Braking energy the cell took back at its terminals, and its share of the braking offered (taken back plus refused) (v0.11.3) |
| `mass_hw_heater_g`, `cost_heater_gbp` | The heater's mass per cell and cost per pack |

The site shows the heater, when the cells were warm, the warming energy and how long the charger held back on the pick cards, and the heater, warm-up time and warming energy in the table.

## What to trust

- **The cells' fits in the cold.** The Samsung 30T and LG HG2 were fitted to tests down to about −21 to −23 °C, the A123 and the Turnigy pouch to about −12 °C, and the CALB and the 280 Ah LFP only from 10–15 °C. A fitted cell run colder than its tests gets a warning in the results. The LG M50 has no such warning, but its cold is not measured either: its circuit was derived from a physics model at 25 down to −10 °C and scaled to measured pulses at 25 °C only. So the example uses the 30T.
- **Assumed numbers:** the thermostat and fan temperatures, the loop's coolant, the heater outlet limit and the film heaters' mass and price are assumptions, labelled above; all but the masses and prices can be set in the study file.
- **The charger follows the cell's mean temperature** (as since v0.7.4). While a cell warms, its coldest point can still be a degree or two below 0 °C when charging starts; the results warn when it is ("Charging at −1.6 degC, below the 0 degC limit").
- **The 30T in the cold** is its fit's weakest part: its voltage checks below 0 °C are 44–79 mV, against 13–28 mV from 40 to 0 °C ([BACKLOG.md](BACKLOG.md) items 6 and 7).
- **One controller per design.** The outlet cell's temperature switches every heater. A real pack switches on its coldest sensor, often an edge cell, so it may heat a little longer.
- **Refused braking is charged at the cell's terminal voltage** of the moment it was refused, and braking taken back is measured at the terminals, so it includes the losses of charging. Braking only happens on WLTC duties; the road trip drives at a steady speed.
- **No cabin.** A car warming its cabin draws from the same pack; that energy is not counted.
