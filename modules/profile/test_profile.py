"""Tests for the profile module: filters, shape numbers and fit on curves with a known answer."""
import numpy as np
import pandas as pd
import pytest

from core import orbit
from core.contract import REQUIRED_KEYS, validate
from core.synthetic import make_koi54_like
from modules.profile import analysis, figures, filters
from modules.profile.analysis import (analyze, bootstrap_e, fit_heartbeat, mean_profile,
                                      periastron_distance_rstar, semi_major_axis, shape_numbers)

P = 41.805
TO_HOURS = P * 24  # 1 phase unit = P days = P * 24 hours


@pytest.fixture(autouse=True)
def few_bootstrap_draws(monkeypatch):
    monkeypatch.setattr(analysis, "N_BOOT", 5)       # analyze() only has to run here, not give a good error
    monkeypatch.setattr(analysis, "SCAN_E", np.array([0.78, 0.83, 0.88]))   # and the chi^2 valley only drawn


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
        assert report[f"{m}: odstránené"].sum() == n_in - n_out
        assert report[f"{m}: zostáva"].iloc[0] == n_in and report[f"{m}: zostáva"].iloc[-1] == n_out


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


def test_fit_with_fixed_inclination_keeps_it_and_returns_the_orbit():
    # i and omega are not constrained at i ~ 5 deg and trade off with e: we fix i at the catalog value.
    (centers, med, err), truth = synthetic_profile(seed=0, puls_amp=0.0)
    fit = fit_heartbeat(centers, med, err, truth["period"], i_fixed=5.5)
    assert fit["i"] == 5.5 and fit["i_err"] == 0.0
    assert abs(fit["e"] - truth["e"]) < max(3 * fit["e_err"], 0.005)


@pytest.mark.parametrize("seed", range(5))
def test_ripple_shifts_e_by_less_than_the_quoted_systematic(seed):
    # Two modes of 0.1% each: about twice the ripple left in KOI-54's residuals. Bootstrap cannot see this
    # error (the ripple repeats in every flare), so it is quoted separately as RIPPLE_SYS.
    (centers, med, err), truth = synthetic_profile(seed=seed, puls_amp=0.001)
    fit = fit_heartbeat(centers, med, err, truth["period"], i_fixed=5.5)
    assert abs(fit["e"] - truth["e"]) <= analysis.RIPPLE_SYS


def test_fit_with_fixed_e_keeps_it():
    (centers, med, err), truth = synthetic_profile(seed=0, puls_amp=0.0)
    fit = fit_heartbeat(centers, med, err, truth["period"], e_fixed=0.8, i_fixed=5.5)
    assert fit["e"] == 0.8 and fit["e_err"] == 0.0 and fit["i"] == 5.5


def test_chi2_scan_has_its_minimum_at_the_e_put_in():
    # chi^2 of the best fit at each fixed e: the lowest point must be the true e (no ripple: checks the code)
    (centers, med, err), truth = synthetic_profile(seed=0, puls_amp=0.0)
    e_values = np.arange(0.75, 0.91, 0.02)
    chi2 = analysis.chi2_scan(centers, med, err, truth["period"], e_values, i_fixed=5.5)
    assert abs(e_values[np.argmin(chi2)] - truth["e"]) <= 0.01


def test_bootstrap_over_flares_gives_a_small_positive_error():
    df, truth = synthetic(seed=0)
    clean, _report = filters.clean_sap(df, truth["period"], truth["t0"])
    sigma = bootstrap_e(clean, truth["period"], truth["t0"], i_fixed=5.5, n=20)
    assert 0 < sigma < 0.02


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


def test_shape_numbers_in_the_result_are_not_fooled_by_the_ripple():
    # Synthetic flare is face-on (i = 0): symmetric. On the raw profile the default ripple makes
    # asymmetry 0.65 and narrows the FWHM; the Result takes the shape from the smooth fitted model.
    df, truth = synthetic(seed=0)
    res = analyze(df, {"period": P, "t0": truth["t0"]})
    x = np.linspace(-0.1, 0.1, 20_001)
    clean = orbit.heartbeat_model(x * P, P, 0.0, truth["e"], 0.0, 0.0, 1.0, 0.0)
    assert res.numbers["asymmetry"][0] == pytest.approx(1.0, abs=0.05)
    assert res.numbers["fwhm"][0] == pytest.approx(shape_numbers(x, clean, P)["fwhm"], abs=0.5)


def test_running_mean_over_one_ripple_period_removes_the_ripple():
    x = np.linspace(-0.1, 0.1, 1001)                      # NBINS-like step: 11 bins = 1/91 of the orbit
    ripple = 1e-3 * np.sin(2 * np.pi * 90 * x)
    smooth = analysis.running_mean_one_ripple(x, 1 + ripple)
    assert np.abs(smooth[50:-50] - 1).max() < 5e-5         # >95% of the 0.1% ripple is gone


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


def raw_two_quarters():
    t = np.arange(0, 360, 29.4 / 1440)
    return pd.DataFrame({"time_bjd": t + 2454953.5, "flux": 1e5 * (1 + 0.03 * (t // 90 % 2)), "flux_err": 10.0,
                         "mission": "Kepler", "segment": (t // 90).astype(int) + 8, "cadence_min": 29.4, "quality": 0})


def test_raw_lightcurve_y_axis_fits_the_data():
    # Regression: plotly's autorange made room for the arrow label and the quarter labels, the axis stretched
    # to 0.8-1.2 and the 0.7% flares became invisible.
    from modules.profile import figures
    fig = figures.raw_lightcurve(raw_two_quarters(), P, 2454953.5)
    ys = np.concatenate([np.asarray(tr.y) for tr in fig.data])
    lo, hi = fig.layout.yaxis.range
    assert lo < ys.min() and hi > ys.max() and (hi - lo) < 1.5 * (ys.max() - ys.min())


def test_labels_have_light_text_on_dark_boxes():
    # Streamlit's theme paints annotation text on its own: a label box must set its text colour itself.
    df, truth = synthetic(seed=0)
    res = analyze(df, {"period": P, "t0": truth["t0"]})
    figs = [f for f in res.figures if not isinstance(f, pd.DataFrame)] + [figures.raw_lightcurve(raw_two_quarters(), P, 2454953.5)]
    boxes = [a for f in figs for a in f.layout.annotations if a.bgcolor]
    assert boxes and all(a.bgcolor == figures.LABEL_BG and a.font.color == figures.INK for a in boxes)


def test_slider_labels_are_rounded_for_display():
    # The fitted value was shown as "120,267°" next to "120°": angles in whole degrees (i to 0.1°), e to 0.001.
    from modules.profile import figures
    (centers, med, err), truth = synthetic_profile(seed=0, puls_amp=0.0)
    fit = {**fit_heartbeat(centers, med, err, truth["period"]), "i": 5.5, "omega": 120.267}
    for name, decimals in (("omega", 0), ("i", 1), ("e", 3)):
        fig = figures.param_slider(centers, med, fit, truth["period"], name)
        labels = [s.label.split("°")[0].split(" ")[0] for s in fig.layout.sliders[0].steps]
        assert all(len(lab.split(",")[1]) <= decimals if "," in lab else True for lab in labels), labels
        assert len(labels) == len(set(labels))                     # no "120°" twice


def test_kepler_vs_tess_states_no_unverified_cause():
    df, truth = synthetic(seed=0)
    df = pd.concat([df, df.assign(mission="TESS", time_bjd=df.time_bjd + 3650)], ignore_index=True)
    res = analyze(df, {"period": P, "t0": truth["t0"]})
    tess = [f.layout.title for f in res.figures if not isinstance(f, pd.DataFrame) and "TESS" in f.layout.title.text]
    texts = [t.text + " " + (t.subtitle.text or "") for t in tess]
    assert texts and not any("neoveren" in t or "pásmo" in t for t in texts)


def test_result_cache_reuses_a_saved_result_and_recomputes_when_anything_changed(tmp_path):
    from modules.profile import result_cache
    path, calls = tmp_path / "r.pkl", []

    def compute():
        calls.append(1)
        return {"run": len(calls)}

    assert result_cache.load_or_compute("key-1", compute, path) == {"run": 1}
    assert result_cache.load_or_compute("key-1", compute, path) == {"run": 1} and len(calls) == 1   # from disk
    assert result_cache.load_or_compute("key-2", compute, path) == {"run": 2}                       # code/data changed
    path.write_bytes(b"not a pickle")                                                                # broken file
    assert result_cache.load_or_compute("key-2", compute, path) == {"run": 3}


def test_figures_are_light_enough_for_every_visitor():
    # Every visitor's browser gets all figures of the tab: keep them under 0.8 MB (they were 1.9 MB).
    import plotly.io as pio
    df, truth = synthetic(seed=0)
    res = analyze(df, {"period": P, "t0": truth["t0"]})
    size = sum(len(pio.to_json(f)) for f in res.figures if not isinstance(f, pd.DataFrame))
    assert size < 0.8e6, f"{size / 1e6:.2f} MB"


def test_figures_set_their_own_dark_background():
    # core.plotting draws neutral curves in near-black ink (#191919) and Streamlit's theme colours each text
    # element separately: on a background the figure did not fix itself, both vanished. Every figure fixes its
    # background, every text element's colour, and draws nothing in near-black.
    df, truth = synthetic(seed=0)
    res = analyze(df, {"period": P, "t0": truth["t0"]})
    for f in res.figures:
        if isinstance(f, pd.DataFrame):
            continue
        assert f.layout.paper_bgcolor == figures.BG and f.layout.plot_bgcolor == figures.BG
        assert f.layout.font.color == figures.INK and f.layout.title.font.color == figures.INK
        assert f.layout.legend.font.color == figures.INK
        for ax in [*f.select_xaxes(), *f.select_yaxes()]:
            assert ax.tickfont.color == figures.INK and ax.title.font.color == figures.INK, f.layout.title.text
        drawn = f.to_dict()
        drawn["layout"].pop("template", None)          # core's default template: overridden by the colours above
        assert "#191919" not in str(drawn), f.layout.title.text


def test_whole_orbit_flattening_keeps_the_flare_and_removes_drift():
    # Quiet level with a drift within each orbit: after the per-orbit parabola it is flat, the flare stays.
    df, truth = synthetic(seed=0, puls_amp=0.0)
    drift = 1 + 1e-3 * ((df.time_bjd - df.time_bjd.min()) % truth["period"]) / truth["period"]
    flat = filters.flatten_orbits(df.assign(flux=df.flux * drift), truth["period"], truth["t0"])
    phase = filters.stats.fold(flat.time_bjd.values, truth["period"], truth["t0"])
    quiet = flat.flux.values[np.abs(phase) > 0.15]
    noise = np.std(df.flux.values[np.abs(filters.stats.fold(df.time_bjd.values, truth["period"], truth["t0"])) > 0.15])
    assert abs(np.median(quiet) - 1) < 5e-5 and np.std(quiet) < 1.05 * noise   # drift gone, only the noise left
    assert flat.flux.values[np.abs(phase) < 0.005].mean() - 1 > 0.004       # the ~0.7% flare is still there


def test_phase_figures_show_the_whole_orbit():
    # The profile, Kepler vs TESS and the sliders show phase -0.5..0.5, not only the flare window.
    # The i x omega shape grid was dropped at the user's request.
    df, truth = synthetic(seed=0)
    df = pd.concat([df, df.assign(mission="TESS", time_bjd=df.time_bjd + 3650)], ignore_index=True)
    res = analyze(df, {"period": P, "t0": truth["t0"]})
    figs = [f for f in res.figures if not isinstance(f, pd.DataFrame)]
    assert not [f for f in figs if f.layout.title.text.startswith("Tvar zjasnenia")]
    starts = ("Priemerné zjasnenie", "Tá istá hviezda", "Ako pretiahnutie", "Ako sklon", "Ako natočenie")
    phase_figs = [f for f in figs if f.layout.title.text.startswith(starts)]
    assert len(phase_figs) == 5
    for f in phase_figs:
        xs = np.concatenate([np.asarray(t.x, float) for t in f.data if t.x is not None])
        assert xs.min() < -0.45 and xs.max() > 0.45, f.layout.title.text


def _profile_figure():
    df, truth = synthetic(seed=0)
    res = analyze(df, {"period": P, "t0": truth["t0"]})
    return [f for f in res.figures if not isinstance(f, pd.DataFrame) and f.layout.title.text.startswith("Priemerné")][0]


def test_profile_model_sits_on_the_quiet_data():
    # The fit's level C belongs to the flare-window normalisation; on the whole orbit the model is re-levelled.
    prof = _profile_figure()
    (x, y), (gx, gy) = [(np.asarray(t.x, float), np.asarray(t.y, float)) for t in prof.data
                        if (t.name or "").startswith(("medián", "model"))]
    assert abs(np.nanmedian(y[np.abs(x) > 0.2]) - np.median(gy[np.abs(gx) > 0.2])) < 2e-5


def test_profile_is_thin_lines_with_brackets_and_no_residual_panel():
    # 1001 medians as 8-px markers over the whole orbit merged into a thick chain; five dotted lines at the
    # flare crowded together; the residual panel was dropped at the user's request.
    prof = _profile_figure()
    med = [t for t in prof.data if (t.name or "").startswith("medián")][0]
    assert med.mode == "lines"
    assert not [s for s in prof.layout.shapes if s.type == "line" and s.x0 == s.x1]
    texts = " ".join(a.text for a in prof.layout.annotations)
    assert "FWHM" in texts and "10 %" in texts and "vrchol" in texts
    assert not [t for t in prof.data if t.name == "dáta − model"] and "yaxis2" not in prof.layout


def test_chi2_valley_marks_only_our_fit():
    # The user asked to drop the grey catalog band and then the catalog line too: one vertical line, our fit.
    df, truth = synthetic(seed=0)
    res = analyze(df, {"period": P, "t0": truth["t0"]})
    valley = [f for f in res.figures if not isinstance(f, pd.DataFrame) and f.layout.title.text.startswith("Ako presne")][0]
    assert not [sh for sh in valley.layout.shapes if sh.type == "rect"]
    assert len([sh for sh in valley.layout.shapes if sh.type == "line"]) == 1
    assert not any("katalóg: e" in a.text for a in valley.layout.annotations)


def test_point_clouds_are_thinned_for_the_browser_but_keep_the_flares():
    # SVG draws every point as its own element: 16 000 raw points took ~350 ms, 11 000 profile points ~200 ms.
    # Quiet parts are thinned hard, the flares lightly: every flare peak is still drawn at its height.
    df, truth = synthetic(seed=0)
    res = analyze(df, {"period": P, "t0": truth["t0"]})
    figs = [f for f in res.figures if not isinstance(f, pd.DataFrame)]
    raw = [f for f in figs if f.layout.title.text.startswith("Surový")][0]
    x = np.concatenate([np.asarray(t.x, float) for t in raw.data])
    y = np.concatenate([np.asarray(t.y, float) for t in raw.data])
    kep = df[df.mission == "Kepler"]
    assert len(x) < 0.12 * len(kep)
    norm = kep.flux / np.median(kep.flux)
    orbit_no = np.round((kep.time_bjd - truth["t0"]) / P)
    shown_no = np.round((x + 2454833 - truth["t0"]) / P)
    for n in np.unique(orbit_no):
        near = np.abs(kep.time_bjd - (truth["t0"] + n * P)) < 0.5
        if near.sum() > 10:                                   # a flare with data: its peak is drawn
            assert y[shown_no == n].max() > norm[near].max() - 1e-3
    prof = [f for f in figs if f.layout.title.text.startswith("Priemerné")][0]
    assert len(prof.data[0].x) < 0.06 * len(kep)


def test_raw_subtitle_states_the_largest_quarter_jump_of_the_data():
    # The subtitle said 4.5 % by hand; the data give 4.8 %: the number is taken from the data now.
    raw = raw_two_quarters()                                  # Q8 at 1.00, Q9 at 1.03 of the raw flux
    fig = figures.raw_lightcurve(raw, P, 2454953.5)
    lev = raw.groupby("segment").flux.median() / np.median(raw.flux)
    jump = figures.sk(100 * lev.diff().abs().max(), ".1f")
    assert f"až o {jump} %" in fig.layout.title.subtitle.text


def test_profile_peak_label_is_the_data_peak_like_the_explain():
    # The arrow said +0.71 % (model peak) while explain and the table said 0.70 % (data): both now say the data's.
    df, truth = synthetic(seed=0)
    res = analyze(df, {"period": P, "t0": truth["t0"]})
    prof = [f for f in res.figures if not isinstance(f, pd.DataFrame) and f.layout.title.text.startswith("Priemerné")][0]
    label = [a.text for a in prof.layout.annotations if "vrchol" in a.text][0]
    pct = label.split("+")[1].split(" %")[0]
    assert f"o {pct} %" in res.explain
