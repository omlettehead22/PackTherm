import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import schema from "./generated/schema.json";

const limits = {
  max_designs_fast: 120, max_designs_normal: 40, max_simulated_h: 24, max_steps: 1000, max_runtime_s: 900,
  max_running: 2, max_queued: 20, rate_per_hour: 10, max_request_kB: 256, keep_h: 24,
};
const cells = {
  M50: { name: "LG INR21700 M50", group: "design", model: "circuit (derived, measured resistance)", format: "21700", capacity_Ah: 5, V_nominal: 3.63, DCIR_25C_mOhm: 30, mass_g: 68 },
  "M50-LUMPED": { name: "LG INR21700 M50 (lumped DCIR)", group: "comparison", model: "lumped DCIR", format: "21700", capacity_Ah: 5, V_nominal: 3.63, DCIR_25C_mOhm: 30, mass_g: 68 },
  CALB: { name: "CALB L148N58A", group: "design", model: "circuit (fitted)", format: "prismatic", capacity_Ah: 58, V_nominal: 3.67, DCIR_25C_mOhm: 1.6, mass_g: 926, shape: "flat", size_mm: "148.24 x 26.66 x 105.9" },
};

let posted: { url: string; body: unknown }[] = [];

beforeEach(() => {
  posted = [];
  window.location.hash = "";
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const body = init?.body ? JSON.parse(String(init.body)) : null;
      if (init?.method === "POST") posted.push({ url, body });
      const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status });
      if (url === "/schema") return json(schema);
      if (url === "/limits") return json(limits);
      if (url === "/cells") return json(cells);
      if (url === "/studies/check") return json({ designs: 39, mode: body.mode, within_limits: true, problems: [] });
      if (url === "/cells/check")
        return body.DCIR_mOhm ? json({ cell: body, derived: { name: body.name, model: "user-defined, lumped DCIR", energy_Wh: 8.6 }, warnings: [] })
          : json({ error: "Invalid cell", errors: ["DCIR_mOhm: required"] }, 422);
      if (url === "/studies") return json({ id: "job1", state: "queued", designs: 39, mode: "fast" }, 202);
      return json({ error: "not found" }, 404);
    }),
  );
});
afterEach(() => vi.unstubAllGlobals());

describe("flat cells on the setup screen (v0.7.1)", () => {
  const designs = () => screen.getByRole("heading", { name: "Designs to compare" }).closest("section")!;
  const box = (name: string) => within(designs()).queryByRole("checkbox", { name });

  it("offers fin plates instead of a side ribbon, hides packing, and sends the defaults for the server to fit", async () => {
    render(<App />);
    await screen.findByText(/designs in fast mode/);
    const user = userEvent.setup();
    expect(box("Side ribbon")).not.toBeNull();
    expect(box("Fin plates between cells")).toBeNull();
    await user.selectOptions(screen.getByLabelText("Library cell"), "CALB");
    expect(screen.getByText(/prismatic \(148\.24 x 26\.66 x 105\.9 mm\)/)).toBeTruthy();
    expect(box("Side ribbon")).toBeNull();
    expect((box("Fin plates between cells") as HTMLInputElement).checked).toBe(true);
    expect(within(designs()).queryByText("Packing")).toBeNull();
    expect(within(designs()).getByText(/flows left at their defaults are scaled to its size/)).toBeTruthy();
    await waitFor(() => expect(screen.getByRole("button", { name: "Run the study" })).toHaveProperty("disabled", false));
    await user.click(screen.getByRole("button", { name: "Run the study" }));
    await waitFor(() => expect(posted.some((p) => p.url === "/studies")).toBe(true));
    const sent = posted.find((p) => p.url === "/studies")!.body as { design_space?: unknown };
    expect(sent.design_space).toBeUndefined(); // untouched: the server swaps the ribbon for fins
  });

  it("drops a side ribbon a flat cell can't take from a list the user changed", async () => {
    render(<App />);
    await screen.findByText(/designs in fast mode/);
    const user = userEvent.setup();
    await user.click(box("Forced air")!); // the user's own list, still with the ribbon
    await user.selectOptions(screen.getByLabelText("Library cell"), "CALB");
    await waitFor(() => expect(screen.getByRole("button", { name: "Run the study" })).toHaveProperty("disabled", false));
    await user.click(screen.getByRole("button", { name: "Run the study" }));
    await waitFor(() => expect(posted.some((p) => p.url === "/studies")).toBe(true));
    const sent = posted.find((p) => p.url === "/studies")!.body as { design_space: { topologies: string[] } };
    expect(sent.design_space.topologies).toEqual(["none", "bottom"]);
  });
});
