// The 3D module view's drawing (v0.10), with three.js. Loaded only when the view is opened. It draws once and again
// only when the camera moves, so nothing moves on its own (and "reduce motion" has nothing to stop).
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
  dispose(): void;
}

type Field = NonNullable<PickTrace["field"]>;

const ALUMINIUM = 0xb9bcc0;
const BOND = 0x6f7378;

/** Whether this browser can draw WebGL at all. */
export function webglAvailable(): boolean {
  try {
    const c = document.createElement("canvas");
    return !!(c.getContext("webgl2") || c.getContext("webgl"));
  } catch {
    return false;
  }
}

export function mountScene(
  host: HTMLElement,
  g: ModuleGeometry,
  L: Layout,
  field: Field | null,
  sc: Scale,
  col: SceneColours,
  onPick: (id: string | null) => void,
): SceneHandle {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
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
  const owned: { dispose(): void }[] = [];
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
    const mat = keep(new THREE.MeshStandardMaterial({ color: colour(sc.rgb(c.T)), roughness: 0.75, metalness: 0.05 }));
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
  for (const b of L.boxes) {
    const geo = keep(new THREE.BoxGeometry(b.dx, b.dz, b.dy));
    const mat = keep(
      b.kind === "filler"
        ? new THREE.MeshStandardMaterial({ color: 0xd8c9a8, transparent: true, opacity: 0.22, depthWrite: false })
        : new THREE.MeshStandardMaterial({ color: b.kind === "bond" ? BOND : ALUMINIUM, roughness: 0.5, metalness: 0.3 }),
    );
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
    const mat = keep(new THREE.MeshStandardMaterial({ color: coolant, side: THREE.DoubleSide, roughness: 0.4, metalness: 0.4 }));
    root.add(new THREE.Mesh(geo, mat));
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
  if (field) {
    const cut = cutCell(g, field, sc, col, owned);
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

  const draw = () => renderer.render(scene, camera);
  const resize = () => {
    const w = host.clientWidth || 600;
    const h = host.clientHeight || 380;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    // Back off until every corner of the box round the drawing is inside the view (a few steps converge).
    const corners = [0, 1, 2, 3, 4, 5, 6, 7].map((k) => new THREE.Vector3(k & 1 ? hi.x : lo.x, k & 2 ? hi.y : lo.y, k & 4 ? hi.z : lo.z));
    let distance = radius * 3;
    for (let step = 0; step < 6; step++) {
      camera.position.copy(centre).addScaledVector(view, distance);
      camera.lookAt(centre);
      camera.updateMatrixWorld();
      camera.updateProjectionMatrix();
      const reach = Math.max(...corners.map((c) => { const v = c.clone().project(camera); return Math.max(Math.abs(v.x), Math.abs(v.y)); }));
      distance *= 0.35 + 0.65 * reach; // the box's corners are empty space: let them reach the frame
    }
    camera.position.copy(centre).addScaledVector(view, distance);
    camera.updateProjectionMatrix();
    controls.update();
    draw();
  };
  controls.addEventListener("change", draw);
  const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(resize) : null;
  ro?.observe(host);
  resize();

  // Picking: a click (not a drag) on a cell selects it.
  const ray = new THREE.Raycaster();
  let down: [number, number] | null = null;
  const el = renderer.domElement;
  const onDown = (e: PointerEvent) => (down = [e.clientX, e.clientY]);
  const onUp = (e: PointerEvent) => {
    if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;
    const r = el.getBoundingClientRect();
    ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), camera);
    const hit = ray.intersectObjects([...meshes.values()], false)[0];
    onPick(hit ? (hit.object.userData.id as string) : null);
  };
  el.addEventListener("pointerdown", onDown);
  el.addEventListener("pointerup", onUp);

  let selected: THREE.Mesh | null = null;
  return {
    select(id) {
      if (selected) (selected.material as THREE.MeshStandardMaterial).emissive.setHex(0x000000);
      selected = id ? (meshes.get(id) ?? null) : null;
      if (selected) (selected.material as THREE.MeshStandardMaterial).emissive.copy(colour(col.text)).multiplyScalar(0.35);
      draw();
    },
    dispose() {
      ro?.disconnect();
      el.removeEventListener("pointerdown", onDown);
      el.removeEventListener("pointerup", onUp);
      controls.dispose();
      owned.forEach((o) => o.dispose());
      renderer.dispose();
      el.remove();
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
function cutCell(g: ModuleGeometry, f: Field, sc: Scale, col: SceneColours, owned: { dispose(): void }[]): THREE.Group {
  const grp = new THREE.Group();
  const nx = f.x_mm.length;
  const R = extent(f);
  const H = g.height_mm;
  const layers = f.T_C.length;
  const look = (i: number, j: number) => f.T_C[Math.min(layers - 1, Math.max(0, j))][Math.min(nx - 1, Math.max(0, i))];
  const nearest = (r: number) => {
    let k = 0;
    for (let i = 0; i < nx; i++) if (Math.abs(f.x_mm[i] - r) < Math.abs(f.x_mm[k] - r)) k = i;
    return k;
  };
  const c = document.createElement("canvas");
  let mesh: THREE.Mesh;
  if (f.axis === "angle_deg") {
    const N = 160;
    c.width = c.height = N;
    const ctx = c.getContext("2d");
    const img = ctx?.createImageData(N, N);
    for (let v = 0; v < N; v++)
      for (let u = 0; u < N; u++) {
        const x = ((u + 0.5) / N) * 2 - 1;
        const y = ((v + 0.5) / N) * 2 - 1;
        const r = Math.hypot(x, y) * R;
        const k = 4 * (v * N + u);
        if (!img) continue;
        if (r > R) {
          img.data[k + 3] = 0;
          continue;
        }
        const ang = (Math.abs(Math.atan2(y, x)) * 180) / Math.PI; // 0 towards the ribbon, mirrored
        const j = Math.round((ang / 180) * layers - 0.5);
        const [rr, gg, bb] = sc.rgb(look(nearest(r), j));
        img.data.set([rr * 255, gg * 255, bb * 255, 255], k);
      }
    if (ctx && img) ctx.putImageData(img, 0, 0);
    const geo = new THREE.PlaneGeometry(2 * R, 2 * R);
    geo.rotateX(-Math.PI / 2);
    mesh = new THREE.Mesh(geo, texMaterial(c, owned));
    mesh.position.y = H / 2;
    owned.push(geo);
  } else {
    c.width = 2 * nx;
    c.height = Math.max(1, layers);
    const ctx = c.getContext("2d");
    const img = ctx?.createImageData(c.width, c.height);
    if (ctx && img) {
      for (let j = 0; j < c.height; j++)
        for (let u = 0; u < c.width; u++) {
          const i = u < nx ? nx - 1 - u : u - nx; // mirrored about the axis
          const [rr, gg, bb] = sc.rgb(look(i, j));
          img.data.set([rr * 255, gg * 255, bb * 255, 255], 4 * ((c.height - 1 - j) * c.width + u));
        }
      ctx.putImageData(img, 0, 0);
    }
    const geo = new THREE.PlaneGeometry(2 * R, H);
    mesh = new THREE.Mesh(geo, texMaterial(c, owned));
    mesh.position.y = H / 2;
    owned.push(geo);
  }
  grp.add(mesh);
  // The cell's outline around the slice
  const shell =
    g.shape === "flat"
      ? new THREE.BoxGeometry(g.thickness_mm ?? 1, H, Math.min(g.width_mm ?? 1, 4 * R))
      : new THREE.CylinderGeometry((g.diameter_mm ?? 1) / 2, (g.diameter_mm ?? 1) / 2, H, 40, 1, true);
  const ink = new THREE.Color().setRGB(...col.text, THREE.SRGBColorSpace);
  const lines = new THREE.EdgesGeometry(shell, 30);
  const mat = new THREE.LineBasicMaterial({ color: ink, transparent: true, opacity: 0.5 });
  const e = new THREE.LineSegments(lines, mat);
  e.position.y = H / 2;
  // a faint skin, so the slice reads as inside a cell
  const skinMat = new THREE.MeshBasicMaterial({ color: ink, transparent: true, opacity: 0.06, depthWrite: false, side: THREE.DoubleSide });
  const skin = new THREE.Mesh(shell, skinMat);
  skin.position.y = H / 2;
  grp.add(e, skin);
  owned.push(shell, lines, mat, skinMat);
  return grp;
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
