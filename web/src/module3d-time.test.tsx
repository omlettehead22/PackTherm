import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Module3D } from "./components/Module3D";
import type { ModuleGeometry } from "./module3d/layout";
import { allTemperatures, eventMoments, frameAt, hardwareAt, peakMoment, peaksAt } from "./module3d/time";
import type { Pick, PickTrace } from "./types";

// A 30-minute event and a rest: the inlet and edge runs stop at the event's end, as the model runs them.
const t = [0, 10, 20, 30, 45, 60];
const trace = {
  cell: "interior, at the coolant outlet",
  event_min: 30,
  series: {
    t_min: t,
    T_hot_C: [25, 32, 38, 41, 33, 28],
    T_cool_C: [25, 30, 35, 38, 32, 27],
    C_rate: [1, 1, 1, 1, 0, 0],
    T_inlet_hot_C: [25, 30, 34, 36, null, null],
    T_edge_hot_C: [25, 31, 36, 39, null, null],
    T_edge_inlet_hot_C: [25, 29, 32, 34, null, null],
  },
  field: {
    across: "radius",
    x_mm: [0, 5, 10],
    region: ["cell", "cell", "cell"],
    axis: null,
    y: [0],
    T_C: [[41.5, 41, 40]],
    t_min: 30,
    frames: { t_min: [0, 15, 30], T_C: [[[25, 25, 25]], [[35, 34.5, 34]], [[41.5, 41, 40]]] },
  },
} as unknown as PickTrace;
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
  design: "bottom 0.05 g/s",
  pick: "lightest",
  T_peak_C: 41.5,
  T_peak_interior_C: 41.5,
  T_peak_inlet_C: 36,
  T_peak_edge_outlet_C: 39,
  T_peak_edge_inlet_C: 34,
  trace,
} as unknown as Pick;

describe("the 3D view over time (v0.10.1)", () => {
  it("plays the event only: the moments the four places were all run", () => {
    expect(eventMoments(trace)).toEqual([0, 1, 2, 3]);
    expect(eventMoments({ ...trace, event_min: undefined })).toBeNull(); // an older results file
    expect(eventMoments({ ...trace, event_min: 0 })).toBeNull(); // one moment is nothing to play
  });

  it("takes the four places at a moment", () => {
    expect(peaksAt(trace, 2, true)).toEqual({ interior_outlet: 38, interior_inlet: 34, edge_outlet: 36, edge_inlet: 32 });
    // without a flow the inlet cells are the outlet ones
    const still = { ...trace, series: { ...trace.series, T_inlet_hot_C: undefined, T_edge_inlet_hot_C: undefined } };
    expect(peaksAt(still, 2, false)).toEqual({ interior_outlet: 38, interior_inlet: 38, edge_outlet: 36, edge_inlet: 36 });
    // with edge cells off, the edges are null and drawn as interior cells
    const noEdge = { ...trace, series: { ...trace.series, T_edge_hot_C: undefined, T_edge_inlet_hot_C: undefined } };
    expect(peaksAt(noEdge, 2, true).edge_outlet).toBeNull();
  });

  it("finds the saved field nearest a moment", () => {
    expect(frameAt(trace.field, 20)).toEqual({ T_C: [[35, 34.5, 34]], t_min: 15 });
    expect(frameAt(trace.field, 29)!.t_min).toBe(30);
    expect(frameAt({ ...trace.field!, frames: undefined }, 20)).toBeNull();
  });

  it("puts the peaks and the whole event on one scale", () => {
    const all = allTemperatures(trace, { interior_outlet: 41.5, interior_inlet: 36, edge_outlet: 39, edge_inlet: 34 }, [0, 1, 2, 3]);
    expect(Math.min(...all)).toBe(25);
    expect(Math.max(...all)).toBe(41.5);
    expect(all).not.toContain(33); // the rest is not played
  });

  it("switches to a moment, says what it shows, and fills the table for it", async () => {
    render(<Module3D pick={pick} geometry={geometry} trace={trace} />);
    await screen.findByText(/can't draw the 3D view/);
    const table = screen.getByRole("table");
    expect(within(table).getByRole("columnheader", { name: "Peak" })).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Over the event"));
    const slider = screen.getByRole("slider") as HTMLInputElement;
    expect(slider.max).toBe("3");
    fireEvent.change(slider, { target: { value: "2" } });
    expect(slider.getAttribute("aria-valuetext")).toBe("20.0 min of 30.0 min");
    expect(within(table).getByRole("columnheader", { name: "At 20.0 min" })).toBeTruthy();
    // the interior outlet cells read the outlet run at 20 min; the edge inlet cells the edge inlet run
    expect(within(table).getAllByText("38.0 °C")).toHaveLength(2);
    expect(within(table).getAllByText("32.0 °C")).toHaveLength(2);
    expect(screen.getByText(/slider stops at its end/)).toBeTruthy();
    expect(screen.getByText(/Cut open at 15.0 min, the saved moment nearest/)).toBeTruthy();
    expect(screen.getByRole("img").getAttribute("aria-label")).toMatch(/at 20.0 min of the event, from 32.0 °C to 38.0 °C/);
    fireEvent.click(screen.getByLabelText("Each cell's peak"));
    expect(within(table).getByRole("columnheader", { name: "Peak" })).toBeTruthy();
    expect(screen.queryByRole("slider")).toBeNull();
  });

  it("offers no slider for an older results file", async () => {
    const old = { ...trace, event_min: undefined };
    render(<Module3D pick={pick} geometry={geometry} trace={old} />);
    await screen.findByText(/can't draw the 3D view/);
    expect(screen.queryByLabelText("Over the event")).toBeNull();
  });

  it("puts a thinned frame back on the field's points, nearest first", () => {
    const f = { ...trace.field!, x_mm: [0, 2, 5, 8, 10], frames: { t_min: [0], x_mm: [0, 5, 10], T_C: [[[30, 20, 10]]] } };
    expect(frameAt(f, 0)!.T_C).toEqual([[30, 30, 20, 10, 10]]); // 2 mm nearest 0, 8 mm nearest 10
  });

  it("takes the coolant at the inlet and outlet cells and the PCM melted, at a moment (v0.10.2)", () => {
    const tr = {
      ...trace,
      series: { ...trace.series, T_coolant_C: [25, 27, 29, 30, 26, 25], T_coolant_inlet_C: [25, 25.5, 26, 26.5, null, null], pcm_melted: [0, 0.1, 0.4, 0.7, 0.6, 0.5] },
    } as PickTrace;
    expect(hardwareAt(tr, 2)).toEqual({ coolant: [26, 29], inletRun: true, melted: 0.4 });
    // without an inlet run the outlet's coolant stands for both, and says so
    const noInlet = { ...tr, series: { ...tr.series, T_coolant_inlet_C: undefined } } as PickTrace;
    expect(hardwareAt(noInlet, 2)).toEqual({ coolant: [29, 29], inletRun: false, melted: 0.4 });
    expect(hardwareAt({ ...trace, series: { ...trace.series } } as PickTrace, 2)).toEqual({ coolant: null, inletRun: false, melted: null });
    // the peak view's moment is the field's own
    expect(peakMoment(tr)).toBe(3);
    // a chiller's colder coolant is on the scale
    const cold = { ...tr, series: { ...tr.series, T_coolant_inlet_C: [15, 15, 15, 15, null, null] } } as PickTrace;
    expect(Math.min(...allTemperatures(cold, { interior_outlet: 41.5, interior_inlet: 36, edge_outlet: 39, edge_inlet: 34 }, [0, 1, 2, 3]))).toBe(15);
  });

  it("describes the coolant and the filler in words, and follows the slider", async () => {
    const tr = {
      ...trace,
      series: { ...trace.series, T_coolant_C: [25, 27, 29, 30, 26, 25], T_coolant_inlet_C: [25, 25.5, 26, 26.5, null, null], pcm_melted: [0, 0.1, 0.4, 0.7, 0.6, 0.5] },
    } as PickTrace;
    render(<Module3D pick={pick} geometry={{ ...geometry, filler: "RT31" }} trace={tr} />);
    await screen.findByText(/can't draw the 3D view/);
    expect(screen.getByText(/Coolant 26.5 °C at the inlet cell, 30.0 °C at the outlet cell. PCM melted around the outlet cell: 70 %. At the outlet cell's hottest moment/)).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Over the event"));
    fireEvent.change(screen.getByRole("slider"), { target: { value: "2" } });
    expect(screen.getByText(/Coolant 26.0 °C at the inlet cell, 29.0 °C at the outlet cell. PCM melted around the outlet cell: 40 %/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Save picture" })).toBeNull(); // only once drawn
  });
});
