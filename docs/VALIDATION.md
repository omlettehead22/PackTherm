# Validation against measured cell temperatures

**Bottom line:**
- **Thermal model:** with one calibrated parameter, it predicts the measured surface temperature of a commercial 18650 cell within **0.60 K median RMSE** over 48 blind tests (a 49th test is used for the calibration), from 25 °C down to −20 °C. That covers drive cycles, constant-current discharge and CC-CV charging.
- **Fully predictive model** (current in, voltage and temperature out): **0.65 K median RMSE** for temperature over the same 48 blind tests, with 88 % within 1 K and every ambient's median at or below 0.77 K. Voltage error is **17–34 mV** from 25 °C to 0 °C and 53–70 mV at −10 and −20 °C (v0.4.10; it was 84–177 mV).
- **LG M50** (the default design cell): no measured data is used. Its circuit is derived from a physics model, and its heat agrees with that model within −6 % to +13 % ([below](#lg-m50-checked-against-a-physics-model-not-measured)).
- **Cooling hardware (v0.12.0):** cooling through a can's base is matched to two measured cells within 4 %. The one air-cooled module that could be reproduced agrees roughly (corrected in v0.14.0). The one ribbon-cooled module with enough detail ran far hotter than the model, because its joint was about ten times worse than a full bond (v0.14.2; [below](#cooling-hardware-against-published-tests-v0120)).

## Data

- **Dataset:** P. Kollmeyer, *Panasonic 18650PF Li-ion Battery Data*, Mendeley Data v1 (2018), doi:10.17632/wykht8y7tg.1, **CC BY 4.0**. A new 2.9 Ah Panasonic NCR18650PF (NCA/graphite) was tested in a thermal chamber at 25, 10, 0, −10 and −20 °C, with a thermocouple on the case at mid-height.
- **Same cell as the thesis:** the NCR18650PF is the cell the original MSc thesis calibrated its 3C heat load against.
- **Processed subset:** 49 tests are stored in `validation/data/panasonic_18650pf/` (3.3 MB, attribution in its README), made by `validation/prepare_panasonic.py`:
  - all 41 single drive cycles (US06, HWFET, UDDS, LA92, NN, mixed cycles 1–4);
  - two 1C discharges;
  - one 1C CC-CV charge.

## Method

| Step | Uses | Gives |
|---|---|---|
| OCV | 25 °C C/20 discharge (+ its I·R) | `src/packtherm/data/ncr18650pf_ocv.csv` |
| Kinetics | every HPPC pulse at all 5 temperatures (`validation/identify_panasonic.py`) | R0, Butler–Volmer charge transfer I₀(T) with Eₐ = 45 kJ/mol, low-SOC factor. 10 s overpotential within a median 5–11 % at every temperature |
| Cold laws (v0.4.10) | the 0.9 A discharge-and-rest steps between HPPC pulse sets at 25, 10, 0, −10 °C (`cold_laws`; the −20 °C file is incomplete) | low-SOC rise Eₐ = 20.7 kJ/mol; slow branch Eₐ = 26.8 kJ/mol (re-running the script gives 20.6 and 27.1) |
| Thermal calibration | **one test**: 25 °C 1C discharge #1, temperature | chamber h = 38.7 W/m²K |
| Slow polarisation | the same test, voltage | R_d = 28.4 mΩ, τ_d = 405 s |
| **Validation** | the other **48 tests, blind** | below |

Two modes are reported for every test:
- **Thermal:** heat = I·(OCV − V_measured). Only the thermal model is under test.
- **Predictive:** only the current goes in. The equivalent-circuit model predicts voltage and heat; temperature feeds back into resistance every step. For the CC-CV charge, only the charge *request* (1C) goes in, so the model has to produce the CV taper itself.

Other details:
- Records that begin with a long soak (cooling down after a charge) are trimmed to start 60 s before the current.
- Starting SOC comes from the rested voltage.
- The ambient is taken from the chamber channel only where it agrees with the setpoint; the channel reads a constant 0.0 in the −10 °C files.

## Results

| Ambient | Tests | Thermal mode: median RMSE / worst peak error | Predictive: median RMSE / worst peak error | Predictive voltage RMSE (median, before end-of-discharge knee) |
|---|---|---|---|---|
| 25 °C | 12 | 0.53 K / 1.1 K | 0.45 K / 1.4 K | 17 mV |
| 10 °C | 9 | 0.67 K / 0.9 K | 0.60 K / 1.6 K | 22 mV |
| 0 °C | 9 | 0.56 K / 0.7 K | 0.77 K / 2.0 K | 34 mV |
| −10 °C | 9 | 0.59 K / 0.5 K | 0.70 K / 3.1 K | 53 mV |
| −20 °C | 9 | 0.72 K / 1.2 K | 0.73 K / 3.5 K | 70 mV |

![v0.4.10 against v0.4.9 by ambient](validation/cold_weather.png)

v0.4.10 compared with v0.4.9 (same 48 blind tests): predictive tests within 1 K 79 % → 88 %; −20 °C median 1.28 → 0.73 K; cold voltage error roughly halved. The worst cold peak errors changed sign: the model used to over-predict heat in the cold (+3.4 K worst, the safe side for design) and now under-predicts it slightly (−3.5 K worst, cold heat 7–10 % low on average).

The measured rises go up to 20 K in the cold. 96 % of thermal-mode tests and 88 % of predictive tests are within 1 K RMSE. Full per-test table: [`validation/summary.csv`](validation/summary.csv).

![US06 at every ambient](validation/traces.png)
![Errors for every test](validation/errors.png)
![CC-CV charge](validation/charge.png)

## What the validation does and doesn't show

- **Shown:**
  - The radial conduction and energy balance, and the jelly-roll heat capacity estimated from O'Regan 2022 layer data, reproduce a real cell's transient response across a 45 K range of ambient temperatures and 0–7C dynamic loads.
  - The electrical model reproduces voltage and self-heating from 25 °C down to 0 °C.
  - The CC-CV logic tracks the measured current taper.
- **Calibrated, not predicted:** h is a property of *this chamber*, not of the cell. In a design study h is the design variable, so calibrating it here is appropriate.
- **Known gaps:**
  - **Deep cold (v0.4.10):** the low-SOC rise now grows in the cold, so the voltage knee arrives earlier (the cold capacity loss), and the slow branch follows its own Arrhenius law. Both laws come from identification data, not the validation tests. In the cold the predictive model now under-predicts heat by 7–10 % on average (worst peak −3.5 K at −20 °C): a slow-branch law fitted at 0.3C is a little too gentle for drive-cycle currents. Following the charge-transfer kinetics instead over-predicts by a similar amount, so the true behaviour sits between the two.
  - **Cold capacity loss** is now modelled through that low-SOC rise; voltage error is still reported before the knee for comparability.
  - **Entropic heat** is still neglected for this NCA cell (no dU/dT data in the dataset). The charge is about 1.1–1.4 K under-predicted in both modes, consistent with missing reversible heat. Published NCA/graphite profiles disagree on the sign over the relevant SOC range (one study reports entropic heat strongly negative on charge, which would make the error worse), so no literature curve is applied; a potentiometric measurement on this cell would settle it.
  - **Single cell, thermocouple on the surface:** core temperature is not validated on this cell. The model's in-cell gradient is up to about 2.8 K at 2C (25 °C). Since v0.6.9 the core is checked on the LG M50 against a thermocouple inside the cell ([below](#lg-m50-measured-v069)).

## LG M50: measured (v0.6.9)

Data: Gulsoy, Kucuk, Barai and Marco (University of Warwick), "Dataset of internal temperature during lithium-ion battery ageing", Mendeley Data v2, doi:10.17632/bf6fksxpp2.2, CC BY 4.0. LG INR21700-M50 cells in a 25 °C chamber, three with a thermocouple in the core as well as on the surface. Three parts are used, all prepared into `validation/data/` (the raw MATLAB files are not stored here):

- **Pulses** (`prepare_m50_rpt.py`): each of six cells' first characterisation run, fresh: 2C (10 A) and C/2 pulses of 30 s at about 100, 80, 50 and 20 % charge.
- **1C discharges with the core measured** (`prepare_m50_core.py`): cycles 2 and 3 of the three instrumented cells and cycle 2 of a plain one, each with the 10 minutes before, the rest after and the first hour of the next charge.
- **Drive cycles** (`prepare_m50_drive.py`): three cells' 8 h from full, in 1 s steps (logged at up to 1 kHz).

**The resistance was half the cell's.** The derived circuit (below) drops 130–200 mV on a 2C pulse where the cells drop 270–400 mV; its open-circuit voltage is within about 10–50 mV. One scale on every loss term, fitted on the 2C pulses at 30 % charge and above (`fit_m50_scale.py`), is **2.04**, and the library M50 has carried it since v0.6.9 (the v0.6.8 circuit is `M50-DERIVED`):

| Pulses (six cells) | n | Derived circuit (v0.6.8) | Scaled ×2.04 (v0.6.9) |
|---|---|---|---|
| 2C, 30 % and above (fitted) | 18 | 167 mV RMS | 18 mV |
| 2C, about 20 % (check) | 6 | 147 mV | 55 mV |
| C/2, all levels (check) | 24 | 39 mV | 13 mV |

Near empty the scaled circuit drops too much: there the cells drop 1.7 times what the derived circuit does, not 2 times.

**Then the 1C discharges, never fitted on** (`check_m50_core.py`). The chamber's h is calibrated on one test's surface (VP010, cycle 2: 43.8 W/(m² K)); everything else is a check. "Measured heat" puts the heat from the measured voltage into the thermal model alone; "predicted" makes voltage and heat from the current:

| 1C discharge, 7 tests | Surface RMS | Core RMS | Core − surface at the end | Voltage RMS |
|---|---|---|---|---|
| Measured heat, library conductivity (1.2 W/(m K)) | 0.6–1.1 K | 0.6–1.2 K | 1.7–2.0 K (measured 2.3–3.5) | |
| Predicted, library M50 (v0.6.9) | 0.8–0.9 K | 0.7–1.4 K | 1.7–1.9 K | 18–40 mV |
| Predicted, derived circuit (v0.6.8) | 1.1–2.2 K | 2.2–3.2 K | 1.1–1.2 K | 114–146 mV |
| Measured heat, a tenth of the conductivity (0.12) | 0.4–1.0 K | 5.8–7.1 K | 14–16 K | |

![LG M50 against measured data](validation/m50_measured.png)

- **The heat was about 60 % of the real cell's** with the derived circuit: its surface rose 5.7–6.4 K where the cells rose 8–10.4 K. Scaled, the model rises 9.2–10.2 K.
- **The core runs 2–3.5 K above the surface** at the end of a 1C discharge; the model has 1.7–2 K with the library's radial conductivity. A tenth of it (0.12 W/(m K), which the 30T and HG2 fits allowed) gives 14–16 K and is ruled out: the effective value is nearer 0.6–1 W/(m K). That settles BACKLOG item 5 for these cells: the 30T and HG2's low fitted values stood in for something else (the fixture, or the case thermocouple's lag).
- **Not yet right:** the measured heat comes later in the discharge than the model's (the model's core is about 1 K warm in the first third and 1–2 K cool in the middle), and the cells cool more slowly afterwards than the model. Both point at heat the model doesn't have in the right place (entropic heat near empty, or the cell holder's heat capacity).
- **Drive cycles, never fitted on** (`check_m50_drive.py`, three cells, 8 h each of drive cycles up to 7.2 A with regen, CC-CV top-ups and rests, from full to about 16 % charge): **34–36 mV RMS** while current flows (the derived circuit: 44 mV). Most of what is left is the open-circuit curve, taken from the M50T's published table: at the end of long rests the circuit sits 15–35 mV below the cells. The file's temperatures carry no clock shared with its current, so these runs check the voltage only (the cells rise only a few kelvin).
- **25 °C only.** The scale is checked at 25 °C; the circuit's temperature dependence is still the physics model's. The plain cell (VP016) rises 8.5 K and two of the instrumented cells about 10 K at the same current: the thermocouple in the core changes the cell a little.

- **The lumped M50 (`M50-LUMPED`, the datasheet's 30 mΩ) made about half the heat** (v0.6.9): its surface rose 5.5–5.9 K on the 1C discharges against 8–10.4 K measured. Lumped models of the other library cells made 22–64 % of their circuits' heat on a steady discharge, so the lumped and derived variants are listed apart, for comparison only. **Since v0.6.11** the lumped model carries slow losses tuned on the PF, 30T and HG2 circuits (`validation/tune_lumped_slow.py`, never on the M50): the lumped M50 rises 8.0–8.4 K, surface RMS 0.8–1.1 K (was 1.0–2.1), core 0.9–1.7 K (was 2.0–3.0). It is still low on the hottest three cells (10.1–10.4 K) and right on the others (8.0–8.5 K).

Results: [`validation/m50_pulse_scale.json`](../validation/m50_pulse_scale.json), [`validation/m50_core_check.json`](../validation/m50_core_check.json), [`validation/m50_drive_check.json`](../validation/m50_drive_check.json).

## LG M50: checked against a physics model, not measured

*Before v0.6.9. The measured pulses above showed this circuit's resistance at half the real cell's; the library M50 now carries it scaled ×2.04.*


The LG M50 is the cell the design studies use, but there is no open temperature dataset for it that this build can reach. Since v0.4.11 its equivalent circuit is **derived**: PyBaMM's DFN model with the ORegan2022 parameter set (measured on the LG M50T, with temperature dependence) is run through synthetic pulse tests at 25, 10, 0 and −10 °C, and the same circuit as the PF cell is fitted to them (`validation/derive_m50_ecm.py`).

`validation/check_m50_ecm.py` then compares irreversible heat with the DFN (self-heating) on 0.5C, 1C and 1.4C discharges and a pulsed profile at 25, 10 and 0 °C, driving both packtherm models along the DFN's temperature path:

| Model | Heat ÷ DFN, all 12 cases | Pulsed profile |
|---|---|---|
| Derived circuit (`LG_M50_ECM`, the default since v0.4.11) | 0.94–1.13 | 0.98–1.06 |
| Old lumped resistance (`LG_M50_LUMPED`) | 0.92–1.42 | 1.24–1.42 |

The derived circuit stays within 6 % except at 25 °C 0.5C (+13 %), where the heat is smallest. The lumped model over-predicts pulsed heat by up to 42 % because it has no slow branch that relaxes between pulses. Full table: [`validation/m50_vs_dfn.csv`](../validation/m50_vs_dfn.csv).

![M50 heat against the physics model](validation/m50_vs_dfn.png)

This checks the circuit against the model it was derived from, so it shows the fit is faithful, not that the DFN is right about a real M50. The circuit also stops at its voltage cut-off, which in the cold comes later than the DFN's (up to 0.75 Ah later at 0 °C, 1.4C).

## Cooling hardware, against published tests (v0.12.0)

Everything above is one cell in a chamber. `validation/check_modules.py` sets the cooling itself against the tests that could be found. About twenty papers and datasets were looked at. Three had enough numbers to try, and only the first is a clean check.

| Test | What was measured | Model | Verdict |
|---|---|---|---|
| **Base cooling, LG M50T** (Marzook et al. 2022, J. Energy Storage, CC BY 4.0) | 0.139 W/K from base to cap (±2.8 %), everything else insulated | 0.145 W/K (+4 %); **0.183 (+32 %) before v0.12.0** | Fixed |
| **Base cooling, Samsung 30Q** (same paper) | 0.115 W/K (±1.5 %) | 0.111 W/K (−4 %); **0.142 (+23 %) before v0.12.0** | Fixed |
| **252 Molicel P42A on a cold plate** (Batteries 2026, 12(3), 107, CC BY) | upper face 3.7 K above the lower at 1C, 28.2 K at 10C | 6.1 K and 31.6 K (4.8 and 29.5 before) | Can't decide |
| **Six 32700 LFP cells in 2.5 m/s air** (ASME JTSEA 16(12) 121004) | 54.4–55.8 °C after 900 s at 4C, 27 °C air | hottest cell 49–54 °C if the air crosses one row, 51–55 °C for two, 52–57 °C for three; **44–47 °C with unlimited fresh air, as wrongly compared up to v0.13.1** | Rough agreement; the air path isn't stated |

- **The cold plate was too good.** The resistance between the end of the roll and the can's base was an assumption (5e-4 m²K/W), marked as the largest uncertainty in bottom cooling. The two measured cells need 1.10e-3 and 0.92e-3, so cans now use **1.0e-3**. The value was set on these two cells, so ±4 % is how well one number fits both, not a blind check. A steady test can't separate this resistance from the roll's axial conductivity: the change could belong to either.
- **Flat cells keep 5e-4.** No base-cooling test of a pouch or prismatic cell was found, so theirs is still an assumption.
- **The 252-cell module can't settle anything.** Its heat was assumed (5 % of the module's power), not measured, and its sensors sit on the busbars, not the cells. The model gives the right size of difference, but reads high on both.
- **The air test: v0.12.0 was wrong about it.** It said the module ran 9–13 K hotter than the model, unexplained. The check had given every cell unlimited fresh air, which no PackTherm study does. At 2.5 m/s the stream through one 2 mm gap is only 0.41 g/s, which warms by about 10 K or more on a single cell's heat. With the air warming as in a study, the hottest cell falls in the measured range for two or three rows.
  - **Why it doesn't confirm the model either.** The paper doesn't say how many rows the air crossed or whether some went round. The heat had to be taken from the authors' own uncooled cell (6.4–7.6 W, more than the 5.3 W they state). And their cells differed by only 1.4 K, where the model has 7–8 K from the first row to the last at two rows.
  - **The heat transfer itself** now depends on the rows the air crosses (v0.14.1): 27, 33 and 37 W/m²K for one, two and three rows at that speed.
- **Checked with a flow simulation (v0.14.1).** At the cans' own spacing the model's heat transfer is 5–25 % below a detailed 2D simulation of the air, and up to v0.14.0 its cooling and its fan pressure belonged to two different air paths: [AIR.md](AIR.md).
- **Air that goes round the cells** can now be set in a study (`air_bypass_pct`). No measured share was found, so it is 0 unless you set it: a well-ducted pack.
- **The side ribbon** has its own section [below](#the-side-ribbon-against-a-measured-module-v0142).
- **Not checked at all:** the cold plate's own channels, the coolant warming along a real module, and pressure drops. No open test gave geometry, flow and measured heat together.

Also looked at and not used, because the geometry, the flow or the heat was missing: 100 NCR18650B in forced air (Appl. Sci. 2020, 10, 3732), six Samsung 18650 cells with cooling tubes (Energies 2020, 13, 1477), eight NCR18650GA with a fan (Processes 2025, 13, 848) and a single 21700 on a cold plate (Energies 2021, 14, 1259).

## The side ribbon, against a measured module (v0.14.2)

**The model's ribbon is a best case.** Khoharo et al. 2026 ([Applied Thermal Engineering 290, 130185](https://doi.org/10.1016/j.applthermaleng.2026.130185)) built twenty 21700 cells round a wavy multi-port aluminium tube, 50 mm high, with thermal paste, and ran water through it. `validation/check_ribbon.py` gives PackTherm the same tube, water flow and cells.

| Discharge | Heat per cell | Coolant | Outer cells (tube on one side): measured → model | Inner cells (both sides): measured → model |
|---|---|---|---|---|
| 1C, 300 ml/min | 0.9–1.4 W | 33.7 °C | 40.9 → 35–36 °C | 37.4 → 34–35 °C |
| 2C, 400 ml/min | 2.0–2.7 W | 33.1 °C | 52.9 → 37–38 °C | 43.5 → 34–35 °C |
| 3C, 600 ml/min | 4.3–5.6 W | 33.7 °C | 65.1 → 42–44 °C | 50.0 → 37 °C |

- **The joint explains it.** To match, the joint and the coolant's film together must be 47–118 cm²K/W on the bonded strip. The model has 6. All three rates agree on that range, and so do cells cooled on one side and on both. The paper's own result points the same way: more water hardly helped.
- **It is about what 0.15 mm of air would do,** or a tube that touches much less of the can than the quarter the model assumes. The test can't tell these apart.
- **The joint varied a lot from cell to cell,** from 30 to over 100 cm²K/W in one module. The worst joint decides the hottest cell.
- **How sure.** The paper doesn't give the cells' heat. It is taken from how fast the same module warmed without the tube, plus an estimate of what it lost to the room. If the cells made half as much heat again, the joint would still be 24–58 cm²K/W. The coolant's own warming (about 1 K) is no bigger than a thermocouple's error, so it can't settle it.

**What it means for a study.** This was one module, built by hand, and a production bond should be better, but no measured one was found. So the default stays a full bond, and `ribbon_contact_cm2K_W` sets a worse one. On the hot road trip:

| Extra joint resistance | Balanced pick: 0.05 g/s | Lowest-energy pick: 0.02 g/s with RT42 | 0.02 g/s without PCM |
|---|---|---|---|
| 0 (the default) | 39.2 °C (40.6) | 40.3 °C (41.9) | 42.6 °C (45.1, too hot) |
| 20 cm²K/W | 40.2 °C (41.9) | 40.6 °C (42.3) | 43.4 °C (46.1, too hot) |
| 40 cm²K/W | 41.1 °C (43.1) | 40.8 °C (42.6) | 44.1 °C (47.1, too hot) |
| 80 cm²K/W | 42.7 °C (45.3, too hot) | 41.2 °C (43.1, too slow to cool down) | 45.5 °C, fails |

Peak temperatures; in brackets, at worst-case cell resistance.

- **Both ribbon picks survive 40 cm²K/W more,** about seven times the model's joint and film. At 80, near the measured module's worst average, both fail at worst-case resistance, and the ribbon needs twice the flow (0.1 g/s).
- **In the uncertainty study (v0.14.3)** the joint is drawn from 0 to 70 cm²K/W, the measured module's average. The balanced ribbon then passes 95 % of the road trip's draws instead of all, and the RT42 one 63 % instead of 77 %.
- **Harder duties suffer more:** the extra temperature is the heat times the resistance, and the road trip's heat is modest.
