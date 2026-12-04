"""Module profile — owner B: the shape of the KOI-54 brightening and why it looks like that."""
import math

import astropy.constants as const
import astropy.units as u
import numpy as np
from scipy.optimize import least_squares

from core import catalog, data, orbit, stats
from core.contract import Check, Result
from modules.profile import filters

# P/1001 ~ 1 h per bin: much narrower than the ~19 h flare, still ~60 Kepler points per bin.
# Odd, so that one bin is centred exactly on phase 0 and the peak is not split between two bins.
NBINS = 1001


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


def fit_heartbeat(phase, flux, err, period, window=0.1, e_start=0.7):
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
    Returns a dict: each name in FIT_NAMES, its error name_err, and chi2_nu.
    """
    phase, flux, err = np.asarray(phase), np.asarray(flux), np.asarray(err)
    good = (np.abs(phase) < window) & np.isfinite(flux) & np.isfinite(err) & (err > 0)
    t, y, sigma = phase[good] * period, flux[good], err[good]

    def residuals(p):
        tp, e, i, omega, S, C = p
        return (orbit.heartbeat_model(t, period, tp, e, i, omega, S, C) - y) / sigma

    quiet = np.median(y[np.abs(phase[good]) >= 0.8 * window])   # starting level: the window's edges
    amplitude = y.max() - quiet
    lower = [-0.5, 0.0, 0.0, 0.0, -np.inf, -np.inf]
    upper = [0.5, 0.99, 90.0, 360.0, np.inf, np.inf]

    best = None
    for i_start in (10.0, 45.0, 80.0):
        for omega_start in (45.0, 135.0):
            # peak of the model = S / (1 - e)^3 at i = 0, so this S gives roughly the right height
            p0 = [0.0, e_start, i_start, omega_start, amplitude * (1 - e_start) ** 3, quiet]
            res = least_squares(residuals, p0, bounds=(lower, upper), x_scale="jac")
            if best is None or res.cost < best.cost:
                best = res

    chi2_nu = 2 * best.cost / (len(y) - len(FIT_NAMES))       # cost = 0.5 * sum(residuals^2)
    cov = np.linalg.pinv(best.jac.T @ best.jac) * chi2_nu     # pinv: survives a flat direction (i, omega)
    errors = np.sqrt(np.abs(np.diag(cov)))
    out = dict(zip(FIT_NAMES, best.x))
    out.update({f"{n}_err": float(s) for n, s in zip(FIT_NAMES, errors)})
    out["chi2_nu"] = float(chi2_nu)
    return out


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
    ephemeris=None -> core.catalog.EPHEMERIS."""
    from modules.profile import figures   # plots live apart, so this file reads as the analysis only

    raw = data.load_raw_sap() if lc is None else lc
    if "quality" not in raw:
        raw = raw.assign(quality=0)
    ephemeris = catalog.EPHEMERIS if ephemeris is None else ephemeris  # t0 is known once data are loaded
    period, t0 = ephemeris["period"], ephemeris["t0"]

    clean, report = filters.clean_sap(raw, period, t0)
    kepler, tess = clean[clean.mission == "Kepler"], clean[clean.mission == "TESS"]
    centers, med, err = mean_profile(kepler, period, t0)
    shape = shape_numbers(centers, med, period)

    fit = fit_heartbeat(centers, med, err, period, window=0.1)
    narrow = fit_heartbeat(centers, med, err, period, window=0.05)
    # The ripple the model leaves out makes e depend on the window: count that as a systematic error.
    e_sys = abs(fit["e"] - narrow["e"])
    e_err = math.hypot(fit["e_err"], e_sys)

    grid = np.linspace(-0.1, 0.1, 4001)
    model_shape = shape_numbers(grid, model_curve(grid, fit, period), period)

    a = semi_major_axis(period, sum(catalog.MASS)).value
    rp = periastron_distance_rstar(fit["e"], period)
    rp_err = a * e_err / R_STAR

    numbers = {
        "e": (float(fit["e"]), ""),
        "i": (float(fit["i"]), "deg"),
        "omega": (float(fit["omega"]), "deg"),
        "fwhm": (float(shape["fwhm"]), "h"),
        "rise_time": (float(shape["rise_time"]), "h"),
        "decay_time": (float(shape["decay_time"]), "h"),
        "asymmetry": (float(shape["asymmetry"]), ""),
        "periastron_distance_rstar": (rp, "R★"),
    }
    checks = [
        Check("eccentricity e (from the light curve alone)", float(fit["e"]), catalog.ECC, "",
              catalog.SOURCE + ", radial velocities", 0.05 / catalog.ECC),
        # i is barely constrained (sin^2 i ~ 0.01): "agrees" here means within 2 of our own errors.
        Check("inclination i (within 2 fit errors)", float(fit["i"]), catalog.INCL, "deg",
              catalog.SOURCE, max(2 * fit["i_err"], 1e-9) / catalog.INCL),
        Check("periastron distance", rp, 6.0, "R★", "Ogilvie 2014, arXiv:1406.2207", 0.3),
    ]

    table = figures.numbers_table(shape, model_shape, fit, e_err, e_sys, rp, rp_err)
    figs = [
        figures.raw_lightcurve(raw),
        report,
        figures.profile_with_model(kepler, centers, med, err, fit, shape, period, t0),
        table,
        figures.kepler_vs_tess(centers, med, tess, period, t0),
        figures.param_slider(centers, med, fit, period, "e"),
        figures.param_slider(centers, med, fit, period, "i"),
        figures.param_slider(centers, med, fit, period, "omega"),
        figures.orientation_grid(fit["e"], period, centers, med),
        figures.orbit_sketch(fit["e"], a, R_STAR, catalog.RADIUS),
    ]
    figs = [f for f in figs if f is not None]   # no TESS data -> no Kepler/TESS figure

    rp_catalog = periastron_distance_rstar(catalog.ECC, period)
    explain = (
        f"Every {period:.1f} days the star brightens by {100 * shape['amplitude']:.2f}% for about "
        f"{shape['fwhm']:.0f} hours (width at half height); we cleaned the raw Kepler data ourselves, "
        f"step by step (table below). "
        f"The shape is the fingerprint of tides: at closest approach the stars come within {rp_catalog:.0f} of their "
        f"own radii (with the catalog orbit), stretch each other and look brighter; the effect grows as 1/r³. "
        f"From the light curve alone the tidal model gives an orbital elongation (eccentricity) "
        f"e = {fit['e']:.2f} ± {e_err:.2f}, below the {catalog.ECC} measured from the stars' velocities; most likely "
        f"because the stars also "
        f"heat each other with their light, which fades more slowly with distance (1/r²) and widens the tails of the "
        f"flash, and a model that knows only tides reads wider tails as a rounder orbit. "
        f"The orbit is seen almost face-on, so its tilt i and turn ω barely change the shape: the fitted "
        f"i = {fit['i']:.0f}° (catalog {catalog.INCL}°) is not a real measurement. "
        f"The ripple left after the model is the stars' tidal oscillations (next tab)."
    )
    return Result(module="profile", figures=figs, numbers=numbers, checks=checks, explain=explain)
