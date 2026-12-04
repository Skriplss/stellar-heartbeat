# Task A: period and amplitude of the KOI-54 brightenings

Paste this text as your first message to Claude. Before that, Claude must read `CLAUDE.md` in the repo root.

---

I own the module `modules/period/`. I work only there and in `notebooks/A/`. The skeleton (`core/`) is ready; we do not touch it.

## What to deliver

Answers to the presenter's first two questions:
1. **Is there a period, and what is it.** The orbital period of KOI-54 with an error bar, measured by us, not taken from the catalog.
2. **What is the amplitude.** The height of the brightening above the quiet level, its scatter from one brightening to the next, and Kepler versus TESS.

## Steps

**1. Data.** `core.data.load_all()`, then `core.data.detrend()` with the catalog ephemeris. Until the data are downloaded, work on `core.synthetic.make_koi54_like()`: the true period is known there, which checks that the method works.

**2. Period, method 1: periodogram.** `core.stats.lomb_scargle` on the cleaned Kepler curve. The brightening is nothing like a sinusoid, so instead of one peak you get a "comb" at f_orb, 2·f_orb, 3·f_orb… The highest peak is **not necessarily** the fundamental. Find the spacing of the comb and show on the plot that the peaks sit on integer multiples of one frequency. You will also see peaks near 2.15 and 2.18 1/d: those are the tidal oscillations, C handles them; just label them.

**3. Period, method 2: brightening times (the main one).**
- Find every brightening: `zscore` with `mad_sigma`, then `find_runs(z, k=3, n=3)`.
- Refine the time of each maximum with a parabola through a few points near the top, with an error.
- Number the brightenings n = 0, 1, 2… (gaps in the data = skipped numbers; count using the catalog period).
- A linear fit t_n = t0 + n·P gives P and t0 with errors.
- Draw the **O − C diagram** (observed minus computed time of each brightening). If the points lie flat around zero, the period is constant. This makes a good slide.

**4. Kepler + TESS.** There are several years between Kepler (until 2013) and TESS (from 2019). Check that the number of cycles across the gap is unambiguous: period error × number of cycles must be much smaller than P/2. If so, add the TESS brightening times to the same fit. The long baseline sharpens the period a lot: show the error of P from Kepler alone and from Kepler+TESS.

**5. Amplitude.**
- For each brightening: maximum minus the quiet level (median at |phase| from 0.2 to 0.4, i.e. far from the brightening).
- Mean amplitude and scatter (MAD) separately for Kepler and for TESS.
- Kepler sees mostly visible light (430–890 nm), TESS sees red and near-IR (600–1000 nm). If the amplitudes differ noticeably, that is not a mistake. The stars are hot (~8500 K), part of the brightening is the stars heating each other, and that looks different in different colours. Present this as a hypothesis, not a fact.
- Mind the TESS cadence: in full-frame images it is 30, 10 or 3.3 min depending on the year. A brightening about a day wide barely suffers from this, but check.

## Catalog checks

| What | Catalog | Source | Tolerance |
|---|---|---|---|
| Period | 41.805 d | Welsh et al. 2011 | 0.1% |
| Brightening amplitude (Kepler) | ~0.7% | Welsh et al. 2011, "about 0.7%" | 20% |

## Traps

- **Never call `lc.flatten()`.** It eats the brightening; use `core.data.detrend()`.
- Periodogram peaks at harmonics are not "other periods". Explain why there are many.
- If a brightening falls on the edge of a data chunk or into a gap, its maximum is undefined. Drop such brightenings and show on the plot which ones were dropped.
- Time only in BJD via `core.data`, otherwise Kepler and TESS drift apart by years.

## What to return

`analyze()` → `Result` with keys `period`, `period_err`, `t0`, `amplitude`, `amplitude_scatter`, `amplitude_kepler`, `amplitude_tess`. Figures:
1. The full light curve with the detected brightenings marked.
2. The periodogram with the comb of harmonics.
3. The O − C diagram.
4. All brightenings overlaid in phase, Kepler and TESS in different colours.

`explain`, roughly: "The star brightens every 41.8 days, at the moment the two stars come closest. We timed N brightenings and got a period of X ± Y days; the catalog gives 41.805. During a brightening the star gets Z% brighter."

## Questions you must answer without Claude

- Why does the periodogram show many peaks if there is only one period?
- What is O − C, and what would it mean if the points lay on a slope or a parabola?
- Why do Kepler+TESS give a more precise period than Kepler alone?
- Why can the amplitude in TESS differ from Kepler?
