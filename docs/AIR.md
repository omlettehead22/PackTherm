# Air cooling: the path the air takes (v0.14.1)

How well air cools a pack, what its fan uses and the space it needs all follow from one thing: the path the air takes through the cells.

## What was wrong up to v0.14.0

The model used 30 W/m²K and 200 Pa for 0.3 g/s of air per cell. Each number is reasonable. They belong to different packs:

- **30 W/m²K** is what air does when each stream crosses **one** row of cells.
- **200 Pa** is what it takes to push it past about **six** rows, where it moves six times faster and cools about four times better.

So air got the weak cooling of one pack and the fan bill of the other. On the hot road trip that made it need twice the flow, at ten times the energy.

## The model now

**Past the cells.** Each stream crosses `air_rows` rows (4 by default), so it carries that many cells' air. Its speed in the gap sets both the heat transfer and the pressure drop, by Zukauskas's correlations for banks of cylinders. For an LG M50 with 2 mm gaps, at 0.3 g/s per cell and 25 °C:

| Rows crossed | Air speed | Heat transfer | Pressure drop past the cells | In the ducts | Fan per cell |
|---|---|---|---|---|---|
| 1 | 1.8 m/s | 27 W/m²K | 1 Pa | 88 Pa | 76 mW |
| 2 | 3.6 m/s | 49 W/m²K | 9 Pa | 88 Pa | 83 mW |
| **4** | 7.2 m/s | 87 W/m²K | 65 Pa | 88 Pa | 130 mW |
| 6 | 10.9 m/s | 118 W/m²K | 203 Pa | 88 Pa | 247 mW |
| *up to v0.14.0* | | *30 W/m²K* | *200 Pa in all* | | *169 mW* |

The heat transfer is the mean over the rows. The first row gets less (about two thirds of the rest) and the hottest cell, at the end of the stream, a little more.

**Why 4 rows.** The cells then take about as much pressure as the ducts. With much less, the air would favour the streams nearest the fan. PackTherm doesn't model that uneven sharing, so be wary of one or two rows.

**In the ducts.** ASSUMPTIONS: sized for 10 m/s at 0.3 g/s per cell (`air_duct_speed_m_s`), losing 1.5 velocity heads at the entry, bends and exit. The loss grows with flow squared. For a flat cell the flow scales with its energy, and for a storage duty with its default flows.

**The space.** A tapered supply and return run beside the cells, along ten of them. At 10 m/s they add 24 % of an M50's volume. The fan and any ducting outside the modules aren't counted.

**Flat cells** keep their own model past the cells (a flat duct along each face). Only the ducts are new for them.

## How it was checked

**A flow simulation at the cans' own spacing.** The correlations were measured on banks with more room between the cylinders (pitch 1.25 diameters and up; cans at 2 mm are at 1.1). So air through eight and four rows was simulated in detail: OpenFOAM, 2D, laminar, time-dependent, one gap wide and periodic.

| Case | Speed | Heat transfer: simulated → model | Pressure drop: simulated → model |
|---|---|---|---|
| LG M50, 2 mm gaps, 8 rows | 1.8 m/s | 48 → 42 W/m²K | 14.9 → 11.0 Pa |
| the same, half the speed | 0.9 m/s | 37 → 27 W/m²K | 5.3 → 3.2 Pa |
| LG M50, 3.6 mm gaps | 0.8 m/s | 30 → 26 W/m²K | 2.8 → 2.7 Pa |
| 32 mm cans, 2 mm gaps, 4 rows | 2.5 m/s | 42 → 40 W/m²K | 14.7 → 8.9 Pa |
| 21 mm cans, 10.5 mm gaps (inside the correlations' range) | 1.8 m/s | 39 → 42 W/m²K | 7.6 → 8.3 Pa |

- **Where the correlations apply, the two agree** within 6 % for heat and 9 % for pressure.
- **At the cans' spacing the model is cautious on heat** (5–25 % low) **and low on pressure** (3–40 %). The ducts take more than that part of the pressure at these speeds.
- **A finer mesh** (0.16 mm against 0.25) changes the heat transfer by 2–4 %.
- **Limits.** This is finer physics, not a measurement. It was run up to 2.5 m/s. At the 3.6 m/s and more that four rows need, the air turns turbulent, which a 2D laminar simulation can't follow, so there the model rests on the correlations alone.

## Does the answer depend on the path?

The M50 on the hot road trip, air designs only, with other paths. Each row is the lightest air design that also passes at worst-case resistance, from flows of 0.1 to 0.45 g/s:

| Rows | Duct speed | Air needed | Hottest cell | Fan energy | Volume added |
|---|---|---|---|---|---|
| 1 | 10 m/s | 0.2 g/s | 42.3 °C | 0.27 % | 56 % |
| 2 | 10 m/s | 0.15 g/s | 41.5 °C | 0.12 % | 56 % |
| 3 | 10 m/s | 0.1 g/s | 42.5 °C | 0.05 % | 56 % |
| **4** | **10 m/s** | 0.1 g/s | 42.0 °C | 0.06 % | 56 % |
| 6 | 10 m/s | 0.1 g/s | 41.6 °C | 0.12 % | 56 % |
| 4 | 5 m/s | 0.1 g/s | 42.0 °C | 0.04 % | 80 % |
| 4 | 15 m/s | 0.1 g/s | 42.0 °C | 0.10 % | 48 % |

**The size of the fan bill depends on the path; the conclusion doesn't.** Every path has a design that passes on 0.04–0.27 % of the energy, where v0.14.0 said 1.91 %. What the path does decide is the space.

## Files

- [`validation/check_air_flow.py`](../validation/check_air_flow.py) compares the model with the simulation ([results](../validation/air_flow_checks.json)).
- [`validation/air_bank_cfd.py`](../validation/air_bank_cfd.py) is the simulation. It needs OpenFOAM and gmsh; its results are in [`air_bank_cfd.json`](../validation/air_bank_cfd.json).
- [`validation/air_path_sweep.csv`](../validation/air_path_sweep.csv) holds the other paths.
