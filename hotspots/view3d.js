// Gamma survey tabletop viewer: Explore (diorama + glass dose surface), Nuclides (exploded layer stack) and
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
const MODE_PARAM = params.get("mode") || (SHOT === "nuclides" ? "nuclides" : (T_PARAM != null || CHAPTER_PARAM != null) ? "story" : "explore");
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

// CSS2DRenderer only checks an object's own .visible, so propagate group visibility to labels.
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
  function terrainY(x, z) {
    const c = clamp((x / W + 0.5) * (HC - 1), 0, HC - 1), r = clamp((0.5 - z / D) * (HR - 1), 0, HR - 1);
    const c0 = Math.min(Math.floor(c), HC - 2), r0 = Math.min(Math.floor(r), HR - 2), fe = c - c0, fn = r - r0;
    const sw = hAt(r0, c0), se = hAt(r0, c0 + 1), nw = hAt(r0 + 1, c0), ne = hAt(r0 + 1, c0 + 1);
    return fe + fn <= 1 ? sw + fe * (se - sw) + fn * (nw - sw) : ne + (1 - fe) * (nw - ne) + (1 - fn) * (se - ne);
  }
  let hMax = 0; for (const row of Hs) for (const v of row) hMax = Math.max(hMax, v);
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
  const TARGET_H = 0.25 * span;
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
  world.background = new THREE.Color("#0c0d10");
  const pmrem = new THREE.PMREMGenerator(renderer);
  world.environment = pmrem.fromScene(new RoomEnvironment(renderer), 0.04).texture;
  const camera = new THREE.PerspectiveCamera(34, 1, span / 500, span * 60);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = !STILL; controls.dampingFactor = 0.07;
  controls.minDistance = span * 0.25; controls.maxDistance = span * 5;
  controls.maxPolarAngle = Math.PI * 0.47;
  controls.rotateSpeed = 0.6; controls.zoomSpeed = 0.8; controls.autoRotateSpeed = 0.45;

  world.add(new THREE.HemisphereLight(0xdfe8ff, 0x2a2219, 0.9));
  const key = new THREE.DirectionalLight(0xfff1de, 2.6);
  key.position.set(-0.75 * span, 1.35 * span, 0.85 * span);
  key.castShadow = !LITE;
  key.shadow.mapSize.set(2048, 2048);
  Object.assign(key.shadow.camera, { left: -span, right: span, top: span, bottom: -span, near: span * 0.3, far: span * 4 });
  key.shadow.bias = -0.0004; key.shadow.normalBias = 0.02; key.shadow.radius = 6;
  world.add(key);
  const rim = new THREE.DirectionalLight(0x9db8ff, 1.1);
  rim.position.set(0.6 * span, 0.5 * span, -1.2 * span);
  world.add(rim);

  // ---------------------------------------------------------------- diorama block
  const T = 0.085 * span, M = 0.065 * span, P = 0.04 * span;
  const plinthTop = -T, floorY = -T - P;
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
  const texLoader = new THREE.TextureLoader();
  const loadTex = uri => new Promise(res => texLoader.load(uri, t => { t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = renderer.capabilities.getMaxAnisotropy(); res(t); }, undefined, () => res(null)));
  const orthoTex = scene.orthophoto ? await loadTex(scene.orthophoto) : null;
  const terrainMat = new THREE.MeshStandardMaterial({ map: orthoTex, color: orthoTex ? 0xffffff : 0x6f7a5c, roughness: 0.92, metalness: 0, envMapIntensity: 0.35 });
  const terrain = new THREE.Mesh(terrainGeo, terrainMat);
  terrain.receiveShadow = true; diorama.add(terrain);
  const overlayMat = new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.6, depthWrite: false, toneMapped: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
  const overlay = new THREE.Mesh(terrainGeo, overlayMat);
  overlay.renderOrder = 2; diorama.add(overlay);
  await Promise.all(quantities.map(async q => { q.tex = q.layer.image ? await loadTex(q.layer.image) : null; }));

  const strataTex = makeStrataTexture(); strataTex.wrapS = THREE.RepeatWrapping;
  const wallMat = new THREE.MeshStandardMaterial({ map: strataTex, roughness: 0.95, metalness: 0, envMapIntensity: 0.4, side: THREE.DoubleSide });
  function wall(points) {
    const pos = [], uv = [], idx = []; let s = 0;
    points.forEach(([x, z], k) => {
      if (k) s += Math.hypot(x - points[k - 1][0], z - points[k - 1][1]);
      pos.push(x, terrainY(x, z), z, x, -T, z);
      const u = s / (span * 0.5); uv.push(u, 0, u, 1);
      if (k) { const a = (k - 1) * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
    });
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    g.setIndex(idx); g.computeVertexNormals();
    const m = new THREE.Mesh(g, wallMat); m.castShadow = true; m.receiveShadow = true; return m;
  }
  const edge = (n, f) => Array.from({ length: n }, (_, k) => f(k / (n - 1)));
  const NE = 160;
  const southE = edge(NE, t => [(-0.5 + t) * W, D / 2]), eastE = edge(NE, t => [W / 2, (0.5 - t) * D]);
  const northE = edge(NE, t => [(0.5 - t) * W, -D / 2]), westE = edge(NE, t => [-W / 2, (-0.5 + t) * D]);
  for (const e of [southE, eastE, northE, westE]) diorama.add(wall(e));
  { const cap = new THREE.Mesh(new THREE.PlaneGeometry(W, D), new THREE.MeshStandardMaterial({ color: 0x2b241d }));
    cap.rotation.x = Math.PI / 2; cap.position.y = -T + 0.01; cap.castShadow = true; diorama.add(cap); }
  { const ring = [...southE, ...eastE.slice(1), ...northE.slice(1), ...westE.slice(1)].map(([x, z]) => new THREE.Vector3(x, terrainY(x, z) + 0.03, z));
    diorama.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(ring), new THREE.LineBasicMaterial({ color: 0xfff4e0, transparent: true, opacity: 0.55 }))); }
  // survey rectangle (the margin around it is context only)
  { const y = (x, z) => terrainY(x, z) + 0.06, pts = [];
    for (const [ax, az, bx, bz] of [[sx0, sz1, sx1, sz1], [sx1, sz1, sx1, sz0], [sx1, sz0, sx0, sz0], [sx0, sz0, sx0, sz1]])
      for (let k = 0; k <= 40; k++) { const x = lerp(ax, bx, k / 40), z = lerp(az, bz, k / 40); pts.push(new THREE.Vector3(x, y(x, z), z)); }
    const l = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineDashedMaterial({ color: 0xffffff, dashSize: span * 0.012, gapSize: span * 0.008, transparent: true, opacity: 0.45 }));
    l.computeLineDistances(); diorama.add(l); }

  const plinth = new THREE.Mesh(new RoundedBoxGeometry(W + 2 * M, P, D + 2 * M, 4, Math.min(P * 0.35, M * 0.4)),
    new THREE.MeshStandardMaterial({ color: 0x17181c, roughness: 0.38, metalness: 0.25, envMapIntensity: 0.9 }));
  plinth.position.y = plinthTop - P / 2; plinth.castShadow = true; plinth.receiveShadow = true; world.add(plinth);
  {
    const sv = survey.bounds_projected;
    const left = `${doseQ.name} · ${nuclideQs.length} nuclide map${nuclideQs.length === 1 ? "" : "s"}`;
    const mid = sv ? `E ${((sv[0] + sv[2]) / 2).toFixed(0)}  N ${((sv[1] + sv[3]) / 2).toFixed(0)}  ${scene.crs || ""}` : scene.crs || "";
    const pw = W + 2 * M - 2 * Math.min(P * 0.35, M * 0.4), ph = P * 0.62;
    const plate = new THREE.Mesh(new THREE.PlaneGeometry(pw, ph), new THREE.MeshStandardMaterial({ map: textPlate(pw, ph, [left, mid, scene.attribution || ""]), transparent: true, roughness: 0.5, metalness: 0.6 }));
    plate.position.set(0, plinthTop - P / 2, D / 2 + M + 0.02); world.add(plate);
  }
  {
    const nice = v => { const p = Math.pow(10, Math.floor(log10(v))); const m = v / p; return (m >= 5 ? 5 : m >= 2 ? 2 : 1) * p; };
    const L = nice(span / 5), bh = M * 0.42;
    const bar = new THREE.Mesh(new THREE.PlaneGeometry(L * 1.3, bh), new THREE.MeshBasicMaterial({ map: scaleBarTexture(L), transparent: true, depthWrite: false }));
    bar.rotation.x = -Math.PI / 2; bar.position.set(-W / 2 + L * 0.65, plinthTop + 0.02, D / 2 + M * 0.5); world.add(bar);
    const na = new THREE.Mesh(new THREE.PlaneGeometry(M * 0.8, M * 0.8), new THREE.MeshBasicMaterial({ map: northTexture(), transparent: true, depthWrite: false }));
    na.rotation.x = -Math.PI / 2; na.position.set(W / 2 - M * 0.2, plinthTop + 0.02, D / 2 + M * 0.5); world.add(na);
  }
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
  const points = new THREE.Points(pointGeo, pointMat); points.renderOrder = 7; points.visible = false; diorama.add(points);

  // ---------------------------------------------------------------- glass surface
  const G = doseQ, SUB = G.nr * G.nc > 20000 ? 1 : 2;
  const nxv = (G.nc - 1) * SUB + 1, nzv = (G.nr - 1) * SUB + 1, nV = nxv * nzv;
  const domeGeo = new THREE.BufferGeometry();
  const vx = new Float32Array(nV), vz = new Float32Array(nV), vy0 = new Float32Array(nV);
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
      uLight: { value: key.position.clone().normalize() }, uGrow: { value: 1 },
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
        float diff = 0.62 + 0.5 * max(dot(N, L), 0.0);
        float fres = pow(1.0 - clamp(abs(dot(N, V)), 0.0, 1.0), 2.2);
        float spec = pow(max(dot(N, normalize(L + V)), 0.0), 70.0) * 0.55;
        vec3 base = binColor(vValue);
        float line = 0.0; float w = max(fwidth(lv), 1e-4) * 1.1;
        for (int i = 0; i < ${MAXL}; i++) { if (i >= uNL) break; float d = abs(lv - log(uLev[i]) / 2.302585); line = max(line, 1.0 - smoothstep(0.0, w, d)); }
        vec3 col = base * diff + base * fres * 0.6 + vec3(spec);
        col = mix(col, vec3(1.0), line * 0.85);
        float a = uOpacity * mix(0.72, 1.0, fres) + spec * 0.4;
        a = max(a, line * 0.95);
        gl_FragColor = vec4(col, clamp(a, 0.0, 1.0) * fade);
      }`,
  });
  const dome = new THREE.Mesh(domeGeo, domeMat);
  dome.renderOrder = 10; dome.frustumCulled = false; diorama.add(dome);
  const posAttr = domeGeo.getAttribute("position"), valAttr = domeGeo.getAttribute("aValue");
  let domeKey = "";
  function applyDome(q, g) {
    const keyNow = `${q.id}:${g.toFixed(4)}`;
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
  const glowTex = radialTexture();
  const isoGroup = new THREE.Group(); diorama.add(isoGroup);
  const isoLabels = [], isoLevelsDrawn = [];
  isoContours.forEach((c, li) => {
    if (!c.reached || !c.rings?.length) return;
    const col = srgb(c.color), r = Math.max(0.12, span * 0.0016);
    const mat = new THREE.MeshBasicMaterial({ color: col, toneMapped: false, transparent: true });
    const glow = new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.22, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false });
    const entry = { level: c.level, tubes: [], label: null, mat, glow };
    let longest = null;
    for (const ring of c.rings) {
      if (ring.length < 4) continue;
      const pts3 = ring.map(([x, , z]) => new THREE.Vector3(x, terrainY(x, z) + 0.2, z));
      if (pts3[0].distanceTo(pts3[pts3.length - 1]) < 1e-6) pts3.pop();
      if (pts3.length < 3) continue;
      const curve = new THREE.CatmullRomCurve3(pts3, true, "centripetal");
      const seg = Math.min(1200, pts3.length * 3);
      for (const [rad, m, ro] of [[r, mat, 0], [r * 3.2, glow, 3]]) {
        const tube = new THREE.Mesh(new THREE.TubeGeometry(curve, seg, rad, 6, true), m);
        tube.renderOrder = ro; isoGroup.add(tube);
        entry.tubes.push({ mesh: tube, count: tube.geometry.index.count, unit: 6 * 6 });
      }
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

  // ---------------------------------------------------------------- value axis (honest scale for the glass height)
  const axisGroup = new THREE.Group(); diorama.add(axisGroup);
  let axisTitle = null;
  const ax = cellXZ(G, G.nr - 1, 0);
  const axX = ax[0] - G.dx * 0.5, axZ = ax[1] + G.dy * 0.5;
  function buildAxis(q) {
    axisGroup.clear(); axisTitle = null;
    if (!q.show3d) return;
    const y0 = terrainY(axX, axZ) + LIFT, top = q.K * q.decades;
    const mat = new THREE.MeshBasicMaterial({ color: 0xe8ecf2, toneMapped: false });
    const rod = new THREE.Mesh(new THREE.CylinderGeometry(span * 0.0012, span * 0.0012, top, 8), mat);
    rod.position.set(axX, y0 + top / 2, axZ); axisGroup.add(rod);
    const ticks = new Set([q.v0]);
    for (const b of q.bins) if (b.low != null && b.low > q.v0 * 1.05 && b.low < q.max * 0.97) ticks.add(b.low);
    const minGap = span * 0.022; let lastY = -Infinity;
    for (const v of [...ticks].sort((a, b) => a - b)) {
      const y = y0 + heightOf(q, v);
      const t = new THREE.Mesh(new THREE.BoxGeometry(span * 0.012, span * 0.0018, span * 0.0018), mat);
      t.position.set(axX - span * 0.006, y, axZ); axisGroup.add(t);
      if (y - lastY < minGap) continue; lastY = y;
      const el = document.createElement("div"); el.className = "lbl-axis"; el.textContent = fmt(v);
      const o = new CSS2DObject(el); o.position.set(axX - span * 0.014, y, axZ); o.center.set(1, 0.5); axisGroup.add(o);
    }
    const yMax = y0 + top;
    const tm = new THREE.Mesh(new THREE.BoxGeometry(span * 0.02, span * 0.0022, span * 0.0022), new THREE.MeshBasicMaterial({ color: 0xffd166, toneMapped: false }));
    tm.position.set(axX - span * 0.01, yMax, axZ); axisGroup.add(tm);
    const el = document.createElement("div"); el.className = "lbl-axis title"; axisTitle = el;
    el.textContent = `${q.unit}, log scale`;
    const o = new CSS2DObject(el); o.position.set(axX, yMax + span * 0.02, axZ); o.center.set(0.1, 1); axisGroup.add(o);
  }

  // ---------------------------------------------------------------- peak markers with de-collided labels
  const peakGroup = new THREE.Group(); diorama.add(peakGroup);
  const peakLabels = [];
  const peakApex = (q, p, g = 1) => terrainY(p.x, p.z) + LIFT + heightOf(q, sampleQ(q, q.smooth, p.x, p.z) || 0) * g;
  function buildPeaks(q) {
    peakGroup.clear(); peakLabels.length = 0;
    q.peaks.forEach((p, n) => {
      const rgba = binOf(q, p.value).rgba, c = srgb(rgba), top = peakApex(q, p);
      const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, color: c, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false, opacity: 0.9 }));
      const sz = span * (0.035 + 0.02 * Math.min(3, Math.max(0, log10(p.value / q.v0))));
      s.scale.set(sz, sz, 1); s.position.set(p.x, top, p.z); s.renderOrder = 12; peakGroup.add(s);
      const g = new THREE.Mesh(new THREE.PlaneGeometry(sz * 2.4, sz * 2.4), new THREE.MeshBasicMaterial({ map: glowTex, color: c, transparent: true, opacity: 0.55, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false }));
      g.rotation.x = -Math.PI / 2; g.position.set(p.x, terrainY(p.x, p.z) + 0.3, p.z); g.renderOrder = 4; peakGroup.add(g);
      const el = document.createElement("div"); el.className = "lbl-peak";
      const nucl = !q.isNuclide && p.nuclides?.length ? `<div class="n">${p.nuclides.map(x => esc(x.name)).join(" + ")}</div>` : "";
      el.style.zIndex = String(50 - n);
      el.innerHTML = `<div class="lead"></div><div class="dot"></div><div class="box"><div class="v"><span class="ix" style="background:${cssRGB(rgba)}">${p.rank ?? n + 1}</span>${fmt(p.value)}<small>${esc(q.unit)}</small></div>${nucl}</div>`;
      const o = new CSS2DObject(el); o.position.set(p.x, top, p.z); peakGroup.add(o);
      peakLabels.push({ o, el, lead: el.children[0], box: el.children[2], p, q });
      p.top = top; p.rgba = rgba;
    });
  }
  // Candidate box positions relative to the apex (box bottom centre), tried in order; the first free one wins.
  const CANDIDATES = [[0, -34], [0, -62], [74, -46], [-74, -46], [0, -92], [120, -60], [-120, -60], [150, -8], [-150, -8],
    [0, -124], [170, -104], [-170, -104], [0, 64], [130, 54], [-130, 54], [0, -160]];
  const _v = new THREE.Vector3();
  function screenOf(obj) { _v.copy(obj.position); obj.parent.localToWorld(_v); _v.project(camera); return [(_v.x * 0.5 + 0.5) * window.innerWidth, (-_v.y * 0.5 + 0.5) * window.innerHeight, _v.z]; }
  const overlaps = (a, b) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];
  function panelRects() {
    const out = [];
    for (const el of document.querySelectorAll("#ui .card, #right .card, #legend, #stackbar, #togglebar, #modes, #caption, #rail, #storyside, #badge")) {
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
    // hotspot labels on the ground (Nuclides mode): right of the beam unless a layer label or another one is there
    if (beamGroup.visible) {
      const layerRects = [...document.querySelectorAll("#labels .lbl-layer")].map(el => el.getBoundingClientRect()).filter(r => r.width).map(r => [r.left, r.top, r.right, r.bottom]);
      for (const b of beams) {
        const el = b.lab.element, bw = el.offsetWidth || 90, bh = el.offsetHeight || 22, [x, y] = screenOf(b.lab);
        const options = [[-0.08, 0.5], [1.08, 0.5], [0.5, 1.5], [0.5, -0.5]];
        let pick = options[0], rect = null;
        for (const c of options) {
          const left = x - c[0] * bw, top = y - c[1] * bh, r = [left - 3, top - 3, left + bw + 3, top + bh + 3];
          if (!layerRects.some(q => overlaps(r, q)) && !placed.some(q => overlaps(r, q))) { pick = c; rect = r; break; }
        }
        if (!rect) { const left = x - pick[0] * bw, top = y - pick[1] * bh; rect = [left - 3, top - 3, left + bw + 3, top + bh + 3]; }
        b.lab.center.set(pick[0], pick[1]);
        placed.push(rect);
      }
    }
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
    ndGroup.clear();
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

  // ---------------------------------------------------------------- nuclide stack (Nuclides mode, story chapter 4)
  const stackOrder = [doseQ, ...nuclideQs.filter(q => q.present).sort((a, b) => (b.verdict?.score ?? 0) - (a.verdict?.score ?? 0)),
    ...nuclideQs.filter(q => !q.present).sort((a, b) => (b.verdict?.score ?? 0) - (a.verdict?.score ?? 0))];
  const stackGroup = new THREE.Group(); diorama.add(stackGroup);
  const planes = [];
  {
    let y = hMax + LIFT + span * 0.1;
    stackOrder.forEach((q, i) => {
      if (i) y += (!q.present || !stackOrder[i - 1].present) ? span * 0.085 : span * 0.125;
      const group = new THREE.Group(); group.position.set(sCx, y, sCz); stackGroup.add(group);
      const nd = q.isNuclide && !q.present, accent = nd ? [148, 156, 170, 255] : accentOf(q), ac = srgb(accent);
      const glassMat = new THREE.MeshStandardMaterial({ color: 0x18202c, transparent: true, opacity: nd ? 0.16 : 0.22, roughness: 0.15, metalness: 0.1, envMapIntensity: 1.2, depthWrite: false, side: THREE.DoubleSide });
      const glass = new THREE.Mesh(new THREE.PlaneGeometry(sW, sD), glassMat); glass.rotation.x = -Math.PI / 2; glass.renderOrder = 20 + i * 3;
      const dataMat = new THREE.MeshBasicMaterial({ map: layerTexture(q, nd), transparent: true, opacity: nd ? 0.75 : 1, depthWrite: false, side: THREE.DoubleSide, toneMapped: false });
      const data = new THREE.Mesh(new THREE.PlaneGeometry(sW, sD), dataMat); data.rotation.x = -Math.PI / 2; data.position.y = 0.05; data.renderOrder = 21 + i * 3;
      glass.userData.plane = i; data.userData.plane = i;
      const hw = sW / 2, hd = sD / 2, rimPts = [[-hw, -hd], [hw, -hd], [hw, hd], [-hw, hd], [-hw, -hd]].map(([x, z]) => new THREE.Vector3(x, 0.08, z));
      const rimMat = nd ? new THREE.LineDashedMaterial({ color: ac, transparent: true, opacity: 0.6, dashSize: span * 0.01, gapSize: span * 0.007, toneMapped: false })
        : new THREE.LineBasicMaterial({ color: ac, transparent: true, opacity: 0.95, toneMapped: false });
      const rimLine = new THREE.Line(new THREE.BufferGeometry().setFromPoints(rimPts), rimMat); rimLine.computeLineDistances(); rimLine.renderOrder = 22 + i * 3;
      group.add(glass, data, rimLine);
      const v = q.verdict;
      const el = document.createElement("div"); el.className = `lbl-layer${nd ? " nd" : ""}`; el.style.setProperty("--c", cssRGB(accent));
      const chip = !q.isNuclide ? `<span class="chip meas">MEASURED</span>` : q.present ? `<span class="chip yes">DETECTED</span>` : `<span class="chip no">NOT DETECTED</span>`;
      const stat = !q.isNuclide ? `max ${fmt(q.max)} ${esc(q.unit)}` : q.present ? `max ${fmt(q.max)} ${esc(q.unit)} · score ${fmt(v?.score)}` : `score ${fmt(v?.score)}${v?.threshold_z != null && v?.method === "auto" ? ` < ${fmt(v.threshold_z)}` : ""} · noise only`;
      el.innerHTML = `<b>${esc(q.isNuclide ? q.name : `${q.name} (total)`)}</b>${chip}<br>${stat}`;
      el.onclick = ev => { ev.stopPropagation(); userActed(); focusPlane(i); };
      const lab = new CSS2DObject(el); lab.position.set(hw + span * 0.025, 0, hd * 0.55); lab.center.set(0, 0.5); group.add(lab);
      planes.push({ q, i, group, glassMat, dataMat, rimMat, label: lab, nd, accent, explodedY: y, collapsedY: hMax + LIFT * 2 + i * 0.06, rings: [] });
    });
  }
  const stackTopY = planes.length ? planes[planes.length - 1].explodedY : hMax;
  // beams: each dose hotspot rises through the planes of the nuclides that are significant there
  const beamGroup = new THREE.Group(); diorama.add(beamGroup);
  const beams = doseQ.peaks.map(p => {
    const names = new Set((p.nuclides || []).map(n => n.name));
    const hit = planes.filter(pl => pl.q === doseQ || names.has(pl.q.name));
    const topPlane = hit[hit.length - 1];
    const rgba = binOf(doseQ, p.value).rgba, col = srgb(rgba).lerp(new THREE.Color(1, 1, 1), 0.35);
    const core = new THREE.Mesh(new THREE.CylinderGeometry(span * 0.0022, span * 0.0022, 1, 10, 1, true), new THREE.MeshBasicMaterial({ color: col, toneMapped: false, transparent: true, opacity: 0.95 }));
    const glow = new THREE.Mesh(new THREE.CylinderGeometry(span * 0.008, span * 0.008, 1, 16, 1, true), new THREE.MeshBasicMaterial({ color: col, toneMapped: false, transparent: true, opacity: 0.2, blending: THREE.AdditiveBlending, depthWrite: false }));
    core.renderOrder = 40; glow.renderOrder = 41;
    const base = new THREE.Mesh(new THREE.PlaneGeometry(span * 0.06, span * 0.06), new THREE.MeshBasicMaterial({ map: glowTex, color: col, transparent: true, opacity: 0.8, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false }));
    base.rotation.x = -Math.PI / 2; base.position.set(p.x, terrainY(p.x, p.z) + 0.3, p.z);
    beamGroup.add(core, glow, base);
    for (const pl of hit) {
      const ring = new THREE.Mesh(new THREE.RingGeometry(span * 0.016, span * 0.022, 40), new THREE.MeshBasicMaterial({ color: srgb(pl.accent).multiplyScalar(1.3), transparent: true, opacity: 0.95, side: THREE.DoubleSide, depthWrite: false, toneMapped: false }));
      ring.rotation.x = -Math.PI / 2; ring.position.set(p.x - sCx, 0.12, p.z - sCz); ring.renderOrder = 45; pl.group.add(ring); pl.rings.push(ring);
    }
    const el = document.createElement("div"); el.className = "lbl-ground";
    el.innerHTML = `<span class="ix" style="display:inline-grid;width:16px;height:16px;font-size:9.5px;margin-right:5px;vertical-align:1px;background:${cssRGB(rgba)}">${p.rank}</span>${fmt(p.value)} ${esc(doseQ.unit)}`;
    const lab = new CSS2DObject(el); lab.position.set(p.x, terrainY(p.x, p.z) + 0.5, p.z); lab.center.set(-0.08, 0.5); beamGroup.add(lab);
    return { p, core, glow, topPlane, ground: terrainY(p.x, p.z), lab };
  });

  // ---------------------------------------------------------------- UI
  const ui = { mode: null, q: doseQ, ortho: true, glass: true, iso: true, drape: true, peaks: true, points: false, spin: !STILL && !REDUCED, focus: -1 };
  let userHold = false, idleTimer = 0;
  function userActed() {
    userHold = true; controls.autoRotate = false; clearTimeout(idleTimer);
    idleTimer = setTimeout(() => { userHold = false; }, 12000);
  }
  const verdictChip = q => !q.isNuclide ? `<span class="chip meas">MEASURED</span>` : q.present ? `<span class="chip yes">DETECTED</span>` : `<span class="chip no">NOT DETECTED</span>`;
  function renderList() {
    const box = $("quantities"); box.replaceChildren();
    const nuc = ui.mode === "nuclides";
    $("qhead").textContent = nuc ? "Layers (click to focus)" : "Show";
    const items = nuc ? stackOrder.slice().reverse() : quantities;
    for (const q of items) {
      const b = document.createElement("button"); b.className = "q" + (q.present ? "" : " nd");
      const sw = accentOf(q);
      const sub = q.isNuclide ? (q.present ? `max ${fmt(q.max)} ${q.unit} · score ${fmt(q.verdict?.score)}` : `score ${fmt(q.verdict?.score)} · noise only`) : `max ${fmt(q.max)} ${q.unit}`;
      b.innerHTML = `<span class="dot" style="background:${q.present ? cssRGB(sw) : "transparent"};${q.present ? "" : "border:1px dashed #6b7280"}"></span>
        <span class="nm">${esc(q.name)}<span class="sub">${esc(sub)}</span></span>${verdictChip(q)}`;
      b.onclick = () => { userActed(); if (nuc) focusPlane(stackOrder.indexOf(q)); else select(q); };
      b.dataset.id = q.id; box.appendChild(b);
    }
    markList();
  }
  function markList() {
    for (const b of $("quantities").children) {
      const on = ui.mode === "nuclides" ? ui.focus >= 0 && stackOrder[ui.focus].id === b.dataset.id : (pendingQ || ui.q).id === b.dataset.id;
      b.classList.toggle("on", on);
    }
  }
  const toggleDefs = [["glass", "3D surface"], ["iso", "Isolines"], ["drape", "Ground map"], ["peaks", "Peaks"], ["points", "Points"], ["ortho", "Orthophoto"], ["spin", "Turntable"]];
  for (const [k, label] of toggleDefs) {
    const b = document.createElement("button"); b.className = "tg"; b.textContent = label; b.dataset.k = k;
    b.onclick = () => { ui[k] = !ui[k]; if (k === "spin") userHold = false; renderPanels(); };
    $("toggles").appendChild(b);
  }
  const step = survey.step_m || [doseQ.dx, doseQ.dy];
  const measured = survey.measured_nodes ?? doseQ.raw.filter(Number.isFinite).length;
  const relief = scene.terrain?.height_range_m;
  $("meta").textContent = `${fmt(sW, 4)} × ${fmt(sD, 4)} m survey · ${measured.toLocaleString("en-US")} points · ${fmt(step[0])} m grid · ${scene.crs || ""}`;
  $("statv").textContent = fmt(doseQ.max);
  $("statl").innerHTML = `${esc(doseQ.unit)}<br>highest measured ${esc(doseQ.name.toLowerCase())}`;
  const terrainNote = scene.terrain?.flat ? `<span class="warn">Terrain: no DEM available, shown flat.</span>` : `<b>Terrain</b> true scale 1×${relief ? `, ${fmt(relief[0], 4)}–${fmt(relief[1], 4)} m a.s.l.` : ""}`;
  const textureNote = scene.texture?.fallback ? ` <span class="warn">No orthophoto: the ground shows the dose colours.</span>` : "";

  function legendHTML(q, extraNote) {
    const v = q.verdict;
    let verdict = "";
    if (q.isNuclide) {
      const score = v?.score != null ? ` · score ${fmt(v.score)}${v.threshold_z != null ? ` (threshold ${fmt(v.threshold_z)}, ${esc(v.method)})` : ""}` : "";
      verdict = q.present ? `<div class="verdict yes"><b>DETECTED</b>${score}${v?.lines_keV?.length ? `<br>lines ${v.lines_keV.map(fmt).join(", ")} keV` : ""}</div>`
        : `<div class="verdict no"><b>NOT DETECTED</b>${score}<br>The map shows statistical noise only.</div>`;
    }
    const binLabel = b => b.low == null ? `< ${fmt(b.high)}` : b.high == null ? `≥ ${fmt(b.low)}` : `${fmt(b.low)} – ${fmt(b.high)}`;
    const bins = q.bins.slice().reverse().map(b => {
      const reached = b.low == null || q.max >= b.low, hidden = b.rgba[3] === 0;
      return `<div class="bin${reached && !hidden ? "" : " off"}"><i style="background:${hidden ? "repeating-linear-gradient(45deg,#3a3f48 0 3px,transparent 3px 6px)" : cssRGBA(b.rgba, 1)}"></i><span>${binLabel(b)}${hidden ? " · not drawn" : ""}</span></div>`;
    }).join("");
    const unitLine = q.isNuclide ? `${esc(q.unit)} above the map baseline (${fmt(v?.baseline_cps)} ${esc(q.unit)} subtracted), smoothed σ = ${fmt(q.smoothingM)} m` : `${esc(q.unit)} · stepped colour scale of the pipeline`;
    return `<h3>${esc(q.isNuclide ? `${q.name}: net count rate` : q.name)}</h3><div class="u">${unitLine}</div>${verdict}<div class="bins${q.bins.length > 7 ? " two" : ""}">${bins}</div><div class="enc">${extraNote}</div>`;
  }

  function renderPanels() {
    const nuc = ui.mode === "nuclides", q = nuc ? (ui.focus >= 0 ? stackOrder[ui.focus] : doseQ) : ui.q;
    markList();
    for (const b of $("toggles").children) b.classList.toggle("on", !!ui[b.dataset.k]);
    $("toggles").classList.toggle("hidden", nuc);
    $("hint").textContent = "Drag to orbit · scroll to zoom · right-drag to pan · keys 1–9 switch layer · T turntable · R reset";
    $("h1").textContent = nuc ? "Which nuclide causes which hotspot" : "Radiation landscape";
    terrainMat.map = ui.ortho ? orthoTex : null; terrainMat.color.set(ui.ortho && orthoTex ? 0xffffff : 0x6c7564); terrainMat.needsUpdate = true;
    const enc = nuc
      ? `<b>Vertical offsets separate the layers; they are not elevation.</b> Each plane lies at its true horizontal position over the survey. Colours = the bins above. Beams rise from each dose hotspot through the layers of the detected nuclides that are significant there.`
      : q.show3d
        ? `<b>Height of the glass surface</b> = ${q.isNuclide ? "net count rate" : "dose rate"} on a <b>log scale</b>: ×10 = +${fmt(q.K, 2)} m (true horizontal scale). Colours = the bins above. Values below ${fmt(q.v0)} ${esc(q.unit)} are not raised.`
        : `No 3D surface: ${q.present ? "values stay below the lowest map level." : "the nuclide was not detected."}`;
    $("legend").innerHTML = legendHTML(q, enc);
    // right column
    const pc = $("peaks");
    if (nuc) {
      const absent = nuclideQs.filter(x => !x.present);
      pc.style.display = "";
      pc.innerHTML = `<h2>Hotspot attribution</h2>` + (doseQ.peaks.length ? doseQ.peaks.map((p, n) => {
        const sub = p.nuclides?.length ? p.nuclides.map(x => `${esc(x.name)} ${fmt(x.excess_cps)} counts/s (z ${fmt(x.z)})`).join("<br>") : "no detected nuclide significant here";
        return `<button class="pk" data-n="${n}"><span class="ix" style="background:${cssRGB(binOf(doseQ, p.value).rgba)}">${p.rank}</span><span><span class="v">${fmt(p.value)} ${esc(doseQ.unit)}</span><br><span class="s">${sub}</span></span></button>`;
      }).join("") : `<div class="pk-note">No hotspot reaches the lowest isoline level.</div>`)
        + (absent.length ? `<div class="absent">Not detected: ${absent.map(x => esc(x.name)).join(", ")}. No beam reaches these layers.</div>` : "")
        + `<div class="pk-note">Net count rate at the hotspot (σ-smoothed map); a nuclide counts when its significance z ≥ ${fmt(nuclideQs[0]?.verdict?.threshold_z)}.</div>`;
      for (const b of pc.querySelectorAll(".pk")) b.onclick = () => { userActed(); flyToPeak(doseQ.peaks[+b.dataset.n], doseQ); };
    } else if (q.peaks.length) {
      pc.style.display = "";
      pc.innerHTML = `<h2>Hotspots: ${esc(q.isNuclide ? q.name : q.name.toLowerCase())}</h2>` + q.peaks.map((p, n) => {
        const sub = !q.isNuclide && p.nuclides?.length ? p.nuclides.map(x => `${esc(x.name)} ${fmt(x.excess_cps, 2)} counts/s`).join(" · ") : `E ${p.easting.toFixed(0)} · N ${p.northing.toFixed(0)}`;
        return `<button class="pk" data-n="${n}"><span class="ix" style="background:${cssRGB(binOf(q, p.value).rgba)}">${p.rank ?? n + 1}</span><span><span class="v">${fmt(p.value)} ${esc(q.unit)}</span><br><span class="s">${sub}</span></span></button>`;
      }).join("") + `<div class="pk-note">${q.isNuclide ? "Peaks of the smoothed net count rate." : "Measured maxima; nuclides = detected nuclides significant at the peak."} Click to fly there.</div>`;
      for (const b of pc.querySelectorAll(".pk")) b.onclick = () => { userActed(); flyToPeak(q.peaks[+b.dataset.n], q); };
    } else pc.style.display = "none";
    $("notes").innerHTML = [
      nuc ? `<b>Planes</b> = maps of the same survey area, stacked for comparison. ${terrainNote}.${textureNote}`
        : `<b>Glass height</b> = selected value, log scale (axis at the SW corner), not terrain. ${terrainNote}.${textureNote}`,
      `Dose surface smoothed σ = ${fmt(doseQ.sigmaM || doseQ.smoothingM)} m for display; labels give measured maxima. Block sides are decorative. Dashed line = survey area.`,
      `Survey results, not a safety instrument.`,
      `<span class="attr">${esc(scene.attribution || "")}</span>`,
    ].map(x => `<p>${x}</p>`).join("");
  }

  // ---------------------------------------------------------------- camera
  const peakC = doseQ.peaks.length ? doseQ.peaks.reduce((a, p) => a.add(new THREE.Vector3(p.x, 0, p.z)), new THREE.Vector3()).divideScalar(doseQ.peaks.length) : new THREE.Vector3(sCx, 0, sCz);
  const centre = new THREE.Vector3(peakC.x * 0.4, -T * 0.45, peakC.z * 0.4);
  const presets = {
    hero: { az: 0.5, el: 0.5, r: 1.9, t: centre },
    top: { az: 0.0, el: 1.3, r: 2.0, t: new THREE.Vector3(0, 0, 0) },
    low: { az: -0.7, el: 0.26, r: 1.45, t: new THREE.Vector3(0, TARGET_H * 0.25, 0) },
    close: { az: -0.7, el: 0.33, r: 0.85, t: new THREE.Vector3(peakC.x, TARGET_H * 0.3, peakC.z) },
    nuclides: { az: 0.62, el: 0.36, r: 2.25, t: new THREE.Vector3(sCx * 0.5, (hMax + stackTopY) * 0.42, sCz * 0.5) },
  };
  // narrower than 16:10 (iPad, portrait): step back so the side panels do not cover the model
  const fitK = () => clamp(1.6 / (window.innerWidth / Math.max(1, window.innerHeight)), 1, 2.2);
  const camFrom = ({ az, el, r: r0, t }, r = r0 * fitK()) => ({ pos: new THREE.Vector3(t.x + r * span * Math.cos(el) * Math.sin(az), t.y + r * span * Math.sin(el), t.z + r * span * Math.cos(el) * Math.cos(az)), target: t.clone() });
  let fly = null;
  function flyTo(c, dur = 1.6) { if (STILL) { camera.position.copy(c.pos); controls.target.copy(c.target); return; } fly = { from: { pos: camera.position.clone(), target: controls.target.clone() }, to: c, t: 0, dur }; }
  function flyToPeak(p, q) {
    const t = new THREE.Vector3(p.x, ui.mode === "nuclides" ? stackTopY * 0.4 : peakApex(q, p) * 0.55, p.z);
    const dir = camera.position.clone().sub(controls.target).setY(0).normalize();
    const dist = ui.mode === "nuclides" ? span * 0.9 : span * 0.5;
    flyTo({ pos: t.clone().add(dir.multiplyScalar(dist)).add(new THREE.Vector3(0, span * 0.32, 0)), target: t });
  }
  let viewShiftY = 0;
  function resize() {
    const w = window.innerWidth, h = window.innerHeight;
    renderer.setSize(w, h); labelRenderer.setSize(w, h);
    camera.aspect = w / h;
    const shift = w > 900 && ui.mode !== "story" ? Math.min(60, w * 0.04) : 0;
    camera.setViewOffset(w, h, -shift, viewShiftY * h, w, h);
    camera.updateProjectionMatrix();
  }
  window.addEventListener("resize", resize);

  // ---------------------------------------------------------------- explore: layer morph
  let grow = 0, growTarget = 1, pendingQ = null;
  function select(q) {
    if (ui.q === q && !pendingQ) return;
    if (STILL) { commit(q); return; }
    pendingQ = q; growTarget = 0; markList();
  }
  function commit(q) {
    ui.q = q; pendingQ = null;
    setUniforms(q); buildAxis(q); buildPeaks(q); buildND(q);
    overlayMat.map = q.tex; overlayMat.needsUpdate = true;
    growTarget = 1;
    renderPanels();
  }

  // ---------------------------------------------------------------- nuclides: explode and focus
  let expansion = 0, expansionTarget = 1;
  function setExpansion(v, animate = !STILL) { expansionTarget = clamp01(v); if (!animate) expansion = expansionTarget; $("spread").value = String(expansionTarget); $("explode").textContent = expansionTarget > 0.5 ? "Collapse onto terrain" : "Explode layers"; }
  function focusPlane(i) {
    ui.focus = i;
    if (i >= 0) {
      const pl = planes[i], y = lerp(pl.collapsedY, pl.explodedY, ease(expansion));
      const dir = camera.position.clone().sub(controls.target).setY(0).normalize();
      if (!isFinite(dir.x)) dir.set(0.6, 0, 0.8);
      const t = new THREE.Vector3(sCx, y, sCz);
      flyTo({ pos: t.clone().add(dir.multiplyScalar(span * 0.95)).add(new THREE.Vector3(0, span * 0.62, 0)), target: t });
    } else flyTo(camFrom(presets.nuclides));
    renderPanels();
  }
  $("explode").onclick = () => { userActed(); setExpansion(expansionTarget > 0.5 ? 0 : 1); };
  $("spread").oninput = e => { userActed(); setExpansion(Number(e.target.value), false); };
  $("overview").onclick = () => { userActed(); focusPlane(-1); };

  // ---------------------------------------------------------------- story
  const detected = nuclideQs.filter(q => q.present), absent = nuclideQs.filter(q => !q.present);
  const reachedC = isoContours.filter(c => c.reached && c.rings?.length), unreachedC = isoContours.filter(c => !c.reached || !c.rings?.length);
  const doseMedian = median(doseQ.raw);
  const background = (scene.thresholds || []).find(t => t.kind === "background");
  const peaks = doseQ.peaks, lowestIso = isoContours.length ? Math.min(...isoContours.map(c => c.level)) : null;
  const attributionText = () => {
    if (!peaks.length) return "";
    const groups = new Map();
    for (const p of peaks) { const k = p.nuclides?.length ? p.nuclides.map(n => n.name).join(" + ") : "no detected nuclide"; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(p.rank); }
    return [...groups].map(([k, ranks]) => `hotspot${ranks.length > 1 ? "s" : ""} ${list(ranks.map(String))}: ${k}`).join("; ");
  };
  const unitD = doseQ.unit;
  const chapters = [
    { short: "The site", dur: 9, kicker: "Chapter 1 of 5 · the site",
      title: `${survey.shape ? `${survey.shape[1]} × ${survey.shape[0]}` : ""} measurement points, ${fmt(step[0])} m apart`,
      body: `${measured.toLocaleString("en-US")} gamma spectra over ${fmt(sW, 3)} × ${fmt(sD, 3)} m (${scene.crs}). ${scene.terrain?.flat ? "No terrain model was available, so the ground is flat." : `Terrain at true scale, ${fmt(relief?.[0], 4)}–${fmt(relief?.[1], 4)} m above sea level.`}`,
      badge: scene.terrain?.flat ? "Flat ground: no terrain model available" : `<b>Terrain</b> at true scale 1×, relief ${fmt(relief[1] - relief[0], 2)} m`,
      cam: [{ az: -0.75, el: 0.72, r: 2.15 }, { az: -0.15, el: 0.6, r: 1.85 }], ty: 0 },
    { short: "Dose rate", dur: 10, kicker: "Chapter 2 of 5 · dose rate",
      title: `Up to ${fmt(doseQ.max)} ${unitD} at ${peaks.length || "no"} hotspot${peaks.length === 1 ? "" : "s"}`,
      body: `The survey median is ${fmt(doseMedian)} ${unitD}${background ? `; natural background is typically below ${fmt(background.value)} ${unitD}` : ""}. ${peaks.length ? `Hotspots are peaks above ${fmt(lowestIso)} ${unitD}: ${peaks.map(p => `${fmt(p.value)}`).join(", ")} ${unitD}.` : ""}`,
      badge: `<b>Height of the glass</b> = dose rate on a log scale, not terrain`,
      cam: [{ az: 0.05, el: 0.52, r: 1.55 }, { az: 0.55, el: 0.42, r: 1.3 }], ty: TARGET_H * 0.25 },
    { short: "Isolines", dur: 10, kicker: "Chapter 3 of 5 · isolines",
      title: `${reachedC.length} of ${isoContours.length} dose levels reached`,
      body: `Contours at ${list(reachedC.map(c => fmt(c.level)))} ${unitD} are drawn on the ground${unreachedC.length ? `; ${list(unreachedC.map(c => fmt(c.level)))} ${unitD} ${unreachedC.length === 1 ? "is" : "are"} not reached anywhere` : ""}. They come from the pipeline, computed on the measured grid.`,
      badge: `<b>Isolines</b> on the ground · glass height = dose rate, log scale`,
      cam: [{ az: 0.6, el: 0.95, r: 1.35 }, { az: 0.15, el: 1.05, r: 1.25 }], ty: 0 },
    { short: "Nuclides", dur: 12, kicker: "Chapter 4 of 5 · nuclides",
      title: detected.length ? `${list(detected.map(q => q.name))} detected${absent.length ? `, ${list(absent.map(q => q.name))} not` : ""}` : "No candidate nuclide detected",
      body: `${attributionText() ? `By hotspot, ${attributionText()}. ` : ""}${absent.length ? `${list(absent.map(q => q.name))} ${absent.length === 1 ? "stays" : "stay"} below the detection threshold: noise only, no beam reaches ${absent.length === 1 ? "its layer" : "their layers"}.` : ""}`,
      badge: `<b>Vertical offsets</b> separate the layers; they are not elevation`,
      cam: [{ az: -0.55, el: 0.3, r: 2.3 }, { az: 0.5, el: 0.34, r: 2.2 }], ty: (hMax + stackTopY) * 0.45 },
    { short: "Overview", dur: 11, kicker: "Chapter 5 of 5 · overview",
      title: peaks.length ? `Highest hotspot ${fmt(peaks[0].value)} ${unitD}${peaks[0].nuclides?.length ? `, ${peaks[0].nuclides.map(n => n.name).join(" + ")}` : ""}` : `Highest dose rate ${fmt(doseQ.max)} ${unitD}`,
      body: `All layers sit in their surveyed position (${scene.crs}) on terrain at true scale. These are survey results for orientation, not a safety instrument.`,
      badge: `<b>Glass height</b> = dose rate, log scale · terrain 1×`,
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
    const s = { i, f, pose, grow: 0, drape: 0, sweep: null, pointsAlpha: 0, iso: isoLevelsDrawn.map(() => 0), isoOn: false, axis: false, peaks: false, expansion: 0, stack: false, beams: false };
    if (i === 0) { s.sweep = ease(clamp01(f / 0.8)); s.pointsAlpha = 1; }
    if (i === 1) { s.pointsAlpha = 1 - clamp01(f / 0.2); s.sweep = 1; s.grow = ease(clamp01((f - 0.08) / 0.5)); s.drape = 0.38 * ease(clamp01(f / 0.3)); s.axis = s.grow > 0.95; s.peaks = f > 0.62; }
    if (i === 2) { s.grow = 1; s.drape = 0.38; s.isoOn = true; s.iso = isoLevelsDrawn.map((_, k) => ease(clamp01((f - 0.06 - k * 0.12) / 0.32))); s.axis = true; s.peaks = true; }
    if (i === 3) { s.grow = 1 - ease(clamp01(f / 0.16)); s.drape = 0.38 * (1 - ease(clamp01(f / 0.16))); s.isoOn = true; s.iso = s.iso.map(() => 1);
      s.expansion = ease(clamp01((f - 0.14) / 0.4)); s.stack = true; s.beams = s.expansion > 0.55; }
    if (i === 4) { s.expansion = 1 - ease(clamp01(f / 0.22)); s.stack = f < 0.22; s.grow = ease(clamp01((f - 0.18) / 0.35)); s.drape = 0.38 * ease(clamp01((f - 0.18) / 0.3));
      s.isoOn = true; s.iso = s.iso.map(() => 1); s.axis = s.grow > 0.95; s.peaks = f > 0.5; }
    return s;
  }
  // HUD
  const rail = $("rail");
  chapters.forEach((c, i) => {
    const b = document.createElement("button"); b.innerHTML = `<span>${i + 1}</span>${esc(c.short)}<i><b></b></i>`;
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
      side.innerHTML = `<h3>Nuclide verdicts</h3>` + stackOrder.filter(q => q.isNuclide).map(q => `<div class="q${q.present ? "" : " nd"}" style="cursor:default"><span class="dot" style="background:${q.present ? cssRGB(accentOf(q)) : "transparent"};${q.present ? "" : "border:1px dashed #6b7280"}"></span><span class="nm">${esc(q.name)}<span class="sub">score ${fmt(q.verdict?.score)}${q.verdict?.threshold_z != null ? ` (threshold ${fmt(q.verdict.threshold_z)})` : ""}</span></span>${verdictChip(q)}</div>`).join("");
    } else if (s.i === 0) {
      side.innerHTML = `<h3>Survey</h3><div class="bins">${[["grid step", `${fmt(step[0])} m`], ["points", measured.toLocaleString("en-US")], ["area", `${fmt(sW, 3)} × ${fmt(sD, 3)} m`], ["detector height", survey.detector_height_m != null ? `${fmt(survey.detector_height_m)} m` : "–"], ["CRS", scene.crs || "–"]].map(([a, b]) => `<div class="bin" style="grid-template-columns:110px 1fr"><span style="color:var(--muted)">${a}</span><span>${esc(b)}</span></div>`).join("")}</div>`;
    } else {
      const bins = doseQ.bins.slice().reverse().map(b => `<div class="bin${b.low == null || doseQ.max >= b.low ? "" : " off"}"><i style="background:${cssRGBA(b.rgba, 1)}"></i><span>${b.low == null ? `< ${fmt(b.high)}` : b.high == null ? `≥ ${fmt(b.low)}` : `${fmt(b.low)} – ${fmt(b.high)}`}</span></div>`).join("");
      side.innerHTML = `<h3>${esc(doseQ.name)} (${esc(unitD)})</h3><div class="bins">${bins}</div>`;
    }
  }

  // ---------------------------------------------------------------- applying a visual state
  function applyCommon(v) {
    // v: {q, grow, drape, isoOn, iso, axis, peaks, nd, points, sweep, pointsAlpha, expansion, stack, beams}
    applyDome(v.q, ease(clamp01(v.grow)));
    dome.visible = v.grow > 0.002 && v.q.show3d;
    setVis(axisGroup, !!v.axis && dome.visible);
    overlay.visible = v.drape > 0.003 && !!v.q.tex; overlayMat.opacity = v.drape;
    setVis(isoGroup, !!v.isoOn);
    if (v.isoOn) drawIso(v.iso);
    for (const L of peakLabels) L.o.position.y = peakApex(v.q, L.p, ease(clamp01(v.grow)));
    for (const o of peakGroup.children) if (o.isSprite) { const L = peakLabels.find(l => l.p.x === o.position.x && l.p.z === o.position.z); if (L) o.position.y = L.o.position.y; }
    if (peakGroup.visible !== !!v.peaks) setVis(peakGroup, !!v.peaks);
    setVis(ndGroup, !!v.nd);
    points.visible = v.pointsAlpha > 0.003;
    pointMat.uniforms.uAlpha.value = v.pointsAlpha;
    pointMat.uniforms.uSweep.value = v.sweep == null ? 1e9 : lerp(sx0 - span * 0.05, sx1 + span * 0.08, v.sweep);
    // stack
    const e = ease(clamp01(v.expansion));
    setVis(stackGroup, !!v.stack);
    const labelsOn = e > 0.35;
    for (const pl of planes) {
      pl.group.position.y = lerp(pl.collapsedY, pl.explodedY, e);
      const dim = v.focus != null && v.focus >= 0 && v.focus !== pl.i;
      pl.dataMat.opacity = (pl.nd ? 0.75 : 1) * (dim ? 0.22 : 1) * (v.stack ? 1 : 0);
      pl.glassMat.opacity = (pl.nd ? 0.16 : 0.22) * (dim ? 0.4 : 1);
      pl.rimMat.opacity = (pl.nd ? 0.6 : 0.95) * (dim ? 0.35 : 1);
      const on = v.stack && (labelsOn || pl.i === 0);
      pl.label.visible = on; pl.label.element.style.display = on ? "" : "none";
      pl.label.element.classList.toggle("dim", dim);
    }
    setVis(beamGroup, !!v.beams && !!v.stack);
    for (const b of beams) {
      const top = b.topPlane ? b.topPlane.group.position.y : b.ground, h = Math.max(0.01, top - b.ground);
      for (const m of [b.core, b.glow]) { m.scale.y = h; m.position.set(b.p.x, b.ground + h / 2, b.p.z); }
    }
  }

  function explorePose() { return camFrom(presets[SHOT] || presets.hero); }
  function setMode(mode, opts = {}) {
    const prev = ui.mode; ui.mode = mode;
    document.body.classList.toggle("story", mode === "story");
    document.body.classList.toggle("nuclides", mode === "nuclides");
    for (const b of $("modes").children) b.classList.toggle("on", b.dataset.mode === mode);
    $("stackbar").classList.toggle("hidden", mode !== "nuclides");
    controls.enabled = mode !== "story";
    viewShiftY = mode === "story" ? 0.06 : 0;
    resize();
    $("tip").style.display = "none";
    if (mode === "story") {
      shownChapter = -1;
      story.playing = !STILL && !opts.paused;
    } else {
      if (prev === "story") { // keep the current story camera as the starting view
        controls.target.copy(storyTarget);
      }
      if (mode === "nuclides") { setExpansion(opts.expansion ?? 1, !STILL && prev != null); if (!opts.keepCamera) flyTo(camFrom(presets.nuclides), prev ? 1.8 : 0.001); }
      else if (prev === "nuclides" && !opts.keepCamera) flyTo(explorePose(), 1.6);
      renderList(); renderPanels();
    }
  }
  for (const b of $("modes").children) b.onclick = () => { userActed(); if (ui.mode !== b.dataset.mode) setMode(b.dataset.mode); };

  // ---------------------------------------------------------------- interaction
  controls.addEventListener("start", () => { fly = null; userActed(); });
  window.addEventListener("keydown", e => {
    if (e.target.tagName === "INPUT" || e.metaKey || e.ctrlKey || e.altKey) return;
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
    if (ui.mode === "nuclides") {
      if (k === "c") setExpansion(expansionTarget > 0.5 ? 0 : 1);
      if (k === "o") focusPlane(-1);
      const n = parseInt(e.key, 10);
      if (n >= 1 && n <= planes.length) { userActed(); focusPlane(stackOrder.length - n); }
      return;
    }
    const n = parseInt(e.key, 10);
    if (n >= 1 && n <= quantities.length) { select(quantities[n - 1]); userActed(); }
    if (k === "t") { ui.spin = !ui.spin; userHold = false; renderPanels(); }
    if (k === "r") flyTo(camFrom(presets.hero));
    if (k === "p") flyTo(camFrom(presets.top));
  });
  // click a plane to focus (Nuclides)
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  let downAt = null;
  renderer.domElement.addEventListener("pointerdown", e => { downAt = [e.clientX, e.clientY]; });
  renderer.domElement.addEventListener("pointerup", e => {
    if (ui.mode !== "nuclides" || !downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 5) return;
    ndc.set((e.clientX / window.innerWidth) * 2 - 1, -(e.clientY / window.innerHeight) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    const hit = ray.intersectObjects(planes.map(p => p.group.children[1]), false)[0];
    focusPlane(hit ? hit.object.userData.plane : -1);
  });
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
    const hit = ray.intersectObject(terrain, false)[0];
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
  const mode0 = ["explore", "nuclides", "story"].includes(MODE_PARAM) ? MODE_PARAM : "explore";
  if (mode0 === "nuclides") {
    const spread = params.has("spread") ? clamp01(Number(params.get("spread"))) : 1;
    setMode("nuclides", { expansion: spread });
    expansion = expansionTarget;
    const f = params.get("focus");
    const fi = f ? stackOrder.findIndex(q => q.name === f) : -1;
    if (fi >= 0) { ui.focus = fi; const c = (() => { const pl = planes[fi], y = lerp(pl.collapsedY, pl.explodedY, ease(expansion)), t = new THREE.Vector3(sCx, y, sCz);
      return { pos: t.clone().add(new THREE.Vector3(0.6, 0, 0.8).multiplyScalar(span * 0.95)).add(new THREE.Vector3(0, span * 0.62, 0)), target: t }; })();
      camera.position.copy(c.pos); controls.target.copy(c.target); renderPanels(); }
    else { const c = camFrom(presets.nuclides); camera.position.copy(c.pos); controls.target.copy(c.target); }
  } else if (mode0 === "story") {
    story.t = T_PARAM != null ? clamp((CHAPTER_PARAM ? chapters[Math.min(CHAPTER_PARAM, chapters.length) - 1].start : 0) + T_PARAM, 0, STORY_LEN - 1e-3)
      : CHAPTER_PARAM ? chapters[Math.min(CHAPTER_PARAM, chapters.length) - 1].start : 0;
    setMode("story", { paused: T_PARAM != null });
  } else {
    setMode("explore");
    const c = explorePose();
    if (!STILL && !REDUCED) c.pos.sub(c.target).multiplyScalar(1.35).add(c.target).add(new THREE.Vector3(0, span * 0.25, 0));
    camera.position.copy(c.pos); controls.target.copy(c.target);
    if (!STILL && !REDUCED) flyTo(explorePose(), 3.2);
  }
  if (STILL || REDUCED) grow = 1;

  const clock = new THREE.Clock();
  let frames = 0;
  function renderStory(t) {
    const s = storyVisuals(t);
    const tgt = new THREE.Vector3(focusXZ.x, s.pose.ty, focusXZ.z);
    const c = camFrom({ az: s.pose.az, el: s.pose.el, r: s.pose.r, t: tgt });
    camera.position.copy(c.pos); camera.lookAt(tgt); storyTarget.copy(tgt);
    applyCommon({ q: doseQ, grow: s.grow, drape: s.drape, isoOn: s.isoOn, iso: s.iso, axis: s.axis, peaks: s.peaks, nd: false,
      sweep: s.sweep, pointsAlpha: s.pointsAlpha, expansion: s.expansion, stack: s.stack, beams: s.beams, focus: -1 });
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
        expansion = Math.max(0, expansion - dt * 1.4);
      } else {
        grow = Math.max(0, grow - dt * 1.8);
        expansion = expansionTarget > expansion ? Math.min(expansionTarget, expansion + dt * 0.7) : Math.max(expansionTarget, expansion - dt * 0.9);
      }
      if (STILL) { expansion = ui.mode === "nuclides" ? expansionTarget : 0; grow = ui.mode === "explore" ? 1 : 0; }
      const ex = ui.mode === "explore", q = ui.q;
      applyCommon({ q, grow: ex && ui.glass ? grow : ex ? 0 : grow, drape: ex ? (ui.drape ? (ui.glass && q.show3d ? 0.38 : 0.8) : 0) : 0,
        isoOn: ui.iso && (q === doseQ || !ex), iso: [], axis: ex && ui.glass && grow > 0.95, peaks: ex && ui.peaks && grow > 0.97, nd: ex && !q.show3d,
        sweep: null, pointsAlpha: ex && ui.points ? 1 : 0, expansion, stack: !ex || expansion > 0.01, beams: !ex && expansion > 0.5, focus: ex ? -1 : ui.focus });
      if (fly) {
        fly.t += dt / fly.dur; const k = ease(Math.min(1, fly.t));
        camera.position.lerpVectors(fly.from.pos, fly.to.pos, k); controls.target.lerpVectors(fly.from.target, fly.to.target, k);
        if (fly.t >= 1) fly = null;
      }
      controls.autoRotate = ex && ui.spin && !userHold && !fly;
      controls.update();
      updateHover();
    }
    declutter();
    renderer.render(world, camera);
    labelRenderer.render(world, camera);
    if (++frames === 4) { if (STILL) status.style.transition = "none"; status.classList.add("gone"); window.__viewerReady = true; }
  }
  renderer.setAnimationLoop(frame);
  window.hotspotsViewer = {
    scene: world, camera, renderer, controls, quantities, select, setMode, focusPlane, setExpansion,
    story: { chapters: chapters.map(c => ({ title: c.title, start: c.start, duration: c.dur })), duration: STORY_LEN,
      renderAt(t) { story.playing = false; story.t = clamp(t, 0, STORY_LEN - 1e-3); if (ui.mode !== "story") setMode("story", { paused: true }); renderStory(story.t); declutter(); renderer.render(world, camera); labelRenderer.render(world, camera); declutter(); labelRenderer.render(world, camera); } },
  };

  // ---------------------------------------------------------------- textures that depend on the data
  function layerTexture(q, nd) {
    const aspect = sW / sD, CW = aspect >= 1 ? 768 : Math.round(768 * aspect), CH = aspect >= 1 ? Math.round(768 / aspect) : 768;
    const [c, g] = canvas(CW, CH);
    const img = g.createImageData(CW, CH), d = img.data, idxs = new Int16Array(CW * CH).fill(-1);
    const noise = q.verdict?.noise_cps || 1;
    for (let py = 0; py < CH; py++) for (let px = 0; px < CW; px++) {
      const x = sx0 + (px + 0.5) / CW * sW, z = sz0 + (py + 0.5) / CH * sD; // canvas top row = north
      const v = sampleQ(q, q.smooth, x, z), o = (py * CW + px) * 4;
      d[o] = 22; d[o + 1] = 26; d[o + 2] = 34; d[o + 3] = 60;
      if (!isFinite(v)) continue;
      if (nd) { const a = clamp01(Math.abs(v / noise) / 5); const l = v > 0 ? 170 : 90; d[o] = lerp(d[o], l, a); d[o + 1] = lerp(d[o + 1], l + 6, a); d[o + 2] = lerp(d[o + 2], l + 16, a); d[o + 3] = 60 + a * 90; continue; }
      let bi = 0; for (let k = 0; k < q.bins.length; k++) if (q.bins[k].low == null || v >= q.bins[k].low) bi = k;
      idxs[py * CW + px] = bi;
      const rgba = q.bins[bi].rgba; if (!rgba[3]) continue;
      const a = Math.min(1, rgba[3] / 255 * 1.15);
      d[o] = lerp(d[o], rgba[0], a); d[o + 1] = lerp(d[o + 1], rgba[1], a); d[o + 2] = lerp(d[o + 2], rgba[2], a); d[o + 3] = Math.max(d[o + 3], a * 255);
    }
    if (!nd) for (let py = 0; py < CH - 1; py++) for (let px = 0; px < CW - 1; px++) { // bin edges as thin light lines
      const k = py * CW + px, b = idxs[k];
      if (b < 0 || (idxs[k + 1] === b && idxs[k + CW] === b) || idxs[k + 1] < 0 || idxs[k + CW] < 0) continue;
      const o = k * 4; d[o] = 245; d[o + 1] = 245; d[o + 2] = 245; d[o + 3] = 235;
    }
    g.putImageData(img, 0, 0);
    g.strokeStyle = nd ? "rgba(160,170,185,0.14)" : "rgba(255,255,255,0.07)"; g.lineWidth = 1;
    for (let k = 1; k < 10; k++) { g.beginPath(); g.moveTo(k * CW / 10, 0); g.lineTo(k * CW / 10, CH); g.moveTo(0, k * CH / 10); g.lineTo(CW, k * CH / 10); g.stroke(); }
    if (nd) {
      g.strokeStyle = "rgba(170,180,195,0.16)";
      for (let k = -CH; k < CW + CH; k += 26) { g.beginPath(); g.moveTo(k, 0); g.lineTo(k + CH, CH); g.stroke(); }
      g.font = `700 ${Math.round(CH * 0.05)}px "Inter","Segoe UI",system-ui,sans-serif`; g.fillStyle = "rgba(220,226,235,0.6)"; g.textBaseline = "bottom";
      g.fillText(`${q.name}: not detected, noise only`, CW * 0.03, CH * 0.97);
    }
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
    return t;
  }
}

// ---------------------------------------------------------------- procedural textures
function canvas(w, h) { const c = document.createElement("canvas"); c.width = w; c.height = h; return [c, c.getContext("2d")]; }

function makeStrataTexture() {
  const [c, g] = canvas(1024, 512);
  const W = c.width, H = c.height;
  let seed = 7; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647); // deterministic
  const bands = [[0.0, "#2a2117"], [0.035, "#47331f"], [0.15, "#6e4f33"], [0.33, "#8a7258"], [0.45, "#94704b"], [0.70, "#5b5650"], [1.01, "#000"]];
  const wave = (x, k) => Math.sin((x / W) * Math.PI * 2 * (2 + k) + k * 1.7) * 6 + Math.sin((x / W) * Math.PI * 2 * (5 + k * 2) + k) * 3;
  for (let x = 0; x < W; x++) for (let b = 0; b < bands.length - 1; b++) {
    const y0 = b === 0 ? 0 : bands[b][0] * H + wave(x, b), y1 = bands[b + 1][0] * H + (b + 1 < bands.length - 1 ? wave(x, b + 1) : 0);
    g.fillStyle = bands[b][1]; g.fillRect(x, y0, 1, y1 - y0 + 1);
  }
  for (let i = 0; i < 14000; i++) { const x = rnd() * W, y = rnd() * H, a = rnd() * 0.12; g.fillStyle = rnd() > 0.5 ? `rgba(255,240,220,${a})` : `rgba(0,0,0,${a * 1.4})`; g.fillRect(x, y, 1 + rnd() * 1.5, 1 + rnd() * 1.5); }
  for (let i = 0; i < 260; i++) { const x = rnd() * W, y = H * (0.34 + rnd() * 0.1), r = 1.5 + rnd() * 3.5; g.fillStyle = `rgba(${170 + rnd() * 50},${160 + rnd() * 40},${140 + rnd() * 40},0.75)`; g.beginPath(); g.ellipse(x, y, r * 1.3, r, rnd() * 3, 0, 7); g.fill(); }
  const grd = g.createLinearGradient(0, 0, 0, H);
  grd.addColorStop(0, "rgba(0,0,0,0)"); grd.addColorStop(0.75, "rgba(0,0,0,0.1)"); grd.addColorStop(1, "rgba(0,0,0,0.5)");
  g.fillStyle = grd; g.fillRect(0, 0, W, H);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.flipY = false;
  return t;
}

function textPlate(w, h, [left, mid, right]) {
  const px = 2048, py = Math.max(32, Math.round(px * h / w));
  const [c, g] = canvas(px, py);
  const fs = Math.round(py * 0.36), pad = py * 0.8;
  g.font = `600 ${fs}px "Inter","Segoe UI",system-ui,sans-serif`; g.textBaseline = "middle"; g.fillStyle = "rgba(205,210,220,0.78)";
  if (g.letterSpacing !== undefined) g.letterSpacing = `${fs * 0.06}px`;
  g.textAlign = "left"; g.fillText(left, pad, py / 2);
  g.textAlign = "center"; g.fillText(mid, px / 2, py / 2);
  g.textAlign = "right"; g.font = `500 ${fs}px "Inter","Segoe UI",system-ui,sans-serif`; g.fillText(right, px - pad, py / 2);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  return t;
}

function scaleBarTexture(L) {
  const [c, g] = canvas(1024, 256);
  const x0 = 1024 * (0.15 / 1.3), x1 = 1024 * (1.15 / 1.3), y = 150, h = 26;
  for (let i = 0; i < 4; i++) { g.fillStyle = i % 2 ? "rgba(30,30,32,1)" : "rgba(235,236,240,0.92)"; g.fillRect(x0 + (x1 - x0) * i / 4, y, (x1 - x0) / 4, h); }
  g.strokeStyle = "rgba(235,236,240,0.92)"; g.lineWidth = 3; g.strokeRect(x0, y, x1 - x0, h);
  g.fillStyle = "rgba(235,236,240,0.92)"; g.font = `700 70px "Inter",system-ui,sans-serif`; g.textAlign = "center"; g.textBaseline = "bottom";
  g.fillText("0", x0, y - 12); g.fillText(`${L} m`, x1, y - 12); g.fillText(`${L / 2}`, (x0 + x1) / 2, y - 12);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  return t;
}

function northTexture() {
  const [c, g] = canvas(256, 256);
  g.strokeStyle = "rgba(235,236,240,0.85)"; g.lineWidth = 5; g.beginPath(); g.arc(128, 140, 92, 0, 7); g.stroke();
  g.fillStyle = "rgba(255,209,102,0.95)"; g.beginPath(); g.moveTo(128, 58); g.lineTo(160, 170); g.lineTo(128, 150); g.lineTo(96, 170); g.closePath(); g.fill();
  g.fillStyle = "rgba(235,236,240,0.95)"; g.font = `800 56px "Inter",system-ui,sans-serif`; g.textAlign = "center"; g.textBaseline = "middle";
  g.fillText("N", 128, 30);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  return t;
}

function floorTexture() {
  const [c, g] = canvas(1024, 1024);
  const grd = g.createRadialGradient(512, 512, 0, 512, 512, 512);
  grd.addColorStop(0, "#3a3d44"); grd.addColorStop(0.12, "#2a2c31"); grd.addColorStop(0.45, "#141519"); grd.addColorStop(1, "#0c0d10");
  g.fillStyle = grd; g.fillRect(0, 0, 1024, 1024);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function contactShadowTexture() {
  const [c, g] = canvas(512, 512);
  g.filter = "blur(22px)"; g.fillStyle = "rgba(0,0,0,0.85)";
  const m = 512 * (0.175 / 1.35) + 8;
  g.fillRect(m, m, 512 - 2 * m, 512 - 2 * m); g.filter = "none";
  return new THREE.CanvasTexture(c);
}

function radialTexture() {
  const [c, g] = canvas(256, 256);
  const grd = g.createRadialGradient(128, 128, 0, 128, 128, 128);
  grd.addColorStop(0, "rgba(255,255,255,1)"); grd.addColorStop(0.18, "rgba(255,255,255,0.65)"); grd.addColorStop(0.5, "rgba(255,255,255,0.14)"); grd.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = grd; g.fillRect(0, 0, 256, 256);
  return new THREE.CanvasTexture(c);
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
