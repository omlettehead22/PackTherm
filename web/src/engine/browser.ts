// The in-browser engine: PackTherm running under Pyodide in a pool of Web
// Workers. One worker answers checks; a study's designs are spread over all
// of them, then the first one assembles the results (packtherm.browser).
import { ApiError } from "../api";
import type { CellCheck, CellProfile, Results, Study, StudyCheck, TestRead, TestsCheck, TestsDoc } from "../types";
import { WHEEL_MANIFEST } from "./config";
import { steadyFetch } from "./steady";

export type EngineState =
  | { phase: "idle" }
  /** `bytes`: received so far; `again`: a second attempt, after the first failed or stalled (v0.13.1). */
  | { phase: "loading"; bytes?: number; again?: boolean }
  | { phase: "ready"; version: string }
  | { phase: "failed"; message: string };

export type RunProgress =
  | { stage: "loading"; workers: number }
  | { stage: "designs" | "re-check"; done: number; total: number; etaS?: number; workers?: number };

/** A worker that says nothing for this long while loading is stuck. Python's own start-up is silent too, and
 * slow on a phone, so the second attempt waits twice as long. */
export const STUCK_MS = 90_000;
const ATTEMPTS = 2;

type Reply = { id: number; ok: boolean; value?: string; error?: string } | { id: number; done: number; total: number } | { beat: true; bytes: number };

class PyWorker {
  private worker: Worker;
  private next = 1;
  private pending = new Map<number, { resolve: (v: string) => void; reject: (e: Error) => void }>();
  private watch: ReturnType<typeof setTimeout> | undefined;
  /** It stopped by itself (out of memory, say): it would never answer again. */
  dead = false;
  /** Told how far a long call is (a fit, v0.15.1). */
  onSteps: ((done: number, total: number) => void) | undefined;
  readonly ready: Promise<string>;

  constructor(wheelUrls: string[], stuckMs = STUCK_MS, onBytes?: (bytes: number) => void) {
    this.worker = new Worker(new URL("./py.worker.ts", import.meta.url), { type: "module" });
    this.worker.onmessage = (e: MessageEvent<Reply>) => {
      if ("beat" in e.data) {
        heard();
        onBytes?.(e.data.bytes);
        return;
      }
      if ("done" in e.data) {
        this.onSteps?.(e.data.done, e.data.total);
        return;
      }
      const p = this.pending.get(e.data.id);
      if (!p) return;
      this.pending.delete(e.data.id);
      if (e.data.ok) p.resolve(e.data.value ?? "");
      else p.reject(new Error(e.data.error ?? "the engine failed"));
    };
    this.worker.onerror = (e) => this.stop(new Error(e.message || "the engine stopped"));
    // While it loads, a worker silent for too long is stopped rather than waited for.
    const heard = () => {
      clearTimeout(this.watch);
      this.watch = setTimeout(() => this.stop(new Error("the engine stopped loading")), stuckMs);
    };
    heard();
    this.ready = this.call("init", wheelUrls).finally(() => clearTimeout(this.watch));
    this.ready.catch(() => {}); // whoever waits for it hears; nobody waiting is not an error
  }

  private stop(why: Error | DOMException) {
    this.dead = true;
    this.worker.terminate();
    for (const p of this.pending.values()) p.reject(why);
    this.pending.clear();
  }

  /** `transfer`: buffers handed over rather than copied (a test file's bytes, v0.15.0). */
  call(fn: string, args: unknown[], transfer: Transferable[] = []): Promise<string> {
    const id = this.next++;
    return new Promise((resolve, reject) => {
      if (this.dead) return reject(new Error("the engine stopped"));
      this.pending.set(id, { resolve, reject });
      this.worker.postMessage({ id, fn, args }, transfer);
    });
  }

  terminate() {
    this.stop(new DOMException("Cancelled", "AbortError"));
  }
}

type Answer<T> = ({ ok: true } & T) | { ok: false; error: string; errors: string[] };

const parse = <T>(text: string): T => {
  const a = JSON.parse(text) as Answer<T>;
  if (!a.ok) throw new ApiError(a.error, 422, a.errors);
  return a as T;
};

/** How many workers to run designs on: one per core, leaving one for the page, at most 4 (memory). */
export function poolSize(cores = navigator.hardwareConcurrency || 2): number {
  return Math.max(1, Math.min(4, cores - 1));
}

export class BrowserEngine {
  readonly kind = "browser" as const;
  private main: PyWorker | null = null;
  private booting: { worker?: PyWorker; stopped: boolean; done: Promise<PyWorker> } | null = null;
  private extra: PyWorker[] = [];
  private wheel: Promise<string[]> | null = null;
  private state: EngineState = { phase: "idle" };
  private listeners = new Set<(s: EngineState) => void>();

  getState = () => this.state;

  subscribe(fn: (s: EngineState) => void): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  private set(s: EngineState) {
    this.state = s;
    for (const fn of this.listeners) fn(s);
  }

  /** PackTherm's wheel, then the pure-Python wheels it needs beyond Pyodide's own packages (v0.6.12). */
  private wheelUrl(): Promise<string[]> {
    this.wheel ??= steadyFetch(WHEEL_MANIFEST)
      .then((r) => {
        if (!r.ok) throw new Error(`no engine package here (${r.status})`);
        return r.json() as Promise<{ wheel: string; deps?: string[] }>;
      })
      .then((m) =>
        [m.wheel, ...(m.deps ?? [])].map((w) => new URL(w, new URL(WHEEL_MANIFEST, window.location.href)).href),
      )
      .catch((e: unknown) => {
        this.wheel = null; // try again next time
        throw e;
      });
    return this.wheel;
  }

  /** Start the first worker (downloads Python and PackTherm on a first visit). */
  async start(): Promise<PyWorker> {
    try {
      return await this.startWorker();
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") throw e;
      // What a visitor can act on; the cause stays in the header's details.
      throw new ApiError(LOAD_FAILED, 0);
    }
  }

  private startWorker(): Promise<PyWorker> {
    if (this.main && !this.main.dead) return Promise.resolve(this.main);
    this.main = null;
    if (!this.booting) {
      const b = { stopped: false } as NonNullable<BrowserEngine["booting"]>;
      this.booting = b;
      b.done = this.boot(b).finally(() => {
        if (this.booting === b) this.booting = null;
      });
    }
    return this.booting.done;
  }

  /** Load the first worker. One that fails or gets stuck is replaced once, from the files already kept (v0.13.1). */
  private async boot(b: NonNullable<BrowserEngine["booting"]>): Promise<PyWorker> {
    const cancelled = () => new DOMException("Cancelled", "AbortError");
    for (let attempt = 1; ; attempt++) {
      const again = attempt > 1;
      this.set({ phase: "loading", again });
      try {
        const url = await this.wheelUrl();
        if (b.stopped) throw cancelled();
        b.worker = new PyWorker(url, STUCK_MS * attempt, (bytes) => {
          if (!b.stopped) this.set({ phase: "loading", bytes, again });
        });
        const version = await b.worker.ready;
        if (b.stopped) throw cancelled();
        this.main = b.worker;
        this.set({ phase: "ready", version });
        return this.main;
      } catch (e) {
        b.worker?.terminate();
        if (b.stopped) throw cancelled(); // stopped on purpose: the state is no longer this load's
        if (attempt >= ATTEMPTS) {
          this.set({ phase: "failed", message: e instanceof Error ? e.message : String(e) });
          throw e;
        }
      }
    }
  }

  async checkCell(cell: unknown): Promise<CellCheck> {
    const w = await this.start();
    return parse<CellCheck>(await w.call("check_cell", [JSON.stringify(cell)]));
  }

  /** Your own cell's profile (v0.9.0), worked out by the engine. */
  async profileCell(cell: unknown): Promise<CellProfile> {
    const w = await this.start();
    return parse<CellProfile>(await w.call("profile_cell", [JSON.stringify(cell)]));
  }

  async checkStudy(study: Study): Promise<StudyCheck> {
    const w = await this.start();
    return parse<StudyCheck>(await w.call("check_study", [JSON.stringify(study)]));
  }

  /** One test file, read and described (v0.15.0). It stays in this browser: the worker is on this computer. */
  async readTest(name: string, data: ArrayBuffer, columns: Record<string, string>): Promise<TestRead> {
    const w = await this.start();
    return JSON.parse(await w.call("read_test", [name, new Uint8Array(data), JSON.stringify({ columns })], [data])) as TestRead;
  }

  /** Whether a set of tests makes a fit, and its test list if so (v0.15.0). */
  async checkTests(doc: TestsDoc): Promise<TestsCheck> {
    const w = await this.start();
    return parse<TestsCheck>(await w.call("check_tests", [JSON.stringify(doc)]));
  }

  /**
   * Fit a cell to test files (v0.15.1), in a worker of its own, so the page's checks go on meanwhile. The
   * files and the fit stay in this browser. Rejects with an AbortError if cancelled.
   */
  async fitTests(
    doc: TestsDoc & { like: string | null },
    files: { name: string; file: Blob }[],
    progress: (done: number, total: number) => void,
    signal: AbortSignal,
  ): Promise<Record<string, unknown>> {
    await this.start(); // the engine's files are then in the browser's cache
    if (signal.aborted) throw new DOMException("Cancelled", "AbortError");
    const w = new PyWorker(await this.wheelUrl());
    const stop = () => w.terminate();
    signal.addEventListener("abort", stop);
    try {
      await w.ready;
      w.onSteps = progress;
      for (const f of files) {
        const data = await f.file.arrayBuffer();
        await w.call("keep_test", [f.name, new Uint8Array(data)], [data]);
      }
      return parse<{ cell: Record<string, unknown> }>(await w.call("fit_tests", [JSON.stringify(doc)])).cell;
    } finally {
      signal.removeEventListener("abort", stop);
      w.terminate();
    }
  }

  /** What each running worker downloaded (diagnostics: the end-to-end check reports it). */
  async downloadStats(): Promise<unknown[]> {
    const pool = [this.main, ...this.extra].filter((w): w is PyWorker => w !== null);
    return Promise.all(pool.map(async (w) => JSON.parse(await w.call("stats", [])) as unknown));
  }

  /** Run a study across the pool. Rejects with an AbortError if cancelled. */
  async run(study: Study, progress: (p: RunProgress) => void, signal: AbortSignal): Promise<Results> {
    const doc = JSON.stringify(study);
    const size = poolSize();
    const onAbort = () => this.stopAll();
    signal.addEventListener("abort", onAbort);
    try {
      progress({ stage: "loading", workers: size });
      if (signal.aborted) throw new DOMException("Cancelled", "AbortError");
      const main = await this.start();
      const url = await this.wheelUrl();
      this.extra = this.extra.filter((w) => !w.dead);
      while (this.extra.length < size - 1) this.extra.push(new PyWorker(url));
      // A worker that fails to load is left out rather than failing the run.
      const loaded = await Promise.allSettled(this.extra.map((w) => w.ready));
      this.extra = this.extra.filter((_, i) => loaded[i].status === "fulfilled");
      const pool = [main, ...this.extra];
      if (signal.aborted) throw new DOMException("Cancelled", "AbortError");

      const { designs: n } = parse<StudyCheck>(await main.call("check_study", [doc]));
      const t0 = performance.now();
      const workers = pool.length;
      progress({ stage: "designs", done: 0, total: n, workers }); // loaded: the bar leaves its loading state
      const rows = await this.spread(pool, n, (i) => ["evaluate", [doc, i, false]], (done) => {
        const per = (performance.now() - t0) / 1000 / done;
        progress({ stage: "designs", done, total: n, etaS: per * (n - done), workers });
      }, signal);

      const rechecks: Record<string, string> = {};
      for (;;) {
        const elapsed = (performance.now() - t0) / 1000;
        const out = parse<{ need?: (number | string)[]; results?: Results }>(
          await main.call("finish", [doc, JSON.stringify(rows), JSON.stringify(rechecks), elapsed]),
        );
        if (out.results) return out.results;
        const need = out.need ?? [];
        // A number is a design to re-check at worst case; a text is a design at another flow (v0.7.5).
        const got = await this.spread(
          pool,
          need.length,
          (k) => {
            const n = need[k];
            return typeof n === "string" ? ["evaluate_design", [doc, n]] : ["evaluate", [doc, n, true]];
          },
          (done) => progress({ stage: "re-check", done, total: need.length, workers }),
          signal,
        );
        need.forEach((i, k) => (rechecks[String(i)] = got[k]));
      }
    } finally {
      signal.removeEventListener("abort", onAbort);
    }
  }

  /** Jobs 0..n-1 over the pool, each worker taking the next job as it frees up; results in order. */
  private async spread(
    pool: PyWorker[],
    n: number,
    job: (k: number) => [string, unknown[]],
    onDone: (done: number) => void,
    signal: AbortSignal,
  ): Promise<string[]> {
    const out = new Array<string>(n);
    let nextJob = 0;
    let done = 0;
    await Promise.all(
      pool.map(async (w) => {
        while (nextJob < n) {
          if (signal.aborted) throw new DOMException("Cancelled", "AbortError");
          const k = nextJob++;
          const [fn, args] = job(k);
          out[k] = await w.call(fn, args);
          onDone(++done);
        }
      }),
    );
    return out;
  }

  /** Cancel: stop every worker. The next check or run starts fresh ones (from the browser's cache). */
  private stopAll() {
    if (this.booting) {
      this.booting.stopped = true;
      this.booting.worker?.terminate();
      this.booting = null;
    }
    this.main?.terminate();
    for (const w of this.extra) w.terminate();
    this.main = null;
    this.extra = [];
    this.set({ phase: "idle" });
  }
}

export const LOAD_FAILED =
  "The simulation engine could not load. Check your internet connection, then choose Try again at the top of the page. (It needs a recent Chrome, Edge, Firefox or Safari.)";

export const browserEngine = new BrowserEngine();
