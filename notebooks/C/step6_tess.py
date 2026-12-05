"""Task C, step 6: why one TESS sector cannot separate the 90th and 91st harmonics.

Run: python -m notebooks.C.step6_tess   (runs steps 1-4 first, ~1-2 min)

The rule (frequency resolution): data of length T can tell two frequencies apart only if they
differ by more than about 1/T (1.5/T to be safe, Loumos & Deeming 1978). The two main modes differ by
f2 - f1 = f_orb = 1/41.8 1/d, so T has to be longer than one orbit, better 1.5 orbits (~63 d).
  - one TESS sector:              T ~ 27 d   -> 1/T = 0.037 1/d > 0.024: one merged peak
  - two consecutive sectors:      T ~ 54 d   -> 1/T = 0.018 1/d: just at the edge
  - Kepler:                       T ~ 1470 d -> 1/T = 0.0007 1/d: 35 times finer than needed
Plan:
  1. TESS: detrend, subtract the brightening (shape from the Kepler fit, only its size refitted)
  2. amplitude spectra around harmonics 85-96: Kepler, one sector, two consecutive sectors
  3. count the peaks near 90/91 in each; where does the merged peak sit
  4. bonus: with the frequencies known from Kepler, are the oscillations still there ~10 years later?
"""
# %% Inputs
import numpy as np
import pandas as pd
from astropy import constants as const
from astropy import units as u
from scipy.signal import find_peaks

from core import catalog, data, orbit, plotting
from modules.tides.analysis import load_sap   # raw SAP + filters F1-F4, same as step 1 and the module
from notebooks.C.step1_remove_brightening import F_ORB, I_FIXED, OMEGA_FIXED, PERIOD, e_fit, tp_fit
from notebooks.C.step3_prewhitening import resid, t      # Kepler without outliers
from notebooks.C.step2_periodogram import amplitude_spectrum
from notebooks.C.step4_harmonic_test import modes

SECTOR = 14              # one sector: SPOC 2-min cadence, the most points of all TESS sectors
PAIR = (14, 15)          # two consecutive sectors, ~54 d without a long gap
FMIN, FMAX = 1.9, 2.4    # 1/d: harmonics ~79 to ~100, the 90/91 region with room around it
m1, m2 = sorted([modes.loc[1], modes.loc[2]], key=lambda m: m.f)   # f1 < f2, from Kepler
DF = m2.f - m1.f         # 1/d, separation of the two main modes

# %% 1. TESS without the brightening
tess = load_sap()
tess = tess[tess.mission == "TESS"]
print("TESS sectors:", sorted(tess.segment.unique()))
tess = data.detrend(tess, PERIOD, catalog.EPHEMERIS["t0"])     # NOT lc.flatten()


def remove_brightening(df):
    """The brightening has the same SHAPE in TESS as in Kepler (same orbit: e and tp from step 1;
    tp carried forward by whole periods), but a different SIZE (TESS sees redder light).
    The model is S * shape + C, linear in S and C, so one straight least-squares fit is enough."""
    tt = df.time_bjd.values
    shape = orbit.heartbeat_model(tt, PERIOD, tp_fit, e_fit, I_FIXED, OMEGA_FIXED, 1.0, 0.0)
    A = np.column_stack([shape, np.ones_like(tt)])
    (S, C), *_ = np.linalg.lstsq(A, df.flux.values, rcond=None)
    return tt, df.flux.values - (S * shape + C)


sets = {"Kepler (4 years)": (t, resid)}
for name, sectors in [(f"TESS sector {SECTOR}", [SECTOR]), (f"TESS sectors {PAIR[0]}+{PAIR[1]}", list(PAIR))]:
    sets[name] = remove_brightening(tess[tess.segment.isin(sectors)])

# %% 2-3. Spectra and peaks near 90/91
figs = []
rows = []
for name, (tt, yy) in sets.items():
    T = tt.max() - tt.min()
    freq, amp = amplitude_spectrum(tt, yy, FMIN, FMAX)
    n = freq / F_ORB
    # Peaks between harmonics 88.5 and 92.5 that are at least half as tall as the tallest one there.
    zone = (n > 88.5) & (n < 92.5)
    peaks, _ = find_peaks(np.where(zone, amp, 0), height=0.5 * amp[zone].max())
    rows.append({"data": name, "T (d)": round(T, 1), "1/T (1/d)": round(1 / T, 4),
                 "f2 - f1 > 1/T?": DF > 1 / T, "f2 - f1 > 1.5/T?": DF > 1.5 / T,
                 "peaks near 90/91": len(peaks),
                 "at n =": ", ".join(f"{x:.2f}" for x in n[peaks]),
                 "height (ppm)": ", ".join(f"{x * 1e6:.0f}" for x in amp[peaks])})
    fig = plotting.periodogram(freq, amp * 1e6, harmonics=range(86, 96), f_orb=F_ORB, in_harmonics=True,
                               title=f"{name}: T = {T:.0f} d, resolution 1/T = {1 / T / F_ORB:.2f} harmonics")
    fig.update_yaxes(title="Amplitude (ppm)")
    fig.update_xaxes(range=[85.5, 95.5])
    for k in peaks:
        fig.add_annotation(x=n[k], y=amp[k] * 1e6, text=f"n = {n[k]:.2f}", ay=-25)
    figs.append(fig)

print(f"\nf2 - f1 = {DF:.5f} 1/d: two peaks need T > 1 / (f2 - f1) = {1 / DF:.0f} d (barely), "
      f"T > 1.5 / (f2 - f1) = {1.5 / DF:.0f} d (safely)")
print(pd.DataFrame(rows).to_string(index=False))

# %% 4. Bonus: are the oscillations still there ~10 years later?
# We cannot SEPARATE the two peaks in one sector, but we know both frequencies from Kepler. Fitting
# a sin + b cos at both fixed frequencies at once is a straight linear fit and still gives each
# amplitude (with a larger error, because the two are hard to tell apart in short data).
# Amplitudes differ from Kepler partly because TESS observes in redder light.
def amplitudes_at(tt, yy, freqs):
    cols = [np.ones_like(tt)]
    for f in freqs:
        x = 2 * np.pi * f * tt
        cols += [np.sin(x), np.cos(x)]
    A = np.column_stack(cols)
    coef, *_ = np.linalg.lstsq(A, yy, rcond=None)
    sigma = np.std(yy - A @ coef)
    cov = sigma ** 2 * np.linalg.inv(A.T @ A)                    # errors of a, b from the fit
    out = []
    for k in range(len(freqs)):
        a, b = coef[1 + 2 * k], coef[2 + 2 * k]
        amp = np.hypot(a, b)
        amp_err = np.sqrt((a ** 2 * cov[1 + 2 * k, 1 + 2 * k] + b ** 2 * cov[2 + 2 * k, 2 + 2 * k]
                           + 2 * a * b * cov[1 + 2 * k, 2 + 2 * k])) / amp
        out.append((amp, amp_err))
    return out


print(f"\nAmplitudes at the Kepler frequencies (ppm):  {'n = 90':>12s} {'n = 91':>12s}")
for sectors in [[s] for s in sorted(tess.segment.unique())] + [list(PAIR)]:
    tt, yy = remove_brightening(tess[tess.segment.isin(sectors)])
    (a1, e1), (a2, e2) = amplitudes_at(tt, yy, [m1.f, m2.f])
    label = "+".join(map(str, sectors))
    print(f"  TESS {label:6s} (BJD {tt.min():.0f}, {(tt.min() - t.min()) / 365.25:4.1f} yr after Kepler start)"
          f" {a1 * 1e6:6.0f} ± {e1 * 1e6:3.0f} {a2 * 1e6:6.0f} ± {e2 * 1e6:3.0f}")
print(f"  Kepler {'':47s} {m1.amp * 1e6:6.0f}       {m2.amp * 1e6:6.0f}")

# How much smaller should TESS amplitudes be just because TESS sees redder light? A rough estimate:
# the oscillation changes the surface temperature a little, and for a black body the relative flux
# change per relative temperature change is  d ln B / d ln T = x e^x / (e^x - 1),  x = h c / (lambda k T).
# At longer wavelength x is smaller and so is the response. Effective wavelengths (rough):
# Kepler ~640 nm, TESS ~790 nm. This ignores the real stellar spectrum, so treat it as +-10%.
def response(wavelength, temperature):
    x = (const.h * const.c / (wavelength * const.k_B * temperature)).to(u.dimensionless_unscaled).value
    return x * np.exp(x) / np.expm1(x)


T_STAR = np.mean(catalog.TEFF) * u.K
band_ratio = response(790 * u.nm, T_STAR) / response(640 * u.nm, T_STAR)
print(f"\nexpected TESS / Kepler amplitude from the colour alone (black body, {T_STAR:.0f}): {band_ratio:.2f}")

if __name__ == "__main__":
    for fig in figs:
        fig.show()
