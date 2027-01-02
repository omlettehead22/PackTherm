# PackTherm: battery thermal management design toolkit

PackTherm designs the cooling for a battery pack: cylindrical cells, and from v0.7 pouch and prismatic cells. Give it a cell, a duty cycle and your limits. It simulates every combination of cooling layout, coolant flow, chiller and gap filler (none, phase-change material or graphite composite) inside a packed module. Then it shows the trade-off between **mass added** and **fan, pump and chiller energy**, and picks the lightest, the most efficient and a balanced design that still pass when the cells' resistance is at its worst case.

It answers questions like *"for this cell and this duty, should I use air, a cold plate or a side ribbon, at what flow, and is PCM worth its weight?"* The cell model is validated against 48 blind tests on a commercial cell from 25 °C down to −20 °C. PackTherm started as an MSc thesis model in MATLAB; how it got here is in [docs/HISTORY.md](docs/HISTORY.md).

**Try it in your browser: [omlettehead22.github.io/PackTherm](https://omlettehead22.github.io/PackTherm/).** Nothing to install: PackTherm runs on your own computer, inside the page, so nothing you enter is sent anywhere.

## At a glance

| | |
|---|---|
| **The question** | For this cell and this duty: air, a cold plate, a side ribbon or fin plates? At what flow? Is phase-change material worth its weight, and does a chiller pay its way? |
| **The answer** | Every combination simulated in a packed module, the trade-off between mass added and fan, pump and chiller energy, each design's cost per pack as a sourced low–high range, and three picks, each re-checked at an aged cell's resistance. The example studies (39 designs each, like the road trip below) take 22–47 s each in fast mode on a 2-core machine. |
| **Why trust it** | Checked against measured data on eight commercial cells (five cans, three flat): on the Panasonic NCR18650PF, 48 blind tests from 25 to −20 °C to 0.65 K median; fitted cells checked on 74 and 82 tests they never saw; the LG M50's core temperature, from a thermocouple inside it, to 0.7–1.4 K. The README's numbers are re-checked in CI. |
| **Your own cell** | From a datasheet, a BPX file, or fitted to your own test data (`packtherm fit`): a cell file with 95 % ranges, the conditions it was tested in, and a warning when a study goes beyond them. |
| **Where it runs** | In the browser (nothing sent), from the command line, as a Python library, or as an HTTP API in Docker. |

**Under the hood:** finite-volume heat conduction in the cell (1D, and 2D for plates and ribbons), phase-change material by an enthalpy method, an equivalent-circuit cell model with Butler–Volmer kinetics fitted to measured tests, coolant and air laws from the `ht` and `fluids` libraries, and multi-objective search (NSGA-II). Python with NumPy and SciPy; a React + TypeScript app that runs the same Python engine in the browser through Pyodide, with three.js for the 3D module view; over 300 Python tests in CI.

**Status:** a working engineering tool, not yet a supported product: pouch and prismatic cells are new in v0.7 (your own from a datasheet since v0.8.0), no licence chosen yet, and the assumptions that could change a recommendation are listed and ranked in [docs/BACKLOG.md](docs/BACKLOG.md).

![How the model works](docs/figures/model_overview.svg)

## Design result: LG M50 pack on a hot road trip

```bash
packtherm design M50 --duty roadtrip --t-env 35 --out-dir results/
```

An LG M50 21700 pack (61 kWh, 96s35p) in a C-segment EV drives at 130 km/h from 90 % to 10 % charge on a 35 °C day, then rapid-charges at 0.7C to 80 %. Limits: peak 45 °C, 5 K inside the cell, ready again (back near ambient, PCM re-frozen) within 3 hours. **39 designs, 23 feasible** ([CSV](docs/examples/module_m50_roadtrip_130kmh_35c_designs.csv)):

| Pick | Design | Hottest cell | Mass added | Fan, pump and chiller energy |
|---|---|---|---|---|
| Lightest | forced air, 0.15 g/s per cell | 40.4 °C | +1.8 % | 0.19 % of the energy moved |
| Lowest energy | side ribbon, 0.02 g/s per cell, 3.5 mm gap, RT42 | 40.3 °C | +19.9 % | 0.09 % |
| Balanced | side ribbon, 0.05 g/s per cell, 3.5 mm gap | 39.2 °C | +7.2 % | 0.14 % |

![Road-trip trade-off](docs/examples/module_m50_roadtrip_130kmh_35c_tradeoff.png)

**What it shows**
- **No pick costs much to run.** Air at 0.15 g/s uses 0.19 % of the energy moved, the ribbons 0.09–0.14 %. Up to v0.14.0 air needed twice the flow and 1.91 %, because the model paired the cooling of one air path with the fan pressure of another ([AIR.md](docs/AIR.md)). More air than needed is dear: at 0.6 g/s the fans take 10 %. The lightest cold plate (0.02 g/s) runs over the limit (45.8 °C).
- **A PCM that melts below ambient is a liability.** At 35 °C, RT31 (melting at 31 °C) never re-freezes, so every RT31 design without a chiller fails on recovery. RT42 still works.
- **A chiller holds every cell at 35 °C** but costs 1.6–2.8 % of the energy moved, about 20–30 times the cheapest liquid design without one. Its COP falls with ambient (about 3.0 at 35 °C), and heat leaking in from the hot day is charged to it.
- **Inside the picks (v0.9.1), the charge is the hottest moment.** All three picks are hottest at the end of the rapid charge (166 min), 0.9–1.3 K above their motorway peak. At that moment the hottest point of their hottest cell is 0.4 K above its coolest with air, and 0.6–0.8 K with a ribbon. The RT42 in the lowest-energy pick is 34 % melted then, and re-frozen about an hour after the charge ([chart](docs/examples/module_m50_roadtrip_130kmh_35c_picks.png)).
- **The lightest pick is now also the cheapest to own (v0.14.1), and takes the most space.** Its fans and plenum cost £20–60 for the pack, and at 0.15 g/s per cell they use about 510 kWh over 8 years of this trip every day: £53–226 with the parts. The balanced ribbon costs £63–217 in parts and £87–336 over the 8 years; the RT42 in the lowest-energy pick takes its parts to £96–502. With its air ducts, the air pack adds 56 % to the cells' volume against the ribbon's 50 %. These are ranges from sourced and assumed prices, not quotes, they overlap, and a road trip every day is a pessimistic duty ([COST.md](docs/COST.md)).
- **An uncooled pack can't take its charge.** Inside a pack, an interior cell has nowhere to shed heat, so "natural cooling" does not exist: the motorway alone takes it to 56 °C, and it then stays above the cell's 50 °C charging limit, so the charger (which follows the charge map since v0.7.4) never charges it. Charged regardless, as before v0.7.4, it reached 70 °C.

The same study on three back-to-back WLTC cycles ([chart](docs/examples/module_m50_wltc3_35c_tradeoff.png)) keeps every cooled design within 1.2 K of the 35 °C ambient, and even a sealed pack peaks at 38 °C: a 61 kWh pack sees mild C-rates on urban driving. **Thermal design is driven by motorway driving and rapid charging.**

### Inside the cell: why the 2D models matter

A cold plate under the cell or a ribbon on one side cools the cell unevenly, so those designs are solved on 2D slices of the cell's share ([how](docs/figures/model_overview.svg)). At 1.5C the plate-cooled cell runs about 8 K hotter at the top than at the base. The same plate pulling a hot-soaked pack down to a 15 °C chiller opens a large gradient while it does so, which is why some chilled plate designs fail on unevenness.

![Temperature fields](docs/figures/fields_2d.png)

### Cooling layouts compared

```bash
packtherm module M50 --compare --c-rate 1.5
```

LG M50 at a 1.5C full discharge, 25 °C, hex packing, 0.05 g/s coolant per cell ([CSV](docs/examples/m50_module_1.5c_25c.csv)); the inlet cell is the first on the coolant channel and the outlet cell the last:

| Cooling | Filler | Inlet cell peak | Outlet cell peak | Cell-to-cell | Inside the cell | Pump / fan per cell |
|---|---|---|---|---|---|---|
| none | air | 91.0 °C | 91.0 °C | 0 K | 0 K | 0 |
| forced air, 2 mm gap | air | 38.5 °C | 46.0 °C | 9.5 K | 2.8 K | 130 mW |
| bottom plate | air | 54.9 °C | 61.1 °C | 8.1 K | **7.9 K** | 4.7 mW |
| bottom plate | RT42-EG | 46.3 °C | 52.9 °C | 7.7 K | 9.5 K | 4.7 mW |
| side ribbon, 3.5 mm gap | air | **35.9 °C** | 48.8 °C | 16.4 K | 4.9 K | 4.7 mW |
| side ribbon, 3.5 mm gap | RT31 | 34.8 °C | **45.6 °C** | 13.6 K | 4.7 K | 4.7 mW |

At the M50's rated 1.5C, run continuously to empty, every one of these cells passes 45 °C somewhere (the cell's resistance measured in v0.6.9 doubled its heat), and the design study on this duty finds only one design that passes: air at 0.6 g/s per cell, whose fans take 4.7 % of the energy ([results](docs/examples/module_m50_discharge_1.5c_25c_designs.csv)). The comparisons still hold:

- **Side ribbon vs bottom plate for a 70 mm cell:** the ribbon runs about 19 K cooler at the inlet while touching a quarter of the can, and its in-cell spread is 4.9 K against 7.9 K. Pulling heat down the full height of the winding is slow, and since v0.6.12 the plate's coolant side is worked out from its channels: a 10 × 4 mm channel under half the footprint gives about 650 W/m²K per can base, where the ribbon's many small ports give about 1,950 per bonded strip (both had been an assumed 1,500). That is why tall cylindrical cells are usually side-cooled.
- **The coolant warms up to 17 K along the channel** at this flow, so the outlet cell runs up to 16 K hotter than the inlet cell at the same moment. PCM in the gaps narrows that spread (16.4 → 13.6 K with RT31, 13.4 K with RT42-EG). Since v0.6.15.1 the spread is taken at the same moment: before, it was the difference of the two cells' peaks, which come at different times.
- **Battery life is mostly decided while the car is parked** (v0.6.13): on the road trip at 35 °C, with the duty once a day and the car parked at 35 °C in between, the M50 keeps 46–52 % of its capacity after 8 years sealed (52 % with RT42) and 55–57 % with any cooling that passes. Between passing designs life hardly differs, because most of each day is spent parked at the ambient. Ageing from NREL's BLAST-Lite models; a hot-day study makes every day hot, so compare designs with it rather than read it as the car's life.
- **More flow mostly cuts how much the coolant warms:** the channels are laminar, so extra flow barely improves heat transfer at the can. On the road trip, 2.5 times the flow lowers the hottest cell by about 3 K for about 1.6 times the pump and fan energy.

### When phase-change material pays

Four studies on the same M50 pack, one per question, with tables in [docs/PCM.md](docs/PCM.md). The site compares every PCM design with its twin, the same cooling with air in the gaps (v0.6.21):

- **PCM or more flow?** On the 35 °C road trip, a 0.02 g/s cold plate fails at worst-case resistance even with RT42, which takes 3.7 K off it. Two designs pass at worst case: 0.1 g/s with air, or 0.05 g/s with RT42-EG on under a third of the energy but 10 points more mass. (Before v0.12.0 the plate was modelled too kindly, and 0.05 g/s with air passed. It now fails by 0.5 K.)
- **How much, and which melting point?** At 25 °C, RT31 (29–34 °C) takes 2.2–4.9 K off from a 1 to a 4 mm gap. RT42 never melts, OM35 melts only part-way so extra width is dead weight, and RT28HC (27–29 °C) doesn't freeze again within 3 hours. Choose the melting point first, then the gap.
- **Instead of a chiller?** On a 30-minute 1C climb at 30 °C, a 0.02 g/s plate with RT42-EG passes at worst-case resistance on 0.14 % of the energy moved, against 1.26 % for the chiller. The chiller is lighter (10.0 against 18.2 % added mass).
- **Between peaks?** With 20-minute rests at 30 °C, OM35 is still 22 % melted when the next peak starts, and 56 % in a sealed module; RT42, further above the coolant, freezes fully.

### A cold morning (v0.11.1)

A Samsung 30T pack soaked overnight at −10 °C, driven for a few minutes (15 % to 10 %), then rapid-charged to 80 % ([example](docs/examples/cold/30t_cold_charge_m10c.yaml), [docs/COLD.md](docs/COLD.md)). The 30T, because its circuit was fitted to tests down to −23 °C:

- **Without a heater no design can take the charge.** The cells stay below 0 °C, where the 30T must not be charged, and all 23 designs leave 70 % of it undone.
- **With 3 kW, every design passes.** The picks are a sealed module with film heaters: 1.02 kWh of warming, 0.69 kWh of it from the charger, warm after 20 min, and the charger holding back for 6 min. At 6 kW no design without PCM waits more than 1 min.
- **PCM slows the warm-up.** Its heat capacity is more to warm: with 3 kW the charger holds back for 9–13 min with PCM, 6–7 min without.
- **A coolant heater under a bottom plate opens a spread inside the cells:** 4.1–4.4 K at 6 kW, close to the 5 K limit, against 1.4–1.7 K with a side ribbon.

On a cold commute instead (three WLTC cycles at −10 °C, no charging; [example](docs/examples/cold/30t_cold_commute_m10c.yaml)), **a heater pays for itself in braking.** Below 0 °C the charge map refuses the braking current, so the friction brakes take it: without a heater the pack takes back none of its 2.65 kWh of braking. A 3 kW heater (no PCM) spends 1.62 kWh warming the cells and the pack then takes back 2.21 kWh, 82 % of it. Since v0.11.3 refused braking counts in the running energy, so the heated pack is the lowest-energy pick: 14.4 % of the energy moved against 21.1 % without a heater, and £429–2,185 over 8 years against £503–2,532. The balanced pick still has no heater, for its 0.8 % of mass.

### Cheapest to own (v0.11.2)

The hot road trip searched for the least cost (parts plus 8 years of running, the middle of the range) against the least mass ([example](docs/examples/m50_roadtrip_35c_cost_search.yaml), [docs/COST.md](docs/COST.md)):

- **The cheapest found is air at 0.113 g/s through 3.6 mm gaps:** £31–114 over the 8 years (£20–60 of parts), against £53–226 for the grid's air pick at 2 mm and 0.15 g/s, and £87–336 for its balanced ribbon. It passes at worst-case resistance with little to spare (44.6 °C against 45).
- **The price is space:** 77 % added volume with its ducts, against 56 % for the grid's air pick.
- **This is a reversal.** Up to v0.14.0 a side ribbon at 0.03 g/s was the cheapest, because air's fan bill was too high ([AIR.md](docs/AIR.md)). The ranges still overlap, so at your own prices either can win.

### How sure are the picks? (v0.13.0)

The three picks come from one set of inputs, and many of those are uncertain. So the road trip's 23 passing designs were run again under 60 draws of 15 uncertain inputs, all moving together: ambient, cell resistance and conductivity, heat transfer, the ribbon's joint, flow, fan and pump power, and prices ([example](docs/examples/m50_roadtrip_35c_uncertainty.yaml), [how it works](docs/STUDY_FILES.md#uncertainty)). A design competes for a pick only if it passes in at least 90 % of the draws.

![How often each design passes and wins](docs/examples/module_m50_roadtrip_130kmh_35c_uncertainty_picks.png)

- **The lightest pick, air at 0.15 g/s, holds up.** It passes 97 % of the draws and stays the cheapest to own in 83 % of them. The few it fails are hot days with a resistive cell.
- **The balanced ribbon still works, but no longer always (v0.14.3).** With its joint drawn from a full bond to the measured module's average, the 0.05 g/s ribbon passes 95 % of the draws, where a full bond passed them all. The three it fails are hot days with a resistive cell and little coolant.
- **It is seldom the clear choice.** It keeps the balanced pick in 22 % of the draws and air takes it in 75 %. In over a third of the draws air is both lighter and cheaper to run. In nearly all the rest only those two are left on the trade-off front, so neither is more balanced and the cooler one is picked.
- **The lowest-energy pick doesn't hold up.** The 0.02 g/s ribbon with RT42 fails 37 % of the draws, mostly because its PCM doesn't freeze again in time. Among the designs that do hold up, the 0.05 g/s ribbon uses the least energy most often.
- **The ribbon usually costs more to own than air:** 1.7 times as much in the middle draw, 0.9 to 2.9 times in nine draws out of ten.
- **Not in the draws: the air's path.** How many rows each stream crosses, and how big the ducts are, was tried separately: air passes on 0.04–0.27 % of the energy for every path tried ([AIR.md](docs/AIR.md)).

The ranges are judgements, so these are shares of the draws, not the chance that a real pack passes.

## Validation

**Measured cell (Panasonic NCR18650PF):** 48 blind tests (drive cycles, 1C discharge, CC-CV charge) at chamber temperatures from 25 °C to −20 °C, from the open Kollmeyer dataset (CC BY 4.0). One parameter, the chamber's heat-transfer coefficient, is calibrated on one further test.
- **Fully predictive** (current in, voltage and temperature out): median surface-temperature error **0.65 K RMSE**, with 88 % of tests within 1 K. Voltage error is 17–34 mV from 25 °C to 0 °C and 53–70 mV at −10 and −20 °C.
- **Thermal model alone** (measured heat in): **0.60 K** median, 96 % within 1 K, including 20 K self-heating rises at −20 °C.

![Cold-weather validation, before and after v0.4.10](docs/validation/cold_weather.png)

**Fitted cell (LG INR18650-HG2):** 74 tests it never saw, from current alone: 27.1 mV median voltage error and 96% within 1 K (34.7 mV and 93% before v0.9.2 made its resistance fall as it warms). v0.6.8 fixed a bug that had kept most of its cold drive cycles out of the fit. v0.6.19 added a loss in the cold that clears over minutes, which took its −20 °C checks from 75.8 to 60.5 mV. Blind in v0.6.4 it was 59.7 mV; v0.6.5 fixed what that showed (see [docs/FITTING.md](docs/FITTING.md#a-third-cell-fitted-blind-the-lg-hg2)).

**Fitted LFP cell (A123 ANR26650M1B), blind (v0.6.6):** fitted at seven temperatures with no pulse tests (the kinetics from its drive profiles). From 5 to 45 °C its profiles fit to 4–7 mV, and a 25 °C profile at four times the current, never fitted to, comes out at 8.2 mV. At −12 °C it failed (about 100 mV): the cell runs out well before the model, fixed in v0.6.17 (35 and 23 mV from v0.6.19). A C/30 charge ran 35–50 mV above it: LFP's hysteresis, modelled from v0.6.7. Refitted with its slow charges, a held-out charge comes within 7.5 mV (was 41.2), and with the hysteresis in two parts (v0.6.8) its warm discharge profiles are back to 4–7 mV (see [docs/FITTING.md](docs/FITTING.md#fixes-after-v067-v068)).

**Fitted cell (Samsung INR21700-30T):** fitted by `packtherm fit` from its own tests at six temperatures (McMaster, CC BY 4.0), and checked on 82 others from current alone: 25.6 mV median voltage error, 68% within 1 K, all within 1 K at 25 and 40 °C (see [docs/FITTING.md](docs/FITTING.md)).

**Flat cells (v0.7.0), fitted from open data:** the CALB L148N58A (58 Ah prismatic) on 9 held-out drive cycles and pulse tests at 10–40 °C, 10.3 mV median, all within 1 K; the Turnigy Graphene 5000mAh (5 Ah pouch) on 67, 10.9 mV median, within 1.1 K at 25 and 40 °C but weaker in the cold, where it overstates the warming; a 280 Ah LFP prismatic on its one held-out charge, 29 mV, tested only to 0.5C (see [docs/FLAT_CELLS.md](docs/FLAT_CELLS.md)).

**LG M50 (the design cell), measured (v0.6.9):** against the Warwick M50 data (Gulsoy et al., CC BY 4.0), with a thermocouple inside the cell. Its circuit, **derived** from a physics model in v0.4.11, had half the real cell's resistance: on six fresh cells' 2C pulses it dropped 130–200 mV where they dropped 270–400 mV. Scaled ×2.04 on those pulses, it predicts 1C discharges it never saw from the current alone to 18–40 mV (was 114–146), the surface to 0.8–0.9 K and the **core to 0.7–1.4 K** (was 2.2–3.2 K: the heat had been 60 % of the real cell's). The core runs 2–3.5 K above the surface, the model's 1.7–2 K; a tenth of the radial conductivity (BACKLOG item 5) is ruled out. On three cells' drive cycles (8 h each, never fitted on) it is within 34–36 mV (was 44), most of the rest being its open-circuit curve. Checked at 25 °C only (see [docs/VALIDATION.md](docs/VALIDATION.md#lg-m50-measured-v069)).

![M50 against measured data](docs/validation/m50_measured.png)

Before v0.6.9 the derived circuit was checked against the physics model it came from: its heat matches that model within −6 % to +13 % on discharges and pulsed loads at 25, 10 and 0 °C, where the earlier lumped model was up to 42 % high.


**Cooling hardware, against published tests (v0.12.0):**
- **Base cooling, corrected.** An LG M50T and a Samsung 30Q cooled through the base pass 0.139 and 0.115 W/K (Marzook et al. 2022). The model passed a quarter to a third too much, because the resistance at the end of the roll was assumed. Set from these two cells, it is now within 4 % of both. Cold plates run up to 0.5 K hotter on the road trip than before; its picks are unchanged.
- **Air, corrected in v0.14.0.** v0.12.0 said that the one air-cooled module that could be reproduced ran 9–13 K hotter than the model. That was a mistake in the check, which gave every cell unlimited fresh air. With air that warms as it crosses the cells, as in every PackTherm study, the hottest cell comes to 49–57 °C for one to three rows, against 54–56 °C measured. The paper doesn't say how many rows the air crossed, so this is a rough agreement, not a confirmation.
- **Side ribbon, a best case (v0.14.2).** The one ribbon-cooled module with enough detail, built by hand, ran far hotter than the model: its joint was about ten times worse than the full bond the model assumes. Both road-trip ribbon picks still pass with a joint seven times the model's, but not fourteen. Set your own joint with `ribbon_contact_cm2K_W` ([VALIDATION.md](docs/VALIDATION.md#the-side-ribbon-against-a-measured-module-v0142)).
- **Air, against a flow simulation (v0.14.1).** At the cans' own spacing the model's heat transfer is 5–25 % below a detailed 2D simulation of the air, on the cautious side. Up to v0.14.0 its cooling and its fan pressure belonged to two different air paths ([AIR.md](docs/AIR.md)).
- **Ribbon, not checked.** No open test gave geometry, flow and measured heat together.

Method, per-test results and known gaps: [docs/VALIDATION.md](docs/VALIDATION.md). `tests/test_validation.py` guards these numbers in CI.

## What the model covers

- **Cells:** electro-thermal heat from current (equivalent circuit with Butler–Volmer kinetics and a slow branch, temperature- and SOC-dependent, with entropic heat where the cell has data), coulomb-counted SOC, voltage cut-off and CC-CV charging. Library: Samsung INR21700-30T and LG INR18650-HG2 (fitted from tests at −20 to 40 °C), A123 ANR26650M1B (LFP, fitted from tests at −15 to 45 °C), Panasonic NCR18650PF (measured), LG M50 (derived, resistance measured), LG MJ1 (lumped resistance); `packtherm cells` lists them. Earlier and lumped versions of these cells (`M50-DERIVED`, `M50-LUMPED`, `30T-LUMPED` and so on) are listed apart, for comparison only: a lumped model has no voltage limits. Your own cylindrical NMC, NCA or LFP cell can be described from its datasheet (lumped resistance, labelled as less accurate; see below). **Flat cells (v0.7):** CALB L148N58A (58 Ah prismatic), Turnigy Graphene 5000mAh (5 Ah pouch) and a 280 Ah LFP prismatic, each fitted from open test data ([docs/FLAT_CELLS.md](docs/FLAT_CELLS.md)); your own prismatic or pouch cell from its datasheet since v0.8.0 ([docs/STUDY_FILES.md](docs/STUDY_FILES.md#flat-cells-from-a-datasheet)). **Cell profiles (v0.9.0):** any cell's open-circuit voltage, its resistance against temperature after 10 s and 10 minutes, its heat by C-rate and temperature, its reversible heat, charge map and thermal figures, worked out by running its model (`packtherm profile`, and on the site under the cell; [docs/PROFILES.md](docs/PROFILES.md)).
- **Module:** one cell's share of a hex or square array of cans, or of a stack of flat cells. Gap filler: air, PCM (RT31, RT42 and others), PCM + expanded graphite, or a foam pad. Cooling: forced air through the gaps, a bottom cold plate (2D, radius or thickness × height), a side ribbon for cans (2D, radius × angle), or fin plates between flat cells. The coolant warms along the channel with its own thermal mass. Every design is judged on four cells: interior and on the module wall, at the coolant inlet and outlet.
- **Energy:** fan and pump power from flow and pressure drop over the whole loop (laminar coolant channels, cross-flow air over the cans and through its ducts), the radiator fan, and chiller electricity with an ambient-dependent COP and heat leak.
- **Mass:** filler plus cooling hardware built up from sourced dimensions (plate sheets and channels, ribbon walls and ribs, bond lines, pack-level loop, fans and chiller).
- **The cold** (v0.11.1): below 10 °C the pack keeps its heat (the loop bypasses the radiator and the fans stay off until 30 °C), and each design can be tried with heaters: a coolant heater for liquid designs, film heaters on the cells otherwise, with their mass, cost and electricity, run while the cells are below 10 °C and optionally on the plug before the duty. The charge map holds the charge back while the cells are too cold, and a cell discharged below its datasheet limit fails ([docs/COLD.md](docs/COLD.md)).
- **Cost** (v0.11.0): the same parts priced for the whole pack, plus the fan, pump and chiller electricity over the life estimate's years, each as a low–high range in pounds. Every price has its source or is marked as an assumption, and a study file can set its own ([docs/COST.md](docs/COST.md)). The cells, housing, labour and heaters are not counted.
- **Duties:** constant C-rate, a road trip (motorway then rapid charge), WLTC Class 3b through a road-load model, or a current CSV; for stationary storage (v0.8.1), peak shaving after the DOE storage protocol's cycles and plain daily cycling ([docs/STORAGE.md](docs/STORAGE.md)). In a study the charge follows the cell's charge map, as a battery management system would (v0.7.4): held back when the cell is too cold or too hot, and made up afterwards, so a design that keeps the cells in the right band charges on time. Braking on a drive is held back the same way, but not made up (v0.8.2).
- **Speed:** a normal mode for final numbers and a fast mode about 5× quicker for exploring, with the same picks on the example studies ([docs/FAST_MODE.md](docs/FAST_MODE.md)).
- **Battery life** (v0.6.13): capacity left after 8 years (`life_years`) of the duty once a day, from NREL's BLAST-Lite calendar and cycle ageing models (BSD 3-clause, copied in). The M50 and MJ1 have their own models; other cells use the closest by chemistry, marked as a stand-in. An optional `capacity_min_pct` limit fails designs that age too fast.
- **Picks:** the trade-off front of feasible designs, re-checked at worst-case resistance (the published maximum plus a 20 % ageing margin), with designs that fail reported and dropped. Each pick cooled by a flow also gets the least flow per cell at which it still passes at worst case (v0.7.5), to size the pump or fan. Inside each pick (v0.9.1): its hottest cell's temperatures, coolant and current over the duty, and the temperature across the cell at its hottest moment, in the results, as a chart and on the site. On the site, the module in 3D (v0.10): a block of the pick's cells with its plate, fins, ribbon or filler, each cell coloured by its peak. Only four cells are modelled (interior and edge, at the coolant's inlet and outlet); the cells between are interpolated along the flow and drawn without an outline. A slider plays the event (v0.10.1), with the four modelled cells' real temperatures at each moment and the modelled cell cut open; the plate or ribbon is coloured by the coolant along the flow and the filler pales as its PCM melts (v0.10.2), and the view saves as a picture.

**Limits to keep in mind:** the M50 circuit is derived, with its resistance scaled to measured pulses at 25 °C only; the plate and ribbon are 2D slices of a 3D field; flows, pressure drops, the path the air takes, the roll-end resistance of flat cells, wall U-value and pack-level masses are labelled assumptions; only base cooling has been checked against measured hardware, and the one air-cooled module found agrees only roughly, its air path unstated. The full list, ranked by how much each could change a recommendation, is in [docs/BACKLOG.md](docs/BACKLOG.md).

## Quick start

```bash
pip install -e ".[dev]"
packtherm cells                                             # the cell library
packtherm profile M50                                       # a cell's profile page: voltage, resistance, heat
packtherm design M50 --duty roadtrip --t-env 35 --out-dir results/
packtherm design M50 --duty roadtrip --t-env 35 --fast     # about 5x quicker, for exploring
packtherm template --out study.yaml                         # a commented study file to edit
packtherm run study.yaml --out-dir results/                 # results JSON, designs CSV, trade-off and picks charts
packtherm design M50 --c-rate 1.5 --topologies air ribbon --coolant-flows 0.03 0.05 0.08 --gaps 1.5 2 3
packtherm module M50 --cooling ribbon --filler RT31-EG --flow 0.08 --inlet-c 20
packtherm module M50 --compare --duty roadtrip --t-env 35 --edge   # cells on the module wall
pytest -q
```

**Searching instead of a grid** (v0.6.14). Add a `search:` section to a study and its flows, gap and chiller set-point become ranges: pymoo's NSGA-II looks for the lightest and least energy-hungry designs that meet every limit, judging them at worst-case resistance so they survive the picks' re-check, then runs the best again in normal mode. It needs the search extra (`pip install "packtherm[search]"`) and runs from the command line; every key is in [docs/STUDY_FILES.md](docs/STUDY_FILES.md#search). On the 35 °C road trip ([study](docs/examples/m50_roadtrip_35c_search.yaml), 171 designs simulated, about 7 minutes on two cores) it found forced air at 0.141 g/s that needs 0.12 % of the energy moved for its fan, where the grid's air pick needs 0.19 %, and a ribbon at 0.031 g/s at 0.10 % (the grid's: 0.14 %). The air design's gain comes from a wider gap (3.5 mm against 2): less pressure drop for no added mass, but more volume. A search optimises what it is given, so add `volume` to its objectives when the gap is free.

**Which inputs matter most** (v0.6.15). Add a `sensitivity:` section and the study ranks nine uncertain inputs (ambient, cell resistance, heat capacity and conductivity, reversible heat, interface conductivity, heat transfer, flow, chiller set-point) by how much each moves peak temperature, in-cell and cell-to-cell spread, running energy and capacity left, using Morris screening from SALib (`pip install "packtherm[sensitivity]"`, command line). For the road trip's balanced design, a ribbon at 0.05 g/s ([study](docs/examples/m50_roadtrip_35c_sensitivity.yaml), 90 simulations, about 2 minutes): the ambient moves the peak by about 9 K across ±5 K, the cell's resistance by 1.5 K and the flow by 1.2 K, while the interface material and the coolant heat transfer move it by under 0.2 K each. Without a chiller the heat ends up in the 35 °C air, so that, not the path to the coolant, sets the peak. The cell's own conductivity sets the in-cell spread.

**Cells from BPX files** (v0.6.16). `packtherm bpx cell.json` turns a [BPX](https://github.com/FaradayInstitution/BPX) file, the open format for physics-based cell models, into PackTherm cell files: size, mass, heat capacity, open-circuit voltage and reversible heat straight from the file, and a circuit model derived by running the file's DFN in PyBaMM through pulse tests at four temperatures (`pip install "packtherm[bpx-fit]"`). On an LG M50 file written from PyBaMM's Chen2020 set it recovers the can's size and mass exactly and fits the pulse tests to 4.6–4.8 mV, in about 25 s. Its DC resistance at 25 °C is 26.7 mΩ: nearer the measured cells' 33.7 mΩ than the v0.4.11 derivation from O'Regan's set (17.0), but still 20 % low, which is why a derived cell carries a warning to check it against real pulses. Sealed at 1C it runs 5 K hotter than the library M50, because with less resistance it runs on to empty, where heat is highest, instead of stopping at the cut-off. Every key is in [docs/STUDY_FILES.md](docs/STUDY_FILES.md#cells-from-bpx-files).

**Your own cell.** Describe a cylindrical NMC, NCA or LFP cell from its datasheet in a small YAML file, then use the file wherever a cell name goes. Mistakes such as mass in kg or resistance in ohms are caught before anything runs. Every key is in [docs/STUDY_FILES.md](docs/STUDY_FILES.md#user-defined-cells).

```yaml
# my_cell.yaml
name: My 21700 cell
format: 21700
chemistry: NMC
capacity_Ah: 5.0
V_nominal: 3.6
mass_g: 69
DCIR_mOhm: 22
max_discharge_A: 15
```

```bash
packtherm cells my_cell.yaml                                # check it and see the derived properties
packtherm design my_cell.yaml --duty roadtrip --t-env 35 --fast
```

User-defined cells use the lumped resistance model (no voltage model, so no cut-off or constant-voltage charge taper), and their results say so. [`docs/examples/user_cell_mj1.yaml`](docs/examples/user_cell_mj1.yaml) is the LG MJ1 written this way; it gives exactly the library MJ1's results. [`docs/examples/user_cell_lfp_26650.yaml`](docs/examples/user_cell_lfp_26650.yaml) is an LFP power cell. Give the DC resistance: many datasheets list only the 1 kHz AC impedance, which is lower and under-predicts heat. A DC resistance read over seconds still misses the slow losses that build over minutes, so since v0.6.11 the lumped model adds them, tuned by chemistry on the library's fitted cells: its heat moved from 22–64 % of the fitted circuits' on a steady discharge to within −31 to +19 % over steady, pulsed, drive and charge duties (LFP −42 to +27 %). On the M50's measured 1C discharges, which it was never tuned on, the datasheet 30 mΩ now gives a surface rise of 8.0–8.4 K against 8–10.4 K measured (was 5.5–5.9).

**Web app.** Set up a study from a form, starting from the example studies or your own cell (checked as you type), watch it run, then explore the results in an interactive trade-off chart and a sortable table of every design, and download them or the study file. It opens in fast mode, with normal mode one click away. It comes in two forms:

- **The public site** ([omlettehead22.github.io/PackTherm](https://omlettehead22.github.io/PackTherm/)) runs PackTherm in your browser with [Pyodide](https://pyodide.org) (Python compiled to WebAssembly), on several cores at once. The first visit downloads Python and its scientific packages (28 MB); the page keeps them, so later visits load them from the browser. A shared link carries the study, so whoever opens it can run it; to share exact numbers, send the results file, which the site opens. Opening a results file (from the site or from `packtherm run`) reads it in your browser and sends it nowhere, so it is also how to see a run's picks in 3D. CI checks that the browser gives the same results as `packtherm run`.
- **`packtherm serve`** serves the same app at its address (`http://127.0.0.1:8000`), running studies on that machine through the HTTP API below. The Docker image includes it, and so does the wheel attached to each [GitHub release](https://github.com/omlettehead22/packtherm/releases) (`pip install` the wheel's URL; no Node needed). When installing from source, build the app first: `cd web && npm ci && npm run build` (Node 20 or later). [web/README.md](web/README.md) covers development.

**HTTP API.** `pip install "packtherm[api]"`, then `packtherm serve` (or `docker build -t packtherm .`) runs studies over HTTP: submit a study as JSON, check its progress, fetch the results. Interactive docs are at `/docs`; examples, limits and API keys are in [docs/API.md](docs/API.md).

```python
from packtherm import LG_M50, Coolant, Layout, Module, SideRibbon, compare_modules
from packtherm.ev import road_trip_duty

duty = road_trip_duty(LG_M50)
module = Module(Layout("hex", 3.5), "RT42", SideRibbon(coolant=Coolant(flow_g_s_per_cell=0.02)))
(row,) = compare_modules(LG_M50, [module], duty, T_ambient_C=35)
print(f"outlet cell {row['T_peak_outlet_C']:.1f} °C, cell-to-cell {row['cell_to_cell_K']:.1f} K")

from packtherm.study import load_study

run = load_study("docs/examples/m50_roadtrip_35c.yaml").run()
print(run.result.summary())  # run.to_json() is the results document
```

**Cell test data.** `packtherm data <file>` reads a cell test (CSV, or MATLAB `.mat` as the Kollmeyer datasets ship) and converts it to seconds, amps with + = discharge, volts and °C. It finds the columns of the common tester exports, checks the units, works out the current's sign from the voltage, and flags gaps, repeats and missing rows. It then labels the parts of the test: rests, pulses, constant-current steps, CC-CV charges and drive cycles. See [docs/TEST_DATA.md](docs/TEST_DATA.md).

**Fitting a cell model.** `packtherm fit tests.yaml` fits PackTherm's circuit model to a cell's tests at several temperatures: pulse tests, steps, discharges and drive cycles, listed by temperature. A pulse test is optional where there are discharges or drive cycles (v0.6.6): the kinetics then come from their sudden changes in current. Slow charges from empty give the cell hysteresis (v0.6.7, for LFP). It writes a fitted cell file and an HTML report: the values by temperature, each with its source and 95% range, where the model is valid, its errors on what it was fitted to and on tests it never saw, the data warnings, and each input's SHA-256. Fitted at three temperatures or more, with a cell named for size and thermal properties, the file goes straight into a study (`cell: my_cell.yaml`), and the study warns when a run goes beyond what the tests covered.

Tests the fit never saw were predicted from their current alone, as a study runs the cell:

- **Panasonic NCR18650PF**, five temperatures (−20 to 25 °C), 43 tests: 26.4 mV median voltage error, against 32.7 mV for the hand-tuned library cell; 81% within 1 K, against 86%.
- **Samsung INR21700-30T**, six temperatures (−20 to 40 °C), 82 tests: 25.6 mV, and 68% within 1 K (all within 1 K at 25 and 40 °C; the cold is weaker). It is in the library as `30T`.
- **LG INR18650-HG2**, six temperatures, 74 tests: 27.1 mV, and 96% within 1 K (v0.9.2; 34.7 mV and 93% before). Fitted blind in v0.6.4 (59.7 mV), it showed a middle branch taking the slow branch's place and a capacity that moves with temperature; v0.6.5 fixes both. v0.6.19 adds its loss in the cold, which clears over minutes (36.6 mV before). It is in the library as `HG2`.

- **A123 ANR26650M1B** (LFP), seven temperatures (−15 to 45 °C), fitted blind without pulse tests (v0.6.6), refitted with hysteresis (v0.6.7, in two parts from v0.6.8), with a cold loss branch from v0.6.17, 4 checks: 14.6 mV at 25 °C, 23–35 mV at −12 °C (91–102 before v0.6.17), a held-out C/30 charge 14.2 mV over 10–95% (counted from its full end); refitted in v0.9.2 so its resistance falls as it warms. It is in the library as `A123`.

The 30T and the HG2 fitted again without their pulse tests (v0.6.6) gave checks about as good (29.4 and 35.4 mV), so the method holds without them; the branch values differ, and a pulse test still measures them better. See [docs/FITTING.md](docs/FITTING.md).

**Study files.** A study (cell, duty, ambient, limits, design space, options, normal or fast) can be written as one YAML or JSON file; `packtherm design` flags build the same document. Every key is described in [docs/STUDY_FILES.md](docs/STUDY_FILES.md). Each example study in [`docs/examples/`](docs/examples/) has its file and its results JSON, and every number this README quotes from them is checked in CI (`tests/test_docs.py`). CI also re-runs the examples in fast mode and checks they still match their committed results (`tests/test_examples_rerun.py`).

A module study of about 40 designs takes 2–3½ minutes on two cores, or under a minute with `--fast` (peaks within about 0.1 K of normal mode; see [docs/FAST_MODE.md](docs/FAST_MODE.md)). `packtherm design --help` lists every design variable and limit.

## Roadmap

| Version | Scope |
|---|---|
| **v0.1–v0.2** | The MATLAB thesis solver ported to Python with parity tests; heat from an electro-thermal cell model; a cell library with datasheet limit checks |
| **v0.3** | Design advisor: cooling × PCM sweeps, feasibility, the trade-off front and three picks, a worst-case-resistance re-check; validated on 48 blind tests of a measured cell |
| **v0.4** | The module: packed cells with air, PCM or composite filler; forced air, a bottom plate and a side ribbon (2D); the coolant warming along its channel; whole-loop pump, fan and chiller energy; hardware mass from sourced geometry |
| **v0.5** | A tool others can use: fast mode, study files, your own NMC, NCA and LFP cells from datasheets, an HTTP API and Docker image, a web app, and a public site that runs PackTherm in the browser |
| **v0.6** | Cells from measured data: fitting from cell tests, a library of fitted cells (Samsung 30T, LG HG2, A123 LFP) and the LG M50 checked against its core temperature, LFP hysteresis and cold losses, battery life, design search, which inputs matter most, cells from BPX files, and a showcase on this README and the site (v0.6.18) |
| **v0.6.21** | Phase-change material as its own section of the site, every PCM design compared with the same cooling and air, re-freezing between peaks, and four studies on when PCM pays ([PCM.md](docs/PCM.md)). Before it (v0.6.19–v0.6.20): the NMC cells in the cold ([FITTING.md](docs/FITTING.md#the-nmc-cells-in-the-cold-v0619)) and a brief for every section of the site |
| **v0.7.5** | The least flow each pick passes at. Before it (v0.7.4): charging that follows the datasheet's charge map. Before that (v0.7.3): heat at the tabs of flat cells. Before that (v0.7.2): reversible heat for the flat NMC cells. Before that (v0.7.0–v0.7.1): pouch and prismatic cells: a flat-cell model, three cells fitted from open data (CALB 58 Ah prismatic, Turnigy 5 Ah pouch, 280 Ah LFP), and stacks cooled by a cold plate, fin plates, air through the gaps, or PCM or foam pads ([FLAT_CELLS.md](docs/FLAT_CELLS.md)) |
| **v0.8.0** | Your own prismatic and pouch cells from a datasheet, with their charge map and a resistance in the cold; the lumped model checked against the fitted flat cells ([STUDY_FILES.md](docs/STUDY_FILES.md#flat-cells-from-a-datasheet)) |
| **v0.9.2** | The profiles' findings checked: fitted resistances now fall as a cell warms (every fitted cell refitted; the HG2's checks 34.7 → 27.1 mV), and the 280 Ah LFP on its measured conductivity and heat capacity, compared with a published adiabatic charge. Before it (v0.9.1): inside each pick, its hottest cell's run over the duty and the temperature field across it at its peak. Before that (v0.9.0): cell profiles, any cell's voltage, resistance against temperature, heat by C-rate and temperature, reversible heat and charge map, from its own model, as a page and on the site ([PROFILES.md](docs/PROFILES.md)) |
| **v0.10.2.1** | The README and FITTING.md brought up to date with what has shipped. Before it (v0.10.2): the coolant and the PCM in the 3D view: the plate or ribbon coloured by the coolant along the flow and the filler paling as it melts, at each moment; the view saved as a picture; each design's run kept once in a results file. Before that (v0.10.1): the 3D view over time: a slider plays the event, the four modelled cells' real temperatures at each moment and the cut-open cell's field nearest it; results files written more compactly. Before that (v0.10.0.1): the 3D view made sturdy, checked in a browser on every cooling type, cell shape and packing. Before that (v0.10.0): the module in 3D, on the site: each pick's cells laid out with their cooling hardware, coloured by their peaks, the modelled cell cut open beside them, and a table of the same cells. PackTherm models four cells' shares, not the whole module, so the cells between are interpolated and drawn as such |
| **v0.11.3** | Braking energy counted: what the cells take back on a drive with braking, and what the charge map refuses, which now counts in the running energy, the picks and the cost. Before it (v0.11.2): example studies and presets for cost and the cold: the hot road trip searched for the cheapest pack to own, a cold commute that shows what a heater wins back in braking, both cold studies on the site, and refused braking counted in the results. Before that (v0.11.1): the cold: a pack that keeps its heat below 10 °C, heaters as design choices (coolant or film, with mass, cost and electricity), pre-warming on the plug, a cold morning (a cold soak, a short drive, a rapid charge), and the cold limits ([COLD.md](docs/COLD.md)). Before v0.11.1 (v0.11.0): cost per pack: each design's cooling parts priced for the pack, and its fan, pump and chiller electricity over the life estimate, as low–high ranges in pounds with every price sourced or marked as an assumption; on the picks, in the table, across the trade-off chart and as a search objective ([COST.md](docs/COST.md)) |
| **v0.12.0** | The cooling checked against published tests: base cooling corrected from two measured cells (cold plates up to 0.5 K hotter on the road trip), one air-cooled module compared (its verdict corrected in v0.14.0), and what is still unchecked ([VALIDATION.md](docs/VALIDATION.md#cooling-hardware-against-published-tests-v0120)) |
| **v0.13.1** | The site recovers by itself when a download stalls, and shows how sure the road trip's picks are. Before it (v0.13.0): how sure the picks are: every passing design under many draws of its uncertain inputs, with how often each passes and how often it would still be the pick ([STUDY_FILES.md](docs/STUDY_FILES.md#uncertainty)) |
| **v0.14.3** | How sure the picks are, rerun with a ribbon joint that may be poor: air holds up best, and the balanced ribbon passes 95 % of the draws instead of all. Before it (v0.14.2): the side ribbon against a measured module: the model's joint is a best case, about ten times better than the hand-built one tested, and can now be set (`ribbon_contact_cm2K_W`). Before that (v0.14.1): air cooling put right: how well air cools and what its fan uses now come from the same path through the cells, checked against a flow simulation. Air on the hot road trip needs half the flow and a tenth of the energy, and becomes the cheapest pick to own ([AIR.md](docs/AIR.md)). Before that (v0.14.0): air that goes round the cells, and the v0.12.0 air test corrected: the module doesn't run 9–13 K hotter than the model after all ([VALIDATION.md](docs/VALIDATION.md#cooling-hardware-against-published-tests-v0120)) |
| **v0.15.1.1** (current) | The library's 280 Ah LFP corrected in the cold: its 15 °C open-circuit curve was flat, so below about 20 °C its heat was too high and at 0 °C it stopped at once. Before it (v0.15.1): fitting a cell 14 times quicker with the same results, and able to run in the browser. Before it (v0.15.0): your own cell's test files on the site: they are read, sorted and plotted in your browser, and checked for what a fit still needs, with a sample cell to try ([TEST_DATA.md](docs/TEST_DATA.md#on-the-site-v0150)) |
| Next | The fit's page on the site, then its results and the cell in a study |
| Later | A generic circuit model (your choice of RC branches); licence and PyPI |

Every version is in [CHANGELOG.md](CHANGELOG.md) and its own [release](https://github.com/omlettehead22/PackTherm/releases).

Results from earlier versions, as they stood at the time, are in [docs/HISTORY.md](docs/HISTORY.md).

## Repository layout

```
src/packtherm/        the package: cells, user_cells, ecm, electrothermal, model (1D), model2d, module, hardware,
                      cost (cost per pack), module_design, study (study files), design, ev, materials, report, validation, testdata, intake, cli,
                      profile (cell profiles), storage (storage duties), search (NSGA-II), sensitivity (Morris),
                      life (BLAST-Lite ageing), bpx and bpx_fit (BPX files)
src/packtherm/fitting/  fitting a cell model to test data: OCV, state of charge, the circuit fit, test list,
                      cell file, electro-thermal checks, report
src/packtherm/api/    the HTTP API (FastAPI): settings and limits, jobs, endpoints; serves the web app
src/packtherm/browser.py  the in-browser engine's side in Python (the study in steps, for Web Workers)
web/                  the web app (React + TypeScript, built with Vite into src/packtherm/web_static/, or
                      as the public site with the in-browser engine: web/scripts/build_pages.py);
                      web/src/module3d/ is the 3D module view (layout, colours, time, three.js scene)
src/packtherm/data/   WLTC Class 3b trace (UN GTR 15), NCR18650PF and LG M50 OCV tables, and the six fitted cells:
                      30T, HG2, A123, CALB 58 Ah, Turnigy 5 Ah and the 280 Ah LFP
validation/           dataset preparation, identification, M50 derivation and checks, processed test data
docs/examples/        example study files, their results (JSON, CSV, charts) and module comparisons
docs/figures/         model picture and 2D fields, with the scripts that draw them
docs/validation/      validation figures and per-test results
docs/VALIDATION.md    validation method and results
docs/BACKLOG.md       known issues and improvement plan
docs/FAST_MODE.md     fast and normal modes: settings, speed and accuracy
docs/STUDY_FILES.md   study, cell and results file formats
docs/TEST_DATA.md     reading cell test data: formats, columns, units, sign, checks, parts
docs/FITTING.md       fitting a cell model: the tests it needs, the method, the fitted cell file, results
docs/FLAT_CELLS.md    pouch and prismatic cells: the flat-cell model, the fitted cells, tabs, the lumped check
docs/PROFILES.md      cell profiles: what they show, and what they found
docs/STORAGE.md       stationary storage duties and the 280 Ah example
docs/PCM.md           phase-change material: when it pays, re-freezing, the four studies
docs/COST.md          cost per pack: what is counted, every price with its source, your own prices
docs/COLD.md          the cold: a pack that keeps its heat, heaters, pre-warming, a cold morning
docs/API.md           the HTTP API: endpoints, limits, keys, settings
docs/HISTORY.md       earlier versions, thesis results and figures (docs/history/)
CHANGELOG.md          every version's changes
tests/                parity, physics, module, design and validation tests
matlab/               original thesis code and reference results
```
