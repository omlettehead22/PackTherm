// The cell's profile (v0.9.0): how the model behaves, worked out by running it (packtherm.profile).
// Library cells come precomputed (generated/profiles.json, loaded when the panel opens); your own cell is
// worked out by the engine on request, as it may have to start first.
import { useEffect, useId, useState } from "react";
import { LineChart } from "../chart/LineChart";
import type { CellProfile as Profile, HeatMap } from "../types";
import { download } from "./download";

type Load = { state: "idle" } | { state: "loading" } | { state: "ok"; p: Profile } | { state: "error"; message: string };

interface Props {
  /** A library cell's key, or null for your own cell. */
  libraryKey: string | null;
  /** Your own cell's profile from the engine or server (only when libraryKey is null). */
  compute?: () => Promise<Profile>;
  /** Changes whenever your own cell does, so an old profile is dropped. */
  ownKey?: string;
}

async function libraryProfile(key: string): Promise<Profile> {
  const all = (await import("../generated/profiles.json")).default as unknown as Record<string, Profile>;
  const p = all[key];
  if (!p) throw new Error(`No profile for ${key}`);
  return p;
}

export function CellProfilePanel({ libraryKey, compute, ownKey }: Props) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [load, setLoad] = useState<Load>({ state: "idle" });
  const own = libraryKey === null;

  // Your own cell: a profile worked out for an earlier version of it no longer applies.
  useEffect(() => setLoad({ state: "idle" }), [ownKey]);
  // A library cell: loaded (from a chunk of the site) when the panel is open, again if the cell changes.
  useEffect(() => {
    if (!open || libraryKey === null) return;
    let live = true;
    setLoad({ state: "loading" });
    libraryProfile(libraryKey)
      .then((p) => live && setLoad({ state: "ok", p }))
      .catch((e: unknown) => live && setLoad({ state: "error", message: String(e) }));
    return () => {
      live = false;
    };
  }, [open, libraryKey]);

  const work = () => {
    if (!compute) return;
    setLoad({ state: "loading" });
    compute().then(
      (p) => setLoad({ state: "ok", p }),
      (e: unknown) => setLoad({ state: "error", message: e instanceof Error ? e.message : String(e) }),
    );
  };

  return (
    <details className="profile" onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary id={`${id}-s`}>Cell profile: voltage, resistance and heat</summary>
      <p className="muted">
        How PackTherm's model of this cell behaves, worked out by running it: the same model the studies use, so
        where it is weak, this shows it.
      </p>
      {own && load.state === "idle" && (
        <button type="button" className="button button--secondary" onClick={work} disabled={!compute}>
          Work out the profile
        </button>
      )}
      {own && load.state === "idle" && !compute && <p className="muted">Enter a valid cell first.</p>}
      {load.state === "loading" && (
        <p className="status" aria-live="polite">
          {own ? "Working out the profile (the engine may have to start first)…" : "Loading the profile…"}
        </p>
      )}
      {load.state === "error" && (
        <div className="notice notice--critical" role="alert">
          <p>
            <strong>No profile.</strong> {load.message}
          </p>
        </div>
      )}
      {load.state === "ok" && <ProfileBody p={load.p} />}
    </details>
  );
}

const n3 = (v: number) => String(+v.toPrecision(3));

export function ProfileBody({ p }: { p: Profile }) {
  const r = p.resistance;
  const t = p.thermal;
  const temp = (v: number) => `${v} °C`;
  return (
    <div className="profile__body">
      <dl className="derived">
        <div>
          <dt>Energy</dt>
          <dd>
            {n3(p.cell.energy_Wh)} Wh ({n3(p.cell.specific_energy_Wh_kg)} Wh/kg, {n3(p.cell.energy_density_Wh_L)} Wh/L)
          </dd>
        </div>
        {t.heat_1C_25C_W !== null && (
          <div>
            <dt>Heat at 1C, 25 °C</dt>
            <dd>{n3(t.heat_1C_25C_W)} W</dd>
          </div>
        )}
        {t.rise_1C_25C_K !== null && (
          <div>
            <dt>Middle above surface then</dt>
            <dd>
              {n3(t.rise_1C_25C_K)} K, once settled ({n3(t.settle_s / 60)} min)
            </dd>
          </div>
        )}
        <div>
          <dt>Heat capacity</dt>
          <dd>{n3(t.heat_capacity_J_K)} J/K</dd>
        </div>
        <div>
          <dt>Conductivity across / along</dt>
          <dd>
            {n3(t.k_across_W_mK)} / {n3(t.k_along_W_mK)} W/m K
          </dd>
        </div>
      </dl>
      {p.notes.length > 0 && (
        <ul className="profile__notes">
          {p.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}

      <LineChart
        title="Resistance against temperature"
        x={r.T_C}
        series={[
          { name: "10 s into 1C", color: "var(--series-1)", y: r.R_10s_mOhm, hollow: r.extrapolated },
          { name: "10 min into 1C", color: "var(--series-2)", y: r.R_10min_mOhm, hollow: r.extrapolated },
        ]}
        marks={r.datasheet.map((m) => ({ x: m.T_C, y: m.mOhm, label: m.what }))}
        xLabel="Cell temperature"
        xFormat={temp}
        yLabel="Resistance the heat sees (mΩ)"
        yUnit="mΩ"
        logY
        description={`Resistance against cell temperature, 10 s and 10 minutes into a 1C discharge from half charge: ${r.R_10s_mOhm[r.T_C.indexOf(25)] ?? "–"} and ${r.R_10min_mOhm[r.T_C.indexOf(25)] ?? "–"} mΩ at 25 °C.`}
      />
      <p className="muted small">
        The heat over the current squared, at a held cell temperature. The 10 s value is close to a datasheet's DC
        resistance; by 10 minutes the slower losses have built up. Hollow points are beyond the temperatures the cell
        was fitted on; a gap is where the voltage limit stopped the current.
      </p>

      <h3 className="profile__h">Heat by C-rate and temperature</h3>
      <p className="muted small">
        The mean heat per cell over half its window ({Math.round(p.heat.soc_window[1] * 100)} to{" "}
        {Math.round(p.heat.soc_window[0] * 100)} % discharging, the other way charging) at a held cell temperature,
        irreversible heat only. * the voltage limit cut the current early. † beyond the cell's tests. Struck through:
        the charge map doesn't allow it (a study holds it back).
      </p>
      <div className="profile__maps">
        <HeatTable title="Discharging" T={p.heat.T_C} m={p.heat.discharge} max={heatMax(p)} />
        <HeatTable title="Charging" T={p.heat.T_C} m={p.heat.charge} max={heatMax(p)} />
      </div>

      {p.ocv && (
        <LineChart
          title="Open-circuit voltage"
          x={p.ocv.soc.map((s) => s * 100)}
          series={p.ocv.curves.map((c, i) => ({ name: `${c.T_C} °C`, color: `var(--series-${i + 1})`, y: c.V }))}
          xLabel="State of charge"
          xFormat={(v) => `${v} %`}
          yLabel="Open-circuit voltage (V)"
          yUnit="V"
          fromZero={false}
          description="Open-circuit voltage against state of charge."
        />
      )}
      {p.entropic && (
        <>
          <LineChart
            title="Reversible heat (dU/dT)"
            x={p.entropic.soc.map((s) => s * 100)}
            series={[
              { name: "dU/dT", color: "var(--series-1)", y: p.entropic.dUdT_mV_K },
            ]}
            xLabel="State of charge"
            xFormat={(v) => `${v} %`}
            yLabel="dU/dT (mV/K)"
            yUnit="mV/K"
            zeroLine
            description="The entropic coefficient against state of charge."
          />
          <p className="muted small">
            On discharge the cell takes −I T dU/dT of heat: it warms where dU/dT is below zero (up to{" "}
            {n3(Math.max(...p.entropic.rev_W_1C_discharge_25C))} W at 1C and 25 °C) and cools where it is above; the
            opposite on charge.
          </p>
        </>
      )}
      {p.charge_map && (
        <>
          <h3 className="profile__h">Charge map</h3>
          <table className="profile__table">
            <thead>
              <tr>
                <th scope="col">Cell temperature</th>
                <th scope="col">Most charge</th>
              </tr>
            </thead>
            <tbody>
              {p.charge_map.map((b, i) => (
                <tr key={i}>
                  <td>
                    {b.T_low_C === null ? "below" : `${b.T_low_C} °C`} to {b.T_high_C === null ? "above" : `${b.T_high_C} °C`}
                  </td>
                  <td>{b.max_C === null ? "any current" : `${b.max_C}C`}</td>
                </tr>
              ))}
              <tr>
                <td>Outside these</td>
                <td>no charging</td>
              </tr>
            </tbody>
          </table>
        </>
      )}
      <p>
        <button
          type="button"
          className="link"
          onClick={() =>
            download(
              `profile_${(p.cell.key ?? p.cell.name).toLowerCase().replace(/[^a-z0-9]+/g, "_")}.json`,
              JSON.stringify(p, null, 1),
              "application/json",
            )
          }
        >
          Download the profile's data (JSON)
        </button>
      </p>
    </div>
  );
}

const heatMax = (p: Profile) => Math.max(...[p.heat.discharge, p.heat.charge].flatMap((m) => m.W.flat()), 1e-9);

function HeatTable({ title, T, m, max }: { title: string; T: number[]; m: HeatMap; max: number }) {
  // One hue, light to dark, on a log scale: the heat spans a few hundredfold.
  const share = (w: number) => (w <= 0 ? 0 : Math.max(0, Math.min(1, 1 + Math.log10(w / max) / 2.5)));
  return (
    <table className="heat">
      <caption>{title}, W per cell</caption>
      <thead>
        <tr>
          <td />
          {m.C.map((c) => (
            <th key={c} scope="col">
              {c}C
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {[...T.keys()].reverse().map((i) => (
          <tr key={T[i]}>
            <th scope="row">{T[i]} °C</th>
            {m.C.map((c, j) => {
              const w = m.W[i][j];
              const barred = m.map_allows ? !m.map_allows[i][j] : false;
              const mark = (m.current_share[i][j] < 0.98 ? "*" : "") + (m.extrapolated[i][j] ? "†" : "");
              return (
                <td
                  key={c}
                  className={barred ? "heat__barred" : undefined}
                  style={{ background: `color-mix(in oklab, var(--series-1) ${Math.round(share(w) * 62)}%, var(--surface-1))` }}
                  title={
                    `${c}C at ${T[i]} °C: ${heatWords(w)} W` +
                    (m.current_share[i][j] < 0.98 ? `, ${Math.round(m.current_share[i][j] * 100)} % of the current flowed` : "") +
                    (m.extrapolated[i][j] ? ", beyond its tests" : "") +
                    (barred ? ", not allowed by the charge map" : "")
                  }
                >
                  {heatWords(w)}
                  {mark}
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const heatWords = (w: number) => (w === 0 ? "0" : w >= 9.95 ? w.toFixed(0) : String(+w.toPrecision(2)));
