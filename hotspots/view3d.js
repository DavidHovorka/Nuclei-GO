// Gamma survey tabletop viewer: Explore (terrain + glass value surface) and
// Story (deterministic five-chapter tour). Everything shown comes from the embedded scene JSON (schema 2);
// the code holds no site names, coordinates, levels or nuclide names.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { CSS2DRenderer, CSS2DObject } from "three/addons/renderers/CSS2DRenderer.js";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

window.__viewerStarted = true;
window.__viewerReady = false;

const params = new URLSearchParams(location.search);
const SHOT = params.get("shot");
const T_PARAM = params.has("t") ? Number(params.get("t")) : null;
const CHAPTER_PARAM = params.has("chapter") ? Math.max(1, Math.round(Number(params.get("chapter")) || 1)) : null;
const MODE_PARAM = params.get("mode") || ((T_PARAM != null || CHAPTER_PARAM != null) ? "story" : "explore");
const LITE = params.get("lite") === "1";
const STILL = SHOT != null || T_PARAM != null; // deterministic frame: no wall clock, no intro, no turntable
const REDUCED = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
const $ = id => document.getElementById(id);
const status = $("status");

// ---------------------------------------------------------------- helpers
const fmt = (v, d = 3) => {
  if (v == null || !isFinite(v)) return "–";
  const a = Math.abs(v);
  if (a >= 1000) return Math.round(v).toLocaleString("en-US");
  if (a >= 100) return v.toFixed(0);
  return Number(v.toPrecision(d)).toString();
};
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const unitPretty = u => (u || "").replace(/^uSv/, "µSv").replace(/^u/, "µ");
const srgb = rgba => new THREE.Color().setRGB(rgba[0] / 255, rgba[1] / 255, rgba[2] / 255, THREE.SRGBColorSpace);
const cssRGBA = (rgba, a) => `rgba(${rgba[0]},${rgba[1]},${rgba[2]},${a ?? rgba[3] / 255})`;
const cssRGB = rgba => `rgb(${rgba[0]},${rgba[1]},${rgba[2]})`;
const inkOn = rgba => ((0.2126 * rgba[0] + 0.7152 * rgba[1] + 0.0722 * rgba[2]) / 255 > 0.55 ? "#101317" : "#ffffff");
const log10 = Math.log10;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const clamp01 = v => clamp(v, 0, 1);
const lerp = (a, b, t) => a + (b - a) * t;
const ease = t => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const list = names => names.length <= 1 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;

function decodeF32(b64) {
  const bin = atob(b64), n = bin.length >> 2, view = new DataView(new ArrayBuffer(bin.length));
  for (let i = 0; i < bin.length; i++) view.setUint8(i, bin.charCodeAt(i));
  const out = new Float32Array(n);
  for (let i = 0; i < n; i++) out[i] = view.getFloat32(i * 4, true);
  return out;
}

function decodeSurface(sf) { // u16 heights above the DEM minimum, rows from the south edge
  if (!sf?.data || !sf.shape) return null;
  const [R, C] = sf.shape, bin = atob(sf.data), n = R * C;
  if (bin.length !== 2 * n || R < 2 || C < 2) return null;
  const h = new Float32Array(n), k = (sf.max_m || 0) / 65535;
  for (let i = 0; i < n; i++) h[i] = (bin.charCodeAt(2 * i) | (bin.charCodeAt(2 * i + 1) << 8)) * k;
  const southFirst = (sf.row_order || "south-to-north") === "south-to-north";
  let max = 0; for (const v of h) max = Math.max(max, v);
  return { R, C, max, at: (rs, c) => h[(southFirst ? rs : R - 1 - rs) * C + c] };
}

function gaussian(src, nr, nc, sigma) {
  if (!(sigma > 0.25)) return Float32Array.from(src);
  const r = Math.ceil(sigma * 3), k = [];
  for (let i = -r; i <= r; i++) k.push(Math.exp(-(i * i) / (2 * sigma * sigma)));
  const tmp = new Float32Array(nr * nc), out = new Float32Array(nr * nc);
  for (let i = 0; i < nr; i++) for (let j = 0; j < nc; j++) {
    let a = 0, ws = 0;
    for (let t = -r; t <= r; t++) { const jj = j + t; if (jj < 0 || jj >= nc) continue; const v = src[i * nc + jj]; if (!isFinite(v)) continue; a += v * k[t + r]; ws += k[t + r]; }
    tmp[i * nc + j] = ws ? a / ws : NaN;
  }
  for (let i = 0; i < nr; i++) for (let j = 0; j < nc; j++) {
    let a = 0, ws = 0;
    for (let t = -r; t <= r; t++) { const ii = i + t; if (ii < 0 || ii >= nr) continue; const v = tmp[ii * nc + j]; if (!isFinite(v)) continue; a += v * k[t + r]; ws += k[t + r]; }
    out[i * nc + j] = isFinite(src[i * nc + j]) && ws ? a / ws : NaN;
  }
  return out;
}

function median(arr) {
  const a = Array.from(arr).filter(Number.isFinite).sort((x, y) => x - y);
  return a.length ? a[Math.floor(a.length / 2)] : NaN;
}

// Rebuilding terrain anchors must release their WebGL resources.
function clearGroup(group) {
  const geometries = new Set(), materials = new Set();
  group.traverse(o => {
    if (o.geometry) geometries.add(o.geometry);
    for (const m of (Array.isArray(o.material) ? o.material : [o.material])) if (m) materials.add(m);
    if (o.isCSS2DObject) o.element.remove();
  });
  for (const g of geometries) g.dispose();
  for (const m of materials) m.dispose();
  group.clear();
}
// CSS2DRenderer checks each label's own visibility.
function setVis(group, v) {
  group.visible = v;
  group.traverse(o => { if (o.isCSS2DObject) { o.visible = v; o.element.style.display = v ? "" : "none"; } });
}

// ---------------------------------------------------------------- data adapter (the only place reading the scene)
function loadScene() {
  const scene = JSON.parse($("scene-data").textContent);
  if (!scene.grids?.length) throw new Error("The scene has no value grids (schema_version 2 is required).");
  const quantities = scene.grids.map(g => {
    const layer = scene.layers?.[g.layer] || {};
    const [nr, nc] = g.shape;
    const raw = decodeF32(g.data);
    const gb = g.bounds_projected, dx = (gb[2] - gb[0]) / nc, dy = (gb[3] - gb[1]) / nr;
    const isNuclide = g.kind === "nuclide";
    // Display-only smoothing of the dose surface (sigma = 1 m) unless the pipeline already smoothed it.
    const sigmaM = isNuclide || g.smoothing_sigma_m >= 1 ? 0 : 1;
    const smooth = sigmaM ? gaussian(raw, nr, nc, sigmaM / Math.min(dx, dy)) : raw;
    const bins = g.scale.bins;
    const max = g.max ?? -Infinity;
    let v0;
    if (isNuclide) {
      const firstVisible = bins.find(b => b.rgba[3] > 0 && b.low != null);
      v0 = firstVisible ? firstVisible.low : Math.max(median(smooth), 1e-3);
    } else v0 = Math.max(median(smooth), 1e-6);
    const verdict = g.verdict || null;
    const q = {
      id: g.id, name: g.name, kind: g.kind, isNuclide, unit: unitPretty(g.unit), quantity: g.quantity, layer, verdict,
      present: isNuclide ? !!verdict?.present : true, raw, smooth, sigmaM, smoothingM: g.smoothing_sigma_m, nr, nc, gb, dx, dy,
      bins, max, v0, stride: g.stride || 1,
      peaks: (isNuclide ? g.peaks || [] : scene.peaks || []).map(p => ({ ...p, x: p.local[0], z: p.local[2] })),
    };
    q.decades = q.max > v0 ? log10(q.max / v0) : 0;
    q.show3d = q.present && q.decades > 0.05;
    return q;
  });
  return { scene, quantities };
}

// ---------------------------------------------------------------- main
async function main() {
  const { scene, quantities } = loadScene();
  const doseQ = quantities.find(q => q.kind === "dose") || quantities[0];
  const nuclideQs = quantities.filter(q => q.isNuclide);
  const W = scene.width, D = scene.depth, span = Math.max(W, D);
  const sb = scene.bounds_projected;
  const cE = (sb[0] + sb[2]) / 2, cN = (sb[1] + sb[3]) / 2;
  const toLocal = (E, N) => [E - cE, cN - N]; // x = east, z = -north
  const Hs = scene.heights, HR = Hs.length, HC = Hs[0].length;
  const southFirst = (scene.heights_row_order || "south-to-north") === "south-to-north";
  const hAt = (rs, c) => (southFirst ? Hs[rs][c] : Hs[HR - 1 - rs][c]); // rs counts rows from the south edge
  // Same SW-SE-NW / SE-NE-NW triangles as the terrain mesh and the pipeline's drape().
  function fieldSampler(R, C, at) {
    return (x, z) => {
      const c = clamp((x / W + 0.5) * (C - 1), 0, C - 1), r = clamp((0.5 - z / D) * (R - 1), 0, R - 1);
      const c0 = Math.min(Math.floor(c), C - 2), r0 = Math.min(Math.floor(r), R - 2), fe = c - c0, fn = r - r0;
      const sw = at(r0, c0), se = at(r0, c0 + 1), nw = at(r0 + 1, c0), ne = at(r0 + 1, c0 + 1);
      return fe + fn <= 1 ? sw + fe * (se - sw) + fn * (nw - sw) : ne + (1 - fe) * (nw - ne) + (1 - fn) * (se - ne);
    };
  }
  const groundHeight = fieldSampler(HR, HC, hAt);
  // Surface model: the ground with buildings and other structures (same datum and origin as the DEM heights);
  // vegetation is cut out of it and drawn as tree models.
  const surf = decodeSurface(scene.surface);
  const surfaceHeight = surf ? fieldSampler(surf.R, surf.C, surf.at) : groundHeight;
  // terrainScale multiplies relief (0 = flat, 1 = true scale); surfaceOn swaps the bare ground for the surface model.
  let terrainScale = 1, surfaceOn = false;
  const terrainHeight = (x, z) => (surfaceOn ? surfaceHeight(x, z) : groundHeight(x, z));
  const terrainY = (x, z) => terrainHeight(x, z) * terrainScale;
  let hMax = 0; for (const row of Hs) for (const v of row) hMax = Math.max(hMax, v);
  const terrainMax = hMax, surfaceMax = surf ? surf.max : hMax;
  const terrainGeometries = [];
  function attachToTerrain(geometry, fixedBottom = false) {
    const pos = geometry.getAttribute("position");
    terrainGeometries.push({ geometry, base: pos.array.slice(), fixedBottom });
    return geometry;
  }
  const cellXZ = (q, i, j) => toLocal(q.gb[0] + (j + 0.5) * q.dx, q.gb[3] - (i + 0.5) * q.dy);
  function sampleQ(q, arr, x, z) { // bilinear in cell-centre space; NaN outside the grid
    const E = x + cE, N = cN - z;
    const j = (E - q.gb[0]) / q.dx - 0.5, i = (q.gb[3] - N) / q.dy - 0.5;
    if (i < -0.5 || j < -0.5 || i > q.nr - 0.5 || j > q.nc - 0.5) return NaN;
    const ci = clamp(i, 0, Math.max(0, q.nr - 1.0001)), cj = clamp(j, 0, Math.max(0, q.nc - 1.0001));
    const i0 = Math.floor(ci), j0 = Math.floor(cj), fi = ci - i0, fj = cj - j0, n = q.nc;
    const i1 = Math.min(i0 + 1, q.nr - 1), j1 = Math.min(j0 + 1, q.nc - 1);
    return arr[i0 * n + j0] * (1 - fi) * (1 - fj) + arr[i0 * n + j1] * fj * (1 - fi) + arr[i1 * n + j0] * (1 - fj) * fi + arr[i1 * n + j1] * fi * fj;
  }
  const survey = scene.survey || {};
  const [sx0, sz0, sx1, sz1] = survey.local_rect || [doseQ.gb[0] - cE, cN - doseQ.gb[3], doseQ.gb[2] - cE, cN - doseQ.gb[1]];
  const sW = sx1 - sx0, sD = sz1 - sz0, sCx = (sx0 + sx1) / 2, sCz = (sz0 + sz1) / 2;

  // Height encoding: glass surface height = K * log10(value / v0), one common K for every layer.
  const TARGET_H = 0.25 * Math.max(sW, sD);
  const maxDecades = Math.max(...quantities.filter(q => q.show3d).map(q => q.decades), 0);
  const refDecades = doseQ.show3d ? doseQ.decades : maxDecades;
  let K = refDecades > 0 ? TARGET_H / Math.max(refDecades, 1) : 0;
  if (K * maxDecades > 0.42 * span) K = 0.42 * span / maxDecades;
  for (const q of quantities) q.K = q.decades > 0 ? K : 0;
  const LIFT = Math.max(0.25, span * 0.0018);
  const heightOf = (q, v) => (q.K && v > q.v0 ? q.K * log10(v / q.v0) : 0);
  const isoContours = (scene.contours || []).filter(c => (c.grid || "dose") === "dose");
  const isoLevels = isoContours.filter(c => c.reached && c.rings?.length).map(c => c.level);
  const binOf = (q, v) => { let c = q.bins[0]; for (const b of q.bins) if (b.low == null || v >= b.low) c = b; return c; };
  const accentOf = q => { const vis = q.bins.filter(b => b.rgba[3] > 0 && b.low != null); return (vis[Math.min(vis.length - 1, Math.floor(vis.length * 0.6))] || q.bins[q.bins.length - 1]).rgba; };

  // ---------------------------------------------------------------- renderer
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ antialias: !LITE, preserveDrawingBuffer: true, powerPreference: "high-performance" });
  } catch (e) {
    throw new Error("WebGL is not available in this browser. Enable hardware acceleration or use a current Chrome, Firefox or Safari.");
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, STILL || LITE ? 1 : 1.5));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.shadowMap.enabled = !LITE;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  $("stage").appendChild(renderer.domElement);
  const labelRenderer = new CSS2DRenderer({ element: $("labels") });

  const world = new THREE.Scene();
  world.background = new THREE.Color("#151921");
  const pmrem = new THREE.PMREMGenerator(renderer);
  world.environment = pmrem.fromScene(new RoomEnvironment(renderer), 0.04).texture;
  const camera = new THREE.PerspectiveCamera(34, 1, span / 500, span * 60);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = !STILL; controls.dampingFactor = 0.07;
  controls.minDistance = span * 0.25; controls.maxDistance = span * 5;
  controls.maxPolarAngle = Math.PI * 0.47;
  controls.rotateSpeed = 0.6; controls.zoomSpeed = 0.8; controls.autoRotateSpeed = 0.45;

  // Summer daylight: blue sky fill, warm low-afternoon sun from the south-west.
  world.add(new THREE.HemisphereLight(0xd3e2f4, 0x4a4433, 0.95));
  const key = new THREE.DirectionalLight(0xfff0dc, 2.25);
  key.position.set(-0.75 * span, 1.45 * span, 0.85 * span);
  key.castShadow = !LITE;
  key.shadow.mapSize.set(2048, 2048);
  Object.assign(key.shadow.camera, { left: -span, right: span, top: span, bottom: -span, near: span * 0.3, far: span * 4 });
  key.shadow.bias = -0.0004; key.shadow.normalBias = 0.02; key.shadow.radius = 5;
  world.add(key);
  const rim = new THREE.DirectionalLight(0xdce4f0, 0.55);
  rim.position.set(0.6 * span, 0.5 * span, -1.2 * span);
  world.add(rim);

  // ---------------------------------------------------------------- topographic base block
  // Zero elevation sits flush with the black base; only positive terrain relief rises above it.
  const M = 0.032 * span, P = 0.014 * span;
  const plinthTop = -0.05, floorY = plinthTop - P;
  const diorama = new THREE.Group(); world.add(diorama);
  const terrainGeo = new THREE.BufferGeometry();
  {
    const pos = [], uv = [], idx = [];
    for (let r = 0; r < HR; r++) for (let c = 0; c < HC; c++) { // r counted from the south edge
      pos.push((c / (HC - 1) - 0.5) * W, hAt(r, c), (0.5 - r / (HR - 1)) * D);
      uv.push(c / (HC - 1), r / (HR - 1)); // orthophoto is north-up: v = 1 at the north edge
      if (r < HR - 1 && c < HC - 1) { const k = r * HC + c; idx.push(k, k + 1, k + HC, k + 1, k + HC + 1, k + HC); }
    }
    terrainGeo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    terrainGeo.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    terrainGeo.setIndex(idx); terrainGeo.computeVertexNormals();
  }
  attachToTerrain(terrainGeo);
  const texLoader = new THREE.TextureLoader();
  const loadTex = uri => new Promise(res => texLoader.load(uri, t => { t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = renderer.capabilities.getMaxAnisotropy(); res(t); }, undefined, () => res(null)));
  const orthoTex = scene.orthophoto ? await loadTex(scene.orthophoto) : null;
  const terrainMat = new THREE.MeshStandardMaterial({ map: orthoTex, color: orthoTex ? 0xffffff : 0x6f7a5c, roughness: 0.92, metalness: 0, envMapIntensity: 0.35, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 });
  const terrain = new THREE.Mesh(terrainGeo, terrainMat);
  terrain.name = "terrain";
  terrain.receiveShadow = true; diorama.add(terrain);
  const overlayMat = new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.6, depthWrite: false, toneMapped: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
  const overlay = new THREE.Mesh(terrainGeo, overlayMat);
  overlay.renderOrder = 2; diorama.add(overlay);
  let surfaceMesh = null, surfaceOverlay = null;
  if (surf) {
    const g = new THREE.BufferGeometry(), pos = new Float32Array(surf.R * surf.C * 3), uv = new Float32Array(surf.R * surf.C * 2), idx = [];
    for (let r = 0; r < surf.R; r++) for (let c = 0; c < surf.C; c++) { // r counted from the south edge
      const k = r * surf.C + c;
      pos[3 * k] = (c / (surf.C - 1) - 0.5) * W; pos[3 * k + 1] = surf.at(r, c); pos[3 * k + 2] = (0.5 - r / (surf.R - 1)) * D;
      uv[2 * k] = c / (surf.C - 1); uv[2 * k + 1] = r / (surf.R - 1);
      if (r < surf.R - 1 && c < surf.C - 1) idx.push(k, k + 1, k + surf.C, k + 1, k + surf.C + 1, k + surf.C);
    }
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
    g.setIndex(idx); g.computeVertexNormals();
    // Baked occlusion: walls and the ground at their foot darken, so structures read as solid volumes.
    const nrm = g.getAttribute("normal"), col = new Float32Array(surf.R * surf.C * 3);
    for (let r = 0; r < surf.R; r++) for (let c = 0; c < surf.C; c++) {
      const k = r * surf.C + c, x = pos[3 * k], z = pos[3 * k + 2];
      const above = Math.max(0, pos[3 * k + 1] - groundHeight(x, z));
      const steep = 1 - Math.abs(nrm.getY(k));
      const ao = above < 0.3 ? 1 : clamp(0.55 + 0.45 * Math.min(1, above / 9), 0.5, 1) * (1 - 0.35 * steep);
      col[3 * k] = col[3 * k + 1] = col[3 * k + 2] = ao;
    }
    g.setAttribute("color", new THREE.BufferAttribute(col, 3));
    const surfaceMat = terrainMat.clone(); surfaceMat.vertexColors = true;
    surfaceMesh = new THREE.Mesh(g, surfaceMat);
    surfaceMesh.name = "surface"; surfaceMesh.receiveShadow = true; surfaceMesh.visible = false; diorama.add(surfaceMesh);
    surfaceOverlay = new THREE.Mesh(g, overlayMat);
    surfaceOverlay.renderOrder = 2; surfaceOverlay.visible = false; diorama.add(surfaceOverlay);
  }
  // 3D trees at the DSM positions: three crown shapes, per-tree proportions and orthophoto foliage colours.
  // Trees over raised dose or between the camera and a hotspot turn see-through (dithered), so data stays visible.
  const treeDefs = Array.isArray(scene.trees) ? scene.trees : [];
  let treeGroup = null, updateTrees = () => {}, fadeTrees = () => {};
  if (treeDefs.length) {
    const fadeShader = shader => {
      shader.vertexShader = shader.vertexShader.replace("#include <common>", "#include <common>\nattribute float aFade; varying float vFade;")
        .replace("#include <begin_vertex>", "#include <begin_vertex>\nvFade = aFade;");
      shader.fragmentShader = shader.fragmentShader.replace("#include <common>", `#include <common>
        varying float vFade;
        float bayer4(vec2 p) { ivec2 q = ivec2(mod(p, 4.0)); int i = q.x + 4 * q.y;
          int m[16] = int[16](0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5); return (float(m[i]) + 0.5) / 16.0; }`)
        .replace("void main() {", "void main() {\n  if (vFade < bayer4(gl_FragCoord.xy)) discard;");
    };
    const trunkGeo = buildTreeTrunkGeometry();
    const crownGeos = [1, 2, 3].map(seed => buildTreeCrownGeometry(seed));
    const foliageTex = makeFoliageTexture();
    const trunkMat = new THREE.MeshStandardMaterial({ color: 0xffffff, vertexColors: true, roughness: 0.94, metalness: 0, envMapIntensity: 0.2 });
    const crownMat = new THREE.MeshStandardMaterial({ color: 0xffffff, map: foliageTex, bumpMap: foliageTex, bumpScale: 0.45, vertexColors: true, roughness: 0.88, metalness: 0, envMapIntensity: 0.3 });
    trunkMat.onBeforeCompile = fadeShader; crownMat.onBeforeCompile = fadeShader;
    const rnd = i => { const v = Math.sin(i * 127.1 + 311.7) * 43758.5453; return v - Math.floor(v); };
    const variantOf = i => Math.floor(rnd(i * 3 + 1) * 3) % 3;
    const members = [[], [], []]; treeDefs.forEach((_, i) => members[variantOf(i)].push(i));
    const withFade = (geo, n) => { const g = geo.clone(); g.setAttribute("aFade", new THREE.InstancedBufferAttribute(new Float32Array(n).fill(1), 1)); return g; };
    const trunks = new THREE.InstancedMesh(withFade(trunkGeo, treeDefs.length), trunkMat, treeDefs.length);
    const crowns = members.map((ids, v) => new THREE.InstancedMesh(withFade(crownGeos[v], Math.max(1, ids.length)), crownMat, Math.max(1, ids.length)));
    crowns.forEach((m, v) => { m.count = members[v].length; });
    // hidden trees must not leave shadows behind: the shadow pass discards with the same pattern
    const depthMat = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking });
    depthMat.onBeforeCompile = fadeShader;
    for (const m of [trunks, ...crowns]) { m.castShadow = !LITE; m.receiveShadow = true; m.customDepthMaterial = depthMat; }
    const colTmp = new THREE.Color();
    members.forEach((ids, v) => ids.forEach((i, slot) => {
      const rgb = Array.isArray(treeDefs[i][4]) && treeDefs[i][4].length >= 3 ? treeDefs[i][4] : [92, 114, 78];
      const k = 0.9 + 0.2 * rnd(i * 7 + 2);
      colTmp.setRGB(rgb[0] / 255 * k, rgb[1] / 255 * k, rgb[2] / 255 * k * 0.96, THREE.SRGBColorSpace);
      crowns[v].setColorAt(slot, colTmp);
    }));
    for (const m of crowns) if (m.instanceColor) m.instanceColor.needsUpdate = true;
    treeGroup = new THREE.Group(); treeGroup.name = "trees";
    treeGroup.add(trunks, ...crowns);
    diorama.add(treeGroup);
    const dummy = new THREE.Object3D();
    updateTrees = () => {
      members.forEach((ids, v) => ids.forEach((i, slot) => {
        const [x, z, h, r] = treeDefs[i];
        const cr = Math.max(r, h * 0.34), sx = 0.88 + 0.26 * rnd(i * 5 + 3), sz = 0.88 + 0.26 * rnd(i * 11 + 4);
        dummy.position.set(x, terrainY(x, z), z);
        dummy.rotation.set((rnd(i * 13 + 5) - 0.5) * 0.08, rnd(i * 17 + 6) * Math.PI * 2, (rnd(i * 19 + 7) - 0.5) * 0.08);
        dummy.scale.set(cr * sx, h * (0.95 + 0.1 * rnd(i * 23 + 8)), cr * sz);
        dummy.updateMatrix();
        trunks.setMatrixAt(i, dummy.matrix);
        crowns[v].setMatrixAt(slot, dummy.matrix);
      }));
      trunks.instanceMatrix.needsUpdate = true;
      for (const m of crowns) m.instanceMatrix.needsUpdate = true;
    };
    updateTrees();
    // see-through: target visibility per tree, eased towards it every frame
    const vis = new Float32Array(treeDefs.length).fill(1), GHOST = 0; // faded trees leave only their orthophoto imprint
    const seg = new THREE.Line3(), pt = new THREE.Vector3(), near = new THREE.Vector3();
    fadeTrees = (cam, targets, inFocus, dt) => {
      const k = dt > 0 ? 1 - Math.exp(-dt * 6) : 1;
      let changed = false;
      treeDefs.forEach(([x, z, h, r], i) => {
        const cr = Math.max(r, h * 0.34), y0 = terrainY(x, z);
        let goal = inFocus(x, z, cr) ? GHOST : 1;
        if (goal === 1) for (const t of targets) {
          seg.set(cam, t); pt.set(x, y0 + h * 0.62, z);
          seg.closestPointToPoint(pt, true, near);
          if (near.distanceTo(pt) < cr * 1.05 + 0.5 && near.distanceTo(t) > 1.5) { goal = GHOST; break; }
        }
        let nv = vis[i] + (goal - vis[i]) * k;
        if (Math.abs(goal - nv) < 2e-3) nv = goal;
        if (nv !== vis[i]) { vis[i] = nv; changed = true; }
      });
      if (!changed) return;
      trunks.geometry.getAttribute("aFade").array.set(vis); trunks.geometry.getAttribute("aFade").needsUpdate = true;
      members.forEach((ids, v) => { const a = crowns[v].geometry.getAttribute("aFade"); ids.forEach((i, slot) => { a.array[slot] = vis[i]; }); a.needsUpdate = true; });
    };
  }
  await Promise.all(quantities.map(async q => { q.tex = q.layer.image ? await loadTex(q.layer.image) : null; }));
  // Dose bins below the lowest isoline are context, not findings: they stay on the ground map, but faint.
  const isoFloor = Math.min(...(scene.contours || []).filter(c => (c.grid || "dose") === "dose").map(c => c.level));
  for (const b of doseQ.bins) b.faint = Number.isFinite(isoFloor) && b.high != null && b.high <= isoFloor;
  if (doseQ.tex?.image && doseQ.bins.some(b => b.faint)) doseQ.tex = fadeBins(doseQ.tex, doseQ.bins.filter(b => b.faint).map(b => b.rgba));

  const strataTex = makeStrataTexture(); strataTex.wrapS = THREE.RepeatWrapping;
  const wallMat = new THREE.MeshStandardMaterial({ map: strataTex, roughness: 0.92, metalness: 0.02, envMapIntensity: 0.25, side: THREE.DoubleSide });
  const wallGroup = new THREE.Group(); wallGroup.name = "terrain-walls"; diorama.add(wallGroup);
  function wall(points) {
    const pos = [], uv = [], idx = []; let s = 0;
    points.forEach(([x, z], k) => {
      if (k) s += Math.hypot(x - points[k - 1][0], z - points[k - 1][1]);
      pos.push(x, terrainY(x, z), z, x, plinthTop, z);
      const u = s / (span * 0.5); uv.push(u, 0, u, 1);
      if (k) { const a = (k - 1) * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
    });
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    g.setIndex(idx); g.computeVertexNormals();
    attachToTerrain(g, true);
    const m = new THREE.Mesh(g, wallMat); m.castShadow = true; m.receiveShadow = true; return m;
  }
  const edge = (n, f) => Array.from({ length: n }, (_, k) => f(k / (n - 1)));
  const NE = 160;
  const southE = edge(NE, t => [(-0.5 + t) * W, D / 2]), eastE = edge(NE, t => [W / 2, (0.5 - t) * D]);
  const northE = edge(NE, t => [(0.5 - t) * W, -D / 2]), westE = edge(NE, t => [-W / 2, (-0.5 + t) * D]);
  for (const e of [southE, eastE, northE, westE]) wallGroup.add(wall(e));
  { const ring = [...southE, ...eastE.slice(1), ...northE.slice(1), ...westE.slice(1)].map(([x, z]) => new THREE.Vector3(x, terrainY(x, z) + 0.03, z));
    diorama.add(new THREE.Line(attachToTerrain(new THREE.BufferGeometry().setFromPoints(ring)), new THREE.LineBasicMaterial({ color: 0xdbe4f0, transparent: true, opacity: 0.35 }))); }
  // survey rectangle (the margin around it is context only)
  { const y = (x, z) => terrainY(x, z) + 0.06, pts = [];
    for (const [ax, az, bx, bz] of [[sx0, sz1, sx1, sz1], [sx1, sz1, sx1, sz0], [sx1, sz0, sx0, sz0], [sx0, sz0, sx0, sz1]])
      for (let k = 0; k <= 40; k++) { const x = lerp(ax, bx, k / 40), z = lerp(az, bz, k / 40); pts.push(new THREE.Vector3(x, y(x, z), z)); }
    const l = new THREE.Line(attachToTerrain(new THREE.BufferGeometry().setFromPoints(pts)), new THREE.LineDashedMaterial({ color: 0xe2e8f0, dashSize: span * 0.012, gapSize: span * 0.008, transparent: true, opacity: 0.5 }));
    l.computeLineDistances(); diorama.add(l); }

  const plinth = new THREE.Mesh(new RoundedBoxGeometry(W + 2 * M, P, D + 2 * M, 3, Math.min(P * 0.18, M * 0.18)),
    new THREE.MeshStandardMaterial({ color: 0x1c212b, roughness: 0.78, metalness: 0.08, envMapIntensity: 0.35 }));
  plinth.name = "plinth";
  plinth.position.y = plinthTop - P / 2; plinth.castShadow = true; plinth.receiveShadow = true; world.add(plinth);
  {
    const floor = new THREE.Mesh(new THREE.CircleGeometry(span * 9, 96), new THREE.MeshStandardMaterial({ map: floorTexture(), roughness: 0.9, metalness: 0, envMapIntensity: 0.15 }));
    floor.rotation.x = -Math.PI / 2; floor.position.y = floorY; floor.receiveShadow = true; world.add(floor);
    const cs = new THREE.Mesh(new THREE.PlaneGeometry((W + 2 * M) * 1.35, (D + 2 * M) * 1.35), new THREE.MeshBasicMaterial({ map: contactShadowTexture(), transparent: true, depthWrite: false, color: 0x000000 }));
    cs.rotation.x = -Math.PI / 2; cs.position.y = floorY + 0.02; cs.renderOrder = 1; world.add(cs);
  }

  // ---------------------------------------------------------------- measurement points (story chapter 1, toggle)
  const pts = scene.points || [];
  const pointGeo = new THREE.BufferGeometry();
  pointGeo.setAttribute("position", new THREE.Float32BufferAttribute(pts.flat(), 3));
  attachToTerrain(pointGeo);
  const pointMat = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, toneMapped: false,
    uniforms: { uSweep: { value: 1e9 }, uBand: { value: span * 0.06 }, uSize: { value: 2.6 }, uAlpha: { value: 1 } },
    vertexShader: /* glsl */`
      uniform float uSweep; uniform float uBand; uniform float uSize; varying float vA; varying float vF;
      void main() {
        float d = uSweep - position.x;           // the scan moves from west to east
        vA = step(0.0, d); vF = vA * (1.0 - smoothstep(0.0, uBand, d));
        vec3 p = position + vec3(0.0, vF * uBand * 0.25, 0.0);
        gl_PointSize = uSize * (1.0 + 1.6 * vF);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
      }`,
    fragmentShader: /* glsl */`
      uniform float uAlpha; varying float vA; varying float vF;
      void main() {
        vec2 c = gl_PointCoord - 0.5; if (dot(c, c) > 0.25) discard;
        if (vA < 0.5) discard;
        vec3 col = mix(vec3(0.92, 0.95, 1.0), vec3(1.0, 0.82, 0.4), vF);
        gl_FragColor = vec4(col, uAlpha * (0.7 + 0.3 * vF));
      }`,
  });
  const points = new THREE.Points(pointGeo, pointMat); points.name = "measurements"; points.renderOrder = 7; points.visible = false; diorama.add(points);

  // ---------------------------------------------------------------- glass surface
  const G = doseQ, SUB = G.nr * G.nc > 20000 ? 1 : 2;
  const nxv = (G.nc - 1) * SUB + 1, nzv = (G.nr - 1) * SUB + 1, nV = nxv * nzv;
  const domeGeo = new THREE.BufferGeometry();
  const vx = new Float32Array(nV), vz = new Float32Array(nV), vy0 = new Float32Array(nV); // vy0: base of the dome
  {
    const idx = [], edgeA = new Float32Array(nV);
    for (let b = 0; b < nzv; b++) for (let a = 0; a < nxv; a++) {
      const k = b * nxv + a, [x, z] = cellXZ(G, b / SUB, a / SUB);
      vx[k] = x; vz[k] = z; vy0[k] = terrainY(x, z) + LIFT;
      if (a < nxv - 1 && b < nzv - 1) idx.push(k, k + nxv, k + 1, k + 1, k + nxv, k + nxv + 1);
      edgeA[k] = Math.min(Math.min(a, nxv - 1 - a) / SUB * G.dx, Math.min(b, nzv - 1 - b) / SUB * G.dy) + 0.5 * Math.min(G.dx, G.dy);
    }
    domeGeo.setIndex(idx);
    domeGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(nV * 3), 3));
    domeGeo.setAttribute("aValue", new THREE.BufferAttribute(new Float32Array(nV), 1));
    domeGeo.setAttribute("aEdge", new THREE.BufferAttribute(edgeA, 1));
    for (const q of quantities) {
      q.vVal = new Float32Array(nV); q.vH = new Float32Array(nV);
      for (let k = 0; k < nV; k++) {
        const v = sampleQ(q, q.smooth, vx[k], vz[k]);
        q.vVal[k] = isFinite(v) ? v : -1e9; q.vH[k] = q.show3d && isFinite(v) ? heightOf(q, v) : 0;
      }
    }
  }
  const MAXB = 16, MAXL = 8;
  const domeMat = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.DoubleSide, toneMapped: false,
    uniforms: {
      uLow: { value: new Array(MAXB).fill(0) }, uCol: { value: Array.from({ length: MAXB }, () => new THREE.Color()) }, uN: { value: 1 },
      uLev: { value: new Array(MAXL).fill(1) }, uNL: { value: 0 }, uLogV0: { value: 0 }, uOpacity: { value: 0.8 },
      uLight: { value: key.position.clone().normalize() }, uGrow: { value: 1 }, uFaintBelow: { value: -1e30 }, uFaint: { value: FAINT },
    },
    vertexShader: /* glsl */`
      attribute float aValue; attribute float aEdge;
      varying float vValue; varying float vEdge; varying vec3 vN; varying vec3 vW;
      void main() {
        vValue = aValue; vEdge = aEdge; vN = normalize(mat3(modelMatrix) * normal);
        vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz;
        gl_Position = projectionMatrix * viewMatrix * w;
      }`,
    fragmentShader: /* glsl */`
      uniform float uLow[${MAXB}]; uniform vec3 uCol[${MAXB}]; uniform int uN;
      uniform float uLev[${MAXL}]; uniform int uNL; uniform float uLogV0; uniform float uOpacity; uniform vec3 uLight; uniform float uGrow;
      uniform float uFaintBelow; uniform float uFaint;
      varying float vValue; varying float vEdge; varying vec3 vN; varying vec3 vW;
      vec3 binColor(float v) {
        vec3 c = uCol[0];
        for (int i = 1; i < ${MAXB}; i++) { if (i >= uN) break; if (v >= uLow[i]) c = uCol[i]; }
        return c;
      }
      void main() {
        if (vValue < -1e8) discard;
        float lv = log(max(vValue, 1e-9)) / 2.302585;
        float fade = smoothstep(uLogV0 + 0.02, uLogV0 + 0.16, lv) * uGrow * (0.25 + 0.75 * smoothstep(0.0, 4.0, vEdge));
        if (fade < 0.003) discard;
        vec3 N = normalize(vN); vec3 V = normalize(cameraPosition - vW);
        if (!gl_FrontFacing) N = -N;
        vec3 L = normalize(uLight);
        float diff = 0.76 + 0.28 * max(dot(N, L), 0.0);
        float fres = pow(1.0 - clamp(abs(dot(N, V)), 0.0, 1.0), 2.6);
        float spec = pow(max(dot(N, normalize(L + V)), 0.0), 40.0) * 0.12;
        vec3 base = binColor(vValue);
        float line = 0.0; float w = max(fwidth(lv), 1e-4) * 1.0;
        for (int i = 0; i < ${MAXL}; i++) { if (i >= uNL) break; float d = abs(lv - log(uLev[i]) / 2.302585); line = max(line, 1.0 - smoothstep(0.0, w, d)); }
        vec3 col = base * diff + base * fres * 0.14 + vec3(spec);
        col = mix(col, vec3(1.0), line * 0.42);
        float a = uOpacity * mix(0.76, 0.94, fres);
        a = max(a, line * 0.85);
        if (vValue < uFaintBelow) a *= uFaint;
        gl_FragColor = vec4(col, clamp(a, 0.0, 1.0) * fade);
      }`,
  });
  const dome = new THREE.Mesh(domeGeo, domeMat);
  dome.name = "radiation";
  dome.renderOrder = 10; dome.frustumCulled = false; diorama.add(dome);
  const posAttr = domeGeo.getAttribute("position"), valAttr = domeGeo.getAttribute("aValue");
  let domeKey = "";
  function applyDome(q, g) {
    const keyNow = `${q.id}:${g.toFixed(4)}:${terrainScale}:${surfaceOn}`;
    if (keyNow === domeKey) return;
    domeKey = keyNow;
    const p = posAttr.array;
    for (let k = 0; k < nV; k++) { p[3 * k] = vx[k]; p[3 * k + 1] = vy0[k] + q.vH[k] * g; p[3 * k + 2] = vz[k]; }
    posAttr.needsUpdate = true; domeGeo.computeVertexNormals();
    domeMat.uniforms.uGrow.value = Math.min(1, g * 3);
  }
  function setUniforms(q) {
    const u = domeMat.uniforms;
    q.bins.slice(0, MAXB).forEach((b, i) => { u.uLow.value[i] = b.low == null ? -1e30 : b.low; u.uCol.value[i].copy(srgb(b.rgba)); });
    u.uN.value = Math.min(MAXB, q.bins.length);
    const faintTop = Math.max(...q.bins.filter(b => b.faint).map(b => b.high));
    u.uFaintBelow.value = Number.isFinite(faintTop) ? faintTop : -1e30;
    let lev = [];
    if (q === doseQ) lev = isoLevels;
    else for (let e = Math.ceil(log10(q.v0 * 1.01)); e <= log10(q.max); e++) lev.push(Math.pow(10, e));
    lev = lev.filter(v => v > q.v0 && v < q.max).slice(0, MAXL);
    lev.forEach((v, i) => (u.uLev.value[i] = v)); u.uNL.value = lev.length;
    u.uLogV0.value = log10(q.v0);
    valAttr.array.set(q.vVal); valAttr.needsUpdate = true;
    domeKey = "";
  }

  // ---------------------------------------------------------------- isoline tubes (pipeline contours)
  const isoGroup = new THREE.Group(); isoGroup.name = "isolines"; diorama.add(isoGroup);
  const isoLabels = [], isoLevelsDrawn = [];
  isoContours.forEach((c, li) => {
    if (!c.reached || !c.rings?.length) return;
    const col = srgb(c.color), r = Math.max(0.11, span * 0.0014);
    const mat = new THREE.MeshBasicMaterial({ color: col, toneMapped: false, transparent: true });
    const entry = { level: c.level, tubes: [], label: null, mat };
    let longest = null;
    for (const ring of c.rings) {
      if (ring.length < 4) continue;
      const pts3 = ring.map(([x, , z]) => new THREE.Vector3(x, terrainY(x, z) + 0.2, z));
      if (pts3[0].distanceTo(pts3[pts3.length - 1]) < 1e-6) pts3.pop();
      if (pts3.length < 3) continue;
      const curve = new THREE.CatmullRomCurve3(pts3, true, "centripetal");
      const seg = Math.min(1200, pts3.length * 3);
      const tube = new THREE.Mesh(attachToTerrain(new THREE.TubeGeometry(curve, seg, r, 6, true)), mat);
      tube.renderOrder = 3; isoGroup.add(tube);
      entry.tubes.push({ mesh: tube, count: tube.geometry.index.count, unit: 6 * 6 });
      if (!longest || pts3.length > longest.length) longest = pts3;
    }
    if (longest) {
      const cx = longest.reduce((s, p) => s + p.x, 0) / longest.length, cz = longest.reduce((s, p) => s + p.z, 0) / longest.length;
      const ang = Math.PI / 2 - li * 0.95, dir = new THREE.Vector2(Math.cos(ang), Math.sin(ang));
      let best = longest[0], bd = -Infinity;
      for (const p of longest) { const d = (p.x - cx) * dir.x + (p.z - cz) * dir.y; if (d > bd) { bd = d; best = p; } }
      const el = document.createElement("div"); el.className = "lbl-iso";
      el.style.borderColor = cssRGBA(c.color, 0.85);
      el.innerHTML = `<i style="background:${cssRGB(c.color)}"></i>${fmt(c.level)} ${esc(doseQ.unit)}`;
      const o = new CSS2DObject(el); o.position.copy(best).add(new THREE.Vector3(0, 0.6, 0)); o.center.set(0.5, 1.15);
      isoGroup.add(o); isoLabels.push(o); entry.label = o;
    }
    isoLevelsDrawn.push(entry);
  });
  let isoDrawKey = "";
  function drawIso(fractions) { // fraction of every reached level drawn (story chapter 3), 1 = complete
    const keyNow = fractions.map(f => f.toFixed(3)).join(",");
    const changed = keyNow !== isoDrawKey; isoDrawKey = keyNow;
    isoLevelsDrawn.forEach((e, i) => {
      const f = clamp01(fractions[i] ?? 1);
      if (changed) for (const t of e.tubes) { t.mesh.visible = f > 0; t.mesh.geometry.setDrawRange(0, f >= 1 ? Infinity : Math.floor(t.count * f / t.unit) * t.unit); }
      if (e.label) { const on = f >= 0.98; e.label.visible = on; e.label.element.style.display = on ? "" : "none"; e.label.userData.hidden = !on; }
    });
  }

  // ---------------------------------------------------------------- value axis (omitted; scale is shown in the legend)
  const axisGroup = new THREE.Group(); diorama.add(axisGroup);
  let axisTitle = null;
  function buildAxis() {
    clearGroup(axisGroup); axisTitle = null;
  }

  // ---------------------------------------------------------------- peak markers with de-collided labels
  const peakGroup = new THREE.Group(); diorama.add(peakGroup);
  const peakLabels = [];
  const peakApex = (q, p, g = 1) => terrainY(p.x, p.z) + LIFT + heightOf(q, sampleQ(q, q.smooth, p.x, p.z) || 0) * g;
  function buildPeaks(q) {
    clearGroup(peakGroup); peakLabels.length = 0;
    const pinMat = new THREE.MeshBasicMaterial({ color: 0xdce4f0, transparent: true, opacity: 0.65, toneMapped: false });
    q.peaks.forEach((p, n) => {
      const rgba = binOf(q, p.value).rgba, c = srgb(rgba), base = terrainY(p.x, p.z) + LIFT, top = peakApex(q, p);
      const stemH = Math.max(0.1, top - base);
      const pin = new THREE.Mesh(new THREE.CylinderGeometry(span * 0.0009, span * 0.0009, 1, 8), pinMat);
      pin.scale.set(1, stemH, 1); pin.position.set(p.x, base + stemH / 2, p.z); pin.renderOrder = 11;
      pin.userData.peakPin = { p, base }; peakGroup.add(pin);
      const dot = new THREE.Mesh(new THREE.SphereGeometry(span * 0.0042, 14, 14), new THREE.MeshBasicMaterial({ color: c, toneMapped: false }));
      dot.position.set(p.x, top, p.z); dot.renderOrder = 12; dot.userData.peakDot = p; peakGroup.add(dot);
      const ring = new THREE.Mesh(new THREE.RingGeometry(span * 0.006, span * 0.009, 28), new THREE.MeshBasicMaterial({ color: c, side: THREE.DoubleSide, transparent: true, opacity: 0.75, depthWrite: false, toneMapped: false }));
      ring.rotation.x = -Math.PI / 2; ring.position.set(p.x, base + 0.08, p.z); ring.renderOrder = 5; peakGroup.add(ring);
      const el = document.createElement("div"); el.className = "lbl-peak";
      const nucl = !q.isNuclide && p.nuclides?.length ? `<div class="n">${p.nuclides.map(x => esc(x.name)).join(" + ")}</div>` : "";
      el.style.zIndex = String(50 - n);
      el.innerHTML = `<div class="lead"></div><div class="dot"></div><div class="box"><div class="v"><span class="ix" style="background:${cssRGB(rgba)};color:${inkOn(rgba)}">${p.rank ?? n + 1}</span>${fmt(p.value)}<small>${esc(q.unit)}</small></div>${nucl}</div>`;
      const o = new CSS2DObject(el); o.position.set(p.x, top, p.z); peakGroup.add(o);
      peakLabels.push({ o, el, lead: el.children[0], box: el.children[2], p, q });
      p.top = top; p.rgba = rgba;
    });
    setVis(peakGroup, peakGroup.visible);
  }
  // Candidate box positions relative to the apex (box bottom centre), tried in order; the first free one wins.
  const CANDIDATES = [[0, -34], [0, -62], [74, -46], [-74, -46], [0, -92], [120, -60], [-120, -60], [150, -8], [-150, -8],
    [0, -124], [170, -104], [-170, -104], [0, 64], [130, 54], [-130, 54], [0, -160]];
  const _v = new THREE.Vector3();
  function screenOf(obj) { _v.copy(obj.position); obj.parent.localToWorld(_v); _v.project(camera); return [(_v.x * 0.5 + 0.5) * window.innerWidth, (-_v.y * 0.5 + 0.5) * window.innerHeight, _v.z]; }
  const overlaps = (a, b) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];
  function panelRects() {
    const out = [];
    for (const el of document.querySelectorAll("#ui .card, #layers, #legend, #togglebar, #modes, #caption, #rail, #storyside, #badge")) {
      if (!el.offsetParent && getComputedStyle(el).position !== "fixed") continue;
      const r = el.getBoundingClientRect(); if (r.width && r.height && getComputedStyle(el).display !== "none") out.push([r.left - 6, r.top - 6, r.right + 6, r.bottom + 6]);
    }
    return out;
  }
  function declutter() {
    const w = window.innerWidth, h = window.innerHeight;
    const panels = panelRects(), placed = [];
    if (axisTitle && axisGroup.visible) { const r = axisTitle.getBoundingClientRect(); if (r.width) placed.push([r.left, r.top, r.right, r.bottom]); }
    const live = peakGroup.visible ? peakLabels : [];
    const anchors = live.map(L => screenOf(L.o));
    live.forEach((L, n) => {
      const [x, y] = anchors[n], bw = L.box.offsetWidth || 120, bh = L.box.offsetHeight || 40;
      const others = anchors.filter((_, m) => m !== n).map(([ax2, ay2]) => [ax2 - 9, ay2 - 9, ax2 + 9, ay2 + 9]);
      let choice = null, fallback = null;
      for (const [dx, dy] of CANDIDATES) {
        const top = dy < 0 ? y + dy - bh : y + dy;
        const r = [x + dx - bw / 2 - 4, top - 4, x + dx + bw / 2 + 4, top + bh + 4];
        const inside = r[0] > 4 && r[2] < w - 4 && r[1] > 4 && r[3] < h - 4;
        const free = !placed.some(q => overlaps(r, q)) && !others.some(q => overlaps(r, q));
        if (inside && free && !panels.some(q => overlaps(r, q))) { choice = [dx, dy, r, top]; break; }
        if (inside && free && !fallback) fallback = [dx, dy, r, top];
      }
      choice = choice || fallback || [0, -34, [x - bw / 2, y - 34 - bh, x + bw / 2, y - 34], y - 34 - bh];
      const [dx, dy, r, top] = choice;
      placed.push(r);
      const key2 = `${dx},${dy},${bw},${bh}`;
      if (L.key !== key2) {
        L.key = key2;
        L.box.style.left = `${dx - bw / 2}px`; L.box.style.top = `${top - y}px`;
        const ey = dy < 0 ? dy : dy; // leader ends at the box edge closest to the apex
        const len = Math.hypot(dx, ey), ang = Math.atan2(ey, dx);
        L.lead.style.width = `${Math.max(0, len)}px`; L.lead.style.transform = `rotate(${ang}rad)`;
      }
    });
    if (!isoGroup.visible) return;
    // isoline labels yield to peak apexes and to the labels placed above
    for (const [ax2, ay2] of anchors) placed.push([ax2 - 10, ay2 - 10, ax2 + 10, ay2 + 10]);
    for (const o of isoLabels) {
      if (o.userData.hidden) continue;
      const r = o.element.getBoundingClientRect(); if (!r.width) continue;
      const box = [r.left, r.top, r.right, r.bottom];
      const hit = placed.some(q => overlaps(box, q)) || panels.some(q => overlaps(box, q));
      o.element.style.opacity = hit ? "0" : "1";
      if (!hit) placed.push(box);
    }
  }

  // ---------------------------------------------------------------- "not detected" plate (Explore)
  const ndGroup = new THREE.Group(); diorama.add(ndGroup);
  const hatch = hatchTexture();
  const verdictWhy = q => {
    const v = q.verdict || {};
    if (q.present) return "no signal above the lowest map level";
    const score = v.score != null ? `detection score ${fmt(v.score)}${v.threshold_z != null && v.method === "auto" ? ` < threshold ${fmt(v.threshold_z)}` : ""}` : "";
    return [score, v.method === "config" ? "set as absent in the configuration" : "", "map shows noise only"].filter(Boolean).join(" · ");
  };
  function buildND(q) {
    clearGroup(ndGroup);
    if (q.show3d) return;
    hatch.repeat.set(sW / 6, sD / 6);
    const plate = new THREE.Mesh(new THREE.PlaneGeometry(sW, sD), new THREE.MeshBasicMaterial({ map: hatch, transparent: true, opacity: 0.7, depthWrite: false, toneMapped: false }));
    plate.rotation.x = -Math.PI / 2; plate.position.set(sCx, hMax + LIFT + 0.1, sCz); plate.renderOrder = 6; ndGroup.add(plate);
    const frame = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.PlaneGeometry(sW, sD)), new THREE.LineDashedMaterial({ color: 0xe5e7eb, dashSize: 2, gapSize: 1.4, toneMapped: false }));
    frame.rotation.x = -Math.PI / 2; frame.position.copy(plate.position); frame.computeLineDistances(); ndGroup.add(frame);
    const el = document.createElement("div"); el.className = "lbl-nd";
    el.innerHTML = `<div class="big">${esc(q.name)} · ${q.present ? "NO SIGNAL" : "NOT DETECTED"}</div><div class="sm">${esc(verdictWhy(q))}</div>`;
    const o = new CSS2DObject(el); o.position.set(sCx, hMax + span * 0.06, sCz); ndGroup.add(o);
  }

  // ---------------------------------------------------------------- UI
  const ui = { mode: null, q: doseQ, ortho: true, trees: !!treeGroup, glass: false, iso: true, drape: true, peaks: true, points: false, spin: false };
  let userHold = false, idleTimer = 0;
  function userActed() {
    userHold = true; controls.autoRotate = false; clearTimeout(idleTimer);
    idleTimer = setTimeout(() => { userHold = false; }, 12000);
  }
  const verdictChip = q => !q.isNuclide ? `<span class="chip meas">MEASURED</span>` : q.present ? `<span class="chip yes">DETECTED</span>` : `<span class="chip no">NOT DETECTED</span>`;
  let expandedId = doseQ.peaks.length ? doseQ.id : null;
  function renderList() {
    const box = $("quantities"); box.replaceChildren();
    $("qhead").textContent = "Map layers";
    const items = quantities;
    for (const q of items) {
      const wrap = document.createElement("div"); wrap.className = "layer"; wrap.dataset.layer = q.id;
      const b = document.createElement("button"); b.className = "q" + (q.present ? "" : " nd");
      const sw = accentOf(q);
      const sub = q.isNuclide && !q.present ? "Below detection limit" : `Peak ${fmt(q.max)} ${q.unit}`;
      b.innerHTML = `<span class="dot" style="background:${q.present ? cssRGB(sw) : "transparent"};${q.present ? "" : "border:1px dashed #6b7280"}"></span>
        <span class="nm">${esc(q.name)}<span class="sub">${esc(sub)}</span></span>${verdictChip(q)}<span class="chev${q.peaks.length ? "" : " none"}" aria-hidden="true">›</span>`;
      b.onclick = () => {
        userActed();
        if ((pendingQ || ui.q) === q) {
          if (q.peaks.length) { expandedId = expandedId === q.id ? null : q.id; markList(); }
          return;
        }
        expandedId = q.peaks.length ? q.id : null;
        select(q);
      };
      b.dataset.id = q.id; wrap.appendChild(b);
      if (q.peaks.length) {
        const listEl = document.createElement("div"); listEl.className = "pk-list";
        const timed = !q.isNuclide && limitRef && doseQ.unit === "µSv/h";
        listEl.innerHTML = `<div class="pk-head"><span>Hotspots</span>${timed ? `<span>to ${esc(limitLabel)}</span>` : ""}</div>` + q.peaks.map((p, n) => {
          const subPk = !q.isNuclide && p.nuclides?.length ? `${p.nuclides.map(x => `${esc(x.name)} ${fmt(x.excess_cps, 2)}`).join(" · ")} cps` : `E ${p.easting.toFixed(0)} · N ${p.northing.toFixed(0)}`;
          const rgba = binOf(q, p.value).rgba;
          return `<button class="pk" data-n="${n}"><span class="ix" style="background:${cssRGB(rgba)};color:${inkOn(rgba)}">${p.rank ?? n + 1}</span><span><span class="v">${fmt(p.value)} <small>${esc(q.unit)}</small></span><span class="s">${subPk}</span></span>${timed ? `<span class="t">${esc(duration(toLimitH(p.value)))}</span>` : ""}</button>`;
        }).join("") + `<div class="pk-note">Click a hotspot to focus</div>`;
        for (const pkBtn of listEl.querySelectorAll(".pk")) pkBtn.onclick = () => { userActed(); flyToPeak(q.peaks[+pkBtn.dataset.n], q); };
        wrap.appendChild(listEl);
      }
      box.appendChild(wrap);
    }
    markList();
  }
  function markList() {
    const activeId = (pendingQ || ui.q).id;
    for (const wrap of $("quantities").children) {
      const id = wrap.dataset.layer;
      const b = wrap.querySelector(".q");
      const hasPeaks = !!wrap.querySelector(".pk-list");
      const on = activeId === id;
      const open = on && hasPeaks && expandedId === id;
      wrap.classList.toggle("on", on);
      wrap.classList.toggle("open", open);
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", String(on));
      if (hasPeaks) b.setAttribute("aria-expanded", String(open));
    }
  }
  const toggleDefs = [["glass", "Radiation height"], ["iso", "Isolines"], ["drape", "Ground map"], ["peaks", "Peaks"], ["points", "Points"], ...(treeGroup ? [["trees", "Trees"]] : []), ["ortho", "Orthophoto"], ["spin", "Turntable"]];
  for (const [k, label] of toggleDefs) {
    const b = document.createElement("button"); b.className = "tg"; b.textContent = label; b.dataset.k = k;
    b.onclick = () => { ui[k] = !ui[k]; if (k === "spin") userHold = false; renderPanels(); };
    $("toggles").appendChild(b);
  }
  const step = survey.step_m || [doseQ.dx, doseQ.dy];
  const doseMedian = median(doseQ.raw);
  const limitRef = (scene.thresholds || []).find(t => t.kind === "public_annual_limit" && t.unit === "uSv" && t.value > 0);
  const limitLabel = limitRef ? `${fmt(limitRef.value / 1000)} mSv` : "";
  const toLimitH = v => (limitRef && doseQ.unit === "µSv/h" && v > 0 ? limitRef.value / v : null);
  const duration = h => h == null ? "–" : h < 1 ? `${Math.max(1, Math.round(h * 60))} min` : h < 48 ? `${fmt(h, 2)} h` : `${fmt(h / 24, 2)} days`;
  const siteName = typeof survey.location_name === "string" && survey.location_name.trim() ? survey.location_name.trim() : "";
  const measured = survey.measured_nodes ?? doseQ.raw.filter(Number.isFinite).length;
  const relief = scene.terrain?.height_range_m;
  $("h1").textContent = siteName || "Radiation landscape";
  const coordsEl = $("coords");
  const centreLonLat = survey.centre_lonlat;
  if (Array.isArray(centreLonLat) && centreLonLat.length === 2 && centreLonLat.every(Number.isFinite)) {
    const [lon, lat] = centreLonLat;
    coordsEl.textContent = `${Math.abs(lat).toFixed(5)}° ${lat >= 0 ? "N" : "S"}, ${Math.abs(lon).toFixed(5)}° ${lon >= 0 ? "E" : "W"}`;
    coordsEl.classList.remove("hidden");
  }
  $("credit").textContent = scene.attribution || "";
  $("meta").textContent = `${fmt(sW, 4)} × ${fmt(sD, 4)} m · ${measured.toLocaleString("en-US")} points · ${fmt(step[0])} m grid`;
  $("statv").textContent = fmt(doseQ.max);
  $("statl").innerHTML = `${esc(doseQ.unit)}<br>highest measured ${esc(doseQ.name.toLowerCase())}`;
  {
    const rows = [];
    if (doseMedian > 0 && doseQ.max > doseMedian) rows.push([`${fmt(doseQ.max / doseMedian, 2)}×`, `the survey median of ${fmt(doseMedian)} ${doseQ.unit}`]);
    const h = toLimitH(doseQ.max);
    if (h != null) rows.push([duration(h), `at the peak reaches ${limitLabel}, the annual limit for the public`]);
    $("ctx").innerHTML = rows.map(([v, t]) => `<div><b>${esc(v)}</b><span>${esc(t)}</span></div>`).join("");
    $("ctx").classList.toggle("hidden", !rows.length);
  }
  const maxLevel = scene.terrain?.flat ? 0 : surf ? 2 : 1;
  const levelNow = () => (terrainScale === 0 ? 0 : surfaceOn ? 2 : 1);
  // Level 0 = flat, 1 = bare-earth terrain, 2 = surface model (buildings, structures). Everything anchored to the
  // ground (walls, ground map, isolines, points, hotspots, radiation surface) follows the shown surface.
  function setTerrainScale(value) {
    const level = scene.terrain?.flat ? 0 : Number(value);
    if (![0, 1, 2].includes(level) || level > maxLevel) return;
    terrainScale = level > 0 ? 1 : 0; surfaceOn = level === 2;
    hMax = (surfaceOn ? surfaceMax : terrainMax) * terrainScale;
    wallGroup.visible = hMax > 0.01;
    terrain.visible = !surfaceOn;
    if (surfaceMesh) surfaceMesh.visible = surfaceOn;
    for (const { geometry, base, fixedBottom } of terrainGeometries) {
      const pos = geometry.getAttribute("position");
      for (let i = 0; i < pos.count; i++) {
        if (fixedBottom && i % 2 === 1) continue;
        const x = base[3 * i], z = base[3 * i + 2];
        pos.setY(i, base[3 * i + 1] - groundHeight(x, z) + terrainY(x, z)); // base positions sit on the DEM
      }
      pos.needsUpdate = true;
      geometry.computeVertexNormals(); geometry.computeBoundingSphere();
    }
    for (let k = 0; k < nV; k++) vy0[k] = terrainY(vx[k], vz[k]) + LIFT;
    for (const o of isoLabels) o.position.y = terrainY(o.position.x, o.position.z) + 0.8;
    updateTrees();
    domeKey = "";
    buildAxis(ui.q); buildPeaks(ui.q); buildND(ui.q);
    renderPanels();
  }
  {
    const box = $("terrain-controls").querySelector(".seg");
    if (surf) box.insertAdjacentHTML("beforeend", `<button class="sg" data-scale="2" aria-pressed="false" title="Terrain with buildings and trees in 3D">3D</button>`);
    for (const b of box.querySelectorAll("button")) {
      b.disabled = Number(b.dataset.scale) > maxLevel;
      b.onclick = () => { userActed(); setTerrainScale(b.dataset.scale); };
    }
  }

  function legendHTML(q, extraNote) {
    const v = q.verdict;
    let verdict = "";
    if (q.isNuclide) {
      const score = v?.score != null ? ` · score ${fmt(v.score)}${v.threshold_z != null ? ` (threshold ${fmt(v.threshold_z)}, ${esc(v.method)})` : ""}` : "";
      verdict = q.present ? `<div class="verdict yes"><b>DETECTED</b>${score}${v?.lines_keV?.length ? `<br>lines ${v.lines_keV.map(fmt).join(", ")} keV` : ""}</div>`
        : `<div class="verdict no"><b>NOT DETECTED</b>${score}<br>The map shows statistical noise only.</div>`;
    }
    const binLabel = b => b.low == null ? `< ${fmt(b.high)}` : b.high == null ? `≥ ${fmt(b.low)}` : `${fmt(b.low)}–${fmt(b.high)}`;
    const bins = q.bins.slice().reverse().map(b => {
      const reached = b.low == null || q.max >= b.low, hidden = b.rgba[3] === 0;
      return `<div class="bin${reached && !hidden ? "" : " off"}${b.faint ? " faint" : ""}"><i style="background:${hidden ? "repeating-linear-gradient(45deg,#3a3f48 0 3px,transparent 3px 6px)" : cssRGBA(b.rgba, 1)}"></i><span>${binLabel(b)}</span></div>`;
    }).join("");
    const unitLabel = q.isNuclide ? `net ${q.unit}` : q.unit;
    const note = extraNote ? `<div class="enc">${extraNote}</div>` : "";
    return `<div class="lg-head"><h3>${esc(q.name)}</h3><span class="lg-unit">${esc(unitLabel)}</span></div>${verdict}<div class="bins${q.bins.length > 7 ? " two" : ""}">${bins}</div>${note}`;
  }

  function renderPanels() {
    const q = ui.q;
    markList();
    for (const b of $("toggles").children) {
      b.classList.toggle("on", !!ui[b.dataset.k]); b.setAttribute("aria-pressed", String(!!ui[b.dataset.k]));
    }
    for (const b of $("terrain-controls").querySelectorAll("button")) {
      const on = Number(b.dataset.scale) === levelNow();
      b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on));
    }
    const terrainMsg = scene.terrain?.flat ? "No elevation model available. Regenerate with a DEM to enable terrain." : "";
    $("terrain-note").textContent = terrainMsg;
    $("terrain-note").classList.toggle("hidden", !terrainMsg);
    for (const m of [terrainMat, surfaceMesh?.material].filter(Boolean)) {
      m.map = ui.ortho ? orthoTex : null; m.color.set(ui.ortho && orthoTex ? 0xffffff : 0x6c7564); m.needsUpdate = true;
    }
    if (treeGroup) treeGroup.visible = !!ui.trees;
    const enc = q.show3d
      ? ""
      : `No 3D surface: ${q.present ? "values stay below the lowest map level." : "the nuclide was not detected."}`;
    $("legend").innerHTML = legendHTML(q, enc);
  }

  // ---------------------------------------------------------------- camera
  const peakC = doseQ.peaks.length ? doseQ.peaks.reduce((a, p) => a.add(new THREE.Vector3(p.x, 0, p.z)), new THREE.Vector3()).divideScalar(doseQ.peaks.length) : new THREE.Vector3(sCx, 0, sCz);
  const centre = new THREE.Vector3(lerp(sCx, peakC.x, 0.5), 0, lerp(sCz, peakC.z, 0.5));
  const presets = {
    hero: { az: 0.42, el: 0.62, r: 1.5, t: centre },
    top: { az: 0.0, el: 1.3, r: 2.0, t: new THREE.Vector3(0, 0, 0) },
    low: { az: -0.7, el: 0.26, r: 1.45, t: new THREE.Vector3(0, TARGET_H * 0.25, 0) },
    close: { az: -0.7, el: 0.33, r: 0.85, t: new THREE.Vector3(peakC.x, TARGET_H * 0.3, peakC.z) },
  };
  // narrower than 16:10 (iPad, portrait): step back so the side panels do not cover the model
  const fitK = () => clamp(1.6 / (window.innerWidth / Math.max(1, window.innerHeight)), 1, 2.2);
  const camFrom = ({ az, el, r: r0, t }, r = r0 * fitK()) => ({ pos: new THREE.Vector3(t.x + r * span * Math.cos(el) * Math.sin(az), t.y + r * span * Math.sin(el), t.z + r * span * Math.cos(el) * Math.cos(az)), target: t.clone() });
  let fly = null;
  function flyTo(c, dur = 1.6) { if (STILL || REDUCED) { camera.position.copy(c.pos); controls.target.copy(c.target); return; } fly = { from: { pos: camera.position.clone(), target: controls.target.clone() }, to: c, t: 0, dur }; }
  function flyToPeak(p, q) {
    const t = new THREE.Vector3(p.x, peakApex(q, p) * 0.55, p.z);
    const dir = camera.position.clone().sub(controls.target).setY(0).normalize();
    const dist = Math.max(sW, sD) * 0.8;
    flyTo({ pos: t.clone().add(dir.multiplyScalar(dist)).add(new THREE.Vector3(0, span * 0.32, 0)), target: t });
  }
  let viewShiftY = 0;
  function resize() {
    const w = window.innerWidth, h = window.innerHeight;
    renderer.setSize(w, h); labelRenderer.setSize(w, h);
    camera.aspect = w / h;
    camera.setViewOffset(w, h, 0, viewShiftY * h, w, h);
    camera.updateProjectionMatrix();
  }
  window.addEventListener("resize", resize);

  // ---------------------------------------------------------------- explore: layer morph
  let grow = 0, growTarget = 1, pendingQ = null;
  function select(q) {
    if (ui.q === q && !pendingQ) return;
    expandedId = q.peaks.length ? q.id : null;
    if (STILL || REDUCED) { commit(q); return; }
    pendingQ = q; growTarget = 0; markList();
  }
  function commit(q) {
    ui.q = q; pendingQ = null;
    setUniforms(q); buildAxis(q); buildPeaks(q); buildND(q);
    overlayMat.map = q.tex; overlayMat.needsUpdate = true;
    growTarget = 1;
    renderPanels();
  }

  // ---------------------------------------------------------------- story
  const detected = nuclideQs.filter(q => q.present), absent = nuclideQs.filter(q => !q.present);
  const reachedC = isoContours.filter(c => c.reached && c.rings?.length), unreachedC = isoContours.filter(c => !c.reached || !c.rings?.length);
  const background = (scene.thresholds || []).find(t => t.kind === "background");
  const peaks = doseQ.peaks;
  const attributionText = () => {
    if (!peaks.length) return "";
    const groups = new Map();
    for (const p of peaks) { const k = p.nuclides?.length ? p.nuclides.map(n => n.name).join(" + ") : "no detected nuclide"; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(p.rank); }
    return [...groups].map(([k, ranks]) => `hotspot${ranks.length > 1 ? "s" : ""} ${list(ranks.map(String))}: ${k}`).join("; ");
  };
  const unitD = doseQ.unit;
  function overviewBody() {
    const h = peaks.length ? toLimitH(peaks[0].value) : null;
    if (h == null) return "All layers aligned on true-scale terrain. Switch to Explore to inspect individual maps.";
    const rest = peaks.slice(1).map(p => duration(toLimitH(p.value)));
    return `Standing at hotspot 1 for ${duration(h)} gives ${limitLabel}, the annual dose limit for the public${rest.length ? `; at ${rest.length > 1 ? "hotspots" : "hotspot"} ${list(peaks.slice(1).map(p => String(p.rank)))} it takes ${list(rest)}` : ""}.`;
  }
  const chapters = [
    { short: "Site", dur: 9, kicker: "01 / 05 · Site",
      title: `${survey.shape ? `${survey.shape[1]} × ${survey.shape[0]}` : ""} grid · ${fmt(step[0])} m step`,
      body: `${measured.toLocaleString("en-US")} spectra over ${fmt(sW, 3)} × ${fmt(sD, 3)} m.${scene.terrain?.flat ? " Shown on a flat plane." : ` Elevation ${fmt(relief?.[0], 4)}–${fmt(relief?.[1], 4)} m a.s.l.`}`,
      badge: scene.terrain?.flat ? `<b>Site</b> · flat ground and survey grid` : `<b>Site</b> · true-scale terrain (${fmt(relief[1] - relief[0], 2)} m relief)`,
      cam: [{ az: -0.75, el: 0.72, r: 2.15 }, { az: -0.15, el: 0.6, r: 1.85 }], ty: 0 },
    { short: "Dose", dur: 10, kicker: "02 / 05 · Dose rate",
      title: `Peak ${fmt(doseQ.max)} ${unitD} across ${peaks.length || "no"} hotspot${peaks.length === 1 ? "" : "s"}`,
      body: `${doseMedian > 0 && doseQ.max > doseMedian ? `${fmt(doseQ.max / doseMedian, 2)}× the survey median of ${fmt(doseMedian)} ${unitD}` : `Median ${fmt(doseMedian)} ${unitD}`}${background ? ` (natural background < ${fmt(background.value)} ${unitD})` : ""}.${peaks.length > 1 ? ` Other hotspots: ${peaks.slice(1).map(p => fmt(p.value)).join(", ")} ${unitD}.` : ""}`,
      badge: `<b>Dose rate</b> · surface height on a log scale`,
      cam: [{ az: 0.05, el: 0.52, r: 1.55 }, { az: 0.55, el: 0.42, r: 1.3 }], ty: TARGET_H * 0.25 },
    { short: "Isolines", dur: 10, kicker: "03 / 05 · Isolines",
      title: `${reachedC.length} of ${isoContours.length} dose levels reached`,
      body: `Contours at ${list(reachedC.map(c => fmt(c.level)))} ${unitD} mapped on the ground${unreachedC.length ? `; ${list(unreachedC.map(c => fmt(c.level)))} ${unitD} not reached` : ""}.`,
      badge: `<b>Isolines</b> · dose contours projected on the ground`,
      cam: [{ az: 0.6, el: 0.95, r: 1.35 }, { az: 0.15, el: 1.05, r: 1.25 }], ty: 0 },
    { short: "Nuclides", dur: 12, kicker: "04 / 05 · Nuclides",
      title: detected.length ? `${list(detected.map(q => q.name))} detected` : "No candidate nuclide detected",
      body: `${attributionText() ? `${attributionText()}. ` : ""}${absent.length ? `${list(absent.map(q => q.name))} below detection limit.` : ""}`,
      badge: `<b>Nuclides</b> · detected isotopes per hotspot`,
      cam: [{ az: -0.55, el: 0.7, r: 1.65 }, { az: 0.5, el: 0.7, r: 1.65 }], ty: TARGET_H * 0.25 },
    { short: "Overview", dur: 11, kicker: "05 / 05 · Overview",
      title: peaks.length ? `Top hotspot ${fmt(peaks[0].value)} ${unitD}${peaks[0].nuclides?.length ? ` · ${peaks[0].nuclides.map(n => n.name).join(" + ")}` : ""}` : `Peak dose rate ${fmt(doseQ.max)} ${unitD}`,
      body: overviewBody(),
      badge: `<b>Overview</b> · all survey layers combined`,
      cam: [{ az: 0.3, el: 0.5, r: 1.95 }, { az: 0.8, el: 0.46, r: 1.85 }], ty: 0 },
  ];
  let acc = 0; for (const c of chapters) { c.start = acc; acc += c.dur; }
  const STORY_LEN = acc;
  const story = { t: 0, playing: false };
  function chapterAt(t) {
    t = clamp(t, 0, STORY_LEN - 1e-6);
    let i = chapters.length - 1; while (i > 0 && t < chapters[i].start) i--;
    return { i, f: (t - chapters[i].start) / chapters[i].dur };
  }
  const focusXZ = new THREE.Vector3(peakC.x * 0.5, 0, peakC.z * 0.5);
  function poseOf(i, f) {
    const c = chapters[i], [a, b] = c.cam, k = ease(clamp01(f));
    return { az: lerp(a.az, b.az, k), el: lerp(a.el, b.el, k), r: lerp(a.r, b.r, k), ty: c.ty };
  }
  function storyVisuals(t) {
    const { i, f } = chapterAt(t);
    let pose = poseOf(i, f);
    if (i > 0 && f < 0.22) { // glide from the previous chapter's last pose
      const prev = poseOf(i - 1, 1), k = ease(f / 0.22);
      pose = { az: lerp(prev.az, pose.az, k), el: lerp(prev.el, pose.el, k), r: lerp(prev.r, pose.r, k), ty: lerp(prev.ty, pose.ty, k) };
    }
    const s = { i, f, pose, grow: 0, drape: 0, sweep: null, pointsAlpha: 0, iso: isoLevelsDrawn.map(() => 0), isoOn: false, axis: false, peaks: false };
    if (i === 0) { s.sweep = ease(clamp01(f / 0.8)); s.pointsAlpha = 1; }
    if (i === 1) { s.pointsAlpha = 1 - clamp01(f / 0.2); s.sweep = 1; s.grow = ease(clamp01((f - 0.08) / 0.5)); s.drape = 0.38 * ease(clamp01(f / 0.3)); s.axis = s.grow > 0.95; s.peaks = f > 0.62; }
    if (i === 2) { s.grow = 1; s.drape = 0.38; s.isoOn = true; s.iso = isoLevelsDrawn.map((_, k) => ease(clamp01((f - 0.06 - k * 0.12) / 0.32))); s.axis = true; s.peaks = true; }
    if (i === 3 || i === 4) { s.grow = 1; s.drape = 0.38; s.isoOn = true; s.iso = s.iso.map(() => 1); s.axis = true; s.peaks = true; }
    return s;
  }
  // HUD
  const rail = $("rail");
  chapters.forEach((c, i) => {
    const b = document.createElement("button"); b.innerHTML = `<span>0${i + 1}</span>${esc(c.short)}<i><b></b></i>`;
    b.onclick = () => { story.t = c.start; story.playing = true; };
    rail.appendChild(b); c.btn = b; c.fill = b.querySelector("b");
  });
  let shownChapter = -1;
  function storyHUD(s) {
    chapters.forEach((c, i) => { c.btn.classList.toggle("on", i === s.i); c.fill.style.width = `${i < s.i ? 100 : i > s.i ? 0 : Math.round(s.f * 100)}%`; });
    if (shownChapter === s.i) return;
    shownChapter = s.i;
    const c = chapters[s.i];
    $("ckicker").textContent = c.kicker; $("ctitle").textContent = c.title; $("cbody").textContent = c.body;
    $("badge").innerHTML = c.badge;
    const side = $("storyside");
    if (s.i === 3) {
      side.innerHTML = `<div class="lg-head"><h3>Nuclides</h3><span class="lg-unit">verdicts</span></div>` + nuclideQs.map(q => `<div class="s-nucl${q.present ? "" : " nd"}"><span class="dot" style="background:${q.present ? cssRGB(accentOf(q)) : "transparent"};${q.present ? "" : "border:1px dashed #6b7280"}"></span><span class="nm">${esc(q.name)}</span>${verdictChip(q)}</div>`).join("");
    } else if (s.i === 0) {
      side.innerHTML = `<div class="lg-head"><h3>Survey</h3><span class="lg-unit">${fmt(sW, 3)} × ${fmt(sD, 3)} m</span></div>` + [["Grid", `${fmt(step[0])} m`], ["Points", measured.toLocaleString("en-US")], ["Detector", survey.detector_height_m != null ? `${fmt(survey.detector_height_m)} m` : "–"]].map(([a, b]) => `<div class="kv"><span>${a}</span><span>${esc(b)}</span></div>`).join("");
    } else {
      const bins = doseQ.bins.slice().reverse().map(b => `<div class="bin${b.low == null || doseQ.max >= b.low ? "" : " off"}${b.faint ? " faint" : ""}"><i style="background:${cssRGBA(b.rgba, 1)}"></i><span>${b.low == null ? `< ${fmt(b.high)}` : b.high == null ? `≥ ${fmt(b.low)}` : `${fmt(b.low)}–${fmt(b.high)}`}</span></div>`).join("");
      side.innerHTML = `<div class="lg-head"><h3>${esc(doseQ.name)}</h3><span class="lg-unit">${esc(unitD)}</span></div><div class="bins">${bins}</div>`;
    }
  }

  // ---------------------------------------------------------------- applying a visual state
  function applyCommon(v) {
    // v: {q, grow, drape, isoOn, iso, axis, peaks, nd, points, sweep, pointsAlpha}
    applyDome(v.q, ease(clamp01(v.grow)));
    dome.visible = v.grow > 0.002 && v.q.show3d;
    setVis(axisGroup, !!v.axis && dome.visible);
    const drapeOn = v.drape > 0.003 && !!v.q.tex;
    overlay.visible = drapeOn && !surfaceOn; overlayMat.opacity = v.drape;
    if (surfaceOverlay) surfaceOverlay.visible = drapeOn && surfaceOn;
    setVis(isoGroup, !!v.isoOn);
    if (v.isoOn) drawIso(v.iso);
    for (const L of peakLabels) L.o.position.y = peakApex(v.q, L.p, ease(clamp01(v.grow)));
    for (const o of peakGroup.children) {
      if (o.userData.peakDot) { const L = peakLabels.find(l => l.p === o.userData.peakDot); if (L) o.position.y = L.o.position.y; }
      else if (o.userData.peakPin) { const L = peakLabels.find(l => l.p === o.userData.peakPin.p); if (L) { const b = o.userData.peakPin.base, h = Math.max(0.05, L.o.position.y - b); o.scale.y = h; o.position.y = b + h / 2; } }
    }
    if (peakGroup.visible !== !!v.peaks) setVis(peakGroup, !!v.peaks);
    setVis(ndGroup, !!v.nd);
    if (treeGroup) treeGroup.visible = ui.mode === "story" ? true : !!ui.trees;
    points.visible = v.pointsAlpha > 0.003;
    pointMat.uniforms.uAlpha.value = v.pointsAlpha;
    pointMat.uniforms.uSweep.value = v.sweep == null ? 1e9 : lerp(sx0 - span * 0.05, sx1 + span * 0.08, v.sweep);
  }

  function explorePose() { return camFrom(presets[SHOT] || presets.hero); }
  let exploreLevel = maxLevel;
  function setMode(mode, opts = {}) {
    mode = mode === "story" ? "story" : "explore";
    const prev = ui.mode; ui.mode = mode;
    document.body.classList.toggle("story", mode === "story");
    for (const b of $("modes").children) { b.classList.toggle("on", b.dataset.mode === mode); b.setAttribute("aria-pressed", String(b.dataset.mode === mode)); }
    controls.enabled = mode !== "story";
    viewShiftY = mode === "story" ? 0.06 : 0;
    resize();
    $("tip").style.display = "none";
    if (mode === "story") {
      if (prev !== "story") exploreLevel = levelNow();
      setTerrainScale(maxLevel);
      shownChapter = -1;
      story.playing = !STILL && !REDUCED && !opts.paused;
    } else {
      if (prev === "story") { // keep the current story camera as the starting view
        controls.target.copy(storyTarget);
        setTerrainScale(exploreLevel);
      }
      renderList(); renderPanels();
    }
  }
  for (const b of $("modes").children) b.onclick = () => { userActed(); if (ui.mode !== b.dataset.mode) setMode(b.dataset.mode); };

  // ---------------------------------------------------------------- interaction
  controls.addEventListener("start", () => { fly = null; userActed(); });
  window.addEventListener("keydown", e => {
    if (["INPUT", "SELECT", "BUTTON"].includes(e.target.tagName) || e.metaKey || e.ctrlKey || e.altKey) return;
    const k = e.key.toLowerCase();
    if (ui.mode === "story") {
      const { i } = chapterAt(story.t);
      if (e.key === " ") { e.preventDefault(); if (story.t >= STORY_LEN - 0.05) story.t = 0; story.playing = !story.playing; }
      else if (e.key === "ArrowRight") { story.t = chapters[Math.min(i + 1, chapters.length - 1)].start; story.playing = true; }
      else if (e.key === "ArrowLeft") { story.t = chapters[Math.max(i - 1, 0)].start; story.playing = true; }
      else if (/^[1-9]$/.test(e.key) && +e.key <= chapters.length) { story.t = chapters[+e.key - 1].start; story.playing = true; }
      else if (k === "e") setMode("explore", { keepCamera: true });
      else if (k === "h") document.body.classList.toggle("hud-off");
      return;
    }
    if (k === "h") { document.body.classList.toggle("hud-off"); return; }
    const n = parseInt(e.key, 10);
    if (n >= 1 && n <= quantities.length) { select(quantities[n - 1]); userActed(); }
    if (k === "t") { ui.spin = !ui.spin; userHold = false; renderPanels(); }
    if (k === "r") flyTo(camFrom(presets.hero));
    if (k === "p") flyTo(camFrom(presets.top));
  });
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  // hover read-out
  const tip = $("tip");
  let hoverEvt = null;
  renderer.domElement.addEventListener("pointermove", e => { hoverEvt = e; });
  renderer.domElement.addEventListener("pointerleave", () => { hoverEvt = null; tip.style.display = "none"; });
  function updateHover() {
    if (!hoverEvt) return;
    const e = hoverEvt; hoverEvt = null;
    if (ui.mode === "story") { tip.style.display = "none"; return; }
    ndc.set((e.clientX / window.innerWidth) * 2 - 1, -(e.clientY / window.innerHeight) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    const hit = ray.intersectObject(surfaceOn && surfaceMesh ? surfaceMesh : terrain, false)[0];
    if (!hit) { tip.style.display = "none"; return; }
    const { x, z } = hit.point;
    if (!isFinite(sampleQ(doseQ, doseQ.raw, x, z))) { tip.style.display = "none"; return; }
    const rows = quantities.map(q => `<div class="r"><span>${esc(q.name)}${q.isNuclide && !q.present ? " (not detected)" : ""}</span><span>${fmt(sampleQ(q, q.raw, x, z))} ${esc(q.unit)}</span></div>`).join("");
    tip.innerHTML = `<div class="h">E ${(x + cE).toFixed(1)} · N ${(cN - z).toFixed(1)} · interpolated grid values</div>${rows}`;
    tip.style.display = "block";
    tip.style.left = Math.min(window.innerWidth - 220, e.clientX + 16) + "px"; tip.style.top = (e.clientY + 16) + "px";
  }

  // ---------------------------------------------------------------- go
  const initialQ = quantities.find(q => q.name === params.get("q")) || doseQ;
  commit(initialQ);
  const storyTarget = new THREE.Vector3();
  setTerrainScale(params.has("terrain") ? Number(params.get("terrain")) : maxLevel);
  const mode0 = MODE_PARAM === "story" ? "story" : "explore";
  if (mode0 === "story") {
    story.t = T_PARAM != null ? clamp((CHAPTER_PARAM ? chapters[Math.min(CHAPTER_PARAM, chapters.length) - 1].start : 0) + T_PARAM, 0, STORY_LEN - 1e-3)
      : CHAPTER_PARAM ? chapters[Math.min(CHAPTER_PARAM, chapters.length) - 1].start : 0;
    setMode("story", { paused: T_PARAM != null });
  } else {
    setMode("explore");
    const c = explorePose();
    camera.position.copy(c.pos); controls.target.copy(c.target);
  }
  if (STILL || REDUCED) grow = 1;

  // A tree is in focus when its crown covers raised values of the shown layer (dose: from the lowest isoline).
  function treeInFocus(x, z, cr) {
    const q = ui.mode === "story" ? doseQ : ui.q;
    if (!q.show3d) return false;
    const floor = q === doseQ && Number.isFinite(isoFloor) ? isoFloor : Math.min(...q.bins.filter(b => b.rgba[3] > 0 && b.low != null).map(b => b.low));
    for (const [dx, dz] of [[0, 0], [cr, 0], [-cr, 0], [0, cr], [0, -cr]]) if (sampleQ(q, q.smooth, x + dx, z + dz) >= floor) return true;
    return false;
  }
  const clock = new THREE.Clock();
  let frames = 0;
  function renderStory(t) {
    if (ui.q !== doseQ) commit(doseQ);
    const s = storyVisuals(t);
    const tgt = new THREE.Vector3(focusXZ.x, s.pose.ty, focusXZ.z);
    const c = camFrom({ az: s.pose.az, el: s.pose.el, r: s.pose.r, t: tgt });
    camera.position.copy(c.pos); camera.lookAt(tgt); storyTarget.copy(tgt);
    applyCommon({ q: doseQ, grow: s.grow, drape: s.drape, isoOn: s.isoOn, iso: s.iso, axis: s.axis, peaks: s.peaks, nd: false,
      sweep: s.sweep, pointsAlpha: s.pointsAlpha });
    storyHUD(s);
  }
  function frame() {
    const dt = STILL ? 0 : Math.min(clock.getDelta(), 0.05);
    if (ui.mode === "story") {
      if (ui.q !== doseQ) commit(doseQ);
      if (story.playing) { story.t += dt; if (story.t >= STORY_LEN) { story.t = STORY_LEN - 1e-3; story.playing = false; } }
      renderStory(story.t);
    } else {
      if (ui.mode === "explore") {
        const speed = growTarget > grow ? 0.55 : 1.8;
        grow = growTarget > grow ? Math.min(growTarget, grow + dt * speed) : Math.max(growTarget, grow - dt * speed);
        if (pendingQ && grow <= 0) commit(pendingQ);
      }
      if (STILL) grow = 1;
      const q = ui.q;
      applyCommon({ q, grow: ui.glass ? grow : 0, drape: ui.drape ? (ui.glass && q.show3d ? 0.38 : 0.8) : 0,
        isoOn: ui.iso && q === doseQ, iso: [], axis: ui.glass && grow > 0.95, peaks: ui.peaks && grow > 0.97, nd: !q.show3d,
        sweep: null, pointsAlpha: ui.points ? 1 : 0 });
      if (fly) {
        fly.t += dt / fly.dur; const k = ease(Math.min(1, fly.t));
        camera.position.lerpVectors(fly.from.pos, fly.to.pos, k); controls.target.lerpVectors(fly.from.target, fly.to.target, k);
        if (fly.t >= 1) fly = null;
      }
      controls.autoRotate = ui.spin && !userHold && !fly;
      controls.update();
      updateHover();
    }
    if (treeGroup?.visible) fadeTrees(camera.position, peakGroup.visible ? peakLabels.map(L => L.o.position) : [], treeInFocus, dt);
    declutter();
    renderer.render(world, camera);
    labelRenderer.render(world, camera);
    if (++frames === 4) { if (STILL) status.style.transition = "none"; status.classList.add("gone"); window.__viewerReady = true; }
  }
  renderer.setAnimationLoop(frame);
  window.hotspotsViewer = {
    scene: world, camera, renderer, controls, quantities, select, setMode, setTerrainScale,
    get terrainScale() { return terrainScale; },
    get terrainLevel() { return levelNow(); },
    story: { chapters: chapters.map(c => ({ title: c.title, start: c.start, duration: c.dur })), duration: STORY_LEN,
      renderAt(t) { story.playing = false; story.t = clamp(t, 0, STORY_LEN - 1e-3); if (ui.mode !== "story") setMode("story", { paused: true }); renderStory(story.t); declutter(); renderer.render(world, camera); labelRenderer.render(world, camera); declutter(); labelRenderer.render(world, camera); } },
  };

}

// ---------------------------------------------------------------- procedural 3D tree geometry
function mergeNonIndexed(parts, withUv = false) {
  let total = 0;
  for (const g of parts) total += g.getAttribute("position").count;
  const pos = new Float32Array(total * 3), norm = new Float32Array(total * 3), col = new Float32Array(total * 3);
  const uv = withUv ? new Float32Array(total * 2) : null;
  let off = 0, uvOff = 0;
  for (const g of parts) {
    const p = g.getAttribute("position"), n = g.getAttribute("normal"), c = g.getAttribute("color");
    pos.set(p.array, off); norm.set(n.array, off); col.set(c.array, off);
    if (uv) { uv.set(g.getAttribute("uv").array, uvOff); uvOff += p.count * 2; }
    off += p.count * 3;
    g.dispose();
  }
  const out = new THREE.BufferGeometry();
  out.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  out.setAttribute("normal", new THREE.BufferAttribute(norm, 3));
  out.setAttribute("color", new THREE.BufferAttribute(col, 3));
  if (uv) out.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  return out;
}

function makeFoliageTexture() {
  const [c, g] = canvas(256, 256);
  g.fillStyle = "#c8cfc4"; g.fillRect(0, 0, 256, 256);
  let seed = 42; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  for (let i = 0; i < 1800; i++) {
    const x = rnd() * 256, y = rnd() * 256, rx = 3 + rnd() * 6, ry = 2 + rnd() * 4, ang = rnd() * Math.PI;
    const tone = Math.round(145 + rnd() * 105);
    g.fillStyle = `rgba(${tone - 8},${tone + 4},${tone - 14},0.55)`;
    for (const ox of [-256, 0, 256]) for (const oy of [-256, 0, 256]) {
      if (x + ox < -12 || x + ox > 268 || y + oy < -12 || y + oy > 268) continue;
      g.beginPath(); g.ellipse(x + ox, y + oy, rx, ry, ang, 0, Math.PI * 2); g.fill();
    }
  }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(2, 2);
  return t;
}

function buildTreeTrunkGeometry() {
  const parts = [];
  const addLimb = (rTop, rBot, len, tx, ty, tz, rx, ry, rz, shade) => {
    const raw = new THREE.CylinderGeometry(rTop, rBot, len, 8, 1, false);
    raw.translate(0, len / 2, 0);
    raw.rotateX(rx); raw.rotateZ(rz); raw.rotateY(ry);
    raw.translate(tx, ty, tz);
    raw.computeVertexNormals();
    const g = raw.toNonIndexed(); raw.dispose();
    const p = g.getAttribute("position"), cols = new Float32Array(p.count * 3);
    for (let i = 0; i < p.count; i++) {
      const k = shade * (0.76 + 0.34 * clamp01(p.getY(i) / 0.65));
      cols[3 * i] = 0.28 * k; cols[3 * i + 1] = 0.21 * k; cols[3 * i + 2] = 0.16 * k;
    }
    g.setAttribute("color", new THREE.BufferAttribute(cols, 3));
    parts.push(g);
  };
  // Main trunk with slight root flare
  addLimb(0.058, 0.095, 0.14, 0, -0.02, 0, 0, 0, 0, 0.85);
  addLimb(0.028, 0.058, 0.44, 0, 0.11, 0, 0.025, 0, -0.02, 1.0);
  // Four primary limbs fanning into the crown
  addLimb(0.013, 0.028, 0.36, 0, 0.34, 0, 0.68, 0.3, 0, 0.95);
  addLimb(0.013, 0.026, 0.34, 0, 0.38, 0, 0.64, 1.9, 0, 0.95);
  addLimb(0.012, 0.025, 0.32, 0, 0.41, 0, 0.70, 3.55, 0, 0.92);
  addLimb(0.011, 0.024, 0.30, 0, 0.44, 0, 0.60, 5.1, 0, 0.92);
  return mergeNonIndexed(parts);
}

function buildTreeCrownGeometry(seed = 1) {
  // Irregular broadleaf canopy: a dense core and 18 seeded foliage clusters on an ellipsoidal shell, so the three
  // variants have different silhouettes. Unit size: crown radius 1, tree height 1 (scaled per instance).
  let st = seed * 9301 + 49297; const rnd = () => ((st = (st * 16807) % 2147483647) / 2147483647);
  const lobes = [[0, 0.66, 0, 0.55, 0.27, 0.55]];
  const n = 18;
  for (let k = 0; k < n; k++) {
    const a = (k / n) * Math.PI * 2 + rnd() * 0.6, up = rnd();
    const ring = 0.5 - 0.22 * up + 0.08 * (rnd() - 0.5);
    const rr = 0.26 + 0.2 * rnd();
    lobes.push([Math.cos(a) * ring, 0.5 + 0.4 * up + 0.05 * rnd(), Math.sin(a) * ring, rr, rr * (0.55 + 0.2 * rnd()), rr * (0.9 + 0.2 * rnd())]);
  }
  const parts = [];
  lobes.forEach(([cx, cy, cz, rx, ry, rz], li) => {
    const raw = new THREE.SphereGeometry(1, 12, 9);
    const p0 = raw.getAttribute("position");
    const ph = rnd() * 6.28;
    for (let i = 0; i < p0.count; i++) {
      const ux = p0.getX(i), uy = p0.getY(i), uz = p0.getZ(i);
      const n1 = Math.sin(ux * 3.7 + ph) * Math.cos(uy * 4.1 + li) * Math.sin(uz * 3.5 - ph);
      const n2 = Math.cos((ux + uz) * 7.5 + ph) * Math.sin((uy - ux) * 6.9 + li);
      const bump = 1.0 + 0.16 * n1 + 0.09 * n2;
      p0.setXYZ(i, cx + ux * rx * bump, cy + uy * ry * bump, cz + uz * rz * bump);
    }
    raw.computeVertexNormals();
    const g = raw.toNonIndexed(); raw.dispose();
    const p = g.getAttribute("position"), nn = g.getAttribute("normal");
    const cols = new Float32Array(p.count * 3);
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i), y = p.getY(i), z = p.getZ(i), ny = nn.getY(i);
      const radial = Math.hypot(x, (y - 0.67) * 1.5, z);
      const ao = clamp(0.42 + 0.5 * clamp01(radial / 0.9) + 0.24 * Math.max(ny, -0.45), 0.36, 1.16);
      const sun = Math.max(0, ny) * 0.06; // sunlit tops warm slightly
      cols[3 * i] = ao + sun; cols[3 * i + 1] = ao + sun * 0.7; cols[3 * i + 2] = ao - sun * 0.6;
    }
    g.setAttribute("color", new THREE.BufferAttribute(cols, 3));
    parts.push(g);
  });
  return mergeNonIndexed(parts, true);
}

// ---------------------------------------------------------------- procedural textures
function canvas(w, h) { const c = document.createElement("canvas"); c.width = w; c.height = h; return [c, c.getContext("2d")]; }

function makeStrataTexture() {
  const [c, g] = canvas(64, 256);
  const grd = g.createLinearGradient(0, 0, 0, 256);
  grd.addColorStop(0, "#313844");
  grd.addColorStop(0.08, "#282e39");
  grd.addColorStop(1, "#1b2028");
  g.fillStyle = grd; g.fillRect(0, 0, 64, 256);
  g.fillStyle = "rgba(226,232,240,0.08)"; g.fillRect(0, 0, 64, 3);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.flipY = false;
  return t;
}

function floorTexture() {
  const [c, g] = canvas(1024, 1024);
  const grd = g.createRadialGradient(512, 512, 0, 512, 512, 512);
  grd.addColorStop(0, "#232934"); grd.addColorStop(0.22, "#1c212b"); grd.addColorStop(0.6, "#161b23"); grd.addColorStop(1, "#151921");
  g.fillStyle = grd; g.fillRect(0, 0, 1024, 1024);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function contactShadowTexture() {
  const [c, g] = canvas(512, 512);
  g.filter = "blur(20px)"; g.fillStyle = "rgba(5,8,14,0.55)";
  const m = 512 * (0.175 / 1.35) + 8;
  g.fillRect(m, m, 512 - 2 * m, 512 - 2 * m); g.filter = "none";
  return new THREE.CanvasTexture(c);
}

const FAINT = 0.35;
function fadeBins(tex, colors) { // nearest-resampled overlay: every pixel carries one bin colour exactly
  const img = tex.image, [c, g] = canvas(img.width, img.height);
  g.drawImage(img, 0, 0);
  const d = g.getImageData(0, 0, c.width, c.height), a = d.data;
  for (let i = 0; i < a.length; i += 4) {
    if (!a[i + 3]) continue;
    for (const f of colors) if (Math.abs(a[i] - f[0]) < 8 && Math.abs(a[i + 1] - f[1]) < 8 && Math.abs(a[i + 2] - f[2]) < 8) { a[i + 3] = Math.round(a[i + 3] * FAINT); break; }
  }
  g.putImageData(d, 0, 0);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = tex.anisotropy; t.flipY = tex.flipY;
  return t;
}

function hatchTexture() {
  const [c, g] = canvas(128, 128);
  g.fillStyle = "rgba(20,22,26,0.45)"; g.fillRect(0, 0, 128, 128);
  g.strokeStyle = "rgba(220,224,230,0.55)"; g.lineWidth = 10;
  for (let k = -128; k <= 256; k += 64) { g.beginPath(); g.moveTo(k, 128); g.lineTo(k + 128, 0); g.stroke(); }
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

main().catch(err => {
  console.error(err);
  status.textContent = `3D viewer could not start: ${err.message}`;
  status.className = "err";
});
