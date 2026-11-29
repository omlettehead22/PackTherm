# Phase-change material: when does it pay?

Phase-change material (PCM) is a wax packed into the gaps between the cans. It melts over a narrow range of temperatures, and while it melts it takes in heat without getting hotter, so a short peak is flattened. Once it has melted it stops helping, and before the next peak it has to freeze again, giving its heat back to the cooling. It also adds mass: about 7 g per 68 g cell in a 2 mm gap.

Since v0.6.21 the site gives PCM its own section, with the four materials and their sources, and the results compare every PCM design with its *twin*: the same cooling, flow, chiller and gap with air instead (`pcm_dT_peak_K`, `pcm_dmass_g`, `pcm_drecovery_min` and `pcm_daux_pct` in the results). Air cooling flows through the gaps, so it has no PCM twin.

This page runs four studies, one for each question below, all on the LG M50 (21700, 5 Ah) in the same 61 kWh, 96s35p pack as the README. All are in normal mode with the default limits: peak 45 °C, 5 K inside the cell, and ready again (back near ambient, with any PCM frozen) within the 3-hour rest. Every design is also re-checked at worst-case cell resistance (43.2 mΩ against 30 mΩ nominal) if it reaches the trade-off front; the tables say which were. Run any of them with `packtherm run docs/examples/pcm/<study>.yaml`, or pick them from the examples on the site.

The materials (`packtherm/materials.py`):

| Material | Melts at | Heat soaked up melting | Conducts heat | Source |
|---|---|---|---|---|
| RT28HC | 27–29 °C | 244 kJ/kg | 0.2 W/m·K | Rolka et al., Renewable Energy 197 (2022) |
| RT31 | 29–34 °C | 160 kJ/kg | 0.2 W/m·K | MSc thesis values |
| OM35 | 33–37 °C | 171 kJ/kg | 0.18 W/m·K | PLUSS savE OM35 data sheet |
| RT42 | 38–43 °C | 174 kJ/kg | 0.2 W/m·K | Rubitherm RT42 data sheet |

Each has a `-EG` version with expanded graphite ([Yu2023]): 3.85 W/m·K, 14 % less latent heat, the same melting range.

In the tables, *mass added* is the filler plus the cooling hardware per cell, as a share of the cell's mass. *Fan, pump, chiller* is that energy as a share of the energy the cell moves.

## 1. PCM, or more coolant flow?

[`m50_pcm_vs_cooling_35c.yaml`](examples/pcm/m50_pcm_vs_cooling_35c.yaml): the README's 35 °C road trip with a rapid charge, on a cold plate at four flows, no chiller, each with air, RT42 or RT42-EG in 2 mm gaps ([results](examples/pcm/module_m50_roadtrip_130kmh_35c_results.json)).

| Design | Peak | Against air | Melted at most | Ready again | Mass added | Fan, pump, chiller | Passes |
|---|---|---|---|---|---|---|---|
| bottom 0.01 g/s, no filler | 49.0 °C | – | – | 104 min | 8.2 % | 0.08 % | no (hot) |
| bottom 0.01 g/s, RT42 | 43.1 °C | 5.8 K cooler | 91 % | not within 3 h | 18.2 % | 0.08 % | no (slow) |
| bottom 0.02 g/s, no filler | 45.4 °C | – | – | 56 min | 8.2 % | 0.08 % | no (hot) |
| bottom 0.02 g/s, RT42 | 41.9 °C | 3.5 K cooler | 66 % | 130 min | 18.2 % | 0.09 % | yes, but not at worst-case resistance (45.2 °C) |
| bottom 0.02 g/s, RT42-EG | 42.0 °C | 3.4 K cooler | 69 % | 113 min | 18.2 % | 0.09 % | yes, but not at worst-case resistance (45.6 °C) |
| bottom 0.05 g/s, no filler | 42.4 °C | – | – | 30 min | 8.2 % | 0.14 % | yes, and at worst-case resistance |
| bottom 0.05 g/s, RT42 | 40.6 °C | 1.8 K cooler | 39 % | 62 min | 18.2 % | 0.15 % | yes |
| bottom 0.1 g/s, no filler | 41.1 °C | – | – | 21 min | 8.2 % | 0.52 % | yes |
| bottom 0.1 g/s, RT42 | 39.9 °C | 1.2 K cooler | 25 % | 40 min | 18.2 % | 0.56 % | yes |

**More flow wins here.** At 0.02 g/s the plate alone runs 0.4 K over the limit, and RT42 takes 3.5 K off (41.9 °C). But that design fails when the cells' resistance is at its worst case (45.2 °C), and it takes 130 minutes to be ready again instead of 56. Going to 0.05 g/s with air passes even at worst case, for 10 points less mass. The PCM saves pump energy (0.09 % against 0.14 % of the energy moved), and that is too little to be worth 6.8 g a cell. All three picks are the 0.05 g/s plate with air.

At 0.01 g/s the PCM melts nearly through (91 %) and then cannot freeze again within the rest: at 35 °C ambient the plate's coolant is only a few kelvin below RT42's melting range.

## 2. How much PCM, and which melting point?

[`m50_pcm_sizing_25c.yaml`](examples/pcm/m50_pcm_sizing_25c.yaml): the same road trip at 25 °C, on a cold plate at 0.02 g/s with no chiller, with every material in 1, 2 and 4 mm gaps ([results](examples/pcm/module_m50_roadtrip_130kmh_25c_results.json)).

| Design | Peak | Against air | Melted at most | Ready again | Mass added | Fan, pump, chiller | Passes |
|---|---|---|---|---|---|---|---|
| bottom 0.02 g/s, 1 mm gap, no filler | 37.8 °C | – | – | 63 min | 7.6 % | 0.10 % | yes, and at worst-case resistance |
| bottom 0.02 g/s, 1 mm gap, RT28HC | 37.0 °C | 0.8 K cooler | 100 % | not within 3 h | 13.9 % | 0.11 % | no (slow) |
| bottom 0.02 g/s, 1 mm gap, RT31 | 35.5 °C | 2.2 K cooler | 99 % | 113 min | 13.9 % | 0.11 % | yes |
| bottom 0.02 g/s, 1 mm gap, OM35 | 35.4 °C | 2.4 K cooler | 42 % | 84 min | 14.3 % | 0.11 % | yes |
| bottom 0.02 g/s, 1 mm gap, OM35-EG | 35.4 °C | 2.4 K cooler | 42 % | 77 min | 14.3 % | 0.11 % | yes |
| bottom 0.02 g/s, 1 mm gap, RT42 | 37.5 °C | 0.3 K cooler | 0 % | 71 min | 14.1 % | 0.11 % | yes |
| bottom 0.02 g/s, 2 mm gap, no filler | 37.6 °C | – | – | 61 min | 8.2 % | 0.10 % | yes |
| bottom 0.02 g/s, 2 mm gap, RT28HC | 35.1 °C | 2.5 K cooler | 100 % | not within 3 h | 17.8 % | 0.10 % | no (slow) |
| bottom 0.02 g/s, 2 mm gap, RT31 | 34.0 °C | 3.6 K cooler | 86 % | 128 min | 17.9 % | 0.11 % | yes |
| bottom 0.02 g/s, 2 mm gap, OM35 | 34.9 °C | 2.7 K cooler | 30 % | 89 min | 18.5 % | 0.11 % | yes |
| bottom 0.02 g/s, 2 mm gap, OM35-EG | 34.8 °C | 2.8 K cooler | 29 % | 80 min | 18.5 % | 0.11 % | yes |
| bottom 0.02 g/s, 2 mm gap, RT42 | 37.2 °C | 0.4 K cooler | 0 % | 74 min | 18.2 % | 0.11 % | yes |
| bottom 0.02 g/s, 4 mm gap, no filler | 37.4 °C | – | – | 60 min | 9.5 % | 0.11 % | yes |
| bottom 0.02 g/s, 4 mm gap, RT28HC | 29.7 °C | 7.6 K cooler | 83 % | not within 3 h | 26.1 % | 0.09 % | no (slow) |
| bottom 0.02 g/s, 4 mm gap, RT31 | 32.8 °C | 4.6 K cooler | 59 % | 150 min | 26.3 % | 0.11 % | yes |
| bottom 0.02 g/s, 4 mm gap, OM35 | 34.5 °C | 2.9 K cooler | 17 % | 98 min | 27.4 % | 0.11 % | yes |
| bottom 0.02 g/s, 4 mm gap, OM35-EG | 34.3 °C | 3.1 K cooler | 16 % | 84 min | 27.4 % | 0.11 % | yes |
| bottom 0.02 g/s, 4 mm gap, RT42 | 36.7 °C | 0.6 K cooler | 0 % | 80 min | 26.9 % | 0.11 % | yes |

Here the plate alone passes (37.4–37.8 °C), so the picks have no PCM. The study shows what each melting point does:

- **RT42 (38–43 °C) never melts:** the cells never reach it. It lowers the peak by only 0.3–0.6 K, as plain thermal mass.
- **OM35 (33–37 °C) melts part-way:** 17–42 %. Going from a 1 to a 4 mm gap gains only 0.5 K, because the extra wax isn't used. The -EG version has about the same peak but is ready again 7–14 minutes sooner, since it carries heat out to the plate better.
- **RT31 (29–34 °C) takes the most:** 2.2 K lower in a 1 mm gap, where it melts right through (99 %), and 4.6 K lower in a 4 mm gap (59 % melted). Here more PCM does help, at 26 % added mass against 9.5 %.
- **RT28HC (27–29 °C) lowers the peak most** (7.6 K in a 4 mm gap) but never freezes again in time: it melts only 2–4 K above the 25 °C coolant, so the heat leaves slowly.

So pick a melting point a few kelvin above where the cells sit between peaks, and below the peak you would get without it. Then choose the gap: if the PCM melts right through, a wider gap helps; if it melts only part-way, a wider gap is dead weight.

## 3. Can PCM replace a chiller?

[`m50_pcm_no_chiller_30c.yaml`](examples/pcm/m50_pcm_no_chiller_30c.yaml): at 30 °C, a 30-minute climb at 1C (half the pack, about 60 kW), then a 3-hour rest. Sealed modules, and a cold plate at 0.02 and 0.05 g/s with and without a 15 °C chiller, with air or one of four PCMs ([results](examples/pcm/module_m50_climb_1c_30_min_30c_results.json)).

| Design | Peak | Against air | Melted at most | Ready again | Mass added | Fan, pump, chiller | Passes |
|---|---|---|---|---|---|---|---|
| sealed (no cooling), no filler | 53.9 °C | – | – | not within 3 h | 0.0 % | 0.00 % | no (hot · slow) |
| sealed (no cooling), OM35 | 37.9 °C | 16.0 K cooler | 95 % | not within 3 h | 10.3 % | 0.00 % | no (slow) |
| sealed (no cooling), RT42 | 42.0 °C | 11.9 K cooler | 62 % | not within 3 h | 10.0 % | 0.00 % | no (slow) |
| bottom 0.02 g/s, no filler | 45.1 °C | – | – | 66 min | 8.2 % | 0.14 % | no (hot) |
| bottom 0.02 g/s, OM35 | 37.1 °C | 8.0 K cooler | 72 % | 144 min | 18.5 % | 0.16 % | yes |
| bottom 0.02 g/s, RT42 | 40.5 °C | 4.5 K cooler | 29 % | 85 min | 18.2 % | 0.14 % | yes |
| bottom 0.02 g/s, RT42-EG | 40.5 °C | 4.6 K cooler | 32 % | 78 min | 18.2 % | 0.14 % | yes, and at worst-case resistance |
| bottom 0.02 g/s, chiller 15 °C, no filler | 37.3 °C | – | – | 45 min | 10.0 % | 1.30 % | yes, and at worst-case resistance |
| bottom 0.02 g/s, chiller 15 °C, OM35 | 34.8 °C | 2.5 K cooler | 16 % | 67 min | 20.3 % | 1.26 % | yes |
| bottom 0.05 g/s, no filler | 42.2 °C | – | – | 37 min | 8.2 % | 0.19 % | yes, but not at worst-case resistance (46.3 °C) |
| bottom 0.05 g/s, OM35 | 36.7 °C | 5.5 K cooler | 61 % | 83 min | 18.5 % | 0.25 % | yes |
| bottom 0.05 g/s, RT42-EG | 39.6 °C | 2.6 K cooler | 14 % | 41 min | 18.2 % | 0.20 % | yes |
| bottom 0.05 g/s, chiller 15 °C, no filler | 32.6 °C | – | – | 3 min | 10.0 % | 1.71 % | yes |

**At 0.02 g/s, yes.** The plate alone is 0.1 K over the limit. With RT42-EG it peaks at 40.5 °C, passes at worst-case resistance too, and uses 0.14 % of the energy moved, against 1.30 % for the chiller. That is the lowest-energy pick. The chiller is lighter, though (10.0 % against 18.2 % added mass), so it is the lightest and the balanced pick.

At 0.05 g/s the plate alone passes at nominal resistance but not at worst case (46.3 °C). Without any cooling, PCM keeps the peak down (OM35: 37.9 °C against 53.9 °C), but a sealed module can't give the heat back, so it isn't ready again within the rest.

The same study with a 20-minute climb at 1.5C (about 90 kW) left no design passing at worst-case resistance, with a chiller or without: the worst-case cell has 44 % more resistance, and that was too much for every design in the study.

## 4. Does it freeze again between peaks?

[`m50_pcm_repeated_peaks_30c.yaml`](examples/pcm/m50_pcm_repeated_peaks_30c.yaml): at 30 °C, three 10-minute peaks at 1C with 20-minute rests between them, no chiller ([results](examples/pcm/module_m50_three_peaks_1c_30c_results.json)). *Still melted at next peak* (`pcm_melted_at_restart`) is the most PCM still melted when a peak began.

| Design | Peak | Against air | Melted at most | Still melted at next peak | Ready again | Mass added | Fan, pump, chiller | Passes |
|---|---|---|---|---|---|---|---|---|
| sealed (no cooling), no filler | 53.2 °C | – | – | – | not within 3 h | 0.0 % | 0.00 % | no (hot · slow) |
| sealed (no cooling), OM35 | 37.7 °C | 15.4 K cooler | 91 % | 56 % | not within 3 h | 10.3 % | 0.00 % | no (slow) |
| sealed (no cooling), OM35-EG | 37.9 °C | 15.3 K cooler | 100 % | 64 % | not within 3 h | 10.3 % | 0.00 % | no (slow) |
| sealed (no cooling), RT42 | 41.8 °C | 11.3 K cooler | 59 % | 28 % | not within 3 h | 10.0 % | 0.00 % | no (slow) |
| bottom 0.02 g/s, no filler | 40.5 °C | – | – | – | 57 min | 8.2 % | 0.14 % | yes, and at worst-case resistance |
| bottom 0.02 g/s, OM35 | 36.2 °C | 4.4 K cooler | 48 % | 21 % | 116 min | 18.5 % | 0.15 % | yes |
| bottom 0.02 g/s, OM35-EG | 36.0 °C | 4.5 K cooler | 53 % | 21 % | 103 min | 18.5 % | 0.15 % | yes |
| bottom 0.02 g/s, RT42 | 39.2 °C | 1.4 K cooler | 4 % | 0 % | 67 min | 18.2 % | 0.15 % | yes |
| bottom 0.05 g/s, no filler | 38.6 °C | – | – | – | 32 min | 8.2 % | 0.23 % | yes |
| bottom 0.05 g/s, OM35 | 35.5 °C | 3.1 K cooler | 30 % | 6 % | 58 min | 18.5 % | 0.26 % | yes |
| bottom 0.05 g/s, RT42 | 37.9 °C | 0.7 K cooler | 0 % | 0 % | 37 min | 18.2 % | 0.24 % | yes |

- **A melting point further above the coolant freezes again faster.** At 0.02 g/s, OM35 (33–37 °C, 3–7 K above the 30 °C coolant) is still 21 % melted when the next peak starts; RT42 (8–13 K above) is fully frozen again, though it melted only 4 %.
- **More flow freezes it faster:** OM35 at 0.05 g/s is 6 % melted at the next peak.
- **Sealed, it doesn't freeze between peaks:** OM35 is still 56 % melted (64 % for OM35-EG), so each peak starts with less PCM left.

These peaks are light enough that the plate alone passes at 0.02 g/s (40.5 °C), so the picks have no PCM. OM35 takes 4.4 K off the peak, for 10 points more mass and twice as long to be ready again.

## What this says, for this cell and pack

- **PCM pays where it replaces something heavier or hungrier for a short peak:** here, a chiller (study 3).
- **Where more flow is available, more flow is usually lighter** (study 1).
- **Choose the melting point first, then the gap** (study 2).
- **Without enough cooling to freeze it again, PCM only delays the problem** (studies 1, 3 and 4).

These are model results for one cell, pack and set of duties. The PCM's properties come from its sources (the table above), with the gaps assumed fully filled and in perfect contact with the cans.
