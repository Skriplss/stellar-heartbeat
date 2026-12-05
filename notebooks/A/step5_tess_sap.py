"""Task A, step 5: TESS amplitude from the raw aperture flux (SAP), and the whole module on SAP data.

The FITS files already in cache/ are cleaned in the same way as core.data does it. Nothing is written to cache/.
Run from the repo root:  python -m notebooks.A.step5_tess_sap
"""
import numpy as np
import pandas as pd
from astropy.io import fits
from lightkurve.utils import TessQualityFlags

from core import catalog, data, stats
from modules.period.analysis import analyze, find_brightenings
from notebooks.A.step4_sap import load_kepler_column

P = catalog.PERIOD


def load_tess_column(column, t0):
    """TESS light curve from one flux column, same table format as core.data.load_tess()."""
    parts = []
    for path in sorted(data.CACHE.rglob("*tess*.fits")):
        with fits.open(path) as hdus:
            tab, sector = hdus[1].data, hdus[0].header["SECTOR"]
            if column not in tab.names or column + "_ERR" not in tab.names:
                print(f"sector {sector}: no {column} in {path.name}, skipped")
                continue
            t, f, e = data._clean_segment(*(np.array(tab[c], float) for c in ("TIME", column, column + "_ERR")),
                                          np.array(tab["QUALITY"], int), TessQualityFlags.DEFAULT_BITMASK)
        parts.append(pd.DataFrame({"time_bjd": data.btjd_to_bjd(t), "flux": f, "flux_err": e, "mission": "TESS",
                                   "segment": sector, "cadence_min": round(np.median(np.diff(t)) * 1440, 1)}))
    df = pd.concat(parts, ignore_index=True).sort_values("time_bjd", ignore_index=True)
    return data._remove_outliers_and_normalise(df, P, t0)[data.COLUMNS]


if __name__ == "__main__":
    now = data.load_all()
    t0 = catalog.EPHEMERIS["t0"]
    kepler_sap, tess_sap = load_kepler_column("SAP_FLUX", t0), load_tess_column("SAP_FLUX", t0)
    cases = {"now (PDCSAP)": now,
             "Kepler SAP + TESS PDCSAP": pd.concat([kepler_sap, now[now.mission == "TESS"]], ignore_index=True),
             "Kepler SAP + TESS SAP": pd.concat([kepler_sap, tess_sap], ignore_index=True)}
    for name, lc in cases.items():
        res = analyze(lc, {"period": P, "t0": t0})
        r = {k: v[0] for k, v in res.numbers.items()}
        ev = find_brightenings(data.detrend(lc, P, t0), P, t0)
        s = ev[ev.mission == "TESS"]
        oc = (s.time - r["t0"] - s.n * r["period"]) * 24
        print(f"\n{name}\n    P = {r['period']:.6f} +- {r['period_err']:.6f} d (Kepler alone {r['period_kepler']:.6f} "
              f"+- {r['period_err_kepler']:.6f}), checks {[c.ok for c in res.checks]}\n"
              f"    amplitude: Kepler {r['amplitude_kepler'] * 100:.3f} %, TESS {r['amplitude_tess'] * 100:.3f} %")
        for e, d in zip(s.itertuples(), oc):
            print(f"    TESS n={e.n}: amplitude {e.amplitude * 100:.3f} %, O-C {d:+.2f} h, used {e.used}")
    print("\n" + res.explain)

    # How much does the TESS SAP amplitude depend on the way the trend is removed?
    print("\nTESS SAP amplitude (%) for different trend polynomials")
    for degree in (0, 1, 2, 3):
        ev = find_brightenings(data.detrend(tess_sap, P, t0, max_degree=degree), P, t0)
        print(f"    max degree {degree}:", {e.n: round(e.amplitude * 100, 3) for e in ev.itertuples()})
