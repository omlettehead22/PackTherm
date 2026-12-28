// What the form calls each key of the study format, with its unit and a line
// of help. labels.test.ts checks that every key in the schema has an entry, so
// a key added to the study format cannot silently go missing from the form.
// Wording follows docs/STUDY_FILES.md.

export interface Label {
  label: string;
  unit?: string;
  help?: string;
  /** What an empty field means, for keys whose default is null. */
  empty?: string;
}

export const LABELS: Record<string, Label> = {
  // -- top level
  "top.packtherm_study": { label: "Format version" },
  "top.name": { label: "Study name", help: "Optional; shown with the results." },
  "top.cell": { label: "Cell" },
  "top.mode": { label: "Mode" },
  "top.ambient_C": { label: "Ambient temperature", unit: "°C", help: "Also the coolant's radiator inlet." },

  // -- duty
  "duty.type": { label: "Duty type" },
  "duty.rest_h": { label: "Rest after the event", unit: "h", help: "Simulated for recovery." },
  "duty.prewarm_min": {
    label: "Warming on the plug first",
    unit: "min",
    help: "At rest before the duty, for heaters to warm the pack from the grid in a cold study.",
  },
  "duty.pack_kWh": {
    label: "Pack size",
    unit: "kWh",
    help: "Sets the EV duties' current and sizes pack-level cooling hardware.",
  },
  "duty.c_rate": { label: "Current", unit: "C" },
  "duty.direction": { label: "Direction" },
  "duty.soc0": {
    label: "Starting state of charge",
    unit: "0–1",
    empty: "Top of the window for a discharge, bottom for a charge",
  },
  "duty.soc_min": { label: "Lowest state of charge", unit: "0–1", help: "Current stops outside the window." },
  "duty.soc_max": { label: "Highest state of charge", unit: "0–1" },
  "duty.cycles": { label: "WLTC cycles", help: "Class 3b cycles back to back." },
  "duty.speed_kmh": {
    label: "Motorway speed",
    unit: "km/h",
    help: "Driven from 90 % to 10 % (unless set below), then a rapid charge to 80 %.",
  },
  "duty.charge_c_rate": { label: "Rapid-charge rate", unit: "C", empty: "The cell's maximum charge rate" },
  "duty.soc_start": { label: "Drive starts at", unit: "0–1", help: "State of charge." },
  "duty.soc_arrive": {
    label: "Arrive at the charger at",
    unit: "0–1",
    help: "A short drive (0.15 to 0.1, say) makes a cold morning: a cold soak, a few minutes' drive, then the charge.",
  },
  "duty.pack_V": { label: "Pack voltage", unit: "V", help: "For the series count." },
  "duty.steps": {
    label: "Segments",
    help: "Each segment: a duration and a current. Positive discharges, negative charges, 0 rests.",
  },
  "duty.name": { label: "Duty name", empty: "custom segments" },
  "duty.cycle": {
    label: "Peak-shaving cycle",
    help: "After the DOE storage protocol: A discharges for 6 h from 13:00, B for 4 h from 14:00, C for 2 h from 15:00; each recharges over 12 h overnight.",
  },
  "duty.days": { label: "Days", help: "Run back to back, so the stack settles into its daily rhythm." },
  "duty.cycles_per_day": { label: "Cycles a day", help: "Each a discharge across the window and a charge back, with rests." },

  // -- requirements
  "requirements.T_max_C": {
    label: "Peak temperature limit",
    unit: "°C",
    empty: "The lower of 45 °C and the cell's datasheet limit",
  },
  "requirements.dT_cell_max_C": { label: "In-cell spread limit", unit: "°C" },
  "requirements.recovery_max_min": {
    label: "Ready again within",
    unit: "min",
    empty: "Within the rest window",
    help: "Near ambient, with any PCM re-frozen.",
  },
  "requirements.cell_to_cell_max_K": {
    label: "Cell-to-cell limit",
    unit: "K",
    empty: "Reported, not limited",
    help: "Hottest cell to coolest cell at the same moment.",
  },
  "requirements.capacity_min_pct": {
    label: "Capacity left at least",
    unit: "% of new",
    empty: "Reported, not limited",
    help: "After the battery-life years in the options.",
  },

  // -- design space
  "design_space.topologies": { label: "Cooling" },
  "design_space.air_flows_g_s": { label: "Air flows", unit: "g/s per cell" },
  "design_space.coolant_flows_g_s": { label: "Coolant flows", unit: "g/s per cell" },
  "design_space.chiller_C": {
    label: "Chiller set-points",
    unit: "°C",
    help: "Leave empty for no chiller. Liquid designs also always run on the radiator; set-points at or above ambient are skipped.",
  },
  "design_space.fillers": { label: "Fillers between the cells", help: "-EG: with expanded graphite." },
  "design_space.gaps_mm": { label: "Gaps between cells", unit: "mm" },
  "design_space.packing": { label: "Packing" },
  "design_space.heaters_kW": {
    label: "Heaters to try",
    unit: "kW per pack",
    help: "Only a cold study (ambient below the warm-to temperature) tries them; 0 is no heater.",
  },

  // -- options
  "options.edge_cells": { label: "Simulate the cells on the module wall too" },
  "options.wall_U": { label: "Module wall heat transfer", unit: "W/m²K" },
  "options.ribbon_contact_cm2K_W": {
    label: "Extra resistance in the ribbon's joint",
    unit: "cm²K/W",
    help: "Ribbon designs only. 0 is a full bond, the best case. A hand-built module measured about 40 to 110.",
  },
  "options.air_rows": {
    label: "Rows of cells each stream of air crosses",
    help: "Air designs with cans only. More rows make the air faster: it cools better and takes more fan power.",
  },
  "options.air_duct_speed_m_s": {
    label: "Air speed in the ducts",
    unit: "m/s",
    help: "Air designs only, at 0.3 g/s per cell. Slower air saves fan power, but the ducts take more space.",
  },
  "options.air_bypass_pct": {
    label: "Air that goes round the cells",
    unit: "% of the fan's flow",
    help: "Air designs only. It costs fan power and cools nothing; 0 is a well-ducted pack, the best case.",
  },
  "options.r_margin": {
    label: "Worst-case resistance margin",
    unit: "fraction",
    help: "Above the datasheet maximum, for the re-check of the picks.",
  },
  "options.chiller_cop": { label: "Chiller COP", empty: "From ambient (Carnot fraction)" },
  "options.chiller_runs": { label: "Chiller runs" },
  "options.liquid_loop_kg": { label: "Liquid loop mass", unit: "kg per pack" },
  "options.air_system_kg": { label: "Air system mass", unit: "kg per pack" },
  "options.chiller_kg": { label: "Chiller mass", unit: "kg per pack" },
  "options.life_years": {
    label: "Battery life over",
    unit: "years",
    help: "The duty once a day, parked in between (NREL BLAST-Lite ageing models). 0: no estimate.",
  },
  "options.life_park_C": { label: "Parked between duties at", unit: "°C", empty: "The ambient" },
  "options.heat_to_C": {
    label: "Warm the cells to",
    unit: "°C",
    help: "A study colder than this keeps its heat and tries the heaters.",
  },
  "options.cool_from_C": {
    label: "Cooling starts at",
    unit: "°C",
    help: "Cold study: the radiator valve opens and the fans start above this.",
  },
  "options.heater_max_C": { label: "Coolant heater outlet at most", unit: "°C", help: "Cold study." },
  "options.electricity_p_kWh": {
    label: "Electricity price for the running cost",
    unit: "p/kWh",
    empty: "6.5–32.69 (overnight EV tariff to the Ofgem cap)",
    help: "One price, or a low and a high one. The running cost is the fan, pump and chiller energy over the battery-life years.",
  },
  "options.prices": { label: "Part prices", help: "Price overrides in a study file: see docs/COST.md." },

  // -- a user-defined cell
  "cell.name": { label: "Name" },
  "cell.format": {
    label: "Format",
    help: "A can size (or give both sizes), or prismatic or pouch with the cell's thickness, width and height.",
  },
  "cell.diameter_mm": { label: "Diameter", unit: "mm", empty: "From the format" },
  "cell.height_mm": { label: "Height", unit: "mm", empty: "From the format (a can's)" },
  "cell.thickness_mm": {
    label: "Thickness",
    unit: "mm",
    empty: "For a prismatic or pouch cell",
    help: "Across the layers: the thin side.",
  },
  "cell.width_mm": {
    label: "Width",
    unit: "mm",
    empty: "For a prismatic or pouch cell",
    help: "The face's side along the stack's floor.",
  },
  "cell.tab_share": {
    label: "Tabs' share of the resistance",
    empty: "0.05 (5 %)",
    help: "Its heat goes in at the top, where the terminals are.",
  },
  "cell.charge_map": {
    label: "Charge map",
    empty: "One band from the charging temperatures",
    help: "From the datasheet: the most charge current at each cell temperature. None outside the bands.",
  },
  "cell.DCIR_cold_mOhm": {
    label: "DC resistance in the cold",
    unit: "mΩ",
    empty: "Not given",
    help: "At the temperature below; sets how fast resistance rises in the cold (instead of the activation energy).",
  },
  "cell.T_cold_C": { label: "Temperature of the cold resistance", unit: "°C" },
  "cell.chemistry": { label: "Chemistry" },
  "cell.capacity_Ah": { label: "Capacity", unit: "Ah" },
  "cell.V_nominal": { label: "Nominal voltage", unit: "V" },
  "cell.mass_g": { label: "Mass", unit: "g" },
  "cell.DCIR_mOhm": {
    label: "DC resistance at 25 °C",
    unit: "mΩ",
    help: "DC, not the 1 kHz AC impedance, which is lower and under-predicts heat.",
  },
  "cell.DCIR_max_mOhm": { label: "Maximum DC resistance", unit: "mΩ", empty: "The DC resistance" },
  "cell.max_discharge_A": { label: "Maximum discharge current", unit: "A", empty: "Not checked" },
  "cell.max_charge_A": {
    label: "Maximum charge current",
    unit: "A",
    empty: "Not checked; a road trip charges at 1C",
  },
  "cell.T_max_charge_C": { label: "Maximum charging temperature", unit: "°C", empty: "None given" },
  "cell.T_max_discharge_C": { label: "Maximum discharge temperature", unit: "°C", empty: "None given" },
  "cell.T_min_charge_C": { label: "Minimum charging temperature", unit: "°C", empty: "None given" },
  "cell.T_min_discharge_C": { label: "Minimum discharge temperature", unit: "°C", empty: "None given" },
  "cell.cp_J_kgK": { label: "Heat capacity", unit: "J/kg·K", empty: "Jelly-roll value for the chemistry" },
  "cell.k_radial_W_mK": { label: "Radial conductivity", unit: "W/m·K", empty: "Jelly-roll value for the chemistry" },
  "cell.k_axial_W_mK": { label: "Axial conductivity", unit: "W/m·K", empty: "Jelly-roll value for the chemistry" },
  "cell.Ea_kJ_mol": {
    label: "Resistance activation energy",
    unit: "kJ/mol",
    empty: "20 (about ×2.1 from 25 to 0 °C)",
    help: "How fast resistance rises in the cold.",
  },
  "cell.entropic": { label: "Entropic heat" },
  "cell.entropic_soc": {
    label: "Own entropic heat: states of charge",
    empty: "The chemistry's",
    help: "From 0 to 1, rising; packtherm bpx writes these from a BPX file.",
  },
  "cell.entropic_mV_K": {
    label: "Own entropic heat: dU/dT",
    unit: "mV/K",
    empty: "The chemistry's",
    help: "One value for each state of charge above.",
  },
  "cell.source": { label: "Source", help: "Where the values come from; shown with the results." },
};

/** Words for the choices the format allows. */
export const CHOICE_LABELS: Record<string, string> = {
  constant: "Constant current",
  wltc: "WLTC city driving",
  roadtrip: "Motorway road trip",
  segments: "Custom segments",
  peak_shaving: "Storage: peak shaving",
  daily: "Storage: daily cycling",
  A: "A: 6 h from 13:00",
  B: "B: 4 h from 14:00",
  C: "C: 2 h from 15:00",
  "1": "Once",
  "2": "Twice",
  discharge: "Discharge",
  charge: "Charge",
  none: "None",
  air: "Forced air",
  bottom: "Cold plate (bottom)",
  ribbon: "Side ribbon",
  fins: "Fin plates between cells",
  FOAM: "Foam pad (no PCM)",
  prismatic: "Prismatic",
  pouch: "Pouch",
  hex: "Hexagonal",
  square: "Square",
  event: "During the event only",
  always: "All the time",
  normal: "Normal",
  fast: "Fast",
  NMC: "NMC",
  NCA: "NCA",
  LFP: "LFP",
};

/** The topology "none" means a sealed module, not "no choice". */
export const TOPOLOGY_LABELS: Record<string, string> = {
  none: "Sealed (no cooling)",
  air: "Forced air",
  bottom: "Cold plate (bottom)",
  ribbon: "Side ribbon",
  fins: "Fin plates between cells",
};

export const label = (path: string): Label => LABELS[path] ?? { label: path.split(".").pop() ?? path };
