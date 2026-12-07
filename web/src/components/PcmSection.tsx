// The setup's phase-change material section (v0.6.21): what fills the gaps between the cans.
import pcm from "../generated/pcm.json";
import type { Json, KeyRule } from "../types";
import { Field } from "./Fields";
import { SectionBrief } from "./SectionBrief";

interface Props {
  headingId: string;
  fillers: KeyRule;
  gaps: KeyRule;
  values: Record<string, Json>;
  onChange: (k: "fillers" | "gaps_mm", v: Json) => void;
}

const plain = pcm.filter((p) => !p.graphite);
const graphite = pcm.find((p) => p.graphite);
const graphiteBase = graphite && pcm.find((p) => p.name === graphite.base);
/** How much less heat the -EG versions store, in %. */
const storesLess = graphite && graphiteBase ? Math.round((1 - graphite.latent_kJ_kg / graphiteBase.latent_kJ_kg) * 100) : 0;

export function PcmSection({ headingId, fillers, gaps, values, onChange }: Props) {
  return (
    <section className="card" aria-labelledby={headingId}>
      <h2 id={headingId}>Phase-change material</h2>
      <SectionBrief id="pcm" />
      <p className="pcm-table__title" id={`${headingId}-materials`}>
        The materials PackTherm can put between the cells
      </p>
      <div className="table-scroll">
        <table className="pcm-table" aria-labelledby={`${headingId}-materials`}>
          <thead>
            <tr>
              <th scope="col">Material</th>
              <th scope="col">Melts at</th>
              <th scope="col">Heat soaked up melting</th>
              <th scope="col">Conducts heat</th>
              <th scope="col">Density</th>
              <th scope="col">Source</th>
            </tr>
          </thead>
          <tbody>
            {plain.map((p) => (
              <tr key={p.name}>
                <th scope="row">{p.name}</th>
                <td>
                  {p.melt_from_C}–{p.melt_to_C} °C
                </td>
                <td>{p.latent_kJ_kg} kJ/kg</td>
                <td>{p.k_W_mK} W/m·K</td>
                <td>{p.rho_kg_m3} kg/m³</td>
                <td>{p.sources.join("; ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {graphite && (
        <p className="pcm-note">
          Each also comes as a -EG version with expanded graphite: it melts at the same temperatures and conducts{" "}
          {graphite.k_W_mK} W/m·K, but stores {storesLess} % less heat ({graphite.sources[graphite.sources.length - 1]}).
        </p>
      )}
      <div className="grid">
        <Field
          path="design_space.fillers"
          rule={fillers}
          value={values.fillers ?? null}
          onChange={(v) => onChange("fillers", v)}
        />
        <Field
          path="design_space.gaps_mm"
          rule={gaps}
          value={values.gaps_mm ?? null}
          onChange={(v) => onChange("gaps_mm", v)}
        />
      </div>
    </section>
  );
}
