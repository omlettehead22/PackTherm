// The shapes the API sends and accepts. The study format itself comes from
// generated/schema.json (packtherm.study.schema()); the results shape is
// checked against the committed example results in contract.test.ts.

export type Json = null | boolean | number | string | Json[] | { [key: string]: Json };

/** One key of the study format, as packtherm.study.schema() describes it. */
export interface KeyRule {
  type: string[];
  default: Json;
  choices?: (string | number)[];
  min?: number;
  max?: number;
  exclusive?: boolean;
  items?: KeyRule;
}

export interface Schema {
  packtherm_study: number;
  required: string[];
  top: Record<string, KeyRule>;
  duty: { keys: Record<string, KeyRule>; uses: Record<string, string[]> };
  requirements: Record<string, KeyRule>;
  design_space: Record<string, KeyRule>;
  options: Record<string, KeyRule>;
  cell: {
    keys: Record<string, KeyRule>;
    required: string[];
    formats_mm: Record<string, { diameter: number; height: number }>;
  };
}

export type Section = "requirements" | "design_space" | "options";

/** A study document (the study-file format). Values the form leaves out take their defaults. */
export interface Study {
  packtherm_study: 1;
  name?: string;
  cell: string | Record<string, Json>;
  mode?: "normal" | "fast";
  ambient_C?: number;
  duty: Record<string, Json>;
  requirements?: Record<string, Json>;
  design_space?: Record<string, Json>;
  options?: Record<string, Json>;
}

export interface Limits {
  max_designs_fast: number;
  max_designs_normal: number;
  max_simulated_h: number;
  max_steps: number;
  max_runtime_s: number;
  max_running: number;
  max_queued: number;
  rate_per_hour: number;
  max_request_kB: number;
  keep_h: number;
}

export interface LibraryCell {
  name: string;
  group?: string; // v0.6.9: "comparison" models are listed apart from the cells to design with
  model: string;
  format: string;
  capacity_Ah: number;
  V_nominal: number;
  DCIR_25C_mOhm: number;
  mass_g: number;
  shape?: string; // v0.7.1: "can" or "flat"
  size_mm?: string; // v0.7.1: "diameter x height", or "width x thickness x height"
  type?: string; // v0.9.0.1: "cylindrical", "prismatic" or "pouch"
  chemistry?: string;
  evidence?: string; // what the model rests on, in a line
}

export interface CellCheck {
  cell: Record<string, Json>;
  derived: Record<string, Json>;
  warnings: string[];
}

export interface StudyCheck {
  designs: number;
  mode: "normal" | "fast";
  within_limits: boolean;
  problems: string[];
}

export type JobState = "queued" | "running" | "done" | "failed" | "cancelled";

export interface JobStatus {
  id: string;
  state: JobState;
  created: number;
  started: number | null;
  finished: number | null;
  error: string | null;
  progress: { stage: string; done: number; total: number } | null;
  eta_s?: number;
  queue_position?: number;
  files: Record<string, string> | null;
}

export interface Submitted {
  id: string;
  state: JobState;
  designs: number;
  mode: "normal" | "fast";
}

/** One evaluated design (a row of the designs table). */
export interface Design {
  design: string;
  cooling: string;
  topology: string;
  cooling_kind: string;
  chilled: boolean;
  filler: string;
  pcm: string;
  gap_mm: number | null;
  T_peak_C: number | null;
  dT_cell_C: number | null;
  cell_to_cell_K: number | null;
  recovery_min: number | null;
  aux_energy_pct: number | null;
  capacity_after_pct?: number | null;
  life_years?: number | null;
  life_model?: string | null;
  mass_overhead_pct: number | null;
  mass_overhead_g: number | null;
  T_limit_C: number | null;
  T_margin_C: number | null;
  feasible: boolean;
  fail_reason: string;
  rating_warning: string;
  pareto: boolean;
  robust: boolean | null;
  [key: string]: Json | undefined;
}

/** Inside a pick (v0.9.1): its outlet cell's run over time, and the temperature across it at its hottest. */
export interface PickTrace {
  cell: string;
  series: {
    t_min: number[];
    T_hot_C: (number | null)[];
    T_cool_C: (number | null)[];
    C_rate: (number | null)[];
    T_inlet_hot_C?: (number | null)[];
    T_coolant_C?: (number | null)[];
    pcm_melted?: (number | null)[];
    /** v0.10.1: the edge cells' hottest point, at the outlet and inlet, over the event only. */
    T_edge_hot_C?: (number | null)[];
    T_edge_inlet_hot_C?: (number | null)[];
    /** v0.10.2: the coolant at the inlet cell, over the event only. */
    T_coolant_inlet_C?: (number | null)[];
  };
  /** v0.10.1: how long the event lasts, min; the inlet and edge cells are run over it only. */
  event_min?: number | null;
  field: {
    across: "radius" | "thickness";
    x_mm: number[];
    region: string[];
    axis: "height_mm" | "angle_deg" | null;
    y: number[];
    T_C: (number | null)[][]; // by layer, then outwards
    t_min: number;
    /** v0.10.1: the field at up to 16 moments over the event, at up to 32 of its points (x_mm): by moment,
     * layer, then outwards. */
    frames?: { t_min: number[]; x_mm?: number[]; T_C: (number | null)[][][] } | null;
  } | null;
  /** What the design looks like, for the 3D view (v0.10); see module3d/layout.ts. */
  module?: Json;
}

export interface Pick extends Design {
  pick: string;
  trace?: Json; // a PickTrace (v0.9.1); older results files lack it
}

export interface Results {
  packtherm_results: number;
  packtherm_version: string;
  created: string;
  elapsed_s: number;
  study: Record<string, Json>;
  summary: {
    cell: string;
    cell_model?: string;
    duty: string;
    mode: string;
    designs: number;
    feasible: number;
    on_front: number;
    T_limit_C: number | null;
    text: string;
  };
  /** Chart and table labels (from 0.5.5; older results files lack them). */
  labels?: { mass_axis: string; energy_axis: string; filler: string; kinds: Record<string, string> };
  picks: Pick[];
  notes: string[];
  assumptions: Record<string, Json>;
  designs: Design[];
}

/** A cell's profile (v0.9.0): packtherm.profile.cell_profile, as GET/POST /cells/.../profile give it. */
export interface HeatMap {
  C: number[];
  W: number[][]; // by temperature, then C-rate
  current_share: number[][];
  extrapolated: boolean[][];
  map_allows?: boolean[][]; // charge only
}

export interface CellProfile {
  packtherm_profile: number;
  packtherm?: string; // the version that made it (left out of the site's copies)
  cell: {
    key: string | null;
    name: string;
    model: string;
    chemistry: string;
    form_factor: string;
    shape: "flat" | "cylinder";
    capacity_Ah: number;
    V_nominal: number;
    energy_Wh: number;
    mass_g: number;
    specific_energy_Wh_kg: number;
    energy_density_Wh_L: number;
    max_charge_C: number | null;
    max_discharge_C: number | null;
    T_charge_C: (number | null)[];
    T_discharge_C: (number | null)[];
    sources: string[];
    [k: string]: Json;
  };
  ocv: { soc: number[]; curves: { T_C: number; V: number[]; hysteresis_V: number }[]; by_temperature: boolean } | null;
  resistance: {
    T_C: number[];
    R_10s_mOhm: (number | null)[];
    R_10min_mOhm: (number | null)[];
    R_25C_lumped_mOhm: number;
    R_range_mOhm: number[];
    datasheet: { T_C: number; mOhm: number; what: string }[];
    extrapolated: boolean[];
  };
  heat: { T_C: number[]; soc_window: number[]; discharge: HeatMap; charge: HeatMap };
  entropic: { soc: number[]; dUdT_mV_K: number[]; rev_W_1C_discharge_25C: number[] } | null;
  charge_map: { T_low_C: number | null; T_high_C: number | null; max_C: number | null }[] | null;
  thermal: {
    cp_J_kgK: number;
    heat_capacity_J_K: number;
    density_kg_m3: number;
    k_across_W_mK: number;
    k_along_W_mK: number;
    rise_K_per_W: number;
    settle_s: number;
    heat_1C_25C_W: number | null;
    rise_1C_25C_K: number | null;
  };
  notes: string[];
}

/** A cell test as packtherm.intake.describe gives it (v0.15.0). */
export type TestRole = "slow" | "pulses" | "steps" | "discharge" | "cycle" | "slow_charge" | "check" | "skip";

export interface TestInfo {
  name: string;
  role: TestRole;
  role_why: string;
  at_C: number | null;
  at_why: string;
  samples: number;
  duration_h: number;
  step_s: number;
  current_A: [number, number] | null;
  voltage_V: [number, number] | null;
  temperature_C: [number, number] | null;
  charge_Ah: number;
  rested_steps: number;
  jumps_A: number[];
  columns: Record<string, string>;
  conversions: string[];
  warnings: string[];
  /** What weakens a fit to this test, or stops it, by the part it plays. */
  problems: Partial<Record<TestRole, { text: string; stops: boolean }[]>>;
  trace: {
    t_h: number[];
    current_A: (number | null)[];
    voltage_V: (number | null)[];
    temperature_C: (number | null)[] | null;
  };
}

export type TestRead =
  | { ok: true; test: TestInfo }
  /** `columns` and `missing`: which of the file's columns to ask about. */
  | { ok: false; error: string; columns?: string[]; missing?: string[] };

export interface TestsDoc {
  name: string;
  rated_capacity_Ah: number | null;
  tests: Omit<TestInfo, "trace">[];
}

export interface TestsCheck {
  ready: boolean;
  studies: boolean;
  missing: string[];
  advice: string[];
  temperatures: number[];
  test_list: string | null;
}
