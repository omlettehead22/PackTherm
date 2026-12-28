// Your own cell's test files (v0.15.0): dropped here, read by PackTherm in this browser, each given a part in a
// fit, and checked together for what a fit still needs. Nothing is sent anywhere.
import { useEffect, useId, useMemo, useRef, useState, type Dispatch, type SetStateAction } from "react";
import { LineChart } from "../chart/LineChart";
import type { TestInfo, TestRead, TestRole, TestsCheck, TestsDoc } from "../types";
import { download } from "./download";
import { SectionBrief } from "./SectionBrief";

export interface TestEngine {
  readTest: (name: string, data: ArrayBuffer, columns: Record<string, string>) => Promise<TestRead>;
  checkTests: (doc: TestsDoc) => Promise<TestsCheck>;
}

interface Item {
  name: string;
  file: Blob;
  /** The part it plays, when set by the sample or the user rather than guessed. */
  asRole?: TestRole;
  read: { state: "reading" } | { state: "ok"; test: TestInfo } | { state: "failed"; error: string; columns?: string[]; missing?: string[] };
  role: TestRole;
  at: string; // as typed
}

export interface TestsState {
  items: Item[];
  name: string;
  capacity: string;
  credit: string | null;
}

export const emptyTests: TestsState = { items: [], name: "", capacity: "", credit: null };

/** As packtherm.intake.ROLES. */
export const ROLE_NAMES: [TestRole, string][] = [
  ["slow", "Slow discharge"],
  ["pulses", "Pulse test (HPPC)"],
  ["steps", "Discharge in steps"],
  ["discharge", "Steady discharge"],
  ["cycle", "Drive cycle"],
  ["slow_charge", "Slow charge"],
  ["check", "Keep for checking"],
  ["skip", "Leave out"],
];

const MAX_MB = 100;
const SAMPLES = `${import.meta.env.BASE_URL}samples/`;

/** A number as typed, or null when it isn't one. */
const num = (s: string) => (s.trim() !== "" && Number.isFinite(+s) ? +s : null);
const n3 = (v: number) => String(+v.toPrecision(3));

interface Props {
  engine: TestEngine;
  state: TestsState;
  setState: Dispatch<SetStateAction<TestsState>>;
  onBack: () => void;
}

export function TestFiles({ engine, state, setState, onBack }: Props) {
  const id = useId();
  const [over, setOver] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [fetching, setFetching] = useState(false);
  const { items } = state;

  const change = (name: string, f: (i: Item) => Item) =>
    setState((s) => ({ ...s, items: s.items.map((i) => (i.name === name ? f(i) : i)) }));

  const read = async (item: Item, columns: Record<string, string> = {}) => {
    const { name, file } = item;
    // A file replaced or removed while it was being read: its answer is dropped.
    const mine = (f: (i: Item) => Item) => change(name, (i) => (i.file === file ? f(i) : i));
    try {
      if (file.size > MAX_MB * 1e6) throw new Error(`larger than ${MAX_MB} MB: too big to read in a browser. Split it, or use packtherm data`);
      const r = await engine.readTest(name, await file.arrayBuffer(), columns);
      if (r.ok)
        mine((i) => ({
          ...i,
          read: { state: "ok", test: r.test },
          role: i.asRole ?? r.test.role,
          at: r.test.at_C === null ? "" : String(r.test.at_C),
        }));
      else mine((i) => ({ ...i, read: { state: "failed", error: r.error, columns: r.columns, missing: r.missing } }));
    } catch (e) {
      mine((i) => ({ ...i, read: { state: "failed", error: e instanceof Error ? e.message : String(e) } }));
    }
  };

  const add = async (files: { name: string; file: Blob; role?: TestRole }[]) => {
    const fresh: Item[] = files.map((f) => ({
      name: f.name,
      file: f.file,
      asRole: f.role,
      read: { state: "reading" },
      role: "skip",
      at: "",
    }));
    const names = new Set(fresh.map((f) => f.name));
    setState((s) => ({ ...s, items: [...s.items.filter((i) => !names.has(i.name)), ...fresh] }));
    for (const f of fresh) await read(f); // one at a time: they share one engine
  };

  const sample = async () => {
    setProblem(null);
    setFetching(true);
    try {
      const get = async (f: string) => {
        const r = await fetch(SAMPLES + f);
        if (!r.ok) throw new Error(`${f}: ${r.status}`);
        return r;
      };
      const index = (await (await get("index.json")).json()) as {
        name: string;
        rated_capacity_Ah: number;
        credit: string;
        files: { file: string; role?: TestRole }[];
      };
      const files = await Promise.all(
        index.files.map(async (f) => ({ name: f.file, role: f.role, file: await (await get(f.file)).blob() })),
      );
      setState({ items: [], name: index.name, capacity: String(index.rated_capacity_Ah), credit: index.credit });
      void add(files);
    } catch (e) {
      setProblem(`The sample could not be downloaded (${e instanceof Error ? e.message : String(e)}). Try again.`);
    } finally {
      setFetching(false);
    }
  };

  const reading = items.filter((i) => i.read.state === "reading").length;
  const failed = items.filter((i) => i.read.state === "failed").length;

  return (
    <section className="card" aria-labelledby={`${id}-h`}>
      <h1 id={`${id}-h`}>Your cell's test files</h1>
      <SectionBrief id="tests" />
      <div
        className={"drop" + (over ? " drop--over" : "")}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          void add([...e.dataTransfer.files].map((file) => ({ name: file.name, file })));
        }}
      >
        <label className="button button--primary file-button">
          Choose files
          <input
            type="file"
            multiple
            accept=".csv,.tsv,.txt,.mat,.gz,.xlsx,.xls"
            onChange={(e) => {
              void add([...(e.target.files ?? [])].map((file) => ({ name: file.name, file })));
              e.target.value = ""; // so the same file can be chosen again
            }}
          />
        </label>
        <p>or drop them here. They stay on your computer: nothing is uploaded.</p>
        {items.length === 0 && (
          <button type="button" className="button button--secondary" onClick={() => void sample()} disabled={fetching}>
            {fetching ? "Getting the sample…" : "Try a sample cell"}
          </button>
        )}
      </div>
      {problem && (
        <div className="notice notice--critical" role="alert">
          <p>{problem}</p>
        </div>
      )}
      {state.credit && <p className="muted small">Sample data: {state.credit}</p>}
      <p className="status" role="status">
        {reading > 0 && `Reading ${reading} file${reading > 1 ? "s" : ""} (the engine may have to start first)…`}
      </p>

      {items.length > 0 && (
        <>
          {reading === 0 && failed < items.length && (
            <Verdict engine={engine} state={state} setState={setState} failed={failed} />
          )}
          <h2>The files</h2>
          <ul className="tests" aria-label="Test files">
            {items.map((i) => (
              <TestRow
                key={i.name}
                item={i}
                onRole={(role) => change(i.name, (x) => ({ ...x, role, asRole: role }))}
                onAt={(at) => change(i.name, (x) => ({ ...x, at }))}
                onColumns={(columns) => {
                  change(i.name, (x) => ({ ...x, read: { state: "reading" } }));
                  void read(i, columns);
                }}
                onRemove={() => setState((s) => ({ ...s, items: s.items.filter((x) => x.name !== i.name) }))}
              />
            ))}
          </ul>
        </>
      )}
      <p>
        {items.length > 0 && (
          <button type="button" className="button button--quiet" onClick={() => setState(emptyTests)}>
            Remove all files
          </button>
        )}
        <button type="button" className="button button--quiet" onClick={onBack}>
          Back to the study
        </button>
      </p>
    </section>
  );
}

function TestRow({
  item,
  onRole,
  onAt,
  onColumns,
  onRemove,
}: {
  item: Item;
  onRole: (r: TestRole) => void;
  onAt: (at: string) => void;
  onColumns: (c: Record<string, string>) => void;
  onRemove: () => void;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const { read, name } = item;
  const remove = (
    <button type="button" className="button button--quiet test__remove" onClick={onRemove} aria-label={`Remove ${name}`}>
      Remove
    </button>
  );
  if (read.state !== "ok")
    return (
      <li className="test">
        <div className="test__head test__head--plain">
          <p className="test__name">{name}</p>
          {remove}
        </div>
        {read.state === "reading" ? (
          <p className="test__facts">Waiting to be read…</p>
        ) : read.missing && read.columns ? (
          <ColumnQuestion missing={read.missing} columns={read.columns} onColumns={onColumns} />
        ) : (
          <p className="field__problem">Not read: {read.error}.</p>
        )}
      </li>
    );
  const t = read.test;
  const used = item.role !== "skip";
  const problems = t.problems[item.role] ?? [];
  const guessed = item.role === t.role;
  return (
    <li className="test">
      <div className="test__head">
        <p className="test__name">{name}</p>
        <div className="field">
          <label htmlFor={`${id}-role`}>Use it as</label>
          <select id={`${id}-role`} value={item.role} onChange={(e) => onRole(e.target.value as TestRole)}>
            {ROLE_NAMES.map(([k, label]) => (
              <option key={k} value={k}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div className={"field" + (used && num(item.at) === null ? " field--bad" : "")}>
          <label htmlFor={`${id}-at`}>
            Tested at <span className="unit">(°C)</span>
          </label>
          <input id={`${id}-at`} type="number" step="any" value={item.at} onChange={(e) => onAt(e.target.value)} />
        </div>
        {remove}
      </div>
      <p className="test__facts">
        {t.duration_h >= 3 ? `${n3(t.duration_h)} h` : `${n3(t.duration_h * 60)} min`}, a sample every {n3(t.step_s)} s,{" "}
        {t.current_A && `${n3(t.current_A[0])} to ${n3(t.current_A[1])} A, `}
        {t.voltage_V && `${t.voltage_V[0].toFixed(2)} to ${t.voltage_V[1].toFixed(2)} V`}
        {t.temperature_C && `, cell ${t.temperature_C[0].toFixed(0)} to ${t.temperature_C[1].toFixed(0)} °C`}.{" "}
        {guessed ? `Sorted like this because ${t.role_why}. ` : ""}
        Temperature: {t.at_why}.
      </p>
      {(problems.length > 0 || t.warnings.length > 0) && (
        <ul className="test__problems">
          {problems.map((p) => (
            <li key={p.text} className={p.stops ? "stops" : undefined}>
              {p.text}
            </li>
          ))}
          {t.warnings.map((w) => (
            <li key={w}>In the file: {w}.</li>
          ))}
        </ul>
      )}
      <details onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
        <summary>Plots, and how the file was read</summary>
        {open && <Plots t={t} />}
      </details>
    </li>
  );
}

function Plots({ t }: { t: TestInfo }) {
  const minutes = t.duration_h < 3;
  const x = useMemo(() => t.trace.t_h.map((h) => (minutes ? h * 60 : h)), [t, minutes]);
  const xLabel = minutes ? "Time (min)" : "Time (h)";
  const chart = (title: string, y: (number | null)[], unit: string, color: string, zeroLine = false) => (
    <LineChart
      title={title}
      x={x}
      series={[{ name: title, color, y }]}
      xLabel={xLabel}
      yLabel={unit}
      yUnit={unit}
      xFormat={(v) => n3(v)}
      fromZero={zeroLine}
      zeroLine={zeroLine}
      height={200}
      description={`${title} of ${t.name} against time`}
    />
  );
  return (
    <>
      <div className="test__plots">
        {chart("Voltage", t.trace.voltage_V, "V", "var(--series-1)")}
        {chart("Current (+ = discharge)", t.trace.current_A, "A", "var(--series-3)", true)}
        {t.trace.temperature_C && chart("Cell temperature", t.trace.temperature_C, "°C", "var(--series-2)")}
      </div>
      <p className="muted small">
        {t.samples.toLocaleString("en-GB")} samples{t.samples > x.length ? `, ${x.length} of them drawn (each stretch's lowest and highest voltage)` : ""}.
        Columns: {Object.entries(t.columns).map(([k, v]) => `${k.replace("_", " ")} from "${v}"`).join(", ")}.
        {t.conversions.length > 0 && ` Converted: ${t.conversions.join("; ")}.`}
      </p>
    </>
  );
}

function ColumnQuestion({
  missing,
  columns,
  onColumns,
}: {
  missing: string[];
  columns: string[];
  onColumns: (c: Record<string, string>) => void;
}) {
  const id = useId();
  const [pick, setPick] = useState<Record<string, string>>({});
  const ready = missing.every((m) => pick[m]) && new Set(missing.map((m) => pick[m])).size === missing.length;
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (ready) onColumns(pick);
      }}
    >
      <p>Its columns have names PackTherm doesn't know. Which is which?</p>
      <div className="test__plots">
        {missing.map((m) => (
          <div className="field" key={m}>
            <label htmlFor={`${id}-${m}`}>{m[0].toUpperCase() + m.slice(1)}</label>
            <select id={`${id}-${m}`} value={pick[m] ?? ""} onChange={(e) => setPick({ ...pick, [m]: e.target.value })}>
              <option value="">Choose a column</option>
              {columns.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
        ))}
      </div>
      <button type="submit" className="button button--secondary" disabled={!ready}>
        Read it with these
      </button>
    </form>
  );
}

function Verdict({
  engine,
  state,
  setState,
  failed,
}: {
  engine: TestEngine;
  state: TestsState;
  setState: Props["setState"];
  failed: number;
}) {
  const id = useId();
  const [check, setCheck] = useState<TestsCheck | null>(null);
  const [error, setError] = useState<string | null>(null);
  const last = useRef(0);
  const doc = useMemo<TestsDoc>(
    () => ({
      name: state.name,
      rated_capacity_Ah: (num(state.capacity) ?? 0) > 0 ? num(state.capacity) : null,
      tests: state.items.flatMap((i) => {
        if (i.read.state !== "ok") return [];
        const { trace: _, ...t } = i.read.test;
        return [{ ...t, role: i.role, at_C: num(i.at) }];
      }),
    }),
    [state],
  );
  useEffect(() => {
    const mine = ++last.current;
    setCheck(null); // the old answer is for other tests
    const wait = setTimeout(() => {
      engine.checkTests(doc).then(
        (c) => {
          if (last.current !== mine) return;
          setCheck(c);
          setError(null);
        },
        (e: unknown) => last.current === mine && setError(e instanceof Error ? e.message : String(e)),
      );
    }, 250);
    return () => clearTimeout(wait);
  }, [engine, doc]);

  const list = check?.test_list;
  return (
    <section aria-labelledby={`${id}-h`}>
      <h2 id={`${id}-h`}>Are these enough for a fit?</h2>
      <div aria-live="polite">
        {error && <p className="field__problem">Could not check them: {error}</p>}
        {!check && !error && <p className="status">Checking…</p>}
        {check && (
          <div className={"notice " + (check.ready ? "notice--info" : "notice--warning")}>
            <p>
              <strong>
                {!check.ready
                  ? "Not yet."
                  : check.studies
                    ? "Yes, and design studies could use the fitted cell."
                    : "Yes, but design studies couldn't use the fitted cell yet."}
              </strong>{" "}
              {check.ready && `A fit would cover ${check.temperatures.map((t) => `${t} °C`).join(", ")}.`}
              {!check.ready && "Still needed:"}
            </p>
            {check.missing.length > 0 && (
              <ul>
                {check.missing.map((m) => (
                  <li key={m}>{m}</li>
                ))}
              </ul>
            )}
          </div>
        )}
        {failed > 0 && (
          <p>
            {failed} file{failed > 1 ? "s were" : " was"} not read, so {failed > 1 ? "they don't" : "it doesn't"} count here.
          </p>
        )}
        {check && check.advice.length > 0 && (
          <>
            <h3>Worth knowing</h3>
            <ul>
              {check.advice.map((m) => (
                <li key={m}>{m}</li>
              ))}
            </ul>
          </>
        )}
      </div>
      <div className="test__plots">
        <div className="field">
          <label htmlFor={`${id}-n`}>Cell name</label>
          <input id={`${id}-n`} type="text" value={state.name} onChange={(e) => setState((s) => ({ ...s, name: e.target.value }))} />
        </div>
        <div className="field">
          <label htmlFor={`${id}-c`}>
            Rated capacity <span className="unit">(Ah, optional)</span>
          </label>
          <input
            id={`${id}-c`}
            type="number"
            min="0"
            step="any"
            value={state.capacity}
            onChange={(e) => setState((s) => ({ ...s, capacity: e.target.value }))}
          />
        </div>
      </div>
      <button type="button" className="button button--primary" disabled={!list} onClick={() => list && download("tests.yaml", list, "text/yaml")}>
        Download the test list
      </button>
      <p className="muted">
        The fit itself doesn't run on this page yet. With PackTherm installed, put the test list in the folder with your
        files and run <code>packtherm fit tests.yaml</code>. It takes discharges and drive cycles to start from full. For studies to use the fitted cell, name a library cell of the
        same size and mass in the test list (<code>like:</code>).{" "}
        <a href="https://github.com/omlettehead22/PackTherm/blob/main/docs/FITTING.md">How fitting works</a>.
      </p>
    </section>
  );
}
