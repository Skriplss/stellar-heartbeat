"""Renderer-independent scene of KOI-54, everything in solar radii (R_sun) and days.

The scene is plain JSON: bodies, their paths over one orbit, a light curve, reference orbits.
Any renderer (Plotly, three.js, ...) only draws it, so adding a body, a system or a view
never touches the physics here.
"""
import json

import numpy as np
from astropy import constants as const
from astropy import units as u

from core import catalog, data, orbit, stats


def teff_to_rgb(teff):
    """Approximate colour of a blackbody of temperature teff (K) as sRGB hex.
    Tanner Helland's fit to blackbody colours, valid 1000–40000 K."""
    x = teff / 100
    if x <= 66:
        r, g = 255, 99.4708025861 * np.log(x) - 161.1195681661
        b = 0 if x <= 19 else 138.5177312231 * np.log(x - 10) - 305.0447927307
    else:
        r = 329.698727446 * (x - 60) ** -0.1332047592
        g = 288.1221695283 * (x - 60) ** -0.0755148492
        b = 255
    return "#%02x%02x%02x" % tuple(int(np.clip(c, 0, 255)) for c in (r, g, b))


def semi_major_axis_rsun(m1, m2, period_d):
    """Kepler's third law: a^3 = G (M1 + M2) P^2 / (4 pi^2)."""
    a = (const.G * (m1 + m2) * const.M_sun * (period_d * u.day) ** 2 / (4 * np.pi ** 2)) ** (1 / 3)
    return a.to(u.R_sun).value


def light_curve(period, n_bins=600):
    """Real Kepler data folded on the period: days from the brightening peak, brightness change in %."""
    df = data.load_kepler()
    t0 = catalog.EPHEMERIS["t0"]
    df = data.detrend(df, period, t0)
    phase = stats.fold(df.time_bjd.values, period, t0)
    centers, med, _, _ = stats.bin_phase(phase, df.flux.values, n_bins)
    ok = np.isfinite(med)
    return {"t": (centers[ok] * period).round(4).tolist(), "flux": ((med[ok] - 1) * 100).round(5).tolist()}


def build_scene(n_frames=720):
    P, e, i = catalog.PERIOD, catalog.ECC, catalog.INCL
    m1, m2 = catalog.MASS
    r1, r2 = catalog.RADIUS
    t1, t2 = catalog.TEFF
    a = semi_major_axis_rsun(m1, m2, P)

    # Relative orbit, periastron at t = 0, uniform steps in TIME (so the stars visibly rush at periastron).
    t = np.linspace(-P / 2, P / 2, n_frames, endpoint=False)
    nu = orbit.true_anomaly(t, P, 0.0, e)
    r = a * orbit.separation(nu, e)
    x, y = r * np.cos(nu), r * np.sin(nu)
    # Both stars circle the centre of mass; their distances from it are inversely proportional to mass.
    k1, k2 = m2 / (m1 + m2), m1 / (m1 + m2)

    au = (1 * u.au).to(u.R_sun).value
    return {
        "name": catalog.NAME, "units": "R_sun", "period_d": P, "e": e, "incl_deg": i, "a": round(a, 3),
        "bodies": [
            {"name": "Star A", "R": r1, "mass": m1, "teff": t1, "color": teff_to_rgb(t1)},
            {"name": "Star B", "R": r2, "mass": m2, "teff": t2, "color": teff_to_rgb(t2)},
        ],
        "frames": {
            "t": t.round(5).tolist(),
            "sep": r.round(4).tolist(),
            "xy": [(-k1 * np.c_[x, y]).round(4).tolist(), (k2 * np.c_[x, y]).round(4).tolist()],
        },
        "lc": light_curve(P),
        "refs": [
            {"name": "Mercury's orbit", "a": 0.387098 * au, "e": 0.2056},
            {"name": "Earth's orbit", "a": 1.0 * au, "e": 0.0167},
        ],
        "sun": {"name": "Sun", "R": 1.0, "color": teff_to_rgb(5772)},
    }


if __name__ == "__main__":
    s = build_scene()
    print(json.dumps({k: s[k] for k in ("a", "bodies")}, indent=1))
    print("periastron separation", min(s["frames"]["sep"]), "apastron", max(s["frames"]["sep"]))
