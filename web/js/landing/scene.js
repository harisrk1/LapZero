// The landing page's 3D world: one driver's real lap-time trace, built as a
// glowing ribbon you ride by scrolling. Height = lap time (higher = slower).
// Three.js is the only 3D dependency (vendored in /vendor, no build step).

import * as THREE from "three";

const BG = 0x05070a;
const RED = new THREE.Color("#ff3355");
const AMBER = new THREE.Color("#ffb224");
const DIM = new THREE.Color("#94404f");
const WHITE = new THREE.Color("#f4f7fa");
const SPACING = 2.2;          // world units per lap along x
const CAMERA_FOLLOW = 9;      // 1/s: camera catches up with the scroll in ~0.3 s
const FOG_FAR = 210;          // world units: far enough that the hero sees the whole race

/** Map a lap time to a height: log-scaled so a 1 s change reads, and a safety car spikes. */
function heightFor(t, base) {
  const d = t - base;
  return Math.sign(d) * Math.log1p(Math.abs(d)) * 2.1;
}

const ribbonVert = /* glsl */`
  varying float vU; varying float vDepth;
  void main() {
    vU = uv.x;
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    vDepth = -mv.z;
    gl_Position = projectionMatrix * mv;
  }`;

const ribbonFrag = /* glsl */`
  uniform float uProgress; uniform float uReveal; uniform float uScA; uniform float uScB;
  uniform vec3 uPast; uniform vec3 uFuture; uniform vec3 uSc; uniform vec3 uBg;
  uniform float uOpacity; uniform float uFogNear; uniform float uFogFar; uniform float uHead;
  varying float vU; varying float vDepth;
  void main() {
    if (vU > uReveal) discard;
    float past = step(vU, uProgress);
    vec3 col = mix(uFuture, uPast, past);
    float inSc = step(uScA, vU) * step(vU, uScB);
    col = mix(col, uSc, inSc * (0.55 + 0.45 * past));
    float head = exp(-abs(vU - uProgress) * 140.0) * uHead;
    col += head * vec3(1.0, 0.85, 0.85);
    float fog = smoothstep(uFogNear, uFogFar, vDepth);
    gl_FragColor = vec4(mix(col, uBg, fog), uOpacity * (1.0 - fog * 0.85));
  }`;

function ribbonMaterial({ opacity = 1, additive = false, past = RED, future = DIM, head = 1 } = {}) {
  return new THREE.ShaderMaterial({
    vertexShader: ribbonVert, fragmentShader: ribbonFrag,
    transparent: opacity < 1 || additive, depthWrite: !additive,
    blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending,
    uniforms: {
      uProgress: { value: 0 }, uReveal: { value: 1 }, uScA: { value: 2 }, uScB: { value: 2 },
      uPast: { value: past.clone() }, uFuture: { value: future.clone() }, uSc: { value: AMBER.clone() },
      uBg: { value: new THREE.Color(BG) }, uOpacity: { value: opacity },
      uFogNear: { value: 40 }, uFogFar: { value: FOG_FAR }, uHead: { value: head },
    },
  });
}

function haloTexture() {
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d");
  const r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  r.addColorStop(0, "rgba(255,255,255,1)");
  r.addColorStop(0.2, "rgba(255,120,140,0.55)");
  r.addColorStop(1, "rgba(255,51,85,0)");
  g.fillStyle = r;
  g.fillRect(0, 0, 128, 128);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

/**
 * Build the scene.
 * data: { laps: [{lap, time}], sc: [firstLap, lastLap] | null, base: number,
 *         split: { fromLap, gains: {lap: seconds ahead} } }
 */
export function createScene(canvas, data, { reducedMotion = false } = {}) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: window.innerWidth >= 768, alpha: false, powerPreference: "high-performance" });
  renderer.setClearColor(BG, 1);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, window.innerWidth < 768 ? 1.5 : 1.75));
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(BG, 40, FOG_FAR);
  const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 400);

  // ---------------------------------------------------------------- the trace
  const n = data.laps.length;
  const pts = data.laps.map((l, i) => new THREE.Vector3(i * SPACING, heightFor(l.time, data.base), 0));
  const curve = new THREE.CatmullRomCurve3(pts, false, "centripetal");
  const small = window.innerWidth < 768;            // phones: lighter geometry, same look
  const segs = n * (small ? 8 : 14);
  const tubeGeo = new THREE.TubeGeometry(curve, segs, 0.085, small ? 6 : 10, false);
  const glowGeo = new THREE.TubeGeometry(curve, segs, 0.42, small ? 6 : 8, false);
  const core = new THREE.Mesh(tubeGeo, ribbonMaterial());
  const glow = new THREE.Mesh(glowGeo, ribbonMaterial({ opacity: 0.22, additive: true, future: new THREE.Color("#4d1120"), head: 0.6 }));
  scene.add(core, glow);

  // Lap -> arc-length fraction (the tube's uv.x runs along arc length).
  const divisions = segs * 2;
  const lengths = curve.getLengths(divisions);
  const total = lengths[lengths.length - 1];
  const lapU = pts.map((_, i) => lengths[Math.round((i / (n - 1)) * divisions)] / total);
  const uForLap = (lap) => {
    const x = Math.min(Math.max(lap - 1, 0), n - 1);
    const i = Math.floor(x), f = x - i;
    return i >= n - 1 ? 1 : lapU[i] + (lapU[i + 1] - lapU[i]) * f;
  };
  if (data.sc) {
    for (const m of [core.material, glow.material]) {
      m.uniforms.uScA.value = uForLap(data.sc[0] - 0.5);
      m.uniforms.uScB.value = uForLap(data.sc[1] + 0.5);
    }
  }

  // ---------------------------------------------------------------- the rewrite (split trace)
  let altCore = null, altGlow = null, altCurve = null;
  if (data.split) {
    const from = data.split.fromLap;
    const altPts = [];
    for (let i = from - 1; i < n; i++) {
      const lap = i + 1;
      const gain = data.split.gains[lap] ?? 0;
      altPts.push(new THREE.Vector3(i * SPACING, pts[i].y, -Math.max(gain, 0) * 0.42));
    }
    if (altPts.length > 3) {
      altCurve = new THREE.CatmullRomCurve3(altPts, false, "centripetal");
      altCore = new THREE.Mesh(new THREE.TubeGeometry(altCurve, altPts.length * 14, 0.07, 10, false),
        ribbonMaterial({ past: WHITE, future: WHITE, head: 0 }));
      altGlow = new THREE.Mesh(new THREE.TubeGeometry(altCurve, altPts.length * 14, 0.36, 8, false),
        ribbonMaterial({ opacity: 0.16, additive: true, past: WHITE, future: WHITE, head: 0 }));
      for (const m of [altCore.material, altGlow.material]) { m.uniforms.uProgress.value = 1; m.uniforms.uReveal.value = 0; }
      scene.add(altCore, altGlow);
    }
  }

  // ---------------------------------------------------------------- floor, safety car, car
  const grid = new THREE.GridHelper(600, 240, 0x34404e, 0x222b36);
  grid.position.set(n * SPACING * 0.5, -3.2, 0);
  grid.material.transparent = true;
  grid.material.opacity = 0.9;
  grid.renderOrder = -1;          // draw the floor first so it never darkens the glow layers
  scene.add(grid);

  let scBox = null;
  if (data.sc) {
    const x0 = (data.sc[0] - 1.5) * SPACING, x1 = (data.sc[1] - 0.5) * SPACING;
    // A curtain of amber light standing behind the neutralised laps.
    const tex = (() => {
      const c = document.createElement("canvas"); c.width = 4; c.height = 256;
      const g = c.getContext("2d"); const gr = g.createLinearGradient(0, 0, 0, 256);
      gr.addColorStop(0, "rgba(255,178,36,0)"); gr.addColorStop(0.55, "rgba(255,178,36,0.55)"); gr.addColorStop(1, "rgba(255,178,36,0.9)");
      g.fillStyle = gr; g.fillRect(0, 0, 4, 256);
      const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
    })();
    scBox = new THREE.Mesh(new THREE.PlaneGeometry(x1 - x0, 14),
      new THREE.MeshBasicMaterial({ map: tex, transparent: true, opacity: 0.0, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending }));
    scBox.position.set((x0 + x1) / 2, 3.8, -3.5);
    scene.add(scBox);
  }

  // The engineer's call, marked on the trace for the hero: a white point inside a ring.
  let marker = null;
  if (data.sc) {
    marker = new THREE.Group();
    const dot = new THREE.Mesh(new THREE.SphereGeometry(0.22, 20, 14), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true }));
    const ring = new THREE.Mesh(new THREE.RingGeometry(0.62, 0.7, 48), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.7, side: THREE.DoubleSide, depthWrite: false }));
    marker.add(dot, ring);
    scene.add(marker);
  }

  const car = new THREE.Mesh(new THREE.SphereGeometry(0.2, 24, 16), new THREE.MeshBasicMaterial({ color: 0xffffff }));
  const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: haloTexture(), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }));
  halo.scale.set(3.2, 3.2, 1);
  car.add(halo);
  scene.add(car);

  // ---------------------------------------------------------------- camera rig
  const camPos = new THREE.Vector3(), camLook = new THREE.Vector3();
  const curPos = new THREE.Vector3(-14, 7, 22), curLook = new THREE.Vector3(30, 2, -4);
  const tmp = new THREE.Vector3();
  let first = true;

  function lapPoint(lap) { return curve.getPointAt(uForLap(lap)); }

  /** Story state from the page: { lap, shot, reveal, sc } with shot in [0, 6]. */
  const futureCore = DIM.clone(), futureGlow = new THREE.Color("#4d1120");
  const RED_GLOW = new THREE.Color("#8a1a30");
  function setState({ lap, shot, reveal = 0, sc = 0, preview = 0 }) {
    const u = uForLap(lap);
    // Hero: the whole race glows as a preview; it dims to "not raced yet" once the ride starts.
    core.material.uniforms.uFuture.value.copy(futureCore).lerp(RED, preview * 0.85);
    glow.material.uniforms.uFuture.value.copy(futureGlow).lerp(RED_GLOW, preview);
    car.visible = preview < 0.5;
    if (marker) {
      marker.visible = preview > 0.02;
      marker.position.copy(lapPoint(data.sc[0] + 0.5));
      marker.lookAt(camera.position);
      marker.children.forEach((m) => { m.material.opacity = preview * (m.geometry.type === "RingGeometry" ? 0.7 : 1); });
    }
    for (const m of [core.material, glow.material]) m.uniforms.uProgress.value = u;
    car.position.copy(curve.getPointAt(u));
    if (altCore) for (const m of [altCore.material, altGlow.material]) m.uniforms.uReveal.value = reveal;
    if (scBox) scBox.material.opacity = 0.55 * sc;

    // Camera keyframes, blended by `shot` (fractional between neighbours).
    const C = car.position;
    const mid = lapPoint(44), end = lapPoint(n), hero = lapPoint(data.sc ? data.sc[0] : Math.round(n * 0.55));
    const keys = [
      // 0 hero: low, looking down the length of the trace to the horizon
      [[hero.x - 64 + C.x * 0.3, hero.y + 1.5, 20], [hero.x, hero.y - 1.5, -2]],
      // 1 race: chase the car
      [[C.x - 7.5, C.y + 3.4, 6.5], [C.x + 7, C.y + 0.3, -0.5]],
      // 2 safety car: swing to the side to see the spike
      [[C.x - 6, C.y + 3.2, 17], [C.x + 3.5, C.y + 2.4, -1]],
      // 3 the rewrite: rise and look across both traces
      [[C.x - 11, C.y + 8, 15], [C.x + 4, C.y, -2.5]],
      // 4 verdict: overview of where the two traces end apart
      [[mid.x - 12, 13, 24], [mid.x - 4, 6.5, -2.5]],
      // 5 proof: the whole race from above
      [[n * SPACING * 0.5, 48, 64], [n * SPACING * 0.5, 0, -2]],
      // 6 enter: low at the finish, looking back along the race
      [[end.x + 7, end.y + 2.2, 11], [end.x - 22, 2, -1]],
    ];
    const i = Math.min(Math.floor(shot), keys.length - 1);
    const j = Math.min(i + 1, keys.length - 1);
    let f = shot - i;
    f = f * f * (3 - 2 * f);                                         // smoothstep
    camPos.set(...keys[i][0]).lerp(tmp.set(...keys[j][0]), f);
    camLook.set(...keys[i][1]).lerp(tmp.set(...keys[j][1]), f);
  }

  function resize() {
    const w = canvas.clientWidth || window.innerWidth, h = canvas.clientHeight || window.innerHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.fov = w < 768 ? 58 : 42;
    // Shift the framing so the action sits clear of the copy: right half on
    // desktop (copy on the left), top half on phones (copy at the bottom).
    if (w >= 768) camera.setViewOffset(w, h, -w * 0.2, 0, w, h);
    else camera.setViewOffset(w, h, 0, h * 0.2, w, h);
    camera.updateProjectionMatrix();
  }

  /** Advance the damped camera and draw one frame. Returns true while still settling. */
  function frame(dt) {
    const k = reducedMotion || first ? 1 : 1 - Math.exp(-dt * CAMERA_FOLLOW);
    first = false;
    curPos.lerp(camPos, k);
    curLook.lerp(camLook, k);
    camera.position.copy(curPos);
    camera.lookAt(curLook);
    const pulse = reducedMotion ? 1 : 1 + Math.sin(performance.now() / 420) * 0.08;
    halo.scale.set(3.2 * pulse, 3.2 * pulse, 1);
    renderer.render(scene, camera);
    return curPos.distanceToSquared(camPos) > 1e-4 || curLook.distanceToSquared(camLook) > 1e-4;
  }

  /** Screen position (px) of a world point, for HTML labels. null when behind the camera. */
  function project(v) {
    const p = v.clone().project(camera);
    if (p.z > 1) return null;
    return { x: (p.x + 1) / 2 * (canvas.clientWidth || window.innerWidth), y: (1 - p.y) / 2 * (canvas.clientHeight || window.innerHeight) };
  }

  function altEnd() {
    return altCurve ? altCurve.getPointAt(1) : null;
  }

  function dispose() {
    scene.traverse((o) => {
      o.geometry?.dispose?.();
      if (o.material) (Array.isArray(o.material) ? o.material : [o.material]).forEach((m) => { m.map?.dispose?.(); m.dispose(); });
    });
    renderer.dispose();
  }

  /** Compile shaders off the main thread where the browser supports it, so loading never blocks input. */
  async function warm() {
    camera.position.copy(curPos); camera.lookAt(curLook);
    // Compile one object's GPU program at a time, handing control back to the browser
    // in between, so no single task blocks taps or scrolling for long.
    const pause = () => new Promise((r) => setTimeout(r, 0));
    for (const obj of [...scene.children]) {
      try { renderer.compile(obj, camera, scene); } catch { /* compiled on first frame instead */ }
      await pause();
    }
  }

  resize();
  return { setState, frame, resize, project, lapPoint, altEnd, dispose, warm };
}
