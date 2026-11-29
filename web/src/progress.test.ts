import { describe, expect, it } from "vitest";
import { barShare, DESIGNS_END, LOADED } from "./progress";

describe("the study bar", () => {
  it("has no length while the engine loads, then starts past the loading share, not back at 0", () => {
    expect(barShare(null)).toBeNull();
    expect(barShare({ stage: "loading", workers: 4 })).toBeNull();
    expect(barShare({ stage: "designs", done: 0, total: 39, workers: 4 })).toBeCloseTo(LOADED);
  });

  it("fills the designs' share by designs done, and the re-check the rest", () => {
    expect(barShare({ stage: "designs", done: 39, total: 39, etaS: 0, workers: 4 })).toBeCloseTo(DESIGNS_END);
    expect(barShare({ stage: "re-check", done: 0, total: 3 })).toBeCloseTo(DESIGNS_END);
    expect(barShare({ stage: "re-check", done: 3, total: 3 })).toBeCloseTo(1);
  });

  it("creeps between reports at the pace so far, never past the designs in progress", () => {
    // 8 of 39 done, 31 left in about 62 s: 2 s a design across the pool of 4.
    const p = { stage: "designs" as const, done: 8, total: 39, etaS: 62, workers: 4 };
    const at = (s: number) => barShare(p, s) as number;
    const per = (DESIGNS_END - LOADED) / 39;
    expect(at(0)).toBeCloseTo(LOADED + 8 * per);
    expect(at(2)).toBeCloseTo(LOADED + 9 * per); // one design's time: one design's share
    expect(at(1000)).toBeCloseTo(LOADED + (8 + 0.9 * 4) * per); // capped short of the 4 in progress
    expect(at(1000)).toBeLessThan(LOADED + 12 * per);
  });
});
