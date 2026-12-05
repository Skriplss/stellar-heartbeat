"""Task C, step 2: periodogram of the residuals (light curve minus the brightening model).

Run: python -m notebooks.C.step2_periodogram   (data switch USE_SYNTHETIC lives in step 1)
Plan:
  1. take the residuals from step 1
  2. Lomb–Scargle from 0.1 to 5 1/d, turned into an amplitude spectrum (ppm)
  3. plot it twice: against frequency in 1/d and against f / f_orb (harmonics sit on integers)
  4. spectral window: what ONE pure sinusoid looks like with our gaps -> where side peaks come from
"""
# %% Residuals from step 1
import numpy as np
from scipy.signal import find_peaks

from core import plotting, stats
from notebooks.C.step1_remove_brightening import F_ORB, USE_SYNTHETIC, resid, t

FMIN, FMAX = 0.1, 5.0                # 1/d; the 90th harmonic is at 2.15 1/d
T_SPAN = t.max() - t.min()
print(f"Data span T = {T_SPAN:.0f} d -> resolution 1/T = {1 / T_SPAN:.5f} 1/d "
      f"= {1 / (T_SPAN * F_ORB):.3f} harmonics")


# %% Amplitude spectrum
# core.stats.lomb_scargle gives power P = share of the variance a sinusoid at f explains.
# A sinusoid of amplitude A has variance A^2 / 2, so P = (A^2 / 2) / var(y)  ->  A = sqrt(2 P var(y)).
def amplitude_spectrum(time, y, fmin=FMIN, fmax=FMAX):
    freq, power, _ = stats.lomb_scargle(time, y, fmin, fmax)
    return freq, np.sqrt(2 * power * np.var(y))

freq, amp = amplitude_spectrum(t, resid)
n_harm = freq / F_ORB                # frequency in units of the orbital one

# %% Strongest peaks
# find_peaks: local maxima; distance = half a harmonic, so one peak per harmonic at most.
step = freq[1] - freq[0]
peaks, _ = find_peaks(amp, distance=int(0.5 * F_ORB / step))
top = peaks[np.argsort(amp[peaks])[::-1][:8]]
print(f"\n{'f (1/d)':>9s} {'n = f/f_orb':>12s} {'amplitude (ppm)':>16s}")
for k in top:
    print(f"{freq[k]:9.5f} {n_harm[k]:12.3f} {amp[k] * 1e6:16.0f}")

# The "noise floor": typical amplitude of the spectrum (median is not moved by the peaks)
print(f"\nmedian amplitude of the spectrum (noise floor) = {np.median(amp) * 1e6:.1f} ppm")

# %% Spectral window
# One pure sinusoid at the 90th harmonic, sampled at OUR times. Every peak in its spectrum
# other than the central one is an artefact of the gaps (side lobes / aliases).
window_signal = np.sin(2 * np.pi * 90 * F_ORB * t)
f_win, a_win = amplitude_spectrum(t, window_signal, 90 * F_ORB - 0.1, 90 * F_ORB + 0.1)

# %% Figures
fig_freq = plotting.periodogram(freq, amp * 1e6, harmonics=[90, 91], f_orb=F_ORB,
                                title="Residuals: amplitude spectrum")
fig_freq.update_yaxes(title="Amplitude (ppm)")

fig_harm = plotting.periodogram(freq, amp * 1e6, harmonics=[90, 91], f_orb=F_ORB, in_harmonics=True,
                                title="Same spectrum, frequency in units of the orbital frequency")
fig_harm.update_yaxes(title="Amplitude (ppm)")
fig_harm.add_vrect(x0=FMIN / F_ORB, x1=30, fillcolor="#888888", opacity=0.08, line_width=0,
                   annotation_text="n < 30: leftovers of the brightening, not oscillations",
                   annotation_position="top left")

fig_zoom = plotting.periodogram(freq, amp * 1e6, harmonics=range(85, 97), f_orb=F_ORB, in_harmonics=True,
                                title="Zoom: oscillations sit exactly on integers")
fig_zoom.update_xaxes(range=[85, 96])
fig_zoom.update_yaxes(title="Amplitude (ppm)")

fig_win = plotting.periodogram(f_win, a_win, harmonics=[89, 90, 91], f_orb=F_ORB, in_harmonics=True,
                               title="Spectral window: one pure sinusoid at n = 90 with our gaps")
fig_win.update_yaxes(title="Amplitude (fraction of the input)")

if __name__ == "__main__":
    print(f"(synthetic data: {USE_SYNTHETIC})")
    for fig in (fig_freq, fig_harm, fig_zoom, fig_win):
        fig.show()
