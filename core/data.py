"""Loading and cleaning KOI-54 light curves. The ONLY place that talks to MAST.

Every loader returns a pandas DataFrame with columns
    time_bjd    time, BJD (d)
    flux        normalised flux (quiet level ~ 1)
    flux_err    its error
    mission     "Kepler" | "TESS"
    segment     Kepler quarter or TESS sector
    cadence_min exposure step, min
Downloads go to cache/ (FITS) and the cleaned tables to cache/*.parquet;
a second call never touches the network.
"""
import json
import warnings

import numpy as np
import pandas as pd
from scipy.ndimage import median_filter

from core import catalog, stats

CACHE = catalog.EPHEMERIS_FILE.parent
COLUMNS = ["time_bjd", "flux", "flux_err", "mission", "segment", "cadence_min"]
TARGET = f"KIC {catalog.KIC}"


# --- time scales -----------------------------------------------------------

def bkjd_to_bjd(t):
    """Kepler time: BKJD = BJD - 2454833."""
    return np.asarray(t, float) + 2454833.0


def btjd_to_bjd(t):
    """TESS time: BTJD = BJD - 2457000."""
    return np.asarray(t, float) + 2457000.0


def bjd_to_mjd(t):
    """MJD = JD - 2400000.5 (here applied to BJD)."""
    return np.asarray(t, float) - 2400000.5


# --- helpers ---------------------------------------------------------------

def _clean_segment(time, flux, flux_err, quality, bad_bits):
    """Drop points with any of `bad_bits` set in QUALITY, and NaNs; divide by the median (rough normalisation).

    Not "quality != 0": for KOI-54 that throws away ~39% of Kepler points, mostly informational flags
    (cosmic ray in aperture 128/8192, rolling band 131072/262144). bad_bits = lightkurve's default mask:
    safe mode, coarse/Earth point, desaturation, Argabrightening, manual exclude, impulsive outlier etc.
    """
    good = ((quality & bad_bits) == 0) & np.isfinite(time) & np.isfinite(flux) & np.isfinite(flux_err)
    med = np.median(flux[good])
    return time[good], flux[good] / med, flux_err[good] / med


def find_t0(time, flux, period):
    """Time (BJD) of the maximum of the first complete flare.

    1. Smooth the flux with a running median of 5 points (2.5 h for Kepler) — kills single outliers.
    2. The brightest smoothed point anywhere is some flare: t_ref.
    3. Flares are expected at t_ref + n*P. Take the first n whose +-2 d window is fully covered
       (>= 80% of the expected points and no gap > 0.25 d), and return the smoothed maximum there.
    """
    order = np.argsort(time)
    time, flux = time[order], flux[order]
    smooth = median_filter(flux, size=5, mode="nearest")
    t_ref = time[np.argmax(smooth)]
    step = np.median(np.diff(time))
    n = np.ceil((time.min() - t_ref) / period)
    while t_ref + n * period <= time.max():
        tc = t_ref + n * period
        win = np.abs(time - tc) <= 2.0
        if win.sum() >= 0.8 * 4.0 / step and np.max(np.diff(time[win]), initial=0.0) < 0.25:
            return float(time[win][np.argmax(smooth[win])])
        n += 1
    raise RuntimeError("No fully covered brightening found")


def _remove_outliers_and_normalise(df, period, t0):
    """Per segment: drop points > 5 MAD from a 5-point running median, but never inside flares
    (|phase| < 0.1); then divide by the median flux outside flares."""
    parts = []
    for _, seg in df.groupby(["mission", "segment"], sort=False):
        seg = seg.sort_values("time_bjd")
        f = seg.flux.values
        resid = f - median_filter(f, size=5, mode="nearest")
        in_flare = np.abs(stats.fold(seg.time_bjd.values, period, t0)) < 0.1
        bad = (np.abs(resid) > 5 * stats.mad_sigma(resid)) & ~in_flare
        seg = seg[~bad]
        quiet = np.abs(stats.fold(seg.time_bjd.values, period, t0)) >= 0.1
        med = np.median(seg.flux.values[quiet]) if quiet.any() else np.median(seg.flux.values)
        parts.append(seg.assign(flux=seg.flux / med, flux_err=seg.flux_err / med))
    return pd.concat(parts, ignore_index=True)


def _set_t0(t0):
    catalog.EPHEMERIS["t0"] = t0
    catalog.EPHEMERIS_FILE.write_text(json.dumps(
        {"t0": t0, "period": catalog.PERIOD,
         "note": "t0 = BJD of the maximum of the first complete Kepler flare (core.data.find_t0)"},
        indent=2))


# --- loaders ---------------------------------------------------------------

def load_kepler():
    """All Kepler long-cadence (29.4 min) PDCSAP light curves of KIC 8112039, cleaned and normalised.

    Order: default quality mask and no NaN -> rough per-quarter median -> t0 from the data ->
    5-MAD outliers outside flares -> per-quarter median outside flares -> BJD.
    """
    out = CACHE / "kepler.parquet"
    if out.exists():
        df = pd.read_parquet(out)
        if catalog.EPHEMERIS["t0"] is None:
            _set_t0(find_t0(df.time_bjd.values, df.flux.values, catalog.PERIOD))
        return df

    import lightkurve as lk
    from lightkurve.utils import KeplerQualityFlags
    CACHE.mkdir(exist_ok=True)
    search = lk.search_lightcurve(TARGET, mission="Kepler", author="Kepler", exptime=1800)
    if len(search) == 0:
        raise RuntimeError(f"MAST returned no Kepler light curves for {TARGET}")
    lcs = search.download_all(download_dir=str(CACHE), quality_bitmask="none", flux_column="pdcsap_flux")
    parts = []
    for lc in lcs:
        t, f, fe = _clean_segment(lc.time.value, lc.flux.value, lc.flux_err.value, lc.quality.value,
                                  KeplerQualityFlags.DEFAULT_BITMASK)
        parts.append(pd.DataFrame({"time_bjd": bkjd_to_bjd(t), "flux": f, "flux_err": fe,
                                   "mission": "Kepler", "segment": int(lc.meta["QUARTER"]),
                                   "cadence_min": 29.4}))
    df = pd.concat(parts, ignore_index=True).sort_values("time_bjd", ignore_index=True)

    t0 = find_t0(df.time_bjd.values, df.flux.values, catalog.PERIOD)
    _set_t0(t0)
    df = _remove_outliers_and_normalise(df, catalog.PERIOD, t0)[COLUMNS]
    df.to_parquet(out)
    return df


TESS_PRIORITY = [("SPOC", 120), ("TESS-SPOC", None), ("QLP", None)]  # best first; None = any cadence


def _best_tess_rows():
    """One search result per TESS sector, the best pipeline first in TESS_PRIORITY. Returns [(sector, row)]."""
    import lightkurve as lk
    search = lk.search_lightcurve(TARGET, mission="TESS")
    best = {}  # sector -> (rank, row)
    for k in range(len(search)):
        row = search[k]
        author, exptime = row.author[0], float(row.exptime[0].value)
        sector = int(str(row.mission[0]).split()[-1])
        for rank, (name, cad) in enumerate(TESS_PRIORITY):
            if author == name and (cad is None or exptime == cad):
                if sector not in best or rank < best[sector][0]:
                    best[sector] = (rank, row)
                break
    return [(sector, row) for sector, (_, row) in sorted(best.items())]


def load_tess():
    """Everything TESS has for the star, one light curve per sector:
    SPOC 2-min if it exists, otherwise TESS-SPOC or QLP from full-frame images.
    Flux: PDCSAP (SPOC, TESS-SPOC) or SAP (QLP; its KSPSAP is already flattened — not used).
    Same cleaning as Kepler. No TESS data -> empty table and a warning.
    """
    out = CACHE / "tess.parquet"
    if out.exists():
        return pd.read_parquet(out)
    if catalog.EPHEMERIS["t0"] is None:
        load_kepler()  # t0 comes from Kepler

    from lightkurve.utils import TessQualityFlags
    CACHE.mkdir(exist_ok=True)
    parts = []
    for sector, row in _best_tess_rows():
        author = row.author[0]
        column = "sap_flux" if author == "QLP" else "pdcsap_flux"
        lc = row.download(download_dir=str(CACHE), quality_bitmask="none", flux_column=column)
        t, f, fe = _clean_segment(lc.time.value, lc.flux.value, lc.flux_err.value, lc.quality.value,
                                  TessQualityFlags.DEFAULT_BITMASK)
        if t.size < 10:
            continue
        parts.append(pd.DataFrame({"time_bjd": btjd_to_bjd(t), "flux": f, "flux_err": fe,
                                   "mission": "TESS", "segment": sector,
                                   "cadence_min": round(float(np.median(np.diff(t))) * 1440, 1)}))
    if not parts:
        warnings.warn(f"TESS: no data for {TARGET}, returning an empty table")
        return pd.DataFrame(columns=COLUMNS)

    df = pd.concat(parts, ignore_index=True).sort_values("time_bjd", ignore_index=True)
    df = _remove_outliers_and_normalise(df, catalog.PERIOD, catalog.EPHEMERIS["t0"])[COLUMNS]
    df.to_parquet(out)
    return df


def load_all():
    """Kepler + TESS in one table, sorted by time (BJD)."""
    parts = [load_kepler(), load_tess()]
    return pd.concat([p for p in parts if len(p)], ignore_index=True).sort_values("time_bjd", ignore_index=True)


# --- raw SAP, for modules that filter the data themselves -----------------

RAW_COLUMNS = COLUMNS + ["quality"]


def load_raw_sap():
    """Kepler + TESS SAP_FLUX exactly as in the files: every row, NO quality mask, NO outlier removal,
    NO normalisation. SAP = simple aperture photometry, the plain sum of the pixels around the star
    (PDCSAP is SAP after NASA's correction). For modules that apply and explain their own filters (profile).

    Columns: COLUMNS + quality (the NASA quality bit flags of each point, to be filtered by the module).
    Kepler: all long-cadence quarters; TESS: the same sectors and pipelines as load_tess().
    Cached in cache/raw_sap.parquet. t0 still comes from load_kepler() (PDCSAP), so the ephemeris
    of the other modules does not move.
    """
    out = CACHE / "raw_sap.parquet"
    if out.exists():
        return pd.read_parquet(out)
    if catalog.EPHEMERIS["t0"] is None:
        load_kepler()

    import lightkurve as lk
    CACHE.mkdir(exist_ok=True)

    def table(lc, mission, segment, to_bjd):
        t = lc.time.value
        return pd.DataFrame({"time_bjd": to_bjd(t), "flux": np.asarray(lc.flux.value, float),
                             "flux_err": np.asarray(lc.flux_err.value, float), "mission": mission,
                             "segment": segment, "cadence_min": round(float(np.nanmedian(np.diff(t))) * 1440, 1),
                             "quality": np.asarray(lc.quality.value, int)})

    search = lk.search_lightcurve(TARGET, mission="Kepler", author="Kepler", exptime=1800)
    if len(search) == 0:
        raise RuntimeError(f"MAST returned no Kepler light curves for {TARGET}")
    lcs = search.download_all(download_dir=str(CACHE), quality_bitmask="none", flux_column="sap_flux")
    parts = [table(lc, "Kepler", int(lc.meta["QUARTER"]), bkjd_to_bjd) for lc in lcs]
    for sector, row in _best_tess_rows():
        lc = row.download(download_dir=str(CACHE), quality_bitmask="none", flux_column="sap_flux")
        parts.append(table(lc, "TESS", sector, btjd_to_bjd))

    df = pd.concat(parts, ignore_index=True).sort_values("time_bjd", ignore_index=True)[RAW_COLUMNS]
    df.to_parquet(out)
    return df


# --- detrending (Welsh et al. 2011) ----------------------------------------

def detrend(df, period, t0, mask_half_width=0.1, max_degree=3):
    """Remove slow instrumental trends without touching the flares. NOT lc.flatten().

    1. Mask flares: |phase| < mask_half_width (phase 0 = flare maximum).
    2. Cut the data into continuous chunks at gaps > 0.5 d (and between missions/segments).
    3. On each chunk fit a polynomial to the unmasked points; degree by chunk length:
       < 5 d -> 0 (constant), < 20 d -> 1 (line), else 3 (cubic), never above max_degree.
    4. flux / polynomial. A chunk with too few unmasked points is left as it is.
    Returns a new DataFrame.
    """
    df = df.sort_values("time_bjd", ignore_index=True)
    t = df.time_bjd.values
    flux, err = df.flux.values.copy(), df.flux_err.values.copy()
    masked = np.abs(stats.fold(t, period, t0)) < mask_half_width

    new_chunk = np.r_[True, (np.diff(t) > 0.5)
                      | (df.mission.values[1:] != df.mission.values[:-1])
                      | (df.segment.values[1:] != df.segment.values[:-1])]
    chunk_id = np.cumsum(new_chunk)
    for c in np.unique(chunk_id):
        sel = chunk_id == c
        tc = t[sel]
        length = tc.max() - tc.min()
        degree = min(max_degree, 0 if length < 5 else 1 if length < 20 else 3)
        fit = sel & ~masked
        if fit.sum() < 3 * (degree + 1):
            continue
        x0 = tc.mean()
        coef = np.polyfit(t[fit] - x0, flux[fit], degree)
        trend = np.polyval(coef, tc - x0)
        flux[sel] /= trend
        err[sel] /= trend
    return df.assign(flux=flux, flux_err=err)
