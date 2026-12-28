import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { HowSure, isRoadTripExample, sureWords } from "./components/HowSure";
import data from "./generated/uncertainty.json";
import presets from "./generated/presets.json";

describe("how sure the picks are (v0.13.1)", () => {
  it("gives every pick its shares, and what they mean", () => {
    render(<HowSure />);
    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(data.picks.length);
    data.picks.forEach((p, i) => {
      expect(rows[i].textContent).toContain(p.design);
      expect(rows[i].textContent).toContain(`${Math.round(p.pass_pct)} %`);
      expect(rows[i].textContent).toContain(sureWords(p));
    });
  });

  it("calls a fragile pick fragile, one at the cut-off on the edge, and a solid one solid", () => {
    const words = Object.fromEntries(data.picks.map((p) => [p.pick, sureWords(p)]));
    expect(words.lowest_energy).toMatch(/^Not dependable: it fails 37 % of the draws, mostly slow to recover/);
    expect(words.lightest).toMatch(/^Holds up/);
    expect(words.balanced).toMatch(/^It passes, but air 0.15 g\/s, no filler is the pick more often \(75 %/);
    const often = { ...data.picks[0], wins_pct: 60 };
    expect(sureWords(often)).toMatch(/^It is the pick more often than any other/);
    const edge = { ...data.picks[0], pass_pct: data.min_pass_pct };
    expect(sureWords(edge)).toMatch(/^On the edge/);
  });

  it("shows with the example's own results, however the study was written, and no other's", () => {
    const study = { ...data.study, name: "my trip", mode: "fast" };
    expect(isRoadTripExample(study)).toBe(true);
    const reversed = Object.fromEntries(Object.entries(study.duty).reverse());
    expect(isRoadTripExample({ ...study, duty: reversed })).toBe(true);
    expect(isRoadTripExample({ ...study, ambient_C: 30 })).toBe(false);
    expect(isRoadTripExample({ ...study, duty: { ...study.duty, speed_kmh: 110 } })).toBe(false);
    expect(presets.some((p) => p.label === "Hot motorway road trip")).toBe(true);
  });
});
