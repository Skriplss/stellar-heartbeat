"""Task A, step 1: find the brightenings, measure the period (O - C) and the amplitude.
Run from the repo root:  python -m notebooks.A.step1_period         (synthetic data)
                         python -m notebooks.A.step1_period real    (Kepler, after scripts.prefetch)
"""
import sys

import numpy as np

from core import catalog, data, stats, synthetic

P_CAT = catalog.PERIOD  # used only to detrend and to number the cycles

if "real" in sys.argv:
    df = data.load_kepler()
    t0_guess, truth = catalog.EPHEMERIS["t0"], None
else:
    df, truth = synthetic.make_koi54_like()
    t0_guess = truth["t0"]

d = data.detrend(df, P_CAT, t0_guess)
t, f = d.time_bjd.values, d.flux.values

# 1. candidates: at least 3 points in a row above 3 sigma
runs = stats.find_runs(stats.zscore(f), k=3, n=3)

# 2. keep the highest candidate of every orbital cycle, only near the expected time
best = {}
for a, b in runs:
    i = a + np.argmax(f[a:b + 1])
    n = int(np.round((t[i] - t0_guess) / P_CAT))
    if abs(t[i] - t0_guess - n * P_CAT) < 1.0 and (n not in best or f[i] > f[best[n]]):
        best[n] = i

# 3. time and height of each maximum: parabola through the points within +-0.15 d
HALF = 0.15
cycles, times, amps, dropped = [], [], [], []
for n, i in sorted(best.items()):
    win = np.abs(t - t[i]) <= HALF
    x, y = t[win] - t[i], f[win]
    full = win.sum() >= 0.8 * 2 * HALF / (29.4 / 1440)
    a, b, c = np.polyfit(x, y, 2) if full else (0, 0, 0)
    if not full or a >= 0 or abs(-b / (2 * a)) > HALF:
        dropped.append(n)  # gap or no clear maximum
        continue
    ph = stats.fold(t, P_CAT, t0_guess)
    quiet = (np.abs(t - t[i]) < 0.5 * P_CAT) & (np.abs(ph) >= 0.2) & (np.abs(ph) <= 0.4)
    if not quiet.any():
        dropped.append(n)
        continue
    cycles.append(n)
    times.append(t[i] - b / (2 * a))
    amps.append(c - b**2 / (4 * a) - np.median(f[quiet]))
cycles, times, amps = map(np.array, (cycles, times, amps))

# 4. straight line t_n = t0 + n * P
coef, cov = np.polyfit(cycles, times, 1, cov=True)
period, t0 = coef
period_err = np.sqrt(cov[0, 0])
oc = times - np.polyval(coef, cycles)

print(f"brightenings used: {len(cycles)}, dropped: {len(dropped)}")
print(f"period    = {period:.6f} +- {period_err:.6f} d   (catalog {P_CAT})")
print(f"t0        = BJD {t0:.4f}")
print(f"O-C       : typical scatter {stats.mad_sigma(oc) * 24:.2f} h")
print(f"amplitude = {np.median(amps) * 100:.3f} %  (scatter {stats.mad_sigma(amps) * 100:.3f} %, catalog ~0.7 %)")
if truth:
    print(f"put into synthetic data: period {truth['period']} d, amplitude {truth['amplitude'] * 100} %")
