// The 3D module view's drawing (v0.10), with three.js. Loaded only when the view is opened. It draws once and again
// only when the camera moves, so nothing moves on its own (and "reduce motion" has nothing to stop).
//
// v0.10.0.1: every WebGL context is given back when the view goes (browsers allow about 16 at once, and each pick
// switch made one); a context the browser takes back says so instead of leaving a blank frame; the camera is fitted
// once and then left where the visitor turns it; one finger scrolls the page on a phone and turns the view sideways,
// two zoom; the selected cell is ringed in a colour no temperature uses; a field without points is left out. Simple
// (Lambert) shading and no antialiasing on dense screens, for a quicker first draw on phones.
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { PickTrace } from "../types";
import type { Scale } from "./colour";
import type { Layout, ModuleGeometry } from "./layout";

export interface SceneColours {
  text: [number, number, number];
  coolant: [number, number, number];
}

export interface SceneHandle {
  select(id: string | null): void;
  /** Recolour for another moment (v0.10.1): each cell's temperature by id, and the cut-open cell's field (of the
   * same shape as the one drawn), or null to leave it. Nothing is rebuilt, so the slider stays smooth. */
  paint(cells: Map<string, number | null>, field: (number | null)[][] | null): void;
  /** v0.10.2: the plate and ribbon coloured by the coolant, from its temperature at the inlet cell to the outlet
   * cell's (null: plain metal); the filler tinted by how much of its PCM has melted, 0 to 1 (null: as solid). */
  paintHardware(coolant: [number, number] | null, melted: number | null): void;
  /** v0.10.2: the view as it is now, as a PNG data URL, on the given background colour. */
  snapshot(background: [number, number, number]): string;
  dispose(): void;
}

export interface SceneEvents {
  /** A click on a cell (its id), or on nothing (null). */
  pick(id: string | null): void;
  /** The browser took the WebGL context back (too many open, or the GPU reset). */
  lost(): void;
}

type Field = NonNullable<PickTrace["field"]>;

const ALUMINIUM = 0xb9bcc0;
const BOND = 0x6f7378;
const SOLID = 0xd8c9a8; // a filler PCM, solid
const MELTED = 0xf6f1e7; // and melted: paler, and clearer as liquid wax is

let webgl: boolean | null = null;

/** Whether this browser can draw WebGL at all: tested once, and the test's context given back at once. */
export function webglAvailable(): boolean {
  if (webgl !== null) return webgl;
  try {
    const c = document.createElement("canvas");
    const gl = (c.getContext("webgl2") || c.getContext("webgl")) as WebGLRenderingContext | null;
    webgl = !!gl;
    gl?.getExtension("WEBGL_lose_context")?.loseContext();
  } catch {
    webgl = false;
  }
  return webgl;
}

export function mountScene(
  host: HTMLElement,
  g: ModuleGeometry,
  L: Layout,
  field: Field | null,
  sc: Scale,
  col: SceneColours,
  on: SceneEvents,
): SceneHandle {
  // On a high-density screen the pixels are small enough without antialiasing, which costs most there.
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const renderer = new THREE.WebGLRenderer({ antialias: dpr < 1.5, alpha: true, powerPreference: "low-power" });
  const owned: { dispose(): void }[] = [];
  const release = () => {
    owned.forEach((o) => o.dispose());
    renderer.dispose();
    renderer.forceContextLoss(); // give the context back now, not when the page is collected
    renderer.domElement.remove();
  };
  try {
    return build(renderer, owned, release, host, g, L, field, sc, col, on);
  } catch (e) {
    release();
    throw e;
  }
}

function build(
  renderer: THREE.WebGLRenderer,
  owned: { dispose(): void }[],
  release: () => void,
  host: HTMLElement,
  g: ModuleGeometry,
  L: Layout,
  field: Field | null,
  sc: Scale,
  col: SceneColours,
  on: SceneEvents,
): SceneHandle {
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setClearColor(0x000000, 0);
  host.appendChild(renderer.domElement);
  renderer.domElement.style.display = "block";
  renderer.domElement.style.width = "100%";
  renderer.domElement.style.height = "100%";

  const scene = new THREE.Scene();
  scene.add(new THREE.HemisphereLight(0xffffff, 0x8a8a8a, 2.2));
  const sun = new THREE.DirectionalLight(0xffffff, 1.6);
  sun.position.set(1, 2, 1.4);
  scene.add(sun);

  // Layout mm (x along the flow, y across, z up) to three's (x, y up, z), centred on the block.
  const cx = (L.x0 + L.x1) / 2;
  const cy = (L.y0 + L.y1) / 2;
  const at = (x: number, y: number, z: number) => new THREE.Vector3(x - cx, z, y - cy);
  const root = new THREE.Group();
  scene.add(root);
  const keep = <T extends { dispose(): void }>(x: T) => (owned.push(x), x);
  const colour = (rgb: [number, number, number]) => new THREE.Color().setRGB(...rgb, THREE.SRGBColorSpace);

  // Cells
  const H = g.height_mm;
  const cellGeo = keep(
    g.shape === "flat"
      ? new THREE.BoxGeometry(g.thickness_mm ?? 1, H, g.width_mm ?? 1)
      : new THREE.CylinderGeometry((g.diameter_mm ?? 1) / 2, (g.diameter_mm ?? 1) / 2, H, 40),
  );
  const edgeGeo = keep(new THREE.EdgesGeometry(cellGeo, 30));
  const outline = keep(new THREE.LineBasicMaterial({ color: colour(col.text) }));
  const meshes = new Map<string, THREE.Mesh>();
  for (const c of L.cells) {
    const mat = keep(new THREE.MeshLambertMaterial({ color: colour(sc.rgb(c.T)) }));
    const m = new THREE.Mesh(cellGeo, mat);
    m.position.copy(at(c.x, c.y, H / 2));
    m.userData.id = c.id;
    root.add(m);
    meshes.set(c.id, m);
    if (c.modelled) {
      // Modelled cells are outlined; interpolated ones are plain.
      const e = new THREE.LineSegments(edgeGeo, outline);
      e.position.copy(m.position);
      root.add(e);
    }
  }

  // Hardware
  // What carries the coolant (v0.10.2): each vertex's share of the way along the flow, so it can be coloured by the
  // coolant there. Fins and the bond line are not coolant and stay grey.
  const carriers: { geo: THREE.BufferGeometry; along: Float32Array; plain: THREE.Color }[] = [];
  const carry = (geo: THREE.BufferGeometry, xOf: (i: number) => number, plain: THREE.Color) => {
    const n = geo.getAttribute("position").count;
    const along = new Float32Array(n);
    for (let i = 0; i < n; i++) along[i] = Math.min(1, Math.max(0, (xOf(i) - L.x0) / Math.max(1e-9, L.x1 - L.x0)));
    const c = new Float32Array(3 * n);
    for (let i = 0; i < n; i++) plain.toArray(c, 3 * i);
    geo.setAttribute("color", new THREE.Float32BufferAttribute(c, 3));
    carriers.push({ geo, along, plain });
  };
  let filler: THREE.MeshLambertMaterial | null = null;
  for (const b of L.boxes) {
    const geo = keep(new THREE.BoxGeometry(b.dx, b.dz, b.dy));
    const plate = b.kind === "plate";
    const mat = keep(
      b.kind === "filler"
        ? new THREE.MeshLambertMaterial({ color: SOLID, transparent: true, opacity: 0.22, depthWrite: false })
        : new THREE.MeshLambertMaterial({ color: plate ? 0xffffff : b.kind === "bond" ? BOND : ALUMINIUM, vertexColors: plate }),
    );
    if (b.kind === "filler") filler = mat;
    if (plate) {
      const pos = geo.getAttribute("position");
      carry(geo, (i) => b.x + b.dx / 2 + pos.getX(i), new THREE.Color(ALUMINIUM));
    }
    const m = new THREE.Mesh(geo, mat);
    m.position.copy(at(b.x + b.dx / 2, b.y + b.dy / 2, b.z + b.dz / 2));
    m.renderOrder = b.kind === "filler" ? 2 : 0;
    root.add(m);
  }
  const coolant = colour(col.coolant);
  for (const r of L.ribbons) {
    const pos: number[] = [];
    const idx: number[] = [];
    r.points.forEach(([x, y], i) => {
      pos.push(...at(x, y, r.z0).toArray(), ...at(x, y, r.z1).toArray());
      if (i) idx.push(2 * i - 2, 2 * i - 1, 2 * i, 2 * i - 1, 2 * i + 1, 2 * i);
    });
    const geo = keep(new THREE.BufferGeometry());
    geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    geo.setIndex(idx);
    geo.computeVertexNormals();
    carry(geo, (i) => r.points[Math.floor(i / 2)][0], coolant.clone());
    const mat = keep(new THREE.MeshLambertMaterial({ color: 0xffffff, vertexColors: true, side: THREE.DoubleSide }));
    root.add(new THREE.Mesh(geo, mat));
    // A band of coolant blue along its top, so a ribbon whose coolant is near the cells' colour still shows.
    const band = keep(new THREE.BufferGeometry());
    const bp: number[] = [];
    r.points.forEach(([x, y]) => bp.push(...at(x, y, r.z1 - 2.5).toArray(), ...at(x, y, r.z1 + 0.05).toArray()));
    band.setAttribute("position", new THREE.Float32BufferAttribute(bp, 3));
    band.setIndex(idx);
    band.computeVertexNormals();
    root.add(new THREE.Mesh(band, keep(new THREE.MeshBasicMaterial({ color: coolant, side: THREE.DoubleSide }))));
  }

  // The flow: an arrow along the near side of the block, inlet to outlet, at the coolant's level.
  const span = L.x1 - L.x0;
  const size = Math.max(span, L.y1 - L.y0, H);
  const tag = size * 0.065; // label height
  if (g.flows) {
    const y = L.y1 + 0.08 * size;
    const z = L.z0 / 2; // at the base: under the cells, beside the plate if there is one
    const head = 0.05 * size;
    const arrow = new THREE.ArrowHelper(new THREE.Vector3(1, 0, 0), at(L.x0, y, z), span, coolant, head, head * 0.6);
    root.add(arrow);
    owned.push({ dispose: () => arrow.dispose() });
    root.add(label("Inlet", at(L.x0, y + 1.2 * tag, z), col.text, tag, owned));
    root.add(label("Outlet", at(L.x1, y + 1.2 * tag, z), col.text, tag, owned));
  }

  // The modelled interior outlet cell, cut open at its hottest moment, beside the block.
  let right = L.x1;
  let paintField: ((T_C: (number | null)[][]) => void) | null = null;
  if (field && field.x_mm.length > 1 && field.T_C.length > 0) {
    const cut0 = cutCell(g, field, sc, col, owned);
    paintField = cut0.paint;
    const cut = cut0.group;
    const x = L.x1 + Math.max(40, 0.25 * span) + extent(field);
    cut.position.copy(at(x, (L.y0 + L.y1) / 2, 0));
    root.add(cut);
    root.add(label("Cut open", at(x, (L.y0 + L.y1) / 2, H + 2.2 * tag), col.text, tag, owned));
    right = x + extent(field);
  }

  // Camera: looking down at the near corner, far enough back that everything drawn fits whatever the width.
  const lo = at(L.x0 - 2 * tag, L.y0, Math.min(L.z0, 0));
  const hi = at(right, L.y1 + 0.08 * size + 2 * tag, H + 2 * tag);
  const centre = lo.clone().add(hi).multiplyScalar(0.5);
  const radius = hi.clone().sub(lo).length() / 2;
  const view = new THREE.Vector3(1.25, 1.0, 1.65).normalize();
  const camera = new THREE.PerspectiveCamera(32, 1, 1, radius * 60);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = false;
  controls.target.copy(centre);
  controls.minDistance = radius * 0.5;
  controls.maxDistance = radius * 12;

  // One finger turns the view sideways and leaves vertical swipes to the page (pan-y); two zoom and pan.
  controls.touches = { ONE: THREE.TOUCH.ROTATE, TWO: THREE.TOUCH.DOLLY_PAN };
  renderer.domElement.style.touchAction = "pan-y";

  const draw = () => renderer.render(scene, camera);
  const corners = [0, 1, 2, 3, 4, 5, 6, 7].map((k) => new THREE.Vector3(k & 1 ? hi.x : lo.x, k & 2 ? hi.y : lo.y, k & 4 ? hi.z : lo.z));
  /** Back off until every corner of the box round the drawing is inside the view (a few steps converge). */
  const fit = () => {
    let distance = radius * 3;
    for (let step = 0; step < 6; step++) {
      camera.position.copy(centre).addScaledVector(view, distance);
      camera.lookAt(centre);
      camera.updateMatrixWorld();
      camera.updateProjectionMatrix();
      let reach = 0;
      for (const c of corners) {
        const v = c.clone().project(camera);
        reach = Math.max(reach, Math.abs(v.x), Math.abs(v.y));
      }
      if (!Number.isFinite(reach) || reach <= 0) break;
      distance *= 0.35 + 0.65 * reach; // the box's corners are empty space: let them reach the frame
    }
    camera.position.copy(centre).addScaledVector(view, distance);
    controls.update();
  };
  // Fitted until the visitor turns or zooms it; after that a resize keeps their view.
  let moved = false;
  const onStart = () => (moved = true);
  controls.addEventListener("start", onStart);
  let size0 = "";
  const resize = () => {
    const w = Math.max(1, host.clientWidth || 600);
    const h = Math.max(1, host.clientHeight || 380);
    if (`${w}x${h}` === size0) return;
    size0 = `${w}x${h}`;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    if (!moved) fit();
    draw();
  };
  controls.addEventListener("change", draw);
  const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(() => resize()) : null;
  ro?.observe(host);
  resize();

  const el = renderer.domElement;
  const onLost = (e: Event) => {
    e.preventDefault();
    on.lost();
  };
  el.addEventListener("webglcontextlost", onLost);

  // Picking: a click or tap (not a drag) on a cell selects it; the pointer shows which cells can be clicked.
  const ray = new THREE.Raycaster();
  const hitAt = (x: number, y: number) => {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height) return null;
    ray.setFromCamera(new THREE.Vector2(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1), camera);
    const hit = ray.intersectObjects(cellMeshes, false)[0];
    return hit ? (hit.object.userData.id as string) : null;
  };
  const cellMeshes = [...meshes.values()];
  let down: [number, number] | null = null;
  const onDown = (e: PointerEvent) => (down = [e.clientX, e.clientY]);
  const onUp = (e: PointerEvent) => {
    const d = down;
    down = null;
    if (d && Math.hypot(e.clientX - d[0], e.clientY - d[1]) <= 4) on.pick(hitAt(e.clientX, e.clientY));
  };
  const onCancel = () => (down = null);
  let hoverQueued = false;
  const onMove = (e: PointerEvent) => {
    if (e.pointerType !== "mouse" || down || hoverQueued) return;
    hoverQueued = true;
    requestAnimationFrame(() => {
      hoverQueued = false;
      el.style.cursor = hitAt(e.clientX, e.clientY) ? "pointer" : "grab";
    });
  };
  el.addEventListener("pointerdown", onDown);
  el.addEventListener("pointerup", onUp);
  el.addEventListener("pointercancel", onCancel);
  el.addEventListener("pointermove", onMove);

  // The selected cell: ringed from behind in the coolant colour, which no temperature uses.
  const ringMat = keep(new THREE.MeshBasicMaterial({ color: coolant, side: THREE.BackSide }));
  const ring = new THREE.Mesh(cellGeo, ringMat);
  const grow = g.shape === "flat" ? [1.12, 1.03, 1.02] : [1.16, 1.03, 1.16];
  ring.scale.set(grow[0], grow[1], grow[2]);
  ring.visible = false;
  root.add(ring);

  let gone = false;
  let queued = false;
  const drawSoon = () => {
    // one redraw per frame, however fast the slider moves
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => {
      queued = false;
      if (!gone) draw();
    });
  };
  return {
    paint(temps, fieldT) {
      if (gone) return;
      for (const [id, T] of temps) {
        const m = meshes.get(id);
        if (m) (m.material as THREE.MeshLambertMaterial).color.copy(colour(sc.rgb(T)));
      }
      if (fieldT && paintField) paintField(fieldT);
      drawSoon();
    },
    paintHardware(cool, melted) {
      if (gone) return;
      for (const c of carriers) {
        const attr = c.geo.getAttribute("color") as THREE.BufferAttribute;
        const tmp = new THREE.Color();
        for (let i = 0; i < c.along.length; i++) {
          if (cool) tmp.copy(colour(sc.rgb(cool[0] + (cool[1] - cool[0]) * c.along[i])));
          else tmp.copy(c.plain);
          attr.setXYZ(i, tmp.r, tmp.g, tmp.b);
        }
        attr.needsUpdate = true;
      }
      if (filler) {
        const m = melted === null || !Number.isFinite(melted) ? 0 : Math.min(1, Math.max(0, melted));
        filler.color.set(SOLID).lerp(new THREE.Color(MELTED), m);
        filler.opacity = 0.22 - 0.1 * m;
      }
      drawSoon();
    },
    snapshot(background) {
      if (gone) return "";
      renderer.setClearColor(colour(background), 1);
      draw();
      const url = renderer.domElement.toDataURL("image/png"); // read in the same task as the draw, so it isn't blank
      renderer.setClearColor(0x000000, 0);
      draw();
      return url;
    },
    select(id) {
      if (gone) return;
      const m = id ? meshes.get(id) : undefined;
      ring.visible = !!m;
      if (m) ring.position.copy(m.position);
      draw();
    },
    dispose() {
      if (gone) return;
      gone = true;
      ro?.disconnect();
      el.removeEventListener("pointerdown", onDown);
      el.removeEventListener("pointerup", onUp);
      el.removeEventListener("pointercancel", onCancel);
      el.removeEventListener("pointermove", onMove);
      el.removeEventListener("webglcontextlost", onLost);
      controls.removeEventListener("start", onStart);
      controls.removeEventListener("change", draw);
      controls.dispose();
      release();
    },
  };
}

/** Half the width the cut-open cell takes. */
function extent(f: Field): number {
  return f.x_mm[f.x_mm.length - 1] ?? 10;
}

/** A text label that always faces the camera. */
function label(text: string, pos: THREE.Vector3, rgb: [number, number, number], h: number, owned: { dispose(): void }[]) {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 64;
  const ctx = c.getContext("2d");
  if (ctx) {
    ctx.font = "500 34px system-ui, sans-serif";
    ctx.fillStyle = `rgb(${rgb.map((v) => Math.round(v * 255)).join(",")})`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, 128, 32);
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  const mat = new THREE.SpriteMaterial({ map: tex, depthTest: false });
  owned.push(tex, mat);
  const s = new THREE.Sprite(mat);
  s.position.copy(pos);
  s.scale.set(4 * h, h, 1);
  s.renderOrder = 3;
  return s;
}

/** The modelled cell's field at its hottest moment, as the model solved it: a slice through the can's axis (or the
 * flat cell's thickness), mirrored about it; or, with a side ribbon, a slice across the can at mid-height. */
/** The scale as a 256-step table, so repainting a field for each moment needs no colour maths per pixel. */
function lut(sc: Scale): (T: number | null | undefined) => [number, number, number] {
  const steps: [number, number, number][] = [];
  for (let i = 0; i < 256; i++) {
    const [r, g, b] = sc.rgb(sc.lo + ((sc.hi - sc.lo) * i) / 255);
    steps.push([r * 255, g * 255, b * 255]);
  }
  const [nr, ng, nb] = sc.rgb(null);
  const none: [number, number, number] = [nr * 255, ng * 255, nb * 255];
  return (T) => {
    if (typeof T !== "number" || !Number.isFinite(T)) return none;
    const i = sc.hi > sc.lo ? Math.round(((T - sc.lo) / (sc.hi - sc.lo)) * 255) : 255;
    return steps[Math.min(255, Math.max(0, i))];
  };
}

/** The modelled cell's field, as the model solved it: a slice through the can's axis (or the flat cell's
 * thickness), mirrored about it; or, with a side ribbon, a slice across the can at mid-height. ``paint`` redraws
 * it for another moment's field (v0.10.1), of the same shape. */
function cutCell(
  g: ModuleGeometry,
  f: Field,
  sc: Scale,
  col: SceneColours,
  owned: { dispose(): void }[],
): { group: THREE.Group; paint(T_C: (number | null)[][]): void } {
  const grp = new THREE.Group();
  const nx = f.x_mm.length;
  const R = extent(f);
  const H = g.height_mm;
  const layers = f.T_C.length;
  const colourOf = lut(sc);
  const nearest = (r: number) => {
    let k = 0;
    for (let i = 0; i < nx; i++) if (Math.abs(f.x_mm[i] - r) < Math.abs(f.x_mm[k] - r)) k = i;
    return k;
  };
  const c = document.createElement("canvas");
  // For each pixel, the field point it shows (layer j, point i), or -1 outside the slice: worked out once.
  let geo: THREE.PlaneGeometry;
  let src: Int32Array;
  if (f.axis === "angle_deg") {
    const N = 160;
    c.width = c.height = N;
    src = new Int32Array(N * N).fill(-1);
    for (let v = 0; v < N; v++)
      for (let u = 0; u < N; u++) {
        const x = ((u + 0.5) / N) * 2 - 1;
        const y = ((v + 0.5) / N) * 2 - 1;
        const r = Math.hypot(x, y) * R;
        if (r > R) continue;
        const ang = (Math.abs(Math.atan2(y, x)) * 180) / Math.PI; // 0 towards the ribbon, mirrored
        const j = Math.min(layers - 1, Math.max(0, Math.round((ang / 180) * layers - 0.5)));
        src[v * N + u] = j * nx + nearest(r);
      }
    geo = new THREE.PlaneGeometry(2 * R, 2 * R);
    geo.rotateX(-Math.PI / 2);
  } else {
    c.width = 2 * nx;
    c.height = Math.max(1, layers);
    src = new Int32Array(c.width * c.height);
    for (let j = 0; j < c.height; j++)
      for (let u = 0; u < c.width; u++) {
        const i = u < nx ? nx - 1 - u : u - nx; // mirrored about the axis
        src[(c.height - 1 - j) * c.width + u] = j * nx + i;
      }
    geo = new THREE.PlaneGeometry(2 * R, H);
  }
  owned.push(geo);
  const ctx = c.getContext("2d");
  const img = ctx?.createImageData(c.width, c.height) ?? null;
  const mat = texMaterial(c, owned);
  const paint = (T_C: (number | null)[][]) => {
    if (!ctx || !img) return;
    const d = img.data;
    for (let p = 0; p < src.length; p++) {
      const s = src[p];
      if (s < 0) {
        d[4 * p + 3] = 0;
        continue;
      }
      const [r, g, b] = colourOf(T_C[Math.floor(s / nx)]?.[s % nx]);
      d[4 * p] = r;
      d[4 * p + 1] = g;
      d[4 * p + 2] = b;
      d[4 * p + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
    if (mat.map) mat.map.needsUpdate = true;
  };
  paint(f.T_C);
  const mesh = new THREE.Mesh(geo, mat);
  mesh.position.y = H / 2;
  grp.add(mesh);
  // The cell's outline around the slice
  const shell =
    g.shape === "flat"
      ? new THREE.BoxGeometry(g.thickness_mm ?? 1, H, Math.min(g.width_mm ?? 1, 4 * R))
      : new THREE.CylinderGeometry((g.diameter_mm ?? 1) / 2, (g.diameter_mm ?? 1) / 2, H, 40, 1, true);
  const ink = new THREE.Color().setRGB(...col.text, THREE.SRGBColorSpace);
  const lines = new THREE.EdgesGeometry(shell, 30);
  const lineMat = new THREE.LineBasicMaterial({ color: ink, transparent: true, opacity: 0.5 });
  const e = new THREE.LineSegments(lines, lineMat);
  e.position.y = H / 2;
  // a faint skin, so the slice reads as inside a cell
  const skinMat = new THREE.MeshBasicMaterial({ color: ink, transparent: true, opacity: 0.06, depthWrite: false, side: THREE.DoubleSide });
  const skin = new THREE.Mesh(shell, skinMat);
  skin.position.y = H / 2;
  grp.add(e, skin);
  owned.push(shell, lines, lineMat, skinMat);
  return { group: grp, paint };
}

function texMaterial(c: HTMLCanvasElement, owned: { dispose(): void }[]) {
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.magFilter = THREE.NearestFilter;
  tex.minFilter = THREE.NearestFilter;
  const mat = new THREE.MeshBasicMaterial({ map: tex, side: THREE.DoubleSide, transparent: true });
  owned.push(tex, mat);
  return mat;
}
