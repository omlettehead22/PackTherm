// v0.11.0: costs on the results screen (pick cards, the table, the chart's cost axis), and results
// files from before 0.11.0, which have none.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import roadtrip from "../../docs/examples/module_m50_roadtrip_130kmh_35c_results.json";
import { costFront, frontOf } from "./chart/TradeoffChart";
import { Results } from "./components/Results";
import { costRange, hasCosts, pounds } from "./cost";
import type { Design, Results as ResultsDoc } from "./types";

const doc = roadtrip as unknown as ResultsDoc;
const COST_KEY = /^(cost_|running_|lifetime_cost)/;
const strip = <T extends Design>(d: T): T => Object.fromEntries(Object.entries(d).filter(([k]) => !COST_KEY.test(k))) as T;
const old: ResultsDoc = { ...doc, designs: doc.designs.map(strip), picks: doc.picks.map(strip) };

const show = (r: ResultsDoc) =>
  render(
    <Results
      source={{ kind: "server", id: "abc", finished: 1.7e9, keepH: 24 }}
      results={r}
      onEdit={() => {}}
      onNew={() => {}}
    />,
  );
const table = () => within(screen.getByRole("region", { name: "Every design" })).getByRole("table");

describe("cost formatting", () => {
  const d = (lo: number | null, hi: number | null) => ({ cost_low_gbp: lo, cost_high_gbp: hi }) as unknown as Design;
  it("shows a range in whole pounds, one figure when the ends agree, nothing without a cost", () => {
    expect(costRange(d(61.2, 1240.4), "cost")).toBe("£61–1,240");
    expect(costRange(d(40, 40.2), "cost")).toBe("£40");
    expect(costRange(d(null, null), "cost")).toBeNull();
    expect(pounds(1234.5)).toBe("£1,235");
  });
  it("knows a results file with costs from one without", () => {
    expect(hasCosts(doc.designs)).toBe(true);
    expect(hasCosts(old.designs)).toBe(false);
  });
});

describe("the cost front", () => {
  it("keeps the feasible designs no other beats on both axes", () => {
    const pts = [
      { x: 1, y: 5, feasible: true },
      { x: 2, y: 3, feasible: true },
      { x: 3, y: 4, feasible: true }, // beaten by the second
      { x: 0.5, y: 1, feasible: false }, // fails, so not on the front
      { x: 4, y: 1, feasible: true },
    ];
    expect([...frontOf(pts)].sort()).toEqual([0, 1, 4]);
  });

  it("leaves out designs that failed the worst-case re-check, as the study's own front does", () => {
    const front = costFront(doc.designs).map((d) => d.design);
    expect(doc.designs.some((d) => d.fragile && d.feasible)).toBe(true); // the road trip has some
    for (const d of doc.designs.filter((x) => front.includes(x.design))) {
      expect(d.feasible).toBe(true);
      expect(d.fragile).not.toBe(true);
    }
    // the cheapest air design and the balanced ribbon are on it
    expect(front).toContain("air 0.15 g/s, no filler");
    expect(front).toContain("ribbon 0.05 g/s, 3.5 mm gap, no filler");
    expect(front).not.toContain("ribbon 0.02 g/s, 3.5 mm gap, no filler");
  });
});

describe("costs on the results screen", () => {
  it("puts each pick's parts and lifetime cost on its card", () => {
    show(doc);
    const cards = within(screen.getByRole("region", { name: "Recommended designs" })).getAllByRole("article");
    for (const card of cards) {
      const title = within(card).getByRole("heading").textContent;
      const p = doc.picks.find((q) => q.design === title)!;
      expect(within(card).getByText("Parts per pack").nextSibling?.textContent).toBe(costRange(p, "cost"));
      expect(within(card).getByText(/yr of running$/).nextSibling?.textContent).toBe(costRange(p, "lifetime_cost"));
    }
  });

  it("adds sortable cost columns to the table, sorted by the middle of the range", async () => {
    show(doc);
    const user = userEvent.setup();
    await user.click(within(table()).getByRole("button", { name: /^Parts/ }));
    const rows = within(table()).getAllByRole("row").slice(1);
    const names = rows.map((r) => within(r).getByRole("rowheader").textContent!.replace(/^\d+\s*/, "").trim());
    const mids = names.map((n) => doc.designs.find((d) => d.design === n)!.cost_gbp as number);
    expect(mids).toEqual([...mids].sort((a, b) => a - b));
    const d0 = doc.designs.find((d) => d.design === names[names.length - 1])!;
    expect(within(rows[rows.length - 1]).getByText(costRange(d0, "cost")!.replace("£", ""))).toBeTruthy();
  });

  it("switches the chart across to the parts cost", async () => {
    show(doc);
    const user = userEvent.setup();
    const axis = screen.getByRole("radiogroup", { name: "Across the chart" });
    expect(screen.getByText(/Mass added per cell/)).toBeTruthy();
    await user.click(within(axis).getByText("Parts cost"));
    expect(screen.getByText(/Cooling parts per pack, £/)).toBeTruthy();
    expect(screen.queryByText(/Mass added per cell/)).toBeNull();
  });

  it("shows no cost anywhere for a results file from before 0.11.0", () => {
    show(old);
    expect(screen.queryByRole("radiogroup", { name: "Across the chart" })).toBeNull();
    expect(screen.queryByText("Parts per pack")).toBeNull();
    expect(within(table()).queryByRole("button", { name: /^Parts/ })).toBeNull();
  });
});
