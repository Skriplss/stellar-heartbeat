// Slovak for the strings the period and tides modules send in English (the profile module already sends Slovak).
// The data file is never edited: we translate at display time, and anything unknown is shown as it came.
import { sk } from './format.js';

// Exact strings: figure titles, axis titles, trace names, mark labels, check names and sources, unit notes, table cells.
const EXACT = {
  // period
  'Period': 'Perióda',
  'Brightening amplitude (Kepler)': 'Amplitúda zjasnenia (Kepler)',
  'Light curve with the brightenings we found': 'Svetelná krivka s nájdenými zjasneniami',
  'Periodogram, Kepler: brightening comb on the left, tidal oscillations at 90 and 91': 'Periodogram, Kepler: vľavo hrebeň zjasnení, pri 90 a 91 slapové kmity',
  'All brightenings overlaid': 'Všetky zjasnenia cez seba',
  'All brightenings overlaid, whole orbit': 'Všetky zjasnenia cez seba, celý obeh',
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
  'modes Welsh et al. could see: S/N > 7 in 322 d = S/N > 15 in our 1470 d': 'módy viditeľné pre Welsh et al.: S/N > 7 v 322 d = S/N > 15 v našich 1470 d',
  'Kepler prediction ± 1σ': 'predpoveď z Keplera ± 1σ',
  'beat period = orbital period': 'perióda záznejov = orbitálna perióda',
  'orbital period of the ephemeris': 'orbitálna perióda z efemeridy',
  'Oscillations after removing the brightening (Kepler)': 'Kmity po odstránení zjasnenia (Kepler)',
  'Beats of the 90th and 91st harmonics repeat once per orbit': 'Zázneje 90. a 91. harmonickej sa opakujú raz za obeh',
  'Amplitude (ppm)': 'Amplitúda (ppm)',
  'Flux minus brightening and other modes (ppm)': 'Tok bez zjasnenia a ostatných módov (ppm)',
  '90th + 91st harmonic': '90. + 91. harmonická',
  'envelope (beats)': 'obálka (zázneje)',
  'loudest: the two waves in step': 'najhlasnejšie: obe vlny v rovnakej fáze',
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
  [/^O − C: P = ([\d.]+) ± ([\d.]+) d \(Kepler alone ± ([\d.]+) d\)$/, m => `O − C (pozorovaný mínus vypočítaný čas maxima, observed − computed): P = ${sk(m[1])} ± ${sk(m[2])} d (samotný Kepler ± ${sk(m[3])} d)`],
  [/^Kepler \((\d+) years\) resolves 90 and 91; one TESS sector \(([\d.]+) d\) does not$/, m => `Kepler (${m[1]} ${years(+m[1])}) rozlíši 90 a 91, jeden sektor TESS (${sk(m[2])} d) nie`],
  [/^Kepler, (\d+) years$/, m => `Kepler, ${m[1]} ${years(+m[1])}`],
  [/^TESS sector (\d+), ([\d.]+) d$/, m => `TESS, sektor ${m[1]}, ${sk(m[2])} d`],
  // period module, Kepler-only version: the mission names carry their years
  [/^Light curve, Kepler ([\d–]+) and TESS ([\d–]+), with the brightenings we found$/, m => `Svetelná krivka, Kepler ${m[1]} a TESS ${m[2]}, s nájdenými zjasneniami`],
  [/^Periodogram, Kepler ([\d–]+): the peaks sit on whole multiples of 1 \/ ([\d.]+) d$/, m => `Periodogram, Kepler ${m[1]}: vrcholy ležia na celých násobkoch 1 / ${sk(m[2])} d`],
  [/^Periodogram, Kepler ([\d–]+): brightening comb on the left, tidal oscillations at 90 and 91$/, m => `Periodogram, Kepler ${m[1]}: vľavo hrebeň zjasnení, pri 90 a 91 slapové kmity`],
  [/^O − C: P = ([\d.]+) ± ([\d.]+) d from Kepler ([\d–]+); TESS ([\d–]+): median ([+−-]?[\d.]+) h from the prediction$/,
    m => `O − C (pozorovaný mínus vypočítaný čas maxima, observed − computed): P = ${sk(m[1])} ± ${sk(m[2])} d z Keplera ${m[3]}; TESS ${m[4]}: medián ${sk(m[5])} h od predpovede`],
  [/^O − C: P = ([\d.]+) ± ([\d.]+) d from Kepler ([\d–]+)$/, m => `O − C (pozorovaný mínus vypočítaný čas maxima, observed − computed): P = ${sk(m[1])} ± ${sk(m[2])} d z Keplera ${m[3]}`],
  [/^All orbits overlaid, AFTER the filters \(F1–F4 of module profile \+ parabola per orbit\)$/, () => 'Všetky obehy cez seba, PO filtroch (F1–F4 zo šiestich filtrov modulu profilu + parabola na každý obeh)'],
  [/^All orbits overlaid, BEFORE the filters: raw SAP as in the files$/, () => 'Všetky obehy cez seba, PRED filtrami: surový tok SAP, ako je v súboroch'],
  [/^All brightenings overlaid: (.+)$/, m => `Všetky zjasnenia cez seba: ${m[1].replace(' vs ', ' a ')}`],
  [/^(Kepler|TESS) (\d{4}–\d{4}) \(\d+\)$/, m => `${m[1]} ${m[2]}`],   // legend of the overlaid orbits: no orbit count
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
