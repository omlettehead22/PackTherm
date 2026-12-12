// The 3D module view (v0.10): where each cell and each piece of hardware goes, and each cell's temperature.
//
// PackTherm models one cell's share at four places: an interior cell and an edge cell (beside the module's side
// wall, or at the end of a flat stack), each at the coolant inlet and at its outlet. It does not model a whole
// module. This draws a block of cells to show the layout, and takes each cell's peak from those four: a cell
// at the inlet or outlet end in the right row is the modelled one; a cell between is interpolated along the flow,
// since the coolant warms about evenly from cell to cell (the model's coolant balance). Each value is that
// cell's own peak, which can come at a different time from its neighbours'.
//
// Millimetres: x along the flow (inlet at x = 0), y across it, towards the side walls, z up from the cells' base.

export interface ModuleGeometry {
  shape: "can" | "flat";
  diameter_mm?: number;
  thickness_mm?: number;
  width_mm?: number;
  height_mm: number;
  packing: "hex" | "square" | "stack";
  gap_mm: number;
  pitch_mm: number;
  filler: string | null;
  cooling: {
    topology: "none" | "air" | "bottom" | "ribbon" | "fins";
    plate_mm?: number;
    channel_height_mm?: number;
    channel_width_mm?: number;
    channel_coverage?: number;
    bond_mm?: number;
    fin_mm?: number;
    ribbon_mm?: number;
    height_fraction?: number;
    rows_per_ribbon?: number;
  };
  flows: boolean;
  edge_cells: boolean;
}

export type Place = "interior_outlet" | "interior_inlet" | "edge_outlet" | "edge_inlet";
export type Peaks = Record<Place, number | null>;

export const PLACE_LABEL: Record<Place, string> = {
  interior_outlet: "Interior cell at the outlet",
  interior_inlet: "Interior cell at the inlet",
  edge_outlet: "Edge cell at the outlet",
  edge_inlet: "Edge cell at the inlet",
};

export interface CellPlace {
  id: string;
  /** Centre, mm. */
  x: number;
  y: number;
  /** Beside the side wall (cans) or at the end of the stack (flat cells). */
  edge: boolean;
  /** Share of the way along the flow, 0 at the inlet, 1 at the outlet. */
  f: number;
  /** The cell's peak, °C. */
  T: number | null;
  /** The modelled place this cell is, or null if its value is interpolated. */
  modelled: Place | null;
  label: string;
}

export interface Box {
  kind: "plate" | "bond" | "fin" | "filler";
  /** Lower corner and size, mm. */
  x: number;
  y: number;
  z: number;
  dx: number;
  dy: number;
  dz: number;
}

export interface Ribbon {
  /** The ribbon's mid-line in plan, mm, along the flow. */
  points: [number, number][];
  z0: number;
  z1: number;
  thickness: number;
}

export interface Layout {
  cells: CellPlace[];
  boxes: Box[];
  ribbons: Ribbon[];
  /** The block's extent in plan, mm. */
  x0: number;
  x1: number;
  y0: number;
  y1: number;
  /** Lowest point of the hardware, mm (below the cells' base). */
  z0: number;
  notes: string[];
}

/** The four modelled peaks from a design row; null where the study didn't model them. */
export function peaksOf(row: Record<string, unknown>): Peaks {
  const v = (k: string) => {
    const x = row[k];
    return typeof x === "number" && Number.isFinite(x) ? x : null;
  };
  return {
    interior_outlet: v("T_peak_interior_C"),
    interior_inlet: v("T_peak_inlet_C"),
    edge_outlet: v("T_peak_edge_outlet_C"),
    edge_inlet: v("T_peak_edge_inlet_C"),
  };
}

/** Cells along the flow and across it in the block drawn: the model has no module size. */
export const BLOCK = { can: { along: 6, across: 4 }, flat: { along: 8 } };

const lerp = (a: number, b: number, f: number) => a + (b - a) * f;

/** A cell's peak: exact at the modelled places, linear along the flow between them. ``side``: the row whose values
 * it takes; ``exact``: whether the cell really is in that row (an edge cell drawn with interior values is not). */
function cellPeak(p: Peaks, side: "edge" | "interior", f: number, flows: boolean, exact: boolean) {
  const out = p[`${side}_outlet`];
  const inl = p[`${side}_inlet`];
  const place = (at: "inlet" | "outlet" | null): Place | null => (exact && at ? `${side}_${at}` : null);
  // Without a flow, the inlet and outlet cells are the same: every cell in the row is the modelled one.
  if (!flows) return { T: out, modelled: place("outlet") };
  if (inl === null || out === null) return { T: out, modelled: place(f === 1 ? "outlet" : null) };
  return { T: lerp(inl, out, f), modelled: place(f === 0 ? "inlet" : f === 1 ? "outlet" : null) };
}

const positive = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v) && v > 0;

/** Whether the geometry is whole enough to draw (a results file edited by hand, or cut short, may not be). */
export function drawable(g: ModuleGeometry | null | undefined): g is ModuleGeometry {
  if (!g || typeof g !== "object" || !positive(g.height_mm) || !positive(g.pitch_mm) || !g.cooling) return false;
  if (typeof g.gap_mm !== "number" || !Number.isFinite(g.gap_mm) || g.gap_mm < 0) return false;
  if (g.shape === "can") return positive(g.diameter_mm);
  if (g.shape === "flat") return positive(g.thickness_mm) && positive(g.width_mm);
  return false;
}

/** The block to draw, or null when the geometry can't be drawn. */
export function moduleLayout(g: ModuleGeometry, p: Peaks): Layout | null {
  if (!drawable(g)) return null;
  const notes: string[] = [];
  const edgesModelled = g.edge_cells && p.edge_outlet !== null;
  if (!edgesModelled) notes.push("This study didn't model edge cells: the cells by the walls are drawn with the interior values.");
  const cells: CellPlace[] = [];
  const H = g.height_mm;
  let x0: number, x1: number, y0: number, y1: number;
  const fins: Box[] = [];
  const ribbons: Ribbon[] = [];

  if (g.shape === "flat") {
    const n = BLOCK.flat.along;
    const t = g.thickness_mm ?? 0;
    const w = g.width_mm ?? 0;
    for (let i = 0; i < n; i++) {
      const f = i / (n - 1);
      const edge = i === 0 || i === n - 1;
      const { T, modelled } = cellPeak(p, edge && edgesModelled ? "edge" : "interior", f, g.flows, !edge || edgesModelled);
      cells.push({ id: `c${i}`, x: i * g.pitch_mm, y: 0, edge, f, T, modelled, label: `Cell ${i + 1} of ${n}` });
    }
    x0 = -t / 2;
    x1 = (n - 1) * g.pitch_mm + t / 2;
    y0 = -w / 2;
    y1 = w / 2;
    if (g.cooling.topology === "fins") {
      const fin = g.cooling.fin_mm ?? 1;
      for (let i = 0; i < n - 1; i++)
        fins.push({ kind: "fin", x: (i + 0.5) * g.pitch_mm - fin / 2, y: y0, z: 0, dx: fin, dy: w, dz: H });
    }
    if (g.flows && !edgesModelled)
      notes.push("The interior cells' values run between the interior inlet and outlet cells' along the stack.");
    else if (g.flows)
      notes.push(
        "In a stack the end cells are the edge cells, at the inlet and the outlet; the interior cells between are interpolated, and the modelled interior cell is shown cut open beside the block.",
      );
  } else {
    const { along: n, across: m } = BLOCK.can;
    const r = (g.diameter_mm ?? 0) / 2;
    const hex = g.packing === "hex";
    const dyRow = hex ? (g.pitch_mm * Math.sqrt(3)) / 2 : g.pitch_mm;
    const span = (n - 1) * g.pitch_mm + (hex ? g.pitch_mm / 2 : 0);
    for (let j = 0; j < m; j++) {
      const shift = hex && j % 2 ? g.pitch_mm / 2 : 0;
      for (let i = 0; i < n; i++) {
        const f = i / (n - 1);
        const edge = j === 0 || j === m - 1;
        const side = edge && edgesModelled ? "edge" : "interior";
        const { T, modelled } = cellPeak(p, side, f, g.flows, !edge || edgesModelled);
        cells.push({
          id: `c${j}-${i}`,
          x: i * g.pitch_mm + shift,
          y: j * dyRow,
          edge,
          f,
          T,
          modelled,
          label: `Row ${j + 1}, cell ${i + 1} along the flow`,
        });
      }
    }
    x0 = -r;
    x1 = span + r;
    y0 = -r;
    y1 = (m - 1) * dyRow + r;
    if (g.cooling.topology === "ribbon") {
      const per = Math.max(1, g.cooling.rows_per_ribbon ?? 2);
      const hf = g.cooling.height_fraction ?? 0.75;
      const thick = g.cooling.ribbon_mm ?? 2.5;
      for (let j = 0; j + 1 < m; j += per) {
        const a = cells.filter((c) => c.id.startsWith(`c${j}-`));
        const b = cells.filter((c) => c.id.startsWith(`c${j + 1}-`));
        ribbons.push({ points: ribbonLine(a, b, r, x0, x1), z0: ((1 - hf) / 2) * H, z1: ((1 + hf) / 2) * H, thickness: thick });
      }
    }
    if (g.flows)
      notes.push(
        edgesModelled
          ? "The cells at the inlet and outlet ends, in the side rows and in the rows between, are the modelled ones; the rest are interpolated."
          : "The cells at the inlet and outlet ends of the inner rows are the modelled ones; the rest are interpolated.",
      );
  }

  const boxes: Box[] = [...fins];
  let z0 = 0;
  const top = g.cooling.topology;
  if (top === "bottom" || top === "fins") {
    const bond = g.cooling.bond_mm ?? 0;
    const plate = g.cooling.plate_mm ?? 0;
    boxes.push({ kind: "bond", x: x0, y: y0, z: -bond, dx: x1 - x0, dy: y1 - y0, dz: bond });
    boxes.push({ kind: "plate", x: x0 - 4, y: y0 - 4, z: -bond - plate, dx: x1 - x0 + 8, dy: y1 - y0 + 8, dz: plate });
    z0 = -bond - plate;
  }
  if (g.filler) boxes.push({ kind: "filler", x: x0, y: y0, z: 0, dx: x1 - x0, dy: y1 - y0, dz: H });
  return { cells, boxes, ribbons, x0, x1, y0, y1, z0, notes };
}

/** A ribbon's mid-line between two rows of cans: halfway between the nearer surfaces, every half millimetre. */
export function ribbonLine(a: CellPlace[], b: CellPlace[], r: number, x0: number, x1: number): [number, number][] {
  const ya = a[0].y;
  const yb = b[0].y;
  const out: [number, number][] = [];
  for (let x = x0; x <= x1 + 1e-9; x += 0.5) {
    let lo = ya;
    let hi = yb;
    for (const c of a) if (Math.abs(x - c.x) < r) lo = Math.max(lo, c.y + Math.sqrt(r * r - (x - c.x) ** 2));
    for (const c of b) if (Math.abs(x - c.x) < r) hi = Math.min(hi, c.y - Math.sqrt(r * r - (x - c.x) ** 2));
    out.push([x, (lo + hi) / 2]);
  }
  return out;
}

/** The temperature range the view's colours run over. */
export function range(values: (number | null)[]): [number, number] | null {
  const v = values.filter((x): x is number => x !== null && Number.isFinite(x));
  return v.length ? [Math.min(...v), Math.max(...v)] : null;
}
