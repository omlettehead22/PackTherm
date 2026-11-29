// How far along the study bar is drawn (v0.6.18.1): never backwards, and moving between reports.
import type { RunProgress } from "./engine/browser";

/** Shares of the bar: the engine loading (drawn as a sliding block), the designs, the worst-case re-check. */
export const LOADED = 0.05;
export const DESIGNS_END = 0.9;

/**
 * The share of the bar to draw, or null while the engine loads (its length is unknown).
 * sinceS: seconds since the last report. Between reports, designs creep on at the pace measured so far,
 * never past those in progress (one per worker), so the bar doesn't sit still for a batch of slow ones.
 */
export function barShare(p: RunProgress | null, sinceS = 0): number | null {
  if (!p || p.stage === "loading") return null;
  const total = Math.max(p.total, 1);
  if (p.stage === "re-check") return DESIGNS_END + (1 - DESIGNS_END) * Math.min(p.done / total, 1);
  let creep = 0;
  const left = total - p.done;
  if (p.done > 0 && left > 0 && p.etaS !== undefined && p.etaS > 0) {
    const perS = p.etaS / left; // the pool's time per design so far
    const inFlight = Math.min(p.workers ?? 1, left);
    creep = Math.min(sinceS / perS, 0.9 * inFlight);
  }
  return LOADED + (DESIGNS_END - LOADED) * Math.min((p.done + creep) / total, 1);
}
