# Task C (tides): requests and notes for Dmytro

Things in `core/` that module C needs. We do not edit `core/` ourselves (CLAUDE.md).

## Requests

1. **`core.catalog.PERIOD_ERR = 0.0003`** (d, Welsh et al. 2011, Table 2: P = 41.8050 ± 0.0003).
   Steps 4 and 5 need it for the error of n = f / f_orb. For now it is typed in `step4_harmonic_test.py`.
2. **`core.plotting` helpers.** For now the notebooks use `plotly.graph_objects` directly, and
   `modules/tides/analysis.py` has one small `_add_line(fig, x, y, name, color)` marked TODO: swap it
   for your helper. Needed:
   - lines over a light curve: the two-mode model and the beat envelope (step 5, figure 3 of the task);
   - several periodograms on one axis: Kepler and one TESS sector over each other (step 6, figure 4);
   - points with error bars: distance of each mode to the nearest integer harmonic (step 4, optional).
3. **Runtime.** `analyze()` takes ~3 min on the full Kepler data (two prewhitening passes find
   ~130 peaks, then a joint fit of ~110 sinusoids, twice). The app's `st.cache_data` keeps it for
   the session, but the first open of the tab waits. A disk cache (e.g. in `cache/`) would help:
   your call where and how.
4. **`.idea/` files are staged in the git index** on `main` (PyCharm). Suggest adding `.idea/` to `.gitignore`.
5. **Units in `Result.numbers`.** We give `beat_amplitude` as `(0.102, "%")` (the
   summary tab prints numbers as they are). If A gives the brightening `amplitude` as a fraction,
   the summary line mixes units; let us agree on one.

## Deviations from `tasks/task_C_tides.md`, with reasons

- **Step 3, which peak to take next.** The task says "the highest peak". We take the most noticeable
  one (amplitude / local noise). The tallest leftovers sit in the low-frequency instrumental hum and
  stopped the loop too early. For the strong modes the two rules pick the same peaks.
- **Step 3 runs twice.** Pass 1, then outliers dropped by MAD against the model + found modes, then
  pass 2. A few whole periastron passages are off by 1000-2000 ppm (saturated star leaking out of the
  aperture) and raised the noise, so a single pass stopped early: it missed 6 of Welsh's 30 modes.
  Now 29 of 30 are found.
- **Final S/N** is measured against the spectrum of what is left after removing all modes
  (Breger et al. 1993), not against the spectrum during the loop.
- **Harmonic test.** The main test is the task's |n − round(n)| < 1/(T f_orb). A stricter 3-sigma test
  is printed next to it.

## Catalog checks (current numbers)

| What | Ours | Catalog | Status |
|---|---|---|---|
| f1 | 2.152855 1/d (n = 90.0001) | 2.15286 ± 0.001 | ok |
| f2 | 2.176805 1/d (n = 91.0013) | 2.17680 ± 0.001 | ok |
| beat amplitude 2(A1 + A2) | 1025 ppm = 0.10% | ~0.1% ± 30% | ok |
| modes with S/N > 7 | 23 (n ≥ 30) | ~30 ± 10 | ok |
| beat period = orbital period | 41.754 d | 41.805 d ± 1% | ok |

The catalog count includes modes down to n = 22 and comes from 322 d of data with an unstated S/N
definition. Below n ≈ 20 our list also has slow instrumental drift (periods of ~200 d), so we count
only n ≥ 30, as the task advises.

## Findings that may matter for the summary tab

- f2 sits at n = 91.0013, not 91.0000: ~20 of its formal errors, same in both halves of the data.
  So the beat period is 41.754 d, 0.12% shorter than the orbital period.
- The two strongest non-harmonic modes (n = 22.42 and 68.58) add up to f2: a nonlinear coupling
  ("parent" 91st harmonic feeding two "daughter" modes).
- n = 63.08 is NOT a harmonic. Welsh et al. listed it as harmonic 63; their resolution was 0.13 harmonics.
- TESS, 10-15 years later: both main modes are still there, but weaker than the redder TESS band alone
  explains (90th: ×0.6, 91st: ×0.35, band alone: ×0.85).
- Our amplitudes are ~8% above Welsh's (after 1 µmag = 0.921 ppm), for most modes alike.
