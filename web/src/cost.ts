// v0.11.0: the cost columns of a design (packtherm.cost). Every cost is a low-high range in pounds;
// results files written before 0.11.0 have none, and these return null for them.
import type { Design } from "./types";

const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

/** Round a pound figure for display: whole pounds, thousands separated. */
export const pounds = (v: number) => `£${Math.round(v).toLocaleString("en-GB")}`;

/** "£61–240" for a range, "£61" when both ends agree, null when the design has no cost. */
export function costRange(d: Design, stem: "cost" | "running" | "lifetime_cost"): string | null {
  const lo = num(d[`${stem}_low_gbp`]);
  const hi = num(d[`${stem}_high_gbp`]);
  if (lo === null || hi === null) return null;
  if (Math.round(lo) === Math.round(hi)) return pounds(lo);
  return `${pounds(lo)}–${Math.round(hi).toLocaleString("en-GB")}`;
}

/** Does this results file have costs? (0.11.0 or later.) */
export const hasCosts = (designs: Design[]) => designs.some((d) => num(d.cost_gbp) !== null);
