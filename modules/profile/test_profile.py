"""Tests for the profile module: filters, shape numbers and fit on curves with a known answer."""
import numpy as np
import pandas as pd
import pytest

from core import orbit
from core.contract import REQUIRED_KEYS, validate
from core.synthetic import make_koi54_like
from modules.profile import filters
from modules.profile.analysis import (analyze, fit_heartbeat, mean_profile, periastron_distance_rstar,
                                      semi_major_axis, shape_numbers)

P = 41.805
TO_HOURS = P * 24  # 1 phase unit = P days = P * 24 hours


def synthetic(seed=0, puls_amp=0.0005):
    """Synthetic raw light curve (no NASA flags: quality = 0) and its truth."""
    df, truth = make_koi54_like(seed=seed, puls_amp=puls_amp)
    return df.assign(quality=0), truth


def synthetic_profile(seed=0, puls_amp=0.0005):
    df, truth = synthetic(seed, puls_amp)
    clean, _report = filters.clean_sap(df, truth["period"], truth["t0"])
    return mean_profile(clean, truth["period"], truth["t0"]), truth


# --- filters ---------------------------------------------------------------

def test_quality_filter_drops_only_bad_flags():
    # Kepler bit 32 = desaturation event (bad), bit 128 = cosmic ray already corrected by NASA (information only)
    df = pd.DataFrame({"time_bjd": [1.0, 2.0, 3.0], "flux": 1.0, "flux_err": 1e-4, "mission": "Kepler",
                       "segment": 1, "cadence_min": 29.4, "quality": [0, 32, 128]})
    kept, removed = filters.drop_bad_quality(df)
    assert removed == 1 and list(kept.quality) == [0, 128]


def test_outlier_filter_removes_spikes_but_not_a_smooth_pulsating_curve():
    # Regression: with a 5-point running median a smooth curve gives residual exactly 0 for most points,
    # MAD of the residuals = 0 and every other point was thrown away (20% of KOI-54). Not any more.
    rng = np.random.default_rng(0)
    t = np.arange(0, 60, 29.4 / 1440)
    flux = 1 + 5e-4 * np.sin(2 * np.pi * t / 0.46) + rng.normal(0, 3e-5, t.size)   # 11-h ripple + noise
    spikes = rng.choice(np.arange(10, t.size - 10), 10, replace=False)
    flux[spikes] += 3e-3
    df = pd.DataFrame({"time_bjd": t + 2455000.0, "flux": flux, "flux_err": 3e-5, "mission": "Kepler",
                       "segment": 1, "cadence_min": 29.4, "quality": 0})
    # period 1000 d, flare at day 500: the whole curve is far from any flare, so no point is protected
    kept, removed = filters.drop_outliers(df, 1000.0, t0=2455000.0 + 500)
    assert not np.isin(df.time_bjd.values[spikes], kept.time_bjd.values).any()     # every spike is gone
    assert removed - 10 < 0.005 * t.size                                         # almost nothing else


def test_flare_windows_remove_drift_and_keep_only_complete_flares():
    df, truth = synthetic(seed=0, puls_amp=0.0)
    df = filters.normalise_segments(df, truth["period"], truth["t0"])
    kept, info = filters.flare_windows(df, truth["period"], truth["t0"])
    phase = (kept.time_bjd.values - truth["t0"]) / truth["period"]
    assert np.abs(phase - np.round(phase)).max() < 0.1                          # only flare windows are left
    assert info["flares_dropped"] >= 1 and info["flares_kept"] >= 25    # gaps and quarter borders cut a few
    # after dividing by the line the drift is gone: flux / (1 + flare) is flat within the noise
    truth_flare = pd.Series(truth["flare"], index=df.time_bjd.values).reindex(kept.time_bjd.values).values
    assert np.std(kept.flux.values / (1 + truth_flare)) < 3e-4


def flat_flares(segments):
    """Flat light curve around flares at t0 + n*P. segments: [(segment, cadence_min, t_start, t_end)]."""
    parts = []
    for seg, cad, a, b in segments:
        t = np.arange(a, b, cad / 1440)
        parts.append(pd.DataFrame({"time_bjd": t, "flux": 1.0, "flux_err": 1e-4, "mission": "TESS",
                                   "segment": seg, "cadence_min": cad, "quality": 0}))
    return pd.concat(parts, ignore_index=True)


def test_flare_coverage_uses_each_segment_own_cadence():
    # Regression: a fully covered flare in a 10-min sector was dropped as "incomplete" because the
    # expected number of points came from the 2-min cadence of another sector.
    df = flat_flares([(1, 2.0, 1000.0, 1020.0),                      # flare at 1010, 2-min cadence
                      (2, 10.0, 1000.0 + 2 * P, 1020.0 + 2 * P)])    # flare at 1010 + 2P, 10-min cadence
    _kept, info = filters.flare_windows(df, P, t0=1010.0)
    assert info["flares_kept"] == 2 and info["flares_dropped"] == 0


def test_flare_on_the_border_of_two_segments_is_dropped():
    # Each quarter/sector is normalised on its own: the level can jump at the border, so no single drift line.
    df = flat_flares([(1, 2.0, 1000.0, 1010.5), (2, 2.0, 1010.5, 1020.0)])
    _kept, info = filters.flare_windows(df, P, t0=1010.0)
    assert info["flares_kept"] == 0 and info["flares_dropped"] == 1


def test_clean_sap_report_adds_up_for_each_mission():
    df, truth = synthetic(seed=0)
    df = pd.concat([df, df.assign(mission="TESS", time_bjd=df.time_bjd + 3650)], ignore_index=True)
    clean, report = filters.clean_sap(df, truth["period"], truth["t0"])
    for m in ("Kepler", "TESS"):
        n_in, n_out = (df.mission == m).sum(), (clean.mission == m).sum()
        assert report[f"{m}: removed"].sum() == n_in - n_out
        assert report[f"{m}: left"].iloc[0] == n_in and report[f"{m}: left"].iloc[-1] == n_out


# --- shape numbers -----------------------------------------------------------

def gaussian_flare(sigma_left, sigma_right):
    """Quiet level 1 plus a 0.7% peak at phase 0, Gaussian on each side with its own width."""
    x = np.linspace(-0.5, 0.5, 100_001)
    sigma = np.where(x < 0, sigma_left, sigma_right)
    return x, 1 + 0.007 * np.exp(-x**2 / (2 * sigma**2))


def test_fwhm_and_rise_of_a_gaussian():
    # Gaussian: half maximum at +-sigma*sqrt(2 ln 2), 10% level at +-sigma*sqrt(2 ln 10).
    s = 0.005
    x, y = gaussian_flare(s, s)
    res = shape_numbers(x, y, P)
    assert res["fwhm"] == pytest.approx(2 * np.sqrt(2 * np.log(2)) * s * TO_HOURS, rel=1e-3)
    assert res["rise_time"] == pytest.approx(np.sqrt(2 * np.log(10)) * s * TO_HOURS, rel=1e-3)
    assert res["asymmetry"] == pytest.approx(1.0, rel=1e-3)
    assert res["amplitude"] == pytest.approx(0.007, rel=1e-3)


def test_asymmetry_is_decay_over_rise():
    x, y = gaussian_flare(0.004, 0.006)
    assert shape_numbers(x, y, P)["asymmetry"] == pytest.approx(1.5, rel=1e-3)


def test_synthetic_profile_has_the_width_of_the_model_put_in():
    # Without pulsations: this checks the code. With them the ripple shifts the peak by ~2 h and gives
    # asymmetry ~0.65 — physics, not a bug; shown on the slides, not tested here.
    (centers, med, _err), truth = synthetic_profile(seed=0, puls_amp=0.0)
    ours = shape_numbers(centers, med, truth["period"])

    # The same numbers on the noiseless model (face-on, e from truth): what the data should give.
    x = np.linspace(-0.1, 0.1, 20_001)
    clean = orbit.heartbeat_model(x * truth["period"], truth["period"], 0.0, truth["e"], 0.0, 0.0, 1.0, 0.0)
    expected = shape_numbers(x, clean, truth["period"])

    assert ours["fwhm"] == pytest.approx(expected["fwhm"], abs=0.5)        # hours
    assert ours["amplitude"] == pytest.approx(truth["amplitude"], rel=0.05)
    assert ours["asymmetry"] == pytest.approx(1.0, abs=0.05)
    assert ours["peak_phase"] == pytest.approx(0.0, abs=1e-9)                # the bin centred on phase 0


# --- fit -------------------------------------------------------------------

@pytest.mark.parametrize("seed", [0, 1, 2])
def test_fit_returns_the_orbit_put_into_synthetic_data(seed):
    # No pulsations: this checks the code. e and the time of periastron must come back within the errors.
    (centers, med, err), truth = synthetic_profile(seed=seed, puls_amp=0.0)
    fit = fit_heartbeat(centers, med, err, truth["period"])
    assert abs(fit["e"] - truth["e"]) < max(3 * fit["e_err"], 0.005)
    assert fit["tp"] == pytest.approx(0.0, abs=0.01)                     # days from t0


def test_fit_with_pulsation_ripple_stays_within_the_task_tolerance():
    # The 90/91 ripple is not in the model (task rule), so it biases e. The task allows 0.05.
    (centers, med, err), truth = synthetic_profile(seed=0)
    fit = fit_heartbeat(centers, med, err, truth["period"])
    assert fit["e"] == pytest.approx(truth["e"], abs=0.05)


def test_periastron_distance_of_koi54_is_about_six_stellar_radii():
    rp = periastron_distance_rstar(0.83)
    assert rp == pytest.approx(6.0, rel=0.3)                              # Ogilvie 2014: ~6 R*


def test_kepler_third_law_gives_one_au_for_the_earth():
    a = semi_major_axis(365.25, 1.0)                                      # days, solar masses
    assert a.to("au").value == pytest.approx(1.0, rel=1e-3)


def test_analyze_on_synthetic_returns_all_required_keys():
    df, truth = synthetic(seed=0)
    res = validate(analyze(df, {"period": P, "t0": truth["t0"]}), REQUIRED_KEYS["profile"])
    assert all(np.isfinite(v) for v, _unit in res.numbers.values())
    assert len(res.checks) == 3 and res.figures and res.explain


def test_parameter_slider_shows_our_profile_and_one_model_at_a_time():
    from modules.profile import figures
    (centers, med, err), truth = synthetic_profile(seed=0, puls_amp=0.0)
    fit = fit_heartbeat(centers, med, err, truth["period"])
    for name, values in (("e", [0.6, 0.8]), ("i", [0, 45, 90]), ("omega", [0, 90])):
        fig = figures.param_slider(centers, med, fit, truth["period"], name, values)
        assert len(fig.data) == 1 + len(values) + 1                # our profile + one curve per value (+ fitted)
        assert sum(bool(tr.visible) for tr in fig.data[1:]) == 1    # only the selected model is drawn
        assert len(fig.layout.sliders[0].steps) == len(fig.data) - 1


def test_figures_do_not_need_webgl():
    # Scattergl draws nothing in a browser without WebGL ("WebGL is not supported"): use plain Scatter.
    df, truth = synthetic(seed=0)
    res = analyze(df, {"period": P, "t0": truth["t0"]})
    kinds = {tr.type for fig in res.figures if not isinstance(fig, pd.DataFrame) for tr in fig.data}
    assert "scattergl" not in kinds
