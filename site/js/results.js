// Results section: one "act" per question, built from data.modules and the mapping in config.js.
import { ACTS, LABELS, DIGITS, NOTES } from './config.js';
import { renderFigure } from './charts.js';
import { display, fmt, decimalsFor, isShortUnit, sigfig, trimZeros } from './format.js';
import { tr, explainSk } from './sk.js';

const h = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const trim = trimZeros;   // 41,80500 -> 41,805
const EN = /\b(the|and|of|with|we)\b/i;   // text the translation layer did not cover keeps lang="en" for screen readers

function pickFigures(mod, specs, used) {
  const figs = (mod.figures || []).filter(f => !used.has(f.id));
  const out = [];
  for (const s of specs) {
    let f = figs.find(f => f.id === s.id && !out.includes(f));
    if (!f && s.keywords) f = figs.find(f => !out.includes(f) && s.keywords.some(k => (f.title || '').toLowerCase().includes(k.toLowerCase())));
    if (f) out.push(f);
  }
  for (const f of figs) { if (out.length >= specs.length) break; if (!out.includes(f) && !f.table) out.push(f); }
  out.forEach(f => used.add(f.id));
  return out;
}

function numberCell(key, num) {
  const d = display(num.value, num.unit), cell = h('div', 'fact');
  cell.append(h('dt', null, LABELS[key] || key.replace(/_/g, ' ')));
  const dd = h('dd');
  dd.append(h('span', 'fact__v', fmt(d.value, DIGITS[key])));
  if (d.unit && isShortUnit(d.unit)) dd.append(h('span', 'fact__u', (d.unit === '°' ? '' : ' ') + d.unit));
  cell.append(dd);
  if (d.unit && !isShortUnit(d.unit)) cell.append(h('dd', 'fact__note', tr(d.unit)));
  if (NOTES[key]) cell.append(h('dd', 'fact__note', NOTES[key]));
  return cell;
}

function heroFigure(act, nums) {
  const n = nums[act.hero.key];
  const box = h('div', 'hero-num');
  box.append(h('p', 'hero-num__label', LABELS[act.hero.key] || act.hero.key));
  if (!n) { box.append(h('p', 'hero-num__v', '—')); return box; }
  const d = display(n.value, n.unit), e = act.hero.err && nums[act.hero.err] ? display(nums[act.hero.err].value, nums[act.hero.err].unit) : null;
  const dec = e ? decimalsFor(e.value) : DIGITS[act.hero.key];
  const v = h('p', 'hero-num__v');
  v.append(h('span', null, fmt(d.value, dec)));
  if (d.unit) v.append(h('span', 'hero-num__u', d.unit));
  box.append(v);
  if (e) box.append(h('p', 'hero-num__err', `± ${fmt(e.value, dec)} ${e.unit} · ${act.hero.errLabel || 'neistota'}`));
  return box;
}

function checkRow(c) {
  const ours = display(c.ours, c.unit), cat = display(c.catalog, c.unit);
  const sig = Math.min(8, Math.max(4, Math.ceil(-Math.log10(c.rel_diff || 1e-8)) + 1));   // enough digits to see the difference
  const li = h('li', 'check ' + (c.ok ? 'is-ok' : 'is-bad'));
  const st = h('span', 'check__st'); st.append(h('i', null, c.ok ? '✓' : '✗'), document.createTextNode(c.ok ? ' zhoda' : ' nezhoda'));
  li.append(st, h('span', 'check__name', tr(c.name)));
  const cmp = h('span', 'check__cmp');
  const withUnit = (s, u) => (u === '°' ? s + u : `${s} ${u}`.trim());
  // catalog values are short literals (41.805, 0.7): show them as published, not rounded to `sig`
  cmp.append(h('b', null, withUnit(trim(sigfig(ours.value, sig)), ours.unit)), document.createTextNode(' náš  ·  '),
    h('b', null, withUnit(trim(sigfig(cat.value, 10)), cat.unit)), document.createTextNode(' katalóg'));
  li.append(cmp);
  li.append(h('span', 'check__tol', `odchýlka ${trim(sigfig(c.rel_diff * 100, 2))} %, povolené ±${trim(sigfig(c.tolerance * 100, 2))} %`));
  if (c.source) li.append(h('span', 'check__src', tr(c.source)));
  return li;
}

export function renderResults(root, data, sample = false) {
  const used = {}, claimed = {};
  // checks: each act claims the ones matching its regex; leftovers go to the module's last act
  ACTS.forEach(a => {
    const mod = data.modules?.[a.module]; if (!mod) return;
    claimed[a.module] ??= new Set();
    a._checks = (mod.checks || []).filter(c => !claimed[a.module].has(c) && a.checks.test(c.name));
    a._checks.forEach(c => claimed[a.module].add(c));
  });
  ACTS.forEach((a, i) => {
    const last = ACTS.findLastIndex(b => b.module === a.module) === i;
    if (last) (data.modules?.[a.module]?.checks || []).forEach(c => { if (!claimed[a.module].has(c)) a._checks.push(c); });
  });

  ACTS.forEach((act, i) => {
    const mod = data.modules?.[act.module];
    const sec = h('section', 'act' + (i % 2 ? ' act--flip' : '')); sec.id = 'act-' + act.id;
    const head = h('header', 'act__head');
    head.append(h('span', 'act__n', act.n), h('p', 'kicker', act.title[0]));
    const q = h('h3', 'act__q'); q.textContent = act.question; head.append(q);
    head.append(h('p', 'act__deck', act.title[1]));
    const top = h('div', 'act__top'); top.append(head); sec.append(top);

    if (!mod || mod.status !== 'ok') {
      const note = h('div', 'act__error');
      note.append(h('p', 'kicker', 'Modul nie je k dispozícii'),
        h('p', null, `Modul ${act.module} nevrátil výsledok${mod?.error ? ': ' + String(mod.error).replace(/\.?$/, '.') : '.'} Zvyšok stránky funguje normálne.`));
      sec.append(note); root.append(sec); return;
    }
    const nums = mod.numbers || {};
    top.append(heroFigure(act, nums));
    const dl = h('dl', 'facts');
    act.numbers.filter(k => nums[k]).forEach(k => dl.append(numberCell(k, nums[k])));
    if (dl.childElementCount) sec.append(dl);
    const charts = h('div', 'act__charts');
    used[act.module] ??= new Set();
    pickFigures(mod, act.figures, used[act.module]).forEach(f => renderFigure(f, charts));
    sec.append(charts);
    const notes = h('div', 'act__notes');
    if (act._checks?.length) {
      const box = h('div', 'act__checks'), ul = h('ul', 'checks');
      act._checks.forEach(c => ul.append(checkRow(c)));
      box.append(h('p', 'kicker checks__k', 'Naše hodnoty a katalóg'), ul); notes.append(box);
    }
    const text = act.explain ? explainSk(act.module, mod, sample) : '';
    if (text) {
      const ex = h('blockquote', 'explain', text);
      if (EN.test(text)) ex.lang = 'en';
      notes.append(ex);
    }
    if (notes.childElementCount) sec.append(notes);
    root.append(sec);
  });

  // charts slide in from their side as they enter the viewport
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); } }),
    { rootMargin: '0px 0px -12% 0px' });
  root.querySelectorAll('.chart').forEach(c => io.observe(c));
}
