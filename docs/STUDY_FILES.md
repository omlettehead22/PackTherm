# Study files

A study file describes a whole module design study in one YAML or JSON document. The command line, Python and (next) the API and web app all run the same document, so they cannot drift apart. `packtherm design --level module` builds the same document from its flags.

```bash
packtherm template --out study.yaml          # a commented file with every default
packtherm run study.yaml --out-dir results/  # results JSON, designs CSV, trade-off chart, picks chart
```

```python
from packtherm.study import load_study

run = load_study("study.yaml").run()
doc = run.to_json()  # the results document
run.write("results/")  # the same three files as packtherm run
```

The smallest valid study:

```yaml
packtherm_study: 1
cell: M50
duty: {type: constant, c_rate: 1.5}
```

The examples in [`docs/examples/`](examples/) (`m50_roadtrip_35c.yaml`, `m50_discharge_1.5c_25c.yaml`, `m50_wltc3_35c.yaml`) are the studies behind the README, and each sits next to its results.

## Rules

- `packtherm_study` (the format version, currently `1`), `cell` and `duty.type` are required. Everything else is optional; defaults are those of `packtherm design`.
- Problems are reported together before anything runs, each naming its field, for example `design_space.coolant_flows_g_s[1]: must be > 0, got 0`. Rejected:
  - unknown keys and keys a duty type does not use;
  - wrong types (`true` is not a number);
  - NaN and infinity;
  - out-of-range values;
  - unknown cells and fillers.
- YAML is read with a safe loader; JSON is accepted as it is (`.json` files are parsed as JSON).
- `null` means "use the model's own value" where a key allows it (for example `requirements.T_max_C`).

## Top level

| Key | Type | Default | Meaning |
|---|---|---|---|
| `packtherm_study` | integer | required | Format version: `1` |
| `name` | text | none | Optional label, echoed in the results |
| `cell` | text or mapping | required | A library cell from `packtherm cells` (M50, M50-LUMPED, MJ1, PF, case-insensitive), a cell file (`my_cell.yaml`, relative to the study file), or a definition written inline ([below](#user-defined-cells)) |
| `mode` | `normal` / `fast` | `normal` | Numerical resolution ([FAST_MODE.md](FAST_MODE.md)) |
| `ambient_C` | number | 25 | Ambient temperature; also the coolant's radiator inlet |

## User-defined cells

A cell described by its datasheet (a cylindrical one, or from v0.8.0 a [prismatic or pouch](#flat-cells-from-a-datasheet) one), inline under `cell:` or in its own file. A cell file works wherever a cell name does: `packtherm design my_cell.yaml ...`, `packtherm module my_cell.yaml ...`, and `cell: my_cell.yaml` in a study. A study's results carry the full definition. `packtherm cells my_cell.yaml` checks a file and shows the cell as PackTherm understands it, including its density, energy density, cold resistance rise and thermal properties.

```yaml
name: My 21700 cell
format: 21700
chemistry: NMC
capacity_Ah: 5.0
V_nominal: 3.6
mass_g: 69
DCIR_mOhm: 22
```

[`examples/user_cell_mj1.yaml`](examples/user_cell_mj1.yaml) is the LG MJ1 written this way; it gives exactly the library MJ1's results. [`examples/user_cell_lfp_26650.yaml`](examples/user_cell_lfp_26650.yaml) is an LFP power cell (Lithium Werks / A123 ANR26650M1-B) from its datasheet.

**Model.** The lumped resistance model, as for the library MJ1: heat from current and DC resistance, rising in the cold (Arrhenius) and at low charge, plus entropic heat. Since v0.6.11 it adds the slow losses a DC resistance misses (diffusion): under steady current they build over minutes to +88 % of the DC resistance (NMC and NCA; +160 % for LFP) and fade in rests, as tuned on the library's fitted cells. Without them a lumped model made 22–64 % of the fitted circuits' heat on a steady discharge; with them its heat is within −31 to +19 % of theirs (LFP −42 to +27 %) over steady, pulsed, drive and charge duties from −10 to 25 °C. Give the DC resistance over about 10 s (PackTherm's cells state theirs at 10 s, 1.5C, mid charge, 25 °C). There is no voltage model, so no voltage cut-off and no constant-voltage charge taper: a charge runs at constant current to its target. Results are labelled "user-defined, lumped DCIR" and are less accurate than the validated cells.

| Key | Default | Meaning |
|---|---|---|
| `name` | required | Label |
| `format` | none | `18650` (18.4 × 65.0 mm), `21700` (21.1 × 70.1), `26650` (26.2 × 65.2) or `4680` (46.0 × 80.0); give this or both sizes. Or `prismatic` or `pouch` (v0.8.0), with `thickness_mm`, `width_mm` and `height_mm` |
| `diameter_mm`, `height_mm` | from `format` | Can size; override the nominal size with the measured one. A flat cell's `height_mm` is required and it has no diameter |
| `thickness_mm`, `width_mm` | required for flat cells | A prismatic or pouch cell's thickness (across its layers, the thin side) and width (along the stack's floor), v0.8.0; `height_mm` is the body without its terminals |
| `tab_share` | 0.05 for flat cells | The share of the DC resistance in the tabs and terminals, whose heat goes in at the top of the cell (v0.7.3; flat cells only) |
| `charge_map` | none | The datasheet's charge map (v0.7.4): `[from °C, to °C, max C]` bands, `null` as max C for any current, no charging outside them; without one, a single band from `T_min_charge_C` to `T_max_charge_C` |
| `chemistry` | `NMC` | `NMC`: NMC/graphite jelly-roll properties and entropic heat (from the LG M50 data). `NCA`: the same jelly-roll properties, no entropic heat (published NCA profiles disagree). `LFP`: heat capacity 1100 J/kg·K, radial conductivity 0.35 W/m·K (about a third of NMC's), axial 31 W/m·K, all measured on whole cylindrical LFP cells, and graphite-dominated entropic heat; literature values, so lower confidence ([below](#lfp-cells)) |
| `capacity_Ah` | required | Rated capacity |
| `V_nominal` | required | Nominal voltage |
| `mass_g` | required | Mass, grams |
| `DCIR_mOhm` | required | **DC** resistance at 25 °C, mid charge, milliohms. Many datasheets give only the 1 kHz AC impedance, which is lower (A123's 26650 datasheet: 8 mΩ AC against 10 mΩ DC); using it under-predicts heat. If that is all you have, raise it, and say so in `source` |
| `DCIR_max_mOhm` | `DCIR_mOhm` | Datasheet maximum; the worst-case re-check uses it plus `options.r_margin` |
| `max_discharge_A`, `max_charge_A` | none | Datasheet current limits, checked against the duty. Without `max_charge_A`, charging is unchecked (a study note says so) and the road trip's rapid charge runs at 1C |
| `T_max_charge_C`, `T_max_discharge_C` | none | Datasheet temperature limits. The default peak limit is the lower of 45 °C and the charging limit (for a duty that charges) or the discharge limit |
| `T_min_charge_C`, `T_min_discharge_C` | none | Datasheet lower limits (v0.6.7). A run that charges, or discharges, at 0.05C or more over 30 s (v0.6.8: not a moment's regen) with any part of the cell colder than these gets a warning (most cells must not be charged below 0 °C) |
| `cp_J_kgK`, `k_radial_W_mK`, `k_axial_W_mK` | jelly roll | Heat capacity and conductivities, if you have measured values |
| `Ea_kJ_mol` | 20 | How fast resistance rises in the cold (20 kJ/mol: about ×2.1 from 25 to 0 °C) |
| `DCIR_cold_mOhm`, `T_cold_C` | none, 0 | Instead of `Ea_kJ_mol` (v0.8.0): the DC resistance at a cold temperature (−40 to 15 °C), from which the rise in the cold is worked out. Worth giving when the datasheet has it: see [flat cells](#flat-cells-from-a-datasheet) |
| `entropic` | true | Entropic heat (NMC and LFP; NCA has none) |
| `entropic_soc`, `entropic_mV_K` | null | The cell's own reversible heat (from v0.6.16): dU/dT in mV/K at each state of charge (rising from 0 to 1, as many values as states of charge), instead of the chemistry's; `packtherm bpx` writes them from a BPX file. `entropic: false` still turns it off |
| `source` | none | Where the values come from, echoed in the results |

**Checks.** Values no real cylindrical Li-ion cell has are errors, so a unit slip fails before anything runs. Each error names the likely slip:
- size outside 8–60 × 30–200 mm;
- density outside 1.5–4.0 g/cm³ (mass in kg instead of grams);
- nominal voltage outside 3.3–4.2 V for NMC and NCA, or 2.9–3.45 V for LFP (a cell around 3.2 V labelled NMC, or 3.6 V labelled LFP, is probably the wrong chemistry, and the error says so);
- energy density outside 100–1000 Wh/L (100–600 for LFP; capacity in mAh);
- resistance outside 0.5–500 mΩ (resistance in ohms);
- temperature limits outside 20–90 °C.

Unusual but possible values are warnings, shown by `packtherm cells` and written into the results notes:
- density outside 2.2–3.2 g/cm³ (LFP 1.9–2.7);
- voltage outside 3.4–3.8 V (LFP 3.1–3.35);
- more than 800 Wh/L (LFP 500);
- a current limit above 20C.

### Flat cells from a datasheet

From v0.8.0 a cell definition can describe a prismatic or pouch cell: `format: prismatic` (or `pouch`) with its thickness, width and height. It is solved as a slab, like the library's flat cells, with the same lumped model as your own cans; the jelly-roll properties of its chemistry go across its layers (through the thickness) and along them. [`examples/user_cell_eve_lf280k.yaml`](examples/user_cell_eve_lf280k.yaml) is the EVE LF280K (280 Ah LFP) from its datasheet, charge map and all; the CALB L148N58A written this way gives exactly the library's lumped CALB.

```yaml
name: My prismatic cell
format: prismatic
chemistry: NMC
thickness_mm: 26.66
width_mm: 148.24
height_mm: 105.9
capacity_Ah: 58
V_nominal: 3.67
mass_g: 926
DCIR_mOhm: 1.55
```

**Checks:** a thickness of 2–100 mm, a width of 20–1200 mm (blade cells are about 960 mm long) and a height of 20–400 mm, and a thickness no more than the width or height; the density and energy density limits are a can's, on the cell's box. The resistance may go down to 0.05 mΩ (big prismatic cells reach 0.1–0.3 mΩ). Big cells' datasheets often give only the 1 kHz AC impedance, which is about half the 10 s DC resistance on a 280 Ah LFP cell: raise it, as the example does, and say so.

**How good the lumped model is on flat cells** ([`validation/check_flat_lumped.py`](../validation/check_flat_lumped.py), never tuned on them). Each fitted flat cell's circuit runs the same duties as the v0.6.11 check (steady 0.5, 1 and 2C, 2C pulses, a drive cycle, a 0.5C charge) at 25, 10, 0 and −10 °C, and a lumped model of it, from its 10 s DC resistance, runs on the circuit's own current. Its heat over the circuit's:

| Cell | At 25 °C | Colder, default Ea (20 kJ/mol) | Colder, from the 0 °C resistance |
|---|---|---|---|
| CALB L148N58A (NMC) | 0.93–1.11 | 0.61–1.01 | 0.64–1.04 (22 kJ/mol) |
| Turnigy 5 Ah pouch | 0.85–1.09 | 0.21–0.81 | 0.32–1.02 (32 kJ/mol) |
| 280 Ah LFP | 0.87–1.11 | 0.97–2.55 | 1.02–2.65 (23 kJ/mol) |

So at room temperature a flat cell from its datasheet is within about −15 to +11 % of its fitted circuit's heat. In the cold the default rise is too gentle for the NMC cells: give `DCIR_cold_mOhm` where the datasheet has a resistance in the cold. The Turnigy stays low at −10 °C even so (its circuit's losses grow faster than any single activation energy says). The 280 Ah LFP's circuit was fitted at 15–35 °C only, so below that it is an extrapolation too, and its columns there compare two extrapolations. They moved a lot in v0.15.1.1, from 0.09–0.73 and 0.38–1.37 (50 kJ/mol), when its 15 °C fit was corrected ([FITTING.md](FITTING.md#a-curve-that-came-out-flat-v01511)): the circuit now makes less heat in the cold, and the lumped model up to 2.6 times as much. Neither is evidence about the real cell in the cold.

### Cells from BPX files

From v0.6.16. `packtherm bpx cell.json` reads a [BPX](https://github.com/FaradayInstitution/BPX) file (the open format for physics-based cell models; needs `pip install "packtherm[bpx]"`) and writes PackTherm cell files:

- `<name>.yaml`, a cell definition as above, from the file: capacity, size (from the volume and external surface area, as a cylinder: PackTherm reads only files that say they describe a cylindrical cell, or `--diameter-mm` and `--height-mm`), mass (density × volume), heat capacity, thermal conductivity if the file gives one (BPX 1.x has no field for it; PackTherm reads it from the file's `User-defined` block, else uses the chemistry's), and the reversible heat from each electrode's entropic coefficient.
- `<name>_circuit.yaml`, a circuit derived from the file's own model, a fitted cell file naming the first under `like`; use this one in studies. PackTherm runs the file's DFN in PyBaMM (`pip install "packtherm[bpx-fit]"`) through a C/25 discharge and charge for its open-circuit voltage, then 10 s pulses at 0.2C to 3C from twelve states of charge at 25, 10, 0 and −10 °C (`--quick`: fewer, at 25, 5 and −10 °C), and fits the same circuit as the library cells to them. For the LG M50 test file ([`tests/data/lg_m50_chen2020_bpx.json`](../tests/data/lg_m50_chen2020_bpx.json), written from PyBaMM's Chen2020 set) it takes about 25 s on one core and replays the tests through the circuit to 4.6–4.8 mV; its output is in [docs/examples](examples/lg_m50_chen2020_bpx_circuit.yaml).

A derived circuit is not measured. For the LG M50 a derivation like this gave about half the resistance measured on real cells (v0.6.9), so check it against pulses on the real cell before trusting its heat. With a datasheet resistance instead (`--dcir-mohm`), PyBaMM is not needed and only the first file is written, for the lumped model. PackTherm switches PyBaMM's usage telemetry off when it runs it.

### LFP cells

- **Thermal properties** are from measurements on whole cylindrical LFP cells. Heat capacity is the mean of the cylindrical LFP entries in a 2022 meta-analysis (Steinhardt et al., *J. Power Sources* 522, 230829), leaving out two taken at full charge, which were higher. Radial conductivity is the median of those entries (range 0.15–0.51 W/m·K). Axial conductivity is from Drake et al. (*J. Power Sources* 252, 2014) on 26650 and 18650 LFP cells. Measured the same way, NMC cells have a median radial conductivity of about 1.1 W/m·K. PackTherm's calculated NMC value (1.23) sits close to it, so the LFP/NMC difference is the chemistry, not the method.
- **Entropic heat** comes from the graphite electrode, which dominates an LFP/graphite cell's entropy change. It uses the graphite fit behind the NMC profile and the graphite range of an A123 26650 LFP cell (PyBaMM `Prada2013`). It runs from −0.38 mV/K near empty to +0.06 mV/K near full. That is inside the −0.42 to +0.17 mV/K reported for LFP/graphite cells, and heat-absorbing on discharge from about 30 % charge, as measured. It understates the measured mid-charge peak, so mid-charge discharge heat is slightly overstated (the safe side for cooling design) and mid-charge charge heat slightly understated.
- **What it means for design:** radial conduction is poor, so a side ribbon or air leaves LFP cells with two to three times NMC's in-cell spread. A bottom plate draws heat along the axis, where LFP conducts well, so it does comparatively better.

## `duty`

| Key | Used by | Default | Meaning |
|---|---|---|---|
| `type` | all | required | `constant`, `wltc`, `roadtrip`, `segments`, or for stationary storage (v0.8.1) `peak_shaving` or `daily` |
| `rest_h` | all | 3 | Rest simulated after the event, for recovery |
| `prewarm_min` | constant, wltc, roadtrip, segments | 0 | Minutes on the plug, at rest, before the duty, for heaters to warm the pack from the grid in a cold study (from v0.11.1) |
| `pack_kWh` | all | 60 | Pack size: sets the EV duties' current, and sizes pack-level cooling hardware |
| `c_rate` | constant | 1.0 | Current, in C (> 0) |
| `direction` | constant | `discharge` | `discharge` or `charge` |
| `soc0` | constant, segments | null | Starting SOC (0–1); null: the top of the SOC window for a discharge, the bottom for a charge (segments: 1) |
| `soc_min`, `soc_max` | constant, segments, peak_shaving, daily | 0, 1 | Current stops when SOC leaves this window (`soc_min` < `soc_max`) |
| `cycles` | wltc | 3 | WLTC Class 3b cycles back to back |
| `speed_kmh` | roadtrip | 130 | Motorway speed, driven from 90 % to 10 %, then a rapid charge to 80 % |
| `charge_c_rate` | roadtrip | null | Rapid-charge rate; null: the cell's maximum charge rate |
| `soc_start`, `soc_arrive` | roadtrip | 0.9, 0.1 | Where the drive starts and ends (`soc_arrive` < `soc_start`); a short drive, such as 0.15 to 0.1, makes a cold morning: a cold soak, a few minutes' drive, then the rapid charge (from v0.11.1) |
| `pack_V` | wltc, roadtrip | 350 | Pack voltage, for the series count |
| `steps` | segments | required | `[[duration_s, c_rate], ...]`; positive discharges, negative charges, 0 rests |
| `name` | segments | `custom segments` | Label for the duty |
| `cycle` | peak_shaving | `A` | After the DOE storage protocol's peak-shaving cycles: `A` discharges for 6 h from 13:00, `B` for 4 h from 14:00, `C` for 2 h from 15:00, across the SOC window at a constant current; each day starts full at 08:00 and recharges over 12 h from 20:00 |
| `c_rate` | daily | 1 | The current both ways, each cycle a discharge across the SOC window, a rest, a charge back and a rest |
| `cycles_per_day` | daily | 1 | 1 or 2 |
| `days` | peak_shaving, daily | 3 | Days run back to back, from full, so the stack settles into its daily rhythm; the peak and spread are the worst over all of them |

## `requirements`

| Key | Default | Meaning |
|---|---|---|
| `T_max_C` | null | Peak limit for the hottest cell; null: the lower of 45 °C and the cell's datasheet limit |
| `dT_cell_max_C` | 5 | In-cell spread limit (> 0) |
| `recovery_max_min` | null | Ready again (within 1 K of ambient, PCM re-frozen) within this time; null: within the rest window. From v0.6.8 a cell no warmer than 25 °C is also ready if it is above ambient by no more than the event's headroom to its peak limit: in the cold, a little warmth is no harm |
| `cell_to_cell_max_K` | null | Limit on the largest temperature difference between the hottest and coolest cells at the same moment (from v0.6.15.1; before, the difference of their peaks); null: reported but not limited |
| `capacity_min_pct` | null | Capacity left after `life_years` (% of new) a design must keep; null: reported but not limited (from v0.6.13) |

## `design_space`

Every combination is simulated (ribbons and fin plates widen to their minimum gap; duplicates are dropped).

**Flat cells (pouch and prismatic, v0.7.1)** stand face to face in a stack: their defaults are `[none, air, bottom, fins]`, and `ribbon` is refused (it is for cans; `fins` is refused for cans). A flow left at its default is scaled to the cell's energy against an LG M50's, and the results' notes say to what. `packing` does not apply. See [FLAT_CELLS.md](FLAT_CELLS.md#stacks-and-how-they-are-cooled-v071).

| Key | Default | Items |
|---|---|---|
| `topologies` | `[none, air, bottom, ribbon]` | `none` (sealed), `air` (forced air), `bottom` (cold plate), `ribbon` (side ribbon, cans), `fins` (fin plates between flat cells, on a cold plate) |
| `air_flows_g_s` | `[0.15, 0.3, 0.6]` | Air per cell, > 0 |
| `coolant_flows_g_s` | `[0.02, 0.05]` | Liquid per cell, > 0 |
| `chiller_C` | `[15]` | Chiller set-points; `[]` for no chiller. Liquid designs always also run on the radiator, and set-points at or above `ambient_C` are skipped |
| `fillers` | `[none, RT31, RT42, RT31-EG]` | `none`, a grade from the PCM library (`-EG`: with expanded graphite), or `FOAM` (a compression pad, v0.7.1) |
| `gaps_mm` | `[2]` | Gap between cans or flat cells, ≥ 0 |
| `packing` | `hex` | `hex` or `square` (cans only) |
| `heaters_kW` | `[0]` | Heater powers to try, kW per pack, ≥ 0 (0: none). Only a cold study tries them ([COLD.md](COLD.md), from v0.11.1) |

## `options`

| Key | Default | Meaning |
|---|---|---|
| `edge_cells` | true | Also simulate cells on the module wall |
| `wall_U` | 5 | Module wall heat-transfer coefficient, W/m²K |
| `ribbon_contact_cm2K_W` | 0 | Ribbon designs: resistance in the joint between the ribbon and the cell beyond its filler (the cell's wrap, voids, a tube that doesn't follow the can), on the bonded strip. 0 is a full bond, the best case. The one measured module, built by hand, had about 40 to 110 ([VALIDATION.md](VALIDATION.md#the-side-ribbon-against-a-measured-module-v0142), from v0.14.2) |
| `air_rows` | 4 | Air designs with cans: how many rows of cells each stream of air crosses, 1 to 20. More rows make the air faster, so it cools better and takes more fan power (from v0.14.1, [AIR.md](AIR.md)) |
| `air_duct_speed_m_s` | 10 | Air speed in the ducts beside the cells, at 0.3 g/s per cell. Slower saves fan power and takes more space (from v0.14.1) |
| `air_bypass_pct` | 0 | Share of the fan's air that goes round the cells instead of between them, 0 to 90 %. It costs fan power and cools nothing. 0 is a well-ducted pack, the best case (from v0.14.0) |
| `r_margin` | 0.2 | Worst-case resistance margin above the datasheet maximum, for the re-check of the picks |
| `chiller_cop` | null | Fixed chiller COP; null: from ambient (Carnot fraction) |
| `chiller_runs` | `event` | `event` (then the radiator takes over) or `always` |
| `liquid_loop_kg`, `air_system_kg`, `chiller_kg` | 3, 4, 4 | Pack-level hardware mass |
| `life_years` | 8 | Battery life estimate: capacity left after this many years of the duty once a day (from v0.6.13); 0: no estimate |
| `life_park_C` | null | Where the cell waits between duties; null: `ambient_C` |
| `heat_to_C` | 10 | A study colder than this is a cold study: the pack keeps its heat, and heaters warm the cells to it ([COLD.md](COLD.md), from v0.11.1) |
| `cool_from_C` | 30 | Cold study: the liquid loop's radiator valve opens, and the fans start, above this (above `heat_to_C`) |
| `heater_max_C` | 40 | Cold study: a coolant heater's outlet stays at or below this (above `heat_to_C`) |
| `electricity_p_kWh` | null | Electricity price for the running cost, pence per kWh: a number or `[low, high]`; null or `[]`: `[6.5, 32.69]`, an overnight EV tariff to the Ofgem cap (from v0.11.0) |
| `prices` | null | Part price overrides in pounds, by the names in [COST.md](COST.md): a number, or `[low, high]`; e.g. `{aluminium_kg: [3, 8], chiller_pack: 60}` (from v0.11.0) |

### Battery life (from v0.6.13)

Each design gets `capacity_after_pct`: the capacity left after `life_years`, from NREL's BLAST-Lite ageing models (BSD 3-clause, copied into PackTherm). One day is the duty as simulated (state of charge, and the cell's mean temperature: halfway between its hottest and coolest points), then parked at `life_park_C` and the state of charge it ended at for the rest of 24 h; that day repeats every day. The LG M50 and MJ1 have their own models; the other cells use the closest model by chemistry (Panasonic 18650B for NCA, Sony-Murata 26650 for LFP, the M50 for other NMC) and `life_model` says it is a stand-in. Use it to compare designs: a hot-day study makes every day hot, so as an absolute life it is pessimistic.

## `search`

From v0.6.14. Optional: with this section the study searches the design space instead of simulating every combination. It needs the search extra (`pip install "packtherm[search]"`, which installs pymoo) and runs from the command line (`packtherm run`); the web app and the API refuse it for now.

In a search the design space's numeric lists are ranges: any flow between the smallest and largest listed (on a log scale, air and coolant separately), any gap between the smallest and largest (to 0.1 mm), and the chiller either off or at any set-point in its range below ambient (to 0.5 °C). A list with one value fixes it. Cooling types and fillers stay choices. pymoo's NSGA-II for mixed variables looks for the designs that do best on the objectives while meeting every limit in `requirements`; each design is simulated once, however often the search returns to it.

| Key | Default | Meaning |
|---|---|---|
| `evaluations` | 200 | Designs the search may ask for (≥ 10); repeats are not simulated again, so somewhat fewer are simulated |
| `population` | 20 | Designs per generation (≥ 4, at most `evaluations`) |
| `seed` | 1 | Random seed: the same seed gives the same search |
| `mode` | `fast` | Resolution during the search |
| `final_designs` | 12 | How many of the best designs (feasible ones by non-dominated rank, spread from lightest to heaviest) are run again at the study's own `mode` and the cell's resistance, then picked and re-checked at worst-case resistance as a grid study's are. With none feasible, the three nearest misses |
| `objectives` | `[mass, energy]` | What the search minimises: `mass` (mass added), `energy` (fan, pump and chiller energy), `volume` (space taken between and around the cells), `life` (capacity lost after `life_years`) and `cost` (parts plus running cost over `life_years`, the middle of its range; from v0.11.0) |
| `worst_case` | true | Judge designs at the worst-case resistance (the datasheet maximum plus `r_margin`) during the search, so that what it finds survives the picks' re-check; false: at the cell's resistance |

A search optimises what it is given and nothing else. Wider gaps, for example, cut air and coolant pressure drop for no added mass but take space: add `volume` to the objectives when the gap is a variable.

`packtherm run` names a search's files `<stem>_search_…`, so they sit beside the grid study's, and also writes `<stem>_search_simulated.csv`: every design the search simulated, in order, at the search's mode and resistance. The results document gains a `search` block (settings, designs simulated, generations, feasible designs found).

## `sensitivity`

From v0.6.15. Optional: with this section the study ranks which uncertain inputs matter most for one design, instead of comparing designs. It needs the sensitivity extra (`pip install "packtherm[sensitivity]"`, which installs SALib and needs numpy 2) and runs from the command line; the web app and the API refuse it for now. A study can have `search` or `sensitivity`, not both.

It uses Morris screening (SALib): each input moves across its range one level at a time along random trajectories, about `trajectories × (inputs + 1)` simulations. For each result it reports `mu_star`, about how much the result changes as the input goes from the low to the high end of its range (the mean absolute elementary effect, in the result's units), and `sigma`, the spread of those effects: large against `mu_star` when the input's effect depends on the others. The results ranked are peak temperature, in-cell spread, cell-to-cell spread, running energy and capacity left.

| Key | Default | Meaning |
|---|---|---|
| `design` | `balanced` | `lightest`, `lowest_energy` or `balanced`: run the grid study first and take that pick. Or a design: `{topology, flow_g_s, chiller_C, filler, gap_mm}` (`chiller_C` null or absent: no chiller; `filler` none by default; `gap_mm` 2 by default) |
| `trajectories` | 10 | Morris trajectories (≥ 2) |
| `levels` | 4 | Levels across each range (even, ≥ 2) |
| `seed` | 1 | Random seed: the same seed gives the same screening |
| `mode` | `fast` | Resolution of the simulations |
| `factors` | null | Inputs to vary; null: every one that applies to the design |
| `ranges` | `{}` | `{input: [low, high]}` replacing an input's default range |

| Input | Default range | What moves |
|---|---|---|
| `ambient` | −5 to +5 K | The study's ambient (and where the car is parked, for battery life) |
| `resistance` | 0 to 1 | The cell's resistance, from its own (0) to the study's worst case (1: the datasheet maximum plus `r_margin`) |
| `cell_heat_capacity` | × 0.9 to 1.1 | The cell's specific heat |
| `cell_conductivity` | × 0.7 to 1.3 | The cell's radial (and axial) thermal conductivity |
| `entropic_heat` | × 0.5 to 1.5 | The reversible heat, dU/dT |
| `tim_conductivity` | × 0.5 to 1.5 | The interface material's conductivity (cold plate and ribbon) |
| `heat_transfer` | × 0.7 to 1.3 | The coolant's h, or the air's |
| `flow` | × 0.8 to 1.2 | The air or coolant flow |
| `chiller_inlet` | −3 to +3 K | The chiller's set-point (chilled designs) |

`packtherm run` names a sensitivity study's files `<stem>_sensitivity_…`: the results document (the design, the inputs and their ranges, the ranking), the ranking CSV, every simulation's inputs and results (`_samples.csv`), and a chart with one panel per result.

## `uncertainty`

From v0.13.0. Optional: with this section the study asks how sure its picks are. It runs the grid study first, then every design that passes it again under many draws of the inputs the model is least sure of, all moving together. Every design meets the same draws. It runs from the command line, not in the web app or through the API, and a study can have only one of `search`, `sensitivity` and `uncertainty`. No extra packages are needed.

It answers two questions that the picks alone don't:

- **How often does a design pass every limit?** `pass_pct`, a share of the draws.
- **How often would it still be the pick?** `wins_lightest_pct`, `wins_lowest_energy_pct`, `wins_balanced_pct` and `wins_cheapest_pct`, by the study's own rules in each draw. A design competes only if it passes in at least `min_pass_pct` of the draws.

**The shares are of the draws, not the chance that a real pack passes.** The ranges below are judgements, drawn evenly (multipliers evenly in log) and independently.

| Key | Default | Meaning |
|---|---|---|
| `samples` | 60 | Draws (≥ 10), by Latin hypercube, so each input's range is covered evenly. With 60, a share is good to about ± 6 to 13 points |
| `seed` | 1 | The same seed gives the same draws |
| `mode` | `fast` | Resolution of the drawn simulations (the grid runs in the study's own) |
| `min_pass_pct` | 90 | A design must pass this share of the draws to compete for the picks |
| `inputs` | null | Inputs to draw; null: all of them |
| `ranges` | `{}` | `{input: [low, high]}` replacing an input's default range |

| Input | Default range | What moves |
|---|---|---|
| `ambient` | −3 to +3 K | The study's ambient |
| `resistance` | 0 to 1 | The cell's resistance, from its own (0) to the study's worst case (1) |
| `cell_heat_capacity` | × 0.9 to 1.1 | The cell's specific heat |
| `cell_conductivity` | × 0.7 to 1.3 | The cell's radial and axial thermal conductivity |
| `entropic_heat` | × 0.5 to 1.5 | The reversible heat, dU/dT |
| `tim_conductivity` | × 0.5 to 1.5 | The interface material's conductivity (cold plate and ribbon) |
| `air_heat_transfer` | × 0.75 to 1.35 | The air's h. Correlations for banks of cylinders are good to about 25 %, and a flow simulation at the cans' own spacing gives up to 34 % more ([AIR.md](AIR.md)). Up to v0.14.0: × 0.5 to 1.3 |
| `coolant_heat_transfer` | × 0.7 to 1.3 | The coolant's h |
| `flow` | × 0.8 to 1.2 | The air or coolant flow |
| `roll_end` | × 0.7 to 1.5 | The resistance between the roll's end and a cold plate |
| `fan_power` | × 0.5 to 2 | Fan power at a given flow (pressure drop and fan efficiency are assumed) |
| `pump_power` | × 0.5 to 2 | Pump power at a given flow |
| `electricity` | low to high | The price, across its low–high range |
| `part_prices` | low to high | Every other price in [COST.md](COST.md), each across its own low–high range and independently |
| `ribbon_joint` | 0 to 70 cm²K/W | Resistance added to the ribbon's joint: from the study's own (a full bond) to the average of the one measured module ([VALIDATION.md](VALIDATION.md#the-side-ribbon-against-a-measured-module-v0142), from v0.14.3). A production bond should be nearer the low end |

`packtherm run` names the files `<stem>_uncertainty_…`: the results document, one row per design (`_designs.csv`, with the 5th, 50th and 95th percentiles of its peak, running energy and cost), every draw's inputs (`_draws.csv`) and results (`_samples.csv`), and a chart (`_picks.png`). In the results document `picks` names the grid's picks, and `ranking` holds the rows per design. `cheapest` is the cheapest design on the grid's trade-off front.

## Results document

`packtherm run` writes `<stem>_results.json` next to the designs CSV and the chart (`<stem>` is the name `packtherm design` uses). Format `packtherm_results: 1`, strict JSON (NaN and infinities become `null`):

| Key | Contents |
|---|---|
| `packtherm_results`, `packtherm_version` | Format and software version |
| `created`, `elapsed_s` | When it ran (UTC) and how long it took |
| `study` | The study as run, with every default filled in. It is a valid study file itself: `packtherm run` and the web app re-run it as it is |
| `summary` | Cell, duty, mode, number of designs, feasible, on the trade-off front, the temperature limit, and the text summary |
| `picks` | `lightest`, `lowest_energy`, `balanced` (where they exist), each with every column of its design, and since v0.9.1 its `trace` (below). From v0.10.2 a design's trace is kept once, on the first pick that is that design; a later pick of the same design leaves it out |
| `notes` | Warnings (each starting `WARNING:`) and notes (`NOTE:`) from the study |
| `labels` | The chart's axis titles and the names of the cooling kinds (from 0.5.5) |
| `assumptions` | Resolution, coolant and air reference points, chiller, wall, resistance margin and pack-level parts |
| `designs` | Every design, one object per row of the designs CSV |

**Inside the picks (v0.9.1).** Each pick's `trace` follows its hottest cell, the interior cell at the coolant outlet, at nominal resistance, kept from the run that scored it (nothing is re-simulated):

- `series`: up to about 160 moments over the duty and the rest after it.
  - `t_min`: the time.
  - `T_hot_C`: the hottest point (its maximum is the design's `T_peak_interior_C`).
  - `T_cool_C`: the coolest point.
  - `C_rate`: the current, + discharging.
  - `T_inlet_hot_C`: the coolant-inlet cell's hottest point, over the event only.
  - `T_edge_hot_C`, `T_edge_inlet_hot_C` (v0.10.1): the edge cells' hottest point, at the outlet and inlet, over the event only (with `options: edge_cells`). The series also has up to 80 moments within the event, for the 3D view's slider.
  - `T_coolant_C`: the coolant or air at the cell.
  - `T_coolant_inlet_C` (v0.10.2): the coolant or air at the inlet cell, over the event only.
  - `pcm_melted`: the share of the PCM melted, where there is PCM.
- `field`: the temperature across the cell at the moment it is hottest.
  - `x_mm`: from its centre (or a flat cell's middle plane) outwards, through the cell and on into the filler or gap, with each point's `region`.
  - `axis` and `y`: the second direction. `height_mm` above a cold plate, or `angle_deg` from a side ribbon's centre. `null` for air or a sealed module, whose model is one-dimensional.
  - `T_C`: by layer, then outwards.
  - `t_min`: the moment it was taken.
- `event_min` (v0.10.1): how long the event lasts. The inlet and edge cells are run over it only, so the site's 3D view plays it and no further.
- `field.frames` (v0.10.1): the field across the outlet cell at up to 16 moments over the event, at 0.1 K and at up to 32 of its points: `t_min`, `x_mm` (the points kept), and `T_C` by moment, layer, then outwards.
- `module` (v0.10): what the design looks like, for the site's 3D view, in mm. The cell (`shape` `can` or `flat`, `diameter_mm` or `thickness_mm` and `width_mm`, `height_mm`), the layout (`packing` `hex`, `square` or `stack`, `gap_mm`, `pitch_mm`, `filler`), the cooling hardware (`cooling`: its `topology`, and the plate's `plate_mm` and channels, the fins' `fin_mm`, or the ribbon's `ribbon_mm`, `height_fraction` and `rows_per_ribbon`), and whether a flow runs through it (`flows`) and edge cells were modelled (`edge_cells`). The model has no module size: the view draws a block of 6 × 4 cans or 8 flat cells, and takes each cell's peak from the design's `T_peak_interior_C`, `T_peak_inlet_C`, `T_peak_edge_outlet_C` and `T_peak_edge_inlet_C`, interpolating along the flow between them.

`packtherm run` draws them as `<stem>_picks.png`, and the site shows them under the picks.

In a cold study (v0.11.1) recovery is reported but not required: a pack that stays warm is the point.

Each design's `fail_reason` lists what it fails, joined by ` · `: `hot` (peak over the limit), `uneven` (in-cell spread over the limit), `slow` (not ready again in time), `spread` (cell-to-cell over the limit), `ages` (less capacity left than `capacity_min_pct`), `not charged` (the charge map left over 1 % of the charge undone, v0.7.4), `cold` (a cell discharged below its datasheet's lower limit, v0.11.1) and `short`, when the cell reached its voltage cut-off and delivered less than 80% of the discharge the duty asks for. A run like that understates the heat, so it fails whatever the cooling, and `rating_warning` says how much was delivered. `rating_warning` also holds datasheet-rating breaches, which are warnings only.

**The least flow (v0.7.5).** After the picks are re-checked at worst-case resistance, each pick cooled by a flow (air or coolant) is run again at lower flows, bisecting in log flow from a tenth of its own, to find the least flow per cell at which it still passes every limit at worst-case resistance (within about 4 %: seven runs per pick, the picks side by side). Three columns, on the picks' rows only: `flow_min_g_s_per_cell`, and at that flow `aux_min_pct` (fan, pump and chiller energy) and `T_peak_min_flow_C` (the peak at worst case). It sizes a pump or fan; it doesn't change the picks, and the least flow is not always the least energy (a slower flow can keep the pump or chiller on for longer). Searches find it too; the single-cell advisor (`packtherm design`) doesn't. In Python, `run_module_study(..., least_flow=False)` skips it.

**Storage duties (v0.8.1).** `peak_shaving` is shaped after the three peak-shaving cycles of the US DOE energy-storage performance protocol (PNNL-22010 Rev. 2 / SAND2016-3078 R, April 2016): a 6, 4 or 2 hour discharge window from 13:00, 14:00 or 15:00 and a 12-hour recharge. It is built from the protocol's description, not its data, and simplified: constant current, not constant power (close on LFP's flat voltage); one discharge a day; and, an assumption, the recharge from 20:00 to 08:00. `daily` is plain cycling. Both are segment duties underneath (`packtherm.storage`). Because their currents are far gentler than an EV's, a storage duty scales the default air and coolant flows by its RMS current against 1C (down to a tenth of them) and says so in the notes; flows given in the study are used as given. Frequency regulation is not built in: a measured regulation signal can be given as a `segments` duty.

**The charger (v0.7.4).** In a study the charge follows the cell's charge map, as a battery management system would: while charging, the current is held to what the map allows at the cell's mean temperature, and the charge held back is made up once the duty asks for no current (the rest after it), at up to the charge current asked for. A cell's map is its datasheet's where PackTherm has one (the 280 Ah LFP: 0.2C from 0 to 10 °C, 1C to 45, 0.2C to 50, 0.1C to 55, nothing outside), otherwise one band from its charging temperatures (no charging below `T_min_charge_C` or above `T_max_charge_C`, any current between). Three columns say what it did: `charge_held_min` (minutes it held the current back), `charge_late_min` (minutes it spent making up the charge after the duty) and `charge_left_pct` (the share of the capacity never made up by the end of the run). A design that leaves more than 1 % fails as `not charged`, and `rating_warning` says how long the charger held back. A design that keeps its cells in the map's best band charges on time; one that lets them get too hot or stay too cold charges late. On a WLTC the negative current is braking (v0.8.2): the charger holds it to the map the same way, but nothing is owed or made up, as the friction brakes take the rest. Replays of measured tests (fitting, validation) and single-cell runs (`packtherm cell`) charge as asked.
