"""Orbit of an eccentric binary and the heartbeat (tidal brightening) model.

The one shared model of the flare. Modules must not write their own Kepler solver.
"""
import numpy as np


def eccentric_anomaly(M, e, tol=1e-10, max_iter=100):
    """Solve Kepler's equation E - e sin E = M for E (radians), vectorised.

    M — mean anomaly (rad), e — eccentricity (0 <= e < 1).
    Newton's method: E <- E - (E - e sin E - M) / (1 - e cos E), until |step| < tol.
    Start E0 = M + 0.85 e sign(sin M) (Danby), which converges for high e too.
    """
    M = np.mod(np.asarray(M, float) + np.pi, 2 * np.pi) - np.pi
    E = M + 0.85 * e * np.sign(np.sin(M))
    for _ in range(max_iter):
        step = (E - e * np.sin(E) - M) / (1 - e * np.cos(E))
        E = E - step
        if np.all(np.abs(step) < tol):
            break
    return E


def true_anomaly(t, period, tp, e):
    """Angle of the star on its orbit measured from periastron, nu (rad).

    M = 2 pi (t - tp) / P             mean anomaly; tp = time of periastron
    E from E - e sin E = M            eccentric anomaly
    nu = 2 arctan( sqrt((1+e)/(1-e)) tan(E/2) )
    Computed as 2 arctan2(sqrt(1+e) sin(E/2), sqrt(1-e) cos(E/2)) — the same formula
    without the division by zero at E = pi.
    """
    M = 2 * np.pi * (np.asarray(t, float) - tp) / period
    E = eccentric_anomaly(M, e)
    return 2 * np.arctan2(np.sqrt(1 + e) * np.sin(E / 2), np.sqrt(1 - e) * np.cos(E / 2))


def separation(nu, e):
    """Distance between the stars in units of the semi-major axis a.

    r / a = (1 - e^2) / (1 + e cos nu);  smallest at periastron (nu = 0): r/a = 1 - e.
    """
    return (1 - e**2) / (1 + e * np.cos(nu))


def heartbeat_model(t, period, tp, e, i_deg, omega_deg, S, C):
    """Tidal brightening, Kumar, Ao & Quataert 1995, in the form of Thompson et al. 2012:

    dF/F = S * [1 - 3 sin^2(i) sin^2(nu - omega)] / (r/a)^3 + C

    t — time (d), period — P (d), tp — time of periastron, e — eccentricity,
    i_deg — inclination (deg, 0 = orbit face-on), omega_deg — argument of periastron (deg),
    S — amplitude scale, C — level offset, nu — true anomaly, r/a — separation().

    Sign convention: this project uses sin^2(nu - omega). Some papers write (nu + omega);
    the fitted omega then differs in sign. The 1/r^3 is the tidal force falling with distance.
    """
    nu = true_anomaly(t, period, tp, e)
    r = separation(nu, e)
    i, w = np.radians(i_deg), np.radians(omega_deg)
    return S * (1 - 3 * np.sin(i) ** 2 * np.sin(nu - w) ** 2) / r**3 + C
