// Generic SVG chart for the figure spec in data/koi54.json:
// line and marker traces, y error bars, x/y marks with labels, linear or log axes, crosshair tooltip.
import { SERIES } from './config.js';
import { sigfig, fixed, trimZeros } from './format.js';
import { tr } from './sk.js';

const NS = 'http://www.w3.org/2000/svg';
const svgEl = (tag, attrs, parent) => {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
  if (parent) parent.append(e);
  return e;
};
const h = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const finite = v => typeof v === 'number' && Number.isFinite(v);

/** Round tick values for a linear axis (1, 2, 5 x 10^k steps). */
function niceTicks(lo, hi, n = 5) {
  const span = hi - lo || Math.abs(hi) || 1, raw = span / n, p = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map(m => m * p).find(s => s >= raw) || 10 * p;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(Math.abs(v) < step * 1e-9 ? 0 : v);
  out.step = step;
  return out;
}
function logTicks(lo, hi) {
  const out = [];
  for (let k = Math.floor(Math.log10(lo)); k <= Math.ceil(Math.log10(hi)); k++)
    for (const m of (Math.log10(hi / lo) < 2 ? [1, 2, 5] : [1])) { const v = m * 10 ** k; if (v >= lo && v <= hi) out.push(v); }
  return out;
}
// Linear ticks get the decimals their step needs (a 0.0025 step must not print 1.0025 as "1.002").
function stepDecimals(step) {
  if (!(step > 0) || step < 1e-4 || step >= 1e7) return null;
  const p = Math.floor(Math.log10(step)), m = step / 10 ** p;
  return Math.max(0, -p + (Math.abs(m - Math.round(m)) > 1e-6 ? 1 : 0));
}
const tickText = (v, step) => {
  const d = stepDecimals(step);
  return trimZeros(d == null ? sigfig(v, 4) : fixed(v, d));
};

function extent(traces, axis, log) {
  let lo = Infinity, hi = -Infinity;
  for (const t of traces) (t[axis] || []).forEach((v, k) => {
    const e = axis === 'y' && t.y_err ? (t.y_err[k] || 0) : 0;
    if (finite(v) && (!log || v - e > 0)) { lo = Math.min(lo, v - e); hi = Math.max(hi, v + e); }
  });
  if (!finite(lo)) return [log ? 1 : 0, log ? 10 : 1];
  if (lo === hi) { lo -= log ? lo / 2 : 1; hi += log ? hi : 1; }
  return [lo, hi];
}

/** Render one figure into `host`. Re-renders itself on resize. */
export function renderFigure(src, host, { reserve = 0 } = {}) {   // reserve: px of the card taken by extra controls
  // Slovak labels on a copy; the data object stays as it came
  const fig = { ...src, title: tr(src.title), x_title: tr(src.x_title), y_title: tr(src.y_title),
    traces: (src.traces || []).map(t => ({ ...t, name: tr(t.name) })), marks: (src.marks || []).map(m => ({ ...m, label: tr(m.label) })) };
  const wrap = h('figure', 'chart');
  wrap.append(h('figcaption', 'chart__title', fig.title || fig.id || ''));
  host.append(wrap);
  if (fig.table) { wrap.append(renderTable(fig.table)); return wrap; }

  const traces = (fig.traces || []).filter(t => (t.x || []).length);
  if (!traces.length) { wrap.append(h('p', 'chart__empty', 'V tomto grafe nie sú dáta.')); return wrap; }
  const names = [...new Set(traces.map(t => t.name || ''))];
  // colour follows the entity: Kepler is always blue, TESS always orange (orange means TESS on the whole page);
  // every other series takes the next free colour that is not orange
  const fixedColor = n => (/±|prediction|predpove/i.test(n) ? 'var(--ink-3)' : /tess/i.test(n) ? SERIES[1] : /kepler/i.test(n) ? SERIES[0] : null);   // uncertainty bands stay grey
  const free = [SERIES[0], SERIES[2], 'var(--ink)', 'var(--ink-3)'].filter(c => !names.some(n => fixedColor(n) === c));
  const others = names.filter(n => !fixedColor(n));
  const colorOf = name => fixedColor(name) || free[others.indexOf(name)] || 'var(--ink-3)';

  if (names.filter(Boolean).length >= 2) {
    const legend = h('ul', 'chart__legend');
    names.forEach(n => {
      if (!n) return;
      const t = traces.find(t => (t.name || '') === n), li = h('li');
      const key = h('i', 'key key--' + (t.kind === 'markers' ? 'dot' : 'line')); key.style.background = colorOf(n);
      li.append(key, document.createTextNode(n)); legend.append(li);
    });
    wrap.append(legend);
  }
  if (fig.y_title) wrap.append(h('p', 'chart__ytitle', '↑ ' + fig.y_title));
  const box = h('div', 'chart__box'); wrap.append(box);
  wrap.append(h('p', 'chart__hint', 'Hodnoty: ukážte myšou, alebo kliknite na graf a použite šípky ← →'));
  const tip = h('div', 'chart__tip'); tip.hidden = true; box.append(tip);
  let svg = null;

  function draw() {
    const W = box.clientWidth; if (W < 50) return;
    // charts are the hero of each act: tall on a desktop, about square-ish on a phone
    const H = Math.round(W < 600 ? Math.max(260, Math.min(W * 0.82, innerHeight * 0.62 - reserve)) : Math.min(660, Math.max(320, innerHeight * 0.58 - reserve)));
    const M = { l: 58, r: 18, t: 14, b: 46 };
    if (svg) svg.remove();
    svg = svgEl('svg', { width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': fig.title || '' });
    box.prepend(svg);
    const [xa, xb] = extent(traces, 'x', fig.x_log), [ya, yb] = extent(traces, 'y', fig.y_log);
    const xpad = !fig.x_log && traces.some(t => t.kind === 'markers') ? (xb - xa) * 0.02 : 0, x0 = xa - xpad, x1 = xb + xpad;  // room for edge markers
    const pad = fig.y_log ? 0 : (yb - ya) * 0.06, y0 = ya - pad, y1 = yb + pad;
    const tf = (log, lo, hi, a, b) => log ? v => a + (Math.log10(v) - Math.log10(lo)) / (Math.log10(hi) - Math.log10(lo)) * (b - a)
                                          : v => a + (v - lo) / (hi - lo) * (b - a);
    const X = tf(fig.x_log, x0, x1, M.l, W - M.r);
    // x-mark labels get their own band above the plot (rows where they do not collide), so they never cover data
    const marks = (fig.marks || []).filter(m => finite(m.value));
    const xm = marks.filter(m => m.axis === 'x' && m.value >= x0 && m.value <= x1);
    const rows = [[], [], []], placed = [], labelled = new Set();   // a repeated label is written once, at the first mark
    xm.forEach(m => {
      if (!m.label || labelled.has(m.label)) return;
      const x = X(m.value), w = m.label.length * 6.2 + 8, right = x + 4 + w <= W - M.r;
      const a = right ? x + 4 : x - 4 - w, row = rows.findIndex(r => r.every(([l, rr]) => a + w < l || a > rr));
      if (row < 0) return;                 // no room in any row: the rule stays, unlabelled
      rows[row].push([a, a + w]); labelled.add(m.label); placed.push({ m, x, row, right });
    });
    if (placed.length) M.t = 10 + 12 * (Math.max(...placed.map(p => p.row)) + 1);
    const Y = tf(fig.y_log, y0, y1, H - M.b, M.t);

    const grid = svgEl('g', { class: 'grid' }, svg), axes = svgEl('g', { class: 'axes' }, svg);
    const yt = fig.y_log ? logTicks(y0, y1) : niceTicks(y0, y1, 6);
    const yDec = fig.y_log ? null : stepDecimals(yt.step);
    const yText = v => (yDec == null ? sigfig(v, 4) : fixed(v, yDec + 1));
    yt.forEach(v => {
      svgEl('line', { x1: M.l, x2: W - M.r, y1: Y(v), y2: Y(v) }, grid);
      svgEl('text', { x: M.l - 8, y: Y(v) + 3.5, 'text-anchor': 'end' }, axes).textContent = tickText(v, yt.step);
    });
    const xt = fig.x_log ? logTicks(x0, x1) : niceTicks(x0, x1, Math.max(3, Math.floor(W / 110)));
    xt.forEach(v => {
      svgEl('line', { x1: X(v), x2: X(v), y1: H - M.b, y2: H - M.b + 4, class: 'tick' }, axes);
      svgEl('text', { x: X(v), y: H - M.b + 17, 'text-anchor': 'middle' }, axes).textContent = tickText(v, xt.step);
    });
    svgEl('line', { x1: M.l, x2: W - M.r, y1: H - M.b, y2: H - M.b, class: 'base' }, axes);
    svgEl('text', { x: W - M.r, y: H - 6, 'text-anchor': 'end', class: 'title' }, axes).textContent = fig.x_title || '';

    const mg = svgEl('g', { class: 'marks' }, svg), ml = svgEl('g', { class: 'marks' });   // labels go on top of the data
    // an unlabelled mark is a quiet reference line (e.g. the other whole harmonics around 90 and 91)
    xm.forEach(m => svgEl('line', { x1: X(m.value), x2: X(m.value), y1: M.t - 4, y2: H - M.b, ...(m.label ? {} : { class: 'quiet' }) }, mg));
    placed.forEach(({ m, x, row, right }) =>
      svgEl('text', { x: right ? x + 4 : x - 4, y: 10 + row * 12, 'text-anchor': right ? 'start' : 'end' }, ml).textContent = m.label);
    marks.filter(m => m.axis === 'y' && m.value >= y0 && m.value <= y1).forEach(m => {
      svgEl('line', { x1: M.l, x2: W - M.r, y1: Y(m.value), y2: Y(m.value) }, mg);
      if (m.label) svgEl('text', { x: W - M.r - 4, y: Y(m.value) - 5, 'text-anchor': 'end' }, ml).textContent = m.label;
    });

    const plot = svgEl('g', { class: 'plot' }, svg);
    svgEl('clipPath', { id: 'c' + fig.id }, svg).append(svgEl('rect', { x: M.l - 6, y: M.t - 4, width: W - M.l - M.r + 12, height: H - M.t - M.b + 8 }));
    plot.setAttribute('clip-path', `url(#c${fig.id})`);
    const ok = (t, k) => finite(t.x[k]) && finite(t.y[k]) && (!fig.x_log || t.x[k] > 0) && (!fig.y_log || t.y[k] > 0);
    traces.forEach(t => {
      const c = colorOf(t.name || ''), n = t.x.length;
      if (t.y_err) {
        let d = '';
        t.x.forEach((_, k) => { const e = t.y_err[k]; if (ok(t, k) && finite(e)) d += `M${X(t.x[k]).toFixed(1)},${Y(t.y[k] - e).toFixed(1)}V${Y(t.y[k] + e).toFixed(1)}`; });
        svgEl('path', { d, class: 'err', stroke: c }, plot);
      }
      if (t.kind === 'band') {                     // uncertainty band: one closed polygon, translucent
        const d = t.x.map((_, k) => ok(t, k) ? `${X(t.x[k]).toFixed(1)},${Y(t.y[k]).toFixed(1)}` : null).filter(Boolean);
        if (d.length > 2) svgEl('path', { d: 'M' + d.join('L') + 'Z', fill: c, 'fill-opacity': 0.18, stroke: 'none' }, plot);
        return;
      }
      if (t.kind === 'markers') {
        const r = n > 300 ? 1.3 : W < 600 ? 2.2 : 3.5;
        let d = '';
        t.x.forEach((_, k) => { if (ok(t, k)) { const x = X(t.x[k]), y = Y(t.y[k]); d += `M${(x - r).toFixed(1)},${y.toFixed(1)}a${r},${r} 0 1,0 ${2 * r},0a${r},${r} 0 1,0 ${-2 * r},0`; } });
        svgEl('path', { d, fill: c, class: n > 300 ? 'dots dots--dense' : 'dots' }, plot);
      } else {
        let d = '', pen = false;
        t.x.forEach((_, k) => { if (ok(t, k)) { d += (pen ? 'L' : 'M') + X(t.x[k]).toFixed(1) + ',' + Y(t.y[k]).toFixed(1); pen = true; } else pen = false; });
        // a fast oscillation (many slope reversals per pixel) is drawn hairline and translucent, so it reads as
        // a texture under the envelope instead of a solid band
        let turns = 0;
        for (let k = 2; k < n; k++) if ((t.y[k] - t.y[k - 1]) * (t.y[k - 1] - t.y[k - 2]) < 0) turns++;
        const busy = turns / Math.max(1, W - M.l - M.r) > 0.12;
        svgEl('path', { d, stroke: c, class: 'line' + (busy ? ' line--busy' : n > 1500 ? ' line--dense' : '') }, plot);
      }
    });

    svg.append(ml);

    // hover layer: a crosshair snaps to the nearest x; the tooltip lists every series near that x
    const cross = svgEl('line', { class: 'cross', y1: M.t, y2: H - M.b, visibility: 'hidden' }, svg);
    const hit = svgEl('rect', { x: M.l, y: M.t, width: W - M.l - M.r, height: H - M.t - M.b, fill: 'transparent' }, svg);
    const px = traces.map(t => t.x.map((v, k) => (ok(t, k) ? X(v) : NaN)));
    function show(mx) {
      let best = null;
      px.forEach(xs => xs.forEach(x => { if (finite(x) && (best === null || Math.abs(x - mx) < Math.abs(best - mx))) best = x; }));
      if (best === null) return;
      cross.setAttribute('x1', best); cross.setAttribute('x2', best); cross.setAttribute('visibility', 'visible');
      tip.replaceChildren();
      let xv = null;
      traces.forEach((t, j) => {
        let kb = -1;
        px[j].forEach((x, k) => { if (finite(x) && Math.abs(x - best) <= 6 && (kb < 0 || Math.abs(x - best) < Math.abs(px[j][kb] - best))) kb = k; });
        if (kb < 0 || t.kind === 'band' || tip.childElementCount >= 5) return;
        xv = t.x[kb];
        const row = h('div', 'tip__row'), key = h('i', 'key key--line'); key.style.background = colorOf(t.name || '');
        const err = t.y_err && finite(t.y_err[kb]) ? ` ± ${sigfig(t.y_err[kb], 2)}` : '';
        row.append(key, h('b', null, yText(t.y[kb]) + err), h('span', null, t.name || ''));
        tip.append(row);
      });
      if (xv !== null) tip.prepend(h('div', 'tip__x', `${fig.x_title || 'x'}: ${trimZeros(sigfig(xv, 6))}`));   // 89, not 89.0000
      tip.hidden = false;
      const left = best + 14 + 220 > W ? best - 14 - Math.min(220, tip.offsetWidth) : best + 14;
      tip.style.transform = `translate(${Math.max(0, left)}px, ${M.t}px)`;
    }
    const hide = () => { tip.hidden = true; cross.setAttribute('visibility', 'hidden'); };
    hit.addEventListener('pointermove', e => show(e.clientX - svg.getBoundingClientRect().left));
    hit.addEventListener('pointerleave', hide);
    svg.setAttribute('tabindex', '0');
    let kx = (M.l + W - M.r) / 2;
    svg.addEventListener('focus', () => show(kx));
    svg.addEventListener('blur', hide);
    svg.addEventListener('keydown', e => {
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      e.preventDefault(); kx = Math.min(W - M.r, Math.max(M.l, kx + (e.key === 'ArrowRight' ? 1 : -1) * (W - M.l - M.r) / 60)); show(kx);
    });
  }
  new ResizeObserver(() => draw()).observe(box);
  return wrap;
}

function renderTable(tbl) {
  const scroll = h('div', 'chart__table'), table = h('table'), thead = h('thead'), head = h('tr');
  (tbl.columns || []).forEach(c => head.append(h('th', null, tr(String(c)))));
  thead.append(head); table.append(thead);
  const tb = h('tbody');
  (tbl.rows || []).forEach(r => {
    const row = h('tr');
    r.forEach(v => row.append(h('td', typeof v === 'number' ? 'n' : null, typeof v === 'number' ? trimZeros(sigfig(v, 5)) : tr(String(v ?? '')))));
    tb.append(row);
  });
  table.append(tb); scroll.append(table);
  return scroll;
}
