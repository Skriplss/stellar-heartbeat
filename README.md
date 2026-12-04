# Stellar Heartbeat — KOI-54

A Streamlit web app that tells the story of **KOI-54** (HD 187091, KIC 8112039), the "heartbeat star", from real Kepler and TESS light curves.

KOI-54 is a pair of nearly identical hot A-type stars on a very eccentric orbit (e = 0.83, P = 41.8 d), seen almost face-on (i ≈ 5.5°), so there are no eclipses. Every 41.8 days the stars swing within ~6 stellar radii of each other. Tides stretch them and they heat each other, so the system brightens by ~0.7% in a spike that looks like an ECG. The same tides set the stars ringing at exactly the 90th and 91st harmonics of the orbital frequency.

The app answers three questions with numbers checked against the catalog:

1. **Periodicity**: is there a period, and what is it?
2. **Amplitude**: how much does the brightness change?
3. **Profile**: what does the change look like over time, and why?

Catalog values: Welsh et al. 2011, ApJS 197, 4 — [arXiv:1102.1730](https://arxiv.org/abs/1102.1730).

## Quick start

```bash
python -m venv .venv
.venv/Scripts/activate            # Windows;  source .venv/bin/activate on Linux/macOS
pip install -r requirements.txt

python -m scripts.prefetch        # download Kepler + TESS into cache/ (once, needs internet)
pytest                            # tests run on synthetic data, no network
streamlit run app.py              # http://localhost:8501
```

Without internet (or if MAST is down) the app falls back to a synthetic KOI-54-like light curve and says so.

## Data

| Mission | What we use | Time scale |
|---|---|---|
| Kepler | long cadence (29.4 min), PDCSAP flux, quarters Q0–Q17 (2009–2013) | BKJD = BJD − 2454833 |
| TESS | per sector: SPOC 2-min if available, otherwise TESS-SPOC or QLP full-frame images | BTJD = BJD − 2457000 |

Everything is converted to BJD in `core/data.py`, cleaned with the default quality mask and 5-MAD outlier rejection outside the brightenings, normalised per quarter or sector, and cached in `cache/`. Trends are removed following Welsh et al. 2011: the brightenings are masked, and each continuous chunk is divided by a low-order polynomial. `lc.flatten()` is never used, because it would eat the brightening.

## Repository layout

```
core/            shared skeleton (owner: Dmytro)
  catalog.py       catalog values with sources, ephemeris
  data.py          loading, cleaning, detrending, time scales
  stats.py         MAD noise, z-score, runs, phase folding, binning, Lomb–Scargle
  orbit.py         Kepler's equation, true anomaly, heartbeat model (Kumar et al. 1995)
  contract.py      Result / Check returned by every module
  plotting.py      one plot style for the whole app
  synthetic.py     fake KOI-54-like light curve for offline work and tests
modules/
  period/          A: orbital period (O − C) and brightening amplitude
  profile/         B: brightening shape and tidal model → e, i, ω
  tides/           C: tidal oscillations at orbital harmonics, beats
  visual/          D: the system in 3D / animation (planned)
tasks/           task brief for each team member (first message to Claude)
notebooks/<name>/  drafts
scripts/prefetch.py
app.py
tests/
```

Every analysis module exports `analyze(lc=None, ephemeris=None) -> Result`. The app builds a tab per module and a summary slide from the returned numbers and catalog checks. See `CLAUDE.md` for the contract, the data and statistics rules, and the workflow.

## Team workflow

- Work only in your own `modules/<name>/` and `notebooks/<name>/`; `core/` changes go through Dmytro.
- Branch `feat/<name>`; only Dmytro merges into `main`.
- Before pushing, `python -m modules.<name>` must run end to end.

## References

- Welsh, W. F. et al. 2011, ApJS 197, 4 — KOI-54: the Kepler discovery of tidally excited pulsations and brightenings in a highly eccentric binary.
- Kumar, P., Ao, C. O. & Quataert, E. J. 1995, ApJ 449, 294 — tidal excitation of modes in eccentric binaries.
- Thompson, S. E. et al. 2012, ApJ 753, 86 — a class of eccentric binaries with dynamic tidal distortions (heartbeat stars).
- Data: Kepler and TESS via [MAST](https://archive.stsci.edu/), accessed with [lightkurve](https://docs.lightkurve.org/).
