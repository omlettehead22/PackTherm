// A small line chart for the cell profile (v0.9.0): one to three series against a shared x, a crosshair
// and tooltip on the nearest x, marks for single points (a datasheet's values), and an optional log y.
// Identity is never colour alone: a legend for two or more series, and the tooltip names each value.
import { useId, useState } from "react";
import { formatTick, niceTicks } from "./scale";

export interface Series {
  name: string;
  color: string; // a CSS colour, normally var(--series-n)
  y: (number | null)[]; // one per x; null: no value there
  hollow?: boolean[]; // drawn hollow: beyond what the model was fitted on
  dashed?: boolean;
}

export interface Mark {
  x: number;
  y: number;
  label: string;
}

/** A horizontal reference line (a limit, the ambient), labelled at its right end. */
export interface Ref {
  y: number;
  label: string;
  dashed?: boolean;
}

interface Props {
  title: string;
  x: number[];
  series: Series[];
  marks?: Mark[];
  refs?: Ref[];
  step?: boolean; // drawn as steps (a current held over each interval)
  xLabel: string;
  yLabel: string;
  xFormat?: (v: number) => string;
  yUnit?: string;
  logY?: boolean;
  zeroLine?: boolean;
  fromZero?: boolean; // a linear y axis starts at 0 (default), or fits the data
  description: string; // for screen readers: what the chart shows
  height?: number; // in chart units (the width is 560)
}

const W = 560;
const H0 = 260;
const M = { top: 12, right: 16, bottom: 44, left: 56 };

function logTicks(lo: number, hi: number): number[] {
  const out: number[] = [];
  for (let e = Math.floor(Math.log10(lo)); e <= Math.ceil(Math.log10(hi)); e++)
    for (const m of [1, 2, 5]) {
      const v = m * 10 ** e;
      if (v >= lo * 0.999 && v <= hi * 1.001) out.push(+v.toPrecision(6));
    }
  return out;
}

export function LineChart({ title, x, series, marks = [], refs = [], step, xLabel, yLabel, xFormat = formatTick, yUnit = "", logY, zeroLine, fromZero = true, description, height }: Props) {
  const H = height ?? H0;
  const id = useId();
  const [hover, setHover] = useState<number | null>(null);
  const ys = [
    ...series.flatMap((s) => s.y.filter((v): v is number => v !== null)),
    ...marks.map((m) => m.y),
    ...refs.map((r) => r.y),
  ];
  const x0 = Math.min(...x);
  const x1 = Math.max(...x);
  const sx = (v: number) => M.left + ((v - x0) / (x1 - x0 || 1)) * (W - M.left - M.right);
  let sy: (v: number) => number;
  let yTicks: number[];
  if (logY) {
    const lo = Math.min(...ys.filter((v) => v > 0)) * 0.9;
    const hi = Math.max(...ys) * 1.1;
    yTicks = logTicks(lo, hi);
    if (yTicks.length < 2) yTicks = [+lo.toPrecision(2), +hi.toPrecision(2)];
    const a = Math.log10(lo);
    const b = Math.log10(hi);
    sy = (v) => H - M.bottom - ((Math.log10(v) - a) / (b - a)) * (H - M.top - M.bottom);
  } else {
    const lo = fromZero ? Math.min(0, ...ys) : Math.min(...ys);
    const hi = Math.max(...ys);
    const t = niceTicks(hi - lo || 1);
    const step = t[1] - t[0];
    const k0 = Math.floor(lo / step + 1e-9);
    const k1 = Math.max(Math.ceil(hi / step - 1e-9), k0 + 1);
    // Whole multiples of the step, rounded to it, so 0 is 0 and not 3e-17.
    const digits = Math.max(0, -Math.floor(Math.log10(step)) + 1);
    yTicks = [];
    for (let k = k0; k <= k1; k++) yTicks.push(+(k * step).toFixed(digits));
    const a = yTicks[0];
    const b = yTicks[yTicks.length - 1];
    sy = (v) => H - M.bottom - ((v - a) / (b - a || 1)) * (H - M.top - M.bottom);
  }
  const xTicks = niceTicksBetween(x0, x1);
  const path = (s: Series) => {
    let d = "";
    let pen = false;
    s.y.forEach((v, i) => {
      if (v === null) {
        pen = false;
        return;
      }
      if (pen && step) d += `L${sx(x[i]).toFixed(1)},${sy(s.y[i - 1]!).toFixed(1)} `;
      d += `${pen ? "L" : "M"}${sx(x[i]).toFixed(1)},${sy(v).toFixed(1)} `;
      pen = true;
    });
    return d;
  };
  const pointer = (e: React.MouseEvent<SVGRectElement>) => {
    const box = e.currentTarget.ownerSVGElement!.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;
    let best = 0;
    x.forEach((v, i) => Math.abs(sx(v) - px) < Math.abs(sx(x[best]) - px) && (best = i));
    setHover(best);
  };
  const fmt = (v: number | null) => (v === null ? "–" : `${+v.toPrecision(3)}${yUnit ? " " + yUnit : ""}`);

  return (
    <figure className="chart chart--small" aria-labelledby={`${id}-cap`}>
      <figcaption id={`${id}-cap`} className="chart__subtitle">
        {title}
      </figcaption>
      {series.length > 1 && (
        <ul className="legend" aria-label="Legend">
          {series.map((s) => (
            <li key={s.name}>
              <span
                className="legend__line"
                style={{ background: s.dashed ? `repeating-linear-gradient(90deg, ${s.color} 0 4px, transparent 4px 7px)` : s.color }}
                aria-hidden="true"
              />
              {s.name}
            </li>
          ))}
          {marks.length > 0 && (
            <li>
              <span className="legend__diamond" aria-hidden="true" />
              datasheet
            </li>
          )}
        </ul>
      )}
      <p className="chart__ylabel">↑ {yLabel}</p>
      <div className="chart__scroll">
      <div className="chart__plot chart__plot--small">
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={description} onMouseLeave={() => setHover(null)}>
          {yTicks.map((t) => (
            <g key={`y${t}`}>
              <line x1={M.left} x2={W - M.right} y1={sy(t)} y2={sy(t)} className={zeroLine && t === 0 ? "axis" : "gridline"} />
              <text x={M.left - 8} y={sy(t)} className="tick" textAnchor="end" dominantBaseline="middle">
                {formatTick(t)}
              </text>
            </g>
          ))}
          {xTicks.map((t) => (
            <text key={`x${t}`} x={sx(t)} y={H - M.bottom + 18} className="tick" textAnchor="middle">
              {xFormat(t)}
            </text>
          ))}
          <line x1={M.left} x2={W - M.right} y1={H - M.bottom} y2={H - M.bottom} className="axis" />
          <text x={(M.left + W - M.right) / 2} y={H - 6} className="axis-label" textAnchor="middle">
            {xLabel}
          </text>
          {refs.map((r) => (
            <g key={r.label}>
              <line
                x1={M.left}
                x2={W - M.right}
                y1={sy(r.y)}
                y2={sy(r.y)}
                className={r.dashed ? "ref ref--dashed" : "ref"}
              />
              <text x={W - M.right} y={sy(r.y) - 4} className="ref-label" textAnchor="end">
                {r.label}
              </text>
            </g>
          ))}
          {hover !== null && <line x1={sx(x[hover])} x2={sx(x[hover])} y1={M.top} y2={H - M.bottom} className="crosshair" />}
          {series.map((s) => (
            <g key={s.name}>
              <path
                d={path(s)}
                fill="none"
                stroke={s.color}
                strokeWidth={2}
                strokeLinejoin="round"
                strokeDasharray={s.dashed ? "5 4" : undefined}
              />
              {s.y.map((v, i) =>
                v !== null && s.hollow?.[i] ? (
                  <circle key={i} cx={sx(x[i])} cy={sy(v)} r={4} fill="var(--surface-1)" stroke={s.color} strokeWidth={2} />
                ) : null,
              )}
              {hover !== null && s.y[hover] !== null && (
                <circle cx={sx(x[hover])} cy={sy(s.y[hover]!)} r={4.5} fill={s.color} stroke="var(--surface-1)" strokeWidth={2} />
              )}
            </g>
          ))}
          {marks.map((m) => (
            <rect
              key={m.label}
              x={sx(m.x) - 5}
              y={sy(m.y) - 5}
              width={10}
              height={10}
              transform={`rotate(45 ${sx(m.x)} ${sy(m.y)})`}
              className="datasheet-mark"
            />
          ))}
          <rect
            x={M.left}
            y={M.top}
            width={W - M.left - M.right}
            height={H - M.top - M.bottom}
            className="hit"
            onMouseMove={pointer}
            onClick={pointer}
          />
        </svg>
        {hover !== null && (
          <div
            className={"tooltip" + (sx(x[hover]) / W > 0.6 ? " tooltip--left" : "")}
            style={{ left: `${(sx(x[hover]) / W) * 100}%`, top: "40%" }}
            role="status"
          >
            <p className="tooltip__title">
              {xLabel}: {xFormat(x[hover])}
            </p>
            <dl>
              {series.map((s) => (
                <div key={s.name} className="tooltip__row">
                  <dt>{s.name}</dt>
                  <dd>
                    {fmt(s.y[hover])}
                    {s.hollow?.[hover] ? " (beyond its tests)" : ""}
                  </dd>
                </div>
              ))}
              {marks
                .filter((m) => m.x === x[hover])
                .map((m) => (
                  <div key={m.label} className="tooltip__row">
                    <dt>{m.label}</dt>
                    <dd>{fmt(m.y)}</dd>
                  </div>
                ))}
            </dl>
          </div>
        )}
      </div>
      </div>
    </figure>
  );
}

/** Round ticks across [lo, hi] (not from 0). */
function niceTicksBetween(lo: number, hi: number): number[] {
  const raw = (hi - lo) / 5 || 1;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag;
  const out: number[] = [];
  for (let t = Math.ceil(lo / step - 1e-9) * step; t <= hi + step * 1e-9; t += step) out.push(+t.toPrecision(12));
  return out;
}
