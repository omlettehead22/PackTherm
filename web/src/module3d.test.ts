import { describe, expect, it } from "vitest";
import { drawable, moduleLayout, peaksOf, ribbonLine, type ModuleGeometry } from "./module3d/layout";

const can: ModuleGeometry = {
  shape: "can",
  diameter_mm: 21.1,
  height_mm: 70.15,
  packing: "hex",
  gap_mm: 3.5,
  pitch_mm: 24.6,
  filler: null,
  cooling: { topology: "ribbon", ribbon_mm: 2.5, height_fraction: 0.75, rows_per_ribbon: 2, bond_mm: 0.5 },
  flows: true,
  edge_cells: true,
};
const peaks = peaksOf({ T_peak_interior_C: 40, T_peak_inlet_C: 30, T_peak_edge_outlet_C: 38, T_peak_edge_inlet_C: 29 });

describe("module layout (v0.10)", () => {
  it("takes the four modelled peaks, and interpolates between them along the flow", () => {
    const L = moduleLayout(can, peaks)!;
    expect(L.cells).toHaveLength(24);
    const at = (row: number, i: number) => L.cells.find((c) => c.id === `c${row}-${i}`)!;
    expect(at(1, 5)).toMatchObject({ T: 40, modelled: "interior_outlet", edge: false });
    expect(at(2, 0)).toMatchObject({ T: 30, modelled: "interior_inlet" });
    expect(at(0, 5)).toMatchObject({ T: 38, modelled: "edge_outlet", edge: true });
    expect(at(3, 0)).toMatchObject({ T: 29, modelled: "edge_inlet" });
    expect(at(1, 2).modelled).toBeNull();
    expect(at(1, 2).T).toBeCloseTo(30 + (10 * 2) / 5);
    // every cell's value lies within the modelled ones
    for (const c of L.cells) {
      expect(c.T!).toBeGreaterThanOrEqual(29);
      expect(c.T!).toBeLessThanOrEqual(40);
    }
    expect(L.cells.filter((c) => c.modelled)).toHaveLength(8);
  });

  it("without a flow, every cell in a row is the modelled one", () => {
    const L = moduleLayout({ ...can, cooling: { topology: "none" }, flows: false, filler: "RT31" }, {
      ...peaks,
      interior_inlet: 40,
      edge_inlet: 38,
    })!;
    expect(L.cells.every((c) => c.modelled !== null)).toBe(true);
    expect(new Set(L.cells.map((c) => c.T))).toEqual(new Set([40, 38]));
    expect(L.boxes.some((b) => b.kind === "filler")).toBe(true);
    expect(L.ribbons).toHaveLength(0);
  });

  it("draws edge cells with interior values, not as modelled, when the study left edges out", () => {
    const L = moduleLayout({ ...can, edge_cells: false }, { ...peaks, edge_outlet: null, edge_inlet: null })!;
    const edge = L.cells.filter((c) => c.edge);
    expect(edge.every((c) => c.modelled === null)).toBe(true);
    expect(edge.find((c) => c.id === "c0-5")!.T).toBe(40);
    expect(L.notes.join(" ")).toMatch(/didn't model edge cells/);
    expect(L.notes.join(" ")).toMatch(/ends of the inner rows are the modelled ones/);
    expect(L.notes.join(" ")).not.toMatch(/side rows/);
  });

  it("lays a ribbon between each pair of rows, clear of the cans", () => {
    const L = moduleLayout(can, peaks)!;
    expect(L.ribbons).toHaveLength(2);
    const r = can.diameter_mm! / 2;
    for (const rb of L.ribbons) {
      expect(rb.z1 - rb.z0).toBeCloseTo(0.75 * can.height_mm);
      for (const [x, y] of rb.points)
        for (const c of L.cells) expect(Math.hypot(x - c.x, y - c.y)).toBeGreaterThan(r + can.gap_mm / 2 - 0.6);
    }
  });

  it("stacks flat cells along the flow, with fins between them and the plate under", () => {
    const flat: ModuleGeometry = {
      shape: "flat",
      thickness_mm: 26.66,
      width_mm: 148.24,
      height_mm: 105.9,
      packing: "stack",
      gap_mm: 2,
      pitch_mm: 28.66,
      filler: null,
      cooling: { topology: "fins", plate_mm: 6.5, bond_mm: 0.5, fin_mm: 1 },
      flows: true,
      edge_cells: true,
    };
    const L = moduleLayout(flat, peaks)!;
    expect(L.cells).toHaveLength(8);
    expect(L.cells[0]).toMatchObject({ edge: true, modelled: "edge_inlet", T: 29 });
    expect(L.cells[7]).toMatchObject({ edge: true, modelled: "edge_outlet", T: 38 });
    expect(L.cells.slice(1, 7).every((c) => c.modelled === null)).toBe(true); // no interior cell sits at an end
    expect(L.boxes.filter((b) => b.kind === "fin")).toHaveLength(7);
    expect(L.z0).toBeCloseTo(-7);
  });

  it("a ribbon's line in a square array runs straight down the middle", () => {
    const row = (y: number) => [0, 1, 2].map((i) => ({ id: "", x: i * 10, y, edge: false, f: 0, T: null, modelled: null, label: "" }));
    const pts = ribbonLine(row(0), row(10), 4, -4, 24);
    expect(pts.every(([, y]) => Math.abs(y - 5) < 1e-9)).toBe(true);
  });

  it("refuses geometry it can't draw", () => {
    expect(drawable(can)).toBe(true);
    expect(drawable(null)).toBe(false);
    expect(drawable({ ...can, diameter_mm: 0 })).toBe(false);
    expect(drawable({ ...can, gap_mm: -1 })).toBe(false);
    expect(drawable({ ...can, shape: "flat" })).toBe(false); // a flat cell needs its thickness and width
    expect(drawable({ ...can, cooling: undefined as never })).toBe(false);
    expect(moduleLayout({ ...can, height_mm: Number.POSITIVE_INFINITY }, peaks)).toBeNull();
  });
});
