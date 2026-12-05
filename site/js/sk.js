// Slovak for the strings the period and tides modules send in English (the profile module already sends Slovak).
// The data file is never edited: we translate at display time, and anything unknown is shown as it came.
import { sk, fixed, sigfig, trimZeros } from './format.js';

// Exact strings: figure titles, axis titles, trace names, mark labels, check names and sources, unit notes, table cells.
const EXACT = {
  // period
  'Period': 'Perióda',
  'Brightening amplitude (Kepler)': 'Amplitúda zjasnenia (Kepler)',
  'Light curve with the brightenings we found': 'Svetelná krivka s nájdenými zjasneniami',
  'Periodogram, Kepler: brightening comb on the left, tidal oscillations at 90 and 91': 'Periodogram, Kepler: vľavo hrebeň zjasnení, pri 90 a 91 slapové kmity',
  'All brightenings overlaid': 'Všetky zjasnenia cez seba',
  'Time, BJD − 2454833 (d)': 'Čas, BJD − 2454833 (d)',
  'Normalised flux (quiet level = 1)': 'Normovaný tok (pokojová úroveň = 1)',
  'f / f_orb (orbital harmonic number)': 'f / f_orb (poradie orbitálnej harmonickej)',
  'Lomb–Scargle power (fraction of variance)': 'Výkon Lomb–Scargle (podiel rozptylu)',
  'Brightening number n': 'Poradové číslo zjasnenia n',
  'Observed − computed time (h)': 'Pozorovaný − vypočítaný čas (h)',
  'Orbital phase (0 = brightening maximum)': 'Orbitálna fáza (0 = maximum zjasnenia)',
  'Brightness above the quiet level (%)': 'Jasnosť nad pokojovou úrovňou (%)',
  'brightening': 'zjasnenie',
  'dropped (gap at the maximum)': 'vyradené (medzera v maxime)',
  'power': 'výkon',
  'maximum': 'maximum',
  // tides
  'f1, the 90th harmonic': 'f1, 90. harmonická',
  'f2, the 91st harmonic': 'f2, 91. harmonická',
  'beat amplitude': 'amplitúda záznejov',
  'modes with S/N > 7': 'módy s S/N > 7',
  'beat period = orbital period': 'perióda záznejov = orbitálna perióda',
  'orbital period of the ephemeris': 'orbitálna perióda z efemeridy',
  'Oscillations after removing the brightening (Kepler)': 'Kmity po odstránení zjasnenia (Kepler)',
  'Beats of the 90th and 91st harmonics repeat once per orbit': 'Zázneje 90. a 91. harmonickej sa opakujú raz za obeh',
  'Amplitude (ppm)': 'Amplitúda (ppm)',
  'Flux minus brightening and other modes (ppm)': 'Tok bez zjasnenia a ostatných módov (ppm)',
  '90th + 91st harmonic': '90. + 91. harmonická',
  'envelope (beats)': 'obálka (zázneje)',
  'periastron (brightening)': 'periastrum (zjasnenie)',
  'modes with S/N ≥ 7, n ≥ 30': 'módov s S/N ≥ 7, n ≥ 30',
  'of them exact harmonics': 'z nich presné harmonické',
  'n − nearest integer': 'n − najbližšie celé číslo',
  'period (h)': 'perióda (h)',
  'amplitude (ppm)': 'amplitúda (ppm)',
  'exact harmonic': 'presná harmonická',
  'yes': 'áno', 'no': 'nie',
  // sample file
  'Kepler (folded)': 'Kepler (poskladaný)', 'amplitude': 'amplitúda', 'Power': 'Výkon', 'Flux (ppm)': 'Tok (ppm)',
  'modes': 'módov', 'exact harmonics': 'presné harmonické', 'Eccentricity e': 'Excentricita e', 'Inclination i': 'Sklon i',
  'Orbital phase (0 = maximum)': 'Orbitálna fáza (0 = maximum)',
};

// Strings with numbers in them. Numbers are re-printed with a decimal comma.
const PATTERNS = [
  [/^Periodogram, Kepler: the peaks sit on whole multiples of 1 \/ ([\d.]+) d$/, m => `Periodogram, Kepler: vrcholy ležia na celých násobkoch 1 / ${sk(m[1])} d`],
  [/^O − C: P = ([\d.]+) ± ([\d.]+) d \(Kepler alone ± ([\d.]+) d\)$/, m => `O − C: P = ${sk(m[1])} ± ${sk(m[2])} d (samotný Kepler ± ${sk(m[3])} d)`],
  [/^Kepler \((\d+) years\) resolves 90 and 91; one TESS sector \(([\d.]+) d\) does not$/, m => `Kepler (${m[1]} ${years(+m[1])}) rozlíši 90 a 91, jeden sektor TESS (${sk(m[2])} d) nie`],
  [/^Kepler, (\d+) years$/, m => `Kepler, ${m[1]} ${years(+m[1])}`],
  [/^TESS sector (\d+), ([\d.]+) d$/, m => `TESS, sektor ${m[1]}, ${sk(m[2])} d`],
  [/^SAMPLE · (.*)$/, m => `UKÁŽKA · ${tr(m[1])}`],
];
const years = n => (n === 1 ? 'rok' : n >= 2 && n <= 4 ? 'roky' : 'rokov');

/** English module string -> Slovak, or the original when unknown. */
export function tr(s) {
  if (typeof s !== 'string' || !s) return s;
  if (s in EXACT) return EXACT[s];
  for (const [re, f] of PATTERNS) { const m = s.match(re); if (m) return f(m); }
  return s;
}

// ---- explain texts: Slovak templates filled from the numbers, so they stay right when the data are rebuilt ----
const num = (n, k) => n?.[k]?.value;
const pct = (v, d = 2) => fixed(v * 100, d);
const grab = (text, re) => (text || '').match(re);   // numbers that exist only in the English sentence

function periodExplain(mod) {
  const n = mod.numbers || {}, P = num(n, 'period'), err = num(n, 'period_err');
  if (!Number.isFinite(P)) return null;
  const check = (mod.checks || []).find(c => /^period$/i.test(c.name));
  const nB = num(n, 'n_brightenings'), Pp = num(n, 'period_periodogram'), A = num(n, 'amplitude_kepler') ?? num(n, 'amplitude');
  const sc = num(n, 'amplitude_scatter'), At = num(n, 'amplitude_tess');
  const dec = err > 0 ? Math.max(0, -Math.floor(Math.log10(err))) : 3;
  const out = [`Hviezda sa zjasní každých ${fixed(P, 1)} dňa, práve keď sú si jej dve zložky najbližšie.`];
  out.push(`${nB ? `Zmerali sme časy ${nB} ${plural(nB, 'zjasnenia', 'zjasnení', 'zjasnení')} a dostali` : 'Dostali sme'} periódu ${fixed(P, dec)}${err ? ` ± ${fixed(err, dec)}` : ''} dňa${check ? `; katalóg uvádza ${trimZeros(sigfig(check.catalog, 6))}` : ''}.`);
  if (Number.isFinite(Pp)) out.push(`Druhá metóda, periodogram (ktoré opakujúce sa frekvencie sú v dátach), dáva ${fixed(Pp, 2)} dňa.`);
  if (Number.isFinite(A)) out.push(`Počas zjasnenia je hviezda v dátach vesmírneho ďalekohľadu Kepler jasnejšia o ${pct(A)} %${Number.isFinite(sc) ? ` a typický rozdiel medzi dvoma po sebe idúcimi zjasneniami je ${pct(sc)} %` : ''}.`);
  if (Number.isFinite(At)) {
    const m = grab(mod.explain, /\((\d+) brightenings, from ([\d.]+)% to ([\d.]+)%\)/);
    out.push(`TESS, neskorší vesmírny ďalekohľad, ktorý vidí červenšie svetlo, ukazuje ${pct(At)} %`
      + (m ? ` (${m[1]} ${plural(+m[1], 'zjasnenie', 'zjasnenia', 'zjasnení')}, od ${sk(m[2])} % do ${sk(m[3])} %)` : '')
      + ': časť rozdielu spôsobuje spracovanie dát a časť môže byť skutočná, lebo ohrev mení červené svetlo menej ako modré, to je však len hypotéza.');
  }
  return out.join(' ');
}

function tidesExplain(mod) {
  const n = mod.numbers || {}, f1 = num(n, 'f1'), f2 = num(n, 'f2'), bp = num(n, 'beat_period'), ba = num(n, 'beat_amplitude');
  if (!Number.isFinite(f1)) return null;
  const cat = name => (mod.checks || []).find(c => c.name.startsWith(name))?.catalog;
  const pCheck = (mod.checks || []).find(c => /^beat period/i.test(c.name));
  const out = [`Medzi zjasneniami obe hviezdy kmitajú s periódou približne ${fixed(24 / f1, 1)} hodiny.`];
  // the counts shown in the act (n_modes, n_harmonic) use S/N >= 7; the English text counts every peak, so say both
  const nm = num(n, 'n_modes'), nh = num(n, 'n_harmonic');
  const found = grab(mod.explain, /We found (\d+) oscillations[^;]*; (\d+) of them/);
  if (Number.isFinite(nm)) out.push(`Našli sme ${nm} ${plural(nm, 'kmit', 'kmity', 'kmitov')} s frekvenciou nad 30-násobkom orbitálnej a s pomerom signálu k šumu S/N ≥ 7 (vrchol aspoň 7-krát vyšší ako šum)`
    + (Number.isFinite(nh) ? `; ${nh} z nich leží presne na celočíselných násobkoch orbitálnej frekvencie, tak presne, ako to dokážu rozlíšiť štyri roky dát z Keplera` : '')
    + (found ? ` (ak započítame aj slabšie vrcholy, je ich ${found[1]}, z toho ${found[2]} presných)` : '')
    + ': slapy pri každom tesnom prelete rozozvučia hviezdy, ako keď udrieme do zvona.');
  const amp = grab(mod.explain, /(\d+) and (\d+) ppm/);
  if (Number.isFinite(f2)) out.push(`Dva najsilnejšie sú 90. a 91. násobok, ${sk(f1.toFixed(5))} a ${sk(f2.toFixed(5))} cyklu za deň`
    + (cat('f1') ? ` (katalóg ${trimZeros(sigfig(cat('f1'), 6))} a ${trimZeros(sigfig(cat('f2'), 6))})` : '')
    + (amp ? `, s amplitúdou ${amp[1]} a ${amp[2]} ppm (milióntin jasnosti)` : '') + '.');
  if (Number.isFinite(bp)) {
    const loud = grab(mod.explain, /loudest ([\d.]+) days (before|after) closest approach/);
    out.push(`Spolu vytvárajú zázneje (striedavo sa dostávajú do fázy a z fázy) s periódou ${fixed(bp, 2)} dňa`
      + (pCheck ? `, čo je orbitálna perióda s presnosťou ${trimZeros(sigfig(pCheck.rel_diff * 100, 1))} %` : '')
      + (Number.isFinite(ba) ? `, a s celkovým rozkmitom ${fixed(ba, 2)} % (katalóg približne 0,1 %)` : '')
      + (loud ? `, najsilnejšie ${sk(loud[1])} dňa ${loud[2] === 'before' ? 'pred najtesnejším priblížením' : 'po najtesnejšom priblížení'}` : '') + '.');
  }
  const tess = grab(mod.explain, /One TESS sector lasts only (\d+) days/);
  if (tess) out.push(`Jeden sektor TESS trvá iba ${tess[1]} dní, menej ako jeden obeh, preto tam oba vrcholy splynú do jedného: objav si vyžadoval roky pozorovaní Keplera.`);
  return out.join(' ');
}

const plural = (n, one, few, many) => (n === 1 ? one : n >= 2 && n <= 4 ? few : many);

/** Slovak explain text for a module; the profile module is already Slovak. Falls back to the original. */
export function explainSk(name, mod, sample) {
  if (sample) return 'Ukážkový text: skutočné vysvetlenie sa zobrazí, keď zostavíte data/koi54.json.';
  try {
    const t = name === 'period' ? periodExplain(mod) : name === 'tides' ? tidesExplain(mod) : null;
    return t || mod.explain;
  } catch (err) {
    console.warn('explain template failed, showing the original', err);
    return mod.explain;
  }
}
