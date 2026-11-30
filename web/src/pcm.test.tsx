import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { BRIEFS } from "./briefs";
import { pcmComparisons, pcmVerdict, PcmResults } from "./components/PcmResults";
import type { Design } from "./types";

const base = {
  cooling: "bottom", topology: "bottom", cooling_kind: "liquid", chilled: false, gap_mm: 2,
  dT_cell_C: 1, cell_to_cell_K: 0.5, aux_energy_pct: 1, mass_overhead_pct: 10, T_limit_C: 45, T_margin_C: 1,
  fail_reason: "", rating_warning: "", pareto: false, robust: null, mass_overhead_g: 10,
} as const;
const air: Design = { ...base, design: "bottom, no filler", filler: "none", pcm: "no filler", T_peak_C: 44, recovery_min: 30, feasible: true, pcm_twin: "" };
const pcm = (name: string, over: Partial<Design>): Design => ({
  ...base, design: `bottom, ${name}`, filler: name, pcm: name, T_peak_C: 41, recovery_min: 50, feasible: true,
  pcm_twin: air.design, pcm_dT_peak_K: -3, pcm_dmass_g: 4.2, pcm_drecovery_min: 20, pcm_melt_C: 40,
  pcm_peak_liquid_fraction: 0.6, ...over,
});

describe("the PCM results section (v0.6.21)", () => {
  it("compares each PCM design with its air twin and names the one that helps most", () => {
    const designs = [air, pcm("RT42", {}), pcm("OM35", { pcm_dT_peak_K: -5, pcm_melt_C: 35, T_peak_C: 39 })];
    render(<PcmResults designs={designs} ambientC={25} />);
    expect(screen.getByText(BRIEFS.pcm_results.line)).toBeTruthy();
    expect(screen.getByText(/Most help/).textContent).toContain("among the designs that pass: bottom, OM35 peaks 5.0 K cooler");
    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByText("3.0 K cooler")).toBeTruthy();
    expect(within(rows[0]).getByText("60 %")).toBeTruthy();
    expect(within(rows[0]).getByText("+20 min")).toBeTruthy();
    expect(within(rows[0]).getByText("+4.2 g")).toBeTruthy();
  });

  it("names the most help among passing designs, and shows re-freezing between peaks when the duty has rests", () => {
    const designs = [
      air,
      pcm("RT28HC", { pcm_dT_peak_K: -8, feasible: false, pcm_melted_at_restart: 0.9 }),
      pcm("RT42", { pcm_melted_at_restart: 0.2 }),
    ];
    render(<PcmResults designs={designs} ambientC={25} />);
    expect(screen.getByText(/Most help/).textContent).toContain("bottom, RT42 peaks 3.0 K cooler");
    expect(screen.getByRole("columnheader", { name: "Still melted when the next peak starts" })).toBeTruthy();
    expect(screen.getByText(/Still 90 % melted when the next peak starts/)).toBeTruthy();
  });

  it("is left out when no PCM design has an air twin", () => {
    const { container } = render(<PcmResults designs={[air, pcm("RT42", { pcm_twin: "", pcm_dT_peak_K: null })]} ambientC={25} />);
    expect(container.textContent).toBe("");
    expect(pcmComparisons([air])).toHaveLength(0);
  });

  it("explains what the numbers mean", () => {
    expect(pcmVerdict(pcm("RT31", { pcm_melt_C: 31.5 }), air, 35)).toMatch(/below the 35 °C ambient/);
    expect(pcmVerdict(pcm("RT31", { pcm_melt_C: 31.5, chilled: true }), air, 35)).not.toMatch(/ambient/);
    expect(pcmVerdict(pcm("RT42", { pcm_peak_liquid_fraction: 0 }), air, 25)).toMatch(/^Never melts/);
    expect(pcmVerdict(pcm("RT42", { pcm_peak_liquid_fraction: 1 }), air, 25)).toMatch(/^Melts right through/);
    expect(pcmVerdict(pcm("RT42", { recovery_min: null }), air, 25)).toMatch(/not freeze again/);
    expect(pcmVerdict(pcm("RT42", {}), air, 25)).toMatch(/takes the top off/);
  });
});
