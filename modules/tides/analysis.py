"""Module tides (owner C): tidally excited oscillations of KOI-54 at exact orbital harmonics.

The same steps as notebooks/C (see the notebooks for the long explanations and extra checks):
  1. remove the brightening with the smooth model core.orbit.heartbeat_model (never a phase template)
  2. amplitude spectrum of what is left (Lomb-Scargle), frequencies also as n = f / f_orb
  3. prewhitening: take the most noticeable peak, fit a sinusoid, subtract, repeat until S/N < 4;
     done twice, with outliers dropped by MAD in between
  4. all modes fitted together; final S/N; harmonic test |n - round(n)| < 1 / (T f_orb)
  5. beats of the two main modes (90th and 91st harmonics)
  6. one TESS sector against Kepler: are 90 and 91 resolved

Data: raw SAP flux (the plain sum of the pixels around the star), cleaned with the same filters as
modules period and profile (modules/profile/filters.py, F1-F4), then core.data.detrend(). Not PDCSAP:
NASA's correction takes ~1.3% off the 90th and 91st harmonics (SAP 289.0 / 224.7 ppm, PDCSAP
285.4 / 221.3 ppm) and ~1.5% off the brightening (notebooks/B/pdc_vs_sap.py), and core.data.load_kepler()
drops ~20% of the points as outliers. With SAP + F1-F4: 64 922 points instead of 52 256, point noise
57 ppm instead of 71, spectrum noise 1.6 times lower, so many more weak modes pass S/N 7.
Kepler gives the analysis (4 years -> fine frequency resolution); TESS only figure 4.
Amplitudes are fractions in the code, ppm or % only for display.

Snapshot: the full analysis needs the light curves (cache/, never committed) and ~7 min of CPU. So it is
run once with `python -m modules.tides`, which saves the Result to modules/tides/snapshot.json (numbers,
checks, explain, figures; no light curves). analyze() with no arguments returns that saved Result, so the
app shows the tab at once on any machine or server, without data and without the computation.
analyze(lc, ephemeris) with arguments always computes from scratch.
"""
import hashlib
import io
import json
from dataclasses import asdict
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from scipy.optimize import curve_fit

from core import catalog, data, orbit, plotting, stats
from core.contract import Check, Result
from modules.profile import filters

FMIN, FMAX = 0.1, 5.0    # 1/d, spectrum range; the 90th harmonic is at 2.15 1/d
SN_STOP = 4.0            # prewhitening stops below this S/N (Breger et al. 1993)
SN_STRONG = 7.0          # the catalog counts modes with S/N > 7 (Welsh et al. 2011, abstract)
T_WELSH = 321.7          # d, data span of Welsh et al. 2011 (Q0-Q4, section 2.1); we have ~1470 d
NOISE_HALF = 1.0         # 1/d: noise = mean spectrum amplitude within +-1 1/d
N_MIN = 30               # below n = 30: brightening leftovers and slow instrumental drift
OUTLIER_CUT = 5.0        # points further than 5 MAD sigma from the model are dropped
MAX_MODES = 150          # safety limit on the loop. With SAP (lower noise) it IS reached: the loop
                         # stops at peaks of S/N ~5, not at 4. The loop takes the most noticeable peak first, so every
                         # mode above S/N ~5 is found: the S/N >= 7 and >= 15 counts do not depend on it.
I_FIXED = catalog.INCL   # deg; the brightening fit here is only for subtraction, B does the full one
OMEGA_FIXED = 0.0        # deg; enters via 3 sin^2(5.5 deg) ~ 0.03, i.e. < 3% of the peak
PERIOD_ERR = 0.0003      # d, error of the catalog period (Welsh et al. 2011, Table 2: 41.8050 +- 0.0003 d)
# Classification of the non-harmonic modes (step 4b)
NEAR_N = 0.3             # a non-harmonic this close (in n) to a much stronger harmonic is suspect...
AMP_RATIO = 5.0          # ... "much stronger" = more than 5 times its amplitude
KEPLER_YEAR = 372.5      # d, Kepler's own orbit around the Sun: a peak gets yearly side peaks at +-1/372.5 1/d
PAIR_SIGMA = 3.0         # a coupled pair: n_i + n_j equals the parent harmonic within 3 combined sigma


# ---------------------------------------------------------------- 0. data
def load_sap():
    """Raw SAP of Kepler and TESS, cleaned step by step with the filters of module profile:
    F1 no empty points, F2 no points with a bad NASA quality flag, F3 each quarter / sector divided by
    its quiet level, F4 no single-point outliers (never inside a brightening). Same as module period."""
    raw = data.load_raw_sap()
    period, t0 = catalog.EPHEMERIS["period"], catalog.EPHEMERIS["t0"]   # read after loading: t0 is set
    lc, _ = filters.drop_empty(raw)
    lc, _ = filters.drop_bad_quality(lc)
    lc = filters.normalise_segments(lc, period, t0)
    lc, _ = filters.drop_outliers(lc, period, t0)
    return lc


# ---------------------------------------------------------------- 1. brightening
def fit_brightening(time, flux, period, t0):
    """heartbeat_model with P, i, omega fixed; e, tp (periastron time), S (size), C (level) free."""
    def model(t, e, tp, S, C):
        return orbit.heartbeat_model(t, period, tp, e, I_FIXED, OMEGA_FIXED, S, C)

    e0 = catalog.ECC
    p0 = [e0, t0, catalog.HEARTBEAT_AMP * (1 - e0) ** 3, 1.0]   # peak S / (1 - e)^3 ~ 0.7%
    bounds = ([0.5, t0 - 1.0, 0.0, 0.9], [0.95, t0 + 1.0, 1.0, 1.1])
    (e, tp, S, C), _ = curve_fit(model, time, flux, p0=p0, bounds=bounds,
                                 x_scale=[0.01, 0.01, 1e-6, 1e-4])
    return e, tp, flux - model(time, e, tp, S, C)


def remove_brightening_same_orbit(time, flux, period, tp, e):
    """For TESS: same orbit (shape from the Kepler fit), only the size S and level C refitted.
    The model S * shape + C is linear in S and C: one least-squares solve."""
    shape = orbit.heartbeat_model(time, period, tp, e, I_FIXED, OMEGA_FIXED, 1.0, 0.0)
    A = np.column_stack([shape, np.ones_like(time)])
    (S, C), *_ = np.linalg.lstsq(A, flux, rcond=None)
    return flux - (S * shape + C)


# ---------------------------------------------------------------- 2. spectrum and noise
def amplitude_spectrum(time, y, fmin=FMIN, fmax=FMAX):
    """Lomb-Scargle power P = share of the variance; a sinusoid of amplitude A has variance A^2 / 2,
    so A = sqrt(2 P var(y))."""
    freq, power, _ = stats.lomb_scargle(time, y, fmin, fmax)
    return freq, np.sqrt(2 * power * np.var(y))


def noise_curve(freq, amp, half=NOISE_HALF):
    """Mean amplitude within +-half (1/d) of every frequency (running mean; shorter at the ends).
    Sum over a window = difference of two cumulative sums."""
    w = int(round(half / (freq[1] - freq[0])))
    csum = np.concatenate([[0.0], np.cumsum(amp)])
    i = np.arange(amp.size)
    lo, hi = np.clip(i - w, 0, amp.size), np.clip(i + w + 1, 0, amp.size)
    return (csum[hi] - csum[lo]) / (hi - lo)


# ---------------------------------------------------------------- 3. prewhitening
def sinusoids(time, t_mid, c, f, a, b):
    """c + sum_k a_k sin x_k + b_k cos x_k,  x_k = 2 pi f_k (t - t_mid). Time from the middle of the
    data, so that a small change of f does not swing the phase at the far end."""
    x = 2 * np.pi * np.outer(time - t_mid, f)
    return c + np.sin(x) @ a + np.cos(x) @ b


def fit_one(time, y, f_start, t_mid):
    """One sinusoid: a, b, c from a straight linear fit, then f, a, b, c refined together."""
    x = 2 * np.pi * f_start * (time - t_mid)
    (a, b, c), *_ = np.linalg.lstsq(np.column_stack([np.sin(x), np.cos(x), np.ones_like(x)]), y, rcond=None)
    (f, a, b, c), _ = curve_fit(lambda t, f, a, b, c: sinusoids(t, t_mid, c, [f], [a], [b]),
                                time, y, p0=[f_start, a, b, c])
    return f, a, b, c


def prewhiten(time, y, t_mid):
    """Find the most noticeable peak (amplitude / local noise), fit it, subtract it, repeat while
    S/N >= SN_STOP. Returns the frequencies found (in order) and what is left of y."""
    freq, amp = amplitude_spectrum(time, y)
    found = []
    for _ in range(MAX_MODES):
        i_peak = np.argmax(amp / noise_curve(freq, amp))
        f, a, b, c = fit_one(time, y, freq[i_peak], t_mid)
        y_new = y - sinusoids(time, t_mid, c, [f], [a], [b])
        freq, amp_new = amplitude_spectrum(time, y_new)
        noise = noise_curve(freq, amp_new)[np.argmin(np.abs(freq - f))]
        if np.hypot(a, b) / noise < SN_STOP:
            break
        found.append(f)
        y, amp = y_new, amp_new
    return np.array(found), y


# ---------------------------------------------------------------- 4. all modes together
def fit_all(time, y, freqs, t_mid):
    """All sinusoids at once (better frequencies, and an error for each). Exact derivatives
    (jacobian) make it fast: d/da = sin x, d/db = cos x, d/df = 2 pi (t - t_mid)(a cos x - b sin x)."""
    K = len(freqs)
    dt = time - t_mid

    def model(t, *p):
        return sinusoids(t, t_mid, p[0], np.array(p[1::3]), np.array(p[2::3]), np.array(p[3::3]))

    def jacobian(t, *p):
        f, a, b = np.array(p[1::3]), np.array(p[2::3]), np.array(p[3::3])
        x = 2 * np.pi * np.outer(dt, f)
        s, c = np.sin(x), np.cos(x)
        J = np.empty((t.size, 1 + 3 * K))
        J[:, 0] = 1.0
        J[:, 1::3] = 2 * np.pi * dt[:, None] * (a * c - b * s)
        J[:, 2::3] = s
        J[:, 3::3] = c
        return J

    # start: a, b from one linear fit at the prewhitening frequencies
    x = 2 * np.pi * np.outer(dt, freqs)
    coef, *_ = np.linalg.lstsq(np.column_stack([np.ones_like(time), np.sin(x), np.cos(x)]), y, rcond=None)
    p0 = np.empty(1 + 3 * K)
    p0[0], p0[1::3], p0[2::3], p0[3::3] = coef[0], freqs, coef[1:K + 1], coef[K + 1:]
    popt, pcov = curve_fit(model, time, y, p0=p0, jac=jacobian)
    perr = np.sqrt(np.diag(pcov))
    modes = pd.DataFrame({"f": popt[1::3], "f_err": perr[1::3], "a": popt[2::3], "b": popt[3::3]})
    modes["amp"] = np.hypot(modes.a, modes.b)
    return modes, y - model(time, *popt)


def find_modes(time, y, period):
    """Steps 3-4. Returns the mode table, the data used (outliers dropped), what is left, t_mid."""
    t_mid = time.mean()
    # pass 1, then drop outliers against brightening model + modes (a few periastron passages are off
    # by 1000-2000 ppm: light of the saturated star leaking out of the aperture), then pass 2
    _, left = prewhiten(time, y, t_mid)
    keep = np.abs(left) < OUTLIER_CUT * stats.mad_sigma(left)
    time, y = time[keep], y[keep]
    freqs, _ = prewhiten(time, y, t_mid)

    # a peak closer than 1.5 / T to an earlier, stronger one is its leftover, not a new mode
    T = time.max() - time.min()
    keep_f = [k for k in range(len(freqs)) if not np.any(np.abs(freqs[:k] - freqs[k]) < 1.5 / T)]
    modes, left = fit_all(time, y, freqs[keep_f], t_mid)
    # against this better model a few more points stand out: same rule, then fit again
    keep = np.abs(left) < OUTLIER_CUT * stats.mad_sigma(left)
    time, y = time[keep], y[keep]
    modes, left = fit_all(time, y, modes.f.values, t_mid)

    # final S/N: against the spectrum of what is left after removing ALL modes
    freq_l, amp_l = amplitude_spectrum(time, left)
    modes["noise"] = np.interp(modes.f, freq_l, noise_curve(freq_l, amp_l))
    modes["sn"] = modes.amp / modes.noise
    modes = modes[modes.sn >= SN_STOP]

    f_orb = 1 / period
    modes["n"] = modes.f / f_orb
    modes["n_off"] = modes.n - modes.n.round()
    modes["harmonic"] = np.abs(modes.n_off) < 1 / (T * f_orb)    # closer to an integer than resolvable

    # Frequency error of each mode (Montgomery & O'Donoghue 1999):
    #   sigma_f = sqrt(6) * sigma_res / (pi * sqrt(N) * A * T)
    # sigma_res = noise of one point after removing all modes, N = number of points, A = amplitude,
    # T = data span. Stronger mode, more points, longer data -> sharper frequency.
    sigma_res = stats.mad_sigma(left)
    modes["sigma_f"] = np.sqrt(6) * sigma_res / (np.pi * np.sqrt(time.size) * modes.amp * T)
    modes["sigma_n"] = modes.sigma_f / f_orb                     # the same error in harmonics
    modes = modes.sort_values("amp", ascending=False).reset_index(drop=True)
    return modes, time, y, t_mid


# ---------------------------------------------------------------- 4b. what are the non-harmonic modes?
def found_in_halves(time, y, t_mid, modes, idx):
    """Is each mode in idx found again, on its own, in the first and in the second half of the data?

    In each half: all modes fitted at their known frequencies (amplitudes only: a linear fit), removed,
    then one mode at a time is put back and we look for the highest peak within +-3/T_half of it.
    Found = that peak is within 1/T_half (the resolution of half the data) and has S/N >= 4.
    A real oscillation is in both halves; a side peak of the window or a fitting leftover often is not.
    Returns {mode: [found in half 1, found in half 2]}."""
    t_cut = time.min() + (time.max() - time.min()) / 2
    found = {i: [] for i in idx}
    for half in (time < t_cut, time >= t_cut):
        t, yy = time[half], y[half]
        T_half = t.max() - t.min()
        # all modes at once, frequencies fixed: y = c + sum a_k sin x_k + b_k cos x_k is linear in a, b, c
        x = 2 * np.pi * np.outer(t - t_mid, modes.f.values)
        A = np.column_stack([np.ones_like(t), np.sin(x), np.cos(x)])
        coef, *_ = np.linalg.lstsq(A, yy, rcond=None)
        left = yy - A @ coef
        freq, amp = amplitude_spectrum(t, left)
        noise = noise_curve(freq, amp)                     # noise of this half, as for the final S/N
        K = len(modes)
        for i in idx:
            own = coef[1 + i] * np.sin(x[:, i]) + coef[1 + K + i] * np.cos(x[:, i])   # mode i put back
            f = modes.f[i]
            fl, al = amplitude_spectrum(t, left + own, f - 3 / T_half, f + 3 / T_half)
            p = np.argmax(al)
            found[i].append(bool(abs(fl[p] - f) < 1 / T_half and al[p] / np.interp(fl[p], freq, noise) >= SN_STOP))
    return found


def classify(modes, time, y, t_mid, period):
    """Adds columns "type" and "note" to the mode table. Types:
      harmonic          |n - round(n)| < 1 / (T f_orb), the test of step 4 (not changed here)
      possible artifact a non-harmonic within NEAR_N of a harmonic more than AMP_RATIO times stronger,
                        AND either missing in one half of the data or at a yearly alias of that harmonic
      coupled pair      two non-harmonics whose n add up to a harmonic mode we found (n_i + n_j = n_parent
                        within PAIR_SIGMA combined sigma), and that parent is stronger than both of them (it feeds
                        them; a parent of ~1 ppm next to daughters of 15 ppm is a chance coincidence of numbers):
                        three-mode coupling, the tidal parent mode feeds two
                        daughters (Burkart et al. 2012, arXiv:1108.3822; O'Leary & Burkart 2014, arXiv:1308.0016)
      free mode         the other non-harmonics
    The sum is compared with the MEASURED parent (e.g. 91.0013), not with the integer 91: the daughters are
    fed by the parent mode, and the integer is off by the error of the catalog period."""
    f_orb = 1 / period
    dn = 1 / ((time.max() - time.min()) * f_orb)            # resolution in harmonics
    dn_year = period / KEPLER_YEAR                           # yearly alias in harmonics, ~0.11
    types = np.where(modes.harmonic, "harmonic", "").astype(object)
    notes = np.array([""] * len(modes), dtype=object)
    non = list(np.flatnonzero(~modes.harmonic.values))
    halves = found_in_halves(time, y, t_mid, modes, non)

    # b) possible artifacts: near a much stronger harmonic AND (unstable in time OR a yearly alias of it)
    for i in non:
        near = modes[modes.harmonic & (np.abs(modes.n - modes.n[i]) < NEAR_N)
                     & (modes.amp > AMP_RATIO * modes.amp[i])]
        if near.empty:
            continue
        j = near.amp.idxmax()
        gap = abs(modes.n[i] - modes.n[j])
        alias = any(abs(gap - m * dn_year) < dn for m in (1, 2))
        stable = all(halves[i])
        where = f"{gap:.3f} from the {ordinal(modes.n[j])} (×{modes.amp[j] / modes.amp[i]:.0f} stronger)"
        if alias or not stable:
            types[i] = "possible artifact"
            reasons = (["yearly alias"] if alias else []) + ([] if stable else ["missing in one half of the data"])
            notes[i] = f"{where}: " + ", ".join(reasons)
        else:
            notes[i] = f"{where}, but found in both halves and not a yearly alias"

    # a) coupled pairs among the remaining non-harmonics: every candidate pair, best (smallest z) first
    rest = [i for i in non if types[i] == ""]
    parents = modes[modes.harmonic]
    candidates = []
    for a in range(len(rest)):
        for b in range(a + 1, len(rest)):
            i, j = rest[a], rest[b]
            s = modes.n[i] + modes.n[j]
            # the parent: a harmonic found at that sum, stronger than both daughters
            p = parents[(parents.n.round() == round(s)) & (parents.amp > max(modes.amp[i], modes.amp[j]))]
            if p.empty:
                continue
            k = p.amp.idxmax()
            z = abs(s - modes.n[k]) / np.sqrt(modes.sigma_n[i] ** 2 + modes.sigma_n[j] ** 2 + modes.sigma_n[k] ** 2)
            if z < PAIR_SIGMA:
                candidates.append((z, i, j, k))
    for z, i, j, k in sorted(candidates):
        if types[i] == "" and types[j] == "":                # each mode in one pair only
            for me, other in ((i, j), (j, i)):
                types[me] = "coupled pair"
                notes[me] = (f"+ {modes.n[other]:.3f} = {modes.n[me] + modes.n[other]:.4f} ≈ {ordinal(modes.n[k])} "
                             f"harmonic ({modes.n[k]:.4f}), {z:.1f} sigma")

    # c) the rest
    for i in non:
        if types[i] == "":
            types[i] = "free mode"
    modes = modes.copy()
    modes["type"], modes["note"] = types, notes
    return modes


# ---------------------------------------------------------------- figures
def _add_line(fig, x, y, name, color, width=2):
    """A line on top of a core.plotting figure.
    TODO(Dmytro): core.plotting has no helper for this yet (requested); swap when it exists."""
    fig.add_trace(go.Scatter(x=x, y=y, mode="lines", name=name, line=dict(width=width, color=color)))


def _no_webgl(fig):
    """core.plotting draws points with Scattergl (WebGL): in a browser without graphics acceleration the
    plot is empty. Same traces as plain Scatter (as module period does). TODO(Dmytro): in core.plotting."""
    traces = []
    for tr in fig.data:
        d = tr.to_plotly_json()
        if d.pop("type") == "scattergl":
            tr = go.Scatter(**d)
        traces.append(tr)
    fig.data = []
    fig.add_traces(traces)


def figure_spectrum(time, y, f_orb):
    # only the part that is shown (harmonics 25-100): a third of the points, a lighter page
    freq, amp = amplitude_spectrum(time, y, (N_MIN - 5) * f_orb, 100 * f_orb)
    fig = plotting.periodogram(freq, amp * 1e6, harmonics=[90, 91], f_orb=f_orb, in_harmonics=True,
                               title="Oscillations after removing the brightening (Kepler)")
    fig.update_yaxes(title="Amplitude (ppm)")
    fig.update_xaxes(range=[N_MIN - 5, 100])
    return fig


def _pm(value, err):
    """'91.001270 ± 0.000009': the value rounded to the first significant digit of its error."""
    decimals = max(0, -int(np.floor(np.log10(err))))
    return f"{value:.{decimals}f} ± {err:.{decimals}f}"


def mode_table(modes):
    """Figure 2: the modes above n = N_MIN. Frequencies as text with a fixed :.5f (2.17680, not 2.1768)."""
    clean = modes[modes.n >= N_MIN]
    return pd.DataFrame({
        "f (1/d)": [f"{f:.5f}" for f in clean.f],
        "sigma_f (1/d)": [f"{s:.1e}" for s in clean.sigma_f],
        "n = f / f_orb": [f"{n:.4f}" for n in clean.n],
        "sigma_n": [f"{s:.1e}" for s in clean.sigma_n],
        "n − nearest integer": [f"{o:+.4f}" for o in clean.n_off],
        "period (h)": (24 / clean.f).round(2),
        "amplitude (ppm)": (clean.amp * 1e6).round(1),
        "S/N": clean.sn.round(1),
        "type": clean.type,
        "partner / note": clean.note,
    }).reset_index(drop=True).rename(index=lambda k: k + 1)


def main_pair_table(m1, m2, period):
    """f1 and f2 with their errors, and how far each n is from an integer in units of its error.
    Two columns: with the frequency error only (Montgomery & O'Donoghue), and adding the error of the
    catalog period (n = f P, so sigma_n from P = n sigma_P / P, ~0.0007 at n = 90: it dominates)."""
    rows = []
    for name, m in (("f1", m1), ("f2", m2)):
        off = m.n - round(m.n)
        sigma_with_p = np.hypot(m.sigma_n, m.n * PERIOD_ERR / period)
        rows.append({"mode": f"{name}, {ordinal(m.n)} harmonic", "f (1/d)": f"{m.f:.5f}",
                     "n = f / f_orb": _pm(m.n, m.sigma_n), "n − round(n)": f"{off:+.5f}",
                     "off by (sigma_n, frequency only)": round(abs(off) / m.sigma_n, 1),
                     f"off by (sigma, with period ±{PERIOD_ERR} d)": round(abs(off) / sigma_with_p, 1)})
    return pd.DataFrame(rows)


def _three_orbits(time, tp, period):
    """The stretch of 3 orbits with the most data, starting a quarter orbit before a periastron."""
    k0 = np.ceil((time.min() - tp) / period)
    starts = tp + (k0 + np.arange(max(int((time.max() - time.min()) / period) - 3, 1))) * period
    counts = [np.sum((time >= s) & (time < s + 3 * period)) for s in starts]
    t_a = starts[int(np.argmax(counts))] - 0.25 * period
    return t_a, t_a + 3 * period


def figure_beats(time, y_two, m1, m2, t_mid, period, tp, loud_times):
    """Three orbits: data with all other modes removed, the two-mode model, its envelope."""
    t_a, t_b = _three_orbits(time, tp, period)
    sel = (time >= t_a) & (time < t_b)

    grid = np.linspace(t_a, t_b, 8000)            # ~30 points per 11-h oscillation: smooth enough
    two = sinusoids(grid, t_mid, 0.0, [m1.f, m2.f], [m1.a, m2.a], [m1.b, m2.b])
    # the envelope changes slowly (once per ~42 d): 600 points are plenty
    grid_env = np.linspace(t_a, t_b, 600)
    dphi = 2 * np.pi * (m2.f - m1.f) * (grid_env - t_mid) + np.arctan2(m2.b, m2.a) - np.arctan2(m1.b, m1.a)
    env = np.sqrt(m1.amp ** 2 + m2.amp ** 2 + 2 * m1.amp * m2.amp * np.cos(dphi))

    fig = plotting.lightcurve(pd.DataFrame({"time_bjd": time[sel], "flux": y_two[sel] * 1e6,
                                            "mission": "Kepler"}),
                              title="Beats of the 90th and 91st harmonics repeat once per orbit")
    _no_webgl(fig)
    x = grid - plotting.BKJD0
    _add_line(fig, x, two * 1e6, "90th + 91st harmonic", plotting.COLORS["model"], width=1)
    x_env = grid_env - plotting.BKJD0
    _add_line(fig, x_env, env * 1e6, "envelope (beats)", plotting.COLORS["flare"])
    _add_line(fig, x_env, -env * 1e6, "envelope (beats)", plotting.COLORS["flare"])
    fig.data[-1].showlegend = False
    for k in range(int(np.ceil((t_a - tp) / period)), int((t_b - tp) / period) + 1):
        fig.add_vline(x=tp + k * period - plotting.BKJD0, line=dict(dash="dot", width=1.5, color="#888888"),
                      annotation_text="periastron (brightening)", annotation_position="top left")
    # "loudest" as markers ON the envelope (a text label there collided with the periastron labels)
    loud = loud_times[(loud_times >= t_a) & (loud_times < t_b)]
    fig.add_trace(go.Scatter(x=loud - plotting.BKJD0, y=np.full(loud.size, (m1.amp + m2.amp) * 1e6),
                             mode="markers", name="loudest: the two waves in step",
                             marker=dict(symbol="triangle-down", size=12, color=plotting.COLORS["flare"])))
    fig.update_yaxes(title="Flux minus brightening and other modes (ppm)")
    fig.update_xaxes(range=[t_a - plotting.BKJD0, t_b - plotting.BKJD0])
    return fig


def figure_zoom(time, y_two, m1, m2, t_mid, period, tp, loud_times, width=2.5):
    """A zoom of `width` days around the loudest moment (with the most data) of the beat figure:
    single 11-hour waves are visible, with the 90 + 91 model over the points."""
    t_a, t_b = _three_orbits(time, tp, period)
    loud = loud_times[(loud_times >= t_a) & (loud_times < t_b)]
    centres = loud if loud.size else np.array([(t_a + t_b) / 2])
    counts = [np.sum(np.abs(time - c) < width / 2) for c in centres]
    c = centres[int(np.argmax(counts))]
    sel = np.abs(time - c) < width / 2
    fig = plotting.lightcurve(pd.DataFrame({"time_bjd": time[sel], "flux": y_two[sel] * 1e6, "mission": "Kepler"}),
                              title=f"Zoom: {width:g} days at the loudest beat, single waves of "
                                    f"{24 / m1.f:.1f} and {24 / m2.f:.1f} h")
    _no_webgl(fig)
    grid = np.linspace(c - width / 2, c + width / 2, 600)          # ~100 points per wave
    two = sinusoids(grid, t_mid, 0.0, [m1.f, m2.f], [m1.a, m2.a], [m1.b, m2.b])
    _add_line(fig, grid - plotting.BKJD0, two * 1e6, "90th + 91st harmonic (model)", plotting.COLORS["model"])
    fig.update_yaxes(title="Flux minus brightening and other modes (ppm)")
    return fig


def figure_tess(kepler_t, kepler_y, tess_sets, period):
    """Kepler and TESS around harmonics 90/91, on one axis. tess_sets = [(label, time, flux), ...].
    Each spectrum has its own grid step 1/(10 T) (core.stats.lomb_scargle, oversample=10), so the short
    TESS spectra are as smooth as Kepler's. The resolution dn = P / T (in harmonics) is written on the plot."""
    f_orb = 1 / period
    fmin, fmax = 86 * f_orb, 95 * f_orb
    fk, ak = amplitude_spectrum(kepler_t, kepler_y, fmin, fmax)
    T_k = kepler_t.max() - kepler_t.min()
    fig = plotting.periodogram(fk, ak * 1e6, harmonics=[90, 91], f_orb=f_orb, in_harmonics=True,
                               title="Kepler (4 years) resolves the 90th and 91st; one TESS sector does not")
    fig.data[0].name = f"Kepler, {T_k / 365.25:.0f} years"
    lines = [f"resolution Δn = P/T: Kepler {period / T_k:.2f}"]
    colours = [plotting.COLORS["TESS"], plotting.COLORS["flare"]]
    for (label, t, y), colour in zip(tess_sets, colours):
        ft, at = amplitude_spectrum(t, y, fmin, fmax)
        T = t.max() - t.min()
        _add_line(fig, ft / f_orb, at * 1e6, f"{label} (~{T:.0f} d)", colour)
        lines.append(f"{label} {period / T:.1f}")
    # the resolution, written on the plot: two peaks closer than dn merge into one
    fig.add_annotation(xref="paper", yref="paper", x=0.01, y=0.98, xanchor="left", yanchor="top",
                       showarrow=False, align="left", text="<br>".join(lines), bgcolor="rgba(255,255,255,0.8)")
    fig.update_layout(showlegend=True)
    fig.update_yaxes(title="Amplitude (ppm)")
    return fig


# ---------------------------------------------------------------- the module
def _count(k):
    """'1 is' / '13 are': the verb agrees with the number (explain is read aloud)."""
    return f"{k} {'is' if k == 1 else 'are'}"


def ordinal(x):
    """90 -> '90th', 91 -> '91st' (for the explain text)."""
    n = int(round(x))
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


# ---------------------------------------------------------------- snapshot of the result
SNAPSHOT = Path(__file__).with_name("snapshot.json")


def code_version():
    """Short fingerprint of this file: the snapshot remembers which code made it (a test compares)."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12]


def _light(fig):
    """A copy of the figure with its long number arrays as float32: half the size, the same picture
    (7 significant digits: n = 90.0001 and times to ~10 s stay exact on screen)."""
    fig = go.Figure(fig)
    for tr in fig.data:
        for axis in ("x", "y"):
            values = getattr(tr, axis, None)
            if values is not None and len(values) > 100:
                setattr(tr, axis, np.asarray(values, dtype=np.float32))
    return fig


def save_snapshot(res, path=SNAPSHOT):
    """Result -> JSON: numbers and checks as they are, figures as plotly JSON, tables as pandas JSON."""
    figures = [{"table": f.to_json(orient="split")} if isinstance(f, pd.DataFrame)
               else {"plotly": _light(f).to_json()} for f in res.figures]
    out = {"made": date.today().isoformat(), "code": code_version(),
           "numbers": {k: [v, u] for k, (v, u) in res.numbers.items()},
           "checks": [asdict(c) for c in res.checks], "explain": res.explain, "figures": figures}
    Path(path).write_text(json.dumps(out, ensure_ascii=False))


def load_snapshot(path=SNAPSHOT):
    """JSON -> Result, the same object analyze() computes."""
    d = json.loads(Path(path).read_text())
    # dtype=False: keep text columns as text ("2.17680" must not become the number 2.1768)
    figures = [pd.read_json(io.StringIO(f["table"]), orient="split", dtype=False) if "table" in f
               else pio.from_json(f["plotly"])
               for f in d["figures"]]
    return Result(module="tides", figures=figures, numbers={k: (v, u) for k, (v, u) in d["numbers"].items()},
                  checks=[Check(**c) for c in d["checks"]], explain=d["explain"])


def analyze(lc=None, ephemeris=None) -> Result:
    """No arguments -> the saved snapshot (no data, no computation); see the module docstring.
    With lc or ephemeris -> the full analysis, compute()."""
    if lc is None and ephemeris is None and SNAPSHOT.exists():
        return load_snapshot()
    return compute(lc, ephemeris)


def compute(lc=None, ephemeris=None) -> Result:
    """The full analysis. lc=None -> load_sap() (raw SAP, our filters); ephemeris=None -> catalog.EPHEMERIS."""
    if lc is None:
        lc = load_sap()
    if ephemeris is None:
        ephemeris = catalog.EPHEMERIS
    period, t0 = ephemeris["period"], ephemeris["t0"]
    f_orb = 1 / period

    # 1. Kepler without the brightening (NOT lc.flatten(): its 2-day window would eat the brightening)
    has_kepler = bool((lc.mission == "Kepler").any())
    kepler = lc[lc.mission == "Kepler"] if has_kepler else lc
    kepler = data.detrend(kepler, period, t0)
    time, flux = kepler.time_bjd.values, kepler.flux.values
    e_fit, tp, resid = fit_brightening(time, flux, period, t0)

    # 2-4. modes, their frequency errors, and what the non-harmonic ones are
    modes, time, resid, t_mid = find_modes(time, resid, period)
    modes = classify(modes, time, resid, t_mid, period)
    T = time.max() - time.min()
    clean = modes[modes.n >= N_MIN]
    strong = clean[clean.sn >= SN_STRONG]
    # To compare with the catalog: noise in the spectrum falls as 1 / sqrt(data span), so a mode Welsh et
    # al. saw at S/N = 7 in 322 d has S/N = 7 * sqrt(T / 322 d) ~ 15 in our ~1470 d.
    sn_welsh = SN_STRONG * np.sqrt(T / T_WELSH)
    as_welsh = clean[clean.sn >= sn_welsh]

    # 5. beats of the two strongest modes. Only among n >= N_MIN: below that a leftover of the
    # brightening or a slow drift can be stronger than the real pulsations.
    if len(clean) < 2:
        raise RuntimeError(f"fewer than two oscillations found above n = {N_MIN}")
    i1, i2 = clean.index[:2]                        # modes is sorted by amplitude
    m1, m2 = sorted([modes.loc[i1], modes.loc[i2]], key=lambda m: m.f)      # f1 < f2
    # expected: two exact neighbouring harmonics (90 and 91); say so in explain if not
    pair_ok = bool(m1.harmonic and m2.harmonic and round(m2.n) - round(m1.n) == 1)
    df_beat = m2.f - m1.f
    beat_period = 1 / df_beat
    beat_amplitude = 2 * (m1.amp + m2.amp)          # crest to trough when the two are in step
    others = modes.drop(index=[i1, i2])
    y_two = resid - sinusoids(time, t_mid, 0.0, others.f.values, others.a.values, others.b.values)
    # loudest when the two phases agree: dphi = 0 (mod 2 pi)
    t_loud = t_mid - (np.arctan2(m2.b, m2.a) - np.arctan2(m1.b, m1.a)) / (2 * np.pi * df_beat)
    loud_times = t_loud + np.arange(-100, 101) / df_beat
    loud_times = loud_times[(loud_times > time.min()) & (loud_times < time.max())]

    figures = [figure_spectrum(time, resid, f_orb), mode_table(modes), main_pair_table(m1, m2, period),
               figure_beats(time, y_two, m1, m2, t_mid, period, tp, loud_times),
               figure_zoom(time, y_two, m1, m2, t_mid, period, tp, loud_times)]

    # 6. TESS: the sector with the most points and, if there, it together with the next one (~54 d)
    tess = lc[lc.mission == "TESS"]
    tess_note = ""
    if len(tess):
        tess = data.detrend(tess, period, t0)
        sector = int(tess.segment.value_counts().idxmax())
        tess_sets = []
        for sectors, label in (([sector], f"TESS sector {sector}"),
                               ([sector, sector + 1], f"TESS sectors {sector}+{sector + 1}")):
            part = tess[tess.segment.isin(sectors)]
            if part.segment.nunique() == len(sectors):       # the next sector may not exist
                t_s = part.time_bjd.values
                tess_sets.append((label, t_s, remove_brightening_same_orbit(t_s, part.flux.values,
                                                                            period, tp, e_fit)))
        figures.append(figure_tess(time, resid, tess_sets, period))
        T_one = tess_sets[0][1].max() - tess_sets[0][1].min()
        tess_note = (f" One TESS sector lasts only {T_one:.0f} days, less than one orbit, so it cannot "
                     f"separate the two: that needed Kepler's {T / 365.25:.0f} years.")

    numbers = {
        "f1": (float(m1.f), "1/d"),
        "f2": (float(m2.f), "1/d"),
        "f1_harmonic": (float(m1.n), "× f_orb"),
        "f2_harmonic": (float(m2.n), "× f_orb"),
        "beat_period": (float(beat_period), "d"),
        "beat_amplitude": (float(beat_amplitude), "fraction"),
        "n_modes": (int(len(strong)), "modes"),        # S/N >= 7 and n >= 30: said in explain and checks
        "n_harmonic": (int(strong.harmonic.sum()), "modes"),
    }

    src = catalog.SOURCE
    checks = [
        Check("f1, the 90th harmonic", float(m1.f), catalog.F1, "1/d", src, 0.001 / catalog.F1),
        Check("f2, the 91st harmonic", float(m2.f), catalog.F2, "1/d", src, 0.001 / catalog.F2),
        Check("beat amplitude", float(beat_amplitude), catalog.BEAT_AMP, "fraction", src, 0.3),
        Check(f"modes Welsh et al. could see: S/N > {SN_STRONG:g} in {T_WELSH:.0f} d = S/N > {sn_welsh:.0f} "
              f"in our {T:.0f} d", float(len(as_welsh)), 30.0, "", src, 10 / 30),
        Check("beat period = orbital period", float(beat_period), float(period), "d",
              "orbital period of the ephemeris", 0.01),
    ]

    # explain: 5 short sentences (CLAUDE.md: 3-5), every number from a variable, with its unit
    kinds = strong[~strong.harmonic].type.value_counts()
    beat_diff = beat_period / period - 1                 # signed: < 0 means shorter than the orbit
    explain = (
        f"Between brightenings the tide of each close pass makes the stars ring like struck bells: we found "
        f"{len(strong)} oscillations (at least {SN_STRONG:g} times the noise), {int(strong.harmonic.sum())} of "
        f"them at exact whole multiples of the orbital frequency. "
        f"The two strongest are the {ordinal(m1.n)} and {ordinal(m2.n)} multiples, with periods of "
        f"{24 / m1.f:.1f} and {24 / m2.f:.1f} hours: {m1.f:.5f} and {m2.f:.5f} cycles per day (catalog "
        f"{catalog.F1:.5f} and {catalog.F2:.5f}), {m1.amp * 1e6:.0f} and {m2.amp * 1e6:.0f} ppm (parts per "
        f"million of the brightness). "
        f"Together they beat (drift in and out of step) once every {beat_period:.2f} days, "
        f"{abs(beat_diff):.2%} {'shorter' if beat_diff < 0 else 'longer'} than the {period:.3f}-day orbit, "
        f"with a full swing of {beat_amplitude:.2%} of the brightness (catalog about {catalog.BEAT_AMP:.1%})."
        + (f" Of the {int((~strong.harmonic).sum())} others, {_count(kinds.get('coupled pair', 0))} part of a "
           f"pair whose frequencies add up to a tidal harmonic (one tidal mode feeding two), "
           f"{_count(kinds.get('possible artifact', 0))} probably a side effect of a strong neighbour and "
           f"{_count(kinds.get('free mode', 0))} not explained by the tide." if len(kinds) else "")
        + tess_note
    )
    if not pair_ok:
        explain += (f" Warning: the two strongest oscillations are not two neighbouring exact harmonics "
                    f"(n = {m1.n:.3f} and {m2.n:.3f}); check the period and the data.")
    if not has_kepler:
        explain += (" Warning: no Kepler data, only TESS: its sectors are too short to separate "
                    "the 90th and 91st harmonics.")
    return Result(module="tides", figures=figures, numbers=numbers, checks=checks, explain=explain)
