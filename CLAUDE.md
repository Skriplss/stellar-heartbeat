# CLAUDE.md — hackathon, KOI-54 (the "heartbeat star")

Every team member and every Claude session reads this file before writing code. If an instruction in chat contradicts this file, ask Dmytro first.

## What we are building

A Streamlit web app about the star KOI-54 (HD 187091, KIC 8112039). It answers the presenter's three questions:

1. **Periodicity**: is there a period, and what is it.
2. **Amplitude**: how much does the brightness change.
3. **Profile**: what does the change look like over time, and why.

**The object.** Two nearly identical hot A-type stars (about 8500 and 8800 K, masses about 2.3–2.4 M☉) on a very elongated orbit: e = 0.83, period 41.8 d. The orbit is seen almost face-on, i ≈ 5.5°, so there are no eclipses. At closest approach (periastron) the stars stretch each other by tides and heat each other with their light. The system brightens by about 0.7%, and the light curve looks like an electrocardiogram. The tides drive oscillations in the stars at exactly the 90th and 91st harmonics of the orbital frequency, and their beating makes a pattern with an amplitude of about 0.1%.

Source of all catalog numbers: Welsh et al. 2011, ApJS 197, 4 — https://arxiv.org/abs/1102.1730

The jury checks **understanding, not code**. Write simple, explicit numpy/scipy/astropy that the module's author can explain line by line. No "black boxes" without Dmytro's consent.

## Who owns what

| Folder | Owner | Task |
|---|---|---|
| `core/`, `app.py`, `scripts/` | Dmytro | skeleton: data, cache, statistics, contract, plots, app |
| `modules/period/` | A | period and amplitude of the brightenings |
| `modules/profile/` | B | brightening shape and tidal model → e, i, ω |
| `modules/tides/` | C | tidal oscillations at orbital harmonics |
| `modules/visual/` | Dmytro (D) | system visualisation: orbit, stars, animation (`tasks/task_D_visual.md`) |

Edit **only your own folder** and your `notebooks/<name>/`. If something is wrong in `core/`, tell Dmytro; do not fix it yourself.

## Repository layout

```
core/
  catalog.py     # KOI-54 catalog values with sources, default ephemeris
  data.py        # load_kepler(), load_tess(), load_all(), detrend(), time conversions
  stats.py       # mad_sigma(), zscore(), find_runs(), bin_phase(), fold(), lomb_scargle()
  orbit.py       # Kepler's equation, true anomaly, brightening model of Kumar et al. 1995
  contract.py    # Result, Check
  plotting.py    # one plot style for everything (plotly)
  synthetic.py   # fake "KOI-54-like" light curve for working offline
modules/period/  modules/profile/  modules/tides/  modules/visual/ (D, not bound by the Result contract)
  __init__.py    # exports analyze()
  analysis.py
notebooks/<name>/ # drafts, anything goes here
scripts/prefetch.py  # download all data into cache/ once
tasks/          # tasks A, B, C, D: the first message to Claude for each member
app.py
cache/           # FITS files, never committed
```

## Contract

Every module exports exactly one function:

```python
from core.contract import Result, Check

def analyze(lc=None, ephemeris=None) -> Result: ...
```

`lc=None` means load via `core.data.load_all()`. `ephemeris=None` means use `core.catalog.EPHEMERIS`. This keeps modules independent: B and C work with the catalog period from day one, and at the end Dmytro plugs in the period measured by A.

`Result` and `Check` are defined in `core/contract.py`. Do not add fields; if something is missing, ask Dmytro.

**Required keys in `Result.numbers`** (the presenter's summary tab is built from them):

| Module | Keys |
|---|---|
| period | `period`, `period_err`, `t0`, `amplitude`, `amplitude_scatter`, `amplitude_kepler`, `amplitude_tess` |
| profile | `e`, `i`, `omega`, `fwhm`, `rise_time`, `decay_time`, `asymmetry`, `periastron_distance_rstar` |
| tides | `f1`, `f2`, `f1_harmonic`, `f2_harmonic`, `beat_period`, `beat_amplitude`, `n_modes`, `n_harmonic` |

A value is always a pair `(number, "unit")`, e.g. `"period": (41.805, "d")`.

## Data rules

- Load light curves **only** through `core.data`. No `lk.search_lightcurve` inside modules: that bypasses the cache and the quality mask.
- **Never call `lc.flatten()`.** Its default window (101 Kepler points ≈ 2 d) is comparable to the brightening width and will eat it. Trends are removed by `core.data.detrend()` following Welsh et al.: brightenings are masked (phase ±0.1 around periastron), each continuous chunk of data is fitted with a low-order polynomial, and the curve is divided by it.
- The star is bright (V = 8.38) and saturated in Kepler: some pixels "bleed". Relative photometry is still fine, but occasional outliers happen. Remove them by MAD, not by hand.
- Time scales: Kepler `BKJD = BJD − 2454833`, TESS `BTJD = BJD − 2457000`. Kepler and TESS share an axis only in BJD via `core.data`. Always state the time scale in the axis label.
- Take constants from `astropy.constants` and `astropy.units`; never type them by hand.
- In code, store depths and amplitudes as fractions (0.007). Convert to ppm or % only for display, and write the unit.
- Names: noise is `sigma`, the Stefan–Boltzmann constant is `const.sigma_sb`. Never use one name for two things.

## Statistics rules

- Noise: `core.stats.mad_sigma`, not `np.std`, whenever the data contain brightenings.
- Phase: `core.stats.fold(time, period, t0)` returns phase from −0.5 to 0.5, brightening near 0.
- Periodogram: `core.stats.lomb_scargle(time, flux)` returns frequencies in 1/d, power and the false-alarm level.
- Also give tidal oscillation frequencies in units of the orbital frequency, `f / f_orb`: the whole point is that these are integers.
- **Do not subtract the brightening with a "phase template" of fine bins.** The oscillations sit exactly on orbital harmonics, so a fine template removes them too. The brightening is removed only with the smooth physical model `core.orbit.heartbeat_model`.
- There is one brightening model for everyone, in `core/orbit.py`. Do not write your own Kepler solver in a module.

## Plots

- Only through `core.plotting`, so the app looks like one product.
- Every axis has a label with units; the time axis also names its scale (BJD − 2454833 etc.).
- Mark events directly on the plot: peak, start, end, harmonic 90/91. The presenter will point at them.

## The `explain` field

3–5 short sentences that can be read aloud to someone with no astronomy background: what we see, why it looks like that, which number we got and how it compares with the catalog. Every number with its unit, every term with a half-sentence explanation.

## Workflow

1. While data are downloading, or if MAST is down, work on `core.synthetic.make_koi54_like()`.
2. Explore in `notebooks/<name>/`.
3. Move working code into `modules/<name>/analysis.py` and return a `Result`.
4. Before pushing, `python -m modules.<name>` must run end to end.
5. Branch `feat/<name>`; only Dmytro merges into `main`.
6. New dependencies only after agreeing with Dmytro.

## A module is done when

- `analyze()` runs and returns all required keys.
- Every `Check` agrees with the catalog within the stated tolerance, or `explain` says why not.
- The author can explain every step without Claude. The jury will ask.

## Checkpoints

- End of day 1: real numbers in a notebook, shown to Dmytro.
- End of day 2: the module returns a `Result` and shows up in the app.
- Day 3, noon: code freeze. After that only labels, plots, rehearsal.
