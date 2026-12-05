"""Task C, step 1: remove the periastron brightening, keep the tidal oscillations.

Run cell by cell in PyCharm (# %% cells) or as a whole: python -m notebooks.C.step1_remove_brightening
Plan:
  1. light curve (synthetic or Kepler) -> core.data.detrend (removes slow instrumental drift)
     Kepler: raw SAP flux (plain sum of the pixels), cleaned with the filters F1-F4 of module profile,
     exactly as modules/tides does (load_sap). Not PDCSAP: NASA's correction weakens the signal a little
     (~1.3% on the 90th/91st harmonics, ~1.5% on the brightening), and core.data.load_kepler() drops
     ~20% of the points as outliers: SAP gives ~65 000 points instead of ~52 000 and 1.6x lower noise.
  2. fit the smooth physical model core.orbit.heartbeat_model: P and i fixed, e, tp, S, C free
  3. residuals = flux - model: what is left should be the oscillations + noise
  4. check: the 90th and 91st harmonics survive in the residuals;
     a fine "phase template" would have removed them (the trap from the task).
"""
# %% Imports and settings
import numpy as np
from scipy.optimize import curve_fit

from core import catalog, data, orbit, plotting, stats
from core.synthetic import make_koi54_like
from modules.tides.analysis import load_sap   # one loader for module and notebooks: same data

USE_SYNTHETIC = False    # False -> real Kepler data (needs `python -m scripts.prefetch` first)
I_FIXED = catalog.INCL   # 5.5 deg, fixed: at i this small the shape barely depends on i
OMEGA_FIXED = 0.0        # deg, fixed. omega enters only via 3 sin^2(i) sin^2(nu - omega),
                         # and 3 sin^2(5.5 deg) ~ 0.027: omega changes the model by < 3% of the peak.
                         # B fits omega properly; for subtraction this is enough.
PERIOD = catalog.PERIOD
F_ORB = 1 / PERIOD       # orbital frequency, 1/d

# %% 1. Load and detrend
if USE_SYNTHETIC:
    df, truth = make_koi54_like(seed=0)
    t0 = truth["t0"]     # synthetic: we know where the brightening is
else:
    df = load_sap()                  # raw SAP + filters F1-F4, as the module does ...
    df = df[df.mission == "Kepler"]  # ... then Kepler only: 4 years, fine frequency resolution
    t0 = catalog.EPHEMERIS["t0"]     # measured by core.data on the first load
    truth = None

lc = data.detrend(df, PERIOD, t0)    # NOT lc.flatten(): its 2-day window would eat the brightening
t = lc.time_bjd.values
flux = lc.flux.values
print(f"{len(t)} points, span {t.max() - t.min():.0f} d = {(t.max() - t.min()) / PERIOD:.1f} orbits")

# %% 2. Fit the smooth brightening model
# heartbeat_model(t, P, tp, e, i, omega, S, C) = S * [1 - 3 sin^2 i sin^2(nu - omega)] / (r/a)^3 + C
# Free: e (orbit shape), tp (time of periastron), S (strength of the tide), C (quiet level).
def model(time, e, tp, S, C):
    return orbit.heartbeat_model(time, PERIOD, tp, e, I_FIXED, OMEGA_FIXED, S, C)

# Starting guess. At periastron r/a = 1 - e, so the peak is S / (1 - e)^3 above the 1/r^3 floor;
# the brightening is ~0.7%, hence S ~ 0.007 * (1 - e)^3.
e0 = catalog.ECC
p0 = [e0, t0, catalog.HEARTBEAT_AMP * (1 - e0) ** 3, 1.0]
bounds = ([0.5, t0 - 1.0, 0.0, 0.9], [0.95, t0 + 1.0, 1.0, 1.1])

popt, pcov = curve_fit(model, t, flux, p0=p0, bounds=bounds, x_scale=[0.01, 0.01, 1e-6, 1e-4])
perr = np.sqrt(np.diag(pcov))
e_fit, tp_fit, S_fit, C_fit = popt
print(f"e  = {e_fit:.4f} ± {perr[0]:.4f}")
print(f"tp = BJD {tp_fit:.4f} ± {perr[1]:.4f} d")
print(f"S  = {S_fit:.4e} ± {perr[2]:.1e}")
print(f"C  = {C_fit:.6f} ± {perr[3]:.1e}")
if truth is not None:
    print(f"truth: e = {truth['e']}, tp = BJD {truth['t0']:.4f}")

flux_model = model(t, *popt)
resid = flux - flux_model            # fractions; x 1e6 for ppm
print(f"residual scatter (MAD sigma) = {stats.mad_sigma(resid) * 1e6:.0f} ppm "
      "(mostly the oscillations themselves)")
if truth is not None:
    # what is left after removing the known oscillations should be just the 100 ppm noise
    left = resid - truth["pulsations"]
    print(f"residual minus the oscillations we put in: {stats.mad_sigma(left) * 1e6:.0f} ppm "
          "(noise put in: 100 ppm)")

# %% 3. Plots: folded light curve with the model, and the residuals
phase = stats.fold(t, PERIOD, tp_fit)
grid = np.linspace(-0.5, 0.5, 4001)
fig_fold = plotting.phase_plot(phase, flux, model=(grid, model(tp_fit + grid * PERIOD, *popt)),
                               title="Brightening and the smooth tidal model")
fig_fold.update_xaxes(range=[-0.1, 0.1])

fig_resid = plotting.lightcurve(lc.assign(flux=resid), title="Residuals: light curve minus the model")
fig_resid.update_yaxes(title="Residual flux (fraction)")
for k in range(3):                   # mark three periastron passages
    fig_resid.add_vline(x=tp_fit + k * PERIOD - plotting.BKJD0, line=dict(dash="dot", width=1),
                        annotation_text="periastron")
fig_resid.update_xaxes(range=[tp_fit - plotting.BKJD0 - 5, tp_fit - plotting.BKJD0 + 3 * PERIOD])

# %% 4. Do the 90th and 91st harmonics survive?
# Amplitude at a fixed frequency f: least-squares fit of a sin + b cos, amplitude = sqrt(a^2 + b^2).
# Both frequencies fitted together, so they do not steal from each other.
def harmonic_amplitudes(time, y, ns):
    cols = []
    for n in ns:
        w = 2 * np.pi * n * F_ORB
        cols += [np.sin(w * time), np.cos(w * time)]
    A = np.column_stack(cols + [np.ones_like(time)])
    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
    return [float(np.hypot(coef[2 * k], coef[2 * k + 1])) for k in range(len(ns))]

amp_model = harmonic_amplitudes(t, resid, [90, 91])

# The trap: subtract a fine phase template (median in 2000 phase bins, ~30 min each) instead.
centers, med, _, _ = stats.bin_phase(phase, flux, 2000)
ok = np.isfinite(med)
template = np.interp(phase, centers[ok], med[ok])
amp_template = harmonic_amplitudes(t, flux - template, [90, 91])

print("\nAmplitude of the oscillations after removing the brightening (ppm):")
print(f"{'':22s} {'n = 90':>8s} {'n = 91':>8s}")
if truth is not None:
    print(f"{'put in (synthetic)':22s} {500:8.0f} {500:8.0f}")
print(f"{'smooth model':22s} {amp_model[0] * 1e6:8.0f} {amp_model[1] * 1e6:8.0f}")
print(f"{'fine phase template':22s} {amp_template[0] * 1e6:8.0f} {amp_template[1] * 1e6:8.0f}")

# %% Show figures
if __name__ == "__main__":
    fig_fold.show()
    fig_resid.show()
