# Changelog

## 0.15.1.1

The library's 280 Ah LFP cell corrected in the cold. **If you ran a study with it (`LFP280`) below about 20 °C, run it again.**

- **What was wrong:** its open-circuit voltage at 15 °C was flat, so it held no information about the charge left. Studies use that curve below about 20 °C. The cell made too much heat there (at 0.5C, 79 W at 10 °C; now 38 W), and at 0 °C it stopped almost at once.
- **Why:** adding the cell's own voltage drop back to its slow discharge lifted the curve's empty end above the rest, and the step that makes the curve rise with charge then lifted all of it. The drop near empty is now added back only as far as the curve above it.
- **The fit no longer depends on luck.** With 0.1 mV of noise on the measured voltages, as a tester has, it used to end somewhere much worse; now it ends in the same place.
- **Warm studies move a little.** At 25 °C and 0.5C the cell makes 28 W, was 26, and at 35 °C 22 W, as before. The peak-shaving example at 30 °C ([STORAGE.md](docs/STORAGE.md)) keeps its picks, and its cooled designs peak within 0.1 K of before.
- **Not everything gains.** The one held-out charge goes from 26.1 to 28.7 mV, and the heat of a 0.5C charge is now 17 % above a published measurement on a cell of its size (was 13 %). Below 15 °C the cell is still an extrapolation.
- **The other fitted cells are unchanged.** All six were refitted, with and without noise; none has this weakness.
- **New warning** in a fit's report when a temperature has no pulses left to fit its resistance to.


## 0.15.1

Fitting a cell is 14 times quicker, and runs in the browser's engine.

- **Three temperatures of the Samsung 30T now fit in about a minute, was 14 minutes 25** (`packtherm fit`, one core, the same machine).
- **In a browser it takes about two minutes,** with the same values as `packtherm fit`. CI now fits the sample cell in Chromium and compares the two. The site's page to run it from comes next.
- **Same model, same data, nothing thinned.** The fit used to replay its tests one sample at a time in Python. It now replays them together with compiled arithmetic (`packtherm.fitting.replay`), to within 10 nanovolts of the old replay.
- **Every fitted cell refitted and compared.** The Samsung 30T, CALB and Panasonic come out the same in every number the fit gives. On the LG HG2, A123, Turnigy and 280 Ah LFP, only values or ranges their tests barely pin down move. The library's cells are unchanged.
- **Python API:** `fit_cell(..., progress=)` and `run_test_list(..., steps=)` report progress.

## 0.15.0

Your own cell's test files on the site: the first step to fitting a cell there.

- **New page: [Your cell's test files](https://omlettehead22.github.io/PackTherm/#/tests).** Drop in the files from your cell's tests. Each is read and plotted, sorted by what it is for (a slow discharge, a pulse test, a drive cycle and so on) and given its temperature. You can correct both.
- **It says what is missing.** The page checks the files together and says whether they are enough for a fit, whether design studies could use the fitted cell, and what to test next if not.
- **Your files stay on your computer.** They are read by PackTherm in your browser; nothing is uploaded.
- **A sample cell to try:** thirteen tests of a Samsung 30T at 40, 25 and 0 °C (Kollmeyer and Skells, CC BY 4.0).
- **The fit doesn't run on the site yet.** The page writes the test list, and `packtherm fit tests.yaml` runs it on your computer. Fitting on the site is next.
- **More testers' files are read,** on the site and by `packtherm data` and `packtherm fit`: tables that start below lines about the test, units in a row of their own, decimal commas, and files that aren't UTF-8. Files that were read before are read as before.
- **Checked on real files:** from its files alone, the page builds the same test list for the Samsung 30T as the one written by hand for its published fit.
- **Python API:** `packtherm.intake` (`describe`, `assess`, `test_list`).

## 0.14.3

How sure the picks are, now that the ribbon's joint may be poor.

- **New uncertain input: `ribbon_joint`.** An `uncertainty:` study now also draws extra resistance in the ribbon's joint, from the study's own (a full bond) to the average of the module 0.14.2 checked, 70 cm²K/W. The other inputs' draws are the same as before, so what changed is the joint alone.
- **The hot road trip, rerun:**
  - **Air at 0.15 g/s** (lightest and cheapest to own) passes 97 % of the draws, as before. It has no such joint.
  - **The balanced ribbon** passes 95 %, where it passed them all.
  - **The lowest-energy pick** (0.02 g/s with RT42) passes 63 %, down from 77 %. It didn't hold up before either.
- **Read the balanced pick with care.** The ribbon keeps it in 22 % of the draws (was 60 %) and air takes it in 75 %. Often only those two are left to choose from; then neither is more balanced, and the cooler one is picked.
- **Corrected:** 0.14.1 said that air takes the balanced pick because it is far lighter for nearly the same energy. In most of those draws it was both lighter and cheaper to run.
- **The range is a judgement.** It rests on one module built by hand; a production bond should be nearer the good end, and the joint is drawn evenly across the range.

## 0.14.2

The side ribbon, checked against a measured module for the first time.

- **Found: the model's ribbon is a best case.** Twenty 21700 cells round a wavy aluminium tube (Khoharo et al. 2026, [Applied Thermal Engineering 290, 130185](https://doi.org/10.1016/j.applthermaleng.2026.130185)) ran 7–31 K above their coolant on their outer rows, where the model gives 2–10 K. The joint between the tube and the cells explains it: about ten times worse than the full bond the model assumes, at all three discharge rates.
- **New setting: `ribbon_contact_cm2K_W`,** the extra resistance in the ribbon's joint. 0, the default, is a full bond, so no result changes. The measured module, built by hand, comes to about 40 to 110.
- **What a poor joint does on the hot road trip:**
  - Both ribbon picks still pass with 40 cm²K/W more, about seven times the model's joint and coolant film.
  - At 80 both fail at worst-case cell resistance, and the ribbon needs twice the flow.
- **How sure:** it is one module, and the paper doesn't give the cells' heat, so that is worked out from how fast the module warmed without cooling. With half as much heat again the joint would still be four to ten times worse than the model's. No measured production bond was found.
- **Python API:** `SideRibbon.R_contact`, and `simulate_rtheta(..., both_sides=True)` for a can cooled on two opposite sides.

## 0.14.1

Air cooling put right. **It changes results: air designs now need about half the flow and far less fan energy, and on the hot road trip air is the cheapest pick to own instead of the dearest.**

- **Fixed: air's cooling and its fan pressure belonged to two different packs.** The model used 30 W/m²K, which is what air does when each stream crosses one row of cells, and 200 Pa, which is what about six rows take. Both now come from the same path, by published correlations for banks of cylinders.
- **New settings for the path the air takes:**
  - `air_rows` (1 to 20, 4 by default): how many rows of cells each stream crosses. More rows make the air faster, so it cools better and takes more fan power.
  - `air_duct_speed_m_s` (10 by default): how fast the air moves in the ducts beside the cells. Slower saves fan power and takes more space.
- **The ducts' space now counts** in the volume an air design adds: for the M50, 56 % added volume against 32 % before. The ribbon's is 50 %.
- **What it changes on the 35 °C road trip:**
  - **Lightest pick:** air at 0.15 g/s per cell and 0.19 % of the energy moved (was 0.3 g/s and 1.91 %), £53–226 over 8 years against £87–336 for the balanced ribbon. The other two picks are the same.
  - **Cheapest to own, by a search:** air at 0.113 g/s through 3.6 mm gaps, £31–114. It was a ribbon.
  - **How sure:** that air pick passes 97 % of 60 draws of the uncertain inputs and is the cheapest to own in 83 % of them. The balanced ribbon still passes them all.
- **On the 1.5C continuous discharge,** which no design passed before, air at 0.6 g/s now does, with its fans taking 4.7 % of the energy.
- **Flat cells:** the cooling is the same; the ducts lose less pressure, so the CALB's air pick uses 0.26 % of the energy instead of 0.43 %. The 280 Ah storage example's ducts are now sized for its gentle flows, not an EV's, so they take little space (6.7 % added volume in all) and its fan more, 0.14 % against 0.08 %. The picks are the same.
- **Does it depend on the path assumed?** The size of the fan bill does; the conclusion doesn't. From 1 to 6 rows and ducts from 5 to 15 m/s, a passing air design uses 0.04–0.27 % of the energy.
- **Checked against a flow simulation** of air through the cans at their own 2 mm spacing, closer than the correlations were measured on. The model's heat transfer is 5–25 % below the simulated, on the cautious side; its pressure drop past the cells is 3–40 % below. It is finer physics, not a measurement. [AIR.md](docs/AIR.md) has the method, tables and limits.
- **Uncertainty study:** the air's heat transfer is now drawn from × 0.75 to 1.35 (was 0.5 to 1.3, on the air test that 0.14.0 found had been compared wrongly).
- **Not modelled:** air sharing itself unevenly between the streams. It is likely when the cells take much less pressure than the ducts, so be wary of one or two rows.
- **Python API:** `AirFlow.h` is now `h_contact(cell, layout)`, and `pump_power_W_per_cell` takes the cell and layout, as for the liquid designs. `h_ref`, `dp_ref_Pa`, `gap_ref_mm`, `gap_mm` and `with_h` are gone; `h_scale` scales the heat transfer.
- **Regenerated:** every example with air-cooled designs.

## 0.14.0

The path the air takes, and a correction to the air test in 0.12.0.

- **Corrected: air is not modelled 9–13 K too cold.** 0.12.0 said that the one air-cooled module that could be reproduced (six 32700 cells in 2.5 m/s of air) ran that much hotter than the model. The mistake was in the check, not the model: it gave every cell unlimited fresh air. PackTherm's studies let the air warm as it takes the cells' heat, and with that the hottest cell comes to 48–52 °C if the air crosses one row, 50–55 °C for two and 52–57 °C for three, against 54–56 °C measured. The model itself was right, so no study's temperatures change; one input range does need setting again (below).
  - It is a rough agreement, not a confirmation: the paper doesn't say how many rows the air crossed, and its cells differed by 1.4 K where the model has 7–9 K.
- **New: air that goes round the cells.** `air_bypass_pct` (0 to 90 %, 0 by default) is the share of the fan's air that misses the gaps between the cells. It costs fan power and cools nothing. On the hot road trip, the air pick at the same fan flow peaks 1.2 K hotter with 30 % going round, and still passes.
  - At a fixed fan flow the fan uses less, because less air is pushed through the gaps. For the same cooling, going round costs more.
- **No separate value for the first row of cells.** Published correlations put the first row's heat transfer at 27 W/m²K at the air pick's flow and the rest higher; the model uses 30 throughout, which is about right for the first and cautious for the rest.
- **Known: the uncertainty study's lower range for air (× 0.5) came from that check,** so it probably makes air look less certain than it is. 0.14.3 will set it again and rerun the study.

## 0.13.1

The site recovers from a stalled load, and shows how sure the picks are.

- **Fixed: the engine could load for ever.** If a download stopped part-way, the site waited for it without end and said nothing (it happened in CI on the v0.12.0 merge). Now:
  - a download with nothing arriving for 20 seconds is cut and tried again, up to three times; a slow one that keeps moving is left alone;
  - a worker that goes silent while loading (90 seconds) is replaced once, from the files already kept;
  - if that fails too, the header says so and offers **Try again**, without reloading the page or losing the form, and the study is checked again once the engine is up;
  - a browser whose storage hangs no longer blocks the load, and an engine that stopped by itself is replaced at the next check or run.
- **New: the header counts the megabytes received** while the engine loads.
- **New on the site: how sure are the picks?** The hot road trip's uncertainty result from v0.13.0: how often each pick passes, how often it is still the pick, what it costs, and what that means. It is on the start page, and under the picks when that example is run. It is a finished result, not a live run, which takes close to an hour on two cores; for your own study, use the command line.
- **Checked in a real browser in CI:** a first visit where two downloads never answer has to recover by itself.

## 0.13.0

How sure the picks are. A study judges every design at one set of inputs, though many of those are uncertain. A study file can now ask how often its picks survive when they all move.

- **New: an `uncertainty` section in study files.** It runs the grid study, then every design that passes it under many draws (60 by default) of 14 uncertain inputs moving together. Every design meets the same draws. For each design it reports the share of draws in which it passes, the spread of its peak, energy and cost, and how often it would be the lightest, lowest-energy, balanced or cheapest pick. A design has to pass in 90 % of the draws (`min_pass_pct`) to compete.
  - **Inputs:** ambient, cell resistance, heat capacity, conductivity and reversible heat, the interface, air and coolant heat transfer, flow, the roll-end resistance, fan and pump power, electricity and every part's price. Each range can be changed ([STUDY_FILES.md](docs/STUDY_FILES.md#uncertainty)).
  - **Air heat transfer goes down to half,** because the one air-cooled module test found in v0.12.0 ran hotter than the model.
  - **Command line only,** like search and sensitivity; no extra packages.
- **New example: how sure the road trip's picks are** (`docs/examples/m50_roadtrip_35c_uncertainty.yaml`, 1,380 simulations, 55 minutes on 2 cores).
  - **Balanced (ribbon, 0.05 g/s):** passes every draw, keeps its pick in 97 % and is the cheapest to own in all.
  - **Lowest energy (ribbon, 0.02 g/s, RT42):** fails 23 % of the draws, mostly because the PCM doesn't freeze again in time. The study's own worst-case check, which moves only the resistance and checks the peak and recovery at one ambient, had passed it.
  - **Lightest (air, 0.3 g/s):** passes exactly 90 %, so it is on the cut-off. It costs more to own than the balanced ribbon in every draw.
  - **The cut-off matters:** at 95 % instead of 90 %, air at 0.3 g/s no longer competes and the balanced pick becomes air at 0.6 g/s in 57 % of the draws. The ribbon stays the cheapest to own in all of them.
- **The shares are of the draws, not the chance a real pack passes.** The ranges are judgements, not measured spreads.

## 0.12.0

The cooling hardware, checked against published tests. Until now only single cells had been checked. One assumption was wrong and is corrected, one disagreement is unexplained, and the rest still has no test to check it against.

- **Fixed: cold plates cooled cans too well.** The resistance between the end of the roll and the can's base was assumed (5e-4 m²K/W). Marzook et al. (J. Energy Storage 2022) measured the heat two cells pass through their base, and the model passed 32 % too much for the LG M50T and 23 % too much for the Samsung 30Q. It is now **1.0e-3 m²K/W** for cans, within 4 % of both. Flat cells keep the old assumption: no test of one was found.
- **What it changes:** cold plate designs without a chiller run up to 0.5 K hotter on the 35 °C road trip, and up to 0.9 K on the 30 °C climb. Air, ribbon and sealed designs don't change.
  - **Picks:** the same in every example but one.
  - **The exception, "PCM or more flow?" (cold plates only):** 0.05 g/s with air used to be every pick. It now fails at worst-case resistance by 0.5 K, so the picks are 0.1 g/s with air (lightest) and 0.05 g/s with RT42-EG (balanced and lowest energy). The page's old answer, "more flow wins", is corrected.
  - **One verdict** on the 39-design road trip: 0.02 g/s, 15 °C chiller and RT31-EG is no longer ready again in time (24 → 23 pass).
- **Found, not explained: air may be modelled too kindly.** *(Wrong: corrected in 0.14.0.)* The one air-cooled module that could be reproduced (six 32700 cells in 2.5 m/s of air) ran 54–56 °C where the model gives 43–46 °C. The model's heat transfer is at the low end of standard correlations, and the paper doesn't say how the air was led past the cells, so nothing was changed. Treat air designs as the best case.
- **Still unchecked:** the side ribbon, the cold plate's channels, the coolant warming along a module, and pressure drops.
- **Fixed: the least flow kept no heater.** For a heated pick cooled by a flow, the search for its least flow ran the design without its heater (since v0.11.1). No example's pick was affected.
- **New:** `validation/check_modules.py` and its results, with tests that hold the base-cooling match. `BottomPlate.R_end` takes your own value; left at `None` it depends on the cell's shape.
- **Fast mode, one close call:** the cold plate at 0.05 g/s with a 15 °C chiller and RT31-EG now sits 0.07–0.10 K over the 5 K in-cell limit in normal mode and just passes in fast mode, on two of the example studies. The picks are the same in both ([FAST_MODE.md](docs/FAST_MODE.md)).
- **Regenerated:** every example with cans, the cooling comparison tables and the temperature-field figure.

## 0.11.3

Braking energy, counted. The WLTC duty always sent braking back to the battery (70 % from the wheels, up to 80 kW), but the results didn't say what it was worth, and the picks didn't credit a design that kept the cells able to take it.

- **New: braking taken back.**
  - `regen_in_Wh` per cell and `regen_in_kWh` for the pack: the braking energy the cells took back, at their terminals.
  - `regen_recovered_pct`: its share of the braking the drive offered (taken back plus refused).
  - The site shows it on the pick cards, and a "Braking back" column in the table, for any duty with braking.
- **Changed: refused braking counts in the running energy.** Braking the charge map refused (cells too cold or too hot to charge) is energy the friction brakes threw away and the car has to make up. It now counts in the running energy with the fans, pumps, chiller and heater, so the picks, a search's `energy` objective and the lifetime cost all credit a design that keeps the cells able to take braking.
- **Changed: refused braking is measured at the cell's terminal voltage** at the moment it was refused, not the nominal voltage (`regen_lost_Wh`, `regen_lost_kWh`).
- **Unchanged: every study without refused braking.** The road trip, constant and storage duties have no braking, and the hot WLTC example refuses none: its rerun gives the same numbers in every column, with the new ones added.
- **Found, the cold commute again (30T, three WLTC cycles at −10 °C):** the heater now pays for itself in the results.
  - **No heater:** the pack takes back none of its 2.65 kWh of braking.
  - **A 3 kW heater:** spends 1.62 kWh and the pack takes back 2.21 kWh, 82 % of it.
  - **The heated pack is now the lowest-energy pick:** 14.4 % of the energy moved against 21.1 %, and £429–2,185 over 8 years against £503–2,532. In v0.11.2 no pick had a heater.
- **Regenerated:** the cold commute and the hot WLTC examples.

## 0.11.2

Example studies and site presets for cost and the cold. One new result column, and one fix the new examples turned up.

- **New example: the cheapest pack to own** (`docs/examples/m50_roadtrip_35c_cost_search.yaml`). The hot road trip searched for the least lifetime cost against the least mass.
  - **The cheapest found:** a side ribbon at 0.03 g/s, £80–300 over 8 years (£63–217 of parts). That is below the grid's balanced pick at 0.05 g/s (£87–336), and it still passes at worst-case resistance.
  - **Air gets cheap by opening the gap:** at 3.6 mm and 0.245 g/s its fans use about 1,060 kWh over 8 years against 5,010 kWh at 2 mm and 0.3 g/s. That makes £89–405 instead of £346–1,699, for the same mass but 51 % added volume against 32 %.
  - **The two cost ranges overlap,** so prices you put in decide.
- **New example: a cold commute** (`docs/examples/cold/30t_cold_commute_m10c.yaml`, the Samsung 30T on three WLTC cycles at −10 °C).
  - **The cost of a cold pack is braking:** below 0 °C the charge map refuses the braking current, 2.4 kWh of it for the pack without a heater.
  - **A 3 kW heater roughly pays for itself:** it spends 1.62 kWh and wins back 1.98 kWh, at the cell's nominal voltage, before charging losses.
  - **The picks still choose no heater,** because the running energy doesn't credit the braking. COLD.md says so.
- **New result: refused braking.** `regen_lost_Wh` per cell and `regen_lost_kWh` for the pack: the braking energy the charge map refused, at the cell's nominal voltage. It is reported only; the running energy, picks and cost don't count it.
- **New presets on the site:** "Cold morning: heater or not?" and "Cold commute: does a heater pay?".
- **The in-browser engine check now covers the cold.** CI opens both cold presets, runs a small cold study (film and coolant heaters, a pre-warm) in the browser, and checks its results file against `packtherm run`.
- **Fixed: search file names.** A search with objectives other than mass and energy wrote its files under the same name as the plain search of the same study, overwriting them. Its name now carries the objectives (`..._search_mass_cost_...`).
- **Docs:** README findings for both examples, a "found" section in COST.md and a second in COLD.md.

## 0.11.1

The cold. PackTherm could already run a cold study, but nothing could warm the pack, so a cold study could only say a design was bad. Now the pack keeps its heat the way a real one does, and each design can be tried with heaters ([docs/COLD.md](docs/COLD.md)).

- **New: a cold study keeps its heat.** A study is cold when `ambient_C` is below `options.heat_to_C` (10 °C). Then:
  - **The liquid loop bypasses the radiator** until the coolant passes `options.cool_from_C` (30 °C), as a thermostat valve does. The loop's own coolant gets a heat capacity (1.5 kg in a 60 kWh pack, an assumption).
  - **The fans of an air design stay off** until the cell passes 30 °C.
  - **Recovery is reported, not required.**
  - **Warm studies are unchanged:** all the existing example studies give the same numbers.
- **New: heaters, as design choices.** `design_space.heaters_kW` lists powers per pack to try (default `[0]`: none).
  - **Liquid designs:** a coolant heater in the loop, limited to its power and to `options.heater_max_C` (40 °C) at its outlet.
  - **Air and sealed designs:** film heaters on the cells.
  - **When they run:** while the cell is below `heat_to_C` during the duty. The inlet and edge cells' heaters follow the outlet cell's.
  - **Mass:** 0.2 kg/kW for a coolant heater (BatPaC v5.0), 1 kg/kW for film heaters (an assumption).
  - **Cost:** £15–40 per kW (coolant; the low end is BatPaC's, read from its table approximately) or £10–60 (film; an assumption).
  - **Electricity:** counts in the running energy and lifetime cost.
  - A warm study ignores heaters, and says so.
- **New: pre-warming and a cold morning.**
  - `duty.prewarm_min` opens a vehicle duty with minutes at rest on the plug, so a heater can warm the pack from the grid first.
  - `duty.soc_start` and `duty.soc_arrive` shorten the road trip. From 15 % to 10 % it is a few minutes' drive and then the rapid charge: a cold morning.
- **New: results.**
  - **Heater and warming:** `heater_kW`, `heater_Wh` and `heater_grid_Wh` per cell, and `heating_kWh` and `heating_grid_kWh` for the pack.
  - **Warm-up:** `warm_min`, when the cells first reached `heat_to_C`.
  - **Cold limit:** `T_low_discharging_C`, the coldest any modelled cell got while discharging, and a new fail, `cold`, for discharging below the datasheet's lower limit.
  - **Parts:** `mass_hw_heater_g` and `cost_heater_gbp`.
  - **Site:** in a cold study the pick cards give the heater, warm-up, warming energy and how long the charger held back, and the table adds heater, warm-up and warming columns.
- **New example: a cold morning on the Samsung 30T** (`docs/examples/cold/`). The 30T rather than the M50, because its circuit was fitted to tests down to −23 °C and the M50's cold is unmeasured. At −10 °C:
  - **No heater:** all 23 designs fail, with 70 % of the charge left undone.
  - **3 kW:** all pass. The picks are a sealed module with film heaters, using 1.02 kWh of warming, 0.69 kWh of it while charging, and the charger holds back for 6 min.
  - **PCM:** slows the warm-up, to 9–13 min held back at 3 kW against 6–7.
  - **A 6 kW coolant heater under a bottom plate:** opens a 4.1–4.3 K spread inside the cells.
- **Fixed: "0 min" in charger notes.** A charger that held back for under half a minute said "for 0 min"; it now says "for under a minute".
- **Recorded:** the other example results list the new options at their defaults. Nothing rerun there.

## 0.11.0

Cost per pack. Every design in a module study now has a cost: its cooling parts priced for the whole pack, and its fans, pumps and chiller's electricity over the years of the life estimate. Each is a low–high range in pounds, because the public prices behind it are thin in places. Every price has its source, or is marked as an assumption ([docs/COST.md](docs/COST.md)).

- **New: the parts.** The parts the mass model already weighs are priced:
  - **Per kg:** aluminium, coolant, interface, and the filler (PCM, PCM with graphite, or foam).
  - **Per pack:** the liquid loop, the air system, or the chiller additions.
  - **Sources:** Argonne's BatPaC v5.0 for the loop and chiller; December 2026 market prices for aluminium, glycol and paraffin wax; a supplier's figure for gap filler; the Ofgem cap and overnight EV tariffs for electricity.
  - **Assumptions:** the made cold plate, commercial PCM grades, expanded graphite, foam pads and the air system have no public price, so their ranges are labelled assumptions and kept wide.
- **New: the running cost.** The fan, pump and chiller energy of the duty, once a day for `life_years`, as the life estimate counts it, at 6.5–32.69 p/kWh by default.
- **New: where it shows.**
  - **Results:** `cost_low_gbp`, `cost_high_gbp`, each part's cost, the running energy and its cost, and parts plus running (`lifetime_cost_*`), in the results file and the CSV.
  - **Site:** the pick cards, two columns in the table (sorted by the middle of the range), and a switch that puts the parts cost across the trade-off chart, with its own front.
  - **Command line:** each pick's summary line gives its parts range.
  - **Search:** the `cost` objective.
  - There is no fourth "cheapest" pick: the picks stay lightest, lowest energy and balanced.
- **New: your own prices.** `options.electricity_p_kWh` (one price or `[low, high]`, also on the site under Advanced options) and `options.prices`, which replaces any price by name.
- **Not counted:** the cells, housing, labour, the compressor (shared with the cabin, as in the mass model) and heaters (v0.11.1).
- **Found: on the road trip, the lightest pick is the dearest to own.**
  - **The air pick:** £20–60 of fans and plenum, but about 5,000 kWh over 8 years of the trip every day: £346–1,699 with the parts.
  - **The balanced ribbon:** £63–217 in parts and £87–336 over the 8 years, the least of the three.
  - **The lowest-energy pick:** its RT42 takes its parts to £96–502.
- **Regenerated: the three M50 example studies and the flat-cell one,** so they carry costs. Every design's other numbers are unchanged. The four results files grow from 67–194 kB to 116–295 kB: they had not been rerun since v0.10.1, and now carry its run over time for the 3D view's slider.
- **Fixed: the README's "hotter at the charge" gap.** The picks are 0.9–1.3 K hotter at the end of the charge than on the motorway, not 1.0–1.4 K. The regenerated results keep more points over the event (since v0.10.1), so the motorway's peak is caught more exactly; the old figure came from a coarser trace.
- **Recorded:** the other example results list the two new options at their defaults. Nothing rerun there.

## 0.10.2.1

The README brought up to date with what has shipped. Text only: nothing PackTherm does changes.

- **Fixed: the A123's figures.** Its 25 °C check is 14.6 mV, not 11.4, and its C/30 charge 14.2 mV, not 14.1. The 11.4 was already out of date before the v0.9.2 refit: v0.9.1's fit gave 12.8.
- **Fixed in FITTING.md: the four cells at 25 °C.** The sentence comparing four cells' 25 °C checks was written in v0.6.17, and three of the cells have been refitted since. It now gives today's figures, 18.1, 16.9, 18.7 and 13.9 mV, and keeps the old ones in brackets. The table comparing the A123 in v0.6.8 and v0.6.17 is labelled with its versions and stays as it is.
- **Updated: what the picks show.** The README now has the 3D view's slider (v0.10.1), the coolant and PCM colours, and Save picture (v0.10.2).
- **Updated: the repository layout.** It now lists:
  - **Fitted cells:** all six packaged fitted cells (the CALB, Turnigy and 280 Ah LFP were missing).
  - **Modules:** the profile, storage, search, sensitivity, life and BPX modules.
  - **Site:** the 3D view's code.
  - **Docs:** the FLAT_CELLS, PROFILES, STORAGE and PCM pages, and the changelog.
- **Dated: the fit without pulse tests (v0.6.6).** The HG2 has been refitted since that comparison was made.
- **Added: three.js** under "Under the hood".
- **Fixed: a slip in the roadmap,** where the v0.10.2 row said "Before it" twice.

## 0.10.2

The coolant and the PCM in the 3D view, a picture of it, and smaller results files.

- **New: the coolant in the 3D view.** The cold plate (under the cells, or under the fins) and the side ribbon are coloured by the coolant in them, on the cells' scale. The colour runs from the coolant at the inlet cell to the coolant at the outlet cell, at the moment shown. With each cell's peak, it is the outlet cell's hottest moment.
  - **In words too,** e.g. "Coolant 25.0 °C at the inlet cell, 31.4 °C at the outlet cell"; it says "Air" for air cooling. Air has no hardware to colour, so it's given in words only.
  - **A new series,** `T_coolant_inlet_C`: the coolant at the inlet cell, over the event.
  - **The colour scale now takes in the coolant,** so a chiller's colder coolant isn't clipped.
  - **The ribbon has a band of coolant blue along its top.** Its coolant is often near the cells' colour, so without the band it all but vanished.
- **New: the PCM in the 3D view.** The filler pales, and turns clearer, as it melts, as liquid wax does, and the text gives the share melted. That share is the outlet cell's, drawn for the whole block, and the view says so.
- **New: "Save picture".** It downloads the view as you've turned it, at the moment shown, as a PNG on the page's background. It's named after the design and the moment, e.g. `packtherm-3d-bottom-0-05-g-s-rt42-peaks.png`.
- **Changed: each design's run is kept once in a results file.** When two or three picks are the same design (as when the lightest design is also the balanced one), only the first carries its `trace`. The five one-design test studies' files shrank 50–62 % (e.g. 183 kB to 71 kB). A file whose picks are all different designs is unchanged, but for the new series (146 to 151 kB).
  - **On the site,** a later pick joins the first's tab by name, as before.
  - **An older copy of the site** reading a new file still shows every design, but names a shared tab after its first pick only.
- **Checked in a browser:** 6 studies (cold plate with PCM, ribbon with graphite PCM, fins, air, sealed with PCM, and three different picks), desktop light and phone dark. The check slides each view through the event and saves each picture (none blank), with no page errors and no console errors or warnings.
- **Tests:**
  - **Site:** the coolant, PCM and peak moment at a moment; a chiller on the scale; the words following the slider; a shared tab named after both picks (this one fails with the old grouping).
  - **Engine:** `tests/test_study.py` runs a one-design study and checks that only the first pick keeps the run and that no line holds a lone number.

## 0.10.1

The 3D view over time.

- **New: a slider for the 3D view.** Under the view, "Each cell's peak" (as before) or "Over the event". With the slider, every cell shows its temperature at the moment chosen, and the table and the screen-reader summary follow it. Drag the slider, or step through with the arrow keys.
- **Real temperatures at each moment.** Each design already runs four cells: interior and edge, at the coolant's inlet and outlet. The results now keep all four runs over time, not just the hottest cell's: new `T_edge_hot_C` and `T_edge_inlet_hot_C` series, beside `T_inlet_hot_C`. So the outlined cells show what the model computed at that moment, and the cells between are interpolated along the flow as before.
- **The slider covers the event, not the rest after it.** Only the interior outlet cell is run past the event; the other three are run over the event, which is when the peak comes. Showing the rest would mean guessing three of the four places. Running them through the rest would make every study roughly a third to two-thirds slower, by my estimate (it depends on how long the rest is). The view says so, and the rest and recovery stay in the charts below.
- **The cut-open cell follows the slider,** showing the saved moment nearest and saying which. The plate and ribbon models now keep their field over time, as the others already did (at most 200 moments a run). This is storage only: three designs run on this version and on v0.10.0.1 give identical results.
- **One colour scale for the peaks and the whole event,** so colours compare across moments.
- **Smooth to drag.** The view recolours in place instead of rebuilding: at most one redraw per frame, and the cut-open cell repaints from a colour table without per-pixel colour maths. In headless Chrome with software graphics, each step took 15–40 ms, test overhead included.
- **Results files are written more compactly.** They used to put every number of every list on its own line; each list of numbers now goes on one line. Read back, the JSON is identical (checked on all 11 test studies). The field over time is kept at 16 moments and 32 points across the cell; the peak field keeps every point. With both changes, the 11 test studies' files grew by 4–103 kB each: 754 kB to 1261 kB in all. The new data alone would have added up to 930 kB, so I cut it down.
- **More moments within the event:** up to 80, beside the 160 over the whole run, so a short event before a long rest still has enough steps.
- **Not done: a 3D view in an HTML report.** Study runs have no HTML report. The site opens any results file in your browser, offline, and sends it nowhere, so that is how to see a `packtherm run` in 3D. The README now says so.
- **Checked:** the browser check (11 studies, every pick, desktop light and phone dark) now also slides each view from the start of the event to its end. Every step redraws, with no page errors and no console errors or warnings. An older results file gets no slider.
- **Tests:**
  - `web/src/module3d-time.test.tsx`: the event's moments, the four places at a moment, the nearest frame and its thinned points, one scale, the switch and the table, and an older file.
  - `tests/test_traces.py`: the four runs over the event and nothing after it, the frames' moments and points, and no edge series without edge cells.

## 0.10.0.1

The 3D view made sturdy, before v0.10.1. Each case below was checked in a real browser, before and after, where it could be.

- **Checked everywhere.** I drew the view from 16 studies' picks, on desktop in light mode and on a phone in dark mode with reduced motion, and switched picks 40 times while flipping the theme. Every view drew, with no page errors and no console errors or warnings. The studies covered:
  - **Cooling and cells:** every cooling type (sealed, air, cold plate, side ribbon, fin plates), on cans and flat cells, hex and square packing.
  - **Fillers and options:** PCM, graphite PCM and foam fillers, gaps from 0.5 to 4 mm, and edge cells on and off.
  - **Cells:** M50, A123, CALB, Turnigy and the 280 Ah LFP.
  - **On the engine side,** the geometry is built for every library cell × cooling type × filler × gap × packing the model allows (840 designs): no failures.
- **Fixed: the colours didn't follow a theme change.** The site sets its theme just after it draws, so the view read the old one, and a change in the system's light or dark mode never reached it. It now watches both, and redraws.
- **Fixed: a selected cell didn't show in light mode.** The highlight was the text colour, near-black there, which changed 0 pixels. A selected cell is now ringed in the coolant blue, which no temperature uses.
- **Fixed: on a phone the view swallowed every swipe,** so the page couldn't be scrolled past it. One finger now scrolls the page up and down, and turns the view sideways; two fingers zoom and pan.
- **Fixed: a resize threw away the view you'd turned to.** The camera is fitted once, and after you turn or zoom it, a resize keeps your view.
- **Fixed: a wrong note.** When a study didn't model edge cells, the view still said the side rows were modelled.
- **Fixed: a misleading message.** A pick without temperatures said the browser couldn't draw the view; it now says there's nothing to show.
- **Safeguards:**
  - **Errors stay inside the view.** A failure while drawing can no longer take the results page down: the view says it couldn't be shown, and the charts below carry on.
  - **Bad geometry:** a geometry the view can't use (a results file cut short or edited by hand) gives no view rather than an error.
  - **Empty field:** a field without points is left out.
  - **Lost graphics:** if the browser takes the graphics back (too many open, or the GPU resets), the view says so and opens its table.
  - **WebGL contexts are given back at once,** and WebGL is tested for once, not on every pick. I couldn't make the old version run out of contexts in testing, even with 80 fast switches, so this guards against it rather than fixes something seen.
- **Quicker:** simple (Lambert) shading in place of physically based shading, and no antialiasing on dense screens, where it costs most and shows least. Named imports didn't shrink three.js (143 kB gzipped); its size is its renderer, so it stays one file, loaded only with the view.
- **Not PackTherm:** headless Chrome with software graphics warns "GPU stall due to ReadPixels" for any WebGL canvas, even a single clear on a blank page. Browsers with a graphics card don't.
- **Tests:** the site has 5 new tests (72 in all): geometry it can't draw (in the layout and in the view), a pick without temperatures, a failure kept inside the view, and the WebGL check run once. The note without edge cells is checked in an existing test.

## 0.10.0

The module in 3D.

- **New: the module in 3D, on the site.** Under "Inside the picks", each pick's cells are drawn with their cooling hardware: the cold plate and its bond line, fin plates between flat cells, the side ribbon winding between two rows of cans, or the filler around them. Drag to turn it, and scroll or pinch to zoom.
  - **Colours:** each cell shows its own peak, on the same scale as the field chart.
  - **Click a cell** for its value and where it comes from.
  - **Cut open:** beside the block, the modelled interior cell at the outlet is cut open at its hottest moment, drawn from the field the model solved. A plate gives a slice through its axis; a ribbon, a slice across it at mid-height.
- **What it is, and isn't.** PackTherm models one cell's share at four places: interior and edge cells, at the coolant's inlet and outlet. It does not model a whole module. So the view draws a block of 6 × 4 cans or 8 flat cells to show the layout.
  - **Modelled cells:** the ones at those four places, drawn outlined.
  - **Interpolated cells:** the ones between, interpolated along the flow (the coolant warms about evenly from cell to cell) and drawn plain.
  - **Peaks at different times:** each cell's peak can come at a different moment from its neighbours'.
  - **Flat stacks:** the end cells are the edge cells, so no cell in the block sits at the interior places. The interior cells there are all interpolated, and the view says so.
- **New: `module` in each pick's trace,** with the cell, layout and hardware in mm ([STUDY_FILES.md](docs/STUDY_FILES.md)).
- **Accessible:** the view has a summary for screen readers and a table of every cell drawn (its peak, and whether it is modelled or interpolated), with a button to show each in the view. The table opens by itself where the browser can't draw WebGL.
- **Motion:** nothing moves on its own; the view redraws only when you turn it.
- **New dependency:** three.js (MIT licence), in its own file, loaded only when a pick's 3D view is shown (143 kB gzipped). The page's own code is unchanged in size.
- **Tests:** `web/src/module3d.test.ts` covers the layout, the four places and interpolation, the ribbon staying clear of the cans, and flat stacks. `web/src/module3d-view.test.tsx` covers the wording and the fallback. `tests/test_traces.py` checks the geometry.

## 0.9.2

The profiles' two findings (v0.9.0), checked.

- **Changed: a fitted cell's resistances now fall as it warms.** Each temperature is fitted on its own tests, so a branch could come out larger at a warmer temperature: the A123's 10-minute resistance was 33 mΩ at 25 °C and 37 at 35. After the last round, the fit now replays 10 minutes at 1C at each temperature; if the total rises anywhere by more than 3 %, each fitted resistance is made one-way (the closest one-way sequence through its fitted values), and the report lists what moved. Every fitted cell was refitted and compared:
  - **LG HG2:** checks 34.7 → 27.1 mV median, 93 → 96 % within 1 K. Its 40 °C checks gain most (12–59 → 5–25 mV); its 10 °C checks are 1–5 mV worse.
  - **A123:** 18.6 → 18.8 mV. Its 10-minute resistance is now 37 mΩ at 25 °C and 34 at 30–45 °C (a 2 % rise is left, from the state-of-charge factor). Its 10 s resistance at 25 °C is 16.4 mΩ (was 13.4): with no pulse tests that part was never pinned.
  - **280 Ah LFP:** 25.2 → 26.1 mV on its one check.
  - **CALB, Turnigy, Samsung 30T, Panasonic:** their totals already fell, so their fits are unchanged.
- **Changed: the 280 Ah LFP's thermal properties are measured ones.** It used the wound LFP cells' figures (0.35 W/m K across the layers, 31 along, 1100 J/kg K). It now uses those measured on a 280 Ah prismatic LFP cell (0.91 across, 19.4 along the height, 1020 J/kg K; Zhang, Zhang and Kong 2024). At 1C its middle sits 18 K above its faces, not 48. On a cold plate under it, it runs 1.5–2.5 K warmer and spreads 4–7 K more, since less heat travels up its height.
- **Checked: the 280 Ah LFP against that paper's adiabatic 0.5C charge.** The paper measured 15.1 W on average. The fitted cell makes 17.0 W (13 % more), the lumped one 16.6 W. That is within the 0.5C the cell was fitted on. No open test above 0.5C was found, so its 1C figures stay marked as unchecked.
- **Changed: the HG2, A123 and 280 Ah lumped cells** carry their refitted circuits' 10 s resistance (27.6, 16.4 and 0.50 mΩ).
- **Rerun:** the tab sweep, the flat-cell lumped check and the storage example (below). The lumped check's cold columns for the 280 Ah cell moved a lot (0.93–1.21 → 0.38–1.37). Below 15 °C its circuit is itself an extrapolation, so neither is evidence.
- **Fixed:** PROFILES.md said every cell's 10-minute resistance is 1.5–2.1 times its 10 s value; the two lumped LFP cells are 2.3 times. The README's "Next" row still named cell profiles, done in v0.9.0.
- **Tests:** `tests/test_monotone.py` (the one-way sequence; every fitted cell's resistance falls as it warms, within 3 %).
- **Storage example rerun (the 280 Ah cell at 30 °C):** air through the gaps now cools it better (across its layers, 0.91 W/m K instead of 0.35), so air at 0.8 g/s passes at worst-case resistance and is the lightest and balanced pick (was 1.6 g/s). The cold plate at 0.27 g/s stays the lowest-energy pick, 0.5 K warmer (36.2 °C). Sealed, it still overheats (62 °C) and can't recharge.

## 0.9.1.2

A tidy-up.

- **Changed: the site's 1.5C example says what it finds.** It is now labelled "1.5C discharge (none passes)". When picked, it explains that no design passing is the finding: run to empty at its rated 1.5C, the M50 passes 45 °C whatever cools it. It also says how to see designs pass (1C, or a higher limit). Before, its "No design meets the limits" could look like a fault.
- **Fixed: the backlog still listed tab heating as not modelled**; it has been, for flat cells, since v0.7.3.
- **Tests:** the example's note (`web/src/setup.test.tsx`).

## 0.9.1.1

The site's deploy.

- **Fixed: the site could be left a version behind.** Merging v0.9.0.1 and v0.9.1 minutes apart started two CI runs, and each started a deploy when it passed. The v0.9.0.1 deploy went through. The v0.9.1 deploy then failed on GitHub's side ("Fetching artifact metadata failed"), so the site kept running the v0.9.0.1 engine until a manual redeploy. Now:
  - a deploy goes ahead only for main's newest commit, so a run that finishes late can't put older code back on the site;
  - a failed deploy is retried once, a minute later.
- **Released:** v0.8.0 to v0.9.1 on GitHub Releases, each with its wheel.

## 0.9.1

Inside the picks: what each pick's hottest cell does over the duty, and the temperature across it at its peak.

- **New: each pick's run over time.** It follows the interior cell at the coolant outlet, at nominal resistance, over the duty and the rest after it:
  - its hottest and coolest points;
  - the coolant-inlet cell's hottest point (over the event);
  - the coolant, or the air at the cell;
  - the current;
  - the share of PCM melted, where there is PCM.
- **New: the temperature across the cell at its hottest moment.** The field depends on the cooling: radius (or a flat cell's thickness) × height on a cold plate or fin plates, radius × angle with a side ribbon, and across the radius or thickness for air and sealed modules. It runs through the cell and on into the filler.
- **Where they show:**
  - the results' picks, as `trace` ([STUDY_FILES.md](docs/STUDY_FILES.md#results-document));
  - a chart from `packtherm run` (`<stem>_picks.png`);
  - a new **Inside the picks** section on the site, with hover values. A design that is two picks shows once.
- **Kept from the sweep**, so runs take no longer: every design keeps its trace as it runs, and only the picks' are written (about 20 kB each).
- **New: the road trip's picks inside** (README, `docs/examples/module_m50_roadtrip_130kmh_35c_picks.png`): all three are hottest at the end of the rapid charge, 1.0–1.4 K above their motorway peak. The example was rerun for its traces, and every number is unchanged.
- **Fixed: the charger's notes ended in a full stop**, so a rating warning read "….; 70 % of the capacity…". They no longer end in one.
- **Changed (models):** the 1D and 2D models keep the whole temperature field at the moment the cell is hottest (`T_peak_field`, `t_peak_field`).
- **Tests:**
  - `tests/test_traces.py`: each layout's field and series against its row, a flat cell, the picks' traces and chart, and the engine keeping them at nominal only;
  - `web/src/inside.test.tsx`.

## 0.9.0.1

The site makes the flat cells plain to see. Before, nothing at first glance showed that PackTherm has tested prismatic and pouch cells.

- **Changed: the cell list is grouped by type**: cylindrical, prismatic and pouch cells, then the comparison models.
- **New: the library at a glance**, under the cell picker. It lists each cell to design with: its type, capacity and chemistry, and what its model rests on (for example, the CALB: "fitted from open tests at 10, 25 and 40 °C; 9 held-out checks, 10.3 mV median, all within 1 K"). The figures are those in the README's validation. A picked cell's line says the same.
- **Changed: the welcome counts 8 cells checked against measured data, cylindrical, prismatic and pouch** (was 5: the flat cells weren't counted).
- **Changed: `GET /cells`** gives each cell's `type`, `chemistry` and `evidence`.
- **Tests:** `tests/test_library.py` (every cell to design with has its line), `web/src/library.test.tsx`.

## 0.9.0

Cell profiles: how each cell's model behaves, worked out by running it. Details in [docs/PROFILES.md](docs/PROFILES.md).

- **New: `cell_profile(cell)`** (`packtherm.profile`), for any cell (library, fitted, or your own from a datasheet). It holds:
  - the open-circuit voltage at up to three temperatures within the cell's tests;
  - the resistance the heat sees, 10 s and 10 minutes into a 1C discharge, from −20 to 50 °C;
  - the mean heat by C-rate and temperature, discharging and charging, marked where the voltage limit cut the current, where it is beyond the cell's tests, and where the charge map doesn't allow the charge;
  - the reversible heat, the charge map, and the thermal figures (how far the middle sits above the surface per watt, and how quickly).

  Your own cell's datasheet resistances are marked on its curve. A cell takes 0.1–0.8 s.
- **New: `packtherm profile CELL`** writes the profile as one self-contained page, in the fit reports' style (`--json` for the data).
- **New: on the site**, a **Cell profile** panel under the cell. It has charts with hover values, heat maps as tables, and a download of the data. Library cells' profiles come with the site, loaded only when opened (73 kB). Your own cell's is worked out by the in-browser engine when you ask.
- **New: on the API**, `GET /cells/{key}/profile` and `POST /cells/profile`.
- **Found by the profiles** (now in [docs/BACKLOG.md](docs/BACKLOG.md)):
  - every cell's resistance is 1.5–2.1 times its 10 s value after 10 minutes at 1C;
  - the 280 Ah LFP, fitted at 0.46C, makes 100 W at 1C and 25 °C, and its middle would settle 48 K above its faces;
  - the A123's fitted middle branch is larger at 40 °C than at 25 °C.
- **Tests:** `tests/test_profile.py` covers the data, the page, the command, the engine call and the API. `web/src/profile.test.tsx` covers the panel. The site's exported profiles are checked against the package to 0.1 %.

## 0.8.2

An audit of everything since v0.7.0, with fixes for what it found.

- **Fixed: braking on a cold drive could fail a design as "not charged".** On a WLTC the negative current is braking. The charger (v0.7.4) held it back below the cell's charging range, as it should, but then counted it as charge owed: on an M50 at −5 °C every design failed with 1.06 % of the capacity "not charged", and on the 280 Ah LFP at 5 °C the charger "made up" the held-back braking by charging the cell at standstills during the drive. Braking is now held to the map and nothing is owed (the friction brakes take the rest); the note says the braking was held back. Road trips and storage duties charge as before. No committed result changes: none of the examples' drives brake outside a charging range.
- **Fixed: the single-cell advisor's PCM and casing mass for flat cells** (`packtherm design --level cell` with a pouch or prismatic cell) was worked out as a cylinder of the cell's thickness, about a third of the real mass on the CALB; it now takes the layers on both large faces, as the model has them.
- **Fixed: results of studies below freezing** were named like those at the same temperature above it (−5 and 5 °C both `_5c`); below freezing the name now says `_m5c`.
- **Changed: the site's wording** no longer says PackTherm takes only cylindrical cells (its welcome, the footer, the examples' brief, "between the cells" for fillers and gaps).
- **Checked, no change:** the full test suite, the site's tests and build, the example studies, a user flat cell on a storage duty, the least-flow search, the storage duties' daily timings and the docs' numbers.
- **Tests:** the sleeve masses against the model's geometry, braking held back but not owed, the sign of the ambient in file names.

## 0.8.1

Stationary storage duties, for the LFP cells first. Details in [docs/STORAGE.md](docs/STORAGE.md).

- **New: peak shaving** (`type: peak_shaving`, `cycle: A`, `B` or `C`), shaped after the US DOE energy-storage protocol's peak-shaving cycles (PNNL-22010 Rev. 2 / SAND2016-3078 R): a 6, 4 or 2 hour discharge from 13:00, 14:00 or 15:00 and a 12-hour recharge. Built from the protocol's description, not its data, and simplified: constant current, one discharge a day, and (an assumption) the recharge from 20:00 to 08:00.
- **New: daily cycling** (`type: daily`): once or twice a day across the SOC window at `c_rate`, with rests.
- **New: several days.** Both run `days` days back to back (3 by default), from full, so the stack settles into its daily rhythm.
- **New: flows for gentle duties.** A storage duty scales the default air and coolant flows by its RMS current against 1C, down to a tenth (peak shaving A: 0.092C), and says so; the energy-scaled defaults alone gave a 280 Ah cell 8–32 g/s of air per cell and a fan using 16 % of the energy.
- **New: an example**, the fitted 280 Ah LFP peak shaving for three days at 30 °C (`docs/examples/storage/`): sealed, it reaches 63 °C over the days and its charge map then stops the recharge; any cooling keeps it under 38 °C (air at 1.6 g/s, or a cold plate at 0.27 g/s); what fails is being ready again within 3 hours, an EV limit stricter than peak shaving needs; a chiller leaves 87 % of the capacity after 8 years against 84 %.
- **Changed:** the charger's note no longer says it made up the charge in 0 minutes when it didn't, and the charge left is no more than the SOC window has room for (a sealed stack held back over several days read 104 %).
- **Not built in:** frequency regulation (a measured signal can be given as a `segments` duty). The example takes 1 h 45 min in normal mode (three days of 2D runs), so it is not offered on the site; the duties are.
- **Changed: the committed example results** list the new duty keys at their defaults in the study they record, as a results file lists every duty key; nothing was rerun and no result changes.
- **Tests:** `tests/test_storage.py` (each peak-shaving day, daily cycling, several days, study files and the flow scaling), the example's table against its results.

## 0.8.0

Your own prismatic and pouch cells from a datasheet. Details in [docs/STUDY_FILES.md](docs/STUDY_FILES.md#flat-cells-from-a-datasheet).

- **New: flat cells in cell files.** `format: prismatic` or `pouch`, with `thickness_mm`, `width_mm` and `height_mm`; everything else as for your own cans (the lumped model, the chemistry's jelly-roll properties across and along the layers). `tab_share` (default 5 %, v0.7.3) and `charge_map` (v0.7.4) can be given too; a charge map works for cans as well. The CALB L148N58A written this way gives exactly the library's lumped CALB.
- **New: a resistance in the cold.** `DCIR_cold_mOhm` at `T_cold_C` (default 0 °C) sets how fast resistance rises in the cold, instead of `Ea_kJ_mol`, for any cell.
- **New: checks for flat cells.** Thickness 2–100 mm, width 20–1200 mm, height 20–400 mm, the thickness no more than the width or height, and a resistance down to 0.05 mΩ; each error names the likely slip.
- **New: how good the lumped model is on flat cells** (`validation/check_flat_lumped.py`, never tuned on them): against the three fitted flat circuits, its heat is 0.85–1.11 of theirs at 25 °C. Colder, the default rise is too gentle for the Turnigy and the LFP (down to 0.21 and 0.29); from a 0 °C resistance the LFP is 0.93–1.21 and the CALB 0.64–1.04, while the Turnigy stays low at −10 °C (0.32).
- **New: an example**, the EVE LF280K (280 Ah LFP) from its datasheet (`docs/examples/user_cell_eve_lf280k.yaml`, also on the site). ASSUMPTION: its DC resistance, as the sheet gives only the 1 kHz AC impedance, and its charge rate from 45 to 55 °C.
- **Changed: the site's cell form** puts a flat cell's sizes first, drops the sizes its shape doesn't take, and has a table for the charge map. `packtherm cells` shows a flat cell's sizes, its conductivities across and along its layers, and the charge map in words. Worst-case resistances print to three figures (a big cell's 0.72 mΩ printed as 1).
- **Fixed: the API server could answer every request with an error.** FastAPI 0.165.1 with opentelemetry-api 1.46.0 (both released this week) fails in FastAPI's telemetry; opentelemetry-api 1.46.1 and FastAPI 0.165.2 each fix it. The `api` and `dev` extras now leave out opentelemetry-api 1.46.0, so a fresh install can't pick the broken pair. Published wheels installed fresh today get the fixed versions and work.
- **Tests:** `tests/test_user_flat_cells.py` (the CALB from its datasheet, the LF280K, the checks, the cold resistance, a study with your own flat cell), the site's cell document.

## 0.7.5

The least flow each pick passes at, to size the pump or fan. Details in [docs/STUDY_FILES.md](docs/STUDY_FILES.md).

- **New: the least flow.** After the worst-case re-check, each pick cooled by a flow is run again at lower flows (a bisection in log flow from a tenth of its own, seven runs, the picks side by side) to find the least flow per cell at which it still passes every limit at worst-case resistance, within about 4 %. New columns on the picks' rows: `flow_min_g_s_per_cell`, `aux_min_pct` and `T_peak_min_flow_C`. The text summary and the site's pick cards give it ("down to 0.169 g/s per cell, 0.3 picked"). The picks don't change.
- **What it shows in the examples:** on the M50 road trip, the lightest pick (air at 0.3 g/s) passes down to 0.17 g/s, which cuts its fan energy from 1.9 % to 0.4 % of the energy moved; the balanced ribbon passes down to 0.021 g/s of its 0.05. On the CALB stack, air passes down to 0.81 g/s of its 1.6. A lower flow is not always less energy: on liquid designs it often costs a little more, as the loop and radiator run for longer before the pack is ready again.
- **Changed: the in-browser engine.** `finish` can ask for designs at other flows (texts in `need`, run with the new `evaluate_design`), so the site finds the least flow too, with the same results as `packtherm run`.
- **Changed: the example results** are regenerated: the new columns, and v0.7.4's charge columns in the examples it hadn't rerun. No design's result changes.
- **Not changed:** the single-cell advisor (`packtherm design`). Studies take about a third longer; `run_module_study(..., least_flow=False)` skips it.
- **Tests:** `tests/test_least_flow.py` (the bisection, the floor, only its own flow passing, fragile picks skipped), the browser engine's loop in Python and on the site, the pick cards.

## 0.7.4

Charging that follows the datasheet's charge map, as a battery management system would. Details in [docs/STUDY_FILES.md](docs/STUDY_FILES.md).

- **New: the charger.** In a study the charge current is held to what the cell's charge map allows at its mean temperature, and the charge held back is made up once the duty asks for no current (the rest after it). New columns: `charge_held_min`, `charge_late_min` and `charge_left_pct`; a design that leaves more than 1 % of the charge undone fails as `not charged`, and the notes say how long the charger held back.
- **New: charge maps.** `Cell.charge_map`: (from °C, to °C, max C) bands, none outside them. The 280 Ah LFP has EVE's LF280 map (0.2C from 0 to 10 °C, 1C to 45, 0.2C to 50, 0.1C to 55; an assumption for this stand-in can). A cell without one gets a single band from its charging temperatures, any current inside: charging stops below `T_min_charge_C` or above `T_max_charge_C`. A charge rate above the rating is still only a warning.
- **Changed: the M50 road trip example's sealed designs.** Above the M50's 50 °C charging limit the charger stops, so the uncooled module peaks at 55.7 °C instead of 70.4 °C and never takes its charge (it failed before, and still does). Every cooled design, and every pick, is unchanged; so are the PCM, sensitivity and CALB examples.
- **Not changed:** fitting and validation, which replay measured tests as measured, and `packtherm cell`. The map is read at the cell's mean temperature (a pack's sensors sit on the surface or the terminal), and voltage conditions in a map ("below 3.60 V") are not modelled.
- **Tests:** `tests/test_charge_map.py` (the bands, off for measured tests, a cold charge held back and made up, a charge left undone below the map, a mild one untouched).

## 0.7.3

Heat where the current leaves a flat cell: the tabs and terminals, on top. Details in [docs/FLAT_CELLS.md](docs/FLAT_CELLS.md#heat-at-the-tabs-v073).

- **New: tab heat at the top of a flat cell.** A cell's `tab_share` of its 25 °C resistance (a metal resistance, not Arrhenius) has its heat put in the cell's top layer by the 2D model (cold plate, fin plates). It is part of the fitted resistance, so the heat is moved, not added: the total is unchanged.
- **ASSUMPTION: 5 %** for the three flat cells (78 µΩ for the CALB, 25 µΩ for the 280 Ah LFP, 180 µΩ for the Turnigy; about 3–10 % in large flat cells). Cans stay at 0. The current-collector foils are left out: about 0.01 mΩ for the CALB, under 1 % of its resistance.
- **How much it matters** (a cold-plate stack from 30 °C, `docs/examples/flat/tab_sweep.py`): each 5 % adds 0.1 K to the CALB's peak at 1C and 0.35 K at 2C, 0.45 and 1.55 K to the 280 Ah cell's, and next to nothing to the Turnigy's. The CALB stack example: plate-cooled designs 0.1 K warmer, the same designs pass, the same picks.
- **Not changed:** the fits and their checks (the rig is solved in 1D, where the tabs' heat is just part of the cell's); air-cooled and sealed stacks.
- **Tests:** `tests/test_tabs.py` (the share, the heat moved but not added, growing with the share, the load's tab heat).

## 0.7.2

Reversible (entropic) heat for the flat NMC cells. Details in [docs/FLAT_CELLS.md](docs/FLAT_CELLS.md#reversible-heat-v072).

- **Changed: the CALB and Turnigy give out and take in reversible heat** (I·T·dU/dT), with the NMC811/graphite curve the LG M50 uses [O'Regan 2022]. Before, they had none. ASSUMPTION: the M50's electrode windows; for the Turnigy, a stand-in (its cathode isn't stated).
- **Refitted to recompute their checks** (the circuits are unchanged): the CALB's temperature checks all within 1 K, median 0.33 → 0.31 K, peaks within 1.0 K (were up to 1.2 K low); the Turnigy's median 1.85 → 1.32 K, its 25 and 40 °C peaks unbiased (−0.9 and −1.4 K → −0.1 and 0.0 K), 43 % within 1 K (from 45 %: three 40 °C checks now at 1.02–1.11 K).
- **The CALB stack example:** cooled designs peak 0.2–0.5 K warmer; the same designs pass and the same three are picked.
- **Not changed:** the cans whose datasets have no dU/dT (NCR18650PF, 30T, HG2) still leave it out.

## 0.7.1

Stacks of flat cells, and four ways to cool them. Cylindrical results are unchanged. Details in [docs/FLAT_CELLS.md](docs/FLAT_CELLS.md#stacks-and-how-they-are-cooled-v071).

- **New: flat cells in a module.** A flat cell's share is its thickness plus one gap, by its width; the edge cell has one face to the module's end wall. Studies, the site and the API take the CALB, Turnigy and 280 Ah LFP cells.
- **New: four ways of cooling a stack:**
  - **A cold plate under it** (`bottom`), solved in 2D through the thickness and up the height.
  - **Fin plates between the cells** (`fins`): an aluminium plate bonded to the faces either side, standing on the cold plate. The gap is one layer: in series across it, in parallel down it (`PCM.k_along`). ASSUMPTION: 1 mm 6063 plates, bonded over the whole face.
  - **Air through the gaps** (`air`): each gap a flat duct, with the coolant channels' correlations and dry air's properties.
  - **Something in the gaps:** a PCM, or a **foam pad** (`FOAM`, new): ASSUMPTION microcellular polyurethane, 0.3 g/cm³, 0.05 W/m·K.
- **New: flows scaled to big cells.** The reference loop and air-duct flows were per M50-sized cell; for a flat cell they scale with its energy (a 58 Ah cell holds 10.8 times an M50's), and so do a study's default flows. The results' notes say so. Without this a CALB cell's pump took 4.7 W.
- **Changed: what a cell can take.** A flat cell can't take a side ribbon, nor a can fins; a study refuses them, and the site offers only what fits. The site hides packing for flat cells and shows each cell's size in the picker. In Python, `ModuleStudy`'s topologies default to every layout the cell's shape takes, and an unknown filler's error says "Unknown filler" (PCMs and the foam pad).
- **New: an example**, the CALB on the 35 °C road trip (`docs/examples/flat/`, also offered on the site): air at 1.6 g/s is the lightest pick (40.7 °C, 0.8 K across the cell); fin plates take 0.6 K off a plate's peak for 8 points more mass, so they don't pay on a 27 mm cell; the foam pad changes the peak by under 0.1 K.
- **Tests:** stacks (`tests/test_stacks.py`: the layout, filler mass, the fin layer's conductivities, air in a flat gap, flow scaling, energy conserved, fins against the base alone, refused layouts, study defaults), the example's table against its results (`tests/test_docs.py`), the site's handling of flat cells (`web/src/stacks.test.tsx`).

## 0.7.0

Pouch and prismatic cells: a flat-cell model and three cells fitted from open data. Cylindrical results are unchanged. Details in [docs/FLAT_CELLS.md](docs/FLAT_CELLS.md).

- **New: flat cells.** `Cell` gains `thickness` and `width`; a flat cell is a slab, solved through its thickness (1D) or through its thickness and up its height (2D), with the same finite-volume solvers as cans. Checked against exact slab solutions to 0.1–0.5 % (`tests/test_slab.py`).
- **New: three fitted cells** (all CC BY 4.0), with lumped versions for comparison:
  - **CALB L148N58A** (`CALB`), 58 Ah prismatic NMC811, Univ. Trieste: 9 held-out checks, 10.3 mV median, all within 1 K.
  - **Turnigy Graphene 5000mAh** (`TURNIGY`), 5 Ah LiPo pouch, McMaster: 67 held-out checks, 10.9 mV median, all within 1 K at 25 and 40 °C; weaker in the cold, where it overstates the warming.
  - **280 Ah LFP prismatic** (`LFP280`), Univ. Bath (TEMPEST): fitted on pulse tests and C/10 discharges; its one check, a 20 °C charge, 25 mV.
  - A fourth dataset, Stanford's 49 Ah LFP pouch, is left out: its licence is non-commercial.
- **New: the fit knows flat cells:** a flat cell's internal rise and its time constant (`ecm.internal_rise_flat`).
- **Changed: data preparation.** McMaster runs that discharge more than 1.1 times the capacity (a charge not logged) are left out, as are runs where the cell warms over 10 K at under 1C (the chamber swung: the Turnigy's 0 °C drive cycles). Neither touches an HG2 or 30T test.
- **Not yet:** flat cells in a module (v0.7.1), user-defined flat cells, tab heating, swelling.
- **Tests:** the shipped fitted files against the examples, each lumped cell's resistance against its fitted circuit's, resistance falling with temperature (`tests/test_flat_cells.py`).

## 0.6.21

Phase-change material (PCM) gets its own section of the site, and four studies on when it pays. The model is unchanged and so are the example studies' results; results files gain the PCM comparison. Details in [docs/PCM.md](docs/PCM.md).

- **New: a "Phase-change material" section in the setup**, out of "Designs to compare": a table of the four materials (melting range, latent heat, conductivity, density, source), the note on the -EG versions, the filler and gap fields, and a brief. The table comes from `packtherm/materials.py` (`pcm_summary`, exported to `web/src/generated/pcm.json`), so it can't drift from the model.
- **New: each PCM design against its twin**, the same cooling, flow, chiller and gap with air (`module_design.pcm_effect`). Results gain `pcm_twin`, `pcm_dT_peak_K`, `pcm_dmass_g`, `pcm_drecovery_min` and `pcm_daux_pct`. The results page shows them in a PCM section, with the most help among the passing designs and a line on what each row means (melts below ambient, never melts, melts right through, not frozen again in time).
- **New: re-freezing between peaks.** `pcm_melted_at_restart` is the most PCM still melted when the current starts again after a rest of a minute or more.
- **New: four PCM studies** in `docs/examples/pcm/`, also offered as examples on the site:
  - **PCM or more flow** (35 °C road trip): more flow wins; RT42 at 0.02 g/s passes nominally but not at worst-case resistance.
  - **How much and which melting point** (25 °C road trip, 1–4 mm gaps): RT31 takes the most; RT42 never melts; RT28HC doesn't freeze again in time.
  - **Instead of a chiller** (30 °C, 30 min at 1C): RT42-EG on a 0.02 g/s plate passes at worst case on about a ninth of the chiller's energy, for 8 points more mass. At 1.5C nothing passed at worst case.
  - **Between peaks** (30 °C, three 10 min peaks): OM35 still 21 % melted at the next peak on a plate, 56 % sealed; RT42 freezes fully.
- **Fixed: "No design meets the limits" when some did.** When designs pass but none survives the worst-case resistance re-check, the results page now says so.
- **Changed: a named segments duty is named in its output files** (`module_m50_climb_1c_30_min_30c_...`), so two such studies in one folder no longer overwrite each other. A road-trip study at the same speed and ambient still shares its file name, so the PCM studies live in their own folder.
- **Tests:** the twin comparison and re-freezing (`tests/test_pcm_effect.py`), docs/PCM.md's tables against the committed results (`tests/test_docs.py`), the setup and results sections (`web/src/setup.test.tsx`, `web/src/pcm.test.tsx`).

## 0.6.20

A brief for every section of the site, so a first-time visitor can follow a study and an engineer can see what is behind each part. No change to the model or its results.

- **New: one plain sentence under each section heading**, with the engineering behind it under "Learn more" (folded until opened).
  - Setting up a study: the examples, Study (with the modes), Cell, Duty, Limits, Designs to compare, Advanced options.
  - Reading the results: the summary, the picks, the trade-off chart, every design, and the notes.
- **What the briefs explain:** what a C-rate is and why heat grows with its square; what each limit means; what the cooling options and fillers are, including what phase-change material does (more in the PCM update to come); how the picks are chosen; how to read the chart.
- **One place for the words:** `web/src/briefs.ts`, so they can be read and checked together. Each was checked against what the site does, for example that failed designs are drawn hollow and the energy axis is a share of the energy the cells move.
- **Tests:** every setup and results section shows its brief folded, with every paragraph; each plain line stays under 130 characters.

## 0.6.19.1

A third RC branch, for minutes, as an option (`minutes_branch: true` in a test list). No shipped cell uses it and no result changes. Details in [docs/FITTING.md](docs/FITTING.md#a-branch-for-minutes-v06191-opt-in).

- **New: the minutes branch** (`packtherm/ecm.py`: Rk, τ_k 120–1,000 s, Ea_Rk) between the middle branch (to 120 s) and the slow branch, which then starts at 1,000 s.
  - Fitted with the slow branch on the long tests, and run in studies like the others.
  - Written to the cell file only when used, so files from before read unchanged (with Rk = 0).
  - The fit report shows it in its table by temperature.
- **Why opt-in:** refitted with it, the HG2, 30T and Panasonic left it at its floor from 0 °C down, so their cold checks didn't move. Warm it took a real loss (HG2 25 °C checks 21.9 → 14.6 mV), but 0 and 40 °C got slightly worse on both NMC cells, which breaks the rule.
- **Tried and not shipped: time constants on a trend with temperature.** The Panasonic's 0 °C checks went from 31.8 to 66.9 mV, its slow branch forced from about 10,000 s to under 1,300 s.
- **What it showed:** the NMC cells' cold loss depends strongly on charge, which is the excess branch's job, not a branch's time constant (BACKLOG item 7).
- **Tests:** `tests/test_minutes_branch.py` (off in every shipped cell, old rows read with it off, replay and study stepping agree, non-overlapping ranges, the cell file).

## 0.6.19

The NMC cells in the cold (BACKLOG item 7), partly fixed. On the LG HG2 its cold checks are 16–23 % closer, in its voltage checks and in its thermal checks (which run the study model). The Samsung 30T's checks are now consistent with its studies. Neither meets the bar set beforehand (a third better, nothing else worse); they ship by choice as the best per cell for now. Details in [docs/FITTING.md](docs/FITTING.md#the-nmc-cells-in-the-cold-v0619).

- **Diagnosis first:** three causes tested against the data, with no refit:
  - **The inside of the cell runs warmer:** holds for the 30T.
  - **A resistance law that overshoots in the cold:** doesn't apply.
  - **A recovery in rests the model lacks** (140–250 mV over about 3 minutes, below half charge): holds for the HG2.
- **New: replay at the volume-average temperature** (`internal_temperature`, on by default with `like`). Studies already give the electrical model the cell's volume-average temperature, but the fit used the logged surface. A replay now adds the model's own heat × Rth with a lag τ, both from the cell's size and radial conductivity (`ecm.internal_rise`), nothing fitted. Cell files record it.
- **Changed: the excess branch is fitted between the fit's rounds**, so the slow branch is refitted with it there instead of having already taken the same loss.
- **LG HG2 refitted** with both (`excess_polarisation: true`):
  - Cold checks: −20 °C 67.3 → 51.7 mV (worst 200 → 97), −10 °C 50.2 → 42.0 mV.
  - Thermal checks' voltage: −20 °C 75.8 → 60.5 mV, −10 °C 56.5 → 45.9 mV.
  - Headline: 36.6 → 34.7 mV median, 93 % within 1 K unchanged.
  - Worse: 2 of 74 checks, and 4 of 32 fitted measures (the −20 °C steps 43 → 72 mV).
- **Samsung 30T refitted** with the first:
  - Its voltage checks at −20 °C go from 90.0 to 65.3 mV and now agree with its thermal checks, which already had the warmer inside (74 mV, unchanged). Studies with the 30T predict what they did.
  - Worse: 7 of 34 fitted measures, by 1.2 mV at most.
- **A123 refitted** with both (its branch was on already): −12 °C checks 36.2 → 34.6 and 24.2 → 23.0 mV; −15 °C drive cycle fitted on 20.3 → 14.3 mV; a few −5 °C fitted measures worse by 0.6 mV at most.
- **Panasonic NCR18650PF unchanged** (its v0.6.5 fit). **Found:** today's fitting code, with or without fix 1, refits it worse at −10 °C (checks 39.5 → 61.9 mV median), from fitting changes since v0.6.5 that were never run on it. Fix 1 itself barely moves it. It carries the headline validation, so it waits for v0.6.19.1.
- **What's next (v0.6.19.1):** the cold fit is poorly determined, which is also why the Panasonic's refit moves. The cells' recovery (150–200 s) sits on the 120 s line between two branches, and fitted values sit on their limits. Time constants that follow a smooth trend with temperature, then every cell by the bar.
- **Tried and not shipped:**
  - the middle branch up to 600 s (0 and 10 °C checks 19 → 76 mV on the HG2);
  - the excess branch on the 30T (back at its cap);
  - starting the cold tests at 95–97 % charged (their resting voltage says full).
- **Tests:** `tests/test_internal_temperature.py` (the rise by hand, warmer inside under load, the cell file, test lists).

## 0.6.18.1

The public site's study progress bar, fixed. While the engine loaded (about 30 s on a first visit) the bar was drawn full, so it read as finished, then dropped to a few percent when the designs began. It then moved in jumps, with 10–15 s stalls while the four workers finished batches.

- **Loading:** a block slides along the track (length unknown), and screen readers hear it as busy. With reduced motion it is a faint, still bar.
- **Never backwards:** loading takes the first 5 %, the designs fill to 90 % and the worst-case re-check the rest (`web/src/progress.ts`). The engine reports the designs stage as soon as it is ready, before the first design finishes.
- **Between reports** the bar creeps on at the pace measured so far, never past the designs in progress (one per worker).
- **Tests:** `web/src/progress.test.ts`.

## 0.6.18

The showcase: what PackTherm answers and how far to trust it, for a first-time reader. No change to the model or its results.

- **README: "At a glance"** under the introduction. It covers the question PackTherm answers, the answer it gives, why to trust it (measured data on five cells), how to bring your own cell, and where it runs. It also says what it is built with and where it stands: cylindrical cells only, no licence yet, and the assumptions ranked in BACKLOG.
- **README: the roadmap by milestone** (v0.1–v0.2, v0.3, v0.4, v0.5, v0.6, then later), not every version; every version is still here and in its release.
- **Public site: an intro card** above the study form (`web/src/components/Intro.tsx`), with the same question, three facts and links to the validation and the assumptions. Only on the public site, not the app served by `packtherm serve`.
- **Fix:** the README's cell library list and repository layout left out the A123 (LFP), in the library since v0.6.6.
- **Tests:** the intro's heading, its validation figure and links (`web/src/intro.test.tsx`).

## 0.6.17

The cold and charging from empty (BACKLOG item 7), fixed on the A123: its held-out −12 °C drive cycles from 96 and 84 mV RMS to 36 and 24 mV, and its C/30 charge from empty from 96 to 14 mV. Nothing it is fitted on got worse. Details in [docs/FITTING.md](docs/FITTING.md#the-cold-and-charging-from-empty-v0617).

- **New: excess polarisation** (`packtherm/ecm.py`), an optional branch for losses beyond the current the open-circuit curves were measured at. The current smoothed over τ_x drives a drop R_x(SOC, T) · softplus(|i_f| − I_x): I_x is the slow tests' own current (C/30), and R_x follows an Arrhenius law and rises as the charge runs down. Found from the A123's cold errors, which relax at rest over about 200 s and are linear in the current smoothed over 300–400 s above C/30 (about 1 Ω at 25 % charge, −12 °C). On the A123: 95 kJ/mol, half way at 23 % charge, 1.3 Ω at −12 °C and 6 mΩ at 25 °C at 25 % charge.
- **New in test lists: `excess_polarisation: true`** fits it last, with everything else held, on the long and slow tests down to 50 mV above the cut-off. Off by default: the 30T, HG2 and Panasonic are unchanged. Cell files keep it under `model.ecm.excess_polarisation`.
- **New: `start_soc: end`** for checks and thermal checks: a charge's start counted back from full (it must end at the top voltage). The A123's 15 °C charge started 2 % up, not at 0 %; on LFP's steep low end that was most of its error (119 → 31 mV over the whole test with the old model).
- **New warning:** where the tests saw the branch act, the drive profiles averaged about 0.1C. The cell file records that current (`I_tested_A`), and a study warns when the branch acts beyond 1.2 times it. A constant 1C discharge from −10 °C peaks about 6 K warmer with the branch (11.6 against 5.2 °C) and delivers the same charge.
- **The A123 refitted** (library `A123`, `docs/examples/fitting/`): −15 °C drive cycle fitted on 29.6 → 20.3 mV, its near-empty windows 47 → 26 mV; 5 to 45 °C the same or up to 0.6 mV better; 25 °C 4C check 12.9 → 12.7 mV; thermal checks unchanged.
- **Not blind:** the branch was found on the −12 °C checks' errors and three trial versions were scored on them. Its values come only from the tests fitted on.
- **Tried and not shipped** (FITTING.md): solid diffusion (the cold checks 8–9 % closer, the −15 °C near-empty fits 47 → 190 mV), two particle groups (115 → 97 mV), and a linear branch without the threshold (stalled at 85 and 59 mV).
- **Tests:** the branch off by default; ECM stepping and the fit's replay agree with it on; thinning keeps the charge; the start from the end; the cell file round trip; the study warning.

## 0.6.16

Cells from BPX files: `packtherm bpx cell.json` turns a [BPX](https://github.com/FaradayInstitution/BPX) file (Battery Parameter eXchange, the open format for physics-based cell models) into PackTherm cell files. Both new dependencies are optional extras.

- **New: `packtherm/bpx.py`** (`pip install "packtherm[bpx]"`, the `bpx` package, MIT). From the file: capacity and voltage limits; size from the volume and external surface area as a cylinder (only files that say the cell is cylindrical, or given `--diameter-mm` and `--height-mm`); mass from density × volume; heat capacity; thermal conductivity if the file gives one (BPX 1.x has no field for it, so PackTherm reads its `User-defined` block, else uses the chemistry's); and the open-circuit voltage and reversible heat by state of charge, from each electrode's OCP and entropic coefficient between its stoichiometry limits. Blended electrodes are refused.
- **New: `packtherm/bpx_fit.py`** (`pip install "packtherm[bpx-fit]"`, adding PyBaMM, BSD 3-clause): the circuit, generalised from `validation/derive_m50_ecm.py`. The file's DFN runs a C/25 discharge and charge for the open-circuit voltage as the model sees it, then 10 s pulses at 0.2C to 3C from twelve states of charge at 25, 10, 0 and −10 °C (`--quick`: 25, 5 and −10 °C, fewer pulses), and the library cells' circuit is fitted to them. Taking the open-circuit voltage from the file's stoichiometry limits instead left a 42 mV offset, since PyBaMM sets its starting state of charge its own way. PackTherm switches PyBaMM's usage telemetry off when it runs it.
- **Output:** `<name>.yaml` (a datasheet cell definition with the file's values and the circuit's DC resistance) and `<name>_circuit.yaml` (a fitted cell file naming the first under `like`; use it in studies). With `--dcir-mohm` instead, PyBaMM isn't needed and only the first is written, for the lumped model. A derived circuit says it is not measured: for the LG M50 a derivation like this gave about half the measured resistance (v0.6.9).
- **New in datasheet cell files: `entropic_soc` and `entropic_mV_K`**, the cell's own dU/dT by state of charge in place of the chemistry's.
- **Test file:** `tests/data/lg_m50_chen2020_bpx.json`, the LG M50 written as BPX from PyBaMM's Chen2020 set (its header gives the conversions; BPX's reaction rate constant is normalised: m_ref c_max √(1000 mol/m³) / F). It runs in PyBaMM to within 18 mV and 0.4 % capacity of PyBaMM's own Chen2020 at 1C. Its output is in `docs/examples/lg_m50_chen2020_bpx*.yaml`.
  - The size (21.1 × 70.1 mm) and mass (68.0 g) come back exactly.
  - Full derivation: 194 pulses in about 25 s on one core, median pulse error 1.4–2.0 %, the whole record replayed through the circuit to 4.6–4.8 mV.
  - DC resistance 26.7 mΩ at 25 °C, 35.0 at 0 °C. The library M50 (scaled to measured pulses at 25 °C; its temperature dependence is still derived) has 33.7 and 56.0; the v0.4.11 derivation from O'Regan's set had 17.0 at 25 °C.
  - In a study at 25 °C and 1C (fast mode): with a ribbon it runs 4.2 K cooler than the library M50 (less resistance), sealed 5.4 K hotter: with less resistance it runs to empty instead of stopping at the cut-off (3,635 s against 3,490), and heat is highest near empty. Not from the reversible heat (zero in Chen2020): with NMC811's, on the quick derivation, it ran hotter still.
- **Not committed:** the About:Energy parameter sets and measured data that BPX's examples point to (licensing on hold).
- **Tests:** the cylinder from volume and area by hand, the M50 file's values (its open-circuit voltage at half charge by hand from the two OCPs), reversible heat from an expression and a table, what it refuses, cell files with a datasheet resistance and with a derived circuit (fitted, valid, and run in a module study), and the dU/dT table's checks. The `dev` extra includes `bpx` and PyBaMM, so CI runs them.

## 0.6.15.1

Fix: the cell-to-cell spread is now the largest difference between the hottest and coolest cells at the same moment. Up to v0.6.15 it was the hottest cell's peak minus the coolest cell's peak, and those can come at different times (found while testing v0.6.15, BACKLOG item 11a).

- **What was wrong:** with a chiller, every cell starts at the ambient and is cooled from there, so the inlet cell's peak is its starting temperature, and often so is the outlet cell's. On the 35 °C road trip the chilled ribbon designs were reported at about 0 K, while during the chiller's pull-down the inlet and outlet cells are up to 16.5 K apart. Without a chiller the error was smaller but in the same direction: the inlet cell peaks early and cools while the outlet cell keeps warming.
- **Now:** at each time step, the hottest of the outlet cells (interior and edge) minus the coolest of the inlet cells, over the time all of them were simulated (`module_design.cell_to_cell_spread`); `packtherm module --compare` likewise. The new value is at least the old one (to within 0.01 K, from interpolating between time steps).
- **Example studies re-run.** No verdicts or picks changed; none of them limits the cell-to-cell spread.
  - Road trip and 3 × WLTC at 35 °C: chilled designs from about 0 to 4–17 K (up 11 K on average); unchilled within 0.1 K.
  - 1.5C discharge at 25 °C: chilled designs up by 2–7 K, unchilled by 1–5 K.
  - The search and sensitivity examples: the same designs and picks; in the sensitivity ranking the cell-to-cell spread's order is unchanged (`mu_star` within 0.07 K).
  - The module comparison (`docs/examples/m50_module_1.5c_25c.csv`, README table): forced air 4.9 → 6.1 K, bottom plate 6.8 → 9.0 K, side ribbon 13.0 → 16.4 K; with RT31 in the ribbon's gaps 10.8 → 13.6 K.
- **Fast mode:** its largest cell-to-cell difference from normal mode is now 0.77 K (1.5C discharge), was 0.56; FAST_MODE.md and the example re-run test's tolerance (1.0 K) updated.
- **Tests:** the spread by hand (an outlet warming while the inlet is cooled: 20 K at the same moment where the peaks differ by 10), and a chilled design's spread clearly above the difference of its peaks.

## 0.6.15

Which inputs matter most: a study can rank the uncertain inputs around one design by how much each moves its results, with Morris screening from SALib (an optional extra: `pip install "packtherm[sensitivity]"`).

- **New: `packtherm/sensitivity.py`** and a study-file `sensitivity:` section. The design is a pick of the grid study (`balanced` by default; the grid runs first) or named. Nine inputs, each over a default range you can change: ambient (±5 K), cell resistance (its own to the worst case), cell heat capacity (×0.9–1.1), cell conductivity (×0.7–1.3), reversible heat (×0.5–1.5), interface conductivity (×0.5–1.5), air or coolant heat transfer (×0.7–1.3), flow (×0.8–1.2) and chiller set-point (±3 K); only those that apply to the design are varied.
- **Results:** for peak temperature, in-cell spread, cell-to-cell spread, running energy and capacity left, each input's `mu_star` (about how much the result changes across the input's range) and `sigma` (whether that depends on the other inputs). Files: results JSON, ranking CSV, every simulation's inputs and results, and a chart with one panel per result.
- **New: `Coolant.h_scale`**, a multiplier on the coolant h (default 1: results unchanged).
- **Example** (`docs/examples/m50_roadtrip_35c_sensitivity.yaml`): the road trip's balanced design, a ribbon at 0.05 g/s, at 35 °C. 90 simulations in about 2 minutes on two cores; 82 of them pass (8 run hot at the top of the ambient range).
  - Peak temperature: ambient about 9 K across its ±5 K, cell resistance 1.5 K, flow 1.2 K; the interface material and the coolant heat transfer under 0.2 K each. Without a chiller the heat ends up in the 35 °C air, so that sets the peak rather than the path to the coolant.
  - In-cell spread: the cell's own conductivity (0.55 K), then its resistance.
  - Capacity left: the ambient, about 9 percentage points; nothing else moves it by more than 0.1.
- **Where it runs:** the command line and Python. The web app and the API refuse a study with a `sensitivity` section for now. SALib needs numpy 2; the core still runs on numpy 1.24.
- **Found while testing:** the cell-to-cell spread compares the outlet and inlet cells' peaks, which can come at different times, and understates it for chilled designs (BACKLOG item 11a, to fix in a patch).
- **Tests:** which inputs apply to which design, each input moving what it names (and the scaled dU/dT surviving worker processes), a small screening ranking ambient first for an air design, a grid pick as the design, the study-file section, the API and browser refusing it, and the stored example ranking matching its samples.

## 0.6.14

Design search: instead of simulating every combination, a study can search the design space with pymoo's NSGA-II (an optional extra: `pip install "packtherm[search]"`).

- **New: `packtherm/search.py`** and a study-file `search:` section. The design space's numeric lists become ranges: air and coolant flows on a log scale between the smallest and largest listed, the gap (to 0.1 mm) and the chiller (off, or a set-point to 0.5 °C below ambient). Cooling types and fillers stay choices. pymoo's `MixedVariableGA` with rank-and-crowding survival (NSGA-II for mixed variables) minimises the objectives (`mass` and `energy` by default; `volume` and `life` can be added) with one constraint per limit (peak, in-cell spread, recovery, cell-to-cell, delivery, capacity), each positive by how far it is missed and agreeing with `fail_reason`.
- **Judged at worst-case resistance.** A first version searched at the cell's resistance: on a test study 11 of its 12 best designs then failed the picks' re-check. The search now simulates at the worst-case resistance (`worst_case: true`), then runs its best designs (`final_designs`, 12) again in the study's mode at the cell's resistance and makes the picks and re-check as a grid study does.
- **Settings:** `evaluations` (200), `population` (20), `seed` (1: the same seed gives the same search), `mode` (`fast` during the search), `final_designs`, `objectives`, `worst_case`. A design the search returns to is not simulated again.
- **Output:** a search writes `<stem>_search_…` files beside a grid study's, plus `<stem>_search_simulated.csv` with every design it simulated; the results document gains a `search` block, and a note says how it ran.
- **Example** (`docs/examples/m50_roadtrip_35c_search.yaml`, 35 °C road trip): 172 designs simulated in about 6 minutes on two cores, all 12 re-run designs feasible, and the 3 on the trade-off front still pass at worst-case resistance.
  - Lightest: air at 0.246 g/s with a 3.5 mm gap, 0.43 % running energy, where the grid's best air design (0.3 g/s, 2 mm) needs 1.91 %. The wider gap lowers the pressure drop for no added mass, but the module is about 50 % larger by volume instead of 32 %: add `volume` to the objectives when the gap is free.
  - Balanced: a ribbon at 0.032 g/s, 0.10 % (the grid's 0.05 g/s ribbon: 0.14 %).
  - Lowest energy: a ribbon at 0.028 g/s with RT42, 0.10 %. The grid's 0.02 g/s ribbon with RT42 needs 0.09 %: the search missed that corner.
- **Where it runs:** the command line and Python. The web app's in-browser engine and the API refuse a study with a `search` section for now (pymoo's moocore is compiled and has no browser build, and a search is hundreds of simulations).
- **Tests:** variables to designs by hand, constraints against `fail_reason`, the ranking of the best designs, a small search end to end (its picks robust, the search at worst case and the final rows at the cell's resistance), the study-file section, and the API and browser refusing it. The `dev` extra includes pymoo, so CI runs them.

## 0.6.13

Battery life: each module design reports the capacity left after some years of its duty, from NREL's BLAST-Lite ageing models.

- **New: `packtherm/life.py`.** One day is the duty as simulated (the cell's state of charge, and its temperature halfway between its hottest and coolest points), then parked for the rest of 24 h at `life_park_C` (default: the study's ambient) and the state of charge it ended at. BLAST-Lite's calendar and cycle ageing models run that day for `life_years` (default 8).
- **Models:** the LG M50 and MJ1 have their own (NMC811 / graphite-Si). The others use the closest model by chemistry and say so in `life_model`: the Panasonic 18650B for NCA (the NCR18650PF), the Sony-Murata 3 Ah 26650 for LFP (the A123), and the M50's for other NMC cells (30T, HG2, user cells).
- **BLAST-Lite is copied in** (`packtherm/_vendor/blast`, BSD 3-clause, licence and notice kept; upstream commit 991591726c07), rather than a dependency: its package pins Python ≤ 3.13 and numpy < 2 and pulls in weather-data packages. Only the models and the rainflow counter are copied. Changes: relative imports, no plotting, and a stand-in for `np.trapz` (removed in numpy 2.4, which breaks upstream too). A test checks the copy gives upstream's capacity on a test day to 1e-12 for all four models.
- **Study files:**
  - `options.life_years` (0: no estimate) and `options.life_park_C`;
  - `requirements.capacity_min_pct`: designs keeping less fail with `ages`; null (default) reports only.
- **Results:** `capacity_after_pct`, `life_years` and `life_model` on every design; the CLI summary gives each pick's capacity; the web app has a "Capacity left" column and shows it on the pick cards.
- **Example studies re-run** (verdicts unchanged). Road trip at 35 °C: 46–52 % left after 8 years sealed, 55–57 % for every cooled design that passes. 3 × WLTC at 35 °C: 69–70 %. 1.5C discharge at 25 °C: 62–71 %. Between passing designs life hardly differs: most of each day is parked at the ambient.
- **Limits** (BACKLOG item 17): every day is the study's day (a hot-day study ages the cell as if every day were hot), so compare designs with it rather than read it as the car's life; ageing does not raise the resistance during the study.

## 0.6.12

The liquid coolant's heat transfer and pressure drop come from the channels' shape, the flow and the coolant's properties, using two new dependencies: ht and fluids (Caleb Bell, MIT, pure Python).

- **Changed: coolant h per channel shape** (`packtherm/channels.py`). Up to v0.6.11 every cold plate and ribbon got an assumed 1500 W/(m² K) at 0.05 g/s per cell, scaled by an assumed flow exponent. Now:
  - laminar rectangular passages, fully developed (Shah and London, by aspect ratio) with Hausen's thermal-entry rise;
  - Gnielinski when turbulent, blended between Re 2300 and 3000;
  - fin efficiency for the walls and ribs;
  - the result is taken per area through which the cell is cooled.
- **What it gives:**
  - Bottom plate (10 × 4 mm channels under half the footprint): about 570–720 W/(m² K) per can base, depending on flow and coolant temperature. Its in-cell spread falls (8.2 K at 1.5C, was 9.1) and its cells run 0.3–4 K warmer.
  - Side ribbon (21 ports of 1.7 × 2.15 mm): about 1,890–1,980 per bonded strip, so ribbon designs barely change.
  - The channels are laminar (Re about 1–50).
- **Changed: the module channels' pressure drop** comes from Shah and London's laminar friction (and fluids' turbulent friction). For a path of 20 cells it is under 1 kPa, rising sevenfold from 25 to −20 °C with the glycol's viscosity. Up to v0.6.11 it was an assumed 20 kPa. The rest of the loop (hoses, manifolds, chiller, radiator) is still an assumed 30 kPa at 0.05 g/s per cell, so pump power fell from 7.9 to 4.7 mW per cell at that flow.
- **Coolant properties:** 50/50 ethylene glycol by mass, tabulated from CoolProp's MEG[0.5] (`data/meg50_properties.csv`, written by `validation/coolant_properties.py`; CoolProp is needed only for that). Heat capacity 3338 J/(kg K) at 25 °C (was 3500), so the coolant warms about 5 % more.
- **New assumptions:**
  - `Coolant.cells_per_channel`: 20 cells in series along one coolant path;
  - `PlateGeometry.channel_width_mm`: 10 mm;
  - `Coolant.h_override` replaces the computed h.
  - Removed: `h_ref`, `h_flow_exponent` and `dp_ref_Pa` on the coolant.
- **Design results:**
  - **Road trip:** 24 of 39 feasible (was 23). The lightest cold plate (0.02 g/s) now runs over the limit (45.4 °C), while the 0.05 g/s chilled plates now pass. Lowest energy pick: a ribbon with RT42 at 0.02 g/s (0.09 %); balanced pick: a ribbon at 0.05 g/s (0.14 %).
  - **3 × WLTC:** within 1.2 K of ambient.
  - The 1.5C discharge still has no feasible design.
- **Browser engine:** the site serves ht and fluids' wheels beside PackTherm's (`py/manifest.json` lists them).
- **Tests:** a square duct's Re, f Re and Nu by hand; h hardly changing with flow (laminar); pressure drop proportional to flow and rising with viscosity in the cold.

## 0.6.11

The lumped model's slow losses: datasheet cells and the MJ1 make about the right heat.

- **Changed: lumped cells add slow losses.** A DC resistance read over seconds misses the losses that keep building over minutes (diffusion): on a steady discharge a lumped model made 22–64 % of the fitted circuit's heat. The lumped model now carries a slow branch, a first-order overpotential that under steady current builds to +88 % of the DC resistance with a 7-minute time constant (NMC and NCA; LFP: +160 %, 4 minutes) and fades in rests. It has its own temperature dependence (26 kJ/mol; LFP 36).
- **How it was set:** tuned so lumped models of the PF, 30T and HG2 (NMC/NCA) and of the A123 (LFP), from their 10 s DC resistance, make the heat of their fitted circuits over steady discharges (0.5–2C), 2C pulses, a measured drive cycle and a 0.5C charge at 25 to −10 °C (`validation/tune_lumped_slow.py`). Lumped heat over circuit heat moved from 0.33–1.05 to 0.69–1.19 (NMC/NCA) and from 0.16–0.68 to 0.58–1.27 (LFP).
- **Checked, never tuned on:**
  - The M50's circuit: 0.98–1.42 (above 1.15 only on 2C pulses).
  - The M50's measured 1C discharges, with the datasheet's 30 mΩ: surface rise 8.0–8.4 K against 8–10.4 K measured (was 5.5–5.9); surface RMS 0.8–1.1 K (was 1.0–2.1); core 0.9–1.7 K (was 2.0–3.0).
- **Who it changes:** user-defined datasheet cells (by their chemistry), the MJ1 and the lumped comparison versions. Circuit cells (the M50, PF, 30T, HG2, A123 and fitted cell files) are unchanged, and so are the example studies. A datasheet cell's summary (`packtherm cells my_cell.yaml`, the web app) shows the slow losses.
- **Tests:** hand calculations for the branch (energy held at a constant current; its decay in a rest).

## 0.6.10

A small patch from a check of every library cell after v0.6.9 (discharges at 0.2–2C from −20 to 40 °C, charges at 0.3–0.7C from 0 to 40 °C, and fast studies of every duty type at −10, 0, 25 and 40 °C: no errors, results as expected).

- **Fixed: the Panasonic NCR18650PF and LG MJ1 had no lower temperature limits,** so a study charging them in the cold gave no warning. Both now warn below 0 °C on charge and −20 °C on discharge (Panasonic's PF sheet; the MJ1 specification the library already cites). Some later copies of the PF sheet give charging from +10 °C.
- **Fixed: a cell charging at exactly its lower limit was reported as below it** ("Charging at −0.0 degC, below the 0 degC limit"; the A123 at a 0 °C ambient dips a few hundredths of a kelvin). Dips under 0.05 K are no longer reported.
- **Tests:** every library cell with a circuit or a datasheet carries its lower limits.

## 0.6.9

The LG M50 against measured data, with a thermocouple inside the cell (Warwick, Gulsoy et al., Mendeley bf6fksxpp2 v2, CC BY 4.0).

- **Changed: the library M50's resistance, ×2.04.** Its circuit, derived from a physics model in v0.4.11, had half the real cell's resistance: on the 2C pulses of six fresh cells it dropped 130–200 mV where they dropped 270–400 mV (its open-circuit voltage was within 10–50 mV). One scale on every loss term, fitted on the 2C pulses at 30 % charge and above, takes them from 167 to 18 mV RMS; the C/2 pulses (not fitted) from 39 to 13 mV. Near empty it now drops too much (55 mV). The v0.6.8 circuit is `M50-DERIVED`.
- **The core-temperature check.** Seven 1C discharges with the core measured, never fitted on, predicted from the current alone: voltage 18–40 mV (was 114–146), surface 0.8–0.9 K (was 1.1–2.2), core 0.7–1.4 K (was 2.2–3.2). The heat had been about 60 % of the real cell's. The core runs 2–3.5 K above the surface at the end, the model's 1.7–2 K; a tenth of the radial conductivity (0.12 W/(m K), BACKLOG item 5) gives 14–16 K and is ruled out. Checked at 25 °C only: the temperature dependence is still the physics model's.
- **Design results move.** With twice the heat the M50 studies run hotter: on the road trip an uncooled pack reaches 70 °C (was 55), the lightest feasible design is air at 0.3 g/s per cell (1.9 % of the energy moved; 0.15 g/s now fails the worst-case check), and liquid cooling costs about 0.1 % (was 0.05). Still 23 of 39 feasible. The 1.5C full discharge at 25 °C, the M50's rated current, now has no feasible design (was the hard example); 3 × WLTC keeps every cooled design within 1.1 K of ambient. All three examples, the comparison CSVs and the field figure are re-run.
- **Reading the data:** `validation/prepare_m50_core.py` (mat-io, only for preparing) and `validation/prepare_m50_rpt.py`, which takes a MATLAB table's numbers straight from the file's elements (mat-io needs more than 7 GB for the 241 MB characterisation file). `validation/fit_m50_scale.py`, `validation/check_m50_core.py`, `docs/figures/make_m50_measured.py`.
- **Drive cycles, never fitted on:** three cells' 8 h of drive cycles with regen, top-ups and rests (`validation/prepare_m50_drive.py`, h5py, only for preparing; `validation/check_m50_drive.py`): 34–36 mV RMS while current flows (the derived circuit: 44 mV). Most of what is left is the open-circuit curve, 15–35 mV low at rest. The file's temperatures have no clock shared with its current and are not used.
- **The M50's cold limits** (no charging below 0 °C, discharge to −20 °C, from LG's specification): a study charging it in the cold gave no warning before.
- **Lumped models make too little heat:** 22–64 % of the fitted circuit's on a constant discharge (the M50's datasheet 30 mΩ: about half its measured heat). The library's lumped versions and the v0.6.8 M50 are now listed apart, for comparison only (`packtherm cells`, the API's `group`, the web app's cell list, which says so when one is chosen). User-defined datasheet cells and the MJ1 still use the lumped model: BACKLOG item 2, next.
- **Checked across the M50's range:** discharges at 0.2–2C from −20 to 40 °C, charges at 0.3–0.7C from 0 to 40 °C, and fast studies of every duty type at −10, 0, 25 and 40 °C ran without errors; it delivers 93–98 % of 5 Ah (the cells measured 4.7–4.9 Ah at 1C). Its cold behaviour is still the physics model's, not measured.
- **Not read:** the long-term ageing files (22 GB).
- **Tests:** the pulses, the scale, a 1C discharge predicted, the core above the surface (`tests/test_m50_measured.py`). Five tests that used the M50 as a convenient cell now use a duty it can deliver at its measured resistance (a 2C module study to 1.5C, the browser check to 0.8C, the reversible-heat check at 70 % charge, where a 1C charge no longer meets the voltage limit at once).

## 0.6.8

A patch of fixes for the known issues after v0.6.7.

- **Fixed: cold drive cycles were cut short in the fit.** A long test's fitted part ended at the first sample below its knee; in the cold a drive cycle's peaks dip below it within seconds, so the 30T's and HG2's −20 °C Mixed1 were fitted on 15 s (the 30T's 180 mV without pulses in v0.6.6), and the HG2's 0 and −10 °C cycles on a fifth of their charge. The knee is now where the voltage stays below it under load for a minute, or where the charge counted reaches it, and the slow branch is fitted down to 30% state of charge at least. 30T checks 26.5 → 25.7 mV (68% within 1 K); HG2 36.6 → 36.6 mV (−10 °C 4.5 mV better, −20 °C 6.8 mV worse). Without the 30% (a first try) the HG2 went to 39.0 mV: its 25 °C middle branch was set by the low charge the model handles worst. The 30% was chosen with the checks in view.
- **Hysteresis in two parts.** A share of the gap follows the current's sign at once (Plett), chosen per temperature on the drive cycles. The A123's profiles at 5–45 °C are 3.9–7.2 mV (v0.6.7: 4.1–8.1), its 4C-peak check 11.6 mV (11.9), its held-out charge 8.1 mV (8.2). Its −5 and −15 °C profiles fitted on are 7.4 and 29.6 mV (22.3, 44.6), but its −12 °C checks are 102 and 91 mV (98, 88): below 30% the cell still runs out first.
- **Fixed: the HG2's hysteresis estimate had the wrong sign** (−12 mV; now 14 mV): a slow charge counting more charge in than out is stretched onto the discharge's range.
- **New: a note where the tests don't pin the split between the branches** (two or more branch values at their range's edge): the A123 at five temperatures, the HG2 at 9 and 0 °C.
- **Studies:** a module a little warm in a cool ambient is ready again (no warmer than 25 °C and within the event's headroom to its peak limit), so a sealed module at −10 °C no longer fails on recovery; the low-temperature warnings need 0.05C held over 30 s, not a moment's regen. The library notes the HG2's 2.78 Ah (8% more cells than its 3.0 Ah rating).
- **Tried and not shipped:** charge lost with rate (a surface state of charge; fitted to zero on the 30T and HG2, no gain), the rise near empty on charge (no gain on the A123's charge from empty, whose error is the open-circuit curve below about 7%).
- **Not done: the core-temperature check** against the LG M50 with an embedded thermocouple; its 2.3 GB archive is still to be unpacked (v0.6.9).
- **Tests:** the knee against a dip; hysteresis share on a known cell; recovery in the cold; regen blips.

## 0.6.7

LFP hysteresis, datasheet temperature limits, and the fixes from the audit after v0.6.6: the eighth v0.6 mini update.

- **New: hysteresis** (LFP). The circuit can carry a state between its charge and discharge branches: charging moves it onto the charge branch, discharging off it, crossing most of the gap in 1/k Ah. The gap G and rate k are fitted at each temperature from a `slow_charge` (a slow charge from empty) in the test list, and written to the cell file. Heat counts the loop (half the gap per unit of charge). A cell with no slow charges has none: the 30T and HG2 refit to 26.5 and 36.6 mV on their checks, as before.
- **The A123 refitted with hysteresis**, from its C/30 charges at six temperatures; the 15 °C one is held out.
  - Held-out charge (10–95%): 8.2 mV, was 41.2 mV. The gap is 28 mV at 25 °C, 51 mV at −12 °C.
  - Discharge profiles fitted on: 4.1–8.1 mV at 5 to 45 °C (was 4.2–6.6); the 4C-peak check 11.9 mV (was 8.2); the −12 °C checks 98 and 88 mV (were 104 and 93).
  - Its branch values are less physical than before, and the rate sits at its 100 per Ah bound; its 10 s DC resistance at 25 °C is 14.4 mΩ (was 16.9; `A123-LUMPED` follows).
  - Charging from empty still runs about 200 mV low over its first 10%.
- **The cold is not fixed.** Two attempts, neither shipped (FITTING.md); BACKLOG item 7 has them.
- **New: datasheet temperature limits** for the 30T (charge 0 to 50 °C, discharge −20 to 80 °C), HG2 (0 to 50, −20 to 75) and A123 (0 to 55, −30 to 55), and new `T_min_charge_C` / `T_min_discharge_C` for any cell (user cell files too). A study warns when the cell charges, or discharges, with any part colder than them: below 0 °C, charging can plate lithium. A drive cycle's regen counts: an A123 module on WLTC at −10 °C now warns.
- **New: a warning below a fitted cell's tested state of charge.** The tested range now runs down to where the long tests end, not only the pulses.
- **Fixed (v0.6.6):** a fit without pulse tests recorded no charge rate and an instantaneous discharge peak; it now records each window's 30 s mean peak each way. The A123 is tested to 0.97C discharge and 0.41C charge. Studies of it with regen no longer warn that its charge wasn't tested.
- **Fixed:** wording for fits without pulses (`kinetics_from`, `tau_m_from`); rests logged once a minute are no longer reported as gaps; the "coarse for pulse tests" warning only where there are pulses.
- **Data:** the A123's C/30 charges at every temperature (`validation/prepare_a123.py`).
- **Tests:** hysteresis from a slow charge on a known cell; its heat; the lower temperature limits and the library's; the state-of-charge warning; slow-logged rests.

## 0.6.6

An LFP cell, and fitting without a pulse test: the seventh v0.6 mini update.

- **New: fitting without a pulse test.** A test list's `pulses` is now optional where a temperature has discharges or drive cycles. The kinetics then come from their sudden changes in current (0.5C or more from one sample to the next), each from 5 s before to 60 s after, scored on the change from its first sample as a pulse is. They're parts of the long test's own replay from its rested start, so they need no settled rest before them. Stages 1 and 4 use those at 20–95% state of charge. The file and report say when a fit had no pulse test.
- **Proven before the LFP fit:**
  - on a known cell tested as the A123 was (no pulses): every value within 6%;
  - on the 30T and the HG2 with their pulse and step tests taken out: checks 29.4 mV (with pulses 26.5) and 35.4 mV (36.6), 77% and 96% within 1 K. The branch values differ a lot either way; the library's 30T and HG2 keep their pulse fits.
- **New cell: the A123 ANR26650M1B** (LFP / graphite, 26650, 2.5 Ah), fitted blind once at −15 to 45 °C from the open UCCS dataset (Kawakita de Souza, CC BY 4.0) and added to the library as `A123`, with `A123-LUMPED` for its size and thermal properties (LFP values; entropic heat from v0.5.4's LFP profile).
  - Fitted on: 4–7 mV RMS on its drive profiles from 5 to 45 °C; 21.8 mV at −5 °C, 48.4 mV at −15 °C.
  - Checks, never fitted to: a 25 °C profile at four times the current, 8.2 mV; two −12 °C profiles, 104 and 93 mV; a 25 °C C/30 charge, 59.7 mV. Median 76.5 mV, 75% within 1 K.
  - What it exposed (v0.6.7): in the cold the cell runs out well before the model (180–270 mV high below 25%), and its early losses are over-predicted by about 120 mV; on charge the model is 35–50 mV low, LFP's hysteresis.
  - The rig can't be calibrated on these tests (rises under 1 K at 25 °C): h ran to its limit, which the file flags.
- **Data:** `validation/prepare_a123.py` reads the dataset's Excel exports (its .mat files have no temperature) into `validation/data/a123_26650/` (19 files, 4.4 MB) with a manifest. −25 °C is left out: its drive profile logged no cell temperature.
- **Tests:** the known cell without pulses; the windows (no overlaps, from the long test's replay); a test list without pulses; the A123 in the library.
- **Docs:** FITTING.md (fitting without pulses, the 30T and HG2 without them, the A123 blind, limits), README, HISTORY, BACKLOG (item 7), TEST_DATA.

## 0.6.5

Capacity by temperature, the sixth v0.6 mini update: the two faults the LG HG2's blind check found, fixed.

- **New: open-circuit curves by temperature.** A test list can give a slow (C/20) discharge at each temperature (`temperatures[].slow`), each starting full. Each becomes an open-circuit curve against the same state of charge: the charge left, as a share of the 25 °C capacity. A cell that delivers less in the cold reaches its cut-off sooner there, and charge is still conserved as it warms or cools. Between curves the voltage is interpolated linearly in temperature; beyond them, the end curve holds. Rests are read through the curve at the cell's temperature.
  - The model (`ECM.ocv(soc, T)`), the studies, the measured-heat check, the fitted cell file (`open_circuit_voltage.by_temperature`) and the report's chart all follow.
  - Cells and files without them run as before.
- **Fixed: the middle branch could take the slow branch's place.** Its time constant is now capped at 120 s, the slow branch's floor (was 300 s). On the HG2 at 10 and 0 °C it had run to 235–300 s with no slow branch left, holding 1C discharges 90–150 mV low.
- **Results** (median voltage error on the checks, never fitted to):

  | Cell | v0.6.4 | v0.6.5 | Within 1 K |
  |---|---|---|---|
  | LG HG2 | 59.7 mV | 36.6 mV | 93% (was 89%) |
  | Samsung 30T | 27.7 mV | 26.5 mV | 66% (was 62%) |
  | Panasonic PF | 24.4 mV | 26.4 mV | 81% (unchanged) |

  - **HG2:** the curves by temperature alone gave 59.7 → 55.9 mV; the cap gave the rest. v0.6.4 had named the capacity as the main cause, but it was the smaller part.
  - **30T:** its R0 now rises from −10 to −20 °C, as it should.
  - **Panasonic:** it has a slow test at 25 °C only. The cap costs it a little at 0 and −10 °C, where its middle branch had been at 138 and 121 s.
- **Left open (BACKLOG item 7):**
  - at 40 °C the HG2 delivers 2.50 Ah at 1C against 2.69 at C/20, which the model doesn't follow (up to 180 mV high near the end);
  - at 10 and 0 °C its middle branch sits at the cap with no slow branch;
  - −10 and −20 °C are still 60–70 mV.
- **None of the three cells is a blind check now.** The next cell (an LFP, v0.6.6) will be.
- **Data:** the C/20 test at every temperature for the 30T and the HG2, unchanged, in `tests/data/` (10 files, 0.7 MB). `validation/prepare_mcmaster.py` copies them.
- **Tests:** a known cell whose curve shifts with temperature. The fit finds each curve within 6 mV, and a 0 °C discharge ends within 2% of where the cell's does (one curve runs 4% on). Plus the curves through the cell file.
- **Docs:** FITTING.md (the model, the HG2 follow-up, three cells side by side), README, HISTORY, BACKLOG (item 7 rewritten).

## 0.6.4

The LG INR18650-HG2, the fifth v0.6 mini update: a third cell, fitted blind with the method of v0.6.3 unchanged, and added to the library.

- **New: the LG HG2 in the library** (`HG2`). It is a 3 Ah NMC / graphite + SiO 18650, fitted at 40, 25, 10, 0, −10 and −20 °C from the McMaster tests (Kollmeyer, Naguib and Skells, Mendeley Data v2, 2020, CC BY 4.0). The fitted cell file ships with PackTherm. `HG2-LUMPED` carries its size and limits (from the lab's technical sheet), a mass derived from its stated 240 Wh/kg, and the fitted 10 s DC resistance (28.3 mΩ at 25 °C) as a lumped resistance.
- **Blind results.** The fit was run once and reported as it came out. On 74 tests it never saw, from current alone: **59.7 mV** median voltage error and **89% within 1 K**. At 25 °C it is 22.0 mV, in line with the Panasonic (18.2) and the 30T (17.4). Elsewhere it is 43–70 mV. See [docs/FITTING.md](docs/FITTING.md#a-third-cell-fitted-blind-the-lg-hg2).
- **What it exposed: one capacity for every temperature.** The fitted cell takes its capacity and open-circuit curve from the 25 °C C/20 test (2.78 Ah). The HG2's C/20 capacity is 2.69 Ah at 40 °C and 2.50 at −20 °C, so the state of charge drifts through a discharge, and even the fitted discharges reach 140 mV at 40, 10 and 0 °C. The middle branch also drifted to the slow branch's time scale at 10 and 0 °C. Both go to v0.6.5 (BACKLOG item 7, new). The method was not changed here.
- **The rig, again.** The HG2 warms by at most 8 K in these tests, which leaves the rig loosely pinned: h = 130 W/(m² K), and the fixture at its limit. A radial conductivity of 0.06 W/(m K) fits the checks better (44.5 mV, 95% within 1 K), but it is below any jelly roll's. It is standing in for something the model lacks, most likely the thermocouple's lag. Reported only; the fixture ships (BACKLOG item 5).
- **One data-preparation script for both McMaster datasets** (`validation/prepare_mcmaster.py 30t|hg2`, replacing `prepare_samsung_30t.py`). It rebuilds the 30T's 94 tests byte for byte. For the HG2 it also:
  - picks the first 1C discharge as the one before the UDDS cycle (the 10 °C tests ran out of order);
  - reads a start time missing its `_`;
  - replaces a lone temperature reading more than 5 K from both neighbours;
  - leaves out runs that discharged under a quarter of the capacity, listed in `excluded.json`: five 40 °C drive cycles run at room temperature and stopped at 0.2 Ah, and an empty 25 °C HWFET.

  Gzipped CSVs are now written without a timestamp, and left alone when unchanged.
- **Data:** the HG2's pulse tests at six temperatures and its 25 °C C/20 test, unchanged, in `tests/data/lg_hg2/` (3.8 MB). Its 86 discharges and drive cycles, processed, in `validation/data/lg_hg2/` (3.8 MB). Both CC BY 4.0, credited in their READMEs.
- **Tests:** the library HG2 against its documented fit; the data preparation's rules (start times, folder names, tails) and both manifests.
- **Docs:** FITTING.md (the HG2, and three cells side by side), README, HISTORY, BACKLOG (item 7 new, item 5 updated, later items renumbered), TEST_DATA.

## 0.6.3

The Samsung INR21700-30T, the fourth v0.6 mini update: a second cell fitted with `packtherm fit` and added to the library, and what it showed about the method.

- **New: the Samsung 30T in the library** (`30T`). It is a 3 Ah high-power 21700, fitted at 40, 25, 10, 0, −10 and −20 °C from the McMaster tests (Kollmeyer and Skells, Mendeley Data v2, 2023, CC BY 4.0). The fitted cell file ships with PackTherm. `30T-LUMPED` carries its size, the mass derived from its stated 166 Wh/kg, and its limits, with the fitted 10 s DC resistance (14.3 mΩ at 25 °C) as a lumped resistance. The cathode isn't stated by the source, so its thermal properties and zero entropic heat are assumptions.
- **Results.** On 82 tests it never saw, from current alone: 27.7 mV median voltage error and 62% within 1 K. From 40 to 0 °C the error is 13–28 mV, and every test at 25 and 40 °C is within 1 K. The cold is weaker: 51 and 79 mV at −10 and −20 °C, where values sit at their limits. See [docs/FITTING.md](docs/FITTING.md#checked-on-a-second-cell-the-samsung-30t).
- **Fixed: the middle branch's time constant was left loose by the pulses.** The 30T's 25 °C pulses fit as well with it at 30 s as at 290 s, and at 290 s its 1C discharge ran 50–60 mV low. Where there are long tests, the fit now runs both ways: once with the time constant from the pulses, once from the long tests. It keeps the one that fits the discharges and drive cycles better, provided the pulses still fit within 10%. Only fitted tests decide. Each temperature's choice is in the file (`by_temperature[].tau_m_from`). A fit takes up to twice as long.
- **The Panasonic refitted** with it: 24.4 mV median on its 43 checks (was 28.2) and 81% within 1 K (was 79%). −10 °C improved from 54 to 34 mV, and −20 °C worsened from 67 to 92 mV.
- **New: the test rig, calibrated.** A test list can calibrate the rig for the thermal checks on tests that are fitted to (`chamber_calibration`), with the heat from their measured voltage. One test sets the chamber's convection. A drive cycle as well sets the heat capacity the cell's fixture adds. Both are the rig's, used for the checks only, and recorded in the file's provenance.
- **Open question: the fixture, or the cell's conduction.** On the 30T the fixture explains the drive cycles' peaks about as well as a radial conductivity of 0.12 W/(m K) instead of the assumed 1.2, and one case thermocouple can't tell them apart (BACKLOG item 5).
- **The 30T's data, prepared with care** (`validation/prepare_samsung_30t.py`):
  - the ambient is the cell temperature after the settled rest before each test, since the chambers ran off their setpoints;
  - the tests whose files begin mid-discharge start from the charge the tester counted;
  - a block logged twice is kept once, and a chamber's ramp after a test is cut.
- **Faster import:** `packtherm.fitting` loads its parts when first used, so the cell library can read a fitted cell file without loading the fit.
- **How blind this is.** The 30T was the promised independent check of the method. The middle-branch fault showed in its fitted tests, and the fix decides on fitted tests. But the alternatives, and the rig's form, were compared on both cells' checks before choosing. The LG HG2 (v0.6.4) will be fitted with the method as it stands.
- **Data:** the 30T's pulse tests at six temperatures and its 25 °C C/20 discharge, unchanged, in `tests/data/samsung_30t/` (4.1 MB). Its 94 discharges and drive cycles, processed, in `validation/data/samsung_30t/` (2.2 MB). Both CC BY 4.0, credited in their READMEs.
- **Tests:** the library 30T against its documented fit, its resistance growing in the cold, the rig calibrated on the 30T's fitted tests, and test lists with calibration tests.
- **Docs:** FITTING.md (the two ways, the rig, the 30T's results and how independent they are), README, HISTORY, BACKLOG (items 5 and 6), TEST_DATA.

## 0.6.2

Fitting across temperatures, the third v0.6 mini update. Fitted cells can now be used in studies.

- **New: test lists.** `packtherm fit tests.yaml` takes a cell's tests by temperature: pulse tests, steps, full discharges and drive cycles, plus checks the fit never sees. Paths are relative to the list; every problem in a list is reported at once. Compressed CSVs (`.csv.gz`) are read too.
- **New: values by temperature.** Each temperature is fitted on its own, and PackTherm's circuit model now holds a table of values by temperature (`ECM.by_T`): interpolated in 1/T between the fitted temperatures, and carried beyond the coldest and warmest by Arrhenius laws fitted through them. Existing cells are unchanged.
- **New: a third branch.** A middle RC branch (tens of seconds) sits between the charge transfer (seconds) and the slow branch (minutes). With two, the fit had to choose, and predicted drive cycles ran cold. Off in the library cells.
- **New: fitted cells in studies.** A file fitted at three temperatures or more, naming a cell for its size, mass and thermal properties (`like: PF`), loads as `cell: my_cell.yaml` in a study, the API and the CLI. Runs that go beyond the tested temperatures (by more than 2 K) or C-rates get a warning in the results.
- **New: checks as a study runs the cell.** With `like` and the chamber's convection given, each check is run electro-thermally from its measured current alone, and its voltage and surface temperature are compared with what was measured, beside a library cell's (`errors.held_out_electrothermal`, and a chart in the report).
- **The fit, reworked from what the checks showed:**
  - the slow branch is fitted on long tests only (steps, discharges, drive cycles): fitted with the pulses, it went to tens of seconds, and drive cycles ran cold;
  - long tests are scored on their voltage down to the knee near empty, not relative to their first sample, which carried one sample's error through hours;
  - the rise near empty is fitted on pulses and long tests run to their end;
  - three rounds, not two.
- **Fixed, found by the known-answer tests:** the rise near empty was set to zero while the slow branch was fitted, so the slow branch made up for it. On tests made by a known cell, the slow branch's time constant ran to 10x its true value. It now comes back within 10%.
- **Results.** The Panasonic NCR18650PF fitted at five temperatures (−20 to 25 °C), from files in the repository, predicts 43 tests it never saw, from their current alone: 28.2 mV median voltage error against 32.7 mV for the hand-tuned library cell, and 79% within 1 K against 86%. Its temperature peaks run about 1 K cold, in the last minutes near empty (BACKLOG item 6). See [docs/FITTING.md](docs/FITTING.md); the worked example is in `docs/examples/fitting/`.
- **Tests:** known answers at one and three temperatures (values following known laws), the temperature table and middle branch, fitted cells in studies and their range warnings, test lists, and a real three-temperature fit. Six more Panasonic files in `tests/data` (the 10, 0, −10 and −20 °C pulse tests and their steps, unchanged, CC BY 4.0).
- **Docs:** FITTING.md rewritten for test lists, the table and the results; BACKLOG item 6 rewritten (the cold peaks); README and HISTORY.

## 0.6.1

Fitting a cell model at one temperature, the second v0.6 mini update.

- **New: `packtherm fit` and `packtherm.fitting`.** The command fits PackTherm's circuit model (`packtherm.ecm.ECM`) to a slow discharge, a pulse test and, optionally, steady steps with rests, all at one temperature.
  - **Through time:** each pulse, and each rest after a step, is replayed through the same simulation PackTherm runs (a test checks they agree to 1e-9 V) and fitted on how the voltage changes. Pulses that follow each other within a minute are replayed from the last long rest before them, so the slow recovery from one pulse is not mistaken for the next one's response.
  - **The open-circuit voltage and capacity** come from the slow discharge, with the cell's own drop added back from the fitted model. **The state of charge** is anchored at a settled rest and carried by the charge counted.
  - **Held-out tests** (`--check`) are predicted afterwards, never fitted to, alongside a library cell (`--compare`).
  - The fitting code treats a model as an interface, so a generic circuit with a chosen number of branches can be added later and share the rest.
- **New: the fitted cell file** (YAML) and **an HTML report** beside it:
  - each value with its source (`fitted`, `data`, `default` or `not fitted`), a 95% range and flags;
  - pairs of values that trade off;
  - where the model is valid (cell temperature, state of charge and C-rates the tests covered);
  - its errors on each kind of part fitted and on each held-out test;
  - measured against rated capacity;
  - every data warning;
  - provenance: each input's SHA-256, the dataset's citation and licence, the PackTherm version, the date and the settings.
- **Studies refuse a fitted cell file for now.** Fitted at one temperature, its temperature behaviour is borrowed from the library NCR18650PF, which would make thermal results look more certain than they are. Every route into a study (study files, `get_cell`, the API, the web app's engine) gives the same message; v0.6.2 fits that behaviour from tests at several temperatures.
- **Honest ranges.** The usual least-squares ranges treat every sample as independent. On noise-free test data with known answers, every true value fell outside them, because what is left after a fit like this is the model's misfit, shared across a whole pulse. The ranges now count each pulse and step as one piece of evidence (cluster-robust), and 7 of 8 true values lie inside them.
- **Checked against known answers**: tests made by a cell with known values come back within 1–5% (`R0` within 0.1%), and a drive cycle the fit never saw is predicted to 0.2 mV RMS.
- **Checked on real data in every CI run.** The Panasonic NCR18650PF at 25 °C (Kollmeyer, CC BY 4.0) gives:
  - 2.995 Ah measured (rated 2.9 Ah);
  - a UDDS drive cycle the fit never saw predicted to 5.3 mV RMS, against 10.1 mV for the library cell;
  - pulses at 20–95% state of charge to 8.9 mV, and rests after steps to 7.6 mV.
  - One more file from the dataset is in `tests/data` (16 KB, unchanged): the steps and rests that complete the pulse test.
- **Fixed: charge across a step that falls between two samples.** Where logging is sparse (every 5 min in a rest), averaging the current at the two ends counted charge that never moved: 0.036 Ah at every step of the Panasonic steps file, and a false "counter disagrees by 20%" warning. Where the current changes between two samples, the tester's charge counter is used.
- **Docs:** [docs/FITTING.md](docs/FITTING.md): the tests it needs, the method, the file, the results and the known limits. The model's two branches cannot follow every time scale a cell responds on. This is now a backlog item, and the case for the planned generic circuit.

## 0.6.0

Cell test data, the first v0.6 mini update. v0.6 fits a cell model to measured test data; this step reads and checks the data.

- **New: `packtherm.testdata` and `packtherm data <file>`.** It reads a cell test from CSV/TSV, or from MATLAB `.mat` files (top-level vectors or a structure, including the Kollmeyer datasets' `meas`), and converts it to seconds, amps with + = discharge, volts and °C.
  - **Columns** are found by name for the common tester exports (Arbin, Neware, Biologic, Digatron, Maccor), or named with `--time`, `--current`, `--voltage`, `--temperature` and `--ambient`.
  - **Units** are read from the column names (`mA`, `mV`, `ms`, `min`, `h`, `K`) and checked against the values. Time may be numbers, `h:mm:ss` durations, or dates and times.
  - **The current's sign** is worked out from the voltage. In a finely logged record, from the instant response to every jump in current; otherwise from how the voltage behaves when current starts and stops, and during long steady currents. It is flipped if needed, and the evidence is shown (`--flip` overrides it).
  - **The tester's charge counter** (`Ah`, `Capacity`, `(Q-Qo)`, or Arbin's charge and discharge capacities) is read too. Testers can pause logging during long steps, and the counter keeps counting: the charge that moved across a gap is counted, as an `unlogged` part. Without a counter, a gap across which the voltage moved is flagged.
  - **Checks:** missing rows, repeated times, time running backwards, gaps, a counter that disagrees with the logged current, a coarse time step, a voltage that isn't a single cell's, implausible temperatures, and, with `--capacity`, more charge moved than the cell holds.
  - **The parts of a test** are labelled: rests, pulses (60 s or less), constant-current steps, CC-CV charges, dynamic stretches such as drive cycles, and unlogged gaps. `--segments` lists them, `--plot` draws the test with the parts shaded, and `--json` prints the lot.
- **Checked on the Panasonic NCR18650PF dataset** (Kollmeyer, CC BY 4.0): of its 198 files, 191 hold data and 7 a single sample. The sign is found from the voltage in 189, and all 131 whose names say what they are come out the right way round. The other two are flagged as unclear.
- **Tested on real files in every CI run.** Six files from that dataset, copied unchanged (1.4 MB, credited), are checked against facts that don't depend on the reader: the pulse test's design (0.5 to 6C), the 2.5 V cut-off that ends three pulses early, and the tester's own amp-hour counter, which the reader's charge matches within 1%. That check found a real fault: the pulse test leaves out every discharge between pulse levels (logging pauses during them), so the charge read 1.34 Ah against the tester's 2.77 Ah, until the counter was used. Synthetic records with known answers still cover other formats and damaged files.
- **Docs:** [docs/TEST_DATA.md](docs/TEST_DATA.md). The roadmap lists v0.6.1–v0.6.3 (fitting), then a generic circuit model, fitting in the web app, and a 3D view.

## 0.5.7

Fixes from a full audit (every test, the command line, the API's edge cases, the docs' links and the web app's files), the eighth v0.5 mini update.

- **Fixed: a duty the cell cannot deliver no longer passes as a cool design.** A cell with a voltage model (M50, PF) stops at its voltage cut-off, so a current it cannot sustain is cut short, at the extreme to nothing. The M50 at 30C delivered no current, showed a 25 °C peak, and was reported feasible with no warning; at 20C it reached 176 °C. Now each design checks how much of the requested discharge the cell delivered during the event. Below 80% it fails with reason `short` and a warning giving the share. Normal duties deliver 87–100% (the shortfall is the taper near empty). This applies to module studies and the single-cell design study.
- **Fixed: warnings in results files carry their `WARNING:` prefix**, so the web app shows them as warnings, and a design with two warnings lists them separately.
- **Fixed: a first visit to the public site downloaded 56 MB, not 28.** Each extra worker downloaded SciPy's 14 MB package again, because the browser's own cache did not keep a file that large; CI now reports each worker's downloads, which showed it. The engine's files are now kept in the page's Cache Storage, shared by every worker and by later visits, so the extra workers download nothing. Measured in CI: 28.3 MB in all, and the first run starts sooner.
- **New: chart downloads on the public site.** The trade-off chart downloads as SVG or PNG, made in the page, with its title, axis label, legend and pick key drawn in. The server still gives its PNG.
- **New: `packtherm --version`.** Piping output into a command that stops reading (`| head`) no longer ends with an error.
- **Example results regenerated** in normal mode with 0.5.7. Every design's numbers are unchanged; the files now carry the chart labels and the cell model.
- **Docs:** the results format lists every fail reason, and says the `study` block re-runs as a study file.

## 0.5.6

The public site, the seventh v0.5 mini update: PackTherm runs in the visitor's browser, published free on GitHub Pages.

- **New: an in-browser engine.** The public site ([omlettehead22.github.io/PackTherm](https://omlettehead22.github.io/PackTherm/)) runs PackTherm itself in the page, with Pyodide (Python compiled to WebAssembly). It needs no server, so it costs nothing to host, has no queue or design limits, and nothing a visitor enters leaves their computer.
  - Designs run in parallel Web Workers: one per core, leaving one for the page, at most four.
  - Measured in CI (headless Chromium, 4 cores): the engine is ready about 6 s into a first visit, after a 28 MB download; the hot road-trip example (39 designs, fast mode) took 41–101 s on 3 workers across CI runs (shared machines vary).
  - **Same results as `packtherm run`**: CI runs a study in the browser and compares the results file with a native run. All text and verdicts match; numbers agree to 1e-11 (the browser's NumPy is a different build).
- **New: `packtherm.browser`**, the Python side of the engine: a study in steps (check, evaluate each design, assemble the results with any worst-case re-checks), with values crossing between workers as exact JSON text. A test drives it as the workers do and gets `packtherm run`'s results exactly. `run_module_study` and the engine share the final step (`module_study_result`).
- **Sharing without a server:** a link carries the study and fills in the form for whoever opens it; a downloaded results file opens in the app. Results JSON and the designs CSV download from the page.
- **Release wheels:** a version tag builds the wheel with the web app inside and attaches it to a GitHub release, so `pip install` of its URL gives `packtherm serve` with the app and needs no Node.
- **Fixed: a results file's `study` block is a valid study again.** It lists every duty key, with null or the default for those the duty doesn't use, and validation rejected them, so the results screen's "Study file (YAML)" (new in 0.5.5) gave a file `packtherm run` refused. Keys left at their defaults are now accepted; a test checks every example study validates to itself.
- PackTherm no longer imports process pools until it uses them (Pyodide has no processes).
- CI gains a `browser-engine` job; a Pages workflow publishes the site from `main` after CI passes.

## 0.5.5

The web app, the sixth v0.5 mini update: set up a study in the browser, watch it run, explore the results.

- **New: a web app**, served by `packtherm serve` at `/` and included in the Docker image. Built with React and TypeScript (Vite), in `web/`; Node is needed only to build it.
  - **Set up:** start from the README's example studies or a blank form. Choose a library cell or enter your own (NMC, NCA, LFP), with the server checking it as you type: what PackTherm derives from it, warnings, and errors by field. The duty's own fields follow its type, including an editor for custom segments. Limits, the designs to compare, and advanced options (collapsed) complete the form.
  - **Fast mode by default**, with normal mode one click away. The app shows how many designs the study will run and stops a study over the public limits before it is sent, with the reason.
  - **Running:** progress through the designs and the worst-case re-check, time remaining, queue position, and cancel. The page can be closed: the link keeps working.
  - **Results:** a card for each pick (one card where a design is two picks), the interactive trade-off chart (hover or arrow keys for a design's numbers), a sortable table of every design with why each failed, the notes, and labels for fast mode and user-defined cells.
  - **Downloads:** results JSON, designs CSV, the PNG chart, and the study as a YAML file to re-run with `packtherm run`. A link to the results works for 24 hours.
  - Light and dark themes (following the system, with a switch), keyboard use, and phone widths.
- **The form is built from the study format** (`packtherm.study.schema()`), so it cannot drift from what the API accepts. Tests fail if the shared files are out of date or a key has no label.
- **New: `POST /studies/check`** validates a study without queuing it: how many designs it would run, and any limits it is over. `POST /studies` uses the same checks.
- **Results files carry chart labels** (`labels`: axis titles and cooling-kind names), so the app's chart matches the PNG. The format version is unchanged; older files work without them.
- **New setting `PACKTHERM_WEB_DIR`**, to serve a web app built elsewhere. Without a built app, `/` explains how to build it.
- **CI** gains a web job (type-check, 26 tests, build), and the Docker job checks that the image serves the app.

## 0.5.4

LFP cells, the fifth v0.5 mini update: user-defined cylindrical cells can now be LFP/graphite.

- **New: `chemistry: LFP`.**
  - Thermal properties measured on whole cylindrical LFP cells: heat capacity 1100 J/kg·K (mean of a 2022 meta-analysis' cylindrical LFP entries, leaving out two at full charge), radial conductivity 0.35 W/m·K (median; range 0.15–0.51), axial 31 W/m·K (Drake 2014).
  - LFP's radial conduction is about a third of NMC's measured the same way. PackTherm's calculated NMC value (1.23) is close to the measured NMC median (about 1.1), so the difference is the chemistry, not the method.
  - Sources are in `cells.py` and `docs/STUDY_FILES.md`.
- **New: LFP entropic heat** (`cells.lfp_graphite_dUdT`). It comes from the graphite electrode, which dominates an LFP/graphite cell's entropy change: the published O'Regan 2022 graphite fit, over an A123 26650 LFP cell's graphite range (PyBaMM `Prada2013`).
  - It runs from −0.38 to +0.06 mV/K, inside the −0.42 to +0.17 mV/K reported, and absorbs heat on discharge from about 30 % charge, as measured. Tests check both.
  - It understates the measured mid-charge peak: slightly more heat than real in mid-charge discharge (the safe side), slightly less in mid-charge charge.
- **Checked:** PyBaMM's own O'Regan 2022 graphite and NMC entropic functions match PackTherm's exactly (PyBaMM zeroes the same staging term), so the existing NMC entropic heat is confirmed.
- **Chemistry-specific plausibility checks.**
  - Nominal voltage errors outside 2.9–3.45 V for LFP and 3.3–4.2 V for NMC/NCA (was 2.5–4.2). The error suggests the likely mix-up: a 3.2 V cell labelled NMC, or a 3.6 V cell labelled LFP.
  - LFP energy density is capped at 600 Wh/L, and LFP has its own usual density and voltage bands.
- **New example:** `docs/examples/user_cell_lfp_26650.yaml`, an LFP power cell (Lithium Werks / A123 ANR26650M1-B) from its current datasheet; it passes with no warnings.
- **New guidance: DC resistance, not AC impedance.** Many datasheets give only the 1 kHz AC impedance, which is lower than the DC resistance PackTherm needs (A123: 8 mΩ AC against 10 mΩ DC). The docs and the example say so.
- **Physics check** (normal mode, same cell labelled LFP and NMC, entropic heat off, 4C):
  - Side ribbon and air: LFP's in-cell spread is 2–2.8× NMC's (3.2 against 1.6 K; 2.0 against 0.7 K).
  - Bottom plate: LFP comes out lower (1.3 against 1.8 K), since a plate draws heat along the axis, where LFP conducts better, and LFP's higher heat capacity damps its peaks.
- API tests use `httpx2` (the HTTP client the test client now expects), which clears a deprecation warning.

## 0.5.3

The HTTP API, the fourth v0.5 mini update: run studies over HTTP, for programs and for the web app to come.

- **New: `packtherm.api`** (FastAPI). Install with `pip install "packtherm[api]"`, start with `packtherm serve` or the new Docker image.
  - `POST /studies` queues a study (the study-file format, as JSON) and returns its id.
  - `GET /studies/{id}` gives state, progress (designs done out of total, then the worst-case re-check), time remaining and queue position.
  - `GET /studies/{id}/results`, `/designs.csv` and `/chart.png` fetch the outputs. `DELETE` cancels a study or deletes its results.
  - Also `GET /cells`, `POST /cells/check`, `GET /schema`, `/template`, `/limits` and `/health`, with interactive docs at `/docs`.
  - Details in `docs/API.md`.
- **Same results:** a study through the API gives exactly the results `packtherm run` writes for it (test).
- **Jobs.**
  - Each study runs in its own process, so a time limit or a cancel stops it cleanly and a crash can't affect another.
  - There's no database: each job is a folder, deleted 24 hours after it finishes.
  - A restart fails unfinished studies and keeps finished ones.
- **Limits** for a public server, all settable by environment variables: designs per study (120 fast, 40 normal), simulated time (24 h), duty segments, run time (15 min), 10 studies per visitor per hour, request size (256 kB), 2 running and 20 queued. **API keys** (`PACKTHERM_API_KEYS`, `X-API-Key` header) skip the per-study limits, the time limit and the rate limit.
- **New: `GET /schema`**, the study format as data: types, defaults, choices and bounds, taken from the same rules that validate studies. The web app will build its forms from it. (`packtherm.study.schema()`; the validation rules now carry their bounds.)
- **New: progress reporting.** `run_module_study(progress=...)` and `StudySpec.run(progress=...)`.
- **New: example studies re-run in CI** (`tests/test_examples_rerun.py`). The three examples run in fast mode and must match their committed results: the same verdicts and picks, peaks and spreads within 0.3 K, recovery within 3 min, energy within 2 %. A model change that moves a result now fails CI until the examples are regenerated. About 1½ minutes.
- **CI:** a new job builds the Docker image, starts it and runs a study through the API.
- `packtherm serve`; `Dockerfile` (non-root, health check); `api` extra (FastAPI, Uvicorn).

## 0.5.2

User-defined cells, the third v0.5 mini update: describe your own cylindrical cell from its datasheet and run every study on it.

- **New: user-defined cells** (`packtherm.user_cells`).
  - A definition gives name, format (18650, 21700, 26650, 4680) or diameter and height, chemistry (NMC or NCA), capacity, nominal voltage, mass and DC resistance. Optional: datasheet maximum resistance (for the worst case), current and temperature limits, and overrides for heat capacity, conductivities and the cold resistance rise.
  - It can be written inline in a study (`cell:` as a mapping) or as its own file. A cell file works wherever a cell name does: `packtherm design my_cell.yaml`, `packtherm module my_cell.yaml`, `cell: my_cell.yaml` in a study (relative to the study; inlined so the results carry the full cell). In Python: `Cell.from_datasheet(...)` or `load_cell(path)`.
  - `packtherm cells my_cell.yaml` checks a file and shows the cell as PackTherm understands it: density, energy density, cold resistance rise, thermal properties and limits.
- **Model:** the lumped resistance model of the library MJ1, with no voltage model (no cut-off, no constant-voltage taper). NMC uses the NMC/graphite jelly-roll properties and entropic heat behind the LG M50. NCA uses the same jelly-roll properties and no entropic heat, as for the validated Panasonic NCA cell. Results are labelled "user-defined, lumped DCIR" in the cells table, the results JSON (`summary.cell_model`) and a study note.
- **Unit-slip checks.** Values no real cylindrical Li-ion cell has are errors, each naming the likely slip: mass in kg, resistance in ohms, capacity in mAh, sizes, voltage, temperature limits. Unusual values are warnings, written into the results notes.
- **Proof:** `docs/examples/user_cell_mj1.yaml`, the LG MJ1 from its datasheet values, gives byte-identical results to the library MJ1. A test checks every value the model uses and a design's full result. Conversions shift the decimal point (`65.1 mm` gives exactly `65.1e-3 m`) so this holds exactly.
- **New note:** a duty that charges a cell with no datasheet charge limit gets a study note saying the charge rate is unchecked. The road trip's rapid charge falls back to 1C without a limit, which was easy to miss.
- `Cell.model_label` and `Cell.user_defined`; the `packtherm cells` model column now comes from the cell.
- Docs: README "your own cell" section; `docs/STUDY_FILES.md` documents every cell key (enforced by a test); BACKLOG.

## 0.5.1

Study files, the second v0.5 mini update: one document describes a whole module study, so the command line, Python and (next) the API and web app run the same thing.

- **New: study files** (`packtherm.study`), format 1, in YAML or JSON.
  - A document holds the cell, normal or fast mode, ambient, duty (constant, wltc, roadtrip or segments), requirements, design space and options. Every key except `packtherm_study`, `cell` and `duty.type` is optional; defaults are those of `packtherm design`.
  - `packtherm run study.yaml [--out-dir]` writes `<stem>_results.json`, the designs CSV and the trade-off chart.
  - `packtherm template [--out]` prints a commented file with every default.
  - Python: `load_study(path)`, `StudySpec.build()` (the `ModuleStudy`), `StudySpec.run()`, `StudyRun.to_json()` and `.write()`.
- **Validation before anything runs.** Unknown keys, wrong types, out-of-range values, unknown cells or fillers, and duty keys a duty type doesn't use are all reported together, each naming its field (for example `design_space.coolant_flows_g_s[1]: must be > 0, got -0.05`). Bad YAML or JSON and missing files give a one-line CLI error.
- **New: results JSON** (format 1). It holds:
  - the study as run (with defaults), PackTherm version, time and run time;
  - a summary (designs, feasible, on the front, temperature limit), the picks and notes;
  - the main assumptions (resolution, reference flows and pressure drops, efficiencies, chiller, wall, resistance margin, pack parts);
  - every design.

  NaN and infinities are written as null, so the file is strict JSON. It will be the API's response format.
- **New: segments duties** in study files: `steps: [[duration_s, c_rate], ...]` (negative C-rate charges), for a custom duty without a CSV.
- **Changed:** `packtherm design --level module` builds a study document from its flags and runs it. The CLI and study files can't diverge, and it now also writes the results JSON. Output files are otherwise unchanged, and so are the results: the road-trip study through a study file reproduces the v0.5.0 CSV exactly.
- **New: README numbers checked in CI** (`tests/test_docs.py`): the current version against the roadmap and CHANGELOG, the road-trip picks and claims, the WLTC claims, the module comparison table and the validation figures, all against the committed example results. A model change that moves a quoted number now fails CI until the README is updated.
- Example study files for the three example studies (`docs/examples/*.yaml`), with their results JSON. Tests check that each file is exactly what its `packtherm design` command runs.
- README: study-file quick start; fast mode under "What the model covers"; study time corrected to 2–3½ minutes.
- New dependency: PyYAML (≥ 6.0).
- `packtherm.cli.parser()` returns the argument parser.
- `docs/STUDY_FILES.md`: every key of the study and results formats; a test checks that every key the format accepts is documented there. A test also checks the README's M50 heat claims against `validation/m50_vs_dfn.csv`.

## 0.5.0

Fast and normal modes, the first v0.5 mini update.

- **New: fast mode.** `packtherm design ... --fast`, `packtherm module ... --fast`, `ModuleStudy(mode="fast")` and `compare_modules(mode="fast")`.
  - Settings: 5 s thermal step, 0.3 mm radial spacing, 12 plate layers, 8 ribbon slices.
  - Speed: 5.0–5.5× quicker on the three example studies (road trip 196 s → 38 s on two cores).
  - Accuracy over all 117 designs: hottest cell within 0.12 K, in-cell spread within 0.19 K, recovery within 2 min, energy within 0.6 %. No design changes verdict and the picks are the same.
  - Details in `docs/FAST_MODE.md`. Normal mode stays the default.
- **New: electrical substeps.** `ElectroThermalLoad(max_substep=...)` runs the cell model in steps of at most that length inside a longer thermal step, and logs one averaged entry per thermal step. A drive cycle's second-by-second current is followed whatever the thermal step. It takes a single step when the current is constant across the step. The log gains `I_abs_A` (mean absolute current), and studies now use it for energy throughput, so drive and regen within one step don't cancel.
- **Changed: exact region volumes in module simulations.** A uniform radial mesh puts each node wholly in the cell or the filler, so the filler's volume (and heat capacity and latent heat) was only right to half a node. Each region now gets its exact volume (`Geometry.exact_volumes`; the module model's default). Effect in normal mode: peaks move by at most 0.09 K (sealed RT42 at 1.5C), with no verdict changes. The thesis model and its parity tests are unchanged.
- **Faster electrical model:** scalar OCV interpolation without `np.interp` (identical results), which helps both modes.
- `Resolution` and `RESOLUTIONS` (in `packtherm.module`) hold the settings for each mode.
- Examples regenerated in normal mode; README quick start, roadmap and BACKLOG updated.

## 0.4.13

A physics and minor-bug audit: every model file read against its physics, numerical convergence checked, and every CLI option tried with bad input.

- **Changed: coolant flow laws.** The module's coolant channels are laminar (Reynolds number about 3–550 for any plausible number of cells per channel; ribbon ports under 2 mm, plate channels 4 mm high). Up to v0.4.12 they used turbulent laws (h ∝ flow^0.8, Δp ∝ flow²).
  - h now depends only weakly on flow. Ribbon ports are fully developed within a few cells, so their h doesn't depend on flow. Plate channels are still developing (Lévêque): h ∝ flow^1/3. The exponent is set by `Coolant.h_flow_exponent`; the default comes from the cooling layout.
  - Pressure drop across the module channels ∝ flow (Hagen–Poiseuille); the rest of the loop (hoses, Re ≈ 4,000) stays ∝ flow².
  - Results at the 0.05 g/s reference flow are unchanged.
- **Changed: air flow laws.** The air crosses the array of cans, so it is cross-flow over a bank of cylinders (Re ≈ 1,200–5,000 on the can diameter). h ∝ v^0.6 (Žukauskas, staggered banks) and Δp ∝ v^1.8, with v ∝ flow / gap. This replaces h ∝ flow^0.8 / gap and Δp ∝ flow² / gap³ (v0.4.12). Results at 0.3 g/s and a 2 mm gap are unchanged.
- **Fixed: in-cell spread of plate designs was about 0.4 K low.** The coolest point was taken at the centre of the bottom layer, half a layer above the cooled face, so the spread depended on the grid: 5.35 / 5.75 / 5.95 K at 8 / 16 / 32 layers for the M50 at 1.5C. It is now taken on the roll's base face (and on the cooled can face for ribbons) and gives 6.14 K at every grid. The 2D model now matches the exact solution within 1 % (test tightened from 3 %).
- **Fixed: datasheet temperature warnings** compared the whole run's peak with the charging limit. A hot discharge followed by a cooler charge was reported as a charging breach. Each limit is now judged on the peak while that kind of current flows. The design studies' own limits were not affected.
- **Fixed: datasheet current limits.**
  - The Panasonic NCR18650PF's 10 A discharge and 1,375 mA charge limits were written as C-rates against the 2.9 Ah rating, but the model converts with this cell's measured 2.995 Ah, so they allowed 10.3 A and 1.50 A. They are now exact currents.
  - The LG MJ1 had no charge limits; it now has the product specification's 3.4 A and 45 °C.
- **Fixed: CLI input.**
  - Every numeric option is checked when parsed (flows, C-rates, cycles and margins > 0; SOC 0–1; ribbon contact (0, 1]). For example, `--c-rate 0` crashed and `--cycles 0` or `--r-margin -2` ran a full study.
  - Unknown cells, fillers and topologies, and invalid combinations, give a one-line error instead of a traceback.
- **Fixed, smaller:**
  - `compare_modules` measured the coolant rise from its first-step temperature rather than the inlet. That understated it whenever the coolant warmed in the first step, as chilled coolant does (4.4 K reported against 8.4 K for a 15 °C inlet at 1C).
  - "1 module designs" now reads "1 module design".
  - The PF road-trip name showed "0.459098C".
  - The forced-air error message used API wording.
  - The Coolant docstring said 13 L/min for a 4,400-cell pack; the example pack is 3,360 cells at 9.5 L/min.
  - The module advisor's docstring still described scoring on the outlet cell with an axial estimate.
  - `compare_modules` was missing from `packtherm.module.__all__`.
- **Checked, no change:**
  - Energy balance closes to 1e-11 in every layout.
  - A 2 s step is within 0.07 K of 0.5 s.
  - Ribbon angle grid converged (12 vs 24 slices: 0.01 K).
  - RT42 data-sheet values; M50 stoichiometry windows (the parameter set's initial state, a 4.2 V full charge; PyBaMM's own calculation assumes 4.4 V); chiller COP law; road-load power at 130 km/h (0.45C).
- **Effect on the examples.** M50 road trip at 35 °C: same three picks (air 39.5 °C, plate 40.4 °C, ribbon 39.2 °C); 23 of 39 designs feasible (was 24). A chilled plate at 0.05 g/s now fails on in-cell spread (5.3 K), as does a 0.05 g/s plate with RT42 at 1.5C (5.1 K).
- Docs: the README roadmap lists every version from v0.1. The README module table shows the corrected spreads (plate 6.1 K) and the flow finding (tripling the flow buys 0.8–1.0 K for 20× the pump power). BACKLOG is updated.

## 0.4.12

An audit of every documented command, message and claim, plus the documentation rebuilt around the module tool.

- **Fixed: crash on gaps below the ribbon minimum.** `packtherm design M50 ... --gaps 1.5 2 3` (the README example) failed with "Index contains duplicate entries": every gap under 3.5 mm widens to 3.5 mm for a ribbon, so the same design appeared several times. `ModuleStudy.designs()` now keeps one of each.
- **Fixed: air cooling did not depend on the gap.** Forced air now scales with the gap at fixed mass flow: h ∝ 2 mm / gap and pressure drop ∝ (2 mm / gap)³ (laminar channel, fixed Nusselt number; `AirFlow.gap_ref_mm`). A module sets the gap on its air flow. Results at the 2 mm default are unchanged.
- **Fixed: messages.**
  - A study with feasible designs that all fail the worst-case re-check said there was no feasible design; it now says "No robust design", lists each with its nominal and worst-case peak, and suggests what to change.
  - The chilled pull-down note appeared whenever a chilled bottom plate was in the sweep; it now appears only when one fails on uneven cooling.
  - `packtherm module --compare` printed the gap-widened note once per ribbon design, and its header showed the requested gap; the header now shows the gaps actually used, and the output has a `gap_mm` column.
- **Fixed: trade-off chart labels.** Pick labels could overlap each other and the legend when picks sat close together, and a long footnote ran off the edge. Picks are now numbered badges with a key under the plot, the legend sits below the axes, and the footnote wraps.
- **CLI:**
  - `packtherm design`: `--no-edge-cells` and `--wall-u`; progress line says which cells are simulated; clearer help for `--cell-to-cell-max` and `--cells-in-pack`.
  - `packtherm module --edge` runs the edge cells.
  - `packtherm cells` shows each cell's model (measured circuit, derived circuit or lumped DCIR); `R0_mOhm` renamed `DCIR_25C_mOhm`, with a note on what it is used for; capacity rounded.
- **Package:** the top-level docstring, `module.py` docstring and `pyproject.toml` description describe the module tool; project URLs added; `LG_M50_LUMPED`, `with_R0`, `PackHardware`, `hardware_mass_per_cell`, `Chiller`, `PlateGeometry`, `RibbonGeometry`, `Wall`, `compare_modules`, `ModuleDesign`, `ModuleStudy`, `run_module_study`, `DutyCycle` and `Requirements` exported.
- **Docs:**
  - README rebuilt around the module tool: design result first, then the 2D fields, then validation. Thesis-era results, figures and the version table moved to `docs/HISTORY.md` (`docs/history/`).
  - New figures: model picture with edge cells and the 2D slices; 2D temperature fields (`make_fields.py`); cold-weather validation before and after v0.4.10 (`make_validation_compare.py`); M50 circuit against the physics model (`validation/check_m50_ecm.py`, `make_m50_check.py`).
  - VALIDATION.md: 48 blind tests plus one calibration test (was "49 blind"); thermal median 0.60 K; new LG M50 section.
  - BACKLOG.md restructured into open items and a resolved log; stale items removed (pump efficiency, uniform ribbon contact, speed, licence).
  - Example studies regenerated.
- **Effect:** same picks; no result at the default 2 mm gap changes.

## 0.4.11
- **LG M50 equivalent circuit** (`cells.LG_M50_ECM`, now on `LG_M50`): derived, not measured. PyBaMM's DFN with the ORegan2022 parameter set (measured on the LG M50T, with temperature dependence) was run through synthetic HPPC tests at 25, 10, 0 and −10 °C, and the PF cell's circuit fitted to them (`validation/derive_m50_ecm.py`). OCV table `data/lgm50_oregan2022_ocv.csv`.
  - Pulse overpotential within 3.6–4.7 % (median) at every temperature; replay within 21–23 mV above 10 % SOC.
  - Irreversible heat within 0.94–1.13× of the DFN on 0.5–1.4C discharges and a pulsed profile at 0–25 °C; the lumped model it replaces was 0.92–1.42× (over-predicting pulsed loads by 24–42 %).
  - The M50 now stops at its voltage cut-off. The knee comes late in the cold (up to 0.75 Ah after the DFN at 0 °C 1.4C); the lumped model had no cut-off.
  - `LG_M50_LUMPED` (CLI key `M50-LUMPED`) keeps the previous model.
- **Fixed:** the worst-case resistance re-check only scaled the lumped R0, so for equivalent-circuit cells (the PF, now the M50) it did nothing. `cells.with_R0` now scales R0, the slow branch and the charge-transfer term together.
- **Effect:** same picks; M50 road-trip peaks 0.5–0.9 K lower.

## 0.4.10
- **Cold-weather cell model** (Panasonic NCR18650PF): two temperature laws identified from the 0.9 A discharge-and-rest steps between the HPPC pulse sets at 25, 10, 0 and −10 °C (identification data, not in the validation set; `identify_panasonic.cold_laws`):
  - the low-SOC rise grows in the cold (`ECM.Ea_soc`, 20.7 kJ/mol), so the voltage knee arrives earlier: the cold capacity loss;
  - the slow branch follows its own Arrhenius law (`ECM.Ea_Rd`, 26.8 kJ/mol) instead of the charge-transfer kinetics (45 kJ/mol), which made it about twice too large at 0 to −10 °C.
  - R_d and τ_d re-calibrated on the same single test with these laws (28.4 mΩ, 405 s).
- **Blind validation (48 tests), predictive mode:** within 1 K 79 % → 88 %; −20 °C median 1.28 → 0.73 K; cold voltage error 177/84/40 → 70/53/34 mV at −20/−10/0 °C; overall median 0.63 → 0.65 K. In the cold the model now under-predicts heat by 7–10 % (worst −3.5 K) where it used to over-predict (worst +3.4 K). Thermal mode unchanged.
- **Not changed:** NCA entropic heat. Published NCA/graphite profiles disagree on the sign over the SOC range that matters, so no curve is applied (see docs/VALIDATION.md).
- The four combinations of the two laws were compared on the blind tests before choosing; only the M50/MJ1-independent PF electrical model changes.

## 0.4.9
- **Side ribbon on a strip of the can** (`model2d.simulate_rtheta`, `model2d.Strip`): ribbons are now solved on a radius × angle grid (12 slices over half the circumference, by symmetry). The ribbon cools the can over its contact share; heat reaches it round the circumference along the spiral winding (in-plane conductivity, as along the height) and through the steel can (0.25 mm, 50 W/m·K, assumption). `simulate_module(..., n_theta=0)` keeps the radial model with the contact spread evenly.
- The 2D bottom-plate and ribbon grids share one solver core (`model2d._run`), which reports heat and sink flows per whole cell when the grid covers a symmetric part.
- **Checked:** a full wrap matches the radial model within 0.02 K; 12 and 24 slices agree within 0.05 K; quasi-steady heat into the coolant matches generation; energy balance < 1e-6 %.
- **Effect:** ribbon peaks rise 0.1–1.0 K and the in-cell spread 0.5–1.6 K (the far side of the can runs warm). All ribbon designs that passed still pass. At 1.5C the lowest-energy pick moves to the 0.05 g/s ribbon (the 0.02 g/s RT42 design no longer survives worst-case resistance). Road-trip study: about 3 minutes.

## 0.4.8
- **2D bottom-plate model** (`packtherm.model2d`): bottom plates are now solved on an axisymmetric radius × height grid (16 layers by default) with the winding's axial conductivity, the roll-end resistance, interface and coolant film at the base, an adiabatic top and, for edge cells, the module wall. Same enthalpy–Newton scheme as the radial model; the sparse factorisation is reused until a PCM node changes phase band, which makes it about 15× faster than refactorising every iteration. `simulate_module(..., nz=0)` keeps the v0.4.7 radial model with its quasi-steady axial estimate.
- **Checked** against the exact steady solution for a base-cooled cell (top and top-to-base spread within 1 % and 3 % at 8 and 16 layers), with PCM filler and with the edge wall; energy balance closes to 1e-6 %.
- **Effect:** at 1.5C the bottom-plate peaks fall 0.1–0.45 K and the in-cell spread 0.15–0.7 K (the estimate was conservative, as intended). New finding: a chiller pulling a hot-soaked pack down through its base opens top-to-bottom gradients of up to 6 K while it does so, so three chilled bottom-plate designs now fail the 5 K in-cell limit on the 35 °C road trip. Studies with bottom plates take about twice as long.

## 0.4.7
- **Coolant thermal mass:** the coolant held in each cell's share of the channel (`module.coolant_holdup_kg`, from the v0.4.3 plate and ribbon geometry, about 1 g per M50 cell) stores heat. Energy balance M·cp·dTc/dt = (ṁ·cp/frac)(T_in − Tc) + ΣG(T − Tc), solved implicitly each step, so the outlet coolant lags heat input by about M/ṁ (about 20 s at the reference flow). `simulate_module(..., coolant_mass=False)` restores the steady balance. The hardware mass model now uses the same holdup function.
- **Effect:** peaks on the long M50 duties move by under 0.1 K and recovery by about a minute; the term matters for short pulses and start-up.

## 0.4.6
- **Edge cells** (`simulate_module(..., edge=True)`, `module.Wall`): a cell on the module wall exchanges heat with ambient through a third of its share (it has 4 neighbours instead of 6), at U = 5 W/m²K (assumption). `Wall(fraction=0.5)` for corner cells.
- **Advisor** (`ModuleStudy.edge_cells`, on by default): edge cells at both ends of the channel are simulated; feasibility uses the hottest of interior and edge cells, and the cell-to-cell spread is hottest minus coolest. New columns `T_peak_interior_C`, `T_peak_edge_outlet_C`, `T_peak_edge_inlet_C`, `hottest_cell`.
- **Effect (M50, 35 °C road trip):** cooled modules' edge cells run 0.1–0.8 K cooler than interior cells; a sealed module's edge cells run 8 K cooler; in chilled designs the edge cells are the hottest, by hundredths of a degree. Same picks. Studies take about 60 % longer (two more cells per design).

## 0.4.5
- **Whole-loop pump power.** `Coolant.dp_loop_ref_Pa` (30 kPa) adds the rest of the loop (hoses, manifolds, chiller, radiator) to the module channels (20 kPa); 50 kPa in total matches the 0.5–0.6 bar small electric coolant pumps are rated for at 20–25 L/min. Pump efficiency 0.5 → 0.3, from the same datasheets (Pierburg CWA50, Rheinmetall CWA 50). Pump power per cell 1.9 → 7.9 mW (about 26 W for a 60 kWh M50 pack).
- **Radiator fan energy** (`ModuleResult.radiator_fan_energy_Wh`): 3 % of the heat the coolant carries to the radiator, whenever the chiller is not running (assumption).
- **Effect:** liquid cooling costs about 0.05 % of the energy moved on the 35 °C road trip (was about 0.001 %), still about 5× less than the lightest air design. The bottom plate and the ribbon now tie on energy, so the lowest-energy pick moves to the bottom plate; the ribbon stays the balanced pick.

## 0.4.4
- **Chiller accounting** (`packtherm.module.Chiller`):
  - COP falls with ambient: a share (0.42) of the Carnot COP between an evaporator 5 K below the set-point and a condenser 15 K above ambient. About 3.0 at 35 °C with a 15 °C set-point (the old fixed value), 2.4 at 45 °C, 4.0 at 25 °C. `--cop` still fixes it.
  - Heat leaking into a chilled pack from a hot day is charged to the chiller: cell heat capacity / 9 h pack time constant × (ambient − set-point).
  - The chiller runs during the event, then the loop hands back to the radiator (`Coolant.chiller_until_s`, `--chiller-runs event|always`). Before, the chiller held the set-point forever in the simulation and its energy was cut off at an immediate "ready" time.
- **Effect:** chilled designs cost 1.2–2.1 % of the energy moved on the 35 °C road trip (was 1.1–2.0 %). Same picks.

## 0.4.3
- **Cooling hardware mass from geometry** (`packtherm.hardware`), replacing the flat kg per kWh in the module advisor:
  - cold plate: base and channel sheets over the cell's footprint, coolant in the channels, gap filler under the cell (`PlateGeometry`);
  - side ribbon: the cell's share of an extruded multi-port tube (walls and ribs), coolant inside, bond to the can (`RibbonGeometry`);
  - pack-level parts per cell: liquid loop, air system, chiller (`PackHardware`, with `--pack-kwh`, `--liquid-loop-kg`, `--air-system-kg`, `--chiller-kg`);
  - defaults sourced from supplier data (AMAG, Boyd, XD Thermal, Dow, Bostik); the rest labelled as assumptions;
  - mass breakdown columns in the design CSV (`mass_hw_aluminium_g`, `_coolant_g`, `_interface_g`, `_pack_share_g`).
- **Changed:** liquid hardware drops from 1.0 to about 0.3 kg/kWh and air from 0.5 to 0.07. M50 road trip at 35 °C: forced air +1.8 % mass (was +13 %), side ribbon +7.2 % (was +27 %). Same picks.
- **Changed:** the side ribbon covers 75 % of the can height, and its contact conductance is scaled to match (it assumed full height).
- **Changed:** the ribbon's minimum gap is the tube plus two bond lines (3.5 mm by default, was a flat 1.5 mm). The advisor and `packtherm module` widen the gap to fit, and the tube's volume is taken out of the filler.
- `Interface.rho` (gap-filler density). Heatmap rows carry the gap when it varies, so filler columns stay aligned. Pick labels sit closer to their point.

## 0.4.2
- **Renamed to PackTherm.** GitHub repo `EV_BTMS` → `PackTherm` (old links redirect), Python package `btms` → `packtherm` (`import packtherm`), command `btms` → `packtherm`. Entries below keep the old names.
- **New model picture** (`docs/figures/model_overview.svg`, drawn by `make_model_diagram.py`): the module, one cell's share solved in 1D, and the design loop. Replaces the thesis cell–PCM–casing figure in the README.
- **Fixed:** v0.4.1 never reached `main` (PR #8 merged into the v0.4 branch after it had been merged); brought across in #9.
- **Fixed:** `matlab/main_simulation.m` called `plot_additional_results.m`, which was never committed. It now calls `generate_thesis_figures.m`, the routine that replaced it.
- **Fixed:** trade-off chart pick labels could cross the front line. Labels now sit below-left of each pick, where the front's staircase never runs.

## 0.4.1
- **Design advisor on the module model** (`btms.module_design`, now the default for `btms design`):
  - design variables: topology (sealed / forced air / bottom plate / side ribbon), flow per cell, chiller inlet, gap filler, gap;
  - scored on the coolant-outlet cell; the inlet cell gives the cell-to-cell spread, with an optional limit (`--cell-to-cell-max`, fail reason `spread`);
  - fan and pump energy from flow and pressure drop, chiller energy from the heat taken by sub-ambient coolant ÷ COP;
  - mass = filler + cooling hardware; gap volume reported as `volume_overhead_pct`;
  - the v0.3 single-cell advisor stays available as `btms design --level cell`.
- **Fixed:** the advisor used the thesis pump anchor (about 400 mW per cell for liquid), about 200× the pump power computed from flow and pressure drop (1.9 mW).
- **Fixed:** forced-air h was fixed while flow changed fan power and air rise. h now follows flow (h ∝ flow^0.8); `AirFlow.with_h()` finds the flow for a target h. `btms module --h` is replaced by `--air-flow`.
- **Fixed:** chiller energy was missing from the module model (`ModuleResult.chiller_energy_Wh`).
- **Fixed:** a side ribbon could be placed in a gap too small for it; it now needs at least 1.5 mm (`SideRibbon.min_gap_mm`).
- **Changed:** the bottom-plate axial estimate uses the smaller of generated heat and heat reaching the coolant, rather than generated heat alone. Still an upper bound; bottom-plate in-cell ΔT at 1.5C drops from 9.3 K to 6.4 K.
- Front, robustness and picks are factored into `design.select_front`, shared by both advisors. Trade-off chart: n/a cells for invalid combinations, adaptive log threshold, labels kept inside the axes.

## 0.4.0
- **Module-level model** (`btms.module`, `btms module`):
  - one cell in a packed hex or square array, as an equivalent annulus with an adiabatic outer edge;
  - gap filler: air, PCM or composite PCM;
  - cooling: forced air, bottom cold plate (axial conduction, roll-end resistance, thermal interface), side ribbon (contact fraction), or none;
  - coolant and air warm along the channel, solved in balance with the absorbed heat (stable at any contact-to-flow ratio); inlet and outlet cells are both reported;
  - flow sets h, the coolant rise and pump/fan power.
- **Solver:** distributed sinks with a state-dependent sink temperature (`model.Sink`). The heat taken by each sink and its temperature are returned.
- **Composite PCM grades** (`<grade>-EG`, Yu et al. 2023): k = 3.85 W/m·K, latent heat × 0.86.
- `Cell.k_axial`: in-plane conductivity of the winding (25 W/m·K for NMC811 layers).
- **`btms cell --pcm-grade`** to choose the PCM for single runs.
- Tests: analytic bottom-plate steady state (within 3 %), coolant heat balance, adiabatic interior cell, air-flow equivalence with the bare-cell model, stability at extreme contact-to-flow ratios.

## 0.3.2
- **Validation** (`btms.validation`, `validation/`, `docs/VALIDATION.md`) against 49 tests of the Panasonic NCR18650PF (Kollmeyer 2018, CC BY 4.0) at 25 to −20 °C. Thermal mode: 0.59 K median RMSE. Fully predictive: 0.62 K. Regression gates are in `tests/test_validation.py`.
- **Equivalent-circuit electrical model** (`btms.ecm`):
  - OCV table, ohmic R0, Butler–Volmer charge-transfer overpotential with Arrhenius I₀(T), a slow diffusion RC branch, and a low-SOC factor on discharge;
  - heat = I·(OCV − V);
  - discharge stops at V_min; charging switches to CV at V_max and ends at the current cut-off.
- **New cell** `PF` (Panasonic NCR18650PF), identified from the dataset's own C/20 and HPPC tests (`validation/identify_panasonic.py`).
- `MeasuredHeatLoad` for thermal-only validation from logged current and voltage.
- `SimulationResult.T_surface`: outer-surface temperature at every step.
- Cells without an ECM (M50, MJ1) keep the lumped I²R path unchanged.

## 0.3.1
- **Passenger-EV duties** (`btms.ev`): WLTC Class 3b trace (UN GTR 15), road-load vehicle model, pack sizing, a 3× WLTC duty, and a motorway-then-rapid-charge road trip.
- **Continuous cooling:** h sweeps with fan-law power (P ∝ h^3.75), anchored to the thesis levels. The thesis levels are still available via `thesis_cooling_options()` / `--thesis-levels`.
- **Chiller:** a coolant setpoint below ambient as a design option, with chiller energy = heat removed ÷ COP.
- **PCM library** (`btms.materials`): RT28HC, RT31, OM35, RT42, with grade as a design variable alongside thickness.
- **Robustness:** worst-case resistance = published max × (1 + 20 % margin). Front designs that fail are marked fragile and the front is rebuilt without them.
- **Fixed:** fan/pump energy now covers event + recovery (it previously covered the event only).
- **Fixed:** design studies report datasheet C-rate breaches, judged on a 30 s rolling mean.
- Solver 2.6× faster (direct LAPACK tridiagonal solve, precomputed enthalpy masks). Optional `store_every` cuts memory for long runs.
- Separate initial and sink temperatures in `simulate_cell`.
- New `docs/BACKLOG.md`: known limitations and the improvement plan.

## 0.3.0
- Design advisor (`btms.design`): sweeps cooling option × PCM thickness for one cell and duty cycle.
- Feasibility checks peak temperature, in-cell ΔT and recovery (ready for the next event), with a reason recorded for each failure.
- Costs are mass overhead (PCM + sleeve + cooling hardware, % of cell mass) and fan/pump energy (% of throughput).
- Pareto front plus three picks (lightest, lowest energy, balanced). Front designs are re-checked at worst-case cell resistance.
- Trade-off chart (`btms.report.plot_tradeoff`): scatter of mass vs energy, and a grid of peak temperatures with failure reasons.
- `btms design` CLI writes a CSV and PNG. Studies run in parallel.
- Duties stop drawing current at the end of the event, so the rest period is a true rest.
- matplotlib added as a dependency.

## 0.2.0
- Electro-thermal load: Q = I²R(SOC,T) − I·T·dU/dT, coulomb-counted SOC, SOC windows.
- Cell library: LG M50 (21700) and LG MJ1 (18650) with cited parameters; jelly-roll cp and k from O'Regan 2022 layer data.
- Current profiles: constant C-rate, piecewise segments (optionally repeating), CSV import.
- Datasheet limit warnings (`check_limits`).
- Solver: Newton on the enthalpy residual is now the default (`SolverSettings.scheme="enthalpy"`). It converges on every step, about 3× faster, with machine-precision energy balance. The thesis scheme is still available and parity-tested.
- CLI subcommands: `btms thesis`, `btms cells`, `btms cell`.
- `metrics.summarise_result` works for any run, not just thesis scenarios.

## 0.1.0
- Python port of the MATLAB thesis model with bit-for-bit parity tests, README and CI.
