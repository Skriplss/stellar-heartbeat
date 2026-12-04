"""Catalog values for KOI-54 (HD 187091, KIC 8112039).

Source for every number unless noted: Welsh et al. 2011, ApJS 197, 4,
"KOI-54: The Kepler Discovery of Tidally Excited Pulsations and Brightenings
in a Highly Eccentric Binary", https://arxiv.org/abs/1102.1730

Units: days, K, solar masses/radii, amplitudes as fractions (0.007 = 0.7%).
"""
import json
from pathlib import Path

SOURCE = "Welsh et al. 2011, ApJS 197, 4 (arXiv:1102.1730)"

KIC = 8112039           # Kepler Input Catalog id; abstract
NAME = "KOI-54"
HD = 187091             # Henry Draper catalog id; abstract
V_MAG = 8.38            # V magnitude; section 1

PERIOD = 41.805         # orbital period, d; section 4 (Table 2: 41.8050 +- 0.0003)
ECC = 0.83              # eccentricity; abstract (Table 2: 0.8335 +- 0.0005)
INCL = 5.5              # orbital inclination, deg; abstract (Table 2: 5.50 +- 0.10)

TEFF = (8500, 8800)     # effective temperatures of the two stars, K (+-200); section 2.3
MASS = (2.33, 2.40)     # M_sun, evolutionary-model masses as given in the project brief.
                        # TODO(Dmitry): Table 2 reportedly lists 2.33 +- 0.10 and 2.39 +- 0.12 — check.
RADIUS = (2.33, 2.20)   # R_sun, as given in the project brief.
                        # TODO(Dmitry): Table 2 reportedly lists R1 = 2.20, R2 = 2.33 (star 1 = less massive) — check order.

HEARTBEAT_AMP = 0.007   # periastron brightening, "about 0.7%"; section 2.1
BEAT_AMP = 0.001        # beat pattern of the two main pulsations, "about 0.1%"; section 2.1

F1 = 2.15286            # 1/d, pulsation at exactly 90 * f_orb; section 4 / Table 3
F2 = 2.17680            # 1/d, pulsation at exactly 91 * f_orb; section 4 / Table 3

# t0 (BJD) = time of maximum of the first complete brightening. It is measured from the data by
# core.data on the first load and cached in cache/ephemeris.json; until then it is None.
EPHEMERIS = {"period": PERIOD, "t0": None}

EPHEMERIS_FILE = Path(__file__).resolve().parent.parent / "cache" / "ephemeris.json"
if EPHEMERIS_FILE.exists():
    EPHEMERIS["t0"] = json.loads(EPHEMERIS_FILE.read_text())["t0"]
