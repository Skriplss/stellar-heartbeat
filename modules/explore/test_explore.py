"""Tests of the "Other stars" pipeline on synthetic data, where the true answer is known. Offline, fast.
Run: .venv/Scripts/python.exe -m pytest -q modules/explore"""
import numpy as np
import pandas as pd
import pytest

from core import orbit
from core.synthetic import CADENCE_D, make_koi54_like
from modules.explore import analysis, data


def kepler_like_times(years=1.5, seed=0):
    """Kepler long cadence with 90-d quarters and 3-d gaps, like core.synthetic."""
    start = 2454964.5
    t = np.arange(start, start + 365.25 * years, CADENCE_D)
    keep = ((t - start) % 93) < 90
    keep &= np.random.default_rng(seed).random(t.size) > 0.002
    t = t[keep]
    return t, ((t - start) // 93).astype(int) + 1


def table(t, flux, segment, noise):
    return pd.DataFrame({"time_bjd": t, "flux": flux, "flux_err": np.full(t.size, noise),
                         "mission": "Kepler", "segment": segment, "cadence_min": 29.4})


@pytest.fixture(scope="module")
def koi_like():
    """make_koi54_like with another period and e: 10.9 d, e = 0.65, pulsations at harmonics 90 and 91."""
    df, truth = make_koi54_like(seed=3, years=1.5, period=10.9, e=0.65)
    return df, truth, analysis.analyze(df)


@pytest.fixture(scope="module")
def inclined():
    """Not face-on: i = 40 deg, omega = 60 deg, e = 0.5, P = 7.3 d, two tidal oscillations at harmonics 12 and 17."""
    rng = np.random.default_rng(5)
    period, e, tp = 7.3, 0.5, 2454970.0
    t, segment = kepler_like_times(seed=5)
    beat = orbit.heartbeat_model(t, period, tp, e, 40.0, 60.0, 0.0004, 0.0)
    puls = 0.0003 * np.sin(2 * np.pi * 12 / period * (t - tp)) + 0.0002 * np.sin(2 * np.pi * 17 / period * (t - tp) + 1)
    drift = (1 + 0.005 * rng.normal(size=segment.max() + 1))[segment] * (1 + 0.0005 * (t - t.min()) / 365)
    noise = 0.0001
    flux = drift * (1 + beat + puls) + rng.normal(0, noise, t.size)
    truth = {"period": period, "e": e, "n": (12, 17)}
    return truth, analysis.analyze(table(t, flux, segment, noise))


def number(res, key):
    return res["numbers"][key][0]


# --- data -------------------------------------------------------------------

@pytest.mark.parametrize("typed, expected", [
    ("KOI-51", "KOI-51"), (" koi 51 ", "KOI-51"), ("koi51", "KOI-51"), ("kic8112039", "KIC 8112039"),
    ("8112039", "KIC 8112039"), ("TIC  123", "TIC 123"), ("HD  187091", "HD 187091")])
def test_normalise_query(typed, expected):
    assert data.normalise_query(typed) == expected


def test_kic_needs_no_network():
    assert data.resolve("KIC 8112039") == 8112039


def test_unreachable_mast_gives_a_clear_error(monkeypatch, tmp_path):
    import lightkurve as lk

    def offline(*args, **kwargs):
        raise ConnectionError("no route to host")

    monkeypatch.setattr(lk, "search_lightcurve", offline)
    monkeypatch.setattr(data, "NAMES_FILE", tmp_path / "targets.json")
    monkeypatch.setattr(data, "EXPLORE", tmp_path)
    with pytest.raises(data.MastUnavailable, match="no route to host"):
        data.resolve("KOI-99999")
    with pytest.raises(data.MastUnavailable):
        data.load_raw(99999999)


# --- period -------------------------------------------------------------------

def test_comb_finds_the_period_not_a_multiple(koi_like):
    df, truth, _ = koi_like
    lc = analysis.rough_clean(df.assign(quality=0))
    comb = analysis.comb_period(lc.time_bjd.values, lc.flux.values)
    assert comb["period"] == pytest.approx(truth["period"], rel=0.002)


def test_comb_is_not_fooled_by_slow_drift():
    """e = 0.9: the comb is spread over many weak teeth, and the quarter offsets and yearly drift of the
    synthetic curve put strong power at low frequencies. A long trial period (16 P) must not win."""
    df, truth = make_koi54_like(seed=1, years=1.5, period=8.0, e=0.9)
    lc = analysis.rough_clean(df.assign(quality=0))
    comb = analysis.comb_period(lc.time_bjd.values, lc.flux.values)
    assert comb["period"] == pytest.approx(truth["period"], rel=0.002)


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_comb_is_not_fooled_by_red_noise(seed):
    """Real SAP has slow, smooth noise (red noise): lots of power at low frequencies. A trial period 2-3x
    too long puts more teeth there, and with raw power it won (KIC 8264510 came out as 5 P)."""
    from scipy.ndimage import uniform_filter1d
    rng = np.random.default_rng(seed)
    t, segment = kepler_like_times(seed=seed)
    period = 5.6867
    beat = orbit.heartbeat_model(t, period, 2454970.0, 0.34, 29.0, 300.0, 0.0006, 0.0)
    red = uniform_filter1d(np.cumsum(rng.normal(0, 1, t.size)), 48)
    flux = 1 + beat + 0.002 * (red - red.mean()) / red.std() + rng.normal(0, 0.0001, t.size)
    lc = analysis.rough_clean(table(t, flux, segment, 0.0001).assign(quality=0))
    comb = analysis.comb_period(lc.time_bjd.values, lc.flux.values)
    assert comb["period"] == pytest.approx(period, rel=0.002)


@pytest.mark.parametrize("years, period, e", [(4.0, 41.805, 0.83), (2.0, 41.805, 0.83), (2.0, 20.0, 0.9)])
def test_comb_returns_the_period_not_a_fraction(years, period, e):
    """A sharp brightening has strong harmonics far beyond the 20th, so P/2 and P/3 score as high as P
    (on 2 years of KOI-54-like data P/3 even won). The multiple test must climb back to P."""
    df, truth = make_koi54_like(seed=0, years=years, period=period, e=e)
    lc = analysis.rough_clean(df.assign(quality=0))
    comb = analysis.comb_period(lc.time_bjd.values, lc.flux.values)
    assert comb["period"] == pytest.approx(period, rel=0.002)


def test_period_from_timing_matches_truth(koi_like):
    _, truth, res = koi_like
    p, err = number(res, "period"), number(res, "period_err")
    assert res["period_method"] == "timing"
    assert 0 < err < 1e-3
    assert abs(p - truth["period"]) < max(3 * err, 2e-4)


def test_amplitude_matches_truth(koi_like):
    _, truth, res = koi_like
    assert number(res, "amplitude") == pytest.approx(truth["amplitude"], rel=0.1)


# --- profile -------------------------------------------------------------------

def test_eccentricity_face_on(koi_like):
    _, truth, res = koi_like
    assert number(res, "e") == pytest.approx(truth["e"], abs=0.04)


def test_eccentricity_inclined(inclined):
    truth, res = inclined
    assert number(res, "period") == pytest.approx(truth["period"], rel=1e-3)
    assert number(res, "e") == pytest.approx(truth["e"], abs=0.06)


# --- tides -------------------------------------------------------------------

def test_tidal_harmonics_90_91(koi_like):
    _, _, res = koi_like
    harmonic = res["modes"][res["modes"].harmonic]
    assert {90, 91} <= set(harmonic.n.round().astype(int))


def test_tidal_harmonics_inclined(inclined):
    truth, res = inclined
    harmonic = res["modes"][res["modes"].harmonic]
    assert set(truth["n"]) <= set(harmonic.n.round().astype(int))


# --- verdict and robustness ----------------------------------------------------

def test_heartbeat_is_recognised(koi_like, inclined):
    assert koi_like[2]["verdict"]["is_heartbeat"]
    assert inclined[1]["verdict"]["is_heartbeat"]


def test_transits_are_not_a_heartbeat():
    """Box-shaped dips (a transiting planet) every 10.4 d: periodic, but no brightenings."""
    rng = np.random.default_rng(7)
    t, segment = kepler_like_times(seed=7)
    phase = ((t - 2454970.0) / 10.4 + 0.5) % 1 - 0.5
    flux = 1 - 0.003 * (np.abs(phase * 10.4) < 0.08) + rng.normal(0, 0.0001, t.size)
    res = analysis.analyze(table(t, flux, segment, 0.0001))
    assert not res["verdict"]["is_heartbeat"]
    assert number(res, "period") == pytest.approx(10.4, rel=0.002)


def test_deep_narrow_eclipse_period_not_a_fraction():
    """Like KOI-51.01 (Kepler false positive, P = 10.43 d, depth ~2.9%, 3.9 h): a sharp dip has strong
    harmonics far beyond 20, so P/2, P/4 score as high as P. The comb must still return P."""
    rng = np.random.default_rng(11)
    t, segment = kepler_like_times(seed=11)
    phase = ((t - 2454970.0) / 10.4311 + 0.5) % 1 - 0.5
    flux = 1 - 0.029 * (np.abs(phase * 10.4311) < 3.9 / 48) + rng.normal(0, 0.0001, t.size)
    lc = analysis.rough_clean(table(t, flux, segment, 0.0001).assign(quality=0))
    comb = analysis.comb_period(lc.time_bjd.values, lc.flux.values)
    assert comb["period"] == pytest.approx(10.4311, rel=0.002)


def test_pure_noise_runs_and_says_no():
    t, segment = kepler_like_times(years=0.5, seed=9)
    flux = 1 + np.random.default_rng(9).normal(0, 0.0001, t.size)
    res = analysis.analyze(table(t, flux, segment, 0.0001))
    assert not res["verdict"]["is_heartbeat"]
    assert res["explain"]


def test_figures_build(koi_like):
    figs = analysis.figures(koi_like[2])
    assert len(figs) >= 5
    assert all(trace.type != "scattergl" for fig in figs.values() for trace in fig.data)
