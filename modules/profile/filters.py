"""Our own cleaning of the raw SAP light curve (core.data.load_raw_sap). Presented at the defence step by step.

SAP = simple aperture photometry: the plain sum of the pixels around the star, with every instrument effect
still in it. Each filter below is one function; it says what it removes and why, and returns how many
points it removed, so clean_sap() can print the full report:

  F1 drop_empty          points with no measurement (NaN)
  F2 drop_bad_quality    points NASA flagged as taken while the instrument misbehaved
  F3 normalise_segments  each quarter / sector divided by its own quiet level (removes nothing)
  F4 drop_outliers       single points far from their neighbours (cosmic rays, glitches)
  F5+F6 flare_windows    per flare: divide by a straight line through the levels 4-6 d before and after
                         the peak (instrument drift); flares without data on both sides are dropped
  whole_orbit            only for the whole-orbit figure: F1-F4, then each orbit (within one quarter) divided
                         by a parabola through its quiet part, flares masked (like Welsh et al. 2011)
"""
import numpy as np
import pandas as pd
from lightkurve.utils import KeplerQualityFlags, TessQualityFlags
from scipy.ndimage import median_filter

from core import stats

# NASA's "bad" bits, the default mask of lightkurve: safe mode, coarse and Earth pointing, desaturation
# (reaction-wheel unloading), manual exclude, detector anomaly... Bits like "cosmic ray in aperture" are
# information only: NASA already corrected those points, they are kept.
BAD_BITS = {"Kepler": KeplerQualityFlags.DEFAULT_BITMASK, "TESS": TessQualityFlags.DEFAULT_BITMASK}

FLARE = 0.1           # |phase| < 0.1 (+-4.2 d): the flare window kept for the profile
SIDE = 0.15           # 0.1 < |phase| < 0.15 (4.2-6.3 d from the peak): where the drift line is fitted
CENTRE = 0.02         # |phase| < 0.02 (+-20 h): the flare core must be covered too
MIN_COVERAGE = 0.5    # a flare is complete if each side and the core have >= 50% of the expected points
OUTLIER_SIGMAS = 5.0
QUIET_MIN_POINTS = 50  # a piece of orbit needs >= 50 quiet points (~1 day) for its parabola


def _segments(df):
    """Continuous pieces of data: one Kepler quarter or one TESS sector."""
    return df.groupby(["mission", "segment"], sort=False)


def drop_empty(df):
    """F1. Points where time, flux or its error is missing (NaN): the instrument recorded nothing."""
    keep = np.isfinite(df.time_bjd) & np.isfinite(df.flux) & np.isfinite(df.flux_err)
    return df[keep], int((~keep).sum())


def drop_bad_quality(df):
    """F2. Points with a "bad" NASA quality bit (see BAD_BITS)."""
    bad = np.array([(q & BAD_BITS[m]) != 0 for q, m in zip(df.quality.values, df.mission.values)], bool)
    return df[~bad], int(bad.sum())


def normalise_segments(df, period, t0):
    """F3. Every quarter (sector) lands on a different CCD with its own sensitivity: divide its flux by the
    median outside the flares (|phase| >= 0.1), so the quiet level is 1 everywhere. Removes no points."""
    parts = []
    for _, seg in _segments(df):
        quiet = np.abs(stats.fold(seg.time_bjd.values, period, t0)) >= FLARE
        level = np.median(seg.flux.values[quiet]) if quiet.any() else np.median(seg.flux.values)
        parts.append(seg.assign(flux=seg.flux / level, flux_err=seg.flux_err / level))
    return pd.concat(parts, ignore_index=True).sort_values("time_bjd", ignore_index=True)


def drop_outliers(df, period, t0, k=OUTLIER_SIGMAS):
    """F4. A point is an outlier if it lies more than k sigma from the running median of 5 points.

    sigma, the point-to-point noise, comes from d_i = f_i - (f_(i-1) + f_(i+1)) / 2, the difference of a
    point from the mean of its two neighbours: for pure noise std(d) = sigma * sqrt(1.5), and a smooth curve
    (the brightening, the 11-h oscillations) adds almost nothing to d. NOT the MAD of the residuals from the
    running median: on a smooth curve those are exactly 0 for most points, MAD = 0 and every point with
    any residual is thrown away (core.data did this: 20% of the Kepler points).
    Points inside the flares (|phase| < 0.1) are never removed: the flare must not be clipped.
    """
    parts, removed = [], 0
    for _, seg in _segments(df):
        seg = seg.sort_values("time_bjd")
        f = seg.flux.values
        resid = f - median_filter(f, size=5, mode="nearest")
        d = f[1:-1] - 0.5 * (f[:-2] + f[2:])
        sigma = stats.mad_sigma(d) / np.sqrt(1.5)
        in_flare = np.abs(stats.fold(seg.time_bjd.values, period, t0)) < FLARE
        bad = (np.abs(resid) > k * sigma) & ~in_flare
        removed += int(bad.sum())
        parts.append(seg[~bad])
    return pd.concat(parts, ignore_index=True).sort_values("time_bjd", ignore_index=True), removed


def flare_windows(df, period, t0):
    """F5 + F6. For every flare separately:

    F6: keep it only if
        - both sides (0.1 < |phase| < 0.15, i.e. 4.2-6.3 d before and after the peak) and the core
          (|phase| < 0.02) are each >= 50% covered: points x their own cadence >= half the interval.
          Otherwise a data gap hides part of the flare or the drift line cannot be drawn honestly;
        - the whole flare with both sides lies in ONE quarter/sector: F3 normalised each on its own, so
          the level can jump at the border and one straight line through both sides would be wrong.
    F5: fit a straight line flux = a + b*t through both sides and divide the flare window (|phase| < 0.1)
        by it. That removes the slow instrument drift (up to 0.3% per quarter in SAP), which is nearly a
        straight line over 12 days. Why not core.data.detrend(): its polynomial spans whole quarters and
        bends under the flare mask; why not lc.flatten(): its 2-d window eats the 20-h flare.
    Only the flare windows are returned: the profile needs nothing else.
    Returns (table, info) with info = counts of points outside the windows / in dropped flares, and flares.
    """
    info = {"outside": 0, "incomplete": 0, "flares_kept": 0, "flares_dropped": 0}
    parts = []
    for mission, part in df.groupby("mission", sort=False):
        t, f, fe = part.time_bjd.values, part.flux.values, part.flux_err.values
        step = part.cadence_min.values / 1440                   # each point's own cadence, d
        segment = part.segment.values
        phase = stats.fold(t, period, t0)
        orbit_no = np.floor((t - t0) / period + 0.5)
        window = np.abs(phase) < FLARE
        info["outside"] += int((~window).sum())
        for n in np.unique(orbit_no[window]):
            this = orbit_no == n
            left = this & (phase < -FLARE) & (phase > -SIDE)
            right = this & (phase > FLARE) & (phase < SIDE)
            core = this & (np.abs(phase) < CENTRE)
            inside = this & window
            covered = min(step[left].sum(), step[right].sum()) >= MIN_COVERAGE * (SIDE - FLARE) * period \
                and step[core].sum() >= MIN_COVERAGE * 2 * CENTRE * period
            one_segment = len(np.unique(segment[left | right | inside])) == 1
            if not (covered and one_segment):
                info["incomplete"] += int(inside.sum())
                info["flares_dropped"] += 1
                continue
            side = left | right
            x0 = t0 + n * period
            line = np.polyval(np.polyfit(t[side] - x0, f[side], 1), t[inside] - x0)
            parts.append(part[inside].assign(flux=f[inside] / line, flux_err=fe[inside] / line))
            info["flares_kept"] += 1
    if not parts:                                               # no complete flare at all
        return df.iloc[:0], info
    out = pd.concat(parts, ignore_index=True).sort_values("time_bjd", ignore_index=True)
    return out, info


def clean_sap(raw, period, t0):
    """All filters in order. Returns (clean flare windows, report table): one row per step with, for each
    mission, how many points the step removed and how many are left, and why. Text in Slovak (shown in
    the app as is)."""
    missions = list(dict.fromkeys(raw.mission))
    rows = []

    def count(d):
        return {m: int((d.mission == m).sum()) for m in missions}

    def note(step, left, why):
        row = {"krok": step}
        for m in missions:
            before = rows[-1][f"{m}: zostáva"] if rows else left[m]
            row[f"{m}: odstránené"] = before - left[m]
            row[f"{m}: zostáva"] = left[m]
        rows.append({**row, "prečo": why})

    note("F0 surové riadky SAP", count(raw), "každý riadok súborov, ktorý má časovú značku")
    df, _n = drop_empty(raw)
    note("F1 prázdne body", count(df), "tok nebol nameraný (NaN)")
    df, _n = drop_bad_quality(df)
    note("F2 príznaky kvality NASA", count(df), "prístroj nebol v normálnom režime: desaturácia, hrubé navádzanie…")
    df = normalise_segments(df, period, t0)
    note("F3 normovanie štvrťrokov/sektorov", count(df), "každý štvrťrok iný CCD čip → delíme jeho pokojovou úrovňou")
    df, _n = drop_outliers(df, period, t0)
    note("F4 odľahlé body > 5σ", count(df), "jednotlivé chybné body; nikdy nie vnútri zjasnenia")
    parts, in_windows, flares = [], {}, []
    for m in missions:                                          # per mission only to count; same result
        kept, info = flare_windows(df[df.mission == m], period, t0)
        parts.append(kept)
        in_windows[m] = len(kept) + info["incomplete"]
        flares.append(f"{m} {info['flares_kept']}/{info['flares_kept'] + info['flares_dropped']}")
    note("F5 len okná zjasnení", in_windows,
         "profil potrebuje |fáza| < 0,1 (±4,2 d); priamka driftu cez 4,2–6,3 d na oboch stranách")
    df = pd.concat(parts, ignore_index=True).sort_values("time_bjd", ignore_index=True)
    note("F6 vyradiť neúplné zjasnenia", count(df),
         "medzera v dátach na jednej strane alebo v jadre: priamku driftu nemožno poctivo viesť. "
         "Ponechané zjasnenia: " + ", ".join(flares))
    return df, pd.DataFrame(rows)


def flatten_orbits(df, period, t0):
    """For the whole-orbit figure only (the fit uses flare_windows). Each piece of data = one orbit within one
    quarter: fit a parabola flux = a + b*t + c*t^2 through its quiet points (|phase| >= 0.1, the flare masked)
    and divide the whole piece by it. That flattens the instrument drift between the flares (up to 0.3% per
    quarter in SAP) and keeps the flare and the tidal oscillations, which the masked parabola cannot follow.
    Same idea as Welsh et al. 2011. Pieces with fewer than QUIET_MIN_POINTS quiet points are dropped."""
    orbit_no = np.floor((df.time_bjd.values - t0) / period + 0.5)
    parts = []
    for _, piece in df.groupby([orbit_no, df.segment.values], sort=False):
        t = piece.time_bjd.values
        x = t - t.mean()                                        # centred: a well-conditioned fit
        quiet = np.abs(stats.fold(t, period, t0)) >= FLARE
        if quiet.sum() < QUIET_MIN_POINTS:
            continue
        level = np.polyval(np.polyfit(x[quiet], piece.flux.values[quiet], 2), x)
        parts.append(piece.assign(flux=piece.flux.values / level, flux_err=piece.flux_err.values / level))
    if not parts:
        return df.iloc[:0]
    return pd.concat(parts, ignore_index=True).sort_values("time_bjd", ignore_index=True)


def whole_orbit(raw, period, t0):
    """The whole orbit for display: the same F1-F4 as clean_sap, then flatten_orbits instead of F5-F6."""
    if raw.empty:                                        # e.g. no TESS data: nothing to show
        return raw
    df, _n = drop_empty(raw)
    df, _n = drop_bad_quality(df)
    df = normalise_segments(df, period, t0)
    df, _n = drop_outliers(df, period, t0)
    return flatten_orbits(df, period, t0)
