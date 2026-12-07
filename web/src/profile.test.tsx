import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CellProfilePanel, ProfileBody } from "./components/CellProfile";
import profiles from "./generated/profiles.json";
import type { CellProfile } from "./types";

const all = profiles as unknown as Record<string, CellProfile>;

afterEach(() => vi.restoreAllMocks());

describe("the cell profile (v0.9.0)", () => {
  it("has a profile for every library cell, with heat maps the size of their rates", () => {
    expect(Object.keys(all)).toContain("M50");
    for (const p of Object.values(all)) {
      for (const m of [p.heat.discharge, p.heat.charge]) {
        expect(m.W).toHaveLength(p.heat.T_C.length);
        for (const row of m.W) expect(row).toHaveLength(m.C.length);
      }
    }
  });

  it("loads a library cell's profile when opened, and shows its heat by C-rate and temperature", async () => {
    const { container } = render(<CellProfilePanel libraryKey="M50" />);
    const user = userEvent.setup();
    await user.click(screen.getByText("Cell profile: voltage, resistance and heat"));
    await screen.findByText("Discharging, W per cell");
    const table = screen.getByText("Discharging, W per cell").closest("table")!;
    // 25 degC, 1C: the value the profile computed, as the cell shows it
    const w = all.M50.heat.discharge.W[all.M50.heat.T_C.indexOf(25)][all.M50.heat.discharge.C.indexOf(1)];
    expect(within(table).getByTitle(new RegExp(`^1C at 25 °C: ${+w.toPrecision(2)} W`))).toBeTruthy();
    expect(screen.getByText("Resistance against temperature")).toBeTruthy();
    expect(screen.getByText("Open-circuit voltage")).toBeTruthy(); // a circuit cell has a voltage
    expect(container.querySelectorAll("svg[role=img]").length).toBeGreaterThanOrEqual(2);
  });

  it("marks charging the map forbids, and a lumped cell has no voltage chart", () => {
    render(<ProfileBody p={all["LFP280-LUMPED"]} />);
    const charge = screen.getByText("Charging, W per cell").closest("table")!;
    expect(charge.querySelectorAll("td.heat__barred").length).toBeGreaterThan(0);
    expect(screen.queryByText("Open-circuit voltage")).toBeNull();
    expect(screen.getByText("Charge map")).toBeTruthy();
  });

  it("works out your own cell's profile only when asked, and drops it when the cell changes", async () => {
    const compute = vi.fn(async () => all["M50-LUMPED"]);
    const { rerender } = render(<CellProfilePanel libraryKey={null} ownKey="a" compute={compute} />);
    const user = userEvent.setup();
    await user.click(screen.getByText("Cell profile: voltage, resistance and heat"));
    expect(compute).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Work out the profile" }));
    await screen.findByText("Discharging, W per cell");
    expect(compute).toHaveBeenCalledTimes(1);
    rerender(<CellProfilePanel libraryKey={null} ownKey="b" compute={compute} />);
    await waitFor(() => expect(screen.queryByText("Discharging, W per cell")).toBeNull());
    expect(screen.getByRole("button", { name: "Work out the profile" })).toBeTruthy();
  });
});
