"""Module profile — owner B: the shape of the KOI-54 brightening and why it looks like that."""
import math

import astropy.constants as const
import astropy.units as u
import numpy as np
import pandas as pd
from scipy.ndimage import uniform_filter1d
from scipy.optimize import least_squares

from core import catalog, data, orbit, stats
from core.contract import Check, Result
from modules.profile import filters, result_cache

# P/1001 ~ 1 h per bin: much narrower than the ~19 h flare, still ~60 Kepler points per bin.
# Odd, so that one bin is centred exactly on phase 0 and the peak is not split between two bins.
NBINS = 1001
N_BOOT = 100          # flare resamplings for the error of e: ~6 s, spread known to ~7%
# Systematic error of e from the pulsation ripple the model cannot describe. Measured on synthetic data with
# a ripple twice KOI-54's (two modes of 0.1%): e misses by up to 0.015, we round up (test_profile checks). Bootstrap
# cannot see it: the ripple is the same in every flare.
RIPPLE_SYS = 0.02
SCAN_E = np.round(np.arange(0.70, 0.905, 0.02), 2)   # e grid of the chi^2 valley figure: ~7 s


def mean_profile(lc, period, t0, nbins=NBINS):
    """Mean brightening profile: fold -> median in phase bins.

    lc — flare windows cleaned by filters.clean_sap (pass only one mission), period and t0 in days / BJD.
    Returns centers (phase, 0 = flare maximum), med (flux, level next to the flare ~ 1), err (error of med).
    Bins outside the flare windows are empty (NaN).
    """
    phase = stats.fold(lc.time_bjd.values, period, t0)
    centers, med, err, _count = stats.bin_phase(phase, lc.flux.values, nbins)
    return centers, med, err


def _crossing(x, y, k, level, step):
    """Phase where y first drops below `level`, walking from the peak index k by step (-1 left, +1 right).

    Between the last point at/above the level (a) and the first below it (b) the curve is taken
    as a straight line: x = x_a + (level - y_a) * (x_b - x_a) / (y_b - y_a).
    NaN if the curve never drops below the level.
    """
    j = k
    while 0 <= j + step < len(y) and y[j + step] >= level:
        j += step
    a, b = j, j + step
    if not 0 <= b < len(y):
        return math.nan
    return x[a] + (level - y[a]) * (x[b] - x[a]) / (y[b] - y[a])


def shape_numbers(phase, flux, period, base_range=(0.08, 0.1)):
    """Width and asymmetry of the flare, measured on the profile without any model.

    base       level next to the flare: median at 0.08 <= |phase| <= 0.1 (3.3-4.2 d from the peak),
               the edge of the cleaned flare window
    peak       the highest point within |phase| < 0.05;  amplitude = peak - base
    fwhm       width at base + 0.5 * amplitude (full width at half maximum)
    rise_time  from the 10% level (base + 0.1 * amplitude) up to the peak
    decay_time from the peak down to the 10% level
    asymmetry  decay_time / rise_time (1 = symmetric)
    dip_depth  how far the profile goes below base within |phase| < 0.05 (0 = no dip)
    Times in hours (phase * period * 24), amplitude and dip_depth as fractions.
    """
    good = np.isfinite(flux)                      # empty bins of bin_phase are NaN
    x, y = np.asarray(phase)[good], np.asarray(flux)[good]

    base = np.median(y[(np.abs(x) >= base_range[0]) & (np.abs(x) <= base_range[1])])
    near = np.flatnonzero(np.abs(x) < 0.05)
    k = near[np.argmax(y[near])]
    amplitude = y[k] - base

    half, tenth = base + 0.5 * amplitude, base + 0.1 * amplitude
    half_left, half_right = _crossing(x, y, k, half, -1), _crossing(x, y, k, half, +1)
    tenth_left, tenth_right = _crossing(x, y, k, tenth, -1), _crossing(x, y, k, tenth, +1)
    to_hours = period * 24
    rise = (x[k] - tenth_left) * to_hours
    decay = (tenth_right - x[k]) * to_hours

    return {
        "fwhm": (half_right - half_left) * to_hours, "rise_time": rise, "decay_time": decay,
        "asymmetry": decay / rise, "amplitude": amplitude, "base": base, "peak_phase": x[k],
        "dip_depth": max(0.0, base - y[near].min()),
        # phases of the crossings, for marking them on the plot
        "half_left": half_left, "half_right": half_right, "tenth_left": tenth_left, "tenth_right": tenth_right,
    }


FIT_NAMES = ["tp", "e", "i", "omega", "S", "C"]


def fit_heartbeat(phase, flux, err, period, window=0.1, e_start=0.7, i_fixed=None, e_fixed=None):
    """Fit core.orbit.heartbeat_model to the mean profile within |phase| < window; the period stays fixed.

    Why a window: filters.clean_sap keeps only |phase| < 0.1, each flare divided by its own drift line,
    so the level is set per flare and C absorbs what is left of it. window=0.05 fits only the core,
    to see how much e depends on the wings.
    Free parameters: tp (time of periastron, d from t0), e, i (deg), omega (deg), S (amplitude scale),
    C (level offset). least_squares minimises sum(((model - flux) / err)^2) within the bounds
    -0.5 <= tp <= 0.5 d, 0 <= e <= 0.99, 0 <= i <= 90, 0 <= omega <= 360.
    i and omega barely change the shape (sin^2 i ~ 0.01 for KOI-54), so the chi^2 surface is flat and
    bumpy along them: we start from several (i, omega) and keep the best fit. e starts far from 0.83
    on purpose, so the answer is not the catalog value fed back in.
    Errors: cov = (J^T J)^-1 * chi2_nu, J — Jacobian of the residuals at the minimum. The factor
    chi2_nu (> 1 here, because of the pulsation ripple the model does not describe) widens the errors
    to the real scatter of the profile around the model.
    i_fixed: keep i at this value (deg) instead of fitting it. Needed for KOI-54: with i free the fit
    trades tilt for width (e = 0.77 at i = 26°, e = 0.82 at i = 5.5°, chi2 almost the same), because the
    pulsation ripple, which the model cannot describe, decides between them. Then i_err = 0.
    e_fixed: keep e at this value too (for chi2_scan: how good is the best fit at each e). Then e_err = 0.
    Returns a dict: each name in FIT_NAMES, its error name_err, and chi2_nu.
    """
    phase, flux, err = np.asarray(phase), np.asarray(flux), np.asarray(err)
    good = (np.abs(phase) < window) & np.isfinite(flux) & np.isfinite(err) & (err > 0)
    t, y, sigma = phase[good] * period, flux[good], err[good]

    fixed = {n: v for n, v in (("e", e_fixed), ("i", i_fixed)) if v is not None}
    free = [n not in fixed for n in FIT_NAMES]                 # which of the 6 parameters are fitted

    def full(p, fill=None):                                     # fitted values -> all 6 parameters
        values = iter(p)
        return np.array([(fixed[n] if fill is None else fill) if n in fixed else next(values)
                         for n in FIT_NAMES])

    def residuals(p):
        tp, e, i, omega, S, C = full(p)
        return (orbit.heartbeat_model(t, period, tp, e, i, omega, S, C) - y) / sigma

    quiet = np.median(y[np.abs(phase[good]) >= 0.8 * window])   # starting level: the window's edges
    amplitude = y.max() - quiet
    lower = np.array([-0.5, 0.0, 0.0, 0.0, -np.inf, -np.inf])[free]
    upper = np.array([0.5, 0.99, 90.0, 360.0, np.inf, np.inf])[free]
    e0 = e_start if e_fixed is None else e_fixed
    i_starts = (10.0, 45.0, 80.0) if i_fixed is None else (i_fixed,)
    omega_starts = (45.0, 135.0) if i_fixed is None else (45.0, 135.0, 225.0, 315.0)

    best = None
    for i_start in i_starts:
        for omega_start in omega_starts:
            # peak of the model = S / (1 - e)^3 at i = 0, so this S gives roughly the right height
            p0 = np.array([0.0, e0, i_start, omega_start, amplitude * (1 - e0) ** 3, quiet])[free]
            res = least_squares(residuals, p0, bounds=(lower, upper), x_scale="jac")
            if best is None or res.cost < best.cost:
                best = res

    chi2_nu = 2 * best.cost / (len(y) - sum(free))              # cost = 0.5 * sum(residuals^2)
    cov = np.linalg.pinv(best.jac.T @ best.jac) * chi2_nu     # pinv: survives a flat direction (i, omega)
    errors = full(np.sqrt(np.abs(np.diag(cov))), fill=0.0)    # a fixed parameter has no fit error
    out = {n: float(v) for n, v in zip(FIT_NAMES, full(best.x))}
    out.update({f"{n}_err": float(s) for n, s in zip(FIT_NAMES, errors)})
    out["chi2_nu"] = float(chi2_nu)
    return out


def chi2_scan(centers, med, err, period, e_values, i_fixed=None):
    """chi^2/nu of the best fit at each fixed e (the other parameters fitted). Shows how sharply the light
    curve picks e: a deep narrow valley = e is measured, a flat valley = it is not."""
    return np.array([fit_heartbeat(centers, med, err, period, e_fixed=e, i_fixed=i_fixed)["chi2_nu"]
                     for e in e_values])


def running_mean_one_ripple(centers, flux):
    """Running mean over one ripple period: round(1/90 / step) bins, 11 at NBINS = 1001, which is exactly
    1/91 of the orbit (P/91 = 11.0 h). A sine averaged over its whole period is 0, so the 91st harmonic
    disappears and the 90th (P/90 = 11.1 h) drops to ~1%, but the flare gets wider. Used only to check the shape numbers without any model; the Result does not use it."""
    step = centers[1] - centers[0]
    width = int(round((1 / 90) / step)) | 1                    # odd number of bins, centred on each bin
    return uniform_filter1d(flux, width, mode="nearest")


def bootstrap_e(clean, period, t0, i_fixed=None, n=100, seed=0):
    """Error of e by resampling whole flares (task step 3): draw as many flares as we have, with
    replacement, rebuild the mean profile, refit; the spread of the n values of e is the error.
    It answers "how much would e change with another set of flares", without trusting chi2."""
    kepler = clean[clean.mission == "Kepler"]
    flare_no = np.round((kepler.time_bjd.values - t0) / period)
    flares = np.unique(flare_no)
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(n):
        pick = rng.choice(flares, flares.size, replace=True)
        sample = pd.concat([kepler[flare_no == k] for k in pick])
        values.append(fit_heartbeat(*mean_profile(sample, period, t0), period, i_fixed=i_fixed)["e"])
    return float(np.std(values, ddof=1))


def semi_major_axis(period_days, total_mass_msun):
    """Kepler's third law: a^3 = G (M1 + M2) P^2 / (4 pi^2). Returns an astropy Quantity (R_sun)."""
    P = period_days * u.day
    M = total_mass_msun * u.M_sun
    return ((const.G * M * P**2 / (4 * np.pi**2)) ** (1 / 3)).to(u.R_sun)


R_STAR = np.mean(catalog.RADIUS)   # R_sun; the two stars are 2.20 and 2.33, we use their mean


def periastron_distance_rstar(e, period=catalog.PERIOD):
    """Closest distance between the stars, r_p = a (1 - e), in stellar radii.
    a from Kepler's third law with the catalog masses (sum of the two)."""
    a = semi_major_axis(period, sum(catalog.MASS))
    return float(a.value * (1 - e) / R_STAR)


def model_curve(phase, fit, period):
    """heartbeat_model with the fitted parameters, on a phase grid."""
    return orbit.heartbeat_model(np.asarray(phase) * period, period, fit["tp"], fit["e"],
                                 fit["i"], fit["omega"], fit["S"], fit["C"])


def analyze(lc=None, ephemeris=None) -> Result:
    """lc=None -> core.data.load_raw_sap(): raw SAP flux, cleaned here by our own filters (filters.py),
    agreed with Dmytro. A given lc must be raw too (with a quality column; missing = no NASA flags).
    ephemeris=None -> core.catalog.EPHEMERIS.
    On the real data the Result is saved in cache/ and reused while code, data and ephemeris are unchanged
    (result_cache.py): the fit takes ~15 s, and the app should not redo it after every restart."""
    raw = data.load_raw_sap() if lc is None else lc
    ephemeris = catalog.EPHEMERIS if ephemeris is None else ephemeris  # t0 is known once data are loaded
    if lc is None:
        key = result_cache.fingerprint(ephemeris)
        return result_cache.load_or_compute(key, lambda: _analyze(raw, ephemeris))
    return _analyze(raw, ephemeris)


def _analyze(raw, ephemeris):
    """The whole analysis: filters, mean profile, shape numbers, fit, checks, figures, explain."""
    from modules.profile import figures   # plots live apart, so this file reads as the analysis only

    if "quality" not in raw:
        raw = raw.assign(quality=0)
    period, t0 = ephemeris["period"], ephemeris["t0"]

    clean, report = filters.clean_sap(raw, period, t0)
    kepler, tess = clean[clean.mission == "Kepler"], clean[clean.mission == "TESS"]
    centers, med, err = mean_profile(kepler, period, t0)
    shape = shape_numbers(centers, med, period)

    # i fixed at the catalog value: with i free the fit trades tilt for width (the ripple decides), and
    # e anywhere in 0.74-0.85 fits about equally well. The free fit is kept to show exactly that.
    fit = fit_heartbeat(centers, med, err, period, window=0.1, i_fixed=catalog.INCL)
    free = fit_heartbeat(centers, med, err, period, window=0.1)
    narrow = fit_heartbeat(centers, med, err, period, window=0.05, i_fixed=catalog.INCL)
    e_sys = abs(fit["e"] - narrow["e"])           # e depends a little on how much of the wings we fit
    e_boot = bootstrap_e(clean, period, t0, i_fixed=catalog.INCL, n=N_BOOT)
    e_err = math.hypot(e_boot, e_sys, RIPPLE_SYS)
    chi2_fixed = chi2_scan(centers, med, err, period, SCAN_E, i_fixed=catalog.INCL)
    chi2_free = chi2_scan(centers, med, err, period, SCAN_E)

    grid = np.linspace(-0.1, 0.1, 4001)
    model_shape = shape_numbers(grid, model_curve(grid, fit, period), period)
    # The ripple (0.1%) is as large as the 10% level (0.07%) and moves the half-height crossings, so the
    # shape numbers of the Result come from the smooth model. Check without a model: average both the data
    # and the model over one ripple period; they must then give the same shape.
    ok = np.isfinite(med)
    smooth_data = shape_numbers(centers[ok], running_mean_one_ripple(centers[ok], med[ok]), period)
    smooth_model = shape_numbers(centers[ok], running_mean_one_ripple(centers[ok],
                                 model_curve(centers[ok], fit, period)), period)

    a = semi_major_axis(period, sum(catalog.MASS)).value
    # The phase figures show the whole orbit, -0.5..0.5; the fit window has only |phase| < 0.1. For them only:
    # the same F1-F4, then each orbit levelled by a parabola through its quiet part (filters.whole_orbit).
    orbit_lc = filters.whole_orbit(raw[raw.mission == "Kepler"], period, t0)
    orbit_tess = filters.whole_orbit(raw[raw.mission == "TESS"], period, t0)
    oc, om, oe = mean_profile(orbit_lc, period, t0)
    rp = periastron_distance_rstar(fit["e"], period)
    rp_err = a * e_err / R_STAR

    numbers = {
        "e": (float(fit["e"]), ""),
        "i": (float(free["i"]), "deg"),            # what the light curve alone says about the tilt
        "omega": (float(free["omega"]), "deg"),
        "fwhm": (float(model_shape["fwhm"]), "h"),           # smooth model: the ripple fools the raw profile
        "rise_time": (float(model_shape["rise_time"]), "h"),
        "decay_time": (float(model_shape["decay_time"]), "h"),
        "asymmetry": (float(model_shape["asymmetry"]), ""),
        "periastron_distance_rstar": (rp, "R★"),
    }
    checks = [
        Check("excentricita e (svetelná krivka, sklon pevne podľa katalógu)", float(fit["e"]), catalog.ECC, "",
              catalog.SOURCE + ", radiálne rýchlosti", 0.05 / catalog.ECC),
        # i is barely constrained (sin^2 i ~ 0.01): "agrees" here means within 2 of our own errors.
        Check("sklon i, len zo svetelnej krivky (voľné i)", float(free["i"]), catalog.INCL, "deg",
              catalog.SOURCE, max(2 * free["i_err"], 1e-9) / catalog.INCL),
        Check("vzdialenosť v periastre", rp, 6.0, "R★", "Ogilvie 2014, arXiv:1406.2207", 0.3),
    ]

    shapes = {"z dát": shape, "dáta, priemer za 11 h": smooth_data,
              "hladký model (→ výsledok)": model_shape, "model, priemer za 11 h": smooth_model}
    table = figures.numbers_table(shapes, fit, free, e_err, e_boot, e_sys, RIPPLE_SYS, rp, rp_err)
    figs = [
        figures.raw_lightcurve(raw, period, t0),
        report,
        figures.profile_with_model(orbit_lc, oc, om, oe, fit, model_shape, period, t0,
                                   n_fit=len(np.unique(np.round((kepler.time_bjd - t0) / period))),
                                   data_amp=shape["amplitude"]),
        table,
        figures.chi2_valley(SCAN_E, chi2_fixed, chi2_free, fit["e"], e_err, catalog.ECC, catalog.INCL),
        figures.kepler_vs_tess(oc, om, orbit_tess, period, t0),
        figures.param_slider(oc, om, fit, period, "e"),
        figures.param_slider(oc, om, fit, period, "i"),
        figures.param_slider(oc, om, fit, period, "omega"),
        figures.orientation_grid(fit["e"], period, oc, om, tp=fit["tp"]),
        figures.orbit_sketch(fit["e"], a, R_STAR, catalog.RADIUS),
    ]
    figs = [f if isinstance(f, pd.DataFrame) else figures.finish(f)   # no TESS data -> no Kepler/TESS figure
            for f in figs if f is not None]

    sk = figures.sk                                  # numbers with a decimal comma, as Slovak readers expect
    explain = (                                      # in Slovak, like everything this module shows
        f"Každých {sk(period, '.1f')} dňa sa hviezda zjasní o {sk(100 * shape['amplitude'], '.2f')} % približne "
        f"na {model_shape['fwhm']:.0f} hodín (šírka v polovici výšky) a zjasnenie je symetrické: narastá "
        f"{model_shape['rise_time']:.0f} h a klesá {model_shape['decay_time']:.0f} h (od 10 % vrcholu). "
        f"Surové dáta z Keplera sme vyčistili sami, krok za krokom (tabuľka nižšie). "
        f"Tvar je odtlačkom slapových síl: pri najväčšom priblížení sa hviezdy navzájom naťahujú a javia sa "
        f"jasnejšie; efekt rastie ako 1/r³. Fit slapového modelu so sklonom pevne na katalógových "
        f"{sk(catalog.INCL, 'g')}° dáva pretiahnutie dráhy (excentricitu) e = {sk(fit['e'], '.2f')} ± "
        f"{sk(e_err, '.2f')}, blízko k hodnote {sk(catalog.ECC, 'g')} zmeranej z rýchlostí hviezd; pri najväčšom "
        f"priblížení je teda vzdialenosť hviezd len {sk(rp, '.1f')} polomeru hviezdy. "
        f"Samotný sklon sa zo svetelnej krivky určiť nedá: dráhu vidíme takmer zhora, takže sklon a natočenie "
        f"tvar takmer nemenia, a pri voľnom sklone fit vyberie i = {free['i']:.0f}° a e = {sk(free['e'], '.2f')}, "
        f"rovnako dobrý opis. Vlnenie, ktoré po modeli zostane, sú slapové oscilácie hviezd (ďalšia záložka)."
    )
    return Result(module="profile", figures=figs, numbers=numbers, checks=checks, explain=explain)
