# Stationary storage (v0.8.1)

PackTherm started with EV duties. From v0.8.1 it also has two stationary storage duties, for the LFP cells first: peak shaving and plain daily cycling ([STUDY_FILES.md](STUDY_FILES.md#duty) has their keys).

## The duties

- **Peak shaving** (`type: peak_shaving`) is shaped after the three peak-shaving cycles of the US DOE energy-storage performance protocol (PNNL-22010 Rev. 2 / SAND2016-3078 R, April 2016, section 5.3.1): a discharge window of 6, 4 or 2 hours (cycles A, B and C) from 13:00, 14:00 or 15:00, held for the whole window, and a recharge over 12 hours. It is built from the protocol's description, not its data, and simplified:
  - constant current, not constant power: close on LFP's flat voltage;
  - one discharge a day (the protocol splits it with a standby);
  - ASSUMPTION: each day starts full at 08:00 and recharges from 20:00 to 08:00.
- **Daily cycling** (`type: daily`): once or twice a day, a discharge across the SOC window at `c_rate`, a rest, a charge back and a rest.
- Both run for `days` days back to back (3 by default), from full, so the stack settles into its daily rhythm; the peak and spread are the worst over all of them.
- **The flows.** The default air and coolant flows were chosen for EV duties at about 1C and above. A storage duty scales them by its RMS current against 1C, down to a tenth of them (peak shaving A over 90 % of the window: 0.092C, so a tenth), and says so in the notes.
- **Not built in: frequency regulation.** The protocol's regulation signal comes from a grid operator's control signal; a measured signal can be given as a `segments` duty.

## Example: the 280 Ah LFP peak shaving at 30 °C

[`lfp280_peak_shaving_30c.yaml`](examples/storage/lfp280_peak_shaving_30c.yaml): the fitted 280 Ah LFP cell (`LFP280`) in a stack with 2 mm gaps, cycle A over 5–95 % for three days, in a container held at 30 °C (ASSUMPTION: the warm end of what its air conditioning holds). The flat cells' default ways of cooling, with nothing or a foam pad in the gaps. Limits: 45 °C, 5 K across a cell, ready again within 3 hours ([results](examples/storage/module_lfp280_peak_shaving_a_3d_30c_results.json), [trade-off](examples/storage/module_lfp280_peak_shaving_a_3d_30c_tradeoff.png)).

| Design | Peak | Across the cell | Ready again | Mass added | Fan, pump, chiller | Capacity after 8 years | Passes |
|---|---|---|---|---|---|---|---|
| sealed (no cooling), no filler | 62.2 °C | 0.5 K | not within 3 h | 0.0 % | 0.00 % | 77.9 % | no (hot, slow, not charged) |
| sealed (no cooling), FOAM | 62.2 °C | 0.5 K | not within 3 h | 0.4 % | 0.00 % | 77.9 % | no (hot, slow, not charged) |
| air 0.8 g/s, no filler | 36.1 °C | 1.1 K | 94 min | 1.2 % | 0.14 % | 84.3 % | yes |
| air 1.6 g/s, no filler | 35.0 °C | 1.3 K | 20 min | 1.2 % | 0.84 % | 84.5 % | yes |
| air 3.2 g/s, no filler | 34.2 °C | 1.5 K | 0 min | 1.2 % | 5.55 % | 84.6 % | yes |
| bottom 0.11 g/s, no filler | 38.1 °C | 1.0 K | not within 3 h | 3.3 % | 0.04 % | 83.9 % | no (slow) |
| bottom 0.11 g/s, FOAM | 38.1 °C | 1.0 K | not within 3 h | 3.7 % | 0.04 % | 83.9 % | no (slow) |
| bottom 0.11 g/s, chiller 15 °C, no filler | 30.0 °C | 1.8 K | 0 min | 4.5 % | 1.70 % | 87.0 % | yes |
| bottom 0.11 g/s, chiller 15 °C, FOAM | 30.0 °C | 1.8 K | 0 min | 4.9 % | 1.70 % | 87.0 % | yes |
| bottom 0.27 g/s, no filler | 36.2 °C | 1.5 K | 96 min | 3.3 % | 0.04 % | 84.3 % | yes |
| bottom 0.27 g/s, FOAM | 36.2 °C | 1.5 K | 96 min | 3.7 % | 0.04 % | 84.3 % | yes |
| bottom 0.27 g/s, chiller 15 °C, no filler | 30.0 °C | 3.3 K | 0 min | 4.5 % | 1.80 % | 87.3 % | yes |
| bottom 0.27 g/s, chiller 15 °C, FOAM | 30.0 °C | 3.3 K | 0 min | 4.9 % | 1.80 % | 87.3 % | yes |
| fins 0.11 g/s, no filler | 37.9 °C | 1.0 K | not within 3 h | 6.4 % | 0.04 % | 83.9 % | no (slow) |
| fins 0.11 g/s, chiller 15 °C, no filler | 30.0 °C | 1.6 K | 0 min | 7.6 % | 1.70 % | 87.0 % | yes |
| fins 0.27 g/s, no filler | 36.1 °C | 1.4 K | 92 min | 6.4 % | 0.04 % | 84.3 % | yes |
| fins 0.27 g/s, chiller 15 °C, no filler | 30.0 °C | 3.1 K | 0 min | 7.6 % | 1.81 % | 87.3 % | yes |

- **Sealed, it overheats over the days.** A 280 Ah cell discharging at 0.15C makes about a watt, but inside a sealed stack it has nowhere to put it: three days take it to 62 °C. Above 45 °C its charge map holds the charge to 0.2C, then 0.1C, and above 55 °C stops it (v0.7.4), so it never takes its charge back: 90 % of the capacity is left uncharged.
- **A little cooling is enough.** Every cooled design stays under 39 °C; the cell is no more than 3.3 K warmer in one place than another. The picks: lightest and balanced, air at 0.8 g/s per cell (36.1 °C, 1.2 % mass, 0.14 % of the energy for the fan; 0.08 % up to v0.14.0, which gave a gentle duty an EV pack's large ducts for nothing); lowest energy, the cold plate at 0.27 g/s (36.2 °C, 3.3 % mass, 0.04 %). Both pass at worst-case resistance, the air down to 0.62 g/s and the plate down to 0.20 g/s (v0.7.5). Before v0.9.2 the lightest was air at 1.6 g/s: the cell then took the wound cells' 0.35 W/m K across its layers, and with the measured 0.91 [Zhang2024] air on its faces cools it better and it is ready again sooner (94 min at 0.8 g/s, was 161), while a plate under it runs 0.5 K warmer (19.4 W/m K up its height, was 31; [FLAT_CELLS.md](FLAT_CELLS.md)).
- **What fails is being ready again within 3 hours.** The plate at 0.11 g/s peaks at 38.1 °C but takes longer than 3 hours to come back to the room after the discharge. That limit was set for EV duties; for peak shaving, with the next discharge a day away, it is stricter than it needs to be. Set `recovery_max_min` to suit (the evening's recharge starts 1 to 3 hours after the discharge ends).
- **A chiller buys battery life.** At 15 °C a chiller holds the cells at the room's 30 °C and leaves 87 % of the capacity after 8 years against 84 %, for 1.7–1.8 % of the energy moved. Fins and foam pads change nothing worth having here.
- **ASSUMPTION** (from the results): the battery life column uses BLAST-Lite's Sony-Murata 3 Ah 26650 LFP ageing model as a stand-in; the warnings say where the cell goes beyond its fitted tests (sealed only).
