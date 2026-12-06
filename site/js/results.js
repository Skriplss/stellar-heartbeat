// Results section: one "act" per question, built from data.modules and the mapping in config.js.
import { ACTS, LABELS, DIGITS, NOTES, CHECK_NOTES } from './config.js';
import { renderFigure } from './charts.js';
import { display, fmt, decimalsFor, isShortUnit, sigfig, trimZeros } from './format.js';
import { tr } from './sk.js';

const h = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const trim = trimZeros;   // 41,80500 -> 41,805

function pickFigures(mod, specs, used) {
  const figs = (mod.figures || []).filter(f => !used.has(f.id));
  const out = [], taken = f => out.some(o => o.fig === f);
  for (const s of specs) {
    let f = figs.find(f => f.id === s.id && !taken(f));
    if (!f && s.keywords) f = figs.find(f => !taken(f) && s.keywords.some(k => (f.title || '').toLowerCase().includes(k.toLowerCase())));
    if (f) out.push({ fig: f, spec: s });
  }
  for (const f of figs) { if (out.length >= specs.length) break; if (!taken(f) && !f.table) out.push({ fig: f, spec: null }); }
  out.forEach(o => used.add(o.fig.id));
  return out;
}

// A number as prose: formatted like the facts (the hero number and *_err keys with the digits their uncertainty
// needs), short unit after a no-break space, long unit notes left out. null if the module did not send it.
function numberText(key, nums, act) {
  const n = nums[key];
  if (!n || !Number.isFinite(n.value)) return null;
  const d = display(n.value, n.unit);
  const errKey = key === act.hero.key ? act.hero.err : key.endsWith('_err') ? key : null;
  const err = errKey && nums[errKey] ? display(nums[errKey].value, nums[errKey].unit).value : null;
  const s = fmt(d.value, DIGITS[key] ?? (err ? decimalsFor(err) : null));
  if (!d.unit || !isShortUnit(d.unit)) return s;
  return s + (d.unit === '°' ? '' : '\u00a0') + d.unit;
}
// "{key}" -> number; a sentence with a number the data lack is dropped whole, never shown as "{key}" or "—"
function fillText(tpl, nums, act) {
  return (tpl || '').split(/(?<=[.!?])\s+(?=\p{Lu})/u).map(sentence => {
    let ok = true;
    const out = sentence.replace(/\{(\w+)\}/g, (_, k) => numberText(k, nums, act) ?? (ok = false, ''));
    return ok ? out : null;
  }).filter(Boolean).join(' ');
}

// "?" on a chart or a check row: a modal with what it rests on, the formulas and every symbol in them.
// help = { basis: [paragraph, ...], formulas: [[formula, sentence], ...], symbols: [[symbol, meaning], ...] } from
// config.js. All strings are trusted HTML written there (sub/sup, &lt;), so they go in as innerHTML.
let dialog, opener;
const html = (tag, cls, s) => { const e = h(tag, cls); e.innerHTML = s; return e; };
function showHelp(title, help, button) {
  if (!dialog) {
    dialog = h('dialog', 'help'); dialog.setAttribute('aria-labelledby', 'help-t');
    dialog.addEventListener('close', () => opener?.focus());
    dialog.addEventListener('click', e => { if (e.target === dialog) dialog.close(); });   // click on the backdrop
    document.body.append(dialog);
  }
  const box = h('div', 'help__in'), close = h('button', 'help__close', '×');
  close.type = 'button'; close.setAttribute('aria-label', 'Zavrieť'); close.addEventListener('click', () => dialog.close());
  const t = h('h2', 'help__t', 'Na čom to stojí'); t.id = 'help-t';
  box.append(close, h('p', 'help__of', title), t, h('p', 'kicker help__k', 'Základ'), ...[].concat(help.basis).map(p => html('p', 'help__p', p)));
  if (help.formulas?.length) {
    const ol = h('ol', 'help__f');
    help.formulas.forEach(([f, s]) => { const li = h('li'); li.append(html('p', 'help__eq', f), html('p', 'help__s', s)); ol.append(li); });
    box.append(h('p', 'kicker help__k', 'Vzorce'), ol);
  }
  if (help.symbols?.length) {
    const dl = h('dl', 'help__sym');
    help.symbols.forEach(([k, v]) => dl.append(html('dt', null, k), html('dd', null, v)));
    box.append(h('p', 'kicker help__k', 'Čo znamenajú písmená'), dl);
  }
  dialog.replaceChildren(box);
  opener = button;
  dialog.showModal();
  dialog.scrollTop = 0;
}
function helpButton(title, help) {
  const b = h('button', 'help-btn', '?'); b.type = 'button';
  b.setAttribute('aria-label', `Vysvetlenie a vzorce: ${title}`);
  b.addEventListener('click', () => showHelp(title, help, b));
  return b;
}

// One screen: the chart and, beside it, what it shows and what follows from it. Without a text the chart runs wide.
// One view: a chart card and the text beside it (what it shows, how it was measured, what follows).
function figureView(act, { fig, spec }, nums, chartHost) {
  const see = fillText(spec?.text?.see, nums, act), how = fillText(spec?.text?.how, nums, act), means = fillText(spec?.text?.means, nums, act);
  const card = renderFigure(fig, chartHost, { reserve: spec?.toggle ? 46 : 0 });   // the view switch takes ≈ 46 px
  if (spec?.help) {
    card.classList.add('chart--help');
    card.append(helpButton(card.querySelector('.chart__title')?.textContent || act.title[0], spec.help));
  }
  let text = null;
  if (see || means) {
    text = h('div', 'fig-block__text');
    text.append(h('p', 'fig-block__act', `${act.n} · ${act.title[0]}`));
    if (see) text.append(h('p', 'kicker', 'Čo vidíme'), h('p', 'fig-block__see', see));
    if (how) text.append(h('p', 'kicker', 'Ako sme to merali'), h('p', 'fig-block__see fig-block__how', how));
    if (means) text.append(h('p', 'kicker', 'Čo z toho plynie'), h('p', 'fig-block__means', means));
  }
  return { card, text };
}

// One screen. Several picks (specs with the same `toggle.group`) share it: a switch on the chart swaps chart and text.
function figureBlock(act, picks, nums, flip) {
  const block = h('div', 'act__block fig-block');
  const chart = h('div', 'fig-block__chart'); block.append(chart);
  const views = picks.map(p => figureView(act, p, nums, chart));
  if (!views.some(v => v.text)) block.classList.add('fig-block--wide');
  else if (flip) block.classList.add('fig-block--flip');
  views.forEach(v => v.text && block.append(v.text));
  if (views.length > 1) {
    const show = k => views.forEach((v, n) => {
      v.card.hidden = n !== k; if (v.text) v.text.hidden = n !== k;
      v.card.querySelectorAll('.fig-toggle button').forEach((b, m) => b.setAttribute('aria-pressed', String(m === k)));
    });
    views.forEach(v => {
      const bar = h('div', 'fig-toggle'); bar.setAttribute('role', 'group'); bar.setAttribute('aria-label', 'Prepnúť graf');
      picks.forEach((p, k) => {
        const b = h('button', null, p.spec.toggle.label); b.type = 'button';
        b.addEventListener('click', () => { show(k); views[k].card.querySelector(`.fig-toggle button:nth-child(${k + 1})`)?.focus(); });
        bar.append(b);
      });
      v.card.querySelector('.chart__title')?.after(bar);
    });
    show(0);
  }
  return block;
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

// one check in the closing summary: our value and the catalog's. A quantity the light curve only bounds
// (CHECK_NOTES with a range) shows our range instead, and passes when the catalog value lies in it.
function checkChip(c, label) {
  const note = CHECK_NOTES.find(([re]) => re.test(c.name)), range = note?.[3]?.range;
  const ours = display(c.ours, c.unit), cat = display(c.catalog, c.unit);
  const u = s => (ours.unit === '°' ? s + '°' : `${s} ${ours.unit}`.trim());
  const sig = /^period$/i.test(c.name) ? 8 : Math.min(8, Math.max(4, Math.ceil(-Math.log10(c.rel_diff || 1e-8)) + 1));   // enough digits to see the difference
  const ok = range ? c.catalog >= range[0] && c.catalog <= range[1] : c.ok;
  const li = h('li', 'sum-check ' + (ok ? 'is-ok' : 'is-bad'));
  const st = h('span', 'sum-check__st', ok ? '✓' : '✗'); st.setAttribute('role', 'img'); st.setAttribute('aria-label', ok ? 'zhoda s katalógom' : 'nezhoda s katalógom');
  li.append(st, h('span', 'sum-check__k', label), h('b', null, range ? `${range[0]}–${u(range[1])}` : u(trim(sigfig(ours.value, sig)))),
    h('span', 'sum-check__cat', `katalóg ${u(trim(sigfig(cat.value, 10)))}`));   // catalog values are short literals: as published
  if (note?.[2]) li.append(helpButton(tr(c.name), note[2]));
  return li;
}

// the closing screen before the practical part: the four questions, each with its short answer and its checks
function summaryBlock(data) {
  const block = h('section', 'act__block summary'); block.id = 'zhrnutie'; block.setAttribute('aria-labelledby', 'summary-t');
  const t = h('h3', 'summary__t', 'Naše štyri otázky'); t.id = 'summary-t';
  const ol = h('ol', 'summary__list');
  ACTS.forEach(act => {
    const mod = data.modules?.[act.module], ok = mod?.status === 'ok';
    const li = h('li', 'summary__row'), q = h('a', 'summary__q'); q.href = '#act-' + act.id;
    q.append(h('span', 'summary__n', act.n), h('span', null, act.question));
    li.append(q, h('p', 'summary__a', ok ? fillText(act.summary.text, mod.numbers || {}, act) : `Modul ${act.module} nevrátil výsledok.`));
    const ul = h('ul', 'summary__checks');
    if (ok) act.summary.checks.forEach(([re, label]) => { const c = (mod.checks || []).find(c => re.test(c.name)); if (c) ul.append(checkChip(c, label)); });
    if (ul.childElementCount) li.append(ul);
    ol.append(li);
  });
  block.append(h('p', 'kicker', 'Zhrnutie'), t, ol);
  return block;
}

export function renderResults(root, data) {
  const used = {};

  // the question list next to the results heading: one link per act
  document.getElementById('toc')?.replaceChildren(...ACTS.map(act => {
    const a = h('a'); a.href = '#act-' + act.id;
    a.append(h('span', 'toc__n', act.n), h('span', 'toc__q', act.question), h('span', 'toc__t', act.title[0]));
    const li = h('li'); li.append(a); return li;
  }));

  ACTS.forEach((act, i) => {
    const mod = data.modules?.[act.module];
    const sec = h('section', 'act' + (i % 2 ? ' act--flip' : '')); sec.id = 'act-' + act.id;
    const head = h('header', 'act__head');
    head.append(h('span', 'act__n', act.n), h('p', 'kicker', act.title[0]));
    const q = h('h3', 'act__q'); q.textContent = act.question; head.append(q);
    head.append(h('p', 'act__deck', act.title[1]));
    // first screen of the act: question, deck, the hero number and the facts
    const intro = h('div', 'act__block act__intro'), top = h('div', 'act__top');
    top.append(head); intro.append(top); sec.append(intro);

    if (!mod || mod.status !== 'ok') {
      const note = h('div', 'act__error');
      note.append(h('p', 'kicker', 'Modul nie je k dispozícii'),
        h('p', null, `Modul ${act.module} nevrátil výsledok${mod?.error ? ': ' + String(mod.error).replace(/\.?$/, '.') : '.'} Zvyšok stránky funguje normálne.`));
      intro.append(note); root.append(sec); return;
    }
    const nums = mod.numbers || {};
    top.append(heroFigure(act, nums));
    const dl = h('dl', 'facts');
    act.numbers.filter(k => nums[k]).forEach(k => dl.append(numberCell(k, nums[k])));
    if (dl.childElementCount) intro.append(dl);
    used[act.module] ??= new Set();
    const groups = [];                       // consecutive picks with the same toggle group share one screen
    for (const p of pickFigures(mod, act.figures, used[act.module])) {
      const last = groups.at(-1), g = p.spec?.toggle?.group;
      if (g && last && last[0].spec?.toggle?.group === g) last.push(p); else groups.push([p]);
    }
    groups.forEach((g, j) => sec.append(figureBlock(act, g, nums, j % 2 === 1)));
    root.append(sec);
  });
  root.append(summaryBlock(data));

  // charts slide in from their side as they enter the viewport
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); } }),
    { rootMargin: '0px 0px -12% 0px' });
  root.querySelectorAll('.chart').forEach(c => io.observe(c));
}
