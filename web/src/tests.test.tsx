import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { route } from "./App";
import { emptyTests, TestFiles, type TestEngine } from "./components/TestFiles";
import type { TestInfo, TestRead, TestsCheck, TestsDoc } from "./types";

const info = (name: string, over: Partial<TestInfo> = {}): TestInfo => ({
  name,
  role: "pulses",
  role_why: "it has 40 pulses",
  at_C: 25,
  at_why: "the cell starts at 24.1 °C",
  samples: 1000,
  duration_h: 20,
  step_s: 0.1,
  current_A: [-3, 6],
  voltage_V: [2.5, 4.2],
  temperature_C: [23, 31],
  charge_Ah: 3,
  rested_steps: 9,
  jumps_A: [6, 6, 6, 6, 6],
  columns: { time: "Time", current: "Current", voltage: "Voltage" },
  conversions: ["current sign flipped to + = discharge"],
  warnings: [],
  problems: { discharge: [{ text: "Not a discharge.", stops: true }] },
  trace: { t_h: [0, 10, 20], current_A: [0, 3, 0], voltage_V: [4.2, 3.6, 2.5], temperature_C: [24, 31, 24] },
  ...over,
});
const checked = (over: Partial<TestsCheck> = {}): TestsCheck => ({
  ready: false,
  studies: false,
  missing: ["A slow full discharge."],
  advice: [],
  temperatures: [25],
  test_list: null,
  ...over,
});

const page = (read: TestEngine["readTest"], check: (d: TestsDoc) => TestsCheck = () => checked()) => {
  const engine = { readTest: vi.fn(read), checkTests: vi.fn(async (d: TestsDoc) => check(d)) };
  const Page = () => {
    const [state, setState] = useState(emptyTests);
    return <TestFiles engine={engine} state={state} setState={setState} onBack={() => {}} />;
  };
  render(<Page />);
  const drop = (...names: string[]) =>
    fireEvent.change(screen.getByLabelText("Choose files"), { target: { files: names.map((n) => new File(["x"], n)) } });
  return { engine, drop };
};
const ok = async (name: string): Promise<TestRead> => ({ ok: true, test: info(name) });

afterEach(() => vi.unstubAllGlobals());

describe("your cell's test files", () => {
  it("has a page of its own", () => expect(route("#/tests")).toEqual({ page: "tests" }));

  it("reads each file, says how it was sorted and what a fit still needs", async () => {
    const { engine, drop } = page(ok);
    drop("a.csv", "b.csv");
    const rows = within(await screen.findByRole("list", { name: "Test files" }));
    await waitFor(() => expect(rows.getAllByLabelText("Use it as")).toHaveLength(2));
    expect(rows.getAllByText(/because it has 40 pulses/)).toHaveLength(2);
    expect(await screen.findByText("Not yet.")).toBeTruthy();
    expect(screen.getByText("A slow full discharge.")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Download the test list" }) as HTMLButtonElement).disabled).toBe(true);
    // the traces stay on the page: the check doesn't need them
    expect("trace" in engine.checkTests.mock.lastCall![0].tests[0]).toBe(false);
  });

  it("checks again with the part and temperature the user gives", async () => {
    const { engine, drop } = page(ok, (d) =>
      d.tests[0].at_C === 40 ? checked({ ready: true, studies: true, missing: [], test_list: "x" }) : checked(),
    );
    drop("a.csv");
    fireEvent.change(await screen.findByLabelText("Use it as"), { target: { value: "discharge" } });
    expect(screen.getByText("Not a discharge.")).toBeTruthy();
    fireEvent.change(screen.getByLabelText(/Tested at/), { target: { value: "40" } });
    expect(await screen.findByText(/design studies could use the fitted cell/)).toBeTruthy();
    expect(engine.checkTests.mock.lastCall![0].tests[0]).toMatchObject({ role: "discharge", at_C: 40 });
    expect((screen.getByRole("button", { name: "Download the test list" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("asks which column is which, then reads the file with the answer", async () => {
    const { engine, drop } = page(async (name, _d, cols) =>
      cols.current ? ok(name) : { ok: false, error: "?", columns: ["t", "v", "flow"], missing: ["current"] },
    );
    drop("odd.csv");
    fireEvent.change(await screen.findByLabelText("Current"), { target: { value: "flow" } });
    fireEvent.click(screen.getByRole("button", { name: "Read it with these" }));
    expect(await screen.findByLabelText("Use it as")).toBeTruthy();
    expect(engine.readTest.mock.lastCall![2]).toEqual({ current: "flow" });
  });

  it("says why a file could not be read, and reads the rest", async () => {
    const { drop } = page(async (n) => (n === "bad.csv" ? { ok: false, error: "the file is empty" } : ok(n)));
    drop("bad.csv", "good.csv");
    expect(await screen.findByText("Not read: the file is empty.")).toBeTruthy();
    expect(await screen.findByLabelText("Use it as")).toBeTruthy();
    expect(screen.getByText(/1 file was not read/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Remove bad.csv" }));
    expect(screen.queryByText(/not read/)).toBeNull();
  });

  it("loads the sample with its credit, and keeps its check test out of the fit", async () => {
    const index = { name: "Sample", rated_capacity_Ah: 3, credit: "Someone, CC BY 4.0", files: [{ file: "a.mat" }, { file: "c.csv", role: "check" }] };
    vi.stubGlobal("fetch", async (u: string) => new Response(u.endsWith("index.json") ? JSON.stringify(index) : "x"));
    const { engine } = page(ok);
    fireEvent.click(screen.getByRole("button", { name: "Try a sample cell" }));
    expect(await screen.findByText(/Someone, CC BY 4.0/)).toBeTruthy();
    await waitFor(() => expect(engine.checkTests).toHaveBeenCalled());
    const doc = engine.checkTests.mock.lastCall![0];
    expect(doc).toMatchObject({ name: "Sample", rated_capacity_Ah: 3 });
    expect(doc.tests.map((t) => t.role)).toEqual(["pulses", "check"]);
  });
});
