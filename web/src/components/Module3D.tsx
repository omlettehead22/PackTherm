// The module in 3D (v0.10): the pick's cells, laid out with their cooling, coloured by each cell's peak. Only the
// four modelled places are results; cells between are interpolated along the flow (see module3d/layout.ts).
import { Component, type ReactNode, useEffect, useId, useMemo, useRef, useState } from "react";
import { pageColours, scale } from "../module3d/colour";
import { moduleLayout, peaksOf, PLACE_LABEL, range, type ModuleGeometry } from "../module3d/layout";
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

/** The view, kept from taking the results page down with it if anything in it fails. */
export function Module3D(props: { pick: Pick; geometry: ModuleGeometry; field: Field | null }) {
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

function View({ pick, geometry, field }: { pick: Pick; geometry: ModuleGeometry; field: Field | null }) {
  const id = useId();
  const host = useRef<HTMLDivElement>(null);
  const handle = useRef<SceneHandle | null>(null);
  const [state, setState] = useState<ViewState>("loading");
  const [sel, setSel] = useState<string | null>(null);
  const themeTick = useThemeTick();
  const layout = useMemo(() => moduleLayout(geometry, peaksOf(pick as unknown as Record<string, unknown>)), [geometry, pick]);
  const sc = useMemo(() => {
    const fieldT = field ? field.T_C.flat() : [];
    const span = layout ? range([...layout.cells.map((c) => c.T), ...fieldT]) : null;
    const colours = pageColours(document.documentElement);
    return span ? { scale: scale(span[0], span[1], colours.hue, colours.base, colours.none), colours, themeTick } : null;
  }, [layout, field, themeTick]); // themeTick: the page's colours are read again after a theme change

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

  if (!layout) return null;
  const cell = layout.cells.find((c) => c.id === sel) ?? null;
  const how = (c: (typeof layout.cells)[number]) =>
    c.modelled ? `modelled: ${geometry.flows ? PLACE_LABEL[c.modelled].toLowerCase() : c.modelled.startsWith("edge") ? "edge cell" : "interior cell"}` : "interpolated along the flow";
  const modelledCount = layout.cells.filter((c) => c.modelled).length;
  const summary = sc
    ? `${layout.cells.length} cells drawn, ${modelledCount} of them at a modelled place; peaks from ${fmt(sc.scale.lo)} to ${fmt(sc.scale.hi)}.`
    : "No temperatures to show.";
  const fallback = state !== "loading" && state !== "ready";

  return (
    <div className="module3d">
      <h4 className="profile__h">The module in 3D</h4>
      <p className="muted small">
        PackTherm models one cell's share at four places, interior and edge cells at the coolant's inlet and outlet,
        not the whole module. This draws a block of cells to show the layout; outlined cells are the modelled ones,
        and the cells between are interpolated along the flow. Each cell shows its own peak, which can come at a
        different time from its neighbours'.{field ? " Beside the block, the modelled interior cell at the outlet, cut open at its hottest moment." : ""}{" "}
        Drag to turn it, scroll or pinch to zoom; click a cell for its peak.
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
      <p className="small" role="status" aria-live="polite">
        {cell ? `${cell.label}: ${fmt(cell.T)}, ${how(cell)}.` : state === "ready" ? "Click a cell for its peak." : ""}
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
            Each cell drawn, its peak, and whether it is modelled or interpolated
          </caption>
          <thead>
            <tr>
              <th scope="col">Cell</th>
              <th scope="col">Peak</th>
              <th scope="col">How</th>
              <th scope="col">
                <span className="visually-hidden">Show</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {layout.cells.map((c) => (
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
