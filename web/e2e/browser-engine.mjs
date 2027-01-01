// End-to-end check of the public site's in-browser engine, in headless Chromium:
//   1. load the site and wait for Pyodide + PackTherm to start;
//   2. run a small study (opened from a share link) and save its results file,
//      which e2e/compare.py checks against `packtherm run`;
//   3. time the hot road-trip example (39 designs, fast mode) and record how
//      much was downloaded, for the step summary;
//   4. (v0.11.2) open both cold presets, then run a small cold study with both kinds of heater and a
//      pre-warm, and save its results file, which compare.py checks too;
//   5. (v0.15.0) read the sample cell's test files, and find them enough for a fit;
//   6. (v0.13.1) load the site afresh with two downloads that never answer, and see it recover by itself.
// Usage: node e2e/browser-engine.mjs <site dir> <out dir>   (site dir from build_pages.py)
import { spawn } from "node:child_process";
import { cpSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { chromium } from "playwright";

const [site, outDir] = process.argv.slice(2).map((p) => resolve(p));
mkdirSync(outDir, { recursive: true });
const root = join(tmpdir(), "packtherm-site");
rmSync(root, { recursive: true, force: true });
cpSync(site, join(root, "PackTherm"), { recursive: true }); // as GitHub serves it
const server = spawn("python3", ["-m", "http.server", "8123", "--bind", "127.0.0.1", "--directory", root], { stdio: "ignore" });
await new Promise((r) => setTimeout(r, 1500));
const URL0 = "http://127.0.0.1:8123/PackTherm/";

// The small study of tests/test_browser.py: three designs, with a worst-case re-check.
const STUDY = {
  packtherm_study: 1, cell: "M50", mode: "fast", ambient_C: 25,
  duty: { type: "constant", c_rate: 1.0, rest_h: 1 },
  design_space: { topologies: ["air", "ribbon"], fillers: ["none", "RT31"], air_flows_g_s: [0.3], coolant_flows_g_s: [0.03], chiller_C: [] },
};
const enc = Buffer.from(JSON.stringify(STUDY)).toString("base64url");
// v0.11.2: a cold morning in four designs: film heaters (sealed) and a coolant heater (bottom plate), each
// with and without 3 kW, after 5 minutes' warming on the plug.
const COLD = {
  packtherm_study: 1, cell: "30T", mode: "fast", ambient_C: -10,
  duty: { type: "roadtrip", soc_start: 0.15, soc_arrive: 0.1, prewarm_min: 5, rest_h: 1 },
  design_space: { topologies: ["none", "bottom"], fillers: ["none"], coolant_flows_g_s: [0.05], chiller_C: [], heaters_kW: [0, 3] },
};
const encCold = Buffer.from(JSON.stringify(COLD)).toString("base64url");

const log = [];
const say = (s) => { console.log(s); log.push(s); };
const browser = await chromium.launch();
const context = await browser.newContext({ acceptDownloads: true });
let bytes = 0;
context.on("requestfinished", async (req) => {
  try { bytes += (await req.sizes()).responseBodySize; } catch { /* ignore */ }
});
const page = await context.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
page.on("console", (m) => m.type() === "error" && errors.push(m.text()));

try {
  let t = Date.now();
  await page.goto(`${URL0}#/study/${enc}`);
  await page.getByText(/Engine ready/).waitFor({ timeout: 600_000 });
  say(`Engine ready (first load, one worker): ${((Date.now() - t) / 1000).toFixed(1)} s; downloaded ${(bytes / 1e6).toFixed(1)} MB`);
  const firstLoad = bytes;

  const run = page.getByRole("button", { name: "Run the study" });
  await page.getByText(/\d+ designs? in fast mode/).waitFor({ timeout: 120_000 });
  t = Date.now();
  await run.click();
  await page.getByRole("heading", { name: "Every design" }).waitFor({ timeout: 900_000 });
  say(`Small study (3 designs, fast, pool loads on first run): ${((Date.now() - t) / 1000).toFixed(1)} s`);
  const dl = page.waitForEvent("download");
  await page.getByRole("button", { name: "Results (JSON)" }).click();
  await (await dl).saveAs(join(outDir, "browser_results.json"));

  await page.getByRole("button", { name: "New study" }).click();
  await page.getByRole("button", { name: "Hot motorway road trip" }).click();
  await page.getByText(/39 designs in fast mode/).waitFor({ timeout: 120_000 });
  t = Date.now();
  await run.click();
  await page.getByRole("heading", { name: "Every design" }).waitFor({ timeout: 1_800_000 });
  const secs = (Date.now() - t) / 1000;
  await page.getByRole("heading", { name: "How sure are these picks?" }).waitFor({ timeout: 5_000 }); // v0.13.1
  const workers = await page.evaluate(() => Math.max(1, Math.min(4, (navigator.hardwareConcurrency || 2) - 1)));
  say(`Hot road trip (39 designs, fast, ${workers} workers on ${await page.evaluate(() => navigator.hardwareConcurrency)} cores): ${secs.toFixed(0)} s`);
  // Counted per request, so a file every worker loads counts once per worker, whether or not
  // the browser served it from its cache.
  say(`Requested in all: ${(bytes / 1e6).toFixed(1)} MB over every worker (first load ${(firstLoad / 1e6).toFixed(1)} MB)`);
  const stats = await page.evaluate(() => window.__packtherm.downloadStats());
  stats.forEach((s, i) =>
    say(`Worker ${i + 1}: ${s.files} files; ${(s.network_bytes / 1e6).toFixed(1)} MB over the network, ${(s.cached_bytes / 1e6).toFixed(1)} MB from the browser's cache${s.unknown_files ? `, ${s.unknown_files} without timing details` : ""}; largest downloads: ${s.largest_downloads.join(", ")} (via ${s.initiators.join(", ")})`),
  );
  await page.screenshot({ path: join(outDir, "results.png"), fullPage: true });

  // v0.11.2: the cold presets open, and a small cold study runs
  await page.getByRole("button", { name: "New study" }).click(); // from the road trip's results to the form
  for (const [label, n] of [["Cold morning: heater or not?", 69], ["Cold commute: does a heater pay?", 46]]) {
    await page.getByRole("button", { name: label }).click(); // the presets sit on the form itself
    await page.getByText(new RegExp(`${n} designs in fast mode`)).waitFor({ timeout: 120_000 });
    say(`Preset "${label}" opens: ${n} designs`);
  }
  await page.goto(`${URL0}#/study/${encCold}`);
  await page.getByText(/4 designs in fast mode/).waitFor({ timeout: 600_000 });
  await page.getByText(/Engine ready/).waitFor({ timeout: 600_000 });
  t = Date.now();
  await run.click();
  await page.getByRole("heading", { name: "Every design" }).waitFor({ timeout: 900_000 });
  say(`Small cold study (4 designs, fast): ${((Date.now() - t) / 1000).toFixed(1)} s`);
  const dlCold = page.waitForEvent("download");
  await page.getByRole("button", { name: "Results (JSON)" }).click();
  await (await dlCold).saveAs(join(outDir, "browser_cold_results.json"));

  // v0.15.0: the sample cell's 13 test files, read by Python in the page (their bytes cross to the worker)
  await page.goto(`${URL0}#/tests`);
  t = Date.now();
  await page.getByRole("button", { name: "Try a sample cell" }).click();
  await page.getByText("Yes, and design studies could use the fitted cell.").waitFor({ timeout: 300_000 });
  say(`Sample cell's 13 test files read and checked: ${((Date.now() - t) / 1000).toFixed(1)} s`);
  const dlTests = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download the test list" }).click();
  await (await dlTests).saveAs(join(outDir, "tests.yaml"));
  await page.screenshot({ path: join(outDir, "tests.png"), fullPage: true });

  // v0.15.1: a cell fitted to those files in the page, for compare_fit.py to check against packtherm fit
  const fit = await page.evaluate(async () => {
    const e = window.__packtherm;
    const get = (f) => fetch(new URL("samples/" + f, document.baseURI.split("#")[0]));
    const index = await (await get("index.json")).json();
    const files = await Promise.all(index.files.map(async (f) => ({ name: f.file, role: f.role, file: await (await get(f.file)).blob() })));
    const tests = [];
    for (const f of files) {
      const { trace, ...t } = (await e.readTest(f.name, await f.file.arrayBuffer(), {})).test;
      tests.push({ ...t, role: f.role ?? t.role });
    }
    const t0 = performance.now();
    const steps = [];
    const doc = { name: index.name, rated_capacity_Ah: index.rated_capacity_Ah, like: "30T-LUMPED", tests };
    const cell = await e.fitTests(doc, files, (done, total) => steps.push([done, total, Math.round((performance.now() - t0) / 1000)]), new AbortController().signal);
    return { cell, steps, seconds: (performance.now() - t0) / 1000 };
  });
  say(`Sample cell fitted at three temperatures in the browser: ${fit.seconds.toFixed(0)} s (its own worker's start included); steps at ${fit.steps.map((s) => s[2]).join(", ")} s`);
  writeFileSync(join(outDir, "browser_fit.json"), JSON.stringify(fit.cell));
  if (errors.length) throw new Error(`errors in the page:\n${errors.join("\n")}`);

  // v0.13.1: a first visit (nothing cached) where Pyodide's own script, then SciPy, never answer the first
  // time. The page has to replace the stuck worker, then cut and repeat the silent download.
  const fresh = await browser.newContext();
  const held = [];
  await fresh.route(/cdn\.jsdelivr\.net/, (r) => {
    const file = r.request().url().split("/").pop() ?? "";
    const kind = file === "pyodide.mjs" ? file : /^scipy.*whl/.test(file) ? "scipy" : null;
    if (kind && !held.includes(kind)) {
      held.push(kind); // never answered
      return;
    }
    return r.continue();
  });
  const page2 = await fresh.newPage();
  t = Date.now();
  await page2.goto(URL0);
  await page2.getByText(/That stalled. Loading the engine again/).waitFor({ timeout: 150_000 });
  await page2.getByText(/Engine ready/).waitFor({ timeout: 300_000 });
  if (held.length !== 2) throw new Error(`expected two stalled downloads, held: ${held.join(", ") || "none"}`);
  say(`Recovered by itself from two stalled downloads (${held.join(", ")}): ready after ${((Date.now() - t) / 1000).toFixed(0)} s`);
  await fresh.close();
} finally {
  writeFileSync(join(outDir, "summary.md"), ["### In-browser engine", "", ...log.map((l) => `- ${l}`), ""].join("\n"));
  await browser.close();
  server.kill();
}
