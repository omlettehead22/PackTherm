// Inside the picks (v0.9.1): each pick's run over time and the temperature across its cell at the hottest
// moment, from the trace the study kept (results files from before v0.9.1 have none).
import { useId, useState } from "react";
import { LineChart } from "../chart/LineChart";
import type { ModuleGeometry } from "../module3d/layout";
import { Module3D } from "./Module3D";
import type { Pick, PickTrace } from "../types";

const PICK_LABEL: Record<string, string> = { lightest: "Lightest", lowest_energy: "Lowest energy", balanced: "Balanced" };

export function PickInside({ picks, limitC, ambientC }: { picks: Pick[]; limitC: number | null; ambientC: number }) {
  const id = useId();
  // One tab per design: a design that is two picks shows once, with both names. From v0.10.2 a results file
  // keeps the run once per design, on its first pick; the others of that design join its tab by name.
  const tabs: { p: Pick; names: string[] }[] = [];
  for (const p of picks) {
    if (p.trace && !tabs.some((t) => t.p.design === p.design)) tabs.push({ p, names: [] });
  }
  for (const p of picks) tabs.find((t) => t.p.design === p.design)?.names.push(PICK_LABEL[p.pick] ?? p.pick);
  const [at, setAt] = useState(0);
  if (!tabs.length) return null;
  const { p } = tabs[Math.min(at, tabs.length - 1)];
  return (
    <section className="card" aria-labelledby={`${id}-h`}>
      <h2 id={`${id}-h`}>Inside the picks</h2>
      <p className="muted">
        How each pick's hottest cell runs over the duty, and the temperature across it at its hottest moment: the
        interior cell at the coolant outlet, at nominal resistance.
      </p>
      {tabs.length > 1 && (
        <div className="segmented" role="radiogroup" aria-label="Pick">
          {tabs.map((t, i) => (
            <label key={t.p.design} className={i === at ? "on" : ""}>
              <input type="radio" name={`${id}-pick`} checked={i === at} onChange={() => setAt(i)} />
              {t.names.join(" and ")}
            </label>
          ))}
        </div>
      )}
      <h3 className="profile__h">{p.design}</h3>
      {(p.trace as unknown as PickTrace).module && (
        <Module3D
          key={p.design}
          pick={p}
          geometry={(p.trace as unknown as PickTrace).module as unknown as ModuleGeometry}
          trace={p.trace as unknown as PickTrace}
        />
      )}
      <Trace tr={p.trace as unknown as PickTrace} limitC={limitC} ambientC={ambientC} air={p.cooling_kind === "air"} />
    </section>
  );
}

function Trace({ tr, limitC, ambientC, air }: { tr: PickTrace; limitC: number | null; ambientC: number; air: boolean }) {
  const s = tr.series;
  const series = [
    { name: "Hottest point", color: "var(--series-1)", y: s.T_hot_C },
    { name: "Coolest point", color: "var(--series-1)", y: s.T_cool_C, dashed: true },
  ] as { name: string; color: string; y: (number | null)[]; dashed?: boolean }[];
  if (s.T_inlet_hot_C) series.push({ name: "Coolant-inlet cell, hottest", color: "var(--series-2)", y: s.T_inlet_hot_C });
  if (s.T_coolant_C) series.push({ name: air ? "Air at the cell" : "Coolant", color: "var(--series-3)", y: s.T_coolant_C });
  const refs = [{ y: ambientC, label: `ambient ${ambientC} °C` }];
  if (limitC !== null) refs.push({ y: limitC, label: `limit ${limitC} °C`, dashed: true } as never);
  const peak = Math.max(...s.T_hot_C.filter((v): v is number => v !== null));
  const minutes = (v: number) => `${+v.toPrecision(3)} min`;
  return (
    <div className="profile__body">
      <LineChart
        title="Temperatures over the duty"
        x={s.t_min}
        series={series}
        refs={refs}
        xLabel="Time"
        xFormat={minutes}
        yLabel="Temperature (°C)"
        yUnit="°C"
        fromZero={false}
        description={`Temperatures over the duty: the hottest point peaks at ${peak.toFixed(1)} °C${limitC !== null ? ` against a ${limitC} °C limit` : ""}.`}
      />
      <LineChart
        title="Current"
        x={s.t_min}
        series={[{ name: "C-rate", color: "var(--text-primary)", y: s.C_rate }]}
        step
        height={150}
        xLabel="Time"
        xFormat={minutes}
        yLabel="C-rate (+ discharge, − charge)"
        yUnit="C"
        zeroLine
        description="The current over the duty, as a C-rate: positive discharging, negative charging."
      />
      {s.pcm_melted && (
        <LineChart
          title="Phase-change material melted"
          x={s.t_min}
          series={[{ name: "Melted", color: "var(--series-2)", y: s.pcm_melted.map((v) => (v === null ? null : v * 100)) }]}
          xLabel="Time"
          xFormat={minutes}
          yLabel="Share melted (%)"
          yUnit="%"
          height={150}
          description="The share of the phase-change material melted over the duty."
        />
      )}
      {tr.field && <Field f={tr.field} />}
    </div>
  );
}

const FW = 560;
const FH = 300;
const FM = { top: 12, right: 100, bottom: 44, left: 56 };

function Field({ f }: { f: NonNullable<PickTrace["field"]> }) {
  const [hover, setHover] = useState<[number, number] | null>(null);
  const across = f.across === "thickness" ? "From the cell's middle plane (mm)" : "Radius (mm)";
  const title = `Across the cell at its hottest (${Math.round(f.t_min)} min)`;
  if (f.axis === null)
    return (
      <LineChart
        title={title}
        x={f.x_mm}
        series={[{ name: "Temperature", color: "var(--series-2)", y: f.T_C[0] }]}
        xLabel={across}
        xFormat={(v) => `${+v.toPrecision(3)}`}
        yLabel="Temperature (°C)"
        yUnit="°C"
        fromZero={false}
        description={`${title}: from ${fmt(Math.max(...nums(f.T_C[0])))} °C at the centre to ${fmt(Math.min(...nums(f.T_C[0])))} °C at the edge.`}
      />
    );
  const all = f.T_C.flatMap(nums);
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const nx = f.x_mm.length;
  const ny = f.y.length;
  const cw = (FW - FM.left - FM.right) / nx;
  const ch = (FH - FM.top - FM.bottom) / ny;
  const share = (v: number) => (hi > lo ? (v - lo) / (hi - lo) : 1);
  const fill = (v: number | null) =>
    v === null ? "var(--grid)" : `color-mix(in oklab, var(--series-2) ${Math.round(8 + 92 * share(v))}%, var(--surface-1))`;
  const yName = f.axis === "height_mm" ? "Height above the cooled base (mm)" : "Angle from the ribbon's centre (°)";
  const edge = f.region.lastIndexOf("cell");
  const ticks = (n: number, step: number) => [...Array(n).keys()].filter((i) => i % step === 0);
  let hot: [number, number] = [0, 0];
  f.T_C.forEach((row, j) => row.forEach((v, i) => v !== null && v === hi && (hot = [i, j])));
  return (
    <figure className="chart chart--small" aria-labelledby="field-cap">
      <figcaption id="field-cap" className="chart__subtitle">
        {title}
      </figcaption>
      <p className="chart__ylabel">↑ {yName}</p>
      <div className="chart__scroll">
        <div className="chart__plot chart__plot--small">
          <svg
            viewBox={`0 0 ${FW} ${FH}`}
            role="img"
            aria-label={`${title}: from ${fmt(lo)} to ${fmt(hi)} °C, hottest at ${fmt(f.x_mm[hot[0]])} mm and ${fmt(f.y[hot[1]])} ${f.axis === "height_mm" ? "mm up" : "° round"}.`}
            onMouseLeave={() => setHover(null)}
          >
            {f.T_C.map((row, j) =>
              row.map((v, i) => (
                <rect
                  key={`${i}-${j}`}
                  x={FM.left + i * cw}
                  y={FH - FM.bottom - (j + 1) * ch}
                  width={cw + 0.5}
                  height={ch + 0.5}
                  fill={fill(v)}
                  onMouseEnter={() => setHover([i, j])}
                />
              )),
            )}
            {edge >= 0 && edge < nx - 1 && (
              <line x1={FM.left + (edge + 1) * cw} x2={FM.left + (edge + 1) * cw} y1={FM.top} y2={FH - FM.bottom} className="field-edge" />
            )}
            {ticks(nx, Math.ceil(nx / 6)).map((i) => (
              <text key={`x${i}`} x={FM.left + (i + 0.5) * cw} y={FH - FM.bottom + 18} className="tick" textAnchor="middle">
                {fmt(f.x_mm[i])}
              </text>
            ))}
            {ticks(ny, Math.ceil(ny / 6)).map((j) => (
              <text key={`y${j}`} x={FM.left - 8} y={FH - FM.bottom - (j + 0.5) * ch} className="tick" textAnchor="end" dominantBaseline="middle">
                {fmt(f.y[j])}
              </text>
            ))}
            <text x={(FM.left + FW - FM.right) / 2} y={FH - 6} className="axis-label" textAnchor="middle">
              {across}
            </text>
            {/* the scale: one hue, light to dark as it gets hotter */}
            <defs>
              <linearGradient id="field-scale" x1="0" x2="0" y1="1" y2="0">
                <stop offset="0" stopColor="color-mix(in oklab, var(--series-2) 8%, var(--surface-1))" />
                <stop offset="1" stopColor="var(--series-2)" />
              </linearGradient>
            </defs>
            <rect x={FW - FM.right + 16} y={FM.top} width={12} height={FH - FM.top - FM.bottom} fill="url(#field-scale)" />
            <text x={FW - FM.right + 32} y={FM.top + 8} className="tick">
              {fmt(hi)} °C
            </text>
            <text x={FW - FM.right + 32} y={FH - FM.bottom} className="tick">
              {fmt(lo)} °C
            </text>
          </svg>
          {hover && (
            <div
              className={"tooltip" + (hover[0] / nx > 0.6 ? " tooltip--left" : "")}
              style={{ left: `${((FM.left + (hover[0] + 0.5) * cw) / FW) * 100}%`, top: `${((FH - FM.bottom - (hover[1] + 0.5) * ch) / FH) * 100}%` }}
              role="status"
            >
              <p className="tooltip__title">{fmt(f.T_C[hover[1]][hover[0]])} °C</p>
              <dl>
                <div className="tooltip__row">
                  <dt>{f.across === "thickness" ? "From the middle" : "Radius"}</dt>
                  <dd>{fmt(f.x_mm[hover[0]])} mm</dd>
                </div>
                <div className="tooltip__row">
                  <dt>{f.axis === "height_mm" ? "Height" : "Angle"}</dt>
                  <dd>
                    {fmt(f.y[hover[1]])} {f.axis === "height_mm" ? "mm" : "°"}
                  </dd>
                </div>
                <div className="tooltip__row">
                  <dt>In</dt>
                  <dd>{f.region[hover[0]] === "cell" ? "the cell" : f.region[hover[0]]}</dd>
                </div>
              </dl>
            </div>
          )}
        </div>
      </div>
      <p className="muted small">
        The line marks the cell's outer surface; beyond it is the filler or the gap around the cell.
      </p>
    </figure>
  );
}

const nums = (xs: (number | null)[]) => xs.filter((v): v is number => v !== null);
const fmt = (v: number | null | undefined) => (typeof v === "number" ? String(+v.toFixed(1)) : "–");
