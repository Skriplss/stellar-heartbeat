"""Tests for the skeleton: stats, orbit, detrend, contract — all on synthetic data (no network)."""
import math

import numpy as np
import pytest

from core import catalog, contract, orbit, stats
from core.data import detrend
from core.synthetic import make_koi54_like


@pytest.fixture(scope="module")
def synth():
    return make_koi54_like(seed=0)


def flare_amplitude(time, flux, period, t0):
    """Peak of the binned phase profile minus the quiet level (median at 0.2 <= |phase| <= 0.4)."""
    phase = stats.fold(time, period, t0)
    centers, med, _err, _n = stats.bin_phase(phase, flux, nbins=401)  # odd: one bin centred on phase 0
    quiet = np.median(flux[(np.abs(phase) >= 0.2) & (np.abs(phase) <= 0.4)])
    return np.nanmax(med) - quiet


# --- stats ---------------------------------------------------------------

def test_mad_sigma_matches_gaussian_std():
    x = np.random.default_rng(1).normal(0, 2.0, 200_000)
    assert stats.mad_sigma(x) == pytest.approx(2.0, rel=0.01)


def test_find_runs_needs_n_consecutive_points():
    z = np.array([0, 4, 4, 0, 4, 4, 4, 0, 5, 5, 5, 5])
    assert stats.find_runs(z, k=3, n=3) == [(4, 6), (8, 11)]


def test_fold_range_and_flare_at_zero(synth):
    df, truth = synth
    phase = stats.fold(df.time_bjd.values, truth["period"], truth["t0"])
    assert phase.min() >= -0.5 and phase.max() < 0.5
    centers, med, err, n = stats.bin_phase(phase, df.flux.values / truth["drift"], nbins=401)
    assert abs(centers[np.nanargmax(med)]) < 0.01  # flare peak within 0.4 d of phase 0


def test_bin_phase_recovers_flare_amplitude(synth):
    df, truth = synth
    clean = df.flux.values / truth["drift"] - truth["pulsations"]  # flare + noise only
    amp = flare_amplitude(df.time_bjd.values, clean, truth["period"], truth["t0"])
    assert amp == pytest.approx(truth["amplitude"], rel=0.05)


def test_lomb_scargle_finds_harmonics_90_and_91(synth):
    df, truth = synth
    # the flare itself has power at every n * f_orb, so test on pulsations + noise
    t, f = df.time_bjd.values, df.flux.values / truth["drift"] - 1 - truth["flare"]
    T = t.max() - t.min()
    f_orb = 1 / truth["period"]
    freq, power, _level = stats.lomb_scargle(t, f, fmin=2.10, fmax=2.23)
    first = freq[np.argmax(power)]
    far = np.abs(freq - first) > 5 / T
    second = freq[far][np.argmax(power[far])]
    found = sorted([first, second])
    assert found[0] == pytest.approx(90 * f_orb, abs=1 / T)
    assert found[1] == pytest.approx(91 * f_orb, abs=1 / T)


# --- orbit ---------------------------------------------------------------

def test_kepler_equation_solved():
    M = np.linspace(-np.pi, np.pi, 1001)
    for e in (0.0, 0.5, 0.83, 0.95):
        E = orbit.eccentric_anomaly(M, e)
        resid = E - e * np.sin(E) - M
        assert np.max(np.abs(np.angle(np.exp(1j * resid)))) < 1e-9  # equal modulo 2 pi


def test_heartbeat_face_on_depends_only_on_e_and_peaks_at_periastron():
    P, tp, e = catalog.PERIOD, 100.0, 0.83
    t = np.linspace(tp - P / 2, tp + P / 2, 20001)
    a = orbit.heartbeat_model(t, P, tp, e, 0.0, 0.0, 1e-3, 0.0)
    b = orbit.heartbeat_model(t, P, tp, e, 0.0, 123.0, 1e-3, 0.0)
    assert np.allclose(a, b)
    assert abs(t[np.argmax(a)] - tp) < (t[1] - t[0]) * 1.5
    c = orbit.heartbeat_model(t, P, tp, 0.5, 0.0, 0.0, 1e-3, 0.0)
    assert not np.allclose(a, c)


# --- detrend -------------------------------------------------------------

def test_detrend_keeps_flare_amplitude(synth):
    df, truth = synth
    out = detrend(df, truth["period"], truth["t0"])  # same row order: df is already time-sorted
    before = flare_amplitude(df.time_bjd.values, df.flux.values / truth["drift"], truth["period"], truth["t0"])
    after = flare_amplitude(out.time_bjd.values, out.flux.values, truth["period"], truth["t0"])
    assert after >= 0.95 * before


# --- contract ------------------------------------------------------------

def test_validate_catches_missing_key():
    res = contract.Result(module="period", figures=[], numbers={"period": (41.8, "d")}, checks=[], explain="")
    with pytest.raises(ValueError, match="period_err"):
        contract.validate(res, contract.REQUIRED_KEYS["period"])


def test_validate_catches_bad_value_type():
    keys = ["period"]
    res = contract.Result(module="period", figures=[], numbers={"period": 41.8}, checks=[], explain="")
    with pytest.raises(ValueError):
        contract.validate(res, keys)


def test_check_rel_diff_and_ok():
    c = contract.Check("Период", 41.81, 41.805, "d", "Welsh+2011", 0.001)
    assert c.rel_diff == pytest.approx(0.005 / 41.805)
    assert c.ok
    assert not contract.Check("x", math.nan, 1.0, "", "", 0.1).ok


def test_stub_modules_return_valid_results():
    import modules.period
    import modules.profile
    import modules.tides
    for name, mod in (("period", modules.period), ("profile", modules.profile), ("tides", modules.tides)):
        contract.validate(mod.analyze(), contract.REQUIRED_KEYS[name])
