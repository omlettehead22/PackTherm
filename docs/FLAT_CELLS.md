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
| Turnigy Graphene 5000mAh 65C | 5 Ah LiPo pouch | 51 × 10.5 × 144 | McMaster (Kollmeyer): pulse tests, discharges, 12 drive cycles | −10 to 40 °C | 67 | 10.9 mV | 43% |
| 280 Ah LFP prismatic (TEMPEST 'LIC') | 280 Ah prismatic LFP | 173.7 × 71.7 × 204.6 | Univ. Bath: pulse tests, C/10 charge and discharge | 15 to 35 °C | 1 | 28.7 mV | 100% |

- **CALB L148N58A:** held-out drive cycles and C/3 pulse tests within 2–31 mV at all three temperatures (the US06 is the hardest: 31 mV at 10 °C, 23 at 25), and every check within 1 K over the whole test. At 10 °C the pulse test's 1C steps pulled the fit to its bounds (a DC resistance below 25 °C's), so 10 °C is fitted on its pulses and drive cycle without them: its resistance comes out 1.6 times 25 °C's. Its capacity is the C/20 at 25 °C, 53.3 Ah: the cells are B-grade, under their 58 Ah rating. ASSUMPTION: its size and mass are from seller listings repeating the maker's sheet. Below 20 % charge the 25 °C 1C steps are off by up to 0.33 V: the pulse test delivered 51.8 Ah against the C/20's 53.3, so it reaches the cut-off first; use the cell above about 20 %.
- **Turnigy Graphene:** 67 held-out checks. At 25 and 40 °C it is good: 3–4 mV median, and every check within 1.1 K (27 of 30 within 1 K). It weakens in the cold: 11 mV median at 10 °C, 23 at 0 and 53 at −10 °C, and at −20 °C, where there was no pulse test or drive cycle to fit, its one usable check is off by 0.37 V. Below 25 °C it also overstates the cell's warming (none of those checks within 1 K; the peaks run 1–12 K high), so a design judged on it in the cold errs on the safe side. ASSUMPTION: its size and mass are derived from the 3S pack it came from (144 × 51 × 33 mm), not measured. Left out of the data: the second 25 °C UDDS (a charge the file does not log) and the 0 °C UDDS, HWFET, LA92 and US06 runs, where the chamber swung from 0 to 24 °C during the test.
- **280 Ah LFP:** fitted on its pulse tests (10–23 mV) and C/10 discharges at 15, 25 and 35 °C. The one check, the 20 °C C/10 charge, is held out: 29 mV (26 before v0.15.1.1), and within 0.4 K. **Corrected in v0.15.1.1:** until then its 15 °C open-circuit curve was flat, so below about 20 °C its heat was too high (at 0.5C, twice as high at 10 °C) and at 0 °C it stopped at once ([FITTING.md](FITTING.md#a-curve-that-came-out-flat-v01511)). There are no drive cycles, so its dynamics at EV rates are less tested than the others'. Its capacity at 25 °C is 302 Ah, above the 280 Ah rating. ASSUMPTION: the dataset gives no maker, size or mass, so it stands in the usual 280 Ah LFP can (EVE LF280K: 173.7 × 71.7 × 204.6 mm, 5.42 kg). Since v0.7.4 a study charges it by EVE's LF280 charge map (0.2C from 0 to 10 °C, 1C to 45, 0.2C to 50, 0.1C to 55, none outside; [STUDY_FILES.md](STUDY_FILES.md)), an assumption for this stand-in can.

**The 280 Ah LFP against a published measurement (v0.9.2).** Y. Zhang, W. Zhang and W. Kong (J. Energy Storage 83, 2024, 110620) [Zhang2024] measured a 280 Ah prismatic LFP cell's heat capacity (1020 J/kg K) and conductivity (0.91 W/m K across its layers, 0.92 across its width, 19.4 up its height), which the 280 Ah cell now uses, and its heat in an adiabatic 0.5C charge: 15.1 W on average, warming it 21.3 K. Run the same way (140 A from empty for 2.17 h, no cooling), the fitted cell makes 17.6 W (17 % more) and warms 24.9 K (17.0 W and 24.0 K before v0.15.1.1); the lumped one, from its 10 s resistance, makes 16.6 W until it is full at 2.0 h. ASSUMPTIONS: a different cell from the same class (the paper gives no maker, nor does the dataset); the charge starts empty. This checks 0.5C, within what the cell was fitted on. No open test of a 280 Ah LFP cell above 0.5C was found, so at 1C (104 W at 25 °C) it is the model carried on, and studies say so.

The excess-polarisation branch (v0.6.17, for losses in the cold near empty) went to its bounds on all three. On the CALB and the 280 Ah cell it made the fit worse, so they are fitted without it; on the Turnigy it does no harm and stays, as on the other NMC cells ([BACKLOG.md](BACKLOG.md), item 7).

## Reversible heat (v0.7.2)

A cell also takes in or gives out heat as its chemistry's entropy changes: I·T·dU/dT, where dU/dT is how its open-circuit voltage moves with temperature. Until v0.7.2 the CALB and the Turnigy left it out (their datasets don't measure dU/dT). Now both use the NMC811/graphite curve the LG M50 uses, from its electrodes' fits [O'Regan 2022]. ASSUMPTION: for the CALB it is the same chemistry with the M50's electrode windows; for the Turnigy, whose cathode the source doesn't state, it stands in for a layered-oxide cathode on graphite. The 280 Ah LFP already had the LFP curve.

The fitted circuits are unchanged; the rig calibration and the temperature checks include the new heat, so both cells were refitted to recompute them:

- **CALB:** all 9 checks still within 1 K, and closer: the median temperature error 0.33 → 0.31 K, and the peaks, which ran up to 1.2 K low, now within 1.0 K (7 of 9 within 0.5 K).
- **Turnigy:** the median temperature error 1.85 → 1.32 K. At 25 and 40 °C the peaks' bias goes from −0.9 and −1.4 K to −0.1 and 0.0 K, though three 40 °C checks now just miss 1 K (1.02–1.11 K): 43 % within 1 K, from 45 %. In the cold it still overstates the warming, by less.
- **The CALB stack example:** cooled designs peak 0.2–0.5 K warmer (the charge at high state of charge gives out heat). The same designs pass and the same three are picked.

## Heat at the tabs (v0.7.3)

The current leaves a flat cell through its tabs and terminals, on top, and their resistance turns to heat there: at the top, the part furthest from a cold plate under the stack. The fitted resistance already includes them, so PackTherm doesn't add this heat: it moves the tabs' share (`tab_share` × the 25 °C resistance, a metal resistance that doesn't change with temperature like the rest) into the cell's top layer, and spreads the rest through the cell as before.

- **The current-collector foils** inside the cell are left out: from the CALB's build (about 64 layers of 16 µm aluminium and 12 µm copper foil, 106 mm tall), they come to about 0.01 mΩ, under 1 % of its 1.55 mΩ.
- **ASSUMPTION: 5 % of the resistance in the tabs and terminals** for the three flat cells: 78 µΩ for the CALB, 25 µΩ for the 280 Ah LFP, 180 µΩ for the Turnigy. Weld joints and terminals in packs measure tens to a few hundred µΩ; the range for large flat cells is about 3–10 %. Flat cells of your own (next) will take their own share.
- **Only the cold plate and the fin plates see it.** They are solved through the thickness and up the height; air in the gaps and sealed modules are solved through the thickness only, where the tabs' heat is just part of the cell's.

How much it moves a cold-plate stack (each cell at the studies' upper default flow, 2 mm gaps, from 30 °C; a 1C discharge for 50 min and a 2C one for 25 min; [tab_sweep.py](examples/flat/tab_sweep.py), [results](examples/flat/tab_sweep.json)):

| Cell | Rate | Peak at 0 % | 5 % (default) | 10 % | Across the cell at 0 / 5 / 10 % |
|---|---|---|---|---|---|
| CALB L148N58A | 1C | 39.1 °C | 39.2 °C | 39.3 °C | 2.7 / 2.9 / 3.0 K |
| CALB L148N58A | 2C | 50.9 °C | 51.3 °C | 51.6 °C | 6.3 / 6.7 / 7.1 K |
| Turnigy pouch | 1C | 31.6 °C | 31.6 °C | 31.6 °C | 0.5 / 0.5 / 0.5 K |
| Turnigy pouch | 2C | 33.5 °C | 33.5 °C | 33.6 °C | 1.0 / 1.1 / 1.2 K |
| 280 Ah LFP | 1C | 60.0 °C | 60.6 °C | 61.3 °C | 16.5 / 17.3 / 18.1 K |
| 280 Ah LFP | 2C | 87.8 °C | 90.2 °C | 92.6 °C | 30.3 / 33.2 / 36.1 K |

Each 5 % adds 0.1 K to the CALB's peak at 1C and 0.35 K at 2C, and 0.7 and 2.4 K to the 280 Ah cell's (the tallest cell, its top 205 mm from the plate; 2C is above what it is made for). From v0.15.1.1 it peaks 1.5 K warmer here at 1C and 4 K at 2C (its 25 °C resistance was refitted with its 15 °C curve put right). From v0.9.2 it had peaked 1.5–2.5 K warmer and spread 4–7 K more than before: with its measured conductivity [Zhang2024], 19.4 W/m K up its height instead of the wound cells' 31, its top is further, thermally, from the plate under it. The better conductivity across its layers (0.91 instead of 0.35) helps a cell cooled on its faces, not one cooled from below. The thin Turnigy hardly notices. In the CALB stack example below, cooled designs on a plate peak 0.1 K warmer and spread 0.1 K more; the same designs pass and the same three are picked.

## Stacks and how they are cooled (v0.7.1)

Flat cells stand face to face in a stack, a gap apart. A cell's share of the module is its thickness plus one gap, by its width; the edge cell is the one at the end of the stack, with one face to the module's end wall. Four ways of cooling them:

- **A cold plate under the stack** (`bottom`): the plate touches each cell's base, and the heat runs down the cell's height to it, along the layers. Solved in 2D (thickness × height). The plate, its channels and the coolant are as for cans, with the cell's footprint in place of a can's.
- **Fin plates between the cells** (`fins`): an aluminium plate in each gap, bonded to the faces of the cells either side, standing on the cold plate. The gap is modelled as one layer of plate and bonds: across it in series (about 4 W/m·K), down it to the plate in parallel (about 100 W/m·K). ASSUMPTIONS: 1 mm plates of 6063 aluminium (200 W/m·K), bonded over the whole face; the gap widens to fit the plate and its bond lines (2 mm).
- **Air through the gaps** (`air`): each gap is a flat duct, the cell's width wide and its height long. Its h and pressure drop come from the same correlations as the coolant channels (laminar, with the entry region, or Gnielinski), with dry air's properties. The fan also pays for the pack's ducts, whose space counts too, as for cans ([AIR.md](AIR.md)).
- **Something in the gaps:** a PCM (as for cans), or a **foam pad** (`FOAM`), the compression pad pouch modules use to take up the cells' swelling. ASSUMPTION: microcellular polyurethane, 0.3 g/cm³ and 0.05 W/m·K: it nearly cuts each cell off from its neighbours.

A flat cell can't take a side ribbon (it is for cans), and a can can't take fins.

**Flows for big cells.** The reference flows for the coolant loop and the air ducting were set for a 60 kWh pack of LG M50s, about 3,300 cells. A 58 Ah prismatic cell holds about 11 times an M50's energy, so a pack has about 300 of them, each needing 11 times the flow for the same pack flow. For flat cells the references scale with the cell's energy against an M50's, and a study left at its default flows scales them the same way; the results' notes say to what. (The cans keep per-cell references: for an HG2 or 30T pack that understates the pump's work a little, noted in [BACKLOG.md](BACKLOG.md), item 9.)

## Example: the CALB in a stack on the hot road trip

[`calb_roadtrip_35c.yaml`](examples/flat/calb_roadtrip_35c.yaml): the README's road trip (130 km/h from 90 % to 10 %, then a 1C charge to 80 %) at 35 °C, in a 95s4p pack of CALB cells, 2 mm gaps. Every default way of cooling a flat cell, with nothing, RT42 or a foam pad in the gaps, at the default flows (scaled to the cell: 10.8 times an M50's energy). Limits: 45 °C, 5 K across a cell, ready again within 3 hours ([results](examples/flat/module_calb_roadtrip_130kmh_35c_results.json), [trade-off](examples/flat/module_calb_roadtrip_130kmh_35c_tradeoff.png)).

| Design | Peak | Across the cell | Ready again | Mass added | Fan, pump, chiller | Passes |
|---|---|---|---|---|---|---|
| sealed (no cooling), no filler | 54.2 °C | 0.2 K | not within 3 h | 0.0 % | 0.00 % | no (hot, slow) |
| sealed (no cooling), RT42 | 49.0 °C | 0.5 K | not within 3 h | 2.9 % | 0.00 % | no (hot, slow) |
| sealed (no cooling), FOAM | 54.0 °C | 0.2 K | not within 3 h | 1.0 % | 0.00 % | no (hot, slow) |
| air 1.6 g/s, no filler | 41.1 °C | 0.9 K | 28 min | 1.4 % | 0.26 % | yes |
| air 3.2 g/s, no filler | 39.6 °C | 1.0 K | 16 min | 1.4 % | 1.38 % | yes |
| air 6.5 g/s, no filler | 38.7 °C | 1.0 K | 10 min | 1.4 % | 10.85 % | yes |
| bottom 0.22 g/s, no filler | 44.8 °C | 2.1 K | 73 min | 5.7 % | 0.05 % | yes, but not at worst-case resistance (47.0 °C) |
| bottom 0.22 g/s, RT42 | 42.4 °C | 1.8 K | 98 min | 8.6 % | 0.05 % | yes |
| bottom 0.22 g/s, FOAM | 44.7 °C | 2.1 K | 74 min | 6.7 % | 0.05 % | yes, but not at worst-case resistance (47.0 °C) |
| bottom 0.22 g/s, chiller 15 °C, no filler | 35.0 °C | 3.8 K | 0 min | 7.1 % | 1.18 % | yes |
| bottom 0.22 g/s, chiller 15 °C, RT42 | 35.0 °C | 3.8 K | 0 min | 10.0 % | 1.20 % | yes |
| bottom 0.22 g/s, chiller 15 °C, FOAM | 35.0 °C | 3.8 K | 0 min | 8.1 % | 1.18 % | yes |
| bottom 0.54 g/s, no filler | 43.0 °C | 2.5 K | 43 min | 5.7 % | 0.11 % | yes |
| bottom 0.54 g/s, RT42 | 41.4 °C | 2.2 K | 57 min | 8.6 % | 0.12 % | yes |
| bottom 0.54 g/s, FOAM | 42.9 °C | 2.5 K | 44 min | 6.7 % | 0.11 % | yes |
| bottom 0.54 g/s, chiller 15 °C, no filler | 35.0 °C | 5.6 K | 0 min | 7.1 % | 1.37 % | no (uneven) |
| bottom 0.54 g/s, chiller 15 °C, RT42 | 35.0 °C | 5.7 K | 0 min | 10.0 % | 1.39 % | no (uneven) |
| bottom 0.54 g/s, chiller 15 °C, FOAM | 35.0 °C | 5.6 K | 0 min | 8.1 % | 1.37 % | no (uneven) |
| fins 0.22 g/s, no filler | 44.2 °C | 1.8 K | 73 min | 13.7 % | 0.05 % | yes, but not at worst-case resistance (46.3 °C) |
| fins 0.22 g/s, chiller 15 °C, no filler | 35.0 °C | 3.4 K | 0 min | 15.1 % | 1.22 % | yes |
| fins 0.54 g/s, no filler | 42.4 °C | 2.1 K | 41 min | 13.7 % | 0.11 % | yes |
| fins 0.54 g/s, chiller 15 °C, no filler | 35.0 °C | 5.2 K | 0 min | 15.1 % | 1.42 % | no (uneven) |

- **The picks:** lightest, air at 1.6 g/s per cell (41.1 °C, 1.4 % mass); lowest energy, the cold plate at 0.22 g/s with RT42 (42.4 °C); balanced, the plate at 0.54 g/s with nothing in the gaps (43.0 °C, 5.7 % mass). All three pass at worst-case resistance.
- **Air does well on a flat cell.** Each gap is a duct the cell's full face wide, so air reaches about 80 W/m²K over both faces, and the heat crosses only 13 mm of cell: 0.9 K across it, against 2.5 K on a plate, where the heat has to run 106 mm down to the base. The fan is the catch: the third default flow (6.5 g/s) costs 11 % of the energy the cells move (17 % up to v0.14.0, whose ducts lost more pressure).
- **Fin plates don't pay on this cell.** At 0.54 g/s they take 0.6 K off the plate's peak for 8 points more mass: a 26.7 mm cell already reaches its base well along its layers. They should matter more for thicker cells and for faster charges.
- **The foam pad changes almost nothing** (within 0.1 K of empty gaps): a still 2 mm air gap insulates nearly as well. It is there to take up swelling, and the study shows it costs 1 point of mass and no heat.
- **A chiller at 15 °C** pulls the hot-soaked pack down, but at 0.54 g/s it opens more than 5 K from the cell's top to its base, which fails the limit; at 0.22 g/s it passes. None is picked: they weigh more and use more energy than air.
- **ASSUMPTION:** the battery life column uses the M50's ageing model as a stand-in (no model for this cell). WARNING (from the results): the 1C charge is beyond the fitted cell's tested 0.71C, and the sealed designs pass 43 °C, its warmest test.

## Limits

- The cells' sizes for the Turnigy and the 280 Ah LFP are derived or stood in, not measured (above); a flat cell's conductivities are the NMC811 jelly-roll's as for the cans (the 280 Ah LFP's, from v0.9.2, measured on a cell of its size [Zhang2024]; a flat LFP cell of your own takes the wound cells' figures), and its aluminium can is not modelled apart.
- Tab heat (v0.7.3) is a share of the resistance put in the top layer, not the tabs' own geometry; the heat a busbar brings in or takes away, and cooling through the tabs, are not modelled. Air-cooled and sealed stacks don't see where it is.
- The fin plate is one effective layer: its own spread along the width, and the bonds' contact, are not resolved.
- The swelling of pouch cells, and the pressure the foam pads hold them at, are not modelled.
- User-defined cells are still cans only.
