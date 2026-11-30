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
| CALB L148N58A | 58 Ah prismatic NMC811 | 148.2 × 26.7 × 105.9 | Univ. Trieste: pulse tests, WLTP, UDDS, US06, C/20 | 10, 25, 40 °C | 9 | 13.5 mV | 100% |
| Turnigy Graphene 5000mAh 65C | 5 Ah LiPo pouch | 51 × 10.5 × 144 | McMaster (Kollmeyer): pulse tests, discharges, 12 drive cycles | −10 to 40 °C | TURNIGY_CHECKS | TURNIGY_MEDIAN | TURNIGY_1K |
| 280 Ah LFP prismatic (TEMPEST 'LIC') | 280 Ah prismatic LFP | 173.7 × 71.7 × 204.6 | Univ. Bath: pulse tests, C/10 charge and discharge | 15 to 35 °C | 1 | LFP_CHECK | 100% |

- **CALB L148N58A:** good at 25 and 40 °C (held-out drive cycles 2–23 mV, pulses 1–2 mV) and weaker at 10 °C (held-out 30–84 mV), where the fit's R0 and charge-transfer current go to their bounds. Its capacity is the C/20 at 25 °C, 53.3 Ah: the cells are B-grade, under their 58 Ah rating. Its size and mass are from seller listings repeating the maker's sheet.
- **Turnigy Graphene:** TURNIGY_TEXT
- **280 Ah LFP:** LFP_TEXT

The excess-polarisation branch (v0.6.17, for losses in the cold near empty) went to its bounds on all three. On the CALB and the 280 Ah cell it made the fit worse, so they are fitted without it; on the Turnigy it does no harm and stays, as on the other NMC cells ([BACKLOG.md](BACKLOG.md), item 7).

## Stacks and how they are cooled (v0.7.1)

Flat cells stand face to face in a stack, a gap apart. A cell's share of the module is its thickness plus one gap, by its width; the edge cell is the one at the end of the stack, with one face to the module's end wall. Four ways of cooling them:

- **A cold plate under the stack** (`bottom`): the plate touches each cell's base, and the heat runs down the cell's height to it, along the layers. Solved in 2D (thickness × height). The plate, its channels and the coolant are as for cans, with the cell's footprint in place of a can's.
- **Fin plates between the cells** (`fins`): an aluminium plate in each gap, bonded to the faces of the cells either side, standing on the cold plate. The gap is modelled as one layer of plate and bonds: across it in series (about 4 W/m·K), down it to the plate in parallel (about 100 W/m·K). ASSUMPTIONS: 1 mm plates of 6063 aluminium (200 W/m·K), bonded over the whole face; the gap widens to fit the plate and its bond lines (2 mm).
- **Air through the gaps** (`air`): each gap is a flat duct, the cell's width wide and its height long. Its h and pressure drop come from the same correlations as the coolant channels (laminar, with the entry region, or Gnielinski), with dry air's properties. The fan also pays for the pack's ducting, as for cans.
- **Something in the gaps:** a PCM (as for cans), or a **foam pad** (`FOAM`), the compression pad pouch modules use to take up the cells' swelling. ASSUMPTION: microcellular polyurethane, 0.3 g/cm³ and 0.05 W/m·K: it nearly cuts each cell off from its neighbours.

A flat cell can't take a side ribbon (it is for cans), and a can can't take fins.

**Flows for big cells.** The reference flows for the coolant loop and the air ducting were set for a 60 kWh pack of LG M50s, about 3,300 cells. A 58 Ah prismatic cell holds about 11 times an M50's energy, so a pack has about 300 of them, each needing 11 times the flow for the same pack flow. For flat cells the references scale with the cell's energy against an M50's, and a study left at its default flows scales them the same way; the results' notes say to what. (The cans keep per-cell references: for an HG2 or 30T pack that understates the pump's work a little, noted in [BACKLOG.md](BACKLOG.md), item 9.)

## Example: the CALB in a stack on the hot road trip

EXAMPLE_SECTION

## Limits

- The cells' sizes for the Turnigy and the 280 Ah LFP are derived or stood in, not measured (above); a flat cell's conductivities are the NMC811 jelly-roll's (or LFP's) as for the cans, and its aluminium can is not modelled apart.
- No tab heating and no cooling through the tabs, which matter more for pouch cells than for cans.
- The fin plate is one effective layer: its own spread along the width, and the bonds' contact, are not resolved.
- The swelling of pouch cells, and the pressure the foam pads hold them at, are not modelled.
- User-defined cells are still cans only.
