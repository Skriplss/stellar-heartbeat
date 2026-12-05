// The "ECG monitor": the real folded Kepler light curve, drawn up to the current orbital time.
import { fixed } from './format.js';

const NS = 'http://www.w3.org/2000/svg';
const el = (tag, attrs = {}, parent) => {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.append(e);
  return e;
};
const lerp = (a, b, w) => a + (b - a) * w;
const M = { l: 44, r: 8, t: 14, b: 30 };   // plot margins, px

export function createEcg(svg, sc) {
  const P = sc.P, LT = sc.S.lc.t, LF = sc.S.lc.flux;
  const uid = 'ecg' + Math.random().toString(36).slice(2, 7);
  let W = 0, H = 0, zoom = -1, X, Y;
  const defs = el('defs', {}, svg);
  const clipPlot = el('clipPath', { id: uid + 'p' }, defs), plotRect = el('rect', {}, clipPlot);
  const clipNow = el('clipPath', { id: uid + 'n' }, defs), nowRect = el('rect', {}, clipNow);
  const grid = el('g', { class: 'grid' }, svg), axis = el('g', { class: 'axis' }, svg);
  const plot = el('g', { 'clip-path': `url(#${uid}p)` }, svg);
  const ghost = el('path', { class: 'ghost' }, plot);
  const trace = el('path', { class: 'trace', 'clip-path': `url(#${uid}n)` }, plot);
  const glow = el('circle', { class: 'head-glow', r: 7 }, svg), head = el('circle', { class: 'head', r: 2.6 }, svg);
  const note = el('text', { class: 'note note--heat', 'text-anchor': 'start' }, svg);

  function build(z) {
    const r = svg.getBoundingClientRect();
    W = r.width; H = r.height; zoom = z;
    if (W < 10 || H < 10) return;
    const y0 = lerp(-0.1, -0.085, z), y1 = lerp(0.8, 0.085, z);
    X = t => M.l + (t + P / 2) / P * (W - M.l - M.r);
    Y = f => M.t + (y1 - f) / (y1 - y0) * (H - M.t - M.b);
    plotRect.setAttribute('x', M.l); plotRect.setAttribute('y', M.t - 2);
    plotRect.setAttribute('width', W - M.l - M.r); plotRect.setAttribute('height', H - M.t - M.b + 4);
    nowRect.setAttribute('y', 0); nowRect.setAttribute('height', H); nowRect.setAttribute('x', 0);
    const d = LT.map((t, k) => `${k ? 'L' : 'M'}${X(t).toFixed(1)},${Y(LF[k]).toFixed(1)}`).join('');
    ghost.setAttribute('d', d); trace.setAttribute('d', d);

    grid.replaceChildren(); axis.replaceChildren();
    const yt = z < 0.5 ? [0, 0.35, 0.7] : [-0.05, 0, 0.05];
    for (const v of yt) {
      el('line', { x1: M.l, x2: W - M.r, y1: Y(v), y2: Y(v) }, grid);
      el('text', { x: M.l - 6, y: Y(v) + 3, 'text-anchor': 'end' }, axis).textContent = (v > 0 ? '+' : v < 0 ? '−' : '') + fixed(Math.abs(v), 2);
    }
    for (const v of [-20, -10, 0, 10, 20]) {
      el('text', { x: X(v), y: H - M.b + 14, 'text-anchor': 'middle' }, axis).textContent = (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v);
    }
    el('text', { x: W - M.r, y: H - 2, 'text-anchor': 'end' }, axis).textContent = 'dni od periastra';
    el('text', { x: 0, y: M.t - 4, 'text-anchor': 'start' }, axis).textContent = '% nad pokojovou úrovňou';
    if (z < 0.5) {
      note.setAttribute('x', X(0.9)); note.setAttribute('y', Y(0.69) + 4); note.setAttribute('text-anchor', 'start');
      note.textContent = `+${fixed(Math.max(...LF), 2)} % v periastre`;
    } else {
      note.setAttribute('x', W - M.r); note.setAttribute('y', M.t - 4); note.setAttribute('text-anchor', 'end');
      note.textContent = W < 520 ? 'priblížené: vlnenie ±0,05 %' : 'priblížené: vlnenie ≈ ±0,05 % z harmonických 90 a 91 · vrchol mimo mierky';
      return;
    }
  }

  return function update(t, z) {
    const r = svg.getBoundingClientRect();
    if (Math.abs(r.width - W) > 0.5 || Math.abs(r.height - H) > 0.5 || Math.abs(z - zoom) > 0.002) build(z);
    if (!X) return;
    const x = X(t);
    nowRect.setAttribute('width', Math.max(0, x));
    const f = sc.flux(t), y = Math.min(Math.max(Y(f), M.t), H - M.b);
    head.setAttribute('cx', x); head.setAttribute('cy', y);
    glow.setAttribute('cx', x); glow.setAttribute('cy', y);
  };
}
