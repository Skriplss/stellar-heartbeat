# Task C: tidal oscillations of KOI-54

Paste this text as your first message to Claude. Before that, Claude must read `CLAUDE.md` in the repo root.

---

I own the module `modules/tides/`. I work only there and in `notebooks/C/`. The skeleton (`core/`) is ready; we do not touch it.

## What to deliver

The second periodicity and the second amplitude in the system, and the main "wow" moment of the project. Between brightenings the stars "ring": every pass through periastron hits them with a tide, like a hammer hitting a bell, and oscillations build up in the stars. The two strongest are at exactly the **90th and 91st harmonics** of the orbital frequency, i.e. they make exactly 90 and 91 oscillations per orbit. Two close frequencies beat with a period 1/(f₂ − f₁) = 1/f_orb, so the beat pattern repeats exactly once per orbit, in step with the brightenings.

## Steps

**1. Remove the brightening.** `load_all()` → `detrend()`. Subtract the brightening with the **smooth model** `core.orbit.heartbeat_model`: fit it yourself with P and i = 5.5° fixed, and e, tp, S, C free. This is a simplified fit just for subtraction; B does the full one.

⚠️ **Do not** subtract a "mean phase profile" with fine bins. The oscillations sit exactly on orbital harmonics, so when folded in phase they do not average out, they add up, and the template removes them together with the brightening. Do that and the signal is gone.

**2. Periodogram of the residuals.** `core.stats.lomb_scargle` from 0.1 to ~5 1/d, Kepler only (about 4 years of data → fine resolution). Give the x axis two ways: in 1/d and in units of f / f_orb. In the second, vertical lines stand on the integers (`core.plotting.periodogram` with `harmonics`).

**3. Prewhitening.** Repeat:
- find the highest peak;
- fit a sinusoid at that frequency (amplitude, phase; the frequency is refined);
- subtract it from the data;
- record the frequency, amplitude and S/N. S/N = peak amplitude / mean amplitude of the spectrum within ±1 1/d around it.

Stop when S/N < 4 (the standard criterion of Breger et al. 1993).

**4. Harmonic test.** For each frequency found, n = f / f_orb. A frequency is "exactly a harmonic" if |n − round(n)| is smaller than the frequency precision in these units: δn ≈ 1/(T·f_orb), where T is the data span. Count how many of the modes found are exact harmonics. Take f_orb from `core.catalog` (at the end Dmytro will plug in the period measured by A).

**5. Beats.** The two main frequencies f₁, f₂. Compare the beat period 1/(f₂ − f₁) with the orbital one. On a plot, show a stretch of 2–3 orbits: the residuals, the beat envelope, and the brightening times as vertical lines.

**6. TESS.** To separate the 90th and 91st harmonics you need a data span much longer than 1/(f₂ − f₁) ≈ 42 d, while one TESS sector lasts ~27 d. Show the periodogram of a single TESS sector: the two peaks merge into one. A clear argument for why the discovery needed Kepler and its years of continuous observing.

## Catalog checks

| What | Catalog | Source | Tolerance |
|---|---|---|---|
| f₁ | 2.15286 1/d (90th harmonic) | Welsh et al. 2011 | 0.001 1/d |
| f₂ | 2.17680 1/d (91st harmonic) | Welsh et al. 2011 | 0.001 1/d |
| Beat amplitude | ~0.1% | Welsh et al. 2011 | 30% |
| Number of modes with S/N > 7 | ~30 | Welsh et al. 2011 | ±10 |

Oscillation periods for the slide: 1/f₁ ≈ 11.15 h, 1/f₂ ≈ 11.03 h.

## Traps

- Gaps in the data create side peaks in the spectrum at ±f_orb and ±1/d from the real ones. Neighbouring harmonics are exactly f_orb apart, so the real 91st can be told from a "shadow" of the 90th only after prewhitening. That is why you subtract one frequency at a time.
- If the brightening is not fully subtracted, the leftover gives a forest of peaks at low harmonics (n = 1…20). That is the brightening's tail, not oscillations. Analyse mainly the region n ≳ 30, and explain why.
- Amplitudes in the paper are in µmag. For small values 1 µmag ≈ 0.92 ppm; convert explicitly.
- **Never call `lc.flatten()`**.

## What to return

`analyze()` → `Result` with keys `f1`, `f2`, `f1_harmonic`, `f2_harmonic`, `beat_period`, `beat_amplitude`, `n_modes`, `n_harmonic`. Figures:
1. Periodogram of the residuals against f / f_orb with lines on the integers, 90 and 91 labelled.
2. Table of modes found: f, n, amplitude, S/N, harmonic yes/no.
3. A stretch of the light curve: beats in step with the brightenings.
4. Kepler versus a single TESS sector: are 90 and 91 resolved.

`explain`, roughly: "Between brightenings the stars oscillate with a period of about 11 hours. We found N oscillations, M of them at exact integer multiples of the orbital frequency: the tide sets the stars ringing the way a strike sets a bell ringing. The two strongest are the 90th and 91st harmonics; their beats make a pattern that repeats exactly once per orbit."

## Questions you must answer without Claude

- Why do oscillations at exact harmonics prove that the tide drives them, not the star on its own?
- What are beats, and why is their period equal to the orbital one?
- Why prewhitening — why not just take all the peaks of the periodogram?
- Why does a single TESS sector not separate 90 and 91?
