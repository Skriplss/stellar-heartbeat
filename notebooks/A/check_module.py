"""Task A: does the module return what was put into synthetic data? Does the TESS cadence matter?
Run from the repo root:  python -m notebooks.A.check_module
"""
import numpy as np

from core import catalog, data, synthetic
from modules.period.analysis import analyze, find_brightenings, fit_maximum

for seed, period in ((0, 41.805), (1, 41.805), (2, 41.79)):
    df, truth = synthetic.make_koi54_like(seed=seed, period=period)
    r = analyze(df, {"period": 41.805, "t0": truth["t0"]}).numbers
    pull = (r["period"][0] - period) / r["period_err"][0]
    print(f"synthetic, true P {period}: {r['period'][0]:.6f} +- {r['period_err'][0]:.6f} ({pull:+.1f} sigma), "
          f"comb {r['period_periodogram'][0]:.3f}, amplitude {r['amplitude'][0]:.5f} (put in {truth['amplitude']})")

P, T0 = catalog.PERIOD, catalog.EPHEMERIS["t0"] or (data.load_kepler(), catalog.EPHEMERIS["t0"])[1]
d = data.detrend(data.load_all(), P, T0)
ev = find_brightenings(d, P, T0)
print(ev[(ev.mission == "TESS") | ~ev.used].to_string())
for e in ev[ev.mission == "TESS"].itertuples():       # average TESS points into 30 min bins and time again
    s = d[(d.mission == "TESS") & (np.abs(d.time_bjd - e.time) < 1.5)]
    b = s.groupby(np.floor(s.time_bjd * 48))[["time_bjd", "flux"]].mean()
    tm, _, h = fit_maximum(b.time_bjd.values, b.flux.values, e.time)
    print(f"n={e.n}: 30-min bins shift time by {(tm - e.time) * 24:+.3f} h, height by {(h - e.height) * 1e6:+.0f} ppm")
