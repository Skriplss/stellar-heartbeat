# `koi54.json`: what is in it

Built by `python -m scripts.build_site_data` from the repo root (about 4 minutes, `tides` is the slow one).
The script runs `modules.period`, `modules.profile` and `modules.tides` with default arguments (catalog
ephemeris, cached data), exactly like `app.py`, plus `notebooks.D.scene.build_scene()`.

## Top level

| key | content |
|---|---|
| `generated` | ISO-8601 UTC time of the build |
| `sources` | `[{label, url}]`, Welsh et al. 2011 |
| `scene` | `build_scene()` output as is (bodies, `frames.t/sep/xy`, folded Kepler `lc`, `refs`, `sun`); floats rounded to 7 significant digits. `null` if it failed |
| `modules.period`, `modules.profile`, `modules.tides` | one module each, shape below |

## One module

```
status   "ok" | "error"       error  null | "short message"
explain  text to read aloud (profile: in Slovak, period and tides: in English)
numbers  {key: {value, unit}}      value is null if the module returned NaN
checks   [{name, ours, catalog, unit, tolerance, rel_diff, ok, source}]   tolerance and rel_diff are relative
figures  [{id, title, x_title, y_title, x_log, y_log, traces, marks}  or  {id, title, table: {columns, rows}}]
```

- `status: "error"` with filled fields means the module ran but a required key was missing
  (`core.contract.validate`); with empty fields it means `analyze()` raised.
- Trace: `{name, kind: "line" | "markers", x, y, y_err}`; `y_err` is an array (symmetric error bar) or `null`.
  Lines have sorted x. At most 3000 points per trace: lines are reduced by keeping the min and max of each
  of 1500 buckets (peaks survive), markers by keeping every k-th point. NaN points are dropped.
  If the original plot fixed an x range, points outside it are dropped.
- Mark: `{axis: "x" | "y", value, label}`: a full-height vertical (`axis: "x"`) or full-width horizontal
  (`axis: "y"`) dotted line in data units of that axis; `label` may be `""`.
- Numbers in `numbers` and `checks` keep 12 significant digits (t0 is a BJD), plot points 7.
- Figure ids are `<module>-<k>` where k is the position in `Result.figures` (1-based). A plot with several
  subplots is split into `<module>-<k>a`, `-<k>b`, ...; the subplot title, if any, is appended to `title`
  after a colon.
- Texts are plain (HTML tags removed). Profile texts are in Slovak with decimal commas, by its author's choice.

### What is lost in the conversion

- `profile-7`, `-8`, `-9` were interactive sliders in plotly; only the trace visible at start is exported
  (data + the model at the fitted/catalog value). The other slider positions are dropped.
- `profile-11`: the stars were drawn as plotly circle shapes; only the orbit line survives (no marks).
  Star positions: star 1 at (0, 0), periastron at the right end of the orbit (max x), apastron at min x.
- Plot subtitles (grey line under the profile titles), text annotations that are not on a mark line
  ("Q1"... labels, "loudest", "tidal oscillations (module tides)", "FWHM = ...", "zjasnenie: +0,7 %"),
  shaded bands (`vrect`: the catalog e ± 0.05 band in `profile-5`, one tidal period P/90 in `profile-3b`)
  and fixed y ranges are not exported.
- Table titles: DataFrames have none, so `title` is `""` for tables; see the descriptions below.

## period (English)

| id | title | x | y | traces | shows |
|---|---|---|---|---|---|
| `period-1` | Light curve with the brightenings we found | Time, BJD − 2454833 (d) | Normalised flux (quiet level = 1) | `Kepler`, `TESS` (markers), `brightening` (markers, one per timed brightening, slightly above the peak), `dropped (gap at the maximum)` | the whole light curve, Kepler 2009–13 and TESS 2019–24, with each found brightening marked |
| `period-2` | Periodogram, Kepler: the peaks sit on whole multiples of 1 / 41.80 d | f / f_orb (orbital harmonic number) | Lomb–Scargle power (fraction of variance) | `power` (line) | low-frequency periodogram: a comb of peaks at harmonics 1–20; marks at 1..20 |
| `period-3` | Periodogram, Kepler: brightening comb on the left, tidal oscillations at 90 and 91 | f / f_orb | Lomb–Scargle power | `power` (line) | full periodogram up to ~96 f_orb: comb on the left, tidal peaks at 90 and 91 (marks 90, 91) |
| `period-4` | O − C: P = … ± … d (Kepler alone ± … d) | Brightening number n | Observed − computed time (h) | `Kepler`, `TESS` (markers with `y_err`) | timing residuals of each brightening against the fitted period; flat = period constant; mark y = 0 |
| `period-5` | All brightenings overlaid | Orbital phase (0 = brightening maximum) | Brightness above the quiet level (%) | `Kepler (N)`, `TESS (N)` (markers) | all brightenings folded on top of each other; mark x = 0 "maximum" |

| numbers key | unit | meaning |
|---|---|---|
| `period` | d | orbital period from brightening times (Kepler + TESS) |
| `period_err` | d | its 1σ error |
| `t0` | BJD | time of a brightening maximum (reference epoch) |
| `amplitude` | fraction | median brightening amplitude (= Kepler); ×100 for % |
| `amplitude_scatter` | fraction | spread of amplitudes (MAD sigma) |
| `amplitude_kepler` | fraction | median amplitude, Kepler |
| `amplitude_tess` | fraction | median amplitude, TESS |
| `period_kepler` | d | period from Kepler only |
| `period_err_kepler` | d | its error |
| `period_periodogram` | d | period from the periodogram comb (second method) |
| `n_brightenings` | "" | number of brightenings timed |

Checks: `Period`, `Brightening amplitude (Kepler)`.

## profile (Slovak)

| id | title | x | y | traces | shows |
|---|---|---|---|---|---|
| `profile-1` | Surový tok SAP z Keplera, pred našimi filtrami | Čas, BJD − 2454833 (d) | Tok SAP / jeho celkový medián | 4 marker traces `poloha CCD 1..4: Q…` | raw Kepler flux before cleaning: each quarter at a different level because the star fell on another CCD |
| `profile-2` | (table) | | | columns `krok`, `Kepler: odstránené`, `Kepler: zostáva`, `TESS: odstránené`, `TESS: zostáva`, `prečo` | cleaning steps F0…: how many points each filter removed and why |
| `profile-3a` | Priemerné zjasnenie: N zjasnení z Keplera, poskladaných cez seba | Orbitálna fáza (0 = maximum zjasnenia) | Normovaný tok (pokojová úroveň = 1) | `body` (markers), `medián v intervale` (markers + `y_err`), `model` (line) | the mean brightening with the fitted tidal model; marks: `vrchol` (peak), two `polovica výšky` (half height), `10 % (začiatok)`, `10 % (koniec)` |
| `profile-3b` | (same title) | Orbitálna fáza | Dáta − model (ppm) | `dáta − model` (line) | residuals under 3a: the ~11 h tidal ripple the model leaves out; mark y = 0. Shares x with 3a |
| `profile-4` | (table) | | | columns `veličina`, `z dát`, `dáta, priemer za 11 h`, `hladký model (→ výsledok)`, `model, priemer za 11 h`, `jednotka / poznámka` | FWHM, rise, decay, asymmetry, dip, amplitude measured four ways, then the fit results (e, free i/ω, periastron distance, χ²/ν); values are strings with decimal commas |
| `profile-5` | Ako presne svetelná krivka určuje e | excentricita e (pevná pri každom fite) | χ²/ν najlepšieho fitu | `sklon pevne 5,5° (katalóg)`, `sklon voľný` (lines) | χ² valley over e: narrow with i fixed, flat with i free; mark at our e |
| `profile-6` | Tá istá hviezda, dva teleskopy: Kepler (2009–13) a TESS (2019–24) | Orbitálna fáza | Normovaný tok | `Kepler`, `TESS` (lines) | mean brightening profile from both telescopes; TESS peak lower |
| `profile-7` | Ako pretiahnutie dráhy určuje šírku zjasnenia | Orbitálna fáza | Zjasnenie, škálované (vrchol = 1) | `KOI-54, Kepler` (markers), `model, excentricita e = …` (line) | our scaled profile vs the model at the fitted e (slider in the app) |
| `profile-8` | Ako sklon dráhy mení tvar (0° = pohľad zhora, ako pri KOI-54) | same | same | `KOI-54, Kepler`, `model, sklon i = 5,5°` | same, model at the catalog inclination |
| `profile-9` | Ako natočenie dráhy mení tvar: … | same | same | `KOI-54, Kepler`, `model, natočenie ω = …°` | same, model at the fitted ω |
| `profile-10a` … `profile-10p` | Tvar zjasnenia pri rôznych sklonoch i a natočeniach ω dráhy (e = …): i = …, ω = … | Orbitálna fáza (0 = periastrum) | Zjasnenie, škálované (vrchol = 1) | one unnamed line (`""`); `10a` also has `KOI-54, Kepler` (markers) | 4×4 grid of model shapes, row by row: a–d i = 5,5° (KOI-54), e–h 30°, i–l 60°, m–p 90°; within a row ω = 0°, 45°, 90°, 135° |
| `profile-11` | Dráha v mierke: e = …, a = … R☉ | x (R☉, polomery Slnka) | y (R☉, polomery Slnka) | `dráha` (line) | relative orbit to scale (equal axis scales intended); star circles not exported |

| numbers key | unit | meaning |
|---|---|---|
| `e` | "" | eccentricity, fit with i fixed at the catalog 5.5° |
| `i` | deg | inclination from the fit with i free (poorly constrained, see checks) |
| `omega` | deg | argument of periastron from the fit with i free |
| `fwhm` | h | full width at half maximum of the smooth model |
| `rise_time` | h | 10 % → peak |
| `decay_time` | h | peak → 10 % |
| `asymmetry` | "" | decay / rise |
| `periastron_distance_rstar` | R★ | separation at periastron in stellar radii |

Checks (Slovak names): eccentricity (ok), inclination from the light curve alone (expected to fail, the
explain says why), periastron distance.

## tides (English)

| id | title | x | y | traces | shows |
|---|---|---|---|---|---|
| `tides-1` | Oscillations after removing the brightening (Kepler) | f / f_orb (orbital harmonic number) | Amplitude (ppm) | `power` (line; the name comes from core.plotting, the values are amplitudes in ppm) | amplitude spectrum 25–100 f_orb after subtracting the brightening model; marks 90, 91 |
| `tides-2` | (table) | | | `f (1/d)`, `n = f / f_orb`, `n − nearest integer`, `period (h)`, `amplitude (ppm)`, `S/N`, `exact harmonic` ("yes"/"no") | all found modes above 30 f_orb, strongest first |
| `tides-3` | Beats of the 90th and 91st harmonics repeat once per orbit | Time, BJD − 2454833 (d) | Flux minus brightening and other modes (ppm) | `Kepler` (markers), `90th + 91st harmonic` (line), `envelope (beats)` twice (upper and lower envelope, same name) | three orbits of data with the two-mode model and its beat envelope; marks at each periastron |
| `tides-4` | Kepler (4 years) resolves 90 and 91; one TESS sector (27 d) does not | f / f_orb | Amplitude (ppm) | `Kepler, 4 years` (line), `TESS sector N, 27 d` (line) | zoom 86–95 f_orb: two peaks in Kepler, one merged peak in TESS; marks 90, 91 |

| numbers key | unit | meaning |
|---|---|---|
| `f1`, `f2` | 1/d | frequencies of the two strongest modes (f1 < f2) |
| `f1_harmonic`, `f2_harmonic` | × f_orb | the same in units of the orbital frequency (≈ 90, 91) |
| `beat_period` | d | 1 / (f2 − f1), ≈ orbital period |
| `beat_amplitude` | % | crest-to-trough beat amplitude, **in percent** (not a fraction, unlike other modules) |
| `n_modes` | (descriptive unit) "modes with S/N ≥ 7, n ≥ 30" | number of strong modes |
| `n_harmonic` | (descriptive unit) "of them exact harmonics" | how many of them sit on exact harmonics |

Checks: f1, f2, beat amplitude (as a fraction), number of modes, beat period = orbital period.
