// v0.11.1: the cold. A study colder than its warm-to temperature keeps its heat and tries heaters
// (docs/COLD.md); its results carry each design's heater and warming. Results files from before 0.11.1
// have neither, and count as warm here.
import type { Design, Json, Results } from "./types";

const num = (v: Json | undefined): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

/** Is this a cold study's results (0.11.1 or later, ambient below heat_to_C)? */
export function isCold(r: Results): boolean {
  const amb = num(r.study.ambient_C) ?? 25;
  const opts = r.study.options;
  const heatTo = (opts && typeof opts === "object" && !Array.isArray(opts) ? num(opts.heat_to_C) : null) ?? 10;
  return amb < heatTo && r.designs.some((d) => "heater_kW" in d);
}

/** "3 kW" or "None". */
export const heaterText = (d: Design) => {
  const kW = num(d.heater_kW) ?? 0;
  return kW > 0 ? `${+kW.toFixed(2)} kW` : "None";
};

/** "0.53 kWh (0.20 from the grid)", or null without warming. */
export function warmingText(d: Design): string | null {
  const all = num(d.heating_kWh);
  if (all === null || all <= 0) return null;
  const grid = num(d.heating_grid_kWh) ?? 0;
  return `${all.toFixed(2)} kWh` + (grid > 0 ? ` (${grid.toFixed(2)} from the grid)` : "");
}

/** Minutes until the cells were warm, "never" if they weren't during the run. */
export const warmAfterText = (d: Design) => {
  const m = num(d.warm_min);
  return m === null ? "never" : `${m.toFixed(0)} min`;
};

/** "22 min, 2.41 kWh" of braking the charge map refused (v0.11.2), or null if none was. */
export function brakingRefusedText(d: Design): string | null {
  const kWh = num(d.regen_lost_kWh);
  if (kWh === null || kWh <= 0) return null;
  const m = num(d.charge_held_min) ?? 0;
  return `${m.toFixed(0)} min, ${kWh.toFixed(2)} kWh`;
}

/** "1.23 kWh (52 %)": braking the pack took back and its share of what the drive offered (v0.11.3); null
 *  for a duty without braking, or results from before 0.11.3. */
export function brakingBackText(d: Design): string | null {
  const got = num(d.regen_in_kWh);
  const pct = num(d.regen_recovered_pct);
  if (got === null || pct === null) return null;
  return `${got.toFixed(2)} kWh (${pct.toFixed(0)} %)`;
}

/** Do these results have braking to report (a braking duty, 0.11.3 or later)? */
export const hasBraking = (designs: Design[]) => designs.some((d) => num(d.regen_recovered_pct) !== null);
