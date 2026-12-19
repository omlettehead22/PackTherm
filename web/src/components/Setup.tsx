// Screen 1: set up a study.
import { useId, useState } from "react";
import { ApiError } from "../api";
import type { Checks } from "../engine";
import presets from "../generated/presets.json";
import { useServerCheck } from "../hooks";
import { CHOICE_LABELS } from "../labels";
import { formFromStudy, studyFromForm, toYaml, fileStem, type FormState, type Values } from "../study";
import type { Json, LibraryCell, Limits, Schema, Study, StudyCheck } from "../types";
import { CellPicker } from "./CellPicker";
import { PcmSection } from "./PcmSection";
import { SectionBrief } from "./SectionBrief";
import { download } from "./download";
import { Field } from "./Fields";

interface Props {
  schema: Schema;
  /** The public server's limits; null when studies run in the browser (no limits). */
  limits: Limits | null;
  checks: Checks;
  cells: Record<string, LibraryCell>;
  form: FormState;
  setForm: (f: FormState) => void;
  /** Start the study: submit it to the server, or run it here. */
  onRun: (study: Study) => Promise<void>;
  /** Open a downloaded results file (browser engine only). */
  onOpenResults?: (file: File) => void;
}

export function Setup({ schema, limits, checks, cells, form, setForm, onRun, onOpenResults }: Props) {
  const id = useId();
  const update = (part: Partial<FormState>) => setForm({ ...form, ...part });
  const setIn = (section: "duty" | "requirements" | "design_space" | "options", k: string, v: Json) =>
    update({ [section]: { ...form[section], [k]: v } } as Partial<FormState>);
  // v0.7.1: a flat cell (pouch, prismatic) takes fin plates, not side ribbons, and the reverse for cans.
  const flat = form.cellSource === "library" && cells[form.libraryCell]?.shape === "flat";
  const notFor = flat ? "ribbon" : "fins";
  const dsTopologies = (form.design_space.topologies as string[]) ?? [];
  const defaultTopologies = schema.design_space.topologies.default as string[];
  const topologiesUntouched = JSON.stringify(dsTopologies) === JSON.stringify(defaultTopologies);
  // Untouched, they stay the default: the server fits it to a flat cell (fins for the ribbon).
  const study = studyFromForm(
    topologiesUntouched || !dsTopologies.includes(notFor)
      ? form
      : { ...form, design_space: { ...form.design_space, topologies: dsTopologies.filter((t) => t !== notFor) } },
    schema,
  );
  const check = useServerCheck<Study, StudyCheck>(study, checks.checkStudy);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<ApiError | null>(null);
  const [presetNote, setPresetNote] = useState<string | null>(null); // v0.9.1.2: what an example finds

  const type = String(form.duty.type);
  const dutyKeys = schema.duty.uses[type] ?? [];
  // Rest and pack size apply to every duty; show the duty's own keys first.
  const ordered = [
    ...Object.keys(schema.duty.keys).filter((k) => dutyKeys.includes(k) && !["rest_h", "pack_kWh"].includes(k)),
    "pack_kWh",
    "rest_h",
  ].filter((k) => dutyKeys.includes(k));
  const ds = form.design_space;
  const topologies =
    flat && topologiesUntouched
      ? defaultTopologies.map((t) => (t === "ribbon" ? "fins" : t))
      : dsTopologies.filter((t) => t !== notFor);
  // Fillers and gaps have their own section (v0.6.21).
  const PCM_KEYS = ["fillers", "gaps_mm"];
  const showDesign = (k: string) =>
    PCM_KEYS.includes(k) || (flat && k === "packing") // flat cells stack face to face: no packing to choose
      ? false
      : k === "air_flows_g_s"
      ? topologies.includes("air")
      : k === "coolant_flows_g_s" || k === "chiller_C"
        ? topologies.includes("bottom") || topologies.includes("ribbon") || topologies.includes("fins")
        : true;

  const ready = check.state === "ok" && check.value.within_limits;
  const submit = async () => {
    setSubmitting(true);
    setSubmitError(null);
    try {
      await onRun(study);
    } catch (e) {
      setSubmitError(e instanceof ApiError ? e : new ApiError(String(e), 0));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form
      className="setup"
      onSubmit={(e) => {
        e.preventDefault();
        if (ready && !submitting) void submit();
      }}
    >
      <section className="card" aria-labelledby={`${id}-presets`}>
        <h2 id={`${id}-presets`}>Start from an example</h2>
        <SectionBrief id="examples" />
        {onOpenResults && <p className="muted">Or open results you downloaded earlier.</p>}
        <div className="presets">
          {presets.map((p) => (
            <button
              key={p.file}
              type="button"
              className="button button--secondary"
              onClick={() => {
                setForm(formFromStudy(schema, p.study as unknown as Record<string, Json>, form));
                setPresetNote("note" in p ? (p.note as string) : null);
              }}
            >
              {p.label}
            </button>
          ))}
          {onOpenResults && (
            <label className="button button--quiet file-button">
              Open a results file
              <input
                type="file"
                accept=".json,application/json"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) onOpenResults(f);
                  e.target.value = "";
                }}
              />
            </label>
          )}
        </div>
        {presetNote && (
          <div className="notice notice--info" role="status">
            <p>{presetNote}</p>
          </div>
        )}
      </section>

      <section className="card" aria-labelledby={`${id}-study`}>
        <h2 id={`${id}-study`}>Study</h2>
        <SectionBrief id="study" />
        <div className="grid">
          <div className="field">
            <label htmlFor={`${id}-name`}>Study name</label>
            <input
              id={`${id}-name`}
              type="text"
              value={form.name}
              placeholder="Optional"
              onChange={(e) => update({ name: e.target.value })}
            />
          </div>
          <Field
            path="top.ambient_C"
            rule={schema.top.ambient_C}
            value={form.ambient_C}
            onChange={(v) => update({ ambient_C: v })}
          />
        </div>
        <fieldset className="field field--group">
          <legend>Mode</legend>
          <div className="segmented" role="radiogroup" aria-label="Mode">
            {(["fast", "normal"] as const).map((m) => (
              <label key={m} className={form.mode === m ? "on" : ""}>
                <input type="radio" name={`${id}-mode`} checked={form.mode === m} onChange={() => update({ mode: m })} />
                {CHOICE_LABELS[m]}
              </label>
            ))}
          </div>
          <p className="field__help">
            {form.mode === "fast"
              ? "About 5× quicker. In our checks, peak temperatures came within about 0.1 K of normal mode, with the same picks. Good for exploring."
              : "The reference resolution: slower, for final numbers."}
          </p>
        </fieldset>
      </section>

      <CellPicker schema={schema} cells={cells} form={form} update={update} checkCell={checks.checkCell} profileCell={checks.profileCell} />

      <section className="card" aria-labelledby={`${id}-duty`}>
        <h2 id={`${id}-duty`}>Duty</h2>
        <SectionBrief id="duty" />
        <div className="grid">
          <Field
            path="duty.type"
            rule={schema.duty.keys.type}
            value={type}
            onChange={(v) => {
              const steps = form.duty.steps;
              // A custom duty starts with one segment to edit, rather than an error.
              const duty: Values = { ...form.duty, type: v };
              if (v === "segments" && !(Array.isArray(steps) && steps.length)) duty.steps = [[600, 1]];
              update({ duty });
            }}
          />
          {ordered
            .filter((k) => k !== "steps")
            .map((k) => (
              <Field
                key={k}
                path={`duty.${k}`}
                rule={schema.duty.keys[k]}
                value={form.duty[k] ?? null}
                onChange={(v) => setIn("duty", k, v)}
              />
            ))}
        </div>
        {dutyKeys.includes("steps") && (
          <Field
            path="duty.steps"
            rule={schema.duty.keys.steps}
            value={form.duty.steps ?? []}
            onChange={(v) => setIn("duty", "steps", v)}
          />
        )}
      </section>

      <section className="card" aria-labelledby={`${id}-req`}>
        <h2 id={`${id}-req`}>Limits</h2>
        <SectionBrief id="limits" />
        <div className="grid">
          {Object.entries(schema.requirements).map(([k, r]) => (
            <Field
              key={k}
              path={`requirements.${k}`}
              rule={r}
              value={form.requirements[k] ?? null}
              onChange={(v) => setIn("requirements", k, v)}
            />
          ))}
        </div>
      </section>

      <section className="card" aria-labelledby={`${id}-ds`}>
        <h2 id={`${id}-ds`}>Designs to compare</h2>
        <SectionBrief id="designs" />
        <div className="grid">
          {Object.entries(schema.design_space)
            .filter(([k]) => showDesign(k))
            .map(([k, r]) =>
              k === "topologies" ? (
                <Field
                  key={k}
                  path="design_space.topologies"
                  rule={{
                    ...r,
                    items: r.items && { ...r.items, choices: (r.items.choices ?? []).filter((c) => c !== notFor) },
                  }}
                  value={topologies}
                  onChange={(v) => setIn("design_space", k, v)}
                />
              ) : (
                <Field
                  key={k}
                  path={`design_space.${k}`}
                  rule={r}
                  value={ds[k] ?? null}
                  onChange={(v) => setIn("design_space", k, v)}
                />
              ),
            )}
        </div>
        {flat && (
          <p className="field__help">
            This is a flat cell, much bigger than a can: flows left at their defaults are scaled to its size, and
            the results' notes say to what.
          </p>
        )}
      </section>

      <PcmSection
        headingId={`${id}-pcm`}
        fillers={schema.design_space.fillers}
        gaps={schema.design_space.gaps_mm}
        values={ds}
        onChange={(k, v) => setIn("design_space", k, v)}
      />

      <details className="card">
        <summary>
          <h2>Advanced options</h2>
        </summary>
        <SectionBrief id="advanced" />
        <div className="grid">
          {/* prices (v0.11.0) is a mapping of price overrides: study files only */}
          {Object.entries(schema.options).filter(([k]) => k !== "prices").map(([k, r]) => (
            <Field
              key={k}
              path={`options.${k}`}
              rule={r}
              value={form.options[k] ?? null}
              onChange={(v) => setIn("options", k, v)}
            />
          ))}
        </div>
      </details>

      <div className="runbar" aria-live="polite">
        <StudyCheckView check={check} limits={limits} mode={form.mode} browser={checks.kind === "browser"} />
        {submitError && (
          <div className="notice notice--critical" role="alert">
            <p>
              <strong>{submitError.message}</strong>
              {submitError.retryAfterS !== undefined &&
                ` Try again in about ${Math.ceil(submitError.retryAfterS / 60)} min.`}
            </p>
            {submitError.problems.length > 0 && (
              <ul>
                {submitError.problems.map((p) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
            )}
          </div>
        )}
        <div className="runbar__actions">
          <button
            type="button"
            className="button button--quiet"
            onClick={() => download(`${fileStem(study)}.yaml`, toYaml(study, YAML_HEAD), "application/yaml")}
          >
            Save as a study file
          </button>
          <button type="submit" className="button button--primary" disabled={!ready || submitting}>
            {submitting ? "Starting…" : "Run the study"}
          </button>
        </div>
      </div>
    </form>
  );
}

const YAML_HEAD = "PackTherm study, set up in the web app.\nRun it with: packtherm run <this file>";

function StudyCheckView({
  check,
  limits,
  mode,
  browser,
}: {
  check: ReturnType<typeof useServerCheck<Study, StudyCheck>>;
  limits: Limits | null;
  browser: boolean;
  mode: string;
}) {
  const cap = limits ? (mode === "fast" ? limits.max_designs_fast : limits.max_designs_normal) : null;
  if (check.state === "idle" || check.state === "checking")
    return <p className="status">{browser ? "Checking the study (the engine loads on a first visit)…" : "Checking the study…"}</p>;
  if (check.state === "error")
    return (
      <div className="notice notice--critical">
        <p>
          <strong>
            <span aria-hidden="true">✕ </span>
            {check.error.status === 422 ? "The study needs fixing:" : check.error.message}
          </strong>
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
  const c = check.value;
  if (!c.within_limits)
    return (
      <div className="notice notice--warning">
        <p>
          <strong>
            <span aria-hidden="true">! </span>Over the limits for this public server:
          </strong>
        </p>
        <ul>
          {c.problems.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
        <p className="muted">Remove some options, or save the study file and run it on your own machine.</p>
      </div>
    );
  return (
    <p className="status status--good">
      <span aria-hidden="true">✓ </span>
      {c.designs} design{c.designs === 1 ? "" : "s"} in {c.mode} mode
      {cap !== null ? ` (up to ${cap} allowed).` : ", run in your browser."}
    </p>
  );
}
