# Task C (tides): requests and notes for Dmytro

Things in `core/` that module C needs. We do not edit `core/` ourselves (CLAUDE.md).

**Data (agreed with Dmytro, 2026-12-05):** module and notebooks use raw SAP flux
(`core.data.load_raw_sap()`) cleaned with the filters F1-F4 of module profile, the same as module
period: `modules/tides/analysis.py::load_sap()`. Compared with PDCSAP from `load_all()`: 64 922 Kepler
points instead of 52 256 (`load_kepler()` drops ~20% as outliers, see notebooks/B/README.md), point noise
57 ppm instead of 71, spectrum noise 1.6x lower; amplitudes of the 90th/91st harmonics +1.3% (PDC takes
a little of the signal). f1, f2 and the beats do not change.

## Requests

1. **`core.catalog.PERIOD_ERR = 0.0003`** (d, Welsh et al. 2011, Table 2: P = 41.8050 ± 0.0003).
   Steps 4 and 5 and the module's f1/f2 table need it for the error of n = f / f_orb (it dominates:
   ~0.0007 at n = 90, against ~0.00001 from the frequency). For now it is typed in
   `step4_harmonic_test.py` and `modules/tides/analysis.py` (`PERIOD_ERR`).
2. **`core.plotting` helpers.** For now the notebooks use `plotly.graph_objects` directly, and
   `modules/tides/analysis.py` has one small `_add_line(fig, x, y, name, color)` marked TODO: swap it
   for your helper. Needed:
   - lines over a light curve: the two-mode model and the beat envelope (step 5, figure 3 of the task);
   - several periodograms on one axis: Kepler and one TESS sector over each other (step 6, figure 4);
   - points with error bars: distance of each mode to the nearest integer harmonic (step 4, optional);
   - markers on a figure (the "loudest" points on the beat envelope) and a text box in a corner
     (the resolution dn = P/T on the Kepler vs TESS figure). Now plain plotly in `analysis.py`.
3. **Runtime.** `analyze()` takes ~7.5 min on the full Kepler SAP data (two prewhitening passes of
   150 peaks each, then a joint fit of ~125 sinusoids, twice). The app's `st.cache_data` keeps it for
   the session, but the first open of the tab waits. A disk cache (e.g. in `cache/`) would help:
   your call where and how.
4. **`.idea/` (PyCharm settings) is not in `.gitignore`.** Suggest adding it, so nobody commits it by accident.
5. ~~Units in `Result.numbers`~~: done, `beat_amplitude` is now `(0.00103, "fraction")`, like module A;
   `n_modes` and `n_harmonic` are now `(67, "modes")`, `(51, "modes")`.
6. **`app.py`, `fmt()`: frequencies lose their last zero.** It prints `f"{value:.6g}"`, so f2 = 2.17680
   shows as `2.1768` in "Numbers" and "Catalog checks". Suggest `:.5f` when the unit is `"1/d"`.
   (Module tables already print `:.5f` as text.)
7. **`app.py`, "Catalog checks" table is cut off at the bottom** (`col2.dataframe(...)` has no height,
   and the long check names wrap). Suggest a height from the number of rows, e.g.
   `height=35 * (len(checks) + 1) + 3`, or `width="stretch"` on its own row instead of a half column.
8. **Errors of f1_harmonic / f2_harmonic in the summary.** The contract has one number per key, so
   `91.0013 ± 0.00001` is shown only in the module's own f1/f2 table. If the summary should show it,
   the contract would need keys like `f1_harmonic_err`: your call (we did not add keys).

## Deviations from `tasks/task_C_tides.md`, with reasons

- **`analyze()` with no arguments returns a saved snapshot** (`modules/tides/snapshot.json`, ~550 kB:
  numbers, checks, explain, figures; no light curves). The full analysis needs `cache/` (not in git) and
  ~7-10 min of CPU, so colleagues and a server saw no Tides tab. `python -m modules.tides` runs the full
  analysis and rewrites the snapshot; a test fails if `analysis.py` changed since. `analyze(lc, ephemeris)`
  with arguments always computes, so plugging in A's period still works: pass the ephemeris.
- **No WebGL in the beat figure:** `core.plotting.lightcurve` uses `Scattergl`, empty in browsers without
  graphics acceleration; `_no_webgl()` turns it into `Scatter` (module period does the same). Could live in `core`.

- **Step 3, which peak to take next.** The task says "the highest peak". We take the most noticeable
  one (amplitude / local noise). The tallest leftovers sit in the low-frequency instrumental hum and
  stopped the loop too early. For the strong modes the two rules pick the same peaks.
- **Step 3 runs twice.** Pass 1, then outliers dropped by MAD against the model + found modes, then
  pass 2. A few whole periastron passages are off by 1000-2000 ppm (saturated star leaking out of the
  aperture) and raised the noise, so a single pass stopped early: it missed 6 of Welsh's 30 modes.
  Now all 30 of 30 are found (with PDCSAP it was 29).
- **The prewhitening loop reaches its safety limit (150 peaks)** on SAP, at peaks of S/N ~5 instead
  of 4. It takes the most noticeable peak first, so all modes above S/N ~5 are found; the counts at
  S/N >= 7 and >= 15 do not depend on the limit. Raising it would make the module much slower.
- **Mode count against the catalog.** Welsh et al. had 322 d of data, we have 1470 d: spectrum noise
  falls as 1/sqrt(T), so their S/N = 7 is our S/N = 7 sqrt(1470/322) ~ 15. The check counts modes
  above that: 31 vs ~30. Above S/N 7 itself we have 67 (51 exact harmonics).
- **Final S/N** is measured against the spectrum of what is left after removing all modes
  (Breger et al. 1993), not against the spectrum during the loop.
- **Harmonic test.** The main test is the task's |n − round(n)| < 1/(T f_orb). A stricter 3-sigma test
  is printed next to it.

## Catalog checks (current numbers)

| What | Ours | Catalog | Status |
|---|---|---|---|
| f1 | 2.152855 1/d (n = 90.0001) | 2.15286 ± 0.001 | ok |
| f2 | 2.176805 1/d (n = 91.0013) | 2.17680 ± 0.001 | ok |
| beat amplitude 2(A1 + A2) | 1027 ppm = 0.10% | ~0.1% ± 30% | ok |
| modes Welsh could see (S/N > 15 here, n ≥ 30) | 31 | ~30 ± 10 | ok |
| beat period = orbital period | 41.755 d | 41.805 d ± 1% | ok |

The catalog count includes modes down to n = 22 and comes from 322 d of data with an unstated S/N
definition. Below n ≈ 20 our list also has slow instrumental drift (periods of ~200 d), so we count
only n ≥ 30, as the task advises.

## Findings that may matter for the summary tab

- f2 sits at n = 91.0013, not 91.0000: (f2 - f1) / f_orb = 1.00120 ± 0.00002 (step 5), the same in
  both halves of the data. So the beat period is 41.755 d, 0.12% shorter than the orbital period.
- The two strongest non-harmonic modes (n = 22.42 and 68.58) add up to f2: a nonlinear coupling
  ("parent" 91st harmonic feeding two "daughter" modes).
- n = 63.08 is NOT a harmonic. Welsh et al. listed it as harmonic 63; their resolution was 0.13 harmonics.
- TESS, 10-15 years later: both main modes are still there, but weaker than the redder TESS band alone
  explains (90th: ×0.58, 91st: ×0.35, band alone: ×0.85).
- Our amplitudes are ~6% above Welsh's (after 1 µmag = 0.921 ppm), for most modes alike.
- The weakest modes (S/N 7-15, a few ppm) are mostly exact harmonics at n = 30-60. Some of them may be
  a leftover of the simplified brightening model (omega fixed at 0) rather than pulsations: its error
  also falls on orbital harmonics. The main results do not depend on them.
