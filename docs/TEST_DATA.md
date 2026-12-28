# Cell test data

PackTherm reads cell test data so it can fit a cell model to it (v0.6). This page covers reading and checking the data, from v0.6.0. Fitting comes in v0.6.1 to v0.6.3.

```bash
packtherm data hppc_25C.csv --capacity 3.0 --segments --plot hppc_25C.png
```

```python
from packtherm.testdata import load_test_data

rec = load_test_data("hppc_25C.csv", capacity_Ah=3.0)
print(rec.summary())
for part in rec.segments():
    print(part.kind, part.t0, part.duration_s, part.current_A)
```

## What it reads

- **CSV or TSV** (`.csv`, `.tsv`, `.txt`), with any delimiter. Excel files are not read yet; save the sheet as CSV. From v0.15.0 the table may start below lines about the test, its numbers may use decimal commas, and the file may be UTF-16 or Windows-encoded.
- **MATLAB `.mat`** files (version 7 or earlier): top-level vectors, or a structure of them. That covers the `meas` structure of the Kollmeyer datasets (Panasonic NCR18650PF, Samsung INR21700-30T, LG HG2).

A test needs **time, current and voltage**. **Cell temperature**, **ambient (chamber) temperature** and the **tester's charge counter** are read if present. The counter keeps counting while logging pauses, so it fills in what the log leaves out (see Gaps below).

### Columns

Columns are found by name, for the exports of the common testers:

| Role | Names recognised (start of the name, any case) |
|---|---|
| time | `Test Time`, `Test_Time(s)`, `Total Time`, `Time`, `time/s`, `t`, `Elapsed`, `Run Time` |
| current | `Current`, `I`, `I/mA`, `<I>/mA`, `Amps` |
| voltage | `Voltage`, `V`, `Ewe/V`, `Ecell/V`, `U`, `Cell Voltage` |
| temperature | `Battery_Temp`, `Cell Temp`, `Surface Temp`, `Temperature`, `Temp`, `Aux…Temp`, `T_cell` |
| ambient | `Chamber`, `Ambient`, `T_amb`, `Env` |
| charge counter | `Ah`, `Amp-hours`, `Capacity`, `(Q-Qo)` (Biologic), or Arbin's and Maccor's separate `Charge_Capacity` and `Discharge_Capacity` |

If a column isn't found, the error lists the file's columns. Name them: `--time 'secs' --current 'amps_out' --voltage 'cellV'`, or `columns={"time": "secs", ...}` in Python.

### Units

Units are taken from the column name: `(mA)`, `/mA`, `[mV]`, `(ms)`, `(min)`, `(h)`, `(mAh)`, and `K` for temperature, or from a row of units under the names (v0.15.0). They are also checked against the values. A voltage in the thousands is millivolts, and a current over 1000 is milliamps. Time can be numbers, `h:mm:ss` durations, or dates and times. Every conversion is listed in the summary.

### Sign of the current

PackTherm's convention is **positive current = discharge**. Testers differ: Biologic and the Kollmeyer datasets record discharge as negative. The reader works out the sign from the voltage and flips it if needed, saying why:

1. In a finely logged record (2 s or less between samples), each jump in current moves the voltage at once: down for more discharge. With 20 or more jumps and 90% of them agreeing, that settles it. This is the clearest sign in a drive cycle.
2. Otherwise it checks how the voltage behaves:
   - when current starts from rest, the voltage falls on discharge;
   - when current stops, the voltage recovers after discharge;
   - during a long steady current, the voltage drifts down through a discharge.

   80% of these checks must agree.

If the evidence is unclear (a file with very little current, say), the current is left as it is and the summary says so. `--flip` reverses it.

## Checks

The summary warns about:

- rows dropped for missing time, current or voltage;
- repeated times, and time running backwards (a logger restart): rows not later than an earlier row are dropped;
- **gaps**, meaning steps over 10 times the usual step and at least 60 s. No current is logged across a gap, but the cell is not necessarily resting: some testers pause logging during long steps. The Panasonic pulse tests leave out every discharge between pulse levels. If the file has a charge counter, the charge that moved across each gap is counted, as an `unlogged` part. If it has none, a gap across which the voltage moved by more than 20 mV is flagged, because current probably flowed there that nothing records;
- a charge counter that disagrees with the logged current by more than 10% (it is then used only across gaps, and across steps where the current changes between two samples);
- a coarse time step (over 10 s), too coarse for pulse tests;
- a median voltage that isn't a single cell's (a module or pack?);
- cell temperatures that can't be °C;
- with `--capacity` given, a record that moves more charge in one direction than the cell holds. That usually means charges between its parts are in another file, as with some of the Panasonic dataset's repeated discharges.

## The parts of a test

`segments()` labels each part:

| Kind | What it is |
|---|---|
| `rest` | No current (below 0.5% of the record's largest current, and 5 mA) |
| `pulse` | A steady current lasting at most 60 s, as in HPPC tests |
| `constant` | A longer steady current: a C/20 or 1C discharge, or a step between pulse levels |
| `cc-cv` | A charge whose current tapers at constant voltage at the end |
| `dynamic` | A varying current such as a drive cycle: a stretch of 30 or more current steps with no rest of 5 minutes or more, or one whose current jumps about within a step |
| `unlogged` | A gap in the log across which the tester's charge counter moved: its charge is known, not how it flowed |

Each part has its start and end, mean current, and the charge it moved. `--segments` lists them, with C-rates if the capacity is given. `--plot` draws current, voltage and temperature against time, with the parts shaded.

## On the site (v0.15.0)

[Your cell's test files](https://omlettehead22.github.io/PackTherm/#/tests) reads the same files in your browser, with nothing to install. Nothing is uploaded. For each file it shows what was read, plots it, and guesses two things you can correct:

- **Its part in a fit**, from the parts found in it:

| Part | Sorted there when |
|---|---|
| Drive cycle | more than half the charge moves while the current varies |
| Pulse test (HPPC) | it has 5 pulses or more |
| Discharge in steps | it has 3 or more steady discharges, each followed by a rest of 5 minutes or more |
| Slow discharge, slow charge | it has a steady current of about C/10 or less that moves over a third of the charge. A file with both is the slow discharge: a fit uses both from it |
| Steady discharge | one steady discharge moves over a third of the charge |
| Leave out | none of these, such as a charge at a working rate |

- **Its temperature**, from the file's name when the cell's temperature at the start agrees to 6 °C; otherwise that temperature, to the nearest 5 °C. **Check this one:** a cell that starts warm or cold from the test before is put at the wrong temperature.

It then checks the files together against what `packtherm fit` needs:

- a slow full discharge at one temperature, best near 25 °C;
- at each temperature, a pulse test, or a drive cycle with 5 or more sudden changes in current of 0.5C or more;
- one file of each kind at a temperature (any number of steady discharges and drive cycles);
- three temperatures or more for design studies to use the cell.

**It checks that the tests are there and can be used, not that they are good.** It can't tell whether a slow discharge really started full, or whether two files come from the same cell; it asks when the charge looks wrong. Discharges and drive cycles are taken to start full.

When the files are enough, it writes the test list. Put it in the folder with them and run `packtherm fit tests.yaml` ([FITTING.md](FITTING.md)). In Python the same is `packtherm.intake`: `describe(record)`, `assess(tests)` and `test_list(tests, name)`.

## The public dataset used for v0.6

- **Panasonic NCR18650PF**: P. Kollmeyer, "Panasonic 18650PF Li-ion Battery Data", Mendeley Data v1 (2018), doi:[10.17632/wykht8y7tg.1](https://doi.org/10.17632/wykht8y7tg.1), CC BY 4.0. It has slow C/20 tests, five-pulse HPPC tests and drive cycles at 25, 10, 0, −10 and −20 °C. Of its 198 files, 191 hold data and 7 a single sample (reported as such). The sign is left unclear, and flagged, in two (`Dis1C_Rp`, coarsely logged repeats of a 1C discharge with their charges in another file). In each of the other 189 it is found from the voltage, and every one of the 131 whose name says what it is (a discharge, drive cycle, pulse test or charge) comes out the right way round.
- **Samsung INR21700-30T** (v0.6.3): P. Kollmeyer and M. Skells, "Samsung INR21700 30T 3Ah Li-ion Battery Data", Mendeley Data v2 (2023), doi:[10.17632/9xyvy2njj3.2](https://doi.org/10.17632/9xyvy2njj3.2), CC BY 4.0. It has HPPC tests, 0.5C to 2C discharges and drive cycles at 40, 25, 10, 0, −10 and −20 °C, and a C/20 test at 25 °C. Its quirks: there is no chamber channel, and the chambers ran off their setpoints; the 0.5C and 2C files begin with the discharge already running (the tester's counter holds what went before); one drive cycle's file logs a block of time twice; and the HPPC files' charge counter disagrees with the logged current by 31–63% over their logged parts at 10 to 40 °C, so the counter is used only across gaps and steps. `validation/prepare_mcmaster.py 30t` deals with each (see [FITTING.md](FITTING.md#checked-on-a-second-cell-the-samsung-30t)).
- **LG INR18650-HG2** (v0.6.4): P. Kollmeyer, M. Naguib and M. Skells, "LG 18650HG2 Li-ion Battery Data", Mendeley Data v2 (2020), doi:[10.17632/b5mj79w5w9.2](https://doi.org/10.17632/b5mj79w5w9.2), CC BY 4.0. It comes from the same rig and follows the same plan as the 30T, with a C/20 test at every temperature, and its tests stop at 2.8 V. Its quirks: the 10 °C tests ran out of order (the pulse test after the drive cycles, and no Mixed3); five of the 40 °C drive cycles (Mixed4 to 8) were run at room temperature and stopped after 0.2 Ah, and the 25 °C HWFET file holds no current (all six are left out); one −20 °C file name lacks the `_` in its start time; and one 40 °C temperature reading is a lone −0.4 °C. `validation/prepare_mcmaster.py hg2` deals with each (see [FITTING.md](FITTING.md#a-third-cell-fitted-blind-the-lg-hg2)).

- **A123 ANR26650M1B** (LFP, v0.6.6): M. Kawakita de Souza, "A123 26650 m1b LFP Cell Data", University of Colorado Colorado Springs, Mendeley Data v1, doi:[10.17632/p8kf893yv3.1](https://doi.org/10.17632/p8kf893yv3.1), CC BY 4.0. Tests in Plett's format at −25 to 45 °C: C/30 discharges and charges (OCV scripts; the charges, from empty, give the hysteresis from v0.6.7) and drive profiles (DYN scripts), with no pulse tests. Its quirks: the .mat files carry no temperature, so `validation/prepare_a123.py` reads the Arbin Excel exports instead, and writes the tester's charge counter with each test; rests are logged once a minute, so the reader reports them as gaps (the counter covers them); the chamber runs 2–3 K warm below 0 °C; and at −25 °C the drive profile logged no cell temperature at all, so −25 °C is left out (see [FITTING.md](FITTING.md#a-fourth-cell-fitted-blind-the-a123-26650-lfp)).
- **LG INR21700-M50** (v0.6.9, validation only, not fitted with `packtherm fit`): M. Gulsoy, K. Kucuk, A. Barai and J. Marco (University of Warwick), "Dataset of internal temperature during lithium-ion battery ageing", Mendeley Data v2, doi:[10.17632/bf6fksxpp2.2](https://doi.org/10.17632/bf6fksxpp2.2), CC BY 4.0. Cells at 25 °C, three with a thermocouple in the core. Its files are MATLAB table objects, which this reader does not take: `validation/prepare_m50_core.py` (with mat-io, which reads them; not a PackTherm dependency) and `validation/prepare_m50_rpt.py` (which takes the numbers straight from the file's elements, as mat-io needs more memory than 7 GB for that file) write the parts used as CSVs; the 2.4 GB drive-profile file is MATLAB v7.3 (HDF5), which `validation/prepare_m50_drive.py` reads a column at a time with h5py. The cell names are not in the part of the characterisation file read, so its tests are numbered by their place (see [VALIDATION.md](VALIDATION.md#lg-m50-measured-v069)).

## Tests

`tests/test_testdata.py` checks the reader in two ways:

- **Real files**, in every CI run. Six files from the Panasonic set, copied unchanged into `tests/data/panasonic_18650pf/` (1.4 MB; credited in the README there): the 25 °C five-pulse test, the C/20 test, a 1C discharge logged from partway, a CC-CV charge, the first 20 minutes of a UDDS drive cycle, and a single-sample file. Each check is a fact about the file that doesn't depend on the reader:
  - the test's design: pulses at 0.5, 1, 2, 4 and 6C, and the C/20 current;
  - the 2.5 V cut-off that ends three pulses early;
  - the tester's own amp-hour counter, which the reader's charge must match within 1%. The CC-CV charge, logged once a minute, must match within 2%.
- **Synthetic records**, with exactly known answers, for what the real files don't cover: Arbin, Biologic and Neware formats, units in mA, mV and `h:mm:ss`, and deliberately damaged files (missing values, repeated and backwards time, gaps).

`tests/test_intake.py` checks the sorting (v0.15.0): from the Samsung 30T's 24 files alone it must rebuild the test list written by hand for its fit, every part and temperature.

With `PACKTHERM_PF_DATA` pointing at a copy of the whole dataset, one more test reads all 198 files.
