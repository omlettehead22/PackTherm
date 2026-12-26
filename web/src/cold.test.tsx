// v0.11.1: a cold study's results: the heater, warming and warm-up time on the pick cards and in the table,
// and none of it for a warm study's results.
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import coldDoc from "../../docs/examples/cold/module_30t_roadtrip_130kmh_15to10_m10c_results.json";
import warmDoc from "../../docs/examples/module_m50_roadtrip_130kmh_35c_results.json";
import { brakingBackText, brakingRefusedText, hasBraking, heaterText, isCold, warmAfterText, warmingText } from "./cold";
import commuteDoc from "../../docs/examples/cold/module_30t_wltc3_m10c_results.json";
import { Results } from "./components/Results";
import type { Design, Results as ResultsDoc } from "./types";

const cold = coldDoc as unknown as ResultsDoc;
const warm = warmDoc as unknown as ResultsDoc;

const show = (r: ResultsDoc) =>
  render(
    <Results source={{ kind: "server", id: "abc", finished: 1.7e9, keepH: 24 }} results={r} onEdit={() => {}} onNew={() => {}} />,
  );
const heads = () =>
  within(screen.getByRole("region", { name: "Every design" }))
    .getAllByRole("columnheader")
    .map((h) => h.textContent ?? "");

describe("cold formatting", () => {
  const d = (o: Record<string, unknown>) => o as unknown as Design;
  it("words the heater, the warming and the warm-up", () => {
    expect(heaterText(d({ heater_kW: 3 }))).toBe("3 kW");
    expect(heaterText(d({ heater_kW: 0 }))).toBe("None");
    expect(warmingText(d({ heating_kWh: 0.534, heating_grid_kWh: 0.2 }))).toBe("0.53 kWh (0.20 from the grid)");
    expect(warmingText(d({ heating_kWh: 0.5, heating_grid_kWh: 0 }))).toBe("0.50 kWh");
    expect(warmingText(d({ heating_kWh: 0 }))).toBeNull();
    expect(warmAfterText(d({ warm_min: 10.6 }))).toBe("11 min");
    expect(warmAfterText(d({ warm_min: null }))).toBe("never");
    expect(brakingRefusedText(d({ regen_lost_kWh: 2.4071, charge_held_min: 21.9 }))).toBe("22 min, 2.41 kWh");
    expect(brakingRefusedText(d({ regen_lost_kWh: 0, charge_held_min: 5 }))).toBeNull();
  });
  it("tells a cold study's results from a warm one's", () => {
    expect(isCold(cold)).toBe(true);
    expect(isCold(warm)).toBe(false);
    // results from before 0.11.1 have no heater column: never cold, whatever the ambient
    const old = { ...cold, designs: cold.designs.map(({ heater_kW: _h, ...rest }) => rest as Design) };
    expect(isCold(old)).toBe(false);
  });
});

describe("a cold study on the results screen", () => {
  it("gives each pick's heater and warm-up on its card", () => {
    show(cold);
    const cards = within(screen.getByRole("region", { name: "Recommended designs" })).getAllByRole("article");
    expect(cards.length).toBeGreaterThan(0);
    for (const card of cards) {
      const p = cold.picks.find((q) => q.design === within(card).getByRole("heading").textContent)!;
      expect(within(card).getByText("Heater").nextSibling?.textContent).toBe(heaterText(p));
      expect(within(card).getByText("Warm after").nextSibling?.textContent).toBe(warmAfterText(p));
      const w = warmingText(p);
      if (w === null) expect(within(card).queryByText("Warming")).toBeNull();
      else expect(within(card).getByText("Warming").nextSibling?.textContent).toBe(w);
    }
  });

  it("adds the heater, warm-up and warming columns to the table", () => {
    show(cold);
    const h = heads();
    for (const name of ["Heater", "Warm after", "Warming"]) expect(h.some((x) => x.startsWith(name))).toBe(true);
  });

  it("shows none of it for a warm study", () => {
    show(warm);
    expect(screen.queryByText("Warm after")).toBeNull();
    expect(heads().some((x) => x.startsWith("Heater"))).toBe(false);
  });

  it("says how much braking a cold commute refused, instead of a charge held back", () => {
    show(commuteDoc as unknown as ResultsDoc);
    const card = within(screen.getByRole("region", { name: "Recommended designs" })).getAllByRole("article")[0];
    const p = (commuteDoc as unknown as ResultsDoc).picks[0];
    expect(within(card).getByText("Braking refused").nextSibling?.textContent).toBe(brakingRefusedText(p));
    expect(within(card).queryByText("Charge held back")).toBeNull();
  });

  it("gives the braking taken back on the cards and in the table, for a drive with braking only", () => {
    const doc = commuteDoc as unknown as ResultsDoc;
    expect(brakingBackText({ regen_in_kWh: 2.208, regen_recovered_pct: 82.2 } as unknown as Design)).toBe("2.21 kWh (82 %)");
    expect(brakingBackText({ regen_in_kWh: 0 } as unknown as Design)).toBeNull();
    expect(hasBraking(doc.designs)).toBe(true);
    expect(hasBraking(cold.designs)).toBe(false); // the cold morning: a road trip, no braking
    show(doc);
    for (const card of within(screen.getByRole("region", { name: "Recommended designs" })).getAllByRole("article")) {
      const p = doc.picks.find((q) => q.design === within(card).getByRole("heading").textContent)!;
      expect(within(card).getByText("Braking taken back").nextSibling?.textContent).toBe(brakingBackText(p));
    }
    expect(heads().some((x) => x.startsWith("Braking back"))).toBe(true);
  });
});
