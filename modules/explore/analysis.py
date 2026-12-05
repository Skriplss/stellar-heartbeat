"""Module explore (owner D): the KOI-54 methods of modules A, B and C, run on ANY Kepler star.

Pipeline (each step says in res["steps"] whether it worked):
  1. rough clean      F1 + F2 of module profile, each quarter divided by its median (period not known yet)
  2. period, comb     Lomb-Scargle (core.stats), score(f) = sum of power at k*f, k = 1..20 (as module A),
                      over trial periods 1 d ... min(150 d, data span / 3); period-doubling check
  3. clean + detrend  F1-F4 of module profile with that period, then core.data.detrend (Welsh et al. 2011)
  4. timing           module A: parabola at every brightening, straight line t_n = t0 + n P (O - C)
  5. profile          module B: mean folded profile; core.orbit.heartbeat_model fitted to the whole orbit
  6. tides            module C: spectrum of (flux - smooth model), prewhitening down to S/N 7, f / f_orb
  7. verdict          three plain checks: is this a heartbeat star at all?

What is reused read-only, and what is a generic copy (and why):
  reused   modules.profile.filters  drop_empty, drop_bad_quality, normalise_segments, drop_outliers (F1-F4)
           modules.profile.analysis mean_profile, shape_numbers, model_curve
           modules.period.analysis  find_brightenings, measure_period, without_webgl
           modules.tides.analysis   amplitude_spectrum, noise_curve, fit_one, sinusoids
           core.stats, core.data.detrend, core.orbit.heartbeat_model, core.plotting
  copies   comb_period   module A's version searches 20-100 d only (KOI-54 range); here 1-150 d and a
                         check for half / double the period
           fit_profile   module B's fit_heartbeat bounds the periastron time to +-0.5 d around the peak and
                         starts e at one value: fine for KOI-54, not for a 5-d star with e = 0.3 or an
                         inclined orbit whose peak is not at periastron. Same model, same error recipe.
           prewhitening  module C's prewhiten() runs to S/N 4 and up to 150 modes (~7 min on KOI-54);
                         here it stops at S/N 7 and MAX_MODES, so the tab answers in about a minute.
Fractions in the code (0.007), % / ppm only in the figures and text.
"""
import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from scipy.optimize import least_squares

from core import catalog, data, orbit, plotting, stats
from modules.period import analysis as period_a
from modules.profile import analysis as profile_a
from modules.profile import filters
from modules.tides import analysis as tides_a

P_MIN, P_MAX = 1.0, 150.0   # d, trial periods of the comb; P_MAX is also cut to the data span / 3
N_HARM = 20                 # comb teeth: k = 1..20 (as module A)
F_DRIFT = 1 / 30            # 1/d; teeth below this are not counted: Kepler's slow drifts (90-d quarters,
                            # the yearly orbit) put strong power there and made long trial periods win
SN_CAP = 10.0               # a tooth scores the S/N of its peak (power / local mean power), at most 10
COMB_NOISE_HALF = 0.05      # 1/d, half-width of the window of that local mean
MULTIPLES = (2, 3, 5)       # m P is tested against P (repeatedly, so 4, 6, ... are reached too)
NEW_SN = 3.0                # m P wins if the teeth only it has reach a mean S/N >= 3 (noise gives ~1) ...
NEW_SHARE = 0.5             # ... and at least half the mean S/N of the teeth it shares with P
COMB_SIGMAS = 10.0          # verdict 1: best comb score this many MAD sigmas above a typical trial period
MIN_EVENTS = 3              # verdict 2: brightenings timed by the parabola (and a line needs >= 3 points)
MIN_R2 = 0.5                # verdict 3: the tidal model explains >= half the variance of the folded profile
MIN_E = 0.15                # ... with a clearly eccentric orbit (a circular orbit is an ellipsoidal variable)
SN_MODE = 7.0               # oscillation counted if S/N >= 7 (as module C, Welsh et al. 2011)
MAX_MODES = 20              # prewhitening stops after this many modes (time limit, see the docstring)
F_MAX = 10.0                # 1/d, top of the oscillation spectrum (Kepler long cadence Nyquist: 24.5 1/d)
N_LOW = 2.5                 # the spectrum starts at 2.5 f_orb: below, leftovers of the brightening and drift
OUTLIER_CUT = 5.0           # residual points > 5 MAD sigma from the model are dropped before the spectrum
FIT_NAMES = profile_a.FIT_NAMES   # tp, e, i, omega, S, C

# Presets. Catalog numbers only where checked in the paper text:
#   KOI-54     core.catalog (Welsh et al. 2011, Table 2 / abstract)
#   the others Thompson et al. 2012, ApJ 753, 86 (arXiv:1203.6115), Table 1: P from the harmonic comb,
#              e and i from their tidal-model fit. Their note: "use the resulting orbital parameters with
#              caution". Their omega is measured from another axis (0 = looking down the minor axis), so it
#              is not compared with ours.
THOMPSON = "Thompson et al. 2012, ApJ 753, 86, Table 1"
PRESETS = {
    "KOI-54 (KIC 8112039), our star": dict(kic=8112039, period=catalog.PERIOD, e=catalog.ECC, i=catalog.INCL,
                                           source=catalog.SOURCE),
    "KIC 3749404": dict(kic=3749404, period=20.306630, e=0.636, i=37.53, source=THOMPSON),
    "KIC 9899216": dict(kic=9899216, period=10.915763, e=0.647, i=20.74, source=THOMPSON),
    "KIC 8719324": dict(kic=8719324, period=10.23262347, e=0.600, i=75.78, source=THOMPSON),
    "KIC 8264510": dict(kic=8264510, period=5.6867311, e=0.338, i=29.03, source=THOMPSON),
}


def preset_for(kic):
    """Catalog entry of a preset with this KIC (also when the star was typed by another name), or None."""
    return next((p for p in PRESETS.values() if p["kic"] == kic), None)


# ---------------------------------------------------------------- 1. data
def rough_clean(raw):
    """Before the period is known: F1 (no NaN) and F2 (no bad NASA flags) of module profile, then each
    quarter divided by its own median. F3/F4 need the period (they protect the brightenings), see clean()."""
    lc, _ = filters.drop_empty(raw)
    lc, _ = filters.drop_bad_quality(lc)
    level = lc.groupby("segment").flux.transform("median")
    return lc.assign(flux=lc.flux / level, flux_err=lc.flux_err / level).sort_values("time_bjd", ignore_index=True)


def clean(raw, period, t0):
    """F1-F4 of module profile, exactly as modules A and C use them."""
    lc, _ = filters.drop_empty(raw)
    lc, _ = filters.drop_bad_quality(lc)
    lc = filters.normalise_segments(lc, period, t0)
    lc, _ = filters.drop_outliers(lc, period, t0)
    return lc


# ---------------------------------------------------------------- 2. period from the comb
def comb_period(time, flux, p_min=P_MIN, p_max=P_MAX, n_harm=N_HARM):
    """A brightening that repeats every P puts peaks at f_orb, 2 f_orb, 3 f_orb... (a comb).
    score(f) = q(f) + q(2f) + ... + q(n_harm f) is highest when every tooth sits on a peak.

    Module A sums the raw power. Here each tooth scores q = S/N of the periodogram there (power divided by
    the mean power within +-COMB_NOISE_HALF), capped at SN_CAP. Why: real SAP has slow "red" noise with a lot
    of power at low frequencies; with raw power a period 2-7x too long won by putting more teeth there
    (KIC 8264510 came out as 5 P). Divided by the local mean, noise scores ~1 everywhere; the cap stops one
    giant oscillation from deciding the period. Teeth below F_DRIFT (periods > 30 d) are not counted at all.

    Multiples: a signal rich in harmonics (sharp brightening, narrow eclipse) has strong peaks far beyond the
    20th, so P/2, P/3, P/4 score as high as P (their teeth land on every 2nd, 3rd, 4th peak), or higher when
    the first teeth of P sit in slow variability or below F_DRIFT (KOI-51: P/4 scored 200, P 185). So the
    best P is tested against m P, m in MULTIPLES: every m-th tooth of m P is a tooth of P; the other teeth
    ("new") fall between them. If the new teeth also sit on real peaks (mean S/N >= NEW_SN and >= NEW_SHARE x
    the shared teeth), m P is the true period; repeat. If P is right, the new teeth are noise and P stays.
    contrast: how many MAD sigmas the best score stands above the scores of all trial periods.
    """
    span = time.max() - time.min()
    p_max = min(p_max, span / 3)                   # at least 3 repetitions in the data
    if p_max <= p_min:
        raise ValueError(f"data span {span:.0f} d is too short for a period search")
    freq, power, _ = stats.lomb_scargle(time, flux, 0.9 / p_max, n_harm / p_min)
    q = np.minimum(power / tides_a.noise_curve(freq, power, COMB_NOISE_HALF), SN_CAP)
    trial = np.arange(1 / p_max, 1 / p_min, (freq[1] - freq[0]) / n_harm)

    def tooth(fk):                                 # q at frequency fk; NaN (not counted) below F_DRIFT
        return np.where(fk >= F_DRIFT, np.interp(fk, freq, q, right=0.0), np.nan)

    score = sum(np.nan_to_num(tooth(k * trial)) for k in range(1, n_harm + 1))
    best = int(np.argmax(score))
    f, times = trial[best], 1
    grown = True
    while grown:
        grown = False
        for m in MULTIPLES:
            g = f / m                                              # trial frequency of m P
            if 1 / g > p_max:
                continue
            new = tooth(np.array([k * g for k in range(1, n_harm + 1) if k % m]))
            shared = tooth(np.array([k * g for k in range(1, n_harm + 1) if k % m == 0]))
            if np.isfinite(new).any() and np.isfinite(shared).any() and                     np.nanmean(new) >= max(NEW_SN, NEW_SHARE * np.nanmean(shared)):
                f, times, grown = g, times * m, True
                break
    contrast = (score[best] - np.median(score)) / stats.mad_sigma(score)
    return dict(period=1 / f, freq=freq, power=power, trial=trial, score=score,
                contrast=float(contrast), multiple=times, best_score_period=float(1 / trial[best]))


def nbins_for(period):
    """Phase bins of ~1 h (odd number, so one bin is centred on phase 0), between 51 and 1001."""
    return int(np.clip(round(period * 24), 51, 1001)) | 1


def peak_time(lc, period):
    """t0 (BJD): time of the maximum of the folded, binned light curve, put on the first cycle in the data."""
    t_ref = lc.time_bjd.min()
    centers, med, _err, _n = stats.bin_phase(stats.fold(lc.time_bjd.values, period, t_ref), lc.flux.values,
                                             nbins_for(period))
    t0 = t_ref + centers[np.nanargmax(med)] * period
    return t0 + period if t0 < t_ref else t0


# ---------------------------------------------------------------- 5. profile
def fit_profile(phase, flux, err, period, i_fixed=None):
    """core.orbit.heartbeat_model fitted to the mean profile over the WHOLE orbit (|phase| < 0.5).

    Why the whole orbit (module B uses |phase| < 0.1): at lower e the brightening is wide and the model's
    1/r^3 changes all along the orbit, so a narrow window would cut it. The same model and the same error
    recipe as modules.profile.analysis.fit_heartbeat: least_squares on (model - flux) / err, errors from
    (J^T J)^-1 * chi2_nu. Differences: tp may lie anywhere within +-P/4 of the peak (an inclined orbit
    peaks away from periastron), and several starts in e, omega (and i) so no start decides the answer.
    i_fixed: keep i at this value (deg). Returns a dict like fit_heartbeat plus r2 (share of variance explained).
    """
    good = np.isfinite(flux) & np.isfinite(err) & (err > 0)
    phase, y, sigma = np.asarray(phase)[good], np.asarray(flux)[good], np.asarray(err)[good]
    t = phase * period
    free = [n != "i" or i_fixed is None for n in FIT_NAMES]

    def full(p):
        p = list(p)
        return p if i_fixed is None else p[:2] + [i_fixed] + p[2:]

    def residuals(p):
        tp, e, i, omega, S, C = full(p)
        return (orbit.heartbeat_model(t, period, tp, e, i, omega, S, C) - y) / sigma

    quiet = np.median(y[np.abs(phase) >= 0.3])
    amplitude = y.max() - quiet
    lower = np.array([-period / 4, 0.0, 0.0, 0.0, -np.inf, -np.inf])[free]
    upper = np.array([period / 4, 0.99, 90.0, 360.0, np.inf, np.inf])[free]
    best = None
    for e0 in (0.3, 0.6, 0.85):
        # face-on model: peak - apastron level = S (1/(1-e)^3 - 1/(1+e)^3), so this S gives about the right height
        s0 = amplitude / ((1 - e0) ** -3 - (1 + e0) ** -3)
        for i0 in ((10.0, 45.0, 80.0) if i_fixed is None else (i_fixed,)):
            for w0 in (45.0, 135.0, 225.0, 315.0):
                p0 = np.array([0.0, e0, i0, w0, s0, quiet])[free]
                res = least_squares(residuals, p0, bounds=(lower, upper), x_scale="jac")
                if best is None or res.cost < best.cost:
                    best = res
    dof = len(y) - sum(free)
    chi2_nu = 2 * best.cost / dof
    cov = np.linalg.pinv(best.jac.T @ best.jac) * chi2_nu
    errors = np.sqrt(np.abs(np.diag(cov)))
    errors = list(errors) if i_fixed is None else list(errors[:2]) + [0.0] + list(errors[2:])
    out = {n: float(v) for n, v in zip(FIT_NAMES, full(best.x))}
    out.update({f"{n}_err": float(s) for n, s in zip(FIT_NAMES, errors)})
    model = y - best.fun * sigma
    out["chi2_nu"] = float(chi2_nu)
    out["r2"] = float(1 - np.sum((y - model) ** 2) / np.sum((y - y.mean()) ** 2))  # share of variance explained
    return out


# ---------------------------------------------------------------- 6. tides
def find_modes(time, y, period, fmin, fmax):
    """Prewhitening as in module C, shortened: spectrum -> most noticeable peak (amplitude / local noise)
    -> if S/N >= SN_MODE, fit that sinusoid and subtract it -> repeat (at most MAX_MODES times).
    n = f / f_orb; 'harmonic' = closer to a whole number than the frequency resolution 1 / T allows.
    Returns (modes table, first spectrum (freq, amp, noise))."""
    t_mid = time.mean()
    T = time.max() - time.min()
    rows, first = [], None
    for _ in range(MAX_MODES):
        freq, amp = tides_a.amplitude_spectrum(time, y, fmin, fmax)
        noise = tides_a.noise_curve(freq, amp)
        if first is None:
            first = (freq, amp, noise)
        k = int(np.argmax(amp / noise))
        if amp[k] / noise[k] < SN_MODE:
            break
        f, a, b, c = tides_a.fit_one(time, y, freq[k], t_mid)
        y = y - tides_a.sinusoids(time, t_mid, c, [f], [a], [b])
        rows.append(dict(f=f, amp=float(np.hypot(a, b)), sn=float(amp[k] / noise[k])))
    modes = pd.DataFrame(rows, columns=["f", "amp", "sn"])
    modes["n"] = modes.f * period
    modes["n_off"] = modes.n - modes.n.round()
    modes["harmonic"] = (np.abs(modes.n_off) < period / T) & (modes.n.round() >= 1)   # 1 / (T f_orb)
    return modes.sort_values("amp", ascending=False, ignore_index=True), first


# ---------------------------------------------------------------- the pipeline
def analyze(raw, catalog_entry=None, use_pdcsap=False, label="this star"):
    """Run steps 1-7 on a raw table (modules.explore.data.load_raw, or synthetic data without quality).

    Returns a dict: numbers {key: (value, unit)}, catalog {key: (value, source)}, steps [step, status, note],
    verdict, explain, and the arrays the figures need. A failed step is reported, not raised, as long as
    the next steps can still run; without a period nothing can run, so that raises ValueError.
    """
    if "quality" not in raw:
        raw = raw.assign(quality=0)
    if use_pdcsap:
        raw = raw.assign(flux=raw.pdcsap_flux, flux_err=raw.pdcsap_flux_err)
    steps, notes = [], []

    def step(name, ok, note):
        steps.append(dict(step=name, status="ok" if ok else "failed", note=note))

    # 1-2. period from the comb
    rough = rough_clean(raw)
    if len(rough) < 500:
        raise ValueError(f"only {len(rough)} usable points: too few for a period search")
    step("1 data: F1 + F2, quarters to their median", True, f"{len(rough)} of {len(raw)} points, "
         f"{rough.segment.nunique()} quarters, {rough.time_bjd.max() - rough.time_bjd.min():.0f} d")
    comb = comb_period(rough.time_bjd.values, rough.flux.values)
    period, t0 = comb["period"], peak_time(rough, comb["period"])
    step("2 period (comb)", True, f"P = {period:.5f} d, comb {comb['contrast']:.0f} σ above the typical trial"
         + (f"; the best comb was {comb['best_score_period']:.4f} d, the period is {comb['multiple']}× that: the "
            "teeth between its teeth also sit on peaks" if comb["multiple"] > 1 else ""))

    # 3. clean + detrend
    lc = data.detrend(clean(raw, period, t0), period, t0)
    step("3 clean F1–F4 + detrend", True, f"{len(lc)} of {len(raw)} points kept")

    # 4. timing (module A)
    ev, timing, method, period_err = pd.DataFrame(), None, "comb", math.nan
    amp, amp_scatter = math.nan, math.nan
    try:
        ev = period_a.find_brightenings(lc, period, t0)
        used = ev[ev.used] if len(ev) else ev
        if len(used) < MIN_EVENTS:
            raise RuntimeError(f"only {len(used)} brightenings could be timed (need {MIN_EVENTS})")
        timing = period_a.measure_period(used)
        if abs(timing["period"] - period) > 0.01 * period:
            raise RuntimeError(f"timing gives {timing['period']:.4f} d, more than 1% from the comb: not trusted")
        period, period_err, t0, method = timing["period"], timing["period_err"], timing["t0"], "timing"
        amp, amp_scatter = float(np.median(used.amplitude)), float(stats.mad_sigma(used.amplitude))
        step("4 timing (O − C)", True, f"{len(used)} brightenings, scatter {timing['sigma_kepler'] * 24:.2f} h")
    except Exception as exc:  # noqa: BLE001 — any failure: keep the comb period and say why
        timing = None
        step("4 timing (O − C)", False, f"{exc}; the period stays the comb value (no error bar)")

    # 5. profile (module B), whole orbit
    nb = nbins_for(period)
    centers, med, err = profile_a.mean_profile(lc, period, t0, nb)
    fit = fit_profile(centers, med, err, period)
    grid = np.linspace(-0.5, 0.5, 20001)
    shape = profile_a.shape_numbers(grid, profile_a.model_curve(grid, fit, period), period, base_range=(0.4, 0.5))
    half10 = 0.5 * (shape["tenth_right"] - shape["tenth_left"])    # phase, half-width at 10% height
    if np.isfinite(half10) and half10 > 0.1:
        # detrend masked only |phase| < 0.1: wider brightening wings went into its polynomial. Redo with
        # a mask as wide as the brightening (at most 0.3) and fit again.
        mask = float(min(half10, 0.3))
        lc = data.detrend(clean(raw, period, t0), period, t0, mask_half_width=mask)
        centers, med, err = profile_a.mean_profile(lc, period, t0, nb)
        fit = fit_profile(centers, med, err, period)
        shape = profile_a.shape_numbers(grid, profile_a.model_curve(grid, fit, period), period,
                                        base_range=(0.4, 0.5))
        notes.append(f"The brightening is wider than detrend's ±0.1 phase mask (10% level at ±{half10:.2f}); "
                     f"detrend was redone with a ±{mask:.2f} mask.")
    fit_cat = None
    if catalog_entry and catalog_entry.get("i") is not None:
        fit_cat = fit_profile(centers, med, err, period, i_fixed=catalog_entry["i"])
    step("5 profile fit", True, f"e = {fit['e']:.3f}, model explains {fit['r2']:.0%} of the profile variance")
    if math.isnan(amp):                                    # timing failed: amplitude from the profile instead
        amp = float(shape["amplitude"])
    dip = float(np.nanmedian(med[np.abs(centers) >= 0.4]) - np.nanmin(med))
    rise = float(np.nanmax(med) - np.nanmedian(med[np.abs(centers) >= 0.4]))

    # 6. tides (module C): subtract the smooth model only, never a phase template
    t = lc.time_bjd.values
    resid = lc.flux.values - profile_a.model_curve(stats.fold(t, period, t0), fit, period)
    keep = np.abs(resid - np.median(resid)) < OUTLIER_CUT * stats.mad_sigma(resid)
    nyquist = 0.5 / np.median(np.diff(t))
    f_orb = 1 / period
    try:
        modes, spectrum = find_modes(t[keep], resid[keep], period, N_LOW * f_orb, min(F_MAX, nyquist))
        n_harm = int(modes.harmonic.sum())
        step("6 tidal oscillations", True, f"{len(modes)} peaks with S/N ≥ {SN_MODE:g}, {n_harm} at whole multiples "
             f"of f_orb" + (f" (stopped at {MAX_MODES})" if len(modes) == MAX_MODES else ""))
    except Exception as exc:  # noqa: BLE001
        modes, spectrum, n_harm = pd.DataFrame(columns=["f", "amp", "sn", "n", "n_off", "harmonic"]), None, 0
        step("6 tidal oscillations", False, f"{type(exc).__name__}: {exc}")

    # 7. verdict
    n_timed = int(ev.used.sum()) if len(ev) else 0
    checks = [
        dict(check="A repeating signal", ok=comb["contrast"] >= COMB_SIGMAS,
             detail=f"comb {comb['contrast']:.0f} σ above typical trial periods (need ≥ {COMB_SIGMAS:g})"),
        dict(check="Brightenings at regular times", ok=n_timed >= MIN_EVENTS and timing is not None and amp > 0,
             detail=f"{n_timed} brightenings timed by the parabola (need ≥ {MIN_EVENTS}, on one straight line)"),
        dict(check="Tidal model fits, eccentric orbit", ok=fit["r2"] >= MIN_R2 and fit["e"] >= MIN_E,
             detail=f"model explains {fit['r2']:.0%} of the profile (need ≥ {MIN_R2:.0%}), "
                    f"e = {fit['e']:.2f} (need ≥ {MIN_E})"),
        # the model can draw a dip too (high i), so an eclipse alone would pass the check above
        dict(check="Mostly a brightening, not a dip", ok=dip <= 2 * max(rise, 0.0),
             detail=f"folded curve rises {rise * 100:.3f}%, dips {dip * 100:.3f}% below the apastron level "
                    "(dip must not exceed 2× the rise)"),
    ]
    is_hb = all(c["ok"] for c in checks)
    if not checks[3]["ok"]:
        notes.append("Dips dominate the folded curve: eclipses or transits, not tidal brightenings.")
    if fit["i"] < 30:
        notes.append("i comes from the light curve alone and is poorly constrained at low inclination: tilt and "
                     "width trade off (KOI-54 here: i free gives 28° instead of the catalog 5.5°; "
                     "notebooks/D/inclination_ripple.py).")

    numbers = {
        "period": (float(period), "d"),
        "period_err": (float(period_err), "d"),
        "period_comb": (float(comb["period"]), "d"),
        "t0": (float(t0), "BJD"),
        "n_brightenings": (n_timed, ""),
        "oc_scatter": (float(timing["sigma_kepler"] * 24) if timing else math.nan, "h"),
        "amplitude": (float(amp), "fraction"),
        "amplitude_scatter": (float(amp_scatter), "fraction"),
        "e": (fit["e"], ""), "e_err": (fit["e_err"], ""),
        "i": (fit["i"], "deg"), "i_err": (fit["i_err"], "deg"),
        "omega": (fit["omega"], "deg"),
        "fwhm": (float(shape["fwhm"]), "h"),
        "model_r2": (fit["r2"], "fraction"),
        "profile_rise": (rise, "fraction"),
        "profile_dip": (dip, "fraction"),
        "n_modes": (len(modes), "modes"),
        "n_harmonic": (n_harm, "modes"),
    }
    if fit_cat is not None:
        numbers["e_catalog_i"] = (fit_cat["e"], "")
    if len(modes):
        m1 = modes.iloc[0]
        numbers.update(f1=(float(m1.f), "1/d"), f1_harmonic=(float(m1.n), "× f_orb"), f1_amp=(float(m1.amp), "fraction"))
    cat = {}
    if catalog_entry:
        src = catalog_entry["source"]
        cat = {k: (catalog_entry[k], src) for k in ("period", "e", "i") if catalog_entry.get(k) is not None}
        if fit_cat is not None:
            cat["e_catalog_i"] = (catalog_entry["e"], src)

    res = dict(label=label, numbers=numbers, catalog=cat, steps=steps, notes=notes, period_method=method,
               verdict=dict(is_heartbeat=is_hb, checks=checks), fit=fit, fit_catalog_i=fit_cat, shape=shape,
               lc=lc[["time_bjd", "flux", "mission"]], events=ev, timing=timing, comb=comb,
               profile=(centers, med, err), modes=modes, spectrum=spectrum, use_pdcsap=use_pdcsap)
    res["explain"] = explain(res)
    return res


# ---------------------------------------------------------------- explain
def explain(res):
    """3-5 plain sentences built from the numbers."""
    n, cat = res["numbers"], res["catalog"]
    name, p = res["label"], n["period"][0]
    how = (f"timing {n['n_brightenings'][0]} brightenings" if res["period_method"] == "timing"
           else "the comb of repeating frequencies (timing single brightenings did not work)")
    if not res["verdict"]["checks"][0]["ok"]:
        return (f"We find no clear repeating signal in the Kepler light curve of {name}: the best candidate, "
                f"{p:.3f} days, barely stands out from the noise. So it does not behave like a heartbeat star.")
    text = f"The brightness of {name} repeats every {p:.4f} days (found by {how}). "
    if "period" in cat:
        text += f"The catalog gives {cat['period'][0]:g} days. "
    if not res["verdict"]["is_heartbeat"]:
        failed = [c["check"].lower() for c in res["verdict"]["checks"] if not c["ok"]]
        text += ("But it does not look like a heartbeat star, where two stars on an elongated orbit squeeze each "
                 f"other at closest approach: missing — {', '.join(failed)}. ")
        if not res["verdict"]["checks"][3]["ok"]:
            text += ("The curve is dominated by dips, as when one star or a planet passes in front of another "
                     f"(the deepest bin of the folded curve is {n['profile_dip'][0] * 100:.2f}% down). ")
        return text.strip()
    e = n["e"][0]
    text += (f"At every closest approach of the two stars it gets {n['amplitude'][0] * 100:.2f}% brighter for about "
             f"{n['fwhm'][0]:.0f} hours (width at half height), because tides stretch the stars. "
             f"The tidal model gives an orbit elongation (eccentricity, 0 = circle) e = {e:.2f}")
    if "e_catalog_i" in n:
        text += (f" with the tilt free (i = {n['i'][0]:.0f}°, poorly measured from light alone) and "
                 f"e = {n['e_catalog_i'][0]:.2f} with the tilt fixed at the catalog {cat['i'][0]:g}°")
    text += (f"; catalog e = {cat['e'][0]:g}. " if "e" in cat else ". ")
    if n["n_modes"][0]:
        text += (f"After removing the smooth brightening, {n['n_modes'][0]} oscillations remain; "
                 f"{n['n_harmonic'][0]} of them make a whole number of swings per orbit, the fingerprint of "
                 "oscillations driven by the tides.")
    else:
        text += "After removing the smooth brightening, no oscillation stands out of the noise (S/N ≥ 7)."
    return text


# ---------------------------------------------------------------- figures
def _decimate(x, y, n=20000):
    """For the screen only: keep the highest point of every block, so peaks stay visible."""
    k = int(np.ceil(len(x) / n))
    if k <= 1:
        return x, y
    m = len(x) // k * k
    idx = np.arange(m).reshape(-1, k)[np.arange(m // k), np.argmax(y[:m].reshape(-1, k), axis=1)]
    return x[idx], y[idx]


def figures(res):
    """Plotly figures (core.plotting style, no WebGL) by name."""
    n, figs = res["numbers"], {}
    period, t0 = n["period"][0], n["t0"][0]
    flux_name = "PDCSAP" if res["use_pdcsap"] else "SAP"

    fig = plotting.lightcurve(res["lc"], title=f"{res['label']}: Kepler {flux_name}, cleaned (F1–F4) and detrended")
    ev = res["events"]
    if len(ev) and ev.used.any():
        e = ev[ev.used]
        fig.add_trace(go.Scatter(x=e.time - plotting.BKJD0, y=e.height, mode="markers", name="brightening (timed)",
                                 marker=dict(symbol="triangle-down", size=9, color=plotting.COLORS["flare"])))
    figs["lightcurve"] = fig

    comb = res["comb"]
    f_orb = 1 / comb["period"]
    low = comb["freq"] <= (N_HARM + 0.5) * f_orb
    fig = plotting.periodogram(*_decimate(comb["freq"][low], comb["power"][low]), harmonics=range(1, N_HARM + 1),
                               f_orb=f_orb, in_harmonics=True,
                               title=f"Periodogram: a comb of peaks at whole multiples of 1 / {comb['period']:.4f} d")
    figs["comb"] = fig

    x, y = _decimate(1 / comb["trial"][::-1], comb["score"][::-1])
    fig = go.Figure(go.Scatter(x=x, y=y, mode="lines", line=dict(width=1, color=plotting.COLORS["Kepler"])))
    fig.add_vline(x=comb["period"], line=dict(dash="dot", color=plotting.TEXT),
                  annotation_text=f"best: {comb['period']:.4f} d")
    fig.update_layout(title="Comb score for every trial period", xaxis_type="log", showlegend=False,
                      xaxis_title="Trial period (d)", yaxis_title="Sum of Lomb–Scargle power at k·f, k = 1…20")
    figs["comb_score"] = fig

    centers, med, err = res["profile"]
    lc = res["lc"]
    grid = np.linspace(-0.5, 0.5, 4001)
    fig = plotting.phase_plot(stats.fold(lc.time_bjd.values, period, t0), lc.flux.values,
                              binned=(centers, med, err), model=(grid, profile_a.model_curve(grid, res["fit"], period)),
                              title=f"Folded with P = {period:.4f} d: mean profile and tidal model "
                                    f"(e = {n['e'][0]:.2f}, i = {n['i'][0]:.0f}°, ω = {n['omega'][0]:.0f}°)")
    sh = res["shape"]
    for ph, label in ((sh["half_left"], "half height"), (sh["half_right"], "")):
        if np.isfinite(ph):
            fig.add_vline(x=ph, line=dict(dash="dot", width=1, color="#888888"), annotation_text=label)
    fig.add_annotation(x=sh["peak_phase"], y=sh["base"] + sh["amplitude"], text="peak", ay=-30)
    lo, hi = np.nanpercentile(med, [0, 100])
    pad = 0.3 * (hi - lo) + 1e-5
    fig.update_yaxes(range=[lo - pad, hi + pad])
    figs["profile"] = fig

    if res["timing"] is not None:
        tm, used = res["timing"], ev[ev.used]
        oc = (used.time - tm["t0"] - used.n * tm["period"]) * 24
        fig = go.Figure(go.Scatter(x=used.n, y=oc, mode="markers", name="Kepler",
                                   error_y=dict(array=used.time_err * 24, thickness=1, width=0),
                                   marker=dict(size=7, color=plotting.COLORS["Kepler"])))
        fig.add_hline(y=0, line=dict(dash="dot", color=plotting.TEXT))
        fig.update_layout(title=f"O − C: P = {tm['period']:.5f} ± {tm['period_err']:.5f} d, "
                                f"scatter {tm['sigma_kepler'] * 24:.2f} h",
                          xaxis_title="Brightening number n", yaxis_title="Observed − computed time (h)")
        figs["oc"] = fig

    if res["spectrum"] is not None:
        freq, amp, noise = res["spectrum"]
        modes = res["modes"]
        harm = sorted(set(modes.n[modes.harmonic].round().astype(int)))[:12]
        x, y = _decimate(freq, amp * 1e6)
        fig = plotting.periodogram(x, y, harmonics=harm, f_orb=1 / period, in_harmonics=True,
                                   title="Oscillations left after subtracting the smooth tidal model")
        fig.add_trace(go.Scatter(x=freq * period, y=SN_MODE * noise * 1e6, mode="lines", name=f"S/N = {SN_MODE:g}",
                                 line=dict(dash="dash", width=1, color=plotting.COLORS["TESS"])))
        if len(modes):
            fig.add_trace(go.Scatter(x=modes.n, y=modes.amp * 1e6, mode="markers", name="oscillation found",
                                     text=np.where(modes.harmonic, "whole harmonic", "not a harmonic"),
                                     hovertemplate="n = %{x:.3f}, %{y:.0f} ppm, %{text}",
                                     marker=dict(size=9, symbol="circle-open", color=plotting.COLORS["flare"])))
        fig.update_layout(showlegend=True)
        fig.update_yaxes(title="Amplitude (ppm)")
        figs["spectrum"] = fig
    return {k: period_a.without_webgl(f) for k, f in figs.items()}
