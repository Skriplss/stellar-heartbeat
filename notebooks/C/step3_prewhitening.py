"""Task C, step 3: prewhitening — find the oscillations one by one.

Run: python -m notebooks.C.step3_prewhitening   (data switch USE_SYNTHETIC lives in step 1)

Why one at a time: every real peak in the spectrum has "shadows" (side peaks from the gaps in the
data). If we just took all the high peaks, we would count shadows as oscillations. So:
  1. find the most noticeable peak (highest amplitude / local noise)
  2. fit a sinusoid there: exact frequency, amplitude, phase
  3. subtract it from the data -> the peak AND its shadows disappear
  4. new spectrum; S/N = amplitude / mean noise around it (within +-1 1/d)
  5. repeat until S/N < 4 (Breger et al. 1993): below that a peak may be just noise
Done twice: pass 1 finds the modes, then outliers are dropped by MAD, pass 2 runs on clean data.
"""
# %% Inputs
import numpy as np
import pandas as pd
from scipy.optimize import curve_fit

from core import plotting, stats
from notebooks.C.step1_remove_brightening import F_ORB, resid, t
from notebooks.C.step2_periodogram import FMIN, FMAX, amplitude_spectrum

SN_STOP = 4.0          # stop criterion (Breger et al. 1993)
NOISE_HALF = 1.0       # 1/d: noise is the mean amplitude within +-1 1/d of the peak
MAX_MODES = 150        # safety limit on the loop. With SAP (lower noise) it IS reached: the loop
                       # stops at peaks of S/N ~5, not at 4. The loop takes the most noticeable peak first, so every
                       # mode above S/N ~5 is found: the S/N >= 7 and >= 15 counts do not depend on it.
OUTLIER_CUT = 5        # points further than 5 MAD sigma from the model are dropped (between passes)
T_MID = t.mean()       # we count time from the middle of the data (see fit_sinusoid)


# %% One sinusoid
def sinusoid(time, f, a, b, c):
    """a sin(2 pi f (t - T_MID)) + b cos(2 pi f (t - T_MID)) + c.
    Amplitude = sqrt(a^2 + b^2). Time counted from the middle of the data: otherwise a tiny change
    of f shifts the phase a lot at the far end, and the fit struggles to separate f from the phase."""
    x = 2 * np.pi * f * (time - T_MID)
    return a * np.sin(x) + b * np.cos(x) + c


def fit_sinusoid(time, y, f_start):
    """Start at the peak frequency; a, b, c from a straight linear fit; then refine all four."""
    x = 2 * np.pi * f_start * (time - T_MID)
    A = np.column_stack([np.sin(x), np.cos(x), np.ones_like(x)])
    (a, b, c), *_ = np.linalg.lstsq(A, y, rcond=None)
    popt, _ = curve_fit(sinusoid, time, y, p0=[f_start, a, b, c])
    return popt   # f, a, b, c


# %% Noise level at every frequency
def noise_curve(freq, amp, half=NOISE_HALF):
    """Mean amplitude within +-half (1/d) of every frequency (a running mean).
    The noise is NOT the same everywhere: at low frequencies (periods of days) slow instrumental
    drift makes it ~5-7 ppm, at high frequencies it is ~0.7 ppm. So a peak is judged against
    its own neighbourhood. Near the ends of the range the window is just cut shorter.
    Sum over a window = difference of two cumulative sums (same result as np.convolve with a
    window of ones, ~300x faster for our 29 000-point window)."""
    w = int(round(half / (freq[1] - freq[0])))
    csum = np.concatenate([[0.0], np.cumsum(amp)])
    i = np.arange(amp.size)
    lo, hi = np.clip(i - w, 0, amp.size), np.clip(i + w + 1, 0, amp.size)
    return (csum[hi] - csum[lo]) / (hi - lo)                       # window sum / number of points


# %% The loop
def prewhiten(time, y):
    """Steps 1-5 above, repeated until S/N < SN_STOP. Returns the list of modes and what is left."""
    y = y.copy()                       # what is still left in the data
    freq, amp = amplitude_spectrum(time, y)
    found = []
    for k in range(MAX_MODES):
        # 1. the MOST NOTICEABLE peak: largest amplitude / local noise, not simply the tallest.
        #    (The task says "the highest peak". The tallest leftovers sit at low frequencies in the
        #    instrumental "hum" and would stop the loop too early, while clear oscillations at
        #    higher frequencies are still in the data. For strong modes the two choices agree.)
        i_peak = np.argmax(amp / noise_curve(freq, amp))
        f, a, b, c = fit_sinusoid(time, y, freq[i_peak])   # 2. exact sinusoid
        y_new = y - sinusoid(time, f, a, b, c)             # 3. subtract it
        freq, amp_new = amplitude_spectrum(time, y_new)    # 4. spectrum of what is left
        noise = noise_curve(freq, amp_new)[np.argmin(np.abs(freq - f))]   # noise around f, without the peak
        A = np.hypot(a, b)
        sn = A / noise
        if sn < SN_STOP:                                   # 5. too weak: not a detection, stop
            print(f"stop: next peak at {f:.5f} 1/d has S/N = {sn:.1f} < {SN_STOP}")
            break
        found.append({"f": f, "amp": A, "noise": noise, "sn": sn})
        y, amp = y_new, amp_new
    return found, y


# Pass 1 on all points. Some whole periastron passages are off by ~1000-2000 ppm (light of the
# saturated star leaking out of the aperture). They raise the noise everywhere, so pass 1 stops early.
modes_pass1, y_left = prewhiten(t, resid)
# Outliers: compared with the brightening model AND the oscillations found, a point further than
# OUTLIER_CUT MAD sigma is dropped (CLAUDE.md: by MAD, not by hand). Before the oscillations are
# subtracted this would not work: they themselves swing by ~+-500 ppm.
keep = np.abs(y_left) < OUTLIER_CUT * stats.mad_sigma(y_left)
print(f"pass 1: {len(modes_pass1)} modes; std of what is left {np.std(y_left) * 1e6:.0f} ppm vs "
      f"MAD sigma {stats.mad_sigma(y_left) * 1e6:.0f} ppm -> dropping {int((~keep).sum())} outliers "
      f"({(~keep).mean():.1%})")
t, resid = t[keep], resid[keep]        # the clean data, used from here on (and by steps 4-7)

# Pass 2 on the clean data: the real list of modes.
modes, y = prewhiten(t, resid)
print(f"pass 2: {len(modes)} modes")

# %% Table of modes
T_SPAN = t.max() - t.min()
table = pd.DataFrame(modes)
table["n"] = table.f / F_ORB                           # frequency in orbital harmonics
table["n_off"] = table.n - table.n.round()            # distance to the nearest integer
table["period_h"] = 24 / table.f                       # oscillation period, hours
table["low_n"] = table.n < 30                          # zone of brightening leftovers and slow drift

# A second peak closer than 1.5 / T to an earlier (stronger) one cannot be told apart from it
# (Loumos & Deeming 1978): it is a leftover of that mode, e.g. because its amplitude is not
# perfectly constant over 4 years, not a new oscillation.
RES = 1.5 / T_SPAN
table["leftover"] = [bool(np.any(np.abs(table.f[:k] - table.f[k]) < RES)) for k in range(len(table))]
table["clean"] = ~table.low_n & ~table.leftover        # candidates for real oscillations
table.index = np.arange(1, len(table) + 1)

show = pd.DataFrame({
    "f (1/d)": table.f.round(5), "n = f/f_orb": table.n.round(3), "n - round(n)": table.n_off.round(3),
    "P (h)": table.period_h.round(2), "amplitude (ppm)": (table.amp * 1e6).round(1),
    "S/N": table.sn.round(1), "n < 30": table.low_n, "leftover": table.leftover,
})
print(f"\n{len(table)} peaks with S/N >= {SN_STOP}; resolution 1/T = {1 / (T_SPAN * F_ORB):.3f} harmonics")
print(show.to_string())

clean = table[table.clean]
print(f"\nclean (n >= 30, not a leftover): {len(clean)} peaks, "
      f"{int((clean.sn >= 7).sum())} of them with S/N >= 7")
print(clean.sort_values("f")[["f", "n", "amp", "sn"]]
      .assign(amp=lambda d: (d.amp * 1e6).round(1), n=lambda d: d.n.round(3),
              f=lambda d: d.f.round(5), sn=lambda d: d.sn.round(1)).to_string())

# %% Before / after: the shadows around 90 and 91 must disappear
f0, a0 = amplitude_spectrum(t, resid)
f1, a1 = amplitude_spectrum(t, y)
fig_before = plotting.periodogram(f0, a0 * 1e6, harmonics=range(85, 97), f_orb=F_ORB, in_harmonics=True,
                                  title="Before prewhitening")
fig_after = plotting.periodogram(f1, a1 * 1e6, harmonics=range(85, 97), f_orb=F_ORB, in_harmonics=True,
                                 title=f"After removing {len(table)} oscillations: what is left is noise")
for fig in (fig_before, fig_after):
    fig.update_xaxes(range=[85, 96])
    fig.update_yaxes(title="Amplitude (ppm)", range=[0, a0.max() * 1e6 * 1.1])

if __name__ == "__main__":
    fig_before.show()
    fig_after.show()
