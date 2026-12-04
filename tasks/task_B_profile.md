# Task B: the KOI-54 brightening profile

Paste this text as your first message to Claude. Before that, Claude must read `CLAUDE.md` in the repo root.

---

I own the module `modules/profile/`. I work only there and in `notebooks/B/`. The skeleton (`core/`) is ready; we do not touch it.

## What to deliver

The presenter's third question: **what does the brightness change look like, and why exactly like that**. The answer has two parts:
1. Describe the shape with numbers: width, rise and decay times, asymmetry.
2. Explain the shape with physics: fit the tidal model and get the orbital parameters e, i, ω from the light curve alone, then compare them with the catalog.

## The physics in two sentences

At closest approach the stars stretch each other by tides; their visible area and brightness change, and the strength of the effect grows as 1/r³ (r is the distance between the stars). The more elongated the orbit (larger e), the closer the stars get at periastron and the shorter and sharper the brightening. The inclination i and the argument of periastron ω change the shape: at large i a dip appears next to the peak, plus asymmetry. KOI-54 has i ≈ 5.5°, the orbit is almost face-on, so we expect a single sharp symmetric peak.

## Steps

**1. Mean profile.** `load_all()` → `detrend()` → `fold()` with the ephemeris → `bin_phase()`. Use bins narrower than the brightening, but with enough points in each. Work with Kepler (it is more precise); overlay TESS separately for comparison.

**2. Shape in numbers** (no model, straight from the mean profile):
- `fwhm`: full width at half maximum, in days or hours;
- `rise_time` and `decay_time`: from the 10% level to the peak and from the peak back to 10%;
- `asymmetry` = decay_time / rise_time (1 = symmetric);
- whether there is a dip before or after the peak, and how deep.

**3. Model.** `core.orbit.heartbeat_model(t, period, tp, e, i, omega, S, C)` — the model of Kumar, Ao & Quataert 1995 in the form of Thompson et al. 2012:

ΔF/F = S · [1 − 3·sin²i·sin²(ν − ω)] / (r/a)³ + C,   r/a = (1 − e²)/(1 + e·cos ν)

ν is the true anomaly (the star's angle on its orbit measured from periastron), S is the amplitude scale, C is a level offset. Fit with `scipy.optimize.least_squares` with bounds 0 < e < 0.99, 0 ≤ i ≤ 90°, 0 ≤ ω < 360°. Keep the period fixed. Parameter errors from the Jacobian or by bootstrapping over brightenings.

**4. Synthetic data first.** `core.synthetic.make_koi54_like()`: the fit must return the e and t0 that were put in. If it does not, the bug is in the fit, not in the star.

**5. Periastron distance.** From Kepler's third law a³ = G·(M₁+M₂)·P²/(4π²) with the masses from `core.catalog`, get a, then r_p = a·(1 − e). Express it in stellar radii. Catalog estimate: the minimum distance is about 6 stellar radii. A good slide line: "the stars almost touch".

**6. Interactive part for the presentation.** In the app, sliders for e, i, ω draw the model profile over ours. This shows how the shape depends on the orbit. For the presenter it is the clearest answer to "what does the change look like".

## Catalog checks

| What | Catalog | Source | Tolerance |
|---|---|---|---|
| Eccentricity e | 0.83 | Welsh et al. 2011 (radial velocities) | 0.05 |
| Inclination i | 5.5° | Welsh et al. 2011 | see below |
| Periastron distance | ~6 R★ | Ogilvie 2014, review (arXiv:1406.2207) | 30% |

## Traps you must know about and say out loud

- **At i ≈ 5° the factor sin²i ≈ 0.01.** The shape barely depends on i and ω, and the fit will constrain them poorly: large errors or values stuck at the bounds. That is physics, not a bug. e, on the other hand, is well constrained by the peak width. Say exactly this at the defence.
- The Kumar model includes only tidal distortion, not the stars heating each other. In KOI-54 the heating is noticeable (Welsh et al.). So the model need not sit perfectly on the peak, and residuals near the peak are expected. Show them.
- On top of the brightening there are oscillations with an amplitude of about 0.1% (that is task C). They add "ripples" to the profile. Do not try to describe them with your model.
- The sign in front of ω differs between papers. Use the convention from `core/orbit.py`.
- **Never call `lc.flatten()`**.

## What to return

`analyze()` → `Result` with keys `e`, `i`, `omega`, `fwhm`, `rise_time`, `decay_time`, `asymmetry`, `periastron_distance_rstar`. Figures:
1. The mean brightening profile (Kepler, binned) with the model and residuals below.
2. Kepler versus TESS on one profile plot.
3. A grid of model profiles for several e, i, ω (like Fig. 5 of Thompson et al. 2012) with our star marked on it.
4. A to-scale sketch of the orbit: an ellipse with the fitted e, periastron and apastron points, stellar sizes.

`explain`, roughly: "The brightening lasts about X hours and is almost symmetric. Its shape is the fingerprint of tides: the stars come within ~6 of their radii and stretch each other. From the shape of the light curve alone we got an eccentricity e = …; radial velocities in the catalog give 0.83."

## Questions you must answer without Claude

- Why does the effect grow as 1/r³ and not 1/r²?
- Why does KOI-54 have no eclipses?
- Why are i and ω from the fit unreliable while e is reliable?
- What does the model leave out, and how does that show up in the residuals?
