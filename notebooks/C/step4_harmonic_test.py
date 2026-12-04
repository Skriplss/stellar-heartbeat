"""Task C, step 4: are the oscillations EXACTLY at orbital harmonics, and could that be chance?

Run: python -m notebooks.C.step4_harmonic_test   (runs steps 1-3 first, ~1-2 min)
Plan:
  1. fit ALL frequencies from step 3 together (better frequencies + an error for each)
  2. final S/N of every mode, against the noise of what is left after removing ALL modes
  3. n = f / f_orb; harmonic test as in the task: |n - round(n)| < dn = 1 / (T f_orb)
     (the frequency resolution in harmonics); plus a stricter test with the fitted errors
  4. how many hits would random frequencies give? (binomial probability)
  5. bonus (notebook only, it is A's territory): the orbital period that makes the harmonics integer

Output for the module: the DataFrame `modes` (one row per oscillation).
"""
# %% Inputs
import numpy as np
import pandas as pd
import plotly.graph_objects as go   # draft scatter plot; for the module this goes into a table instead
from scipy.optimize import curve_fit
from scipy.stats import binom, poisson

from core import catalog, plotting, stats
from notebooks.C.step1_remove_brightening import F_ORB, PERIOD, resid, t
from notebooks.C.step2_periodogram import amplitude_spectrum
from notebooks.C.step3_prewhitening import SN_STOP, T_MID, T_SPAN, noise_curve, table

PERIOD_ERR = 0.0003     # d, Welsh et al. 2011, Table 2: P = 41.8050 +- 0.0003 d
N_SIGMA = 3             # strict test: within 3 sigma of an integer
N_MIN = 30              # below n = 30: leftovers of the brightening and slow drift (task, "Traps")
SN_STRONG = 7           # the catalog counts modes with S/N > 7 (Welsh et al. 2011, abstract)
OUTLIER_CUT = 5         # points further than 5 MAD sigma from the full model are dropped

# %% 1. All frequencies fitted together
# Leftovers (same frequency as an earlier mode) are dropped: two identical frequencies in one fit
# cannot be told apart and make the fit unstable.
modes = table[~table.leftover].reset_index(drop=True)[["f"]].copy()
K = len(modes)


def many_sinusoids(time, *p):
    """p = [c, f_1, a_1, b_1, f_2, a_2, b_2, ...]: sum of K sinusoids + a constant."""
    out = np.full_like(time, p[0])
    for k in range(K):
        f, a, b = p[1 + 3 * k: 4 + 3 * k]
        x = 2 * np.pi * f * (time - T_MID)
        out += a * np.sin(x) + b * np.cos(x)
    return out


def jacobian(time, *p):
    """Derivatives of the model with respect to every parameter (exact formulas, faster than numeric):
    d/da = sin x,  d/db = cos x,  d/df = 2 pi (t - T_MID) (a cos x - b sin x)."""
    J = np.empty((time.size, len(p)))
    J[:, 0] = 1.0
    dt = time - T_MID
    for k in range(K):
        f, a, b = p[1 + 3 * k: 4 + 3 * k]
        x = 2 * np.pi * f * dt
        s, c = np.sin(x), np.cos(x)
        J[:, 1 + 3 * k] = 2 * np.pi * dt * (a * c - b * s)
        J[:, 2 + 3 * k] = s
        J[:, 3 + 3 * k] = c
    return J


def start_values(time, y, freqs):
    """a and b are not stored by step 3, so they come from one linear fit at fixed frequencies."""
    cols = [np.ones_like(time)]
    for f in freqs:
        x = 2 * np.pi * f * (time - T_MID)
        cols += [np.sin(x), np.cos(x)]
    coef, *_ = np.linalg.lstsq(np.column_stack(cols), y, rcond=None)
    p0 = [coef[0]]
    for k, f in enumerate(freqs):
        p0 += [f, coef[1 + 2 * k], coef[2 + 2 * k]]
    return p0


popt, _ = curve_fit(many_sinusoids, t, resid, p0=start_values(t, resid, modes.f), jac=jacobian)
left = resid - many_sinusoids(t, *popt)
print(f"{K} sinusoids fitted together; scatter left: std {np.std(left) * 1e6:.0f} ppm, "
      f"MAD sigma {stats.mad_sigma(left) * 1e6:.0f} ppm")

# Outliers. std >> MAD sigma: a few whole periastron passages (orbits 1-2 in Q2, orbit 33 in Q16)
# are off by ~1000-2000 ppm, probably light of the saturated star leaking out of the aperture.
# core.data keeps points near the brightening on purpose, so we drop them here, by MAD
# (CLAUDE.md: by MAD, not by hand), and fit again. Otherwise every error bar is ~2.6x too large.
keep = np.abs(left) < OUTLIER_CUT * stats.mad_sigma(left)
print(f"dropped {int((~keep).sum())} points beyond {OUTLIER_CUT} MAD sigma ({(~keep).mean():.1%})")
t_fit, y_fit = t[keep], resid[keep]
popt, pcov = curve_fit(many_sinusoids, t_fit, y_fit, p0=popt, jac=jacobian)
perr = np.sqrt(np.diag(pcov))
left = y_fit - many_sinusoids(t_fit, *popt)
print(f"after refit: std {np.std(left) * 1e6:.0f} ppm, MAD sigma {stats.mad_sigma(left) * 1e6:.0f} ppm")

modes["f"] = popt[1::3]
modes["f_err"] = perr[1::3]
modes["a"] = popt[2::3]                                # sin and cos parts: a sin x + b cos x
modes["b"] = popt[3::3]
modes["amp"] = np.hypot(modes.a, modes.b)              # fraction; x 1e6 for ppm

# Cross-check of the frequency error with the textbook formula (Montgomery & O'Donoghue 1999):
#   sigma_f = sqrt(6) * sigma_noise / (pi * sqrt(N) * A * T)
# Stronger mode or longer data -> sharper frequency.
f_err_mo = np.sqrt(6) * np.std(left) / (np.pi * np.sqrt(t_fit.size) * modes.amp * T_SPAN)
print(f"frequency error, fit / formula: median ratio {np.median(modes.f_err / f_err_mo):.2f}")

# %% 2. Final S/N
# In step 3 the noise around a mode was measured while the WEAKER modes were still in the data,
# so near other modes it came out too high. The standard way (Breger et al. 1993): noise = mean
# amplitude of the spectrum of what is left after removing ALL modes, within +-1 1/d.
freq_left, amp_left = amplitude_spectrum(t_fit, left)
noise_left = noise_curve(freq_left, amp_left)
modes["noise"] = np.interp(modes.f, freq_left, noise_left)
modes["sn"] = modes.amp / modes.noise
# A mode whose final S/N fell below the step-3 threshold (4) is not a detection: it was noise, or a
# "shadow" that only looked significant while the stronger modes were still in the data.
modes["detected"] = modes.sn >= SN_STOP
print(f"final S/N < {SN_STOP}: {int((~modes.detected).sum())} of {K} peaks are not detections after all")

# %% 3. n and the harmonic test
# n = f * P. Its error has two parts, added in quadrature:
#   from the frequency:  sigma_f * P
#   from the period:     f * sigma_P   (= n * sigma_P / P: grows with n!)
# For n = 90 the second part dominates: we know the frequencies better than the catalog period.
modes["n"] = modes.f * PERIOD
modes["n_off"] = modes.n - modes.n.round()             # distance to the nearest integer
modes["n_err"] = np.hypot(modes.f_err * PERIOD, modes.f * PERIOD_ERR)

# Main test (task C): closer to an integer than the frequency resolution dn = 1 / (T f_orb).
# Two frequencies closer than 1/T cannot be told apart in data of length T, so "within dn of an
# integer" means "as integer as our data can tell".
DN = 1 / (T_SPAN * F_ORB)
modes["harmonic"] = np.abs(modes.n_off) < DN
# Strict test: within 3 of its own errors. Only the strong, sharp modes can pass or fail it clearly.
modes["harmonic_strict"] = np.abs(modes.n_off) < N_SIGMA * modes.n_err
modes["low_n"] = modes.n < N_MIN
modes["period_h"] = 24 / modes.f                       # oscillation period, hours
modes = modes.sort_values("amp", ascending=False).reset_index(drop=True)
modes.index = np.arange(1, K + 1)

print(f"\nData span T = {T_SPAN:.0f} d -> resolution dn = 1/(T f_orb) = {DN:.4f} harmonics "
      f"(Welsh et al. had 322 d -> {PERIOD / 322:.3f})")
show = pd.DataFrame({
    "f (1/d)": modes.f.round(5), "n": modes.n.round(4), "n - round(n)": modes.n_off.round(4),
    "sigma_n": modes.n_err.round(4), "P (h)": modes.period_h.round(2),
    "amplitude (ppm)": (modes.amp * 1e6).round(1), "S/N": modes.sn.round(1),
    "harmonic": modes.harmonic, "strict": modes.harmonic_strict, "n < 30": modes.low_n,
    "detected": modes.detected,
})
print(show.to_string())

# The modes that count: detected, and above the zone of brightening leftovers.
clean = modes[modes.detected & ~modes.low_n]
strong = clean[clean.sn >= SN_STRONG]
print(f"\n{'':24s} {'modes':>6s} {'harmonic (dn)':>14s} {'strict (3 sigma)':>17s}")
for name, group in [("all, n >= 30", clean), (f"S/N >= {SN_STRONG}, n >= 30", strong),
                    (f"S/N >= {SN_STRONG}, all n", modes[modes.sn >= SN_STRONG])]:
    print(f"{name:24s} {len(group):6d} {int(group.harmonic.sum()):14d} "
          f"{int(group.harmonic_strict.sum()):17d}")

# %% 4. Could it be chance?
# A random frequency lands within +-w of an integer with probability 2w (w in harmonics, w < 0.5).
# Main test: w = dn for every mode, so the number of lucky hits among N modes is binomial(N, 2 dn).
# Strict test: w = 3 sigma_n differs from mode to mode; the number of lucky hits is then a sum of
# rare independent events, and that is very close to a Poisson distribution with the same mean.
print()
for name, group in [("all, n >= 30", clean), (f"S/N >= {SN_STRONG}, n >= 30", strong)]:
    N = len(group)
    hits = int(group.harmonic.sum())
    p_value = binom.sf(hits - 1, N, 2 * DN)            # P(at least `hits` by luck)
    print(f"{name:20s} dn test:     by chance expect {N * 2 * DN:5.2f} of {N}, found {hits:2d}; "
          f"P(>= {hits} by chance) = {p_value:.1e}")
    hits_s = int(group.harmonic_strict.sum())
    expected_s = np.clip(2 * N_SIGMA * group.n_err, 0, 1).sum()
    p_value_s = poisson.sf(hits_s - 1, expected_s)
    print(f"{'':20s} strict test: by chance expect {expected_s:5.2f} of {N}, found {hits_s:2d}; "
          f"P(>= {hits_s} by chance) = {p_value_s:.1e}")

# %% Main pair: the 90th and 91st harmonics
m1, m2 = modes.loc[1], modes.loc[2]                    # the two strongest modes
if m1.f > m2.f:
    m1, m2 = m2, m1                                    # f1 < f2, as in the catalog
for name, m, cat in [("f1", m1, catalog.F1), ("f2", m2, catalog.F2)]:
    print(f"{name} = {m.f:.6f} ± {m.f_err:.1e} 1/d (catalog {cat}), n = {m.n:.4f} ± {m.n_err:.4f}, "
          f"A = {m.amp * 1e6:.0f} ppm, P = {m.period_h:.2f} h")

# %% 5. Bonus (stays in the notebook): the period that makes the harmonics integer
# If the modes are exact harmonics, f_k = n_k / P for integer n_k. Then P = n_k / f_k for each, and
# the best single P is the weighted mean of the P_k = n_k / f_k. Error of each: sigma_Pk = P sigma_f / f,
# so its weight is f^2 / (P sigma_f)^2, and the weighted mean becomes
#   P = sum(w n f) / sum(w f^2),   sigma_P = P / sqrt(sum(w f^2)),   w = 1 / sigma_f^2.
# The fitted sigma_f assume white noise. If the P_k scatter more than their errors allow
# (reduced chi^2 > 1), the error is scaled up by sqrt(chi^2_red): an honest error, not a formal one.
h = strong[strong.harmonic]
n_int = h.n.round()
w = 1 / h.f_err ** 2
P_harm = np.sum(w * n_int * h.f) / np.sum(w * h.f ** 2)
P_harm_err = P_harm / np.sqrt(np.sum(w * h.f ** 2))
chi2_red = np.sum(((n_int / h.f - P_harm) / (P_harm * h.f_err / h.f)) ** 2) / max(len(h) - 1, 1)
P_harm_err *= np.sqrt(max(chi2_red, 1))
print(f"\nperiod from the harmonics: P = {P_harm:.5f} ± {P_harm_err:.5f} d "
      f"(catalog {PERIOD} ± {PERIOD_ERR} d, from {len(h)} modes, reduced chi^2 = {chi2_red:.1f})")

# %% Figure: distance to the nearest integer (draft; in the module the table above is the figure)
fig = go.Figure()
for is_h, colour, label in [(True, plotting.COLORS["Kepler"], "harmonic (within dn)"),
                            (False, plotting.COLORS["TESS"], "not a harmonic")]:
    part = clean[clean.harmonic == is_h]
    fig.add_trace(go.Scatter(
        x=part.n, y=part.n_off, error_y=dict(array=N_SIGMA * part.n_err, thickness=1, width=0),
        mode="markers", name=label,
        marker=dict(size=6 + 20 * np.sqrt(part.amp / clean.amp.max()), color=colour),
        hovertemplate="n = %{x:.4f}<br>off = %{y:.4f}"))
fig.add_hline(y=0, line=dict(color="#888888", width=1))
for y in (-DN, DN):
    fig.add_hline(y=y, line=dict(color="#888888", width=1, dash="dot"))
fig.add_annotation(x=clean.n.max(), y=DN, text="± resolution dn", showarrow=False, yshift=10,
                   xanchor="right")
fig.update_layout(title="How far each oscillation is from an integer harmonic (marker size = amplitude)",
                  xaxis_title="f / f_orb (orbital harmonic number)",
                  yaxis_title="n − nearest integer (harmonics)")
for n in (90, 91):
    fig.add_annotation(x=n, y=0, text=str(n), showarrow=True, ay=-30)

if __name__ == "__main__":
    fig.show()
