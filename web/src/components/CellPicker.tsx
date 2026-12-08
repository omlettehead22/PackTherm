// Choosing the cell: one from the library, or the user's own, checked by the server as it is typed.
import { useId } from "react";
import exampleCells from "../generated/cells.json";
import { useServerCheck } from "../hooks";
import { CAN_ONLY, FLAT_ONLY, isFlat, ownCellDoc, type FormState, type Values } from "../study";
import type { CellCheck, CellProfile, LibraryCell, Schema } from "../types";
import { CellProfilePanel } from "./CellProfile";
import { Field } from "./Fields";
import { SectionBrief } from "./SectionBrief";

const REQUIRED_ORDER = ["name", "format", "chemistry", "capacity_Ah", "V_nominal", "mass_g", "DCIR_mOhm"];
// v0.8.0: a flat cell's sizes are required, after its format.
const FLAT_ORDER = ["name", "format", "thickness_mm", "width_mm", "height_mm", "chemistry", "capacity_Ah", "V_nominal",
  "mass_g", "DCIR_mOhm"];

// v0.9.0.1: the library by type, so the flat cells are as plain to see as the cans.
const TYPES = [
  ["cylindrical", "Cylindrical cells"],
  ["prismatic", "Prismatic cells"],
  ["pouch", "Pouch cells"],
] as const;

const DERIVED: [string, string, (v: number) => string][] = [
  ["energy_Wh", "Energy", (v) => `${v.toFixed(1)} Wh`],
  ["specific_energy_Wh_kg", "Specific energy", (v) => `${v.toFixed(0)} Wh/kg`],
  ["energy_density_Wh_L", "Energy density", (v) => `${v.toFixed(0)} Wh/L`],
  ["density_g_cm3", "Density", (v) => `${v.toFixed(2)} g/cm³`],
  ["max_discharge_C", "Max discharge", (v) => `${v.toFixed(1)}C`],
  ["max_charge_C", "Max charge", (v) => `${v.toFixed(1)}C`],
  ["resistance_rise_at_0C", "Resistance at 0 °C", (v) => `×${v.toFixed(2)}`],
  ["slow_resistance_share", "Slow losses (steady current)", (v) => `+${(v * 100).toFixed(0)} % of the DCIR`],
  ["slow_time_constant_s", "Slow losses build over", (v) => `${(v / 60).toFixed(0)} min (time constant)`],
];

interface Props {
  schema: Schema;
  cells: Record<string, LibraryCell>;
  form: FormState;
  update: (f: Partial<FormState>) => void;
  checkCell: (cell: Values) => Promise<CellCheck>;
  profileCell?: (cell: Values) => Promise<CellProfile>;
}

export function CellPicker({ schema, cells, form, update, checkCell, profileCell }: Props) {
  const id = useId();
  const own = form.cellSource === "own";
  const doc = own ? ownCellDoc(form.ownCell, schema) : null;
  const check = useServerCheck(doc, checkCell);
  const setOwn = (k: string, v: Values[string]) => update({ ownCell: { ...form.ownCell, [k]: v } });
  const flat = isFlat(form.ownCell);
  const main = flat ? FLAT_ORDER : REQUIRED_ORDER;
  const other = flat ? CAN_ONLY : FLAT_ONLY;
  const optional = Object.keys(schema.cell.keys).filter((k) => !main.includes(k) && !other.includes(k));
  const lib = cells[form.libraryCell];

  return (
    <section className="card" aria-labelledby={`${id}-h`}>
      <h2 id={`${id}-h`}>Cell</h2>
      <SectionBrief id="cell" />
      <div className="segmented" role="radiogroup" aria-label="Cell source">
        {(["library", "own"] as const).map((s) => (
          <label key={s} className={form.cellSource === s ? "on" : ""}>
            <input
              type="radio"
              name={`${id}-source`}
              checked={form.cellSource === s}
              onChange={() => update({ cellSource: s })}
            />
            {s === "library" ? "From the library" : "Your own cell"}
          </label>
        ))}
      </div>

      {!own && (
        <>
          <div className="field">
            <label htmlFor={`${id}-lib`}>Library cell</label>
            <select id={`${id}-lib`} value={form.libraryCell} onChange={(e) => update({ libraryCell: e.target.value })}>
              {TYPES.map(([t, label]) => {
                const of = Object.entries(cells).filter(([, c]) => c.group !== "comparison" && (c.type ?? "cylindrical") === t);
                return (
                  of.length > 0 && (
                    <optgroup key={t} label={label}>
                      {of.map(([k, c]) => (
                        <option key={k} value={k}>
                          {k}: {c.name}
                        </option>
                      ))}
                    </optgroup>
                  )
                );
              })}
              {Object.values(cells).some((c) => c.group === "comparison") && (
                <optgroup label="For comparison only (not for design)">
                  {Object.entries(cells)
                    .filter(([, c]) => c.group === "comparison")
                    .map(([k, c]) => (
                      <option key={k} value={k}>
                        {k}: {c.name}
                      </option>
                    ))}
                </optgroup>
              )}
            </select>
          </div>
          {lib && (
            <p className="muted">
              {lib.type && lib.type !== "cylindrical" ? `${lib.type[0].toUpperCase()}${lib.type.slice(1)} ` : ""}
              {lib.format === lib.type ? "" : lib.format}
              {lib.size_mm ? ` (${lib.size_mm} mm)` : ""}, {lib.capacity_Ah} Ah, {lib.V_nominal} V, {lib.mass_g.toFixed(1)} g, DC resistance{" "}
              {lib.DCIR_25C_mOhm < 10 ? lib.DCIR_25C_mOhm.toFixed(2) : lib.DCIR_25C_mOhm.toFixed(0)} mΩ
              {lib.chemistry ? `, ${lib.chemistry}` : ""}. Model: {lib.model}.{lib.evidence && lib.group !== "comparison" ? ` ${lib.evidence}.` : ""}
              {lib.group === "comparison" &&
                " For comparison only: an earlier or simpler model of a library cell (a lumped one has no voltage limits, so no cut-off or charge taper). Design with the cell above it."}
            </p>
          )}
          {lib && <CellProfilePanel libraryKey={form.libraryCell} />}
          <LibraryTable cells={cells} />
        </>
      )}

      {own && (
        <>
          <p className="muted">
            Enter the datasheet values. Start from an example:{" "}
            {exampleCells.map((c, i) => (
              <span key={c.file}>
                {i > 0 && " or "}
                <button
                  type="button"
                  className="link"
                  onClick={() => update({ ownCell: { ...form.ownCell, ...blank(schema), ...(c.cell as unknown as Values) } })}
                >
                  {c.label}
                </button>
              </span>
            ))}
            .
          </p>
          <div className="grid">
            {main.map((k) => (
              <Field
                key={k}
                path={`cell.${k}`}
                rule={schema.cell.keys[k]}
                value={form.ownCell[k] ?? null}
                onChange={(v) => setOwn(k, v)}
              />
            ))}
          </div>
          <details>
            <summary>More datasheet values (optional)</summary>
            <div className="grid">
              {optional.map((k) => (
                <Field
                  key={k}
                  path={`cell.${k}`}
                  rule={schema.cell.keys[k]}
                  value={form.ownCell[k] ?? null}
                  onChange={(v) => setOwn(k, v)}
                />
              ))}
            </div>
          </details>
          <CellCheckView check={check} />
          {profileCell && (
            <CellProfilePanel
              libraryKey={null}
              ownKey={JSON.stringify(doc)}
              compute={check.state === "ok" && doc ? () => profileCell(doc) : undefined}
            />
          )}
        </>
      )}
    </section>
  );
}

/** The library at a glance (v0.9.0.1): each cell to design with, its type, and what its model rests on. */
function LibraryTable({ cells }: { cells: Record<string, LibraryCell> }) {
  const design = Object.entries(cells).filter(([, c]) => c.group !== "comparison");
  const count = (t: string) => design.filter(([, c]) => (c.type ?? "cylindrical") === t).length;
  const words = TYPES.map(([t]) => [count(t), t] as const)
    .filter(([n]) => n > 0)
    .map(([n, t]) => `${n} ${t}`);
  return (
    <details className="library">
      <summary>
        The library: {words.slice(0, -1).join(", ")}
        {words.length > 1 ? " and " : ""}
        {words[words.length - 1]} cells to design with
      </summary>
      <div className="table-scroll">
        <table className="library__table">
          <thead>
            <tr>
              <th scope="col">Cell</th>
              <th scope="col">Type</th>
              <th scope="col">Capacity</th>
              <th scope="col">Chemistry</th>
              <th scope="col">What its model rests on</th>
            </tr>
          </thead>
          <tbody>
            {TYPES.flatMap(([t]) =>
              design
                .filter(([, c]) => (c.type ?? "cylindrical") === t)
                .map(([k, c]) => (
                  <tr key={k}>
                    <th scope="row">
                      {k}
                      <span className="muted"> {c.name}</span>
                    </th>
                    <td>
                      {t}
                      {c.format !== t ? ` (${c.format})` : ""}
                    </td>
                    <td>{+c.capacity_Ah.toPrecision(3)} Ah</td>
                    <td>{c.chemistry ?? ""}</td>
                    <td>{c.evidence ?? c.model}</td>
                  </tr>
                )),
            )}
          </tbody>
        </table>
      </div>
      <p className="muted small">
        Each also has an earlier or simpler model kept for comparison, listed apart in the cell list. How each was
        checked: <a href="https://github.com/omlettehead22/PackTherm#validation">validation</a>.
      </p>
    </details>
  );
}

const blank = (schema: Schema): Values =>
  Object.fromEntries(Object.entries(schema.cell.keys).map(([k, r]) => [k, structuredClone(r.default)]));

function CellCheckView({ check }: { check: ReturnType<typeof useServerCheck<Values, CellCheck>> }) {
  if (check.state === "idle") return null;
  if (check.state === "checking")
    return (
      <p className="status" aria-live="polite">
        Checking the cell…
      </p>
    );
  if (check.state === "error")
    return (
      <div className="notice notice--critical" role="alert">
        <p>
          <strong>Not a valid cell yet.</strong> {check.error.problems.length ? "" : check.error.message}
        </p>
        {check.error.problems.length > 0 && (
          <ul>
            {check.error.problems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        )}
      </div>
    );
  const d = check.value.derived;
  return (
    <div className="cell-check" aria-live="polite">
      <p className="status status--good">
        <span aria-hidden="true">✓</span> Valid cell: {String(d.name)}, modelled as {String(d.model)}.
      </p>
      <dl className="derived">
        {DERIVED.filter(([k]) => typeof d[k] === "number").map(([k, name, fmt]) => (
          <div key={k}>
            <dt>{name}</dt>
            <dd>{fmt(d[k] as number)}</dd>
          </div>
        ))}
      </dl>
      {check.value.warnings.length > 0 && (
        <div className="notice notice--warning">
          <p>
            <strong>Check these values</strong>
          </p>
          <ul>
            {check.value.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
