"""Task A, step 1: measure the orbital period from the times of the brightenings.

Run from the repo root:
    python -m notebooks.A.step1_period synthetic    fake data, the true period is known
    python -m notebooks.A.step1_period real         Kepler and TESS, raw SAP flux
"""
import sys

import numpy as np
import plotly.graph_objects as go

from core import catalog, data, plotting, stats, synthetic
from modules.period.analysis import load_sap

HALF = 0.4      # d, the parabola is fitted to points within +-HALF of the maximum
SEARCH = 1.0    # d, a brightening must peak this close to the expected time


def fit_maximum(t, f, guess):
    """Time of the maximum and its error (d) from a parabola f = a x^2 + b x + c, x = t - tm.

    The top of a parabola is at x = -b / (2a). We move the window there and fit again until it
    stops moving; then b is about 0 and the error of the top is sigma_b / (2 |a|).
    Returns (time, error, "") or (None, None, reason).
    """
    step = np.median(np.diff(t[np.abs(t - guess) < SEARCH]))   # time between points
    tm = guess
    for _ in range(20):
        win = np.abs(t - tm) <= HALF
        if win.sum() * step < 0.8 * 2 * HALF:                  # under 80% of the window has data
            return None, None, "gap or edge of the data at the maximum"
        (a, b, c), cov = np.polyfit(t[win] - tm, f[win], 2, cov=True)
        shift = -b / (2 * a)
        if a >= 0 or abs(shift) > HALF:
            return None, None, "no clear maximum"
        tm = tm + shift
        if abs(shift) < 1e-5:                                  # about 1 second
            break
    return tm, np.sqrt(cov[1, 1]) / (2 * abs(a)), ""


def find_times(t, f, period, t0):
    """Find the brightenings of one telescope. Returns arrays n, time, error and a list of (n, reason) dropped."""
    # Candidates: at least 3 points in a row above 3 sigma.
    runs = stats.find_runs(stats.zscore(f), k=3, n=3)

    # Small tidal oscillations are candidates too. Keep the highest one of each cycle, near the expected time.
    best = {}
    for start, end in runs:
        i = start + np.argmax(f[start:end + 1])
        n = int(np.round((t[i] - t0) / period))
        if abs(t[i] - t0 - n * period) < SEARCH and (n not in best or f[i] > f[best[n]]):
            best[n] = i

    ns, times, errors, dropped = [], [], [], []
    first, last = np.ceil((t[0] - t0) / period), np.floor((t[-1] - t0) / period)
    for n in range(int(first), int(last) + 1):
        if n not in best:
            if np.any(np.abs(t - t0 - n * period) < SEARCH):
                dropped.append((n, "some data, but no brightening found"))
            else:
                dropped.append((n, "no data at all"))
            continue
        tm, err, reason = fit_maximum(t, f, t[best[n]])
        if tm is None:
            dropped.append((n, reason))
        else:
            ns.append(n)
            times.append(tm)
            errors.append(err)
    return np.array(ns), np.array(times), np.array(errors), dropped


def fit_line(n, time, sigma):
    """Straight line time = t0 + n * P; weight of a point = 1 / sigma. Returns P, error of P, t0."""
    (period, t0), cov = np.polyfit(n, time, 1, w=1 / sigma, cov="unscaled")
    return period, np.sqrt(cov[0, 0]), t0


def print_dropped(name, dropped):
    print(f"{name}: not used {len(dropped)}")
    no_data = [n for n, reason in dropped if reason == "no data at all"]
    if no_data:
        print(f"    n = {no_data}: no data at all")
    for n, reason in dropped:
        if reason != "no data at all":
            print(f"    n = {n}: {reason}")


def main(mode):
    if mode == "synthetic":
        df, truth = synthetic.make_koi54_like()
        t0_guess, true_period = truth["t0"], truth["period"]
    else:
        df = load_sap()     # raw SAP flux, the same data as in the module
        t0_guess, true_period = catalog.EPHEMERIS["t0"], catalog.PERIOD

    # The catalog period is used only to mask the brightenings in detrend() and to number them.
    df = data.detrend(df, catalog.PERIOD, t0_guess)

    found = {}
    for mission in ("Kepler", "TESS"):
        part = df[df.mission == mission]
        if len(part):
            n, time, err, dropped = find_times(part.time_bjd.values, part.flux.values, catalog.PERIOD, t0_guess)
            found[mission] = (n, time, err)
            print(f"{mission}: brightenings used {len(n)}, typical error of one maximum {np.median(err) * 24:.2f} h")
            print_dropped(mission, dropped)

    # --- Kepler alone. The scatter around the line is the error of one time. ---
    n_k, t_k, _ = found["Kepler"]
    p, t0 = np.polyfit(n_k, t_k, 1)
    sigma_k = np.sqrt(np.sum((t_k - t0 - n_k * p) ** 2) / (len(n_k) - 2))   # 2 = fitted numbers, P and t0
    p, p_err, t0 = fit_line(n_k, t_k, np.full(len(n_k), sigma_k))
    print(f"\nKepler scatter around the line: {sigma_k * 24:.2f} h")
    print(f"Kepler alone:  P = {p:.6f} +- {p_err:.6f} d")

    # --- Kepler + TESS, only if we are sure how many cycles passed between them. ---
    if "TESS" in found and len(found["TESS"][0]):
        n_s, t_s, _ = found["TESS"]
        drift = p_err * (n_s.max() - n_k.mean())
        print(f"\nCycle count: the predicted time is uncertain by {drift:.4f} d at n = {n_s.max()}, half a period is {p / 2:.1f} d")
        if drift < 0.01 * p / 2:
            sigma_s = np.sqrt(np.mean((t_s - t0 - n_s * p) ** 2))           # TESS scatter around the Kepler line
            n_all, t_all = np.r_[n_k, n_s], np.r_[t_k, t_s]
            sigma = np.r_[np.full(len(n_k), sigma_k), np.full(len(n_s), sigma_s)]
            p, p_err, t0 = fit_line(n_all, t_all, sigma)
            print(f"The count is unambiguous. TESS scatter: {sigma_s * 24:.2f} h")
            print(f"Kepler + TESS: P = {p:.6f} +- {p_err:.6f} d")
        else:
            print("The count is ambiguous: TESS is not used for the period")

    label = "true period" if mode == "synthetic" else "catalog"
    print(f"\n{label}: {true_period} d, ours minus it = {p - true_period:+.6f} d = {(p - true_period) / p_err:+.1f} of our errors")
    print(f"t0 = BJD {t0:.4f}")

    # --- O - C: observed minus computed time ---
    fig = go.Figure()
    for mission, (n, time, err) in found.items():
        fig.add_trace(go.Scatter(x=n, y=(time - t0 - n * p) * 24, mode="markers", name=mission,
                                 error_y=dict(array=err * 24, thickness=1, width=0),
                                 marker=dict(size=8, color=plotting.COLORS[mission])))
    fig.add_hline(y=0, line=dict(dash="dot", color=plotting.TEXT))
    fig.update_layout(title=f"O − C ({mode}): P = {p:.5f} ± {p_err:.5f} d",
                      xaxis_title="Brightening number n", yaxis_title="Observed − computed time (h)")
    out = f"notebooks/A/oc_{mode}.html"
    fig.write_html(out, include_plotlyjs="cdn")
    print(f"O - C plot: {out}")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("synthetic", "real"):
        sys.exit(__doc__)
    main(sys.argv[1])
