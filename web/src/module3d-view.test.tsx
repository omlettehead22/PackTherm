import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Module3D } from "./components/Module3D";
import type { ModuleGeometry } from "./module3d/layout";
import type { Pick } from "./types";

const geometry: ModuleGeometry = {
  shape: "can",
  diameter_mm: 21.1,
  height_mm: 70.15,
  packing: "hex",
  gap_mm: 2,
  pitch_mm: 23.1,
  filler: null,
  cooling: { topology: "bottom", plate_mm: 6.5, bond_mm: 0.5 },
  flows: true,
  edge_cells: true,
};
const pick = {
  design: "bottom 0.05 g/s, no filler",
  pick: "lightest",
  T_peak_C: 41.2,
  T_peak_interior_C: 41.2,
  T_peak_inlet_C: 36,
  T_peak_edge_outlet_C: 39,
  T_peak_edge_inlet_C: 35,
} as unknown as Pick;

describe("the module in 3D (v0.10)", () => {
  it("says what is modelled, and falls back to a table without WebGL", async () => {
    render(<Module3D pick={pick} geometry={geometry} trace={null} />);
    expect(screen.getByText(/models one cell's share at four places/)).toBeTruthy();
    expect(await screen.findByText(/can't draw the 3D view/)).toBeTruthy();
    const table = screen.getByRole("table");
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(24);
    expect(within(table).getAllByText(/^modelled:/)).toHaveLength(8);
    expect(within(table).getAllByText("modelled: interior cell at the outlet")).toHaveLength(2); // rows 2 and 3
    expect(screen.getByRole("img").getAttribute("aria-label")).toMatch(/24 cells drawn, 8 of them at a modelled place; peaks from 35.0 °C to 41.2 °C/);
    expect(screen.getByText(/The cells as a table/).closest("details")!.open).toBe(true);
  });

  it("says when a pick has no temperatures, rather than blaming the browser", async () => {
    const none = { design: "x", pick: "lightest" } as unknown as Pick;
    render(<Module3D pick={none} geometry={geometry} trace={null} />);
    expect(await screen.findByText(/no temperatures to show in 3D/)).toBeTruthy();
    expect(screen.queryByText(/can't draw/)).toBeNull();
  });

  it("draws nothing from a geometry it can't use (cut short or edited)", () => {
    const { container } = render(
      <Module3D pick={pick} geometry={{ ...geometry, diameter_mm: undefined } as unknown as ModuleGeometry} trace={null} />,
    );
    expect(container.textContent).toBe("");
    const bad = render(<Module3D pick={pick} geometry={{ ...geometry, height_mm: Number.NaN }} trace={null} />);
    expect(bad.container.textContent).toBe("");
  });

  it("keeps a failure inside the view from taking the results page down", () => {
    const quiet = vi.spyOn(console, "error").mockImplementation(() => {});
    // a pick whose peaks can't be read as an object at all
    render(<Module3D pick={null as unknown as Pick} geometry={geometry} trace={null} />);
    expect(screen.getByText(/couldn't be shown for this pick; its charts below are unaffected/)).toBeTruthy();
    quiet.mockRestore();
  });

  it("tests for WebGL once, not on every pick", async () => {
    const { webglAvailable } = await import("./module3d/scene");
    const made = vi.spyOn(document, "createElement");
    webglAvailable();
    webglAvailable();
    webglAvailable();
    expect(made.mock.calls.filter(([t]) => t === "canvas").length).toBeLessThanOrEqual(1);
    made.mockRestore();
  });
});
