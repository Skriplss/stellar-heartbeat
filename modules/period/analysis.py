"""Module period — owner A. Period and amplitude of the KOI-54 brightenings.

Period, method 1: the comb of harmonics in the periodogram (rough, independent of the catalog).
Period, method 2: times of the maxima and a straight line t_n = t0 + n * P (the main result).
Amplitude: maximum minus the quiet level around it, for every brightening.
"""
import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from core import catalog, data, plotting, stats
from core.contract import Check, Result
from modules.profile import filters

HALF = 0.4            # d, half-width of the parabola window; gives the smallest O - C scatter (notebooks/A/step3)
SEARCH = 1.0          # d, a brightening must peak this close to its expected time
QUIET = (0.2, 0.4)    # |phase| range of the quiet level
MIN_COVERAGE = 0.8    # share of the parabola window that must contain data


def load_sap():
    """Raw SAP flux (the plain sum of the pixels around the star) of Kepler and TESS, cleaned with the filters
    of module profile: no empty points, no bad NASA quality flags, each quarter / sector divided by its quiet
    level, no single-point outliers. Not PDCSAP: NASA's correction distorts the brightenings, most of all in TESS.
    """
    raw = data.load_raw_sap()
    period, t0 = catalog.EPHEMERIS["period"], catalog.EPHEMERIS["t0"]
    lc, _ = filters.drop_empty(raw)
    lc, _ = filters.drop_bad_quality(lc)
    lc = filters.normalise_segments(lc, period, t0)
    lc, _ = filters.drop_outliers(lc, period, t0)
    return lc


def comb_period(freq, power, n_harm=20):
    """Period from the spacing of the comb.

    For every trial f: score(f) = power(f) + power(2f) + ... + power(n_harm * f).
    The score is highest when all multiples of f land on peaks, i.e. when f = f_orb.
    """
    trial = np.arange(1 / 100, 1 / 20, 1e-6)      # periods from 20 to 100 d
    score = sum(np.interp(n * trial, freq, power) for n in range(1, n_harm + 1))
    return 1 / trial[np.argmax(score)]


def fit_maximum(t, f, guess):
    """Parabola f = a x^2 + b x + c, x = t - tm, through the points within HALF of the maximum tm.

    The window is moved onto the new maximum until it stops moving, so the answer does not depend
    on which noisy point was the highest. Returns (time, time error, height), or None if there is
    a gap or no maximum. Error of the vertex -b / 2a when b ~ 0: sigma_b / (2 |a|).
    """
    tm = guess
    step = np.median(np.diff(t[np.abs(t - guess) <= SEARCH]))
    for _ in range(20):
        win = np.abs(t - tm) <= HALF
        if win.sum() * step < MIN_COVERAGE * 2 * HALF:
            return None
        (a, b, c), cov = np.polyfit(t[win] - tm, f[win], 2, cov=True)
        shift = -b / (2 * a)
        if a >= 0 or abs(shift) > HALF:
            return None
        tm += shift
        if abs(shift) < 1e-5:                     # about 1 s
            break
    return tm, np.sqrt(cov[1, 1]) / (2 * abs(a)), c - b**2 / (4 * a)


def find_brightenings(lc, period, t0):
    """One row per brightening: cycle n, mission, time, time_err, height, quiet, amplitude, used."""
    rows = []
    for mission, part in lc.groupby("mission", sort=False):
        t, f = part.time_bjd.values, part.flux.values
        phase = np.abs(stats.fold(t, period, t0))

        # Candidates: 3 points in a row above 3 sigma. Crests of the tidal oscillations pass too,
        # so keep the highest candidate of each cycle, and only near the expected time.
        best = {}
        for start, end in stats.find_runs(stats.zscore(f), k=3, n=3):
            i = start + np.argmax(f[start:end + 1])
            n = int(np.round((t[i] - t0) / period))
            if abs(t[i] - t0 - n * period) < SEARCH and (n not in best or f[i] > f[best[n]]):
                best[n] = i

        for n, i in sorted(best.items()):
            quiet = (np.abs(t - t0 - n * period) < period / 2) & (phase >= QUIET[0]) & (phase <= QUIET[1])
            fit = fit_maximum(t, f, t[i])
            row = dict(n=n, mission=mission, time=t[i], time_err=np.nan, height=f[i],
                       quiet=np.nan, amplitude=np.nan, used=False)
            if fit is not None and quiet.any():
                level = np.median(f[quiet])
                row.update(time=fit[0], time_err=fit[1], height=fit[2],
                           quiet=level, amplitude=fit[2] - level, used=True)
            rows.append(row)
    return pd.DataFrame(rows)


def fit_line(n, time, sigma):
    """Weighted straight line time = t0 + n * P. Returns P, its error, t0.

    sigma — scatter of the times (d), one value per point; weight of a point = 1 / sigma.
    """
    (period, t0), cov = np.polyfit(n, time, 1, w=1 / sigma, cov="unscaled")
    return period, np.sqrt(cov[0, 0]), t0


def measure_period(ev):
    """Kepler-only line, then Kepler + TESS if the cycle count across the gap is certain."""
    k, s = ev[ev.mission == "Kepler"], ev[ev.mission == "TESS"]
    # The scatter around the line is the honest error: it includes the tidal oscillations,
    # which the formal parabola error does not know about.
    p, _, t0 = fit_line(k.n, k.time, np.ones(len(k)))
    sigma_k = np.sqrt(np.sum((k.time - t0 - k.n * p) ** 2) / (len(k) - 2))
    p, p_err, t0 = fit_line(k.n, k.time, np.full(len(k), sigma_k))
    out = dict(period=p, period_err=p_err, t0=t0, period_kepler=p, period_err_kepler=p_err,
               sigma_kepler=sigma_k, sigma_tess=math.nan, count_error=math.nan)
    if len(s):
        # Error of the predicted time at the last TESS brightening, against half a period.
        out["count_error"] = p_err * (s.n.max() - k.n.mean())
        if out["count_error"] < 0.01 * p / 2:
            sigma_s = np.sqrt(np.mean((s.time - t0 - s.n * p) ** 2))
            sigma = np.where(ev.mission == "Kepler", sigma_k, sigma_s)
            out["period"], out["period_err"], out["t0"] = fit_line(ev.n, ev.time, sigma)
            out["sigma_tess"] = sigma_s
    return out


# --- figures ---------------------------------------------------------------

def without_webgl(fig, max_points=8000):
    """Swap Scattergl for plain Scatter: in a browser without WebGL a Scattergl plot is empty.

    Plain Scatter is slow with 100 000 points, so only every k-th point is drawn, plus every point beyond
    3 sigma: brightenings stay complete. This is for the screen only, the numbers use all the data.
    """
    out = go.Figure(layout=fig.layout)
    for trace in fig.data:
        if trace.type == "scattergl":
            x, y = np.asarray(trace.x), np.asarray(trace.y)
            k = int(np.ceil(len(x) / max_points))
            keep = (np.arange(len(x)) % k == 0) | (np.abs(stats.zscore(y)) > 3)
            style = {key: v for key, v in trace.to_plotly_json().items() if key not in ("type", "x", "y")}
            trace = go.Scatter(x=x[keep], y=y[keep], **style)
        out.add_trace(trace)
    return out


def fig_lightcurve(lc, ev):
    fig = plotting.lightcurve(lc, title="Light curve with the brightenings we found")
    for used, name, symbol, color in ((True, "brightening", "triangle-down", plotting.COLORS["flare"]),
                                      (False, "dropped (gap at the maximum)", "x", plotting.TEXT)):
        e = ev[ev.used == used]
        if len(e):
            fig.add_trace(go.Scatter(x=e.time - plotting.BKJD0, y=e.height + 0.0006, mode="markers", name=name,
                                     marker=dict(symbol=symbol, size=10, color=color), text=e.n,
                                     hovertemplate="n = %{text}, %{x:.3f}"))
    return fig


def fig_comb(freq, power, period):
    f_orb = 1 / period
    low = freq <= 20.5 * f_orb
    return plotting.periodogram(freq[low], power[low], harmonics=range(1, 21), f_orb=f_orb, in_harmonics=True,
                                title=f"Periodogram, Kepler: the peaks sit on whole multiples of 1 / {period:.2f} d")


def fig_periodogram(freq, power, period):
    fig = plotting.periodogram(freq, power, harmonics=(90, 91), f_orb=1 / period, in_harmonics=True,
                               title="Periodogram, Kepler: brightening comb on the left, tidal oscillations at 90 and 91")
    top = power[np.abs(freq * period - 90.5) < 1].max()
    fig.add_annotation(x=90, y=top, ax=-90, ay=0, text="tidal oscillations<br>(module tides)", showarrow=True)
    return fig


def fig_oc(ev, res):
    fig = go.Figure()
    for mission, e in ev.groupby("mission", sort=False):
        fig.add_trace(go.Scatter(x=e.n, y=(e.time - res["t0"] - e.n * res["period"]) * 24, mode="markers", name=mission,
                                 error_y=dict(array=e.time_err * 24, thickness=1, width=0),
                                 marker=dict(size=8, color=plotting.COLORS[mission])))
    fig.add_hline(y=0, line=dict(dash="dot", color=plotting.TEXT))
    fig.update_layout(title=(f"O − C: P = {res['period']:.5f} ± {res['period_err']:.5f} d "
                             f"(Kepler alone ± {res['period_err_kepler']:.5f} d)"),
                      xaxis_title="Brightening number n", yaxis_title="Observed − computed time (h)")
    return fig


def fig_overlay(lc, ev, res):
    """All used brightenings on top of each other, each with its own quiet level subtracted."""
    fig = go.Figure()
    for mission, events in ev.groupby("mission", sort=False):
        part = lc[lc.mission == mission]
        t, f = part.time_bjd.values, part.flux.values
        x, y = [], []
        for e in events.itertuples():
            near = np.abs(t - res["t0"] - e.n * res["period"]) < 0.1 * res["period"]
            x.append(stats.fold(t[near], res["period"], res["t0"]))
            y.append((f[near] - e.quiet) * 100)
        fig.add_trace(go.Scattergl(x=np.concatenate(x), y=np.concatenate(y), mode="markers",
                                   name=f"{mission} ({len(events)})",
                                   marker=dict(size=3, color=plotting.COLORS[mission], opacity=0.4)))
    fig.add_vline(x=0, line=dict(dash="dot", color=plotting.TEXT), annotation_text="maximum")
    fig.update_layout(title="All brightenings overlaid", xaxis_title=plotting.PHASE_LABEL,
                      yaxis_title="Brightness above the quiet level (%)")
    return fig


# --- the module ------------------------------------------------------------

def explain(res, n_used, amp, scatter, amp_s, p_comb):
    text = (f"The star brightens every {res['period']:.1f} days, at the moment its two stars come closest to each other. "
            f"We timed {n_used} brightenings and got a period of {res['period']:.5f} ± {res['period_err']:.5f} days; "
            f"the catalog gives {catalog.PERIOD}. "
            f"A second method, the periodogram (which repeating frequencies are in the data), gives {p_comb:.2f} days. "
            f"During a brightening the star gets {amp * 100:.2f}% brighter in the data of the Kepler space telescope, and the typical "
            f"difference from one brightening to the next is {scatter * 100:.2f}%.")
    if len(amp_s):
        text += (f" TESS, a later space telescope that sees redder light, shows {np.median(amp_s) * 100:.2f}% "
                 f"({len(amp_s)} brightenings, from {amp_s.min() * 100:.2f}% to {amp_s.max() * 100:.2f}%): part of the difference "
                 "comes from data processing, and part may be real, because heating changes red light less than blue, "
                 "but that is a hypothesis.")
    return text


def analyze(lc=None, ephemeris=None) -> Result:
    """lc=None -> load_sap(); ephemeris=None -> core.catalog.EPHEMERIS.

    The input ephemeris is used only to mask brightenings in detrend() and to number them.
    """
    if lc is None:
        lc = load_sap()
    eph = ephemeris or catalog.EPHEMERIS          # read after loading: the loader fills in t0
    lc = data.detrend(lc, eph["period"], eph["t0"])

    # Method 1: periodogram of Kepler
    kepler = lc[lc.mission == "Kepler"]
    freq, power, _ = stats.lomb_scargle(kepler.time_bjd, kepler.flux, 0.005, 2.3)
    p_comb = comb_period(freq, power)

    # Method 2: times of the maxima
    ev = find_brightenings(lc, eph["period"], eph["t0"])
    used = ev[ev.used]
    res = measure_period(used)

    # Amplitude: median and MAD, so that one badly corrected brightening does not decide the answer
    amp_k = used.amplitude[used.mission == "Kepler"]
    amp_s = used.amplitude[used.mission == "TESS"]
    amp, scatter = float(np.median(amp_k)), float(stats.mad_sigma(amp_k))
    amp_tess = float(np.median(amp_s)) if len(amp_s) else math.nan

    numbers = {
        "period": (float(res["period"]), "d"),
        "period_err": (float(res["period_err"]), "d"),
        "t0": (float(res["t0"]), "BJD"),
        "amplitude": (amp, "fraction"),           # = Kepler: TESS has only 4 brightenings and sees another colour
        "amplitude_scatter": (scatter, "fraction"),
        "amplitude_kepler": (amp, "fraction"),
        "amplitude_tess": (amp_tess, "fraction"),
        "period_kepler": (float(res["period_kepler"]), "d"),
        "period_err_kepler": (float(res["period_err_kepler"]), "d"),
        "period_periodogram": (float(p_comb), "d"),
        "n_brightenings": (len(used), ""),
    }
    checks = [
        Check("Period", numbers["period"][0], catalog.PERIOD, "d", catalog.SOURCE, 0.001),
        Check("Brightening amplitude (Kepler)", amp, catalog.HEARTBEAT_AMP, "fraction", catalog.SOURCE, 0.2),
    ]
    figures = [fig_lightcurve(lc, ev), fig_comb(freq, power, p_comb), fig_periodogram(freq, power, p_comb),
               fig_oc(used, res), fig_overlay(lc, used, res)]
    figures = [without_webgl(fig) for fig in figures]
    return Result("period", figures, numbers, checks, explain(res, len(used), amp, scatter, amp_s, p_comb))
