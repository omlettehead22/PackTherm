// The results' phase-change material section (v0.6.21): what each PCM adds over air in the same gaps.
import type { Design } from "../types";
import { SectionBrief } from "./SectionBrief";

const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

/** PCM designs that have an air twin in the study (same cooling, flow, chiller and gap). */
export function pcmComparisons(designs: Design[]): Design[] {
  return designs.filter((d) => typeof d.pcm_twin === "string" && d.pcm_twin !== "" && num(d.pcm_dT_peak_K) !== null);
}

export function peakWords(dT: number): string {
  if (Math.abs(dT) < 0.05) return "same peak";
  return `${Math.abs(dT).toFixed(1)} K ${dT < 0 ? "cooler" : "hotter"}`;
}

/** What a PCM design's numbers mean, in a sentence. */
export function pcmVerdict(d: Design, twin: Design | undefined, ambientC: number | null): string {
  const melted = num(d.pcm_peak_liquid_fraction) ?? 0;
  const dT = num(d.pcm_dT_peak_K) ?? 0;
  const melt = num(d.pcm_melt_C);
  if (!d.chilled && melt !== null && ambientC !== null && melt <= ambientC)
    return `Melts at about ${melt.toFixed(0)} °C, below the ${ambientC} °C ambient: it starts melted and cannot freeze again without a chiller. Pick a higher melting point.`;
  if (melted < 0.02) return "Never melts: the cells stay below its melting point. A lower one would take part of the peak.";
  if (num(d.recovery_min) === null && twin && num(twin.recovery_min) !== null)
    return "Does not freeze again within the rest, so it would start the next peak already melted.";
  const atRestart = num(d.pcm_melted_at_restart);
  if (atRestart !== null && atRestart > 0.5)
    return `Still ${Math.round(atRestart * 100)} % melted when the next peak starts: a melting point further above the coolant, or more cooling, would freeze it again sooner.`;
  if (melted > 0.98)
    return dT < 0
      ? "Melts right through before the peak ends: a wider gap (more PCM) or a higher melting point would hold out longer."
      : "Melts right through and then insulates: a wider gap or a higher melting point would help.";
  if (dT >= 0) return "Melts part-way, but the wax between the cells holds heat in more than it soaks up.";
  return "Melts part-way through the peak and takes the top off it.";
}

function signed(v: number | null, unit: string, digits = 0): string {
  if (v === null) return "–";
  const s = v.toFixed(digits);
  return `${v > 0 ? "+" : ""}${s === "-0" ? "0" : s} ${unit}`;
}

export function PcmResults({ designs, ambientC }: { designs: Design[]; ambientC: number | null }) {
  const rows = pcmComparisons(designs);
  if (rows.length === 0) return null;
  const byName = new Map(designs.map((d) => [d.design, d]));
  // The most help among the designs that pass, if any do.
  const passing = rows.filter((d) => d.feasible);
  const pool = passing.length ? passing : rows;
  const best = [...pool].sort((a, b) => (num(a.pcm_dT_peak_K) ?? 0) - (num(b.pcm_dT_peak_K) ?? 0))[0];
  const restarts = rows.some((d) => num(d.pcm_melted_at_restart) !== null);
  const bestDT = num(best.pcm_dT_peak_K) ?? 0;
  const bestMass = num(best.pcm_dmass_g);
  return (
    <section className="card" aria-labelledby="pcm-results-h">
      <h2 id="pcm-results-h">Phase-change material</h2>
      <SectionBrief id="pcm_results" />
      <p className="lede">
        {bestDT < -0.05 ? (
          <>
            Most help{passing.length ? " among the designs that pass" : " (no PCM design passes)"}:{" "}
            <strong>{best.design}</strong> peaks {peakWords(bestDT)} than the same cooling with air in the gaps
            {bestMass !== null && `, for ${bestMass.toFixed(1)} g more per cell`}.
          </>
        ) : (
          <>No PCM here lowers the peak against the same cooling with air in the gaps.</>
        )}
      </p>
      <p className="muted">Peak, ready again and mass are each against that air design.</p>
      <div className="table-scroll">
        <table className="designs pcm-results">
          <caption className="visually-hidden">Each PCM design against the same cooling with air in the gaps</caption>
          <thead>
            <tr>
              <th scope="col">Design</th>
              <th scope="col">Peak</th>
              <th scope="col">Melted at most</th>
              {restarts && <th scope="col">Still melted when the next peak starts</th>}
              <th scope="col">Ready again</th>
              <th scope="col">Mass per cell</th>
              <th scope="col">Passes</th>
              <th scope="col">What it means</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((d) => {
              const twin = byName.get(String(d.pcm_twin));
              const melted = num(d.pcm_peak_liquid_fraction);
              return (
                <tr key={d.design}>
                  <th scope="row">{d.design}</th>
                  <td className="num">{peakWords(num(d.pcm_dT_peak_K) ?? 0)}</td>
                  <td className="num">{melted === null ? "–" : `${Math.round(melted * 100)} %`}</td>
                  {restarts && (
                    <td className="num">
                      {num(d.pcm_melted_at_restart) === null ? "–" : `${Math.round(num(d.pcm_melted_at_restart)! * 100)} %`}
                    </td>
                  )}
                  <td className="num">
                    {num(d.recovery_min) === null
                      ? "not within the rest"
                      : twin && num(twin.recovery_min) === null
                        ? "ready; air is not"
                        : signed(num(d.pcm_drecovery_min), "min")}
                  </td>
                  <td className="num">{signed(num(d.pcm_dmass_g), "g", 1)}</td>
                  <td>{d.feasible ? "yes" : "no"}</td>
                  <td className="pcm-results__verdict">{pcmVerdict(d, twin, ambientC)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
