// What goes where in the results section. Edit this file, not the renderers.
//
// figures: tried in order. A figure is chosen by its exact `id` first, then by keywords in its title
// (case-insensitive, any keyword matches). If nothing matches, the first unused figures of the module are shown.
// checks: a regex on the check name; checks no act claims are shown in the last act of that module.
// numbers: keys from modules[...].numbers; `hero` is the big figure, `err` its uncertainty.

export const ACTS = [
  {
    id: 'period', module: 'period', n: '01',
    question: 'Je tu perióda?', title: ['Periodicita', 'Jeden úder každých 41,8 dňa'],
    hero: { key: 'period', err: 'period_err' },
    numbers: ['t0', 'period_periodogram', 'n_brightenings'],
    checks: /period/i,
    explain: true,
    figures: [
      { id: 'period-4', keywords: ['o − c', 'o-c', 'observed − computed'] },
      { id: 'period-2', keywords: ['comb', 'whole multiples'] },
    ],
  },
  {
    id: 'amplitude', module: 'period', n: '02',
    question: 'O koľko sa zjasní?', title: ['Amplitúda', 'Sedem tisícin jasnosti'],
    hero: { key: 'amplitude', err: 'amplitude_scatter', errLabel: 'rozptyl medzi jednotlivými údermi' },
    numbers: ['amplitude_kepler', 'amplitude_tess', 'amplitude_scatter'],
    checks: /amplitude|bright/i,
    explain: false,
    figures: [
      { id: 'period-5', keywords: ['overlaid', 'all brightenings'] },
      { id: 'period-1', keywords: ['light curve with'] },
    ],
  },
  {
    id: 'profile', module: 'profile', n: '03',
    question: 'Ako vyzerá úder a prečo?', title: ['Profil', 'Tvar prezrádza dráhu'],
    hero: { key: 'e' },
    numbers: ['i', 'omega', 'fwhm', 'rise_time', 'decay_time', 'asymmetry', 'periastron_distance_rstar'],
    checks: /.*/,
    explain: true,
    figures: [
      { id: 'profile-3a', keywords: ['average', 'priemerné zjasnenie'] },
      { id: 'profile-5', keywords: ['χ²', 'chi', 'určuje e'] },
    ],
  },
  {
    id: 'tides', module: 'tides', n: '04',
    question: 'A to zvonenie?', title: ['Slapy', 'Hviezdy, ktoré zvonia do rytmu'],
    hero: { key: 'f1_harmonic' },
    numbers: ['f2_harmonic', 'f1', 'f2', 'beat_period', 'beat_amplitude', 'n_modes', 'n_harmonic'],
    checks: /.*/,
    explain: true,
    figures: [
      { id: 'tides-1', keywords: ['oscillations after removing', 'amplitude spectrum'] },
      { id: 'tides-3', keywords: ['beats'] },
    ],
  },
];

// Display names and decimals for number keys. Missing keys get a readable default.
export const LABELS = {
  period: 'Orbitálna perióda', period_err: 'Neistota periódy', t0: 'Referenčné zjasnenie, t0',
  period_periodogram: 'Perióda z periodogramu', n_brightenings: 'Zmerané zjasnenia',
  amplitude: 'Amplitúda zjasnenia', amplitude_scatter: 'Rozptyl medzi údermi',
  amplitude_kepler: 'Kepler', amplitude_tess: 'TESS',
  e: 'Excentricita e', i: 'Sklon dráhy i', omega: 'Argument periastra ω', fwhm: 'Šírka v polovici výšky',
  rise_time: 'Čas nárastu', decay_time: 'Čas poklesu', asymmetry: 'Asymetria (pokles / nárast)',
  periastron_distance_rstar: 'Vzdialenosť v periastre',
  f1: 'f1, 90. harmonická', f2: 'f2, 91. harmonická', f1_harmonic: 'f1 / f_orb', f2_harmonic: 'f2 / f_orb',
  beat_period: 'Perióda záznejov', beat_amplitude: 'Amplitúda záznejov', n_modes: 'Nájdené módy kmitov', n_harmonic: 'Presné harmonické',
};
// a half-sentence under a number that would otherwise look inconsistent with another part of the page
export const NOTES = {
  periastron_distance_rstar: 'z nášho fitu excentricity; 3D príbeh vyššie počíta s katalógovou dráhou, preto je tam číslo o niečo iné',
};

export const DIGITS = { t0: 3, e: 3, i: 1, omega: 1, f1: 5, f2: 5, f1_harmonic: 3, f2_harmonic: 3, beat_period: 2, asymmetry: 2 };

// Chart series colours, in fixed order (validated on the dark chart surface).
export const SERIES = ['var(--s1)', 'var(--s2)', 'var(--s3)'];
