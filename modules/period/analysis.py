"""Module period — owner A. Period and amplitude of the KOI-54 brightenings.

Period, method 1: the comb of harmonics in the periodogram (rough, independent of the catalog).
Period, method 2: times of the maxima and a straight line t_n = t0 + n * P (the main result).
Amplitude: maximum minus the quiet level around it, for every brightening.
Period and amplitude come from Kepler only (2009-2013). TESS (2019-2024) is used only to compare with today:
do its brightenings come when the Kepler period predicts them, years later?
Why Kepler and not TESS: Kepler watched the star for 4 years almost without breaks (32 brightenings) with a
0.95 m telescope; TESS sees it only in ~27-day sectors (4 brightenings) through 10.5 cm lenses, in redder light,
and the catalog values (Welsh et al. 2011) were measured with Kepler too.
"""
import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from astropy.time import Time

from core import catalog, data, plotting, stats
from core.contract import Check, Result
from modules.profile import filters

HALF = 0.4            # d, half-width of the parabola window; gives the smallest O - C scatter (notebooks/A/step3)
SEARCH = 1.0          # d, a brightening must peak this close to its expected time
QUIET = (0.2, 0.4)    # |phase| range of the quiet level
MIN_COVERAGE = 0.8    # share of the parabola window that must contain data
MIN_QUIET = 50        # whole-orbit figure: an orbit piece needs this many quiet points (KOI-54_filtry.pdf p.3)


def load_sap(raw=None):
    """Raw SAP flux (the plain sum of the pixels around the star) of Kepler and TESS, cleaned with the filters
    of module profile: no empty points, no bad NASA quality flags, each quarter / sector divided by its quiet
    level, no single-point outliers. Not PDCSAP: NASA's correction distorts the brightenings, most of all in TESS.
    raw=None -> core.data.load_raw_sap().
    """
    if raw is None:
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
    """Period from Kepler only. TESS is a check: how far its brightenings fall from the Kepler prediction."""
    k, s = ev[ev.mission == "Kepler"], ev[ev.mission == "TESS"]
    # The scatter around the line is the honest error of one time: it includes everything that moves
    # a maximum from one brightening to the next, which the formal parabola error does not know about.
    p, _, t0 = fit_line(k.n, k.time, np.ones(len(k)))
    sigma_k = np.sqrt(np.sum((k.time - t0 - k.n * p) ** 2) / (len(k) - 2))
    p, p_err, t0 = fit_line(k.n, k.time, np.full(len(k), sigma_k))
    out = dict(period=p, period_err=p_err, t0=t0, sigma_kepler=sigma_k, n_kepler=len(k), n_mean=k.n.mean(),
               tess_oc=np.array([]), tess_prediction_err=math.nan)
    if len(s):
        # O - C of TESS: observed time minus the time predicted by the Kepler line (d).
        out["tess_oc"] = (s.time - t0 - s.n * p).values
        out["tess_prediction_err"] = prediction_err(out, s.n.max())
    return out


def prediction_err(res, n):
    """Error (d) of the time of brightening n predicted by the Kepler line: error of the line at the middle
    of Kepler (sigma_k / sqrt(N)) plus the period error times the number of cycles from there."""
    return np.sqrt(res["sigma_kepler"] ** 2 / res["n_kepler"] + (res["period_err"] * (n - res["n_mean"])) ** 2)


# --- figures ---------------------------------------------------------------
# Kepler (2009-2013) gives the numbers. TESS (2019-2024) is drawn next to it, to compare then and now.

def mission_label(lc, mission):
    """'Kepler 2009–2013'."""
    return f"{mission} {years(lc.time_bjd[lc.mission == mission])}"


def years(time_bjd):
    """'2009–2013': calendar years of the first and last point (time in BJD)."""
    first, last = Time([np.min(time_bjd), np.max(time_bjd)], format="jd").datetime
    return f"{first.year}–{last.year}"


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
    labels = [mission_label(lc, m) for m in lc.mission.unique()]
    fig = plotting.lightcurve(lc, title=f"Light curve, {' and '.join(labels)}, with the brightenings we found")
    for trace, label in zip(fig.data, labels):         # plotting.lightcurve: one trace per mission, same order
        trace.name = label
    for used, name, symbol, color in ((True, "brightening", "triangle-down", plotting.COLORS["flare"]),
                                      (False, "dropped (gap at the maximum)", "x", plotting.TEXT)):
        e = ev[ev.used == used]
        if len(e):
            fig.add_trace(go.Scatter(x=e.time - plotting.BKJD0, y=e.height + 0.0006, mode="markers", name=name,
                                     marker=dict(symbol=symbol, size=10, color=color), text=e.n,
                                     hovertemplate="n = %{text}, %{x:.3f}"))
    return fig


def fig_comb(freq, power, period, span):
    f_orb = 1 / period
    low = freq <= 20.5 * f_orb
    return plotting.periodogram(freq[low], power[low], harmonics=range(1, 21), f_orb=f_orb, in_harmonics=True,
                                title=f"Periodogram, Kepler {span}: the peaks sit on whole multiples of 1 / {period:.2f} d")


def fig_periodogram(freq, power, period, span):
    fig = plotting.periodogram(freq, power, harmonics=(90, 91), f_orb=1 / period, in_harmonics=True,
                               title=f"Periodogram, Kepler {span}: brightening comb on the left, tidal oscillations at 90 and 91")
    top = power[np.abs(freq * period - 90.5) < 1].max()
    fig.add_annotation(x=90, y=top, ax=-90, ay=0, text="tidal oscillations<br>(module tides)", showarrow=True)
    return fig


def fig_oc(ev, res, labels):
    """O - C against the Kepler line. TESS points: do they arrive when Kepler predicts, years later?
    The band is the error of that prediction, prediction_err(): it widens with distance from Kepler."""
    fig = go.Figure()
    n = np.arange(0, ev.n.max() + 1)
    err = prediction_err(res, n) * 24
    fig.add_trace(go.Scatter(x=np.concatenate([n, n[::-1]]), y=np.concatenate([err, -err[::-1]]), fill="toself",
                             mode="none", fillcolor="rgba(128,128,128,0.2)", name="Kepler prediction ± 1σ",
                             hoverinfo="skip"))
    for mission, e in ev.groupby("mission", sort=False):
        fig.add_trace(go.Scatter(x=e.n, y=(e.time - res["t0"] - e.n * res["period"]) * 24, mode="markers",
                                 name=labels[mission], text=e.n, hovertemplate="n = %{text}, %{y:.2f} h",
                                 error_y=dict(array=e.time_err * 24, thickness=1, width=0),
                                 marker=dict(size=8, color=plotting.COLORS[mission])))
    fig.add_hline(y=0, line=dict(dash="dot", color=plotting.TEXT))
    title = f"O − C: P = {res['period']:.5f} ± {res['period_err']:.5f} d from {labels['Kepler']}"
    if len(res["tess_oc"]):
        title += f"; {labels['TESS']}: median {np.median(res['tess_oc']) * 24:+.2f} h from the prediction"
    fig.update_layout(title=title, xaxis_title="Brightening number n", yaxis_title="Observed − computed time (h)")
    return fig


def raw_overlay(raw, period, t0):
    """BEFORE the filters: raw SAP exactly as in the files, the whole orbit (phase -0.5...0.5). Only NaN points
    are left out (they cannot be drawn), and each orbit is divided by the median of its own quiet part
    (0.2 <= |phase| <= 0.4), so that all of them sit near 0. No NASA quality mask, no outlier removal, no drift
    correction: jumps between quarters and drifts stay.
    Returns {mission: (phase, brightness above the quiet level as a fraction, number of orbits)}.
    """
    raw = raw[np.isfinite(raw.time_bjd) & np.isfinite(raw.flux)]
    out = {}
    for mission, part in raw.groupby("mission", sort=False):
        t, f = part.time_bjd.values, part.flux.values
        phase = stats.fold(t, period, t0)
        orbit = np.floor((t - t0) / period + 0.5)            # same numbering as filters.flare_windows()
        x, y = [], []
        for n in np.unique(orbit):
            this = orbit == n
            quiet = this & (np.abs(phase) >= QUIET[0]) & (np.abs(phase) <= QUIET[1])
            if quiet.any():
                x.append(phase[this])
                y.append(f[this] / np.median(f[quiet]) - 1)
        if x:
            out[mission] = (np.concatenate(x), np.concatenate(y), len(x))
    return out


def clean_overlay(raw, period, t0):
    """AFTER the filters, the whole orbit (phase -0.5...0.5), as KOI-54_filtry.pdf p.3 of module B says:
    F1-F4 of module profile (empty points, bad NASA flags, each quarter / sector to its quiet level, single
    outliers), then each orbit inside one quarter / sector is divided by a parabola through its quiet points,
    the brightening (|phase| < 0.1) masked, as in Welsh et al. 2011. A piece with fewer than MIN_QUIET quiet
    points is dropped. F5-F6 keep only +-4.2 d around the peak, so they cannot give a whole orbit.
    For the figure only: all numbers of the modules come from the F5-F6 windows.
    Same return value as raw_overlay()."""
    df, _n = filters.drop_empty(raw)
    df, _n = filters.drop_bad_quality(df)
    df = filters.normalise_segments(df, period, t0)
    df, _n = filters.drop_outliers(df, period, t0)
    out = {}
    for mission, part in df.groupby("mission", sort=False):
        t, f, segment = part.time_bjd.values, part.flux.values, part.segment.values
        phase = stats.fold(t, period, t0)
        orbit = np.floor((t - t0) / period + 0.5)
        x, y, orbits = [], [], set()
        for s in np.unique(segment):
            for n in np.unique(orbit[segment == s]):
                this = (segment == s) & (orbit == n)
                quiet = this & (np.abs(phase) >= filters.FLARE)
                if quiet.sum() < MIN_QUIET:
                    continue
                x0 = t0 + n * period                          # periastron of this orbit: keeps the fit well scaled
                curve = np.polyval(np.polyfit(t[quiet] - x0, f[quiet], 2), t[this] - x0)
                x.append(phase[this])
                y.append(f[this] / curve - 1)
                orbits.add(n)
        if x:
            out[mission] = (np.concatenate(x), np.concatenate(y), len(orbits))
    return out


def fig_overlay(parts, labels, title):
    """All orbits on top of each other, phase -0.5...0.5. parts: from raw_overlay() or clean_overlay().
    The number in the legend is the number of orbits drawn."""
    fig = go.Figure()
    for mission, (x, y, count) in parts.items():
        fig.add_trace(go.Scattergl(x=x, y=y * 100, mode="markers", name=f"{labels[mission]} ({count})",
                                   marker=dict(size=3, color=plotting.COLORS[mission], opacity=0.4)))
    fig.add_vline(x=0, line=dict(dash="dot", color=plotting.TEXT), annotation_text="maximum")
    fig.update_layout(title=title, xaxis_title=plotting.PHASE_LABEL, xaxis_range=[-0.5, 0.5],
                      yaxis_title="Brightness above the quiet level (%)")
    return fig


# --- the module ------------------------------------------------------------

def explain(res, n_used, amp, scatter, p_comb, span_kepler, span_tess, amp_tess):
    text = (f"The star brightens every {res['period']:.1f} days, at the moment its two stars come closest to each other. "
            f"We measure it with the Kepler space telescope ({span_kepler}): it watched the star for 4 years almost "
            f"without breaks, so we have {n_used} brightenings and little noise; the newer TESS telescope sees the star "
            "only in pieces of about 27 days and in redder light, so we use TESS only to compare with today. "
            f"Timing the brightenings gives a period of {res['period']:.5f} ± {res['period_err']:.5f} days; the catalog "
            f"gives {catalog.PERIOD} days, and a second method, the periodogram (which repeating frequencies are in the "
            f"data), gives {p_comb:.2f} days. "
            f"During a brightening the star gets {amp * 100:.2f}% brighter (catalog: about {catalog.HEARTBEAT_AMP * 100:.1f}%), "
            f"and the typical difference from one brightening to the next is {scatter * 100:.2f}%.")
    if len(res["tess_oc"]):
        text += (f" TESS saw {len(res['tess_oc'])} brightenings in {span_tess}: they came on average "
                 f"{abs(np.median(res['tess_oc'])) * 24:.1f} hours from the time our period predicts "
                 f"(the prediction is good to {res['tess_prediction_err'] * 24:.1f} hours), so the period has not "
                 f"changed; their peak is lower, {amp_tess * 100:.2f}%, probably because TESS sees redder light "
                 "and its data are processed differently.")
    return text


def kepler_vs_tess(lc, labels, n_kepler, res, amp, amp_tess):
    """Table for the presenter: why the numbers come from Kepler and TESS is only a comparison."""
    n_sectors = lc[lc.mission == "TESS"].segment.nunique()
    return pd.DataFrame({
        "": ["Years", "How it watched the star", "Brightenings timed", "Telescope", "Light",
             "Brightening amplitude", "Used for"],
        "Kepler": [labels["Kepler"].split()[1], "4 years almost without breaks", n_kepler,
                   "0.95 m mirror", "visible, 420–900 nm", f"{amp * 100:.2f}%", "period and amplitude (all numbers)"],
        "TESS": [labels["TESS"].split()[1], f"{n_sectors} sectors of ~27 days", len(res["tess_oc"]),
                 "4 cameras with 10.5 cm lenses", "redder, 600–1000 nm", f"{amp_tess * 100:.2f}%",
                 f"comparison with today: {np.median(res['tess_oc']) * 24:+.2f} h from the Kepler prediction"],
    })


def analyze(lc=None, ephemeris=None) -> Result:
    """lc=None -> load_sap(); ephemeris=None -> core.catalog.EPHEMERIS.

    The input ephemeris is used only to mask brightenings in detrend() and to number them.
    """
    if lc is None:
        raw = data.load_raw_sap()
        lc = load_sap(raw)
    else:                                         # given data (tests: synthetic) are treated as raw, no NASA flags
        raw = lc if "quality" in lc else lc.assign(quality=0)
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
    n_kepler = int((used.mission == "Kepler").sum())
    # Amplitude: median and MAD, so that one badly corrected brightening does not decide the answer
    amp_k = used.amplitude[used.mission == "Kepler"]
    amp_s = used.amplitude[used.mission == "TESS"]
    amp, scatter = float(np.median(amp_k)), float(stats.mad_sigma(amp_k))
    amp_tess = float(np.median(amp_s)) if len(amp_s) else math.nan

    numbers = {
        "period": (float(res["period"]), "d"),
        "period_err": (float(res["period_err"]), "d"),
        "t0": (float(res["t0"]), "BJD"),
        "amplitude": (amp, "fraction"),           # Kepler only; TESS sees another colour and is only a check
        "amplitude_scatter": (scatter, "fraction"),
        "amplitude_kepler": (amp, "fraction"),
        "amplitude_tess": (amp_tess, "fraction"),
        "period_kepler": (float(res["period"]), "d"),          # = period (kept: the website reads this key)
        "period_err_kepler": (float(res["period_err"]), "d"),
        "period_periodogram": (float(p_comb), "d"),
        "n_brightenings": (n_kepler, ""),                     # Kepler, used for the period and the amplitude
        "n_brightenings_tess": (len(res["tess_oc"]), ""),
        "tess_oc_median": (float(np.median(res["tess_oc"]) * 24) if len(res["tess_oc"]) else math.nan, "h"),
        "tess_prediction_err": (float(res["tess_prediction_err"] * 24), "h"),
    }
    checks = [
        Check("Period", numbers["period"][0], catalog.PERIOD, "d", catalog.SOURCE, 0.001),
        Check("Brightening amplitude (Kepler)", amp, catalog.HEARTBEAT_AMP, "fraction", catalog.SOURCE, 0.2),
    ]
    # Figures: periodograms Kepler only (one TESS sector is too short); the others Kepler next to TESS
    span = years(kepler.time_bjd)
    labels = {m: mission_label(lc, m) for m in lc.mission.unique()}
    figures = [fig_lightcurve(lc, ev), fig_comb(freq, power, p_comb, span),
               fig_periodogram(freq, power, p_comb, span), fig_oc(used, res, labels),
               fig_overlay(clean_overlay(raw, res["period"], res["t0"]), labels,
                           "All orbits overlaid, AFTER the filters (F1–F4 of module profile + parabola per orbit)"),
               fig_overlay(raw_overlay(raw, res["period"], res["t0"]), labels,
                           "All orbits overlaid, BEFORE the filters: raw SAP as in the files")]
    figures = [without_webgl(fig) for fig in figures]
    if len(res["tess_oc"]):
        figures.append(kepler_vs_tess(lc, labels, n_kepler, res, amp, amp_tess))
    tess_span = labels["TESS"].split()[1] if "TESS" in labels else ""
    return Result("period", figures, numbers, checks,
                  explain(res, n_kepler, amp, scatter, p_comb, span, tess_span, amp_tess))
