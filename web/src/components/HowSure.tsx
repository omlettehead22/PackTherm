// How often the road trip example's picks hold when its uncertain inputs move (v0.13.1).
import { failWords, PICK_LABEL } from "../chart/TradeoffChart";
import data from "../generated/uncertainty.json";
import { SectionBrief } from "./SectionBrief";

type SurePick = (typeof data.picks)[number];

/** The same value whatever order its keys were written in. */
function canonical(v: unknown): unknown {
  if (Array.isArray(v)) return v.map(canonical);
  if (v && typeof v === "object")
    return Object.fromEntries(
      Object.entries(v)
        .sort(([a], [b]) => (a < b ? -1 : 1))
        .map(([k, x]) => [k, canonical(x)]),
    );
  return v;
}
const same = (a: unknown, b: unknown) => JSON.stringify(canonical(a)) === JSON.stringify(canonical(b));

/** Whether a finished study is the example these numbers belong to: the same but for its name and mode. */
export function isRoadTripExample(study: Record<string, unknown>): boolean {
  return Object.entries(data.study).every(([k, v]) => same(study[k], v));
}

const pct = (v: number) => `${Math.round(v)} %`;

/** What a pick's shares mean, in a sentence. */
export function sureWords(p: SurePick, minPass = data.min_pass_pct): string {
  if (!p.competes)
    return `Not dependable: it fails ${pct(100 - p.pass_pct)} of the draws, mostly ${failWords(p.main_fail)}. The one that lasts is ${p.best}.`;
  if (p.pass_pct < minPass + 5)
    return `On the edge: it passes just often enough to compete (${pct(minPass)} is the cut-off). When it fails, it is mostly ${failWords(p.main_fail)}.`;
  if (p.wins_pct >= 90) return "Holds up: it is still the pick in nearly every draw.";
  if (p.best !== p.design) return `It passes, but ${p.best} is the pick more often (${pct(p.best_wins_pct)} of the draws).`;
  return "It is the pick more often than any other, but not always.";
}

function Share({ value }: { value: number }) {
  return (
    <span className="share-bar">
      <span className="share-bar__track" aria-hidden="true">
        <span className="share-bar__fill" style={{ width: `${value}%` }} />
      </span>
      {pct(value)}
    </span>
  );
}

const range = (i: (typeof data.inputs)[number]) =>
  i.unit === "x" ? `× ${i.low} to ${i.high}` : i.unit === "K" ? `${i.low} to +${i.high} K` : i.unit === "cm2K/W" ? `${i.low} to ${i.high} cm²K/W` : "low to high";

export function HowSure() {
  return (
    <>
      <SectionBrief id="how_sure" />
      <p>
        The hot motorway road trip: its {data.designs} passing designs, each run {data.samples} times with{" "}
        {data.inputs.length} uncertain inputs moved together (PackTherm {data.version}).
      </p>
      <div className="table-scroll">
        <table className="designs how-sure">
          <caption className="visually-hidden">How often each pick passes, and is still the pick</caption>
          <thead>
            <tr>
              <th scope="col">Pick</th>
              <th scope="col">Passes</th>
              <th scope="col">Still the pick</th>
              <th scope="col">Cost over 8 years, £</th>
              <th scope="col">What it means</th>
            </tr>
          </thead>
          <tbody>
            {data.picks.map((p) => (
              <tr key={p.pick}>
                <th scope="row">
                  {p.pick === "cheapest" ? "Cheapest to own" : (PICK_LABEL[p.pick] ?? p.pick)}
                  <span className="how-sure__design">{p.design}</span>
                </th>
                <td>
                  <Share value={p.pass_pct} />
                </td>
                <td>
                  <Share value={p.wins_pct} />
                </td>
                <td className="num num--range">
                  {p.cost_gbp[1].toLocaleString("en-GB")}
                  <span className="how-sure__design">
                    {p.cost_gbp[0].toLocaleString("en-GB")}–{p.cost_gbp[2].toLocaleString("en-GB")}
                  </span>
                </td>
                <td className="how-sure__verdict">{sureWords(p)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted">
        Cost is the cooling parts and the electricity to run them: the middle draw, and the range nine draws in ten fall
        in.
      </p>
      <details className="brief__more">
        <summary>What was moved, and how far</summary>
        <ul>
          {data.inputs.map((i) => (
            <li key={i.name}>
              {i.label}: {range(i)}
            </li>
          ))}
        </ul>
      </details>
    </>
  );
}
