"""Orbital inclination i of KOI-54 recomputed from the spectroscopic numbers published by Welsh et al. 2011
(ApJS 197, 4, arXiv:1102.1730, Table 2).

A double-lined binary gives the velocity semi-amplitudes K1, K2 of both stars. Kepler's third law then gives
the "minimum mass":

    (M1 + M2) sin^3 i = P (K1 + K2)^3 (1 - e^2)^(3/2) / (2 pi G)

so with the masses known, sin^3 i = that / (M1 + M2).

Honest caveat: Welsh et al. give no masses that are independent of the light curve. M1, M2 in Table 2 come
from their joint fit of light curve + RVs, where i was a free parameter; the masses scale as 1 / sin^3 i
(their Section 5.5). So this script checks the consistency of their numbers, it does not measure i anew.

Run from the repo root:  python -m notebooks.D.inclination_from_rv
"""
import astropy.constants as const
import astropy.units as u
import numpy as np

N_DRAWS = 100_000
rng = np.random.default_rng(1)

# Welsh et al. 2011, Table 2: (value, 1-sigma error)
RV_ONLY = dict(K1=(9.16, 0.10), K2=(8.85, 0.10), P=(41.805, 0.014), e=(0.8315, 0.0032))       # "Fitting RV only"
JOINT = dict(K1=(9.04, 0.07), K2=(8.82, 0.09), P=(41.8050, 0.0003), e=(0.8335, 0.0005),       # "Fitting RV + light curve"
             M1=(2.33, 0.10), M2=(2.39, 0.12), i=(5.50, 0.10))
# Section 2.3: spectroscopic surface gravities (MOOG fit of Fe lines), log g in cgs
LOGG = dict(g1=(3.8, 0.2), g2=(4.1, 0.2))
RADII = dict(R1=2.20, R2=2.33)     # R_sun, Table 2, joint fit (used only in variant C)


def draw(pair):
    """N_DRAWS Gaussian random values with mean pair[0] and sigma pair[1]."""
    return rng.normal(pair[0], pair[1], N_DRAWS)


def minimum_mass(K1, K2, P, e):
    """(M1 + M2) sin^3 i in solar masses. K in km/s, P in days."""
    K = (K1 + K2) * u.km / u.s
    m = (P * u.day) * K**3 * (1 - e**2) ** 1.5 / (2 * np.pi * const.G)
    return m.to(u.M_sun).value


def inclination_deg(m_sin3i, m_total):
    """i in degrees from sin^3 i = m_sin3i / m_total (NaN where the ratio is > 1)."""
    s3 = np.asarray(m_sin3i / m_total, float)
    s3[(s3 <= 0) | (s3 > 1)] = np.nan
    return np.degrees(np.arcsin(np.cbrt(s3)))


def mass_from_logg(logg, R_sun):
    """M = g R^2 / G, g = 10**logg in cm/s^2. Returns solar masses."""
    g = 10**logg * u.cm / u.s**2
    return (g * (R_sun * u.R_sun) ** 2 / const.G).to(u.M_sun).value


def summary(name, i):
    i = i[np.isfinite(i)]
    lo, med, hi = np.percentile(i, [15.87, 50, 84.13])
    print(f"{name:62s} i = {med:5.2f} (+{hi - med:.2f} / -{med - lo:.2f}) deg   mean {i.mean():.2f} +- {i.std():.2f}")


def main():
    # P has an error too, but 0.014 d out of 41.8 d changes sin^3 i by 0.03%: kept fixed.
    m_total = draw(JOINT["M1"]) + draw(JOINT["M2"])

    # A. everything from the joint fit: should give back their i = 5.50 (pure consistency check)
    msin_a = minimum_mass(draw(JOINT["K1"]), draw(JOINT["K2"]), JOINT["P"][0], draw(JOINT["e"]))
    # B. velocities, period and e from the RV-only fit (no light curve), masses still from the joint fit
    msin_b = minimum_mass(draw(RV_ONLY["K1"]), draw(RV_ONLY["K2"]), RV_ONLY["P"][0], draw(RV_ONLY["e"]))
    # C. RV-only K, e; masses from the spectroscopic log g, but with the radii of the joint fit
    m_logg = mass_from_logg(draw(LOGG["g1"]), RADII["R1"]) + mass_from_logg(draw(LOGG["g2"]), RADII["R2"])

    print(f"(M1+M2) sin^3 i, joint K:   {np.median(msin_a):.5f} +- {msin_a.std():.5f} M_sun")
    print(f"(M1+M2) sin^3 i, RV-only K: {np.median(msin_b):.5f} +- {msin_b.std():.5f} M_sun")
    print(f"M1+M2 from log g + joint R: {np.median(m_logg):.2f} (16-84%: {np.percentile(m_logg, 15.87):.2f}"
          f"-{np.percentile(m_logg, 84.13):.2f}) M_sun;  joint fit: {JOINT['M1'][0] + JOINT['M2'][0]:.2f} M_sun")
    print()
    summary("A. joint K, e + joint masses (circular check)", inclination_deg(msin_a, m_total))
    summary("B. RV-only K, e + joint masses", inclination_deg(msin_b, m_total))
    summary("C. RV-only K, e + log g masses (joint radii)", inclination_deg(msin_b, m_logg))
    print(f"{'Welsh et al. 2011, Table 2 (joint fit)':62s} i = {JOINT['i'][0]:.2f} +- {JOINT['i'][1]:.2f} deg")


if __name__ == "__main__":
    main()
