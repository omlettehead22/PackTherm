// The 3D view over time (v0.10.1): the four modelled places' temperatures at one moment of the event, the field
// across the cut-open cell nearest that moment, and one colour scale for the whole event.
//
// Only the interior outlet cell is run past the event (the other three places are run over the event, which is
// when the peak comes), so the slider covers the event; the rest and recovery are in the charts.
import type { Peaks } from "./layout";
import type { PickTrace } from "../types";

export type TimedTrace = PickTrace;

const num = (v: number | null | undefined) => (typeof v === "number" && Number.isFinite(v) ? v : null);

/** The trace's moments within the event (indices into its series), or null when it can't be played: an older
 * results file, or fewer than two moments. */
export function eventMoments(tr: TimedTrace | null | undefined): number[] | null {
  const ev = num(tr?.event_min);
  const t = tr?.series?.t_min;
  if (ev === null || !Array.isArray(t) || !Array.isArray(tr?.series?.T_hot_C)) return null;
  const k = t.flatMap((x, i) => (typeof x === "number" && x <= ev + 1e-6 ? [i] : []));
  return k.length >= 2 ? k : null;
}

/** The four places at series moment k. Without a flow the inlet cells are the outlet ones; a place the study
 * didn't run (edge cells off, or no inlet run) is null, and the layout draws it as it does for peaks. */
export function peaksAt(tr: TimedTrace, k: number, flows: boolean): Peaks {
  const s = tr.series;
  const at = (xs: (number | null)[] | undefined) => (xs ? num(xs[k]) : null);
  const out = at(s.T_hot_C);
  const edgeOut = at(s.T_edge_hot_C);
  return {
    interior_outlet: out,
    interior_inlet: s.T_inlet_hot_C ? at(s.T_inlet_hot_C) : flows ? null : out,
    edge_outlet: edgeOut,
    edge_inlet: s.T_edge_inlet_hot_C ? at(s.T_edge_inlet_hot_C) : flows ? null : edgeOut,
  };
}

/** The saved field nearest moment t (min), and its own moment, on the peak field's points: a frame keeps fewer
 * points across the cell, so each point takes the nearest one kept. */
export function frameAt(field: TimedTrace["field"], t: number): { T_C: (number | null)[][]; t_min: number } | null {
  const fr = field?.frames;
  if (!field || !fr || !Array.isArray(fr.t_min) || !fr.t_min.length || fr.T_C?.length !== fr.t_min.length) return null;
  let best = 0;
  for (let i = 1; i < fr.t_min.length; i++) if (Math.abs(fr.t_min[i] - t) < Math.abs(fr.t_min[best] - t)) best = i;
  const kept = fr.x_mm;
  const frame = fr.T_C[best];
  if (!kept || kept.length === field.x_mm.length) return { T_C: frame, t_min: fr.t_min[best] };
  const near = field.x_mm.map((x) => {
    let k = 0;
    for (let i = 1; i < kept.length; i++) if (Math.abs(kept[i] - x) < Math.abs(kept[k] - x)) k = i;
    return k;
  });
  return { T_C: frame.map((row) => near.map((k) => row[k] ?? null)), t_min: fr.t_min[best] };
}

/** Every temperature the view can show for this pick, over the event and at the peaks: one scale for both. */
export function allTemperatures(tr: TimedTrace | null | undefined, peaks: Peaks, moments: number[] | null): number[] {
  const out: number[] = [];
  const add = (v: unknown) => {
    if (typeof v === "number" && Number.isFinite(v)) out.push(v);
  };
  Object.values(peaks).forEach(add);
  if (tr?.series?.t_min?.length) {
    // the coolant at the outlet cell's hottest moment, as the peak view shows it (v0.10.2)
    const hw = hardwareAt(tr, peakMoment(tr));
    hw.coolant?.forEach(add);
  }
  tr?.field?.T_C?.forEach((row) => row.forEach(add));
  if (tr && moments) {
    const s = tr.series;
    for (const k of moments)
      for (const xs of [s.T_hot_C, s.T_inlet_hot_C, s.T_edge_hot_C, s.T_edge_inlet_hot_C, s.T_coolant_C, s.T_coolant_inlet_C])
        if (xs) add(xs[k]);
    tr.field?.frames?.T_C?.forEach((f) => f.forEach((row) => row.forEach(add)));
  }
  return out;
}

/** The series moment nearest t (min). */
export function nearestMoment(tr: TimedTrace, t: number): number {
  const ts = tr.series.t_min;
  let best = 0;
  for (let i = 1; i < ts.length; i++) if (Math.abs(ts[i] - t) < Math.abs(ts[best] - t)) best = i;
  return best;
}

/** The coolant and the filler at series moment k (v0.10.2): the coolant's temperature at the inlet cell and at the
 * outlet cell (without an inlet run, the outlet's for both), and the outlet cell's share of melted PCM. */
export function hardwareAt(tr: TimedTrace, k: number): { coolant: [number, number] | null; inletRun: boolean; melted: number | null } {
  const s = tr.series;
  const out = s.T_coolant_C ? num(s.T_coolant_C[k]) : null;
  const inl = s.T_coolant_inlet_C ? num(s.T_coolant_inlet_C[k]) : null;
  return {
    coolant: out === null ? null : [inl ?? out, out],
    inletRun: inl !== null,
    melted: s.pcm_melted ? num(s.pcm_melted[k]) : null,
  };
}

/** The outlet cell's hottest moment, as a series moment: the field's own moment if it has one. */
export function peakMoment(tr: TimedTrace): number {
  if (typeof tr.field?.t_min === "number") return nearestMoment(tr, tr.field.t_min);
  let best = 0;
  tr.series.T_hot_C.forEach((v, i) => {
    if (v !== null && (tr.series.T_hot_C[best] === null || v > (tr.series.T_hot_C[best] as number))) best = i;
  });
  return best;
}
