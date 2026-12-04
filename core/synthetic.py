"""A fake light curve "like KOI-54" to work without internet and to test methods.

Everything put in is known, so a module can check it gets back what was put in.
"""
import numpy as np
import pandas as pd

from core import catalog, orbit

CADENCE_D = 29.4 / 1440  # Kepler long cadence, d


def make_koi54_like(seed=0, years=4.0, period=catalog.PERIOD, e=catalog.ECC,
                    amplitude=catalog.HEARTBEAT_AMP, puls_amp=0.0005, noise=0.0001):
    """Kepler-like curve: 90-d "quarters" with gaps, heartbeat flares, two tidal pulsations, drift.

    flux = drift * (1 + flare + pulsations) + gaussian noise
      flare      — 1/r^3 (face-on heartbeat_model, i = 0), peak minus quiet level = amplitude
      pulsations — puls_amp * sin(2 pi n f_orb (t - t0)) for n = 90 and 91
      drift      — per-quarter offset, slow yearly wave and a linear ramp (instrument-like)
    Returns (df, truth): df has the columns of core.data.load_all();
    truth has period, t0, e, amplitude, f1, f2 and the component arrays flare, pulsations, drift.
    """
    rng = np.random.default_rng(seed)
    start = 2454964.5                               # BJD, about the start of Kepler data
    t = np.arange(start, start + 365.25 * years, CADENCE_D)

    quarter = ((t - start) // 93).astype(int)       # 90 d of data + 3 d gap
    in_q = (t - start) % 93
    keep = (in_q < 90) & (np.abs(in_q - 30) > 0.5) & (np.abs(in_q - 60) > 0.5)  # monthly downlinks
    keep &= rng.random(t.size) > 0.002              # a few random lost points
    t, quarter, in_q = t[keep], quarter[keep], in_q[keep]

    t0 = start + 10.3                               # first flare, fully inside the data
    f_orb = 1 / period

    # Flare scaled so that (peak - quiet level) = amplitude; quiet = median at 0.2 <= |phase| <= 0.4.
    def shape(time):
        return orbit.heartbeat_model(time, period, t0, e, 0.0, 0.0, 1.0, 0.0)
    grid = t0 + period * np.linspace(-0.5, 0.5, 200_001)
    g = shape(grid)
    ph = np.abs(grid - t0) / period
    g_quiet = np.median(g[(ph >= 0.2) & (ph <= 0.4)])
    flare = amplitude * (shape(t) - g_quiet) / (g.max() - g_quiet)

    pulsations = sum(puls_amp * np.sin(2 * np.pi * n * f_orb * (t - t0)) for n in (90, 91))

    offsets = 1 + 0.01 * rng.normal(size=quarter.max() + 1)
    drift = offsets[quarter] * (1 + 0.002 * np.sin(2 * np.pi * (t - start) / 365.25)) * (1 + 0.001 * in_q / 90)

    flux = drift * (1 + flare + pulsations) + rng.normal(0, noise, t.size)
    df = pd.DataFrame({
        "time_bjd": t, "flux": flux, "flux_err": np.full(t.size, noise),
        "mission": "Kepler", "segment": quarter + 1, "cadence_min": 29.4,
    })
    truth = {"period": period, "t0": t0, "e": e, "amplitude": amplitude,
             "f1": 90 * f_orb, "f2": 91 * f_orb,
             "flare": flare, "pulsations": pulsations, "drift": drift}
    return df, truth
