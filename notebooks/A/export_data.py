"""Task A: two data sets of KOI-54 (Kepler + TESS), "dirty" (no filters) and "clean" (filters of module B).

Source: core.data.load_raw_sap() (raw SAP, not PDCSAP). Filters: modules/profile/filters.py, only imported.
Writes cache/period_raw.csv and cache/period_clean.csv and prints how many points each filter step removed.
Run from the repo root:  python -m notebooks.A.export_data
"""
import numpy as np
import pandas as pd

from core import catalog, data, stats
from modules.profile import filters

QUIET = (0.2, 0.4)    # |phase| range of the quiet level of the dirty set (as raw_overlay in modules/period)


def flare_number(t, period, t0):
    """Number n of the nearest brightening (n = 0 at t0); same formula as filters.flare_windows()."""
    return np.floor((t - t0) / period + 0.5).astype(int)


def dirty_set(raw, period, t0):
    """Every raw row, no filter at all. above_quiet_pct = flux / median of the same orbit at
    0.2 <= |phase| <= 0.4, minus 1, in %. NaN where the flux is NaN or the orbit has no quiet points."""
    df = raw.copy()
    df["phase"] = stats.fold(df.time_bjd.values, period, t0)
    df["n"] = flare_number(df.time_bjd.values, period, t0)
    quiet = (np.abs(df.phase) >= QUIET[0]) & (np.abs(df.phase) <= QUIET[1]) & np.isfinite(df.flux)
    level = df[quiet].groupby(["mission", "n"]).flux.median().rename("quiet_level")
    df = df.join(level, on=["mission", "n"])
    df["above_quiet_pct"] = (df.flux / df.quiet_level - 1) * 100
    return df.drop(columns="quiet_level")


def clean_set(raw, period, t0):
    """filters.clean_sap(): F1-F6 in order. Flux is already divided by the drift line, quiet level = 1."""
    clean, report = filters.clean_sap(raw, period, t0)
    clean = clean.copy()
    clean["phase"] = stats.fold(clean.time_bjd.values, period, t0)
    clean["n"] = flare_number(clean.time_bjd.values, period, t0)
    clean["above_quiet_pct"] = (clean.flux - 1) * 100
    return clean, report


def main():
    raw = data.load_raw_sap()
    period, t0 = catalog.EPHEMERIS["period"], catalog.EPHEMERIS["t0"]   # read after loading: t0 is filled in
    print(f"Ephemeris: P = {period} d, t0 = {t0} BJD\n")

    dirty = dirty_set(raw, period, t0)
    clean, report = clean_set(raw, period, t0)
    dirty.to_csv(data.CACHE / "period_raw.csv", index=False)
    clean.to_csv(data.CACHE / "period_clean.csv", index=False)
    print(f"Saved {data.CACHE / 'period_raw.csv'} ({len(dirty)} rows)")
    print(f"Saved {data.CACHE / 'period_clean.csv'} ({len(clean)} rows)\n")

    for mission in dict.fromkeys(raw.mission):
        print(f"--- {mission} ---")
        for _, row in report.iterrows():
            print(f"  {row['krok']:<38} removed {row[f'{mission}: odstránené']:>7}"
                  f"   left {row[f'{mission}: zostáva']:>7}")
        in_windows = dirty[(dirty.mission == mission) & (np.abs(dirty.phase) < filters.FLARE)]
        total = in_windows.n.nunique()
        kept = clean[clean.mission == mission].n.nunique()
        print(f"  brightenings: {kept} of {total} kept (windows |phase| < {filters.FLARE} with any raw row)\n")


if __name__ == "__main__":
    main()
