// The module in 3D (v0.10): the pick's cells, laid out with their cooling, coloured by each cell's peak. Only the
// four modelled places are results; cells between are interpolated along the flow (see module3d/layout.ts).
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { pageColours, scale } from "../module3d/colour";
import { moduleLayout, peaksOf, PLACE_LABEL, range, type ModuleGeometry } from "../module3d/layout";
import type { SceneHandle } from "../module3d/scene";
import type { Pick, PickTrace } from "../types";

type Field = NonNullable<PickTrace["field"]>;

const fmt = (v: number | null) => (v === null ? "–" : `${v.toFixed(1)} °C`);

export function Module3D({ pick, geometry, field }: { pick: Pick; geometry: ModuleGeometry; field: Field | null }) {
  const id = useId();
  const host = useRef<HTMLDivElement>(null);
  const handle = useRef<SceneHandle | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "none">("loading");
  const [sel, setSel] = useState<string | null>(null);
  const layout = useMemo(() => moduleLayout(geometry, peaksOf(pick as unknown as Record<string, unknown>)), [geometry, pick]);
  const fieldT = field ? field.T_C.flat() : [];
  const span = range([...layout.cells.map((c) => c.T), ...fieldT]);
  const colours = pageColours(typeof document !== "undefined" ? document.documentElement : null);
  const sc = span ? scale(span[0], span[1], colours.hue, colours.base, colours.none) : null;
  const theme = typeof document !== "undefined" ? document.documentElement.dataset.theme : undefined;

  useEffect(() => {
    let gone = false;
    if (!sc || !host.current) {
      setState("none");
      return;
    }
    import("../module3d/scene")
      .then((m) => {
        if (gone || !host.current) return;
        if (!m.webglAvailable()) return setState("none");
        handle.current = m.mountScene(host.current, geometry, layout, field, sc, { text: colours.text, coolant: colours.coolant }, setSel);
        setState("ready");
      })
      .catch(() => !gone && setState("none"));
    return () => {
      gone = true;
      handle.current?.dispose();
      handle.current = null;
    };
    // Redrawn for a new pick or a theme change; the scale follows from these.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [layout, field, theme]);

  useEffect(() => handle.current?.select(sel), [sel, state]);

  const cell = layout.cells.find((c) => c.id === sel) ?? null;
  const how = (c: (typeof layout.cells)[number]) =>
    c.modelled ? `modelled: ${geometry.flows ? PLACE_LABEL[c.modelled].toLowerCase() : c.modelled.startsWith("edge") ? "edge cell" : "interior cell"}` : "interpolated along the flow";
  const modelledCount = layout.cells.filter((c) => c.modelled).length;
  const summary = sc
    ? `${layout.cells.length} cells drawn, ${modelledCount} of them at a modelled place; peaks from ${fmt(sc.lo)} to ${fmt(sc.hi)}.`
    : "No temperatures to show.";

  return (
    <div className="module3d">
      <h4 className="profile__h">The module in 3D</h4>
      <p className="muted small">
        PackTherm models one cell's share at four places, interior and edge cells at the coolant's inlet and outlet,
        not the whole module. This draws a block of cells to show the layout; outlined cells are the modelled ones,
        and the cells between are interpolated along the flow. Each cell shows its own peak, which can come at a
        different time from its neighbours'.{field ? " Beside the block, the modelled interior cell at the outlet, cut open at its hottest moment." : ""}{" "}
        Drag to turn it, scroll or pinch to zoom.
      </p>
      <div
        ref={host}
        className={"module3d__canvas" + (state === "none" ? " module3d__canvas--none" : "")}
        role="img"
        aria-label={`The module in 3D: ${summary}`}
      >
        {state === "loading" && <p className="muted small module3d__msg">Drawing…</p>}
        {state === "none" && (
          <p className="muted small module3d__msg">This browser can't draw the 3D view; the table below lists the same cells.</p>
        )}
      </div>
      {sc && (
        <div className="module3d__legend" aria-hidden="true">
          <span>{fmt(sc.lo)}</span>
          <span className="module3d__ramp" style={{ background: `linear-gradient(90deg, ${sc.css(sc.lo)}, ${sc.css(sc.hi)})` }} />
          <span>{fmt(sc.hi)}</span>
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
      <details open={state === "none"}>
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
