"""Task A, step 4: Kepler raw aperture flux (SAP_FLUX) against the corrected flux (PDCSAP_FLUX).

Both are read from the FITS files already in cache/ and cleaned in the same way as core.data does it,
so the only difference is the flux column. Nothing is written to cache/.
Run from the repo root:  python -m notebooks.A.step4_sap
"""
import numpy as np
import pandas as pd
from astropy.io import fits
from lightkurve.utils import KeplerQualityFlags

from core import catalog, data, stats
from modules.period.analysis import analyze, find_brightenings

P = catalog.PERIOD


def load_kepler_column(column, t0):
    """Kepler light curve from one flux column, same table format as core.data.load_kepler()."""
    parts = []
    for path in sorted(data.CACHE.rglob("kplr*_llc.fits")):
        with fits.open(path) as hdus:
            tab, quarter = hdus[1].data, hdus[0].header["QUARTER"]
            t, f, e = data._clean_segment(*(np.array(tab[c], float) for c in ("TIME", column, column + "_ERR")),
                                          np.array(tab["SAP_QUALITY"], int), KeplerQualityFlags.DEFAULT_BITMASK)
        parts.append(pd.DataFrame({"time_bjd": data.bkjd_to_bjd(t), "flux": f, "flux_err": e,
                                   "mission": "Kepler", "segment": quarter, "cadence_min": 29.4}))
    df = pd.concat(parts, ignore_index=True).sort_values("time_bjd", ignore_index=True)
    return data._remove_outliers_and_normalise(df, P, t0)[data.COLUMNS]


if __name__ == "__main__":
    kepler = data.load_kepler()
    t0 = catalog.EPHEMERIS["t0"]
    table = {}
    for name, lc in (("core.data", kepler), ("PDCSAP", load_kepler_column("PDCSAP_FLUX", t0)),
                     ("SAP", load_kepler_column("SAP_FLUX", t0))):
        r = analyze(lc, {"period": P, "t0": t0}).numbers
        d = data.detrend(lc, P, t0)
        ev = find_brightenings(d, P, t0)
        used = ev[ev.used]
        table[name] = used.set_index("n").amplitude * 100
        oc = (used.time - r["t0"][0] - used.n * r["period"][0]) * 24
        quiet = np.abs(stats.fold(d.time_bjd, P, t0)) > 0.1
        print(f"{name:10s} points {len(lc)}, used {len(used)}, dropped {list(ev.n[~ev.used])}\n"
              f"    P = {r['period'][0]:.6f} +- {r['period_err'][0]:.6f} d, comb {r['period_periodogram'][0]:.3f} d, "
              f"O-C scatter {np.sqrt(np.sum(oc**2) / (len(oc) - 2)):.2f} h\n"
              f"    amplitude median {np.median(used.amplitude) * 100:.3f} %, MAD {stats.mad_sigma(used.amplitude) * 100:.3f} %, "
              f"min {used.amplitude.min() * 100:.3f}, max {used.amplitude.max() * 100:.3f}\n"
              f"    noise of the quiet part: before detrend {stats.mad_sigma(lc.flux[quiet]) * 1e6:.0f} ppm, "
              f"after {stats.mad_sigma(d.flux[quiet]) * 1e6:.0f} ppm")
    print("\nAmplitude of every brightening, %")
    print(pd.DataFrame(table).round(3).to_string())
