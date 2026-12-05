"""Loader for the "Other stars" tab (owner D): Kepler long-cadence SAP light curves of ANY star.

core.data is written for KOI-54 only (its target, t0 and cache files are fixed), so this is a small generic
copy of core.data.load_raw_sap() for the Kepler part: same columns, same time conversion, no cleaning here
(the pipeline cleans with module profile's filters F1-F4, like modules A, B and C do).

  resolve("KOI-51")  -> KIC number (MAST name lookup once, then cache/explore/targets.json)
  load_raw(kic)      -> raw table, cached in cache/explore/<KIC>/raw.parquet (second call is offline)

Errors are explicit, so the app can say what went wrong:
  MastUnavailable  MAST (the NASA archive) could not be reached
  NoKeplerData     MAST answered, but Kepler never observed this star in long cadence
"""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from core.data import bkjd_to_bjd

CACHE = Path(__file__).resolve().parents[2] / "cache"     # git-ignored; FITS go to cache/mastDownload (shared)
EXPLORE = CACHE / "explore"
NAMES_FILE = EXPLORE / "targets.json"                       # "KOI-51" -> 6056992, so a repeat needs no network
COLUMNS = ["time_bjd", "flux", "flux_err", "pdcsap_flux", "pdcsap_flux_err",
           "mission", "segment", "cadence_min", "quality"]


class MastUnavailable(RuntimeError):
    """The archive did not answer (no internet, MAST down, timeout)."""


class NoKeplerData(RuntimeError):
    """The archive answered, but has no Kepler long-cadence light curve for this target."""


def normalise_query(text):
    """'  koi 51 ' -> 'KOI-51', 'kic8112039' -> 'KIC 8112039', '8112039' -> 'KIC 8112039', 'tic 123' -> 'TIC 123'.
    Anything else (a star name such as 'HD 187091') is passed on as typed, spaces trimmed."""
    text = " ".join(str(text).split())
    if text.isdigit():
        return f"KIC {int(text)}"
    m = re.fullmatch(r"(?i)(koi|kic|tic)[\s-]*(\d+)", text)
    if m is None:
        return text
    kind, number = m.group(1).upper(), int(m.group(2))
    return f"KOI-{number}" if kind == "KOI" else f"{kind} {number}"


def _search(query):
    """Kepler long-cadence (exptime 1800 s) light curves made by the Kepler pipeline for `query`."""
    import lightkurve as lk
    try:
        return lk.search_lightcurve(query, mission="Kepler", author="Kepler", exptime=1800)
    except Exception as exc:  # noqa: BLE001 — requests, astroquery and name-resolver errors all mean "no answer"
        raise MastUnavailable(f"MAST search for {query!r} failed: {type(exc).__name__}: {exc}") from exc


def _kic_of(search):
    """KIC number of the first target in a search result ('kplr006056992' -> 6056992)."""
    return int(str(search.target_name[0]).replace("kplr", ""))


def _read_names():
    return json.loads(NAMES_FILE.read_text()) if NAMES_FILE.exists() else {}


def resolve(query):
    """KIC number for a typed target. 'KIC n' needs no network; KOI, TIC and names are looked up on MAST once
    and remembered in cache/explore/targets.json."""
    query = normalise_query(query)
    if not query:
        raise ValueError("empty target name")
    if query.startswith("KIC "):
        return int(query[4:])
    names = _read_names()
    if query in names:
        return names[query]
    search = _search(query)
    if len(search) == 0:
        raise NoKeplerData(f"MAST has no Kepler long-cadence light curve for {query!r} "
                           "(not in the Kepler field, or the name is not known to MAST)")
    kic = _kic_of(search)
    EXPLORE.mkdir(parents=True, exist_ok=True)
    NAMES_FILE.write_text(json.dumps({**names, query: kic}, indent=2))
    return kic


def cache_file(kic):
    return EXPLORE / str(int(kic)) / "raw.parquet"


def load_raw(kic):
    """All Kepler long-cadence quarters of KIC `kic`, exactly as in the files: every row, NO quality mask
    (quality_bitmask="none"; the pipeline applies filter F2 itself), NO outlier removal, NO normalisation.

    flux = SAP_FLUX: the plain sum of the pixels around the star (like modules A, B, C); PDCSAP (NASA's
    corrected flux) is kept in pdcsap_flux for comparison only. Time in BJD (BKJD + 2454833).
    Columns: COLUMNS. Cached in cache/explore/<KIC>/raw.parquet.
    """
    out = cache_file(kic)
    if out.exists():
        return pd.read_parquet(out)

    target = f"KIC {int(kic)}"
    search = _search(target)
    if len(search) == 0:
        raise NoKeplerData(f"MAST has no Kepler long-cadence light curve for {target}")
    search = search[search.target_name == search.target_name[0]]  # a cone search may catch a neighbour
    try:
        lcs = search.download_all(download_dir=str(CACHE), quality_bitmask="none", flux_column="sap_flux")
    except Exception as exc:  # noqa: BLE001 — a broken download is the same "no answer" for the user
        raise MastUnavailable(f"download of {target} failed: {type(exc).__name__}: {exc}") from exc

    parts = []
    for lc in lcs:
        t = np.asarray(lc.time.value, float)
        parts.append(pd.DataFrame({
            "time_bjd": bkjd_to_bjd(t),
            "flux": np.asarray(lc.flux.value, float), "flux_err": np.asarray(lc.flux_err.value, float),
            "pdcsap_flux": np.asarray(lc["pdcsap_flux"].value, float),
            "pdcsap_flux_err": np.asarray(lc["pdcsap_flux_err"].value, float),
            "mission": "Kepler", "segment": int(lc.meta["QUARTER"]),
            "cadence_min": round(float(np.nanmedian(np.diff(t))) * 1440, 1),
            "quality": np.asarray(lc.quality.value, int)}))
    df = pd.concat(parts, ignore_index=True).sort_values("time_bjd", ignore_index=True)[COLUMNS]
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out)
    return df
