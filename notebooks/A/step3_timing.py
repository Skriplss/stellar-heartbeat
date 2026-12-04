"""Task A, step 3: which parabola window gives the steadiest times? Window re-centred until it stops moving.
Run from the repo root:  python -m notebooks.A.step3_timing
"""
import numpy as np

from core import catalog, data, stats

df = data.load_all()
P, T0 = catalog.PERIOD, catalog.EPHEMERIS["t0"]
d = data.detrend(df, P, T0)
for half in (0.15, 0.25, 0.4, 0.5, 0.6):
    ns, ts, ms = [], [], []
    for mission, m in d.groupby("mission"):
        t, f = m.time_bjd.values, m.flux.values
        for n in range(0, 140):
            tc = T0 + n * P
            w = np.abs(t - tc) < 1.0
            if w.sum() < 10:
                continue
            tm = t[w][np.argmax(f[w])]
            for _ in range(20):
                s = np.abs(t - tm) <= half
                if s.sum() < 5:
                    tm = np.nan
                    break
                a, b, c = np.polyfit(t[s] - tm, f[s], 2)
                new = tm - b / (2 * a)
                if a >= 0 or abs(new - tm) > half:
                    tm = np.nan
                    break
                tm = new
            s = np.abs(t - tm) <= half
            step = np.median(np.diff(t[w]))
            if np.isfinite(tm) and s.sum() * step > 0.8 * 2 * half:
                ns.append(n); ts.append(tm); ms.append(mission)
    ns, ts, ms = map(np.array, (ns, ts, ms))
    k = ms == "Kepler"
    for lab, sel in (("Kepler", k), ("K+T", k | ~k)):
        c, cov = np.polyfit(ns[sel], ts[sel], 1, cov=True)
        oc = (ts[sel] - np.polyval(c, ns[sel])) * 24
        print(f"half {half} {lab:7s} N={sel.sum()} P={c[0]:.6f}+-{cov[0,0]**.5:.6f} t0={c[1]:.4f} "
              f"std {oc.std():.3f} h mad {stats.mad_sigma(oc):.3f} h max {np.abs(oc).max():.2f} h at n={ns[sel][np.abs(oc).argmax()]}")
    ck = np.polyfit(ns[k], ts[k], 1)
    print("   TESS minus Kepler-only prediction (h):", {int(n): round((t - np.polyval(ck, n)) * 24, 2) for n, t in zip(ns[~k], ts[~k])})
