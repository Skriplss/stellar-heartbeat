"""Experiment (D): can the light curve constrain the inclination i once the pulsation ripple is removed?

Module B fits core.orbit.heartbeat_model to the mean Kepler profile (|phase| < 0.1). With i fixed the
chi^2/nu is ~900 at every i from 5 to 30 deg: the residual is the ~0.1% tidal pulsations (module C), which
the smooth model does not contain. Here we remove those pulsations first and redo the i scan.

How the pulsations are removed (and why this is allowed by CLAUDE.md):
  * NOT a phase template of the brightening. We fit pure sinusoids at the frequencies module C found
    (modules/tides/snapshot.json: S/N >= 7, n = f / f_orb >= 30), i.e. a model of the oscillations only.
  * The sinusoids are fitted ONLY outside the brightenings (|phase| >= 0.1, ~80% of the data), so the
    brightening itself cannot leak into them. Inside the brightenings they are extrapolated: tidally
    excited modes keep a constant amplitude and phase (that is why C finds sharp, exact harmonics), so a
    sinusoid fitted to 4 years of quiet data predicts the ripple under the flare too.
  * Weak point of this choice: harmonics of the orbit that are fitted with a gap of the same 20% of
    phase in every orbit are not fully independent; some combinations of them live mostly inside the gap
    and are poorly pinned by the quiet data. ripple_uncertainty() measures how well the ripple under the
    flare is predicted, so we know whether the extrapolation is trustworthy.
  * So the modes are added from the strongest down (K = 2, 4, 7, ...) and for each K we print how
    precisely the ripple under the flare is predicted. Up to ~20 modes it is predicted to ~2 ppm (bin
    error ~10 ppm); from ~30 modes on the error grows to 14-50 ppm: the extra weak harmonics are no longer
    pinned under the flare and the fit puts made-up ripple there. Full i scans are run for
    K = 2 (harmonics 90 + 91 only), K_MAIN (the largest K whose ripple error < 1/4 of a bin error) and
    all 67 modes (to show the ill-conditioned case).
The ripple model is divided out of the raw SAP flux; then module B's own filters (filters.clean_sap),
mean profile and fit run unchanged, so the result compares one to one with module B.

Run from the repo root:  PYTHONPATH=. .venv/Scripts/python.exe notebooks/D/inclination_ripple.py
"""
import io
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from core import catalog, data, stats
from modules.profile import analysis as pa, filters

warnings.filterwarnings("ignore")

WINDOW = 0.1                       # |phase| < 0.1: the brightening window of module B
SN_MIN, N_MIN = 7.0, 30            # the modes module C counts (S/N >= 7, harmonic number >= 30)
I_GRID = [0.001, 2.5, 5, 5.5, 7.5, 10, 11, 12, 13, 14, 15, 16, 17, 18, 20, 26, 30, 40, 60]   # deg;
                                   # 11-18 added to locate the minimum.  "0" is 0.001: at exactly i = 0
                                   # omega drops out of the model, its Jacobian column is 0 and fit_heartbeat
                                   # (x_scale="jac") stalls (chi2/nu 1583 vs 927 at i = 0.001; same model)
K_LIST = (2, 4, 7, 10, 15, 20, 31, 45, 67)   # numbers of strongest modes tried
E_STARTS = (0.6, 0.75, 0.85)       # fit_heartbeat starts e at one value only; several starts avoid
                                   # the local minima seen at i = 0 and 40 deg (e stuck at 0.69)
OUTLIER_CUT = 5.0                  # quiet points > 5 MAD sigma from the sinusoid fit are dropped
SNAPSHOT = Path(__file__).resolve().parents[2] / "modules" / "tides" / "snapshot.json"


# ---------------------------------------------------------------- the mode list of module C
def load_modes():
    """Frequencies of module C's mode table (figure 2 of the snapshot), only S/N >= 7 and n >= 30."""
    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    table = next(pd.read_json(io.StringIO(f["table"]), orient="split") for f in snap["figures"] if "table" in f)
    table = table.rename(columns={"f (1/d)": "f", "n = f / f_orb": "n", "amplitude (ppm)": "amp_ppm"})
    strong = table[(table["S/N"] >= SN_MIN) & (table.n >= N_MIN)]
    return strong.sort_values("amp_ppm", ascending=False).reset_index(drop=True)   # strongest first


# ---------------------------------------------------------------- fitting the ripple outside the flares
def quiet_kepler(raw, period, t0):
    """Kepler SAP with module B's filters F1-F4 (same as modules period and tides), slow trends removed by
    core.data.detrend (polynomial per chunk, flares masked; never lc.flatten). Returns the points outside
    the brightenings: time (BJD), flux - 1 (fraction)."""
    lc, _ = filters.drop_empty(raw[raw.mission == "Kepler"])
    lc, _ = filters.drop_bad_quality(lc)
    lc = filters.normalise_segments(lc, period, t0)
    lc, _ = filters.drop_outliers(lc, period, t0)
    lc = data.detrend(lc, period, t0, mask_half_width=WINDOW)
    quiet = np.abs(stats.fold(lc.time_bjd.values, period, t0)) >= WINDOW
    return lc.time_bjd.values[quiet], lc.flux.values[quiet] - 1.0


def design(t, freqs, t_mid):
    """Columns: 1, sin(2 pi f_k (t - t_mid)), cos(...) for every frequency. The ripple is linear in the
    sin/cos amplitudes, so with the frequencies fixed one linear least-squares solve fits it."""
    x = 2 * np.pi * np.outer(t - t_mid, freqs)
    return np.column_stack([np.ones_like(t), np.sin(x), np.cos(x)])


def fit_ripple(t, y, freqs, t_mid):
    """Sinusoids at fixed frequencies, linear least squares; drop > 5 MAD-sigma outliers, fit again.
    Returns coefficients, their covariance sigma^2 (A^T A)^-1 and the residual noise sigma."""
    keep = np.ones(t.size, bool)
    for _ in range(2):
        A = design(t[keep], freqs, t_mid)
        coef, *_ = np.linalg.lstsq(A, y[keep], rcond=None)
        resid = y - design(t, freqs, t_mid) @ coef
        sigma = stats.mad_sigma(resid[keep])
        keep = np.abs(resid) < OUTLIER_CUT * sigma
    A = design(t[keep], freqs, t_mid)
    cov = sigma**2 * np.linalg.inv(A.T @ A)
    return coef, cov, sigma


def ripple(t, freqs, coef, t_mid):
    """The oscillations only (the constant term is left out: it is a level, not a ripple)."""
    return design(t, freqs, t_mid)[:, 1:] @ coef[1:]


def ripple_uncertainty(clean, freqs, coef, cov, t_mid, period, t0):
    """How well is the ripple UNDER the flares predicted? Each profile bin is (roughly) the mean of the
    ripple at its points, a linear function B @ coef, so its error is sqrt(diag(B cov B^T)).
    Returns (rms of the binned ripple, median of its error) within |phase| < 0.1, as fractions."""
    t = clean.time_bjd.values
    phase = stats.fold(t, period, t0)
    edges = np.linspace(-0.5, 0.5, pa.NBINS + 1)
    idx = np.digitize(phase, edges) - 1
    A = design(t, freqs, t_mid)
    A[:, 0] = 0.0                                       # constant term is not part of the ripple
    bins = np.unique(idx)
    B = np.array([A[idx == b].mean(axis=0) for b in bins])
    value = B @ coef
    err = np.sqrt(np.einsum("ij,jk,ik->i", B, cov, B))
    return float(np.sqrt(np.mean(value**2))), float(np.median(err))


def derippled_raw(raw, freqs, coef, t_mid):
    """Raw Kepler SAP divided by (1 + ripple): removes the oscillations multiplicatively, before any of
    module B's filters, so its drift lines (fitted 4-6 d from the peak) see no ripple either."""
    kep = raw[raw.mission == "Kepler"]
    return kep.assign(flux=kep.flux / (1 + ripple(kep.time_bjd.values, freqs, coef, t_mid)))


# ---------------------------------------------------------------- the i scan
def best_fit(c, m, err, period, i_fixed=None, window=WINDOW):
    """module B's fit_heartbeat from several e starts (it already tries several omega and i starts);
    keep the lowest chi^2."""
    fits = [pa.fit_heartbeat(c, m, err, period, window=window, e_start=e0, i_fixed=i_fixed) for e0 in E_STARTS]
    return min(fits, key=lambda f: f["chi2_nu"])


def scan(c, m, err, period):
    """Fixed-i fits on I_GRID and the free fit. chi2 = chi2_nu * nu, nu = bins - free parameters."""
    n_bins = int(np.sum((np.abs(c) < WINDOW) & np.isfinite(m) & np.isfinite(err) & (err > 0)))
    rows = []
    for i in I_GRID:
        f = best_fit(c, m, err, period, i_fixed=i)
        rows.append({"i": i, "e": f["e"], "omega": f["omega"], "chi2_nu": f["chi2_nu"],
                     "chi2": f["chi2_nu"] * (n_bins - 5)})
    free = best_fit(c, m, err, period)
    table = pd.DataFrame(rows)
    chi2_min = min(table.chi2.min(), free["chi2_nu"] * (n_bins - 6))
    scale = table.chi2_nu[table.chi2.idxmin()]           # chi2_nu of the best fixed-i fit
    # Delta chi^2 / chi2_nu: chi^2 differences scaled as if the bin errors were sqrt(chi2_nu) times larger,
    # i.e. as if the leftover residual were white noise. It is not (it is correlated), so this is a rough
    # guide, not a formal confidence level.
    table["dchi2_scaled"] = (table.chi2 - chi2_min) / scale
    return table, free


def i_range(table, level):
    inside = table.i[table.dchi2_scaled < level]
    return float(inside.min()), float(inside.max())


def report(name, table, free):
    print(f"\n=== {name} ===")
    print(f"free fit: i = {free['i']:.1f} +- {free['i_err']:.1f} deg, e = {free['e']:.3f}, "
          f"omega = {free['omega']:.0f} deg, chi2/nu = {free['chi2_nu']:.2f}")
    print(table.to_string(index=False, formatters={"e": "{:.3f}".format, "omega": "{:.0f}".format,
                                                   "chi2_nu": "{:.2f}".format, "chi2": "{:.0f}".format,
                                                   "dchi2_scaled": "{:.2f}".format}))
    for level in (1, 4):
        lo, hi = i_range(table, level)
        print(f"scaled dchi2 < {level}: i in [{lo:g}, {hi:g}] deg (grid points)")


def main():
    raw = data.load_raw_sap()
    period, t0 = catalog.EPHEMERIS["period"], catalog.EPHEMERIS["t0"]   # t0 is known once data are loaded
    if "quality" not in raw:
        raw = raw.assign(quality=0)

    # baseline: module B as is (only Kepler is used for the profile)
    clean, _ = filters.clean_sap(raw[raw.mission == "Kepler"], period, t0)
    c, m, err = pa.mean_profile(clean, period, t0)
    print(f"bins in window: {np.sum(np.abs(c) < WINDOW)}, median bin error {np.median(err[np.abs(c) < WINDOW]) * 1e6:.1f} ppm")
    results = {"none (module B)": scan(c, m, err, period)}

    modes = load_modes()
    t_q, y_q = quiet_kepler(raw, period, t0)
    t_mid = t_q.mean()

    def profile_without(K):
        """Fit the K strongest modes outside the flares, divide them out of the raw flux, rebuild the
        mean profile with module B's filters. Returns the profile and diagnostics."""
        freqs = modes.f.values[:K]
        coef, cov, sigma = fit_ripple(t_q, y_q, freqs, t_mid)
        clean_r, _ = filters.clean_sap(derippled_raw(raw, freqs, coef, t_mid), period, t0)
        rms, err_ripple = ripple_uncertainty(clean_r, freqs, coef, cov, t_mid, period, t0)
        c, m, err = pa.mean_profile(clean_r, period, t0)
        amps = np.hypot(coef[1:K + 1], coef[K + 1:]) * 1e6
        info = {"K": K, "quiet_sigma_ppm": sigma * 1e6, "ripple_rms_ppm": rms * 1e6,
                "ripple_err_ppm": err_ripple * 1e6, "bin_err_ppm": np.median(err[np.abs(c) < WINDOW]) * 1e6,
                "A90_ppm": amps[0], "A91_ppm": amps[1]}
        return (c, m, err), info

    # conditioning: how well is the ripple under the flare predicted, and what does it do to the fit
    rows, profiles = [], {}
    for K in K_LIST:
        prof, info = profile_without(K)
        profiles[K] = prof
        f55, free = best_fit(*prof, period, i_fixed=catalog.INCL), best_fit(*prof, period)
        rows.append({**info, "e(i=5.5)": f55["e"], "chi2nu(i=5.5)": f55["chi2_nu"],
                     "free i": free["i"], "free e": free["e"], "free chi2nu": free["chi2_nu"]})
    cond = pd.DataFrame(rows)
    print("\nmodes removed (strongest first); A90/A91 = amplitudes fitted outside the flares "
          "(module C on all data: 289.0 / 224.7 ppm)")
    print(cond.round(3).to_string(index=False))
    ok = cond[cond.ripple_err_ppm < 0.25 * cond.bin_err_ppm]
    k_main = int(ok.K.max())
    print(f"K_MAIN = {k_main}: the most modes whose ripple under the flare is known to < 1/4 of a bin error")

    for K, label in ((2, "harmonics 90+91"), (k_main, f"{k_main} strongest modes (main)"),
                     (len(modes), f"all {len(modes)} modes S/N>=7 (ill-conditioned under the flare)")):
        if K not in profiles:
            profiles[K] = profile_without(K)[0]
        results[label] = scan(*profiles[K], period)

    # what is left after the best fit of the main variant: smooth (model shape) or ripple?
    c, m, err = profiles[k_main]
    # does the preferred i depend on how much of the wings is fitted? (module B's "narrow" check)
    for window in (0.05, 0.07, WINDOW):
        f55, free = best_fit(c, m, err, period, catalog.INCL, window), best_fit(c, m, err, period, None, window)
        print(f"window |phase| < {window}: free i = {free['i']:.1f} +- {free['i_err']:.1f} deg, e = {free['e']:.3f}, "
              f"chi2/nu {free['chi2_nu']:.2f}; at i = 5.5: e = {f55['e']:.3f}, chi2/nu {f55['chi2_nu']:.2f}")
    for i in (catalog.INCL, None):
        f = best_fit(c, m, err, period, i_fixed=i)
        ok_bins = (np.abs(c) < WINDOW) & np.isfinite(m)
        resid = (m - pa.model_curve(c, f, period))[ok_bins]
        smooth = pa.running_mean_one_ripple(c[ok_bins], resid)   # mean over one 11-h ripple period
        print(f"residual, {k_main} modes removed, i = {f['i']:.1f}: rms {np.std(resid) * 1e6:.1f} ppm = smooth part "
              f"{np.std(smooth) * 1e6:.1f} ppm + fast part {np.std(resid - smooth) * 1e6:.1f} ppm "
              f"(bin error {np.median(err[ok_bins]) * 1e6:.1f} ppm)")

    for name, (table, free) in results.items():
        report(name, table, free)


if __name__ == "__main__":
    main()
