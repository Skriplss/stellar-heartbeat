"""Task C, step 5: beats of the two main oscillations (the 90th and 91st harmonics).

Run: python -m notebooks.C.step5_beats   (runs steps 1-4 first, ~1-2 min)

What beats are: two sinusoids with close frequencies f1 and f2 drift in and out of step. When their
crests coincide they add up (loud), half a cycle later they cancel (quiet). The loud-quiet pattern
repeats with the beat period 1 / (f2 - f1). Here f1 = 90 f_orb and f2 = 91 f_orb, so
f2 - f1 = f_orb and the beat period is exactly the orbital period: the pattern repeats once per orbit.

Plan:
  1. beat period 1 / (f2 - f1) against the orbital period, with an error
  2. the same measured independently in each half of the data (an honest error check)
  3. beat amplitude: the largest swing of the two oscillations together
  4. WHEN in the orbit the beats are loudest (relative to periastron)
  5. figure: 3 orbits of data, the two-mode model, its envelope, periastron times
"""
# %% Inputs
import numpy as np
import pandas as pd
import plotly.graph_objects as go   # envelope lines; the module needs a helper in core.plotting for this
from scipy.optimize import curve_fit

from core import catalog, plotting, stats
from notebooks.C.step1_remove_brightening import F_ORB, PERIOD, tp_fit
from notebooks.C.step4_harmonic_test import PERIOD_ERR, T_MID, modes, popt, t_fit, y_fit


def mode_signal(time, m):
    """One oscillation from the step-4 table: a sin x + b cos x, x = 2 pi f (t - T_MID)."""
    x = 2 * np.pi * m.f * (time - T_MID)
    return m.a * np.sin(x) + m.b * np.cos(x)


m1, m2 = modes.loc[1], modes.loc[2]                    # the two strongest modes
if m1.f > m2.f:
    m1, m2 = m2, m1                                    # f1 < f2, as in the catalog
print(f"f1 = {m1.f:.6f} 1/d (n = {m1.n:.4f}), A1 = {m1.amp * 1e6:.0f} ppm")
print(f"f2 = {m2.f:.6f} 1/d (n = {m2.n:.4f}), A2 = {m2.amp * 1e6:.0f} ppm")

# Data with every OTHER oscillation removed: what is left is the two main modes plus noise.
others = popt[0] + sum(mode_signal(t_fit, m) for k, m in modes.iterrows() if k not in (1, 2))
y_two = y_fit - others

# %% 1. Beat period
# P_beat = 1 / df, df = f2 - f1. Error: sigma_df = sqrt(sigma_f1^2 + sigma_f2^2) (independent),
# and from P = 1/df:  sigma_P_beat = sigma_df / df^2.
df_beat = m2.f - m1.f
df_err = np.hypot(m1.f_err, m2.f_err)
P_beat = 1 / df_beat
P_beat_err = df_err / df_beat ** 2
print(f"\nbeat period 1/(f2 - f1) = {P_beat:.4f} ± {P_beat_err:.4f} d "
      f"(orbital {PERIOD} ± {PERIOD_ERR} d), ratio {P_beat / PERIOD:.5f}")
print(f"in harmonics: (f2 - f1) / f_orb = {df_beat / F_ORB:.5f} ± {df_err / F_ORB:.5f} (exact beats = 1)")


# %% 2. The same in each half of the data
# The fitted errors assume white noise. A direct check: measure f1 and f2 in the first and in the
# second half separately. If the two halves disagree by much more than their errors, the errors
# above are too small (or the oscillations slowly change).
def two_sinusoids(time, f1, a1, b1, f2, a2, b2, c):
    x1, x2 = 2 * np.pi * f1 * (time - T_MID), 2 * np.pi * f2 * (time - T_MID)
    return a1 * np.sin(x1) + b1 * np.cos(x1) + a2 * np.sin(x2) + b2 * np.cos(x2) + c


halves = []
t_split = np.median(t_fit)
for name, sel in [("first half", t_fit < t_split), ("second half", t_fit >= t_split)]:
    p, cov = curve_fit(two_sinusoids, t_fit[sel], y_two[sel], p0=[m1.f, m1.a, m1.b, m2.f, m2.a, m2.b, 0])
    err = np.sqrt(np.diag(cov))
    d, d_err = p[3] - p[0], np.hypot(err[0], err[3])
    halves.append({"part": name, "f1": p[0], "f2": p[3], "f2 - f1": d, "err": d_err,
                   "P_beat": 1 / d, "P_beat_err": d_err / d ** 2,
                   "A1 (ppm)": np.hypot(p[1], p[2]) * 1e6, "A2 (ppm)": np.hypot(p[4], p[5]) * 1e6})
halves = pd.DataFrame(halves).set_index("part")
print("\n" + halves.round({"f1": 6, "f2": 6, "f2 - f1": 6, "err": 6, "P_beat": 3, "P_beat_err": 3,
                           "A1 (ppm)": 0, "A2 (ppm)": 0}).to_string())
gap = halves["f2 - f1"].diff().iloc[-1]
gap_err = np.hypot(*halves.err)
print(f"halves differ in f2 - f1 by {gap:.2e} 1/d = {abs(gap) / gap_err:.1f} of their combined error")

# %% 3. Beat amplitude
# Write each mode as A_k sin(x_k + phi_k). The sum of the two is a sinusoid whose amplitude slowly
# changes (the envelope):
#   E(t) = sqrt(A1^2 + A2^2 + 2 A1 A2 cos(dphi(t))),  dphi(t) = 2 pi (f2 - f1)(t - T_MID) + phi2 - phi1
# Loudest when the modes are in step (cos = 1):  E = A1 + A2;  quietest (cos = -1): E = |A1 - A2|.
# The catalog's "~0.1% beat pattern" is the full swing, crest to trough, at the loudest moment:
# 2 (A1 + A2).
phi1, phi2 = np.arctan2(m1.b, m1.a), np.arctan2(m2.b, m2.a)


def envelope(time):
    dphi = 2 * np.pi * df_beat * (time - T_MID) + phi2 - phi1
    return np.sqrt(m1.amp ** 2 + m2.amp ** 2 + 2 * m1.amp * m2.amp * np.cos(dphi))


beat_amplitude = 2 * (m1.amp + m2.amp)                 # fraction, crest to trough
# Error of each amplitude (Montgomery & O'Donoghue 1999): sigma_A = sqrt(2 / N) * sigma_noise.
sigma_noise = np.std(y_two - two_sinusoids(t_fit, m1.f, m1.a, m1.b, m2.f, m2.a, m2.b, 0))
sigma_A = np.sqrt(2 / t_fit.size) * sigma_noise
beat_amplitude_err = 2 * np.hypot(sigma_A, sigma_A)
print(f"\nloudest: A1 + A2 = {(m1.amp + m2.amp) * 1e6:.0f} ppm, quietest: |A1 - A2| = "
      f"{abs(m1.amp - m2.amp) * 1e6:.0f} ppm")
print(f"beat amplitude (crest to trough) 2 (A1 + A2) = {beat_amplitude * 1e6:.0f} ± "
      f"{beat_amplitude_err * 1e6:.1f} ppm = {beat_amplitude:.2%} (catalog ~{catalog.BEAT_AMP:.1%})")
halves["beat amp (ppm)"] = 2 * (halves["A1 (ppm)"] + halves["A2 (ppm)"])
print("the same in each half (ppm):", halves["beat amp (ppm)"].round(0).to_dict(),
      "-> the spread between halves, not the formal error, is the honest uncertainty")

# %% 4. When are the beats loudest?
# The envelope peaks when dphi = 0 (mod 2 pi):  t_loud = T_MID - (phi2 - phi1) / (2 pi df) + k / df.
# Folded with the orbital period and periastron time from step 1, this says where in the orbit
# the loud part of the pattern sits. If the tide drives the modes, this place is fixed in the orbit.
t_loud = T_MID - (phi2 - phi1) / (2 * np.pi * df_beat)
loud_times = t_loud + np.arange(-60, 61) / df_beat     # every loud moment, data span and beyond
loud_times = loud_times[(loud_times > t_fit.min()) & (loud_times < t_fit.max())]
loud_phase = stats.fold(loud_times, PERIOD, tp_fit)    # 0 = periastron, -0.5..0.5
print(f"\nbeats are loudest at orbital phase {loud_phase.mean():+.3f} "
      f"= {loud_phase.mean() * PERIOD:+.2f} d from periastron; over the {len(loud_times)} orbits of "
      f"data this drifts from {loud_phase[0]:+.3f} to {loud_phase[-1]:+.3f}")

# %% 5. Figure: three orbits
# Pick the 3-orbit stretch (periastron to periastron) with the fewest gaps.
k0 = np.ceil((t_fit.min() - tp_fit) / PERIOD)
starts = tp_fit + (k0 + np.arange(int((t_fit.max() - t_fit.min()) / PERIOD) - 3)) * PERIOD
counts = [np.sum((t_fit >= s0) & (t_fit < s0 + 3 * PERIOD)) for s0 in starts]
t_a = starts[int(np.argmax(counts))] - 0.25 * PERIOD   # start a quarter orbit before a periastron
t_b = t_a + 3 * PERIOD
sel = (t_fit >= t_a) & (t_fit < t_b)

grid = np.linspace(t_a, t_b, 20000)                    # fine time grid: 11-hour oscillations need it
model_two = two_sinusoids(grid, m1.f, m1.a, m1.b, m2.f, m2.a, m2.b, 0)
env = envelope(grid)

fig = plotting.lightcurve(pd.DataFrame({"time_bjd": t_fit[sel], "flux": y_two[sel] * 1e6,
                                        "mission": "Kepler"}),
                          title="Beats of the 90th and 91st harmonics repeat once per orbit")
x = grid - plotting.BKJD0
fig.add_trace(go.Scatter(x=x, y=model_two * 1e6, mode="lines", name="90th + 91st harmonic",
                         line=dict(width=1, color=plotting.COLORS["model"])))
for sign, show in [(1, True), (-1, False)]:
    fig.add_trace(go.Scatter(x=x, y=sign * env * 1e6, mode="lines", name="envelope (beat)",
                             showlegend=show, line=dict(width=2.5, color=plotting.COLORS["flare"])))
for k in range(int(np.ceil((t_a - tp_fit) / PERIOD)), int((t_b - tp_fit) / PERIOD) + 1):
    fig.add_vline(x=tp_fit + k * PERIOD - plotting.BKJD0, line=dict(dash="dot", width=1.5, color="#888888"),
                  annotation_text="periastron (brightening)", annotation_position="top left")
for tl in loud_times[(loud_times >= t_a) & (loud_times < t_b)]:
    fig.add_annotation(x=tl - plotting.BKJD0, y=(m1.amp + m2.amp) * 1e6, text="loudest", ay=-25)
fig.update_yaxes(title="Flux minus brightening and other modes (ppm)")
fig.update_xaxes(range=[t_a - plotting.BKJD0, t_b - plotting.BKJD0])

# Zoom on one day: the oscillation itself, ~11 h period.
fig_zoom = go.Figure(fig)
fig_zoom.update_xaxes(range=[loud_times[(loud_times >= t_a)][0] - plotting.BKJD0 - 1.5,
                             loud_times[(loud_times >= t_a)][0] - plotting.BKJD0 + 1.5])
fig_zoom.update_layout(title="Zoom: at the loudest moment the two oscillations (~11 h) add up")

if __name__ == "__main__":
    fig.show()
    fig_zoom.show()

# %% 6. Why is the beat period not exactly the orbital one?
# f1 sits on 90 f_orb, but f2 sits 0.0013 harmonics above 91 f_orb. That is inside the resolution
# dn = 0.028 (so "a harmonic" by the task's test) but ~20 of its own errors, and both halves agree.
# Two things to look at:
# (a) step 3 found a weaker "leftover" peak next to f2: the 91st-harmonic signal is not one perfectly
#     steady sinusoid over 4 years (its amplitude/phase changes a little), which shifts the fitted f2.
# (b) non-harmonic modes in pairs that add up to f1 or f2: the signature of nonlinear coupling,
#     where a strong tidally driven mode passes energy to two "daughter" modes with f_a + f_b = f_parent.
#     Tested in 1/d, so the orbital period (and its error) does not enter at all.
from notebooks.C.step3_prewhitening import table

near = table[(np.abs(table.f - m1.f) < 0.01) | (np.abs(table.f - m2.f) < 0.01)]
print("\n(a) step-3 peaks within 0.01 1/d of f1 or f2:")
print(near[["f", "amp", "sn", "leftover"]].assign(amp=lambda d: (d.amp * 1e6).round(1),
                                                  f=lambda d: d.f.round(6), sn=lambda d: d.sn.round(1)))

free = modes[modes.detected & ~modes.harmonic & (modes.n > 10)]
print("\n(b) pairs of non-harmonic modes that add up to a main mode:")
for i, a in free.iterrows():
    for j, b in free.iterrows():
        if j <= i:
            continue
        for name, m in [("f1 (n=90)", m1), ("f2 (n=91)", m2)]:
            diff = a.f + b.f - m.f
            err = np.sqrt(a.f_err ** 2 + b.f_err ** 2 + m.f_err ** 2)
            if abs(diff) < 3 * err:
                print(f"  n = {a.n:.4f} + {b.n:.4f}: f_a + f_b - {name} = {diff:+.1e} 1/d "
                      f"({diff / err:+.1f} sigma); amplitudes {a.amp * 1e6:.0f} and {b.amp * 1e6:.0f} ppm")
