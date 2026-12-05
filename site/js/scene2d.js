// 2D canvas fallback for browsers without WebGL. Same state, same camera, a simple perspective projection.

const FOV = 38 * Math.PI / 180;
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (u, v) => [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
const norm = u => { const n = Math.hypot(...u) || 1; return u.map(x => x / n); };

export function createScene2D(container, sc) {
  const canvas = document.createElement('canvas');
  container.append(canvas);
  const g = canvas.getContext('2d');
  let W = 1, H = 1, dpr = 1, cam = null;
  // decorative background stars, fixed on screen
  const sky = Array.from({ length: 260 }, () => [Math.random(), Math.random(), Math.random() ** 3]);

  function resize() {
    dpr = Math.min(devicePixelRatio, 1.5);
    W = container.clientWidth || innerWidth; H = container.clientHeight || innerHeight;
    canvas.width = W * dpr; canvas.height = H * dpr;
  }
  resize();

  function setCamera(c) {
    const f = norm(sub(c.target, c.pos)), r = norm(cross(f, c.up)), u = cross(r, f);
    cam = { pos: c.pos, f, r, u, focal: (H / 2) / Math.tan(FOV / 2) };
  }
  /** Scene point -> CSS pixels plus depth (for the size of things). */
  function proj(v) {
    const d = sub(v, cam.pos), z = dot(d, cam.f);
    if (z <= 0.01) return { x: 0, y: 0, z, visible: false };
    const x = W / 2 + dot(d, cam.r) * cam.focal / z, y = H / 2 - dot(d, cam.u) * cam.focal / z;
    return { x, y, z, visible: x > -0.1 * W && x < 1.1 * W && y > -0.1 * H && y < 1.1 * H };
  }

  function path(points, close) {
    g.beginPath();
    let pen = false;
    for (const p of points) {
      const q = proj(p);
      if (!q.visible && q.z <= 0.01) { pen = false; continue; }
      pen ? g.lineTo(q.x, q.y) : g.moveTo(q.x, q.y); pen = true;
    }
    if (close) g.closePath();
    g.stroke();
  }

  function render(st) {
    setCamera(st.cam);
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.fillStyle = '#07080c'; g.fillRect(0, 0, W, H);
    for (const [x, y, b] of sky) { g.fillStyle = `rgba(200,214,255,${0.15 + 0.6 * b})`; g.fillRect(x * W, y * H, 1 + b, 1 + b); }

    g.lineWidth = 1;
    g.strokeStyle = 'rgba(128,144,184,.35)';
    sc.S.frames.xy.forEach(p => path(p.filter((_, k) => k % 3 === 0).map(([x, y]) => [x, y, 0]), true));
    const ref = sc.S.refs?.[0];
    if (ref && st.refs > 0.02) {
      const pts = [];
      for (let k = 0; k <= 128; k++) { const E = 2 * Math.PI * k / 128;
        pts.push([ref.a * (Math.cos(E) - ref.e), ref.a * Math.sqrt(1 - ref.e ** 2) * Math.sin(E), 0]); }
      g.setLineDash([4, 4]); g.strokeStyle = `rgba(240,160,75,${0.6 * st.refs})`; path(pts, false); g.setLineDash([]);
    }

    // stars, far one first
    const order = st.pos.map((p, j) => ({ j, q: proj([p[0], p[1], 0]) })).sort((a, b) => b.q.z - a.q.z);
    for (const { j, q } of order) {
      if (q.z <= 0.01) continue;
      const b = sc.bodies[j], o = sc.bodies[1 - j];
      const R = Math.max(1.5, b.R * cam.focal / q.z);
      const eps = (o.mass / b.mass) * (b.R / st.sep) ** 3 * st.fx;          // same tidal formula as the 3D view
      const ring = 1 + st.ring * 0.03 * Math.sin(st.clock * 2 * Math.PI * (j ? 1.05 : 0.95));
      const qo = proj([st.pos[1 - j][0], st.pos[1 - j][1], 0]);
      const ang = Math.atan2(qo.y - q.y, qo.x - q.x);
      const glow = g.createRadialGradient(q.x, q.y, R * 0.6, q.x, q.y, R * 5);
      glow.addColorStop(0, 'rgba(200,214,255,.35)'); glow.addColorStop(1, 'rgba(200,214,255,0)');
      g.fillStyle = glow; g.beginPath(); g.arc(q.x, q.y, R * 5, 0, 2 * Math.PI); g.fill();
      g.save(); g.translate(q.x, q.y); g.rotate(ang); g.scale((1 + eps) * ring, (1 - eps / 2) * ring);
      const heat = Math.min(1, (o.R / st.sep) ** 2 * st.fx);
      const disc = g.createRadialGradient(R * 0.35 * heat, 0, 0, 0, 0, R);
      disc.addColorStop(0, heat > 0.2 ? '#fff4e6' : '#ffffff'); disc.addColorStop(0.7, b.color); disc.addColorStop(1, '#8fa3d6');
      g.fillStyle = disc; g.beginPath(); g.arc(0, 0, R, 0, 2 * Math.PI); g.fill();
      g.restore();
    }
  }

  return { render, project: v => (cam ? proj(v) : { visible: false }), resize, kind: '2d' };
}
