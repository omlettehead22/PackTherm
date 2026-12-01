# Pouch and prismatic cells

Up to v0.6, PackTherm assumed a round can: a radial model inside the cell, cans packed hex or square, and air or coolant flowing past cylinders. v0.7 adds flat cells: pouch and prismatic. They need their own geometry, cells fitted from their own test data, and their own ways of being cooled in a stack.

## The model (v0.7.0)

A flat cell is a slab: thickness × width × height. Heat crosses its thickness poorly (across the electrode layers, about 1 W/m·K) and runs along its layers well (tens of W/m·K). PackTherm uses the same finite-volume solvers as for cans, with the radial line replaced by a line through the thickness: from the mid-plane out through both faces at once, each control volume being the two mirrored layers. So the volumes, the heat and the outer area are the whole cell's, as for a can.

- **Through the thickness (1D):** for a cell cooled on its faces (air in the gaps, or a sealed stack).
- **Thickness × height (2D):** for a cell on a cold plate, where the heat also has to run down to the base.

Both are checked against exact solutions (`tests/test_slab.py`): the steady parabola through a heated slab with cooled faces, the mid-plane temperature after a step in face temperature (the classic series), an adiabatic slab warming evenly, and the 1D answer along the height for a cell on a cold plate with adiabatic faces. All agree to 0.1–0.5 %. The cylinder results are unchanged.

The fit (`packtherm fit`) also knows flat cells: the rise of the cell's volume average above its faces, per watt, is t / (12 k w h), and it settles in t² ρ cp / (π² k), the flat counterparts of a can's.

## The cells (v0.7.0)

Three open datasets, all CC BY 4.0, fitted with the same method as the cans ([FITTING.md](FITTING.md)). A fourth, a 49 Ah LFP pouch from Stanford, is left out: its licence is non-commercial (CC BY-NC 3.0).

| Cell | Type | Size (mm) | Data | Fitted at | Checks | Voltage RMS, median | Within 1 K |
|---|---|---|---|---|---|---|---|
| CALB L148N58A | 58 Ah prismatic NMC811 | 148.2 × 26.7 × 105.9 | Univ. Trieste: pulse tests, WLTP, UDDS, US06, C/20 | 10, 25, 40 °C | 9 | 10.3 mV | 100% |
| Turnigy Graphene 5000mAh 65C | 5 Ah LiPo pouch | 51 × 10.5 × 144 | McMaster (Kollmeyer): pulse tests, discharges, 12 drive cycles | −10 to 40 °C | 67 | 10.9 mV | 45% |
| 280 Ah LFP prismatic (TEMPEST 'LIC') | 280 Ah prismatic LFP | 173.7 × 71.7 × 204.6 | Univ. Bath: pulse tests, C/10 charge and discharge | 15 to 35 °C | 1 | 25.2 mV | 100% |

- **CALB L148N58A:** held-out drive cycles and C/3 pulse tests within 2–31 mV at all three temperatures (the US06 is the hardest: 31 mV at 10 °C, 23 at 25), and every check within 1 K over the whole test. At 10 °C the pulse test's 1C steps pulled the fit to its bounds (a DC resistance below 25 °C's), so 10 °C is fitted on its pulses and drive cycle without them: its resistance comes out 1.6 times 25 °C's. Its capacity is the C/20 at 25 °C, 53.3 Ah: the cells are B-grade, under their 58 Ah rating. ASSUMPTION: its size and mass are from seller listings repeating the maker's sheet. Below 20 % charge the 25 °C 1C steps are off by up to 0.33 V: the pulse test delivered 51.8 Ah against the C/20's 53.3, so it reaches the cut-off first; use the cell above about 20 %.
- **Turnigy Graphene:** 67 held-out checks. At 25 and 40 °C it is good: 3–4 mV median, every check within 1 K. It weakens in the cold: 11 mV median at 10 °C, 23 at 0 and 53 at −10 °C, and at −20 °C, where there was no pulse test or drive cycle to fit, its one usable check is off by 0.37 V. Below 25 °C it also overstates the cell's warming (none of those checks within 1 K; the peaks run 1–13 K high), so a design judged on it in the cold errs on the safe side. ASSUMPTION: its size and mass are derived from the 3S pack it came from (144 × 51 × 33 mm), not measured. Left out of the data: the second 25 °C UDDS (a charge the file does not log) and the 0 °C UDDS, HWFET, LA92 and US06 runs, where the chamber swung from 0 to 24 °C during the test.
- **280 Ah LFP:** fitted on its pulse tests (10–27 mV) and C/10 discharges at 15, 25 and 35 °C. The one check, the 20 °C C/10 charge, is held out: 25 mV, and within 0.4 K. There are no drive cycles, so its dynamics at EV rates are less tested than the others'. Its capacity at 25 °C is 302 Ah, above the 280 Ah rating. ASSUMPTION: the dataset gives no maker, size or mass, so it stands in the usual 280 Ah LFP can (EVE LF280K: 173.7 × 71.7 × 204.6 mm, 5.42 kg).

The excess-polarisation branch (v0.6.17, for losses in the cold near empty) went to its bounds on all three. On the CALB and the 280 Ah cell it made the fit worse, so they are fitted without it; on the Turnigy it does no harm and stays, as on the other NMC cells ([BACKLOG.md](BACKLOG.md), item 7).

## Stacks (v0.7.1)

In v0.7.0 a flat cell runs alone (`packtherm cell CALB ...`); module studies refuse it. Stacks of flat cells, and the ways of cooling them, come in v0.7.1.

## Limits

- The cells' sizes for the Turnigy and the 280 Ah LFP are derived or stood in, not measured (above); a flat cell's conductivities are the NMC811 jelly-roll's (or LFP's) as for the cans, and its aluminium can is not modelled apart.
- No tab heating and no cooling through the tabs, which matter more for pouch cells than for cans.
- The swelling of pouch cells is not modelled.
- User-defined cells are still cans only.
