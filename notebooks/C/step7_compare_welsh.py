"""Task C, step 7: our modes against Table 3 of Welsh et al. 2011, amplitudes converted from µmag.

Run: python -m notebooks.C.step7_compare_welsh   (runs steps 1-4 first, ~1-2 min)

Welsh et al. had Q0-Q4 only (321.7 d); we have Q0-Q17 (~1470 d). So:
  - their frequency resolution is 1/322 d = 0.13 harmonics, ours 0.028: some peaks they could not split
    or could not tell from a harmonic, we can;
  - their amplitudes are in µmag (magnitudes), ours are fractions of the flux (ppm). Convert explicitly.

µmag -> ppm. A magnitude change dm and a flux ratio F/F0 are related by dm = -2.5 log10(F/F0), so
  F/F0 = 10^(-0.4 dm),  and for small dm:  dF/F = -0.4 ln(10) dm = -0.921 dm.
So 1 µmag = 0.921 ppm (the sign only says "brighter = smaller magnitude"; amplitudes are positive).
"""
# %% Inputs
import numpy as np
import pandas as pd

from notebooks.C.step1_remove_brightening import F_ORB
from notebooks.C.step3_prewhitening import noise_curve
from notebooks.C.step4_harmonic_test import DN, T_MID, T_SPAN, left, modes, t_fit
from notebooks.C.step2_periodogram import amplitude_spectrum

UMAG_TO_PPM = 0.4 * np.log(10)          # = 0.921; 1 µmag = 0.921 ppm, from the definition of magnitude
T_WELSH = 321.7                          # d, data span of Welsh et al. 2011, section 2.1

# Welsh et al. 2011, Table 3 "Thirty Largest KOI-54 Pulsations" (read from the ar5iv rendering):
# ID, frequency (1/d), amplitude (µmag), f/f_orbit, nearest harmonic (0 = none listed).
# Table note: frequency error ~0.0001 1/d, amplitude error 0.3 µmag.
WELSH = pd.DataFrame([
    ("F1", 2.1529, 297.7, 90.00, 90), ("F2", 2.1768, 229.4, 91.00, 91),
    ("F3", 1.0525, 97.2, 44.00, 44), ("F4", 0.9568, 82.9, 40.00, 40),
    ("F5", 0.5363, 82.9, 22.42, 0), ("F6", 1.6405, 49.3, 68.58, 0),
    ("F7", 1.7222, 30.2, 72.00, 72), ("F8", 1.5087, 17.3, 63.07, 63),
    ("F9", 1.3773, 15.9, 57.58, 0), ("F10", 0.6697, 14.6, 28.00, 28),
    ("F11", 1.2678, 13.6, 53.00, 53), ("F12", 1.1241, 13.4, 46.99, 47),
    ("F13", 0.9329, 12.5, 39.00, 39), ("F14", 1.4349, 11.6, 59.99, 60),
    ("F15", 0.8851, 11.5, 37.00, 37), ("F16", 1.6983, 11.4, 71.00, 71),
    ("F17", 0.6183, 11.1, 25.85, 0), ("F18", 1.8178, 9.8, 75.99, 76),
    ("F19", 0.8574, 9.3, 35.84, 0), ("F20", 0.6458, 9.1, 27.00, 27),
    ("F21", 1.0284, 8.4, 42.99, 43), ("F22", 1.0765, 8.3, 45.01, 45),
    ("F23", 1.5092, 8.1, 63.09, 63), ("F24", 0.8610, 6.9, 35.99, 36),
    ("F25", 1.4452, 6.8, 60.42, 0), ("F26", 1.2439, 6.4, 52.00, 52),
    ("F27", 1.0078, 6.3, 42.13, 0), ("F28", 0.7894, 5.9, 33.00, 33),
    ("F29", 0.6937, 5.8, 29.00, 29), ("F30", 1.1483, 5.7, 48.00, 48),
], columns=["id", "f", "amp_umag", "n", "harmonic"]).set_index("id")
WELSH["amp_ppm"] = WELSH.amp_umag * UMAG_TO_PPM

# %% Match every Welsh frequency to our nearest detected mode
# "The same mode" = closer than Welsh's own resolution 1/T_WELSH (their peaks are 4.6x wider than ours).
ours = modes[modes.detected]
rows = []
for wid, w in WELSH.iterrows():
    k = (ours.f - w.f).abs().idxmin()
    m = ours.loc[k]
    same = abs(m.f - w.f) < 1 / T_WELSH
    rows.append({"Welsh": wid, "f Welsh": w.f, "n Welsh": w.n, "harm. Welsh": int(w.harmonic) if w.harmonic else "—",
                 "A Welsh (ppm)": round(w.amp_ppm, 1),
                 "f ours": round(m.f, 5) if same else np.nan, "n ours": round(m.n, 4) if same else np.nan,
                 "harm. ours": (int(round(m.n)) if m.harmonic else "—") if same else "",
                 "A ours (ppm)": round(m.amp * 1e6, 1) if same else np.nan,
                 "S/N ours": round(m.sn, 1) if same else np.nan})
cmp = pd.DataFrame(rows).set_index("Welsh")
cmp["A ours / A Welsh"] = (cmp["A ours (ppm)"] / cmp["A Welsh (ppm)"]).round(2)
pd.set_option("display.width", 200)
print(f"1 µmag = {UMAG_TO_PPM:.3f} ppm.  Resolution: Welsh 1/T = {1 / (T_WELSH * F_ORB):.3f} harmonics, "
      f"ours {DN:.3f} (T = {T_SPAN:.0f} d)\n")
print(cmp.to_string())

found = cmp["f ours"].notna()
print(f"\nfound by us: {int(found.sum())} of {len(cmp)} Welsh modes")
print("not found:", ", ".join(f"{i} (n = {cmp.loc[i, 'n Welsh']})" for i in cmp.index[~found]) or "none")
ratio = cmp.loc[found, "A ours / A Welsh"]
print(f"amplitude ours / Welsh: median {ratio.median():.2f}; main modes F1 {cmp.loc['F1', 'A ours / A Welsh']}, "
      f"F2 {cmp.loc['F2', 'A ours / A Welsh']}")
# Where we disagree on "harmonic or not": with 4.6x finer resolution we can tell 63.07 from 63.
disagree = cmp[found & ((cmp["harm. Welsh"] == "—") != (cmp["harm. ours"] == "—"))]
print("\nharmonic in one analysis but not in the other:")
print(disagree[["n Welsh", "harm. Welsh", "n ours", "harm. ours"]].to_string() if len(disagree) else "  none")
# Welsh F8 (63.07) and F23 (63.09) are 0.02 harmonics apart, closer than their own resolution (0.13):
# most likely one mode and its leftover, which we see as a single mode.

# %% The Welsh modes we did not find: are they in what is left after removing our modes?
# Amplitude of a sinusoid at the Welsh frequency, fitted to our final residuals (linear fit,
# frequency fixed), against our noise there (mean spectrum amplitude within +-1 1/d).
freq_left, amp_left = amplitude_spectrum(t_fit, left)
noise_left = noise_curve(freq_left, amp_left)
print("\nWelsh modes we did not find, measured in our final residuals:")
for wid in cmp.index[~found]:
    f = WELSH.loc[wid, "f"]
    x = 2 * np.pi * f * (t_fit - T_MID)
    (a, b, c), *_ = np.linalg.lstsq(np.column_stack([np.sin(x), np.cos(x), np.ones_like(x)]), left, rcond=None)
    amp, noise = np.hypot(a, b), np.interp(f, freq_left, noise_left)
    print(f"  {wid:4s} n = {WELSH.loc[wid, 'n']:6.2f}: Welsh {WELSH.loc[wid, 'amp_ppm']:4.1f} ppm, "
          f"ours {amp * 1e6:4.1f} ppm, noise {noise * 1e6:4.2f} ppm, S/N {amp / noise:4.1f}")
