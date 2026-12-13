import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { PickInside } from "./components/PickInside";
import fixture from "./test-picks.json";
import type { Pick } from "./types";

// Two picks from a small M50 study (packtherm run, v0.9.1), their traces thinned.
const picks = fixture as unknown as Pick[];

describe("inside the picks (v0.9.1)", () => {
  it("shows each pick's run over time and its field at the peak, one pick at a time", async () => {
    const { container } = render(<PickInside picks={picks} limitC={45} ambientC={25} />);
    expect(screen.getByRole("heading", { name: "Inside the picks" })).toBeTruthy();
    expect(screen.getByText("Temperatures over the duty")).toBeTruthy();
    expect(screen.getByText("limit 45 °C")).toBeTruthy();
    expect(screen.getByText(/^Across the cell at its hottest/)).toBeTruthy();
    // the first pick is air: its field is a line across the radius
    expect(screen.getByText("Air at the cell")).toBeTruthy();
    await userEvent.setup().click(screen.getByText("Lowest energy"));
    expect(screen.getByRole("heading", { name: picks[1].design })).toBeTruthy();
    expect(screen.getByText("Phase-change material melted")).toBeTruthy();
    // the ribbon's field is a grid: hovering a point names its temperature and place
    const rects = container.querySelectorAll("svg[role=img]");
    const grid = rects[rects.length - 1].querySelectorAll("rect");
    fireEvent.mouseEnter(grid[3]);
    expect(screen.getByText("Angle")).toBeTruthy();
  });

  it("is absent for results files from before v0.9.1", () => {
    const old = picks.map(({ trace: _t, ...p }) => p) as Pick[];
    const { container } = render(<PickInside picks={old} limitC={45} ambientC={25} />);
    expect(container.innerHTML).toBe("");
  });

  it("names a design's tab after every pick it is, though only the first carries its run (v0.10.2)", () => {
    const [a, b] = picks;
    const shared = [a, { ...b, design: a.design, trace: undefined }, b] as unknown as Pick[];
    render(<PickInside picks={shared} limitC={45} ambientC={25} />);
    const labels = screen.getByRole("radiogroup", { name: "Pick" }).querySelectorAll("label");
    expect(labels).toHaveLength(2); // two designs, two tabs
    expect(labels[0].textContent).toMatch(/Lightest.*Lowest energy/); // the second pick joined the first's tab
  });
});
