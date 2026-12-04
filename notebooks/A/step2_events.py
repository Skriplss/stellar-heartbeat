"""Task A, step 2: look at every expected brightening in Kepler and TESS, one line each.
Run from the repo root:  python -m notebooks.A.step2_events
"""
import numpy as np

from core import catalog, data, stats

df = data.load_all()
P, T0 = catalog.PERIOD, catalog.EPHEMERIS["t0"]
d = data.detrend(df, P, T0)
for mission, m in d.groupby("mission"):
    t, f = m.time_bjd.values, m.flux.values
    ph = stats.fold(t, P, T0)
    print(mission, "sigma", stats.mad_sigma(f), "n runs", len(stats.find_runs(stats.zscore(f), 3, 3)))
    for n in range(int(np.round((t[0] - T0) / P)), int(np.round((t[-1] - T0) / P)) + 1):
        tc = T0 + n * P
        w = np.abs(t - tc) < 1.0
        q = (np.abs(t - tc) < P / 2) & (np.abs(ph) >= 0.2) & (np.abs(ph) <= 0.4)
        if w.sum() < 3:
            print(n, "no data")
            continue
        step = np.median(np.diff(t[w]))
        i = np.flatnonzero(w)[np.argmax(f[w])]
        row = [f"{n:4d} seg {m.segment.values[i]:3d} cover {w.sum() * step / 2:4.2f} quiet {q.sum():5d}"]
        for half in (0.15, 0.25, 0.4):
            s = np.abs(t - t[i]) <= half
            a, b, c = np.polyfit(t[s] - t[i], f[s], 2)
            tm = t[i] - b / (2 * a)
            level = np.median(f[q]) if q.any() else np.nan
            row.append(f"| {half}: {(tm - tc) * 24:6.2f} h {(c - b*b/(4*a) - level) * 100:6.3f} %")
        print(*row)
