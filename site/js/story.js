// Scroll -> story state. One state object drives both renderers (WebGL and 2D fallback), the HUD and the sound.
// Steps: 0 hero, 1 the pair, 2 the orbit, 3 periastron, 4 heartbeat, 5 ringing. Step k spans s in [k, k + 1].
import { wrapT } from './data.js';

// One breakpoint for camera framing and page layout (the same query is in css/story.css): narrow = cards at the bottom.
export const NARROW = matchMedia('(max-width: 760px), (max-aspect-ratio: 9/10)');
export const FX = 60;                     // tidal stretch and heating exaggeration, stated on screen
const clamp = (x, a, b) => Math.min(Math.max(x, a), b);
const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const lerp = (a, b, w) => a + (b - a) * w;
const lerp3 = (a, b, w) => a.map((v, i) => lerp(v, b[i], w));

// Time (days from periastron) as a function of scroll; linear in between so scrolling runs time forward.
// Card 03 (s = 3.5, where a snap stop lands) parks 0.15 d before periastron: separation 15 R☉ (minimum 14.5), so the
// tidal stretch is near its maximum. Parking a day earlier (26 R☉) would leave only a sixth of it.
const T_KEYS = [[1.0, -20.5], [2.0, -14.0], [3.0, -2.6], [3.5, -0.15], [4.0, 0.9], [5.0, 6.0], [6.0, 20.6]];
function tScript(s) {
  if (s <= T_KEYS[0][0]) return T_KEYS[0][1];
  for (let k = 1; k < T_KEYS.length; k++) {
    const [s1, t1] = T_KEYS[k], [s0, t0] = T_KEYS[k - 1];
    if (s <= s1) return lerp(t0, t1, (s - s0) / (s1 - s0));
  }
  return T_KEYS[T_KEYS.length - 1][1];
}

// Camera poses, one per step, held around the step centre and blended at the boundaries.
// dist in R☉; elev/az in radians; shift moves the subject sideways on screen (fraction of dist) to leave room for text.
// *Narrow fields replace their base field on phones (NARROW), where the card sits at the bottom.
const POSES = [
  { kind: 'orbit', dist: 250, elev: 0.42, az: -2.1, shift: -0.12, lift: -0.07, spin: 0.025 }, // hero, slow drift; stars below the title
  // the pair: big star A, B far behind. Phone: A low (rising behind the card), B up right, so each tag sits clear of
  // the other star and of the scale note
  { kind: 'chase', dist: 30, elev: 0.14, yaw: 0.5, shift: -0.2, yawNarrow: 0.08, liftNarrow: 0.08, shiftNarrow: -0.03, distNarrow: 90 },
  { kind: 'earth', dist: 330, shift: 0.22 },                                       // the orbit, face-on as from Earth
  // periastron close-up, side view of the A-B line so the tidal stretch along it shows. Phone: the camera rolls so the
  // line (its direction at the parked time, A on top) is vertical, which fits the tall space above the card.
  { kind: 'orbit', dist: 40, elev: 0.24, az: -1.6, shift: -0.18, follow: 0.5, distNarrow: 70, liftNarrow: 0.08, upNarrow: [-0.91, 0.41, 0] },
  { kind: 'orbit', dist: 120, elev: 0.5, az: -1.0, shift: -0.2, liftNarrow: 0.05 },  // heartbeat: stars right of the card
  { kind: 'orbit', dist: 240, elev: 0.62, az: -0.6, shift: -0.16, liftNarrow: 0.05 }, // ringing
];

function pose(p, pos, aspect, clock, t) {
  const narrow = NARROW.matches;
  const dist = narrow ? p.distNarrow ?? p.dist * Math.min(2.2, Math.max(1, 1.05 / aspect)) : p.dist;
  const shift = narrow ? (p.shiftNarrow ?? 0) : p.shift;
  let target = [0, 0, 0], dir, up = [0, 0, 1];
  if (p.kind === 'earth') {
    const i = 5.5 * Math.PI / 180;      // inclination: almost face-on
    dir = [0, -Math.sin(i), Math.cos(i)]; up = [0, 1, 0];
  } else if (p.kind === 'chase') {
    const [A, B] = pos, d = Math.hypot(A[0] - B[0], A[1] - B[1]) || 1;
    const ab = [(B[0] - A[0]) / d, (B[1] - A[1]) / d];
    const back = Math.atan2(-ab[1], -ab[0]) + (narrow ? p.yawNarrow ?? p.yaw : p.yaw);   // portrait: B must stay in the narrow frame   // stand behind A, a little to the side, looking towards B
    dir = [Math.cos(p.elev) * Math.cos(back), Math.cos(p.elev) * Math.sin(back), Math.sin(p.elev)];
    target = [A[0] + ab[0] * dist * 0.5, A[1] + ab[1] * dist * 0.5, 0];
  } else {
    const az = p.az + (p.spin || 0) * clock + (p.follow || 0) * (t / 4);
    dir = [Math.cos(p.elev) * Math.cos(az), Math.cos(p.elev) * Math.sin(az), Math.sin(p.elev)];
    if (narrow && p.upNarrow) up = p.upNarrow;
  }
  // Screen axes: right = forward x up, screenUp = right x forward (forward = -dir). Moving the target along them
  // pushes the subject the other way on screen: shift > 0 puts it left of centre, lift > 0 puts it higher.
  const cross = (u, v) => [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
  const norm = u => { const n = Math.hypot(...u) || 1; return u.map(x => x / n); };
  const fwd = dir.map(x => -x), right = norm(cross(fwd, up)), sup = cross(right, fwd);
  // narrow: the card covers the lower part of the screen, so the stars sit in the upper part
  const lift = narrow ? (p.liftNarrow ?? 0.13) : (p.lift || 0);
  target = target.map((v, k) => v + right[k] * shift * dist - sup[k] * lift * dist);
  return { pos: target.map((v, k) => v + dir[k] * dist), target, up };
}

// Blend two camera poses around their targets: the view direction turns and the distance changes on a log scale,
// so the stars stay in frame during a swing from far away to a close-up (a straight line between the two camera
// positions passes through empty sky).
function blend(a, b, w) {
  const rel = p => p.pos.map((v, k) => v - p.target[k]);
  const ra = rel(a), rb = rel(b), da = Math.hypot(...ra), db = Math.hypot(...rb);
  const dir = lerp3(ra.map(v => v / da), rb.map(v => v / db), w), n = Math.hypot(...dir) || 1;
  const dist = Math.exp(lerp(Math.log(da), Math.log(db), w)), target = lerp3(a.target, b.target, w);
  return { pos: target.map((v, k) => v + dir[k] / n * dist), target, up: lerp3(a.up, b.up, w) };
}

export function createStory({ sc, steps, reduced }) {
  const P = sc.P;
  let sNow = 0.5, tAuto = reduced ? -1.2 : -12, clock = 0;

  function measure() {
    const mid = innerHeight / 2;
    let s = 0;
    steps.forEach((el, i) => {
      const r = el.getBoundingClientRect();
      if (r.top <= mid) s = i + clamp((mid - r.top) / r.height, 0, 1);
    });
    return clamp(s, 0, steps.length - 0.001);
  }

  /** Advance by dt seconds and return the state for this frame. */
  function update(dt, aspect) {
    clock += reduced ? 0 : dt;
    const target = measure();
    sNow = reduced ? target : lerp(sNow, target, 1 - Math.exp(-dt * 7));
    const s = sNow;

    // hero autoplay: one orbit in 14 s, uniform in time (so the rush through periastron is Kepler's 2nd law, not an effect)
    const wScript = smooth(0.55, 1.15, s);
    if (!reduced && wScript < 1) tAuto = wrapT(tAuto + dt * P / 14, P);
    const ts = tScript(s);
    const t = wrapT(tAuto + wrapT(ts - tAuto, P) * wScript, P);
    const pos = sc.positions(t);

    const k = clamp(Math.floor(s - 0.5), 0, POSES.length - 1), k2 = Math.min(k + 1, POSES.length - 1);
    const w = smooth(0.2, 0.8, s - 0.5 - k);
    const a = pose(POSES[k], pos, aspect, clock, t), b = pose(POSES[k2], pos, aspect, clock, t);
    const cam = blend(a, b, w);

    const beat = Math.round(clamp(s - 0.5, 0, steps.length - 1));
    return {
      s, t, pos, cam, beat, fx: FX, clock,
      sep: Math.hypot(pos[0][0] - pos[1][0], pos[0][1] - pos[1][1]),
      refs: Math.max(0.35 * (1 - wScript), smooth(1.5, 2.1, s) * (1 - smooth(2.8, 3.3, s))),
      ring: smooth(4.7, 5.3, s),                       // stars "ringing" (exaggerated pulsation)
    };
  }

  return { update, measure };
}

/** HUD: star labels, Mercury label and the exaggeration note. */
export function createHud({ sc, labelsEl, noteEl, avoid = [] }) {
  // parts: [text, longOnly]. Long-only parts are hidden on narrow screens (CSS .l), so the Mercury tag fits a phone
  const mk = (parts, cls = '') => {
    const el = document.createElement('div');
    el.className = 'hud-label ' + cls;
    const lead = document.createElement('span'); lead.className = 'lead';
    const tag = document.createElement('span'); tag.className = 'tag';
    parts.forEach(([text, long]) => { const s = document.createElement('span'); if (long) s.className = 'l'; s.textContent = text; tag.append(s); });
    el.append(lead, tag); labelsEl.append(el);
    return el;
  };
  const stars = sc.bodies.map(b => mk([[`Hviezda ${b.name.replace(/^Star\s*/, '')}`]]));
  const mercury = sc.S.refs?.[0];
  const merc = mercury ? mk([['Dráha ', 1], ['Merkúr'], ['a (pre porovnanie)', 1]], 'is-ref') : null;
  const all = [...stars, merc].filter(Boolean);
  const remeasure = () => all.forEach(el => { el._w = 0; });
  document.fonts?.ready.then(remeasure);           // tag widths change once the web font is in
  addEventListener('resize', remeasure);           // and when the short/long label switches

  // Page text over the scene (hero title, cards, note, sound toggle): a tag goes on the side where it hits none of
  // them and stays on screen; if neither side works it is hidden rather than drawn under text or cut at the edge.
  let boxes = [];
  const hits = (x, w, top, bottom) => boxes.some(b => x < b.right && x + w > b.left && top < b.bottom && bottom > b.top);
  const place = (el, p, show, r = 0) => {
    if (!show || !p.visible) { el.classList.add('is-hidden'); return; }
    el.style.transform = `translate(${p.x.toFixed(1)}px, ${p.y.toFixed(1)}px)`;
    const w = el._w || (el._w = el.lastChild.offsetWidth), gap = 22 + r, top = p.y - 28 - r, bottom = p.y - 12 - r;
    const rx = p.x + gap, lx = p.x - gap - w;
    const rightOk = rx + w <= innerWidth - 8 && top > 4 && !hits(rx, w, top, bottom);
    const leftOk = lx >= 8 && top > 4 && !hits(lx, w, top, bottom);
    el.classList.toggle('is-flip', !rightOk && leftOk);
    el.classList.toggle('is-hidden', !rightOk && !leftOk);
  };

  return function draw(state, project) {
    boxes = [noteEl, ...avoid].filter(e => e.checkVisibility?.({ opacityProperty: true }) !== false).map(e => e.getBoundingClientRect())
      .filter(b => b.width > 0 && b.bottom > 0 && b.top < innerHeight);
    const up = state.cam.up, un = Math.hypot(...up) || 1;
    state.pos.forEach(([x, y], j) => {
      const c = project([x, y, 0]), R = sc.bodies[j].R;
      const e = project([x + up[0] / un * R, y + up[1] / un * R, up[2] / un * R]);
      // start the leader line at the limb, not at the centre of a big close-up star
      if (c.visible && e.visible) stars[j]._r = Math.min(400, Math.hypot(e.x - c.x, e.y - c.y) * 0.72);
      stars[j].style.setProperty('--r', (stars[j]._r || 0).toFixed(1) + 'px');
      place(stars[j], c, true, stars[j]._r || 0);
    });
    if (merc) {
      const m = mercury, b = m.a * Math.sqrt(1 - m.e * m.e);
      place(merc, project([-m.a * m.e, b, 0]), state.refs > 0.5);
    }
    noteEl.textContent = `Veľkosti, vzdialenosti a časovanie v mierke · slapové natiahnutie a ohrev zveličené ×${state.fx}`
      + (state.ring > 0.05 ? ' · dozvuk zobrazený ako pomalé, silno zveličené pulzovanie' : '');
  };
}
