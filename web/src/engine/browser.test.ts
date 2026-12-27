// The in-browser engine's scheduling, with a stand-in for the Pyodide worker:
// designs spread over the pool, then the finish / re-check loop. (The real
// worker, Pyodide and packtherm.browser are checked end to end in CI.)
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BrowserEngine, poolSize, STUCK_MS, type EngineState } from "./browser";

const calls: { worker: number; fn: string; args: unknown[] }[] = [];
let workers = 0;
/** Workers that never finish loading, by number (v0.13.1). */
const stuck = new Set<number>();
const made: FakeWorker[] = [];

class FakeWorker {
  onmessage: ((e: MessageEvent) => void) | null = null;
  onerror: ((e: ErrorEvent) => void) | null = null;
  n = ++workers;
  terminated = false;
  constructor() {
    made.push(this);
  }
  postMessage({ id, fn, args }: { id: number; fn: string; args: unknown[] }) {
    calls.push({ worker: this.n, fn, args });
    if (fn === "init" && stuck.has(this.n)) return;
    let value: string;
    if (fn === "init") value = "0.5.6";
    else if (fn === "check_study") value = JSON.stringify({ ok: true, designs: 5, mode: "fast", within_limits: true, problems: [] });
    else if (fn === "evaluate") value = `row${args[1]}${args[2] ? "-worst" : ""}`;
    else if (fn === "evaluate_design") value = `probe-${String(args[1])}`;
    else if (fn === "finish") {
      const rechecks = JSON.parse(String(args[2])) as Record<string, string>;
      value = Object.keys(rechecks).length
        ? JSON.stringify({ ok: true, results: { rows: JSON.parse(String(args[1])), rechecks } })
        : JSON.stringify({ ok: true, need: [3, 1, "flow:{}"] });
    } else value = JSON.stringify({ ok: false, error: "unknown", errors: [] });
    setTimeout(() => this.onmessage?.({ data: { id, ok: true, value } } as MessageEvent), 1);
  }
  terminate() {
    this.terminated = true;
  }
}

beforeEach(() => {
  calls.length = 0;
  workers = 0;
  stuck.clear();
  made.length = 0;
  vi.stubGlobal("Worker", FakeWorker);
  vi.stubGlobal("navigator", { hardwareConcurrency: 4 });
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify({ wheel: "packtherm-0.5.6-py3-none-any.whl" }))),
  );
});
afterEach(() => vi.unstubAllGlobals());

describe("the in-browser engine", () => {
  it("uses a worker per core, leaving one for the page, up to four", () => {
    expect([1, 2, 4, 8, 16].map(poolSize)).toEqual([1, 1, 3, 4, 4]);
  });

  it("spreads the designs over the pool, then re-checks what finish asks for", async () => {
    const engine = new BrowserEngine();
    const seen: string[] = [];
    const out = (await engine.run(
      { packtherm_study: 1, cell: "M50", duty: { type: "constant" } },
      (p) => seen.push(p.stage === "loading" ? "loading" : `${p.stage} ${p.done}/${p.total}`),
      new AbortController().signal,
    )) as unknown as { rows: string[]; rechecks: Record<string, string> };
    expect(out.rows).toEqual(["row0", "row1", "row2", "row3", "row4"]); // in design order
    expect(out.rechecks).toEqual({ "3": "row3-worst", "1": "row1-worst", "flow:{}": "probe-flow:{}" });
    const evaluated = calls.filter((c) => c.fn === "evaluate" && c.args[2] === false);
    expect(new Set(evaluated.map((c) => c.worker)).size).toBe(3); // all three workers took designs
    expect(seen[0]).toBe("loading");
    expect(seen).toContain("designs 5/5");
    expect(seen).toContain("re-check 3/3");
  });

  it("turns a Python-side error into a message with its field errors", async () => {
    const engine = new BrowserEngine();
    const w = FakeWorker.prototype.postMessage;
    FakeWorker.prototype.postMessage = function (this: FakeWorker, m) {
      if (m.fn === "check_cell") {
        const value = JSON.stringify({ ok: false, error: "Invalid cell", errors: ["mass_g: in kg?"] });
        setTimeout(() => this.onmessage?.({ data: { id: m.id, ok: true, value } } as MessageEvent), 1);
      } else w.call(this, m);
    };
    await expect(engine.checkCell({})).rejects.toMatchObject({ message: "Invalid cell", problems: ["mass_g: in kg?"] });
    FakeWorker.prototype.postMessage = w;
  });

  it("stops every worker when cancelled", async () => {
    const engine = new BrowserEngine();
    const ctl = new AbortController();
    const run = engine.run({ packtherm_study: 1, cell: "M50", duty: { type: "constant" } }, () => ctl.abort(), ctl.signal);
    await expect(run).rejects.toMatchObject({ name: "AbortError" });
    expect(engine.getState().phase).toBe("idle");
  });

  describe("recovers from a load that gets stuck (v0.13.1)", () => {
    beforeEach(() => vi.useFakeTimers());
    afterEach(() => vi.useRealTimers());
    const watch = (engine: BrowserEngine) => {
      const seen: EngineState[] = [];
      engine.subscribe((s) => seen.push(s));
      return seen;
    };

    it("replaces a stuck worker once, and says it is trying again", async () => {
      stuck.add(1);
      const engine = new BrowserEngine();
      const seen = watch(engine);
      const start = engine.start();
      await vi.advanceTimersByTimeAsync(STUCK_MS + 100);
      await start;
      expect(made.map((w) => w.terminated)).toEqual([true, false]);
      expect(seen.map((s) => [s.phase, "again" in s && s.again])).toEqual([
        ["loading", false],
        ["loading", true],
        ["ready", false],
      ]);
    });

    it("waits as long as bytes keep arriving", async () => {
      stuck.add(1);
      const engine = new BrowserEngine();
      const seen = watch(engine);
      void engine.start();
      for (let k = 1; k <= 5; k++) {
        await vi.advanceTimersByTimeAsync(STUCK_MS * 0.9);
        made[0].onmessage?.({ data: { beat: true, bytes: k * 1e6 } } as MessageEvent);
      }
      expect(made).toHaveLength(1);
      expect(seen.at(-1)).toEqual({ phase: "loading", bytes: 5e6, again: false });
    });

    it("says so after a second failure, and loads when asked to try again", async () => {
      stuck.add(1).add(2);
      const engine = new BrowserEngine();
      const start = engine.start().catch((e: Error) => e.message);
      await vi.advanceTimersByTimeAsync(STUCK_MS * 3 + 100); // the second attempt waits twice as long
      expect(await start).toMatch(/could not load.*Try again/);
      expect(engine.getState().phase).toBe("failed");
      const again = engine.start();
      await vi.advanceTimersByTimeAsync(100);
      await again;
      expect(engine.getState().phase).toBe("ready");
    });

    it("cancelling while it loads stops the load, and doesn't start another", async () => {
      stuck.add(1);
      const engine = new BrowserEngine();
      const ctl = new AbortController();
      const run = engine.run({ packtherm_study: 1, cell: "M50", duty: { type: "constant" } }, () => {}, ctl.signal).catch((e: Error) => e.name);
      await vi.advanceTimersByTimeAsync(100);
      ctl.abort();
      expect(await run).toBe("AbortError");
      await vi.advanceTimersByTimeAsync(STUCK_MS * 4);
      expect(made).toHaveLength(1);
      expect(engine.getState().phase).toBe("idle");
    });

    it("replaces a worker that stopped by itself", async () => {
      const engine = new BrowserEngine();
      const first = engine.start();
      await vi.advanceTimersByTimeAsync(100);
      await first;
      made[0].onerror?.({ message: "out of memory" } as ErrorEvent);
      const check = engine.checkStudy({ packtherm_study: 1, cell: "M50", duty: { type: "constant" } });
      await vi.advanceTimersByTimeAsync(100);
      expect((await check).designs).toBe(5);
      expect(made).toHaveLength(2);
    });
  });
});
