// The module in 3D (v0.10): the pick's cells, laid out with their cooling, coloured by each cell's peak. Only the
// four modelled places are results; cells between are interpolated along the flow (see module3d/layout.ts).
// v0.10.1: or at any moment of the event, with a slider (see module3d/time.ts).
import { Component, type ReactNode, useEffect, useId, useMemo, useRef, useState } from "react";
import { pageColours, scale } from "../module3d/colour";
import { moduleLayout, peaksOf, PLACE_LABEL, range, type ModuleGeometry } from "../module3d/layout";
import { allTemperatures, eventMoments, frameAt, hardwareAt, peakMoment, peaksAt } from "../module3d/time";
import type { SceneHandle } from "../module3d/scene";
import type { Pick, PickTrace } from "../types";

type Field = NonNullable<PickTrace["field"]>;

const fmt = (v: number | null) => (v === null ? "–" : `${v.toFixed(1)} °C`);

type ViewState = "loading" | "ready" | "no-webgl" | "failed" | "lost" | "no-data";

const MESSAGE: Record<Exclude<ViewState, "ready">, string> = {
  loading: "Drawing…",
  "no-webgl": "This browser can't draw the 3D view; the table below lists the same cells.",
  failed: "The 3D view couldn't be drawn here; the table below lists the same cells.",
  lost: "The browser stopped the 3D view (too many open, or the graphics card reset); the table below lists the same cells.",
  "no-data": "This pick has no temperatures to show in 3D.",
};

/** A count that goes up whenever the page's theme changes: the site's switch, or the system's light or dark. */
function useThemeTick(): number {
  const [tick, setTick] = useState(0);
  useEffect(() => {
    const bump = () => setTick((t) => t + 1);
    const mo = typeof MutationObserver !== "undefined" ? new MutationObserver(bump) : null;
    mo?.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    const mq = window.matchMedia?.("(prefers-color-scheme: dark)");
    mq?.addEventListener?.("change", bump);
    return () => {
      mo?.disconnect();
      mq?.removeEventListener?.("change", bump);
    };
  }, []);
  return tick;
}

type Props = { pick: Pick; geometry: ModuleGeometry; trace: PickTrace | null };

/** The view, kept from taking the results page down with it if anything in it fails. */
export function Module3D(props: Props) {
  return (
    <Guard>
      <View {...props} />
    </Guard>
  );
}

class Guard extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="module3d">
        <h4 className="profile__h">The module in 3D</h4>
        <p className="muted small">The 3D view couldn't be shown for this pick; its charts below are unaffected.</p>
      </div>
    );
  }
}

function View({ pick, geometry, trace }: Props) {
  const id = useId();
  const host = useRef<HTMLDivElement>(null);
  const handle = useRef<SceneHandle | null>(null);
  const [state, setState] = useState<ViewState>("loading");
  const [sel, setSel] = useState<string | null>(null);
  const themeTick = useThemeTick();
  const field: Field | null = trace?.field ?? null;
  const peaks = useMemo(() => peaksOf(pick as unknown as Record<string, unknown>), [pick]);
  // The view as built: each cell's peak. The cells' places don't change over time, only their colours.
  const layout = useMemo(() => moduleLayout(geometry, peaks), [geometry, peaks]);
  const moments = useMemo(() => eventMoments(trace), [trace]);
  const [mode, setMode] = useState<"peak" | "time">("peak");
  const [step, setStep] = useState(0); // which of the event's moments
  const timed = mode === "time" && moments !== null && trace !== null;
  const k = timed ? moments[Math.min(step, moments.length - 1)] : -1;
  const t = timed ? trace.series.t_min[k] : null;
  const frame = timed && t !== null ? frameAt(field, t) : null;
  // The coolant and filler at the moment shown; with each cell's peak, at the outlet cell's hottest moment.
  const kHw = trace?.series?.t_min?.length ? (timed ? k : peakMoment(trace)) : -1;
  const hw = kHw >= 0 && trace ? hardwareAt(trace, kHw) : null;
  const fluid = geometry.cooling.topology === "air" ? "Air" : "Coolant";
  const carrier = { bottom: "plate", fins: "plate", ribbon: "ribbon" }[geometry.cooling.topology as string] ?? null;
  const shown = useMemo(
    () => (timed && trace ? moduleLayout(geometry, peaksAt(trace, k, geometry.flows)) : layout),
    [timed, trace, k, geometry, layout],
  );
  const sc = useMemo(() => {
    // One scale for the peaks and every moment of the event, so colours compare across the slider.
    const span = layout ? range(allTemperatures(trace, peaks, moments)) : null;
    const colours = pageColours(document.documentElement);
    return span ? { scale: scale(span[0], span[1], colours.hue, colours.base, colours.none), colours, themeTick } : null;
  }, [layout, trace, peaks, moments, themeTick]); // themeTick: the page's colours are read again after a theme change

  useEffect(() => {
    let gone = false;
    if (!sc || !layout || !host.current) {
      setState("no-data");
      return;
    }
    setState("loading");
    import("../module3d/scene")
      .then((m) => {
        if (gone || !host.current) return;
        if (!m.webglAvailable()) return setState("no-webgl");
        handle.current = m.mountScene(host.current, geometry, layout, field, sc.scale, sc.colours, {
          pick: setSel,
          lost: () => {
            handle.current?.dispose();
            handle.current = null;
            setState("lost");
          },
        });
        setState("ready");
      })
      .catch(() => !gone && setState("failed"));
    return () => {
      gone = true;
      handle.current?.dispose();
      handle.current = null;
    };
  }, [layout, field, sc, geometry]);

  useEffect(() => handle.current?.select(sel), [sel, state]);
  // Recolour for the moment shown (or the peaks), without rebuilding the scene.
  useEffect(() => {
    if (state !== "ready" || !shown) return;
    handle.current?.paint(new Map(shown.cells.map((c) => [c.id, c.T])), timed ? (frame?.T_C ?? null) : (field?.T_C ?? null));
  }, [shown, frame, field, timed, state]);
  useEffect(() => {
    if (state !== "ready") return;
    handle.current?.paintHardware(hw?.coolant ?? null, hw?.melted ?? null);
  }, [hw?.coolant?.[0], hw?.coolant?.[1], hw?.melted, state]); // the values, not the object made each render

  const save = () => {
    const url = sc ? handle.current?.snapshot(sc.colours.base) : "";
    if (!url) return;
    const a = document.createElement("a");
    const slug = pick.design.replace(/[^a-z0-9]+/gi, "-").replace(/^-|-$/g, "").toLowerCase();
    a.href = url;
    a.download = `packtherm-3d-${slug}-${timed && t !== null ? `${t.toFixed(1)}min` : "peaks"}.png`;
    a.click();
  };

  if (!layout || !shown) return null;
  const cell = shown.cells.find((c) => c.id === sel) ?? null;
  const tEnd = timed ? trace.series.t_min[moments[moments.length - 1]] : null;
  const when = (x: number | null) => (x === null ? "" : `${x.toFixed(1)} min`);
  const how = (c: (typeof layout.cells)[number]) =>
    c.modelled ? `modelled: ${geometry.flows ? PLACE_LABEL[c.modelled].toLowerCase() : c.modelled.startsWith("edge") ? "edge cell" : "interior cell"}` : "interpolated along the flow";
  const modelledCount = layout.cells.filter((c) => c.modelled).length;
  const hottest = range(shown.cells.map((c) => c.T));
  const summary = !sc
    ? "No temperatures to show."
    : timed
      ? `${layout.cells.length} cells drawn, ${modelledCount} of them at a modelled place; at ${when(t)} of the event, from ${fmt(hottest?.[0] ?? null)} to ${fmt(hottest?.[1] ?? null)}.`
      : `${layout.cells.length} cells drawn, ${modelledCount} of them at a modelled place; peaks from ${fmt(hottest?.[0] ?? null)} to ${fmt(hottest?.[1] ?? null)}.`;
  const fallback = state !== "loading" && state !== "ready";

  return (
    <div className="module3d">
      <h4 className="profile__h">The module in 3D</h4>
      <p className="muted small">
        PackTherm models one cell's share at four places, interior and edge cells at the coolant's inlet and outlet,
        not the whole module. This draws a block of cells to show the layout; outlined cells are the modelled ones,
        and the cells between are interpolated along the flow.{" "}
        {timed
          ? "Each cell shows its temperature at the moment chosen below."
          : "Each cell shows its own peak, which can come at a different time from its neighbours'."}
        {field ? ` Beside the block, the modelled interior cell at the outlet, cut open ${timed ? "at the saved moment nearest" : "at its hottest moment"}.` : ""}{" "}
        Drag to turn it, scroll or pinch to zoom; click a cell for its temperature.
      </p>
      <div
        ref={host}
        className={"module3d__canvas" + (fallback ? " module3d__canvas--none" : "")}
        role="img"
        aria-label={`The module in 3D: ${summary}`}
      >
        {state !== "ready" && <p className="muted small module3d__msg">{MESSAGE[state]}</p>}
      </div>
      {sc && (
        <div className="module3d__legend" aria-hidden="true">
          <span>{fmt(sc.scale.lo)}</span>
          <span
            className="module3d__ramp"
            style={{ background: `linear-gradient(90deg, ${sc.scale.css(sc.scale.lo)}, ${sc.scale.css(sc.scale.hi)})` }}
          />
          <span>{fmt(sc.scale.hi)}</span>
        </div>
      )}
      {hw && (hw.coolant || hw.melted !== null) && (
        <p className="small muted">
          {hw.coolant &&
            (hw.inletRun
              ? `${fluid} ${fmt(hw.coolant[0])} at the inlet cell, ${fmt(hw.coolant[1])} at the outlet cell. `
              : `${fluid} ${fmt(hw.coolant[1])} at the outlet cell. `)}
          {hw.melted !== null && `PCM melted around the outlet cell: ${Math.round(100 * hw.melted)} %. `}
          {timed ? "" : "At the outlet cell's hottest moment. "}
          {hw.coolant && carrier ? `The ${carrier} is coloured by the coolant in it, on the same scale. ` : ""}
          {hw.melted !== null ? "The filler pales as it melts (the outlet cell's share, drawn for the whole block)." : ""}
        </p>
      )}
      {moments && (
        <div className="module3d__time">
          <div className="segmented" role="radiogroup" aria-label="What the colours show">
            {(["peak", "time"] as const).map((m) => (
              <label key={m} className={mode === m ? "on" : ""}>
                <input type="radio" name={`${id}-mode`} checked={mode === m} onChange={() => setMode(m)} />
                {m === "peak" ? "Each cell's peak" : "Over the event"}
              </label>
            ))}
          </div>
          {timed && (
            <label className="module3d__slider">
              <span>Moment</span>
              <input
                type="range"
                min={0}
                max={moments.length - 1}
                step={1}
                value={Math.min(step, moments.length - 1)}
                onChange={(e) => setStep(Number(e.target.value))}
                aria-valuetext={`${when(t)} of ${when(tEnd)}`}
              />
              <output>
                {when(t)} of {when(tEnd)}
              </output>
            </label>
          )}
          {timed && (
            <p className="muted small">
              The inlet and edge cells are run over the event only, so the slider stops at its end; the rest and the
              recovery are in the charts below.
              {field ? (frame ? ` Cut open at ${when(frame.t_min)}, the saved moment nearest.` : " This pick's file has no field over time; the cut-open cell shows its hottest moment.") : ""}
            </p>
          )}
        </div>
      )}
      {state === "ready" && (
        <p>
          <button type="button" className="button button--quiet" onClick={save}>
            Save picture
          </button>
        </p>
      )}
      <p className="small" role="status" aria-live="polite">
        {cell
          ? `${cell.label}: ${fmt(cell.T)}${timed ? ` at ${when(t)}` : ""}, ${how(cell)}.`
          : state === "ready"
            ? `Click a cell for its ${timed ? "temperature" : "peak"}.`
            : ""}
      </p>
      {layout.notes.length > 0 && (
        <ul className="muted small">
          {layout.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}
      <details open={fallback && state !== "no-data"}>
        <summary>The cells as a table</summary>
        <table className="profile__table" aria-labelledby={`${id}-cap`}>
          <caption id={`${id}-cap`} className="visually-hidden">
            Each cell drawn, its {timed ? "temperature at the moment chosen" : "peak"}, and whether it is modelled or interpolated
          </caption>
          <thead>
            <tr>
              <th scope="col">Cell</th>
              <th scope="col">{timed ? `At ${when(t)}` : "Peak"}</th>
              <th scope="col">How</th>
              <th scope="col">
                <span className="visually-hidden">Show</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {shown.cells.map((c) => (
              <tr key={c.id} className={c.id === sel ? "selected" : undefined}>
                <th scope="row">
                  {c.label}
                  {c.edge ? " (edge)" : ""}
                </th>
                <td>{fmt(c.T)}</td>
                <td>{how(c)}</td>
                <td>
                  {state === "ready" && (
                    <button type="button" className="link" aria-pressed={c.id === sel} onClick={() => setSel(c.id === sel ? null : c.id)}>
                      {c.id === sel ? "Shown" : "Show"}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}
