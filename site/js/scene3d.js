// WebGL view of KOI-54 (three.js). Positions come from the scene frames; only the look is artistic.
// Shaders adapted from notebooks/D/threejs_template.html, with fewer noise octaves for integrated GPUs.
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { NOISE, starVS, starFS, coronaFS, quadVS, hazeFS } from './shaders.js';

const smooth = (a, b, x) => { const t = Math.min(Math.max((x - a) / (b - a), 0), 1); return t * t * (3 - 2 * t); };
const lerp = (a, b, t) => a + (b - a) * t;

export function teffColor(T) {
  // Tanner Helland's blackbody fit, the same as notebooks/D/scene.py
  const x = T / 100; let r, g, b;
  if (x <= 66) { r = 255; g = 99.47 * Math.log(x) - 161.12; b = x <= 19 ? 0 : 138.52 * Math.log(x - 10) - 305.04; }
  else { r = 329.7 * (x - 60) ** -0.1332; g = 288.12 * (x - 60) ** -0.0755; b = 255; }
  const c = v => Math.max(Math.min(v, 255), 0) / 255;
  return new THREE.Color(c(r), c(g), c(b));
}

export function createScene3D(container, sc, { reduced = false } = {}) {
  const renderer = new THREE.WebGLRenderer({ antialias: false, powerPreference: 'high-performance' });
  // render resolution adapts to the GPU: start at the screen's own (at most 1.5), step down while frames are slow
  const maxDpr = Math.min(devicePixelRatio, 1.5), minDpr = 0.6;
  let dpr = maxDpr;
  renderer.setPixelRatio(dpr);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.85;
  container.append(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(38, 1, 0.05, 2e4);
  const target = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: renderer.capabilities.isWebGL2 ? 4 : 0 });
  const composer = new EffectComposer(renderer, target);
  composer.addPass(new RenderPass(scene, camera));
  const bloom = new UnrealBloomPass(new THREE.Vector2(256, 256), 0.8, 0.5, 0.92);
  composer.addPass(bloom);
  composer.addPass(new OutputPass());

  // ---- sky: a few thousand points and a faint Milky Way band (decoration) ----
  const tilt = new THREE.Euler(1.1, 0.3, 0.6);
  const gauss = () => Math.sqrt(-2 * Math.log(1 - Math.random())) * Math.cos(2 * Math.PI * Math.random());
  function skyLayer(n, size, opacity, dirFn, bright = 1) {
    const pos = new Float32Array(n * 3), col = new Float32Array(n * 3);
    for (let k = 0; k < n; k++) {
      const v = dirFn().multiplyScalar(9000); pos.set([v.x, v.y, v.z], k * 3);
      const c = teffColor(3200 + Math.random() ** 2 * 12000).multiplyScalar(bright * (0.3 + 0.7 * Math.random() ** 2));
      col.set([c.r, c.g, c.b], k * 3);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.BufferAttribute(col, 3));
    const p = new THREE.Points(g, new THREE.PointsMaterial({ size, vertexColors: true, sizeAttenuation: false, transparent: true, opacity, depthWrite: false }));
    p.renderOrder = -1; scene.add(p);
  }
  const anyDir = () => new THREE.Vector3().randomDirection();
  const band = w => () => { const lon = 2 * Math.PI * Math.random(), lat = w * gauss();
    return new THREE.Vector3(Math.cos(lat) * Math.cos(lon), Math.cos(lat) * Math.sin(lon), Math.sin(lat)).applyEuler(tilt); };
  skyLayer(4000, 1.0, 0.75, anyDir); skyLayer(220, 2.0, 1.0, anyDir, 1.5); skyLayer(16000, 1.0, 0.25, band(0.1));
  const haze = new THREE.Mesh(new THREE.SphereGeometry(9500, 48, 24), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, vertexShader: `varying vec3 vDir; void main() { vDir = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: NOISE + hazeFS, uniforms: { uTilt: { value: new THREE.Matrix4().makeRotationFromEuler(tilt).invert() } } }));
  haze.renderOrder = -2; scene.add(haze);

  // ---- the two stars ----
  const stars = sc.bodies.map(b => {
    const group = new THREE.Group();
    const color = new THREE.Color(b.color);
    const mat = new THREE.ShaderMaterial({ vertexShader: starVS, fragmentShader: NOISE + starFS,
      uniforms: { uColor: { value: color }, uTime: { value: 0 }, uHeat: { value: 0 }, uLimb: { value: 0.72 }, uGain: { value: 1.8 }, uGran: { value: 0.3 } } });
    const body = new THREE.Mesh(new THREE.SphereGeometry(b.R, 96, 48), mat);
    const half = new THREE.Vector2(30, 8);
    const cmat = new THREE.ShaderMaterial({ vertexShader: quadVS, fragmentShader: NOISE + coronaFS, transparent: true, depthWrite: false,
      blending: THREE.AdditiveBlending, uniforms: { uColor: { value: color }, uTime: { value: 0 }, uStrength: { value: 0.9 }, uStreak: { value: 0.3 }, uHalf: { value: half } } });
    const corona = new THREE.Mesh(new THREE.PlaneGeometry(2 * half.x * b.R, 2 * half.y * b.R), cmat);
    corona.renderOrder = 10;
    group.add(body, corona); scene.add(group);
    return { group, body, corona, mat, cmat, b };
  });

  // ---- orbit paths (from the frames) and Mercury's orbit for scale ----
  const orbitMats = sc.S.frames.xy.map(path => {
    const pts = path.map(([x, y]) => new THREE.Vector3(x, y, 0)); pts.push(pts[0].clone());
    const m = new THREE.LineBasicMaterial({ color: 0x8090b8, transparent: true, opacity: 0.32, toneMapped: false });
    scene.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), m));
    return m;
  });
  const refMats = (sc.S.refs || []).slice(0, 1).map(ref => {
    const pts = [];
    for (let k = 0; k <= 256; k++) { const E = 2 * Math.PI * k / 256;
      pts.push(new THREE.Vector3(ref.a * (Math.cos(E) - ref.e), ref.a * Math.sqrt(1 - ref.e ** 2) * Math.sin(E), 0)); }
    const m = new THREE.LineDashedMaterial({ color: 0xf0a04b, dashSize: 3, gapSize: 3, transparent: true, opacity: 0, toneMapped: false });
    const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), m); line.computeLineDistances(); scene.add(line);
    return m;
  });

  let W = 1, H = 1;
  function resize() {
    W = container.clientWidth || innerWidth; H = container.clientHeight || innerHeight;
    renderer.setPixelRatio(dpr); composer.setPixelRatio(dpr);
    renderer.setSize(W, H, false); composer.setSize(W, H);
    camera.aspect = W / H; camera.updateProjectionMatrix();
  }
  resize();

  // frame-time watch, judged every 40 frames or every second: an average above 22 ms (< 45 fps) lowers the
  // resolution by 15 % (above 50 ms straight to the minimum); five rounds at the display rate (under 18 ms) raise it again.
  // Gaps over 1.5 s (the loop paused off screen, a tab switch) are not frames and are skipped.
  let lastT = 0, sum = 0, n = 0, fast = 0;
  function adapt() {
    const now = performance.now(), dt = now - lastT; lastT = now;
    if (dt <= 0 || dt > 1500) return;
    sum += dt; n++;
    if (n < 40 && sum < 1000) return;
    const avg = sum / n; sum = 0; n = 0;
    if (avg > 50 && dpr > minDpr) { dpr = minDpr; fast = 0; resize(); }
    else if (avg > 22 && dpr > minDpr) { dpr = Math.max(minDpr, dpr * 0.85); fast = 0; resize(); }
    else if (avg < 18 && dpr < maxDpr && ++fast >= 5) { dpr = Math.min(maxDpr, dpr / 0.85); fast = 0; resize(); }
  }

  const dir = new THREE.Vector3(), XA = new THREE.Vector3(1, 0, 0), tmp = new THREE.Vector3();
  function render(st) {
    adapt();
    const p = st.pos.map(([x, y]) => new THREE.Vector3(x, y, 0));
    stars.forEach((s, j) => {
      const other = sc.bodies[1 - j];
      s.group.position.copy(p[j]);
      dir.subVectors(p[1 - j], p[j]).normalize();
      s.body.quaternion.setFromUnitVectors(XA, dir);
      // Tidal bulge ~ (M_other / M)(R / r)^3, irradiation of the facing side ~ (R_other / r)^2, both times fx.
      const eps = (other.mass / s.b.mass) * (s.b.R / st.sep) ** 3 * st.fx;
      const ring = 1 + st.ring * 0.03 * Math.sin(st.clock * 2 * Math.PI * (j ? 1.05 : 0.95));
      s.body.scale.set((1 + eps) * ring, (1 - eps / 2) * ring, (1 - eps / 2) * ring);
      s.mat.uniforms.uHeat.value = Math.min(1.6, (other.R / st.sep) ** 2 * st.fx * 1.4);
    });
    camera.position.fromArray(st.cam.pos); camera.up.fromArray(st.cam.up).normalize();
    camera.lookAt(tmp.fromArray(st.cam.target));
    const camDist = camera.position.distanceTo(tmp);
    bloom.strength = lerp(0.25, 1.0, smooth(20, 260, camDist));
    orbitMats.forEach(m => m.opacity = lerp(0.1, 0.34, smooth(30, 200, camDist)));
    refMats.forEach(m => m.opacity = 0.6 * st.refs);
    for (const s of stars) {
      s.mat.uniforms.uTime.value = st.clock; s.cmat.uniforms.uTime.value = st.clock;
      s.corona.quaternion.copy(camera.quaternion);
      s.cmat.uniforms.uStreak.value = lerp(0.04, 0.32, smooth(20, 260, camDist));
    }
    composer.render();
  }

  /** Scene point [x, y, z] (R☉) -> CSS pixels in the container. */
  function project(v) {
    tmp.fromArray(v).project(camera);
    return { x: (tmp.x + 1) / 2 * W, y: (1 - tmp.y) / 2 * H, visible: tmp.z < 1 && Math.abs(tmp.x) < 1.1 && Math.abs(tmp.y) < 1.1 };
  }

  return { render, project, resize, kind: 'webgl' };
}
