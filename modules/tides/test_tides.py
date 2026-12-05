"""Tests of module tides on synthetic data, where the true answer is known. Run: python -m pytest modules/tides

core.synthetic.make_koi54_like puts in two pulsations of 500 ppm each at exactly n = 90 and 91.
"""
import numpy as np
import pytest

from core.contract import REQUIRED_KEYS, validate
from core.synthetic import make_koi54_like
from modules.tides.analysis import analyze


@pytest.fixture(scope="module")
def synthetic():
    df, truth = make_koi54_like(seed=0)
    return df, truth, {"period": truth["period"], "t0": truth["t0"]}


@pytest.fixture(scope="module")
def result(synthetic):
    df, _, ephemeris = synthetic
    return validate(analyze(df, ephemeris), REQUIRED_KEYS["tides"])


def test_finds_harmonics_90_and_91(result, synthetic):
    _, truth, _ = synthetic
    assert result.numbers["f1_harmonic"][0] == pytest.approx(90, abs=0.01)
    assert result.numbers["f2_harmonic"][0] == pytest.approx(91, abs=0.01)
    assert result.numbers["f1"][0] == pytest.approx(truth["f1"], abs=1e-4)
    assert result.numbers["f2"][0] == pytest.approx(truth["f2"], abs=1e-4)


def test_beat_period_is_the_orbital_period(result, synthetic):
    _, truth, _ = synthetic
    assert result.numbers["beat_period"][0] == pytest.approx(truth["period"], rel=0.01)


def test_beat_amplitude_is_a_fraction(result):
    """2 * (A1 + A2) = 2 * (0.0005 + 0.0005) = 0.002, stored as a fraction (CLAUDE.md), not in %."""
    value, unit = result.numbers["beat_amplitude"]
    assert unit == "fraction"
    assert value == pytest.approx(0.002, rel=0.15)


def test_a_strong_slow_signal_is_not_taken_for_the_main_pair(synthetic):
    """A sinusoid at n = 10.5, four times stronger than the pulsations, must not become f1 or f2:
    the main pair is chosen only above n = N_MIN."""
    df, truth, ephemeris = synthetic
    df = df.copy()
    f_slow = 10.5 / truth["period"]
    df["flux"] = df.flux * (1 + 0.002 * np.sin(2 * np.pi * f_slow * (df.time_bjd - truth["t0"])))
    res = analyze(df, ephemeris)
    assert res.numbers["f1_harmonic"][0] == pytest.approx(90, abs=0.01)
    assert res.numbers["f2_harmonic"][0] == pytest.approx(91, abs=0.01)
    assert "Warning" not in res.explain


def test_snapshot_round_trip(result, tmp_path):
    """save_snapshot -> load_snapshot gives back the same numbers, checks, explain and figures."""
    from modules.tides.analysis import load_snapshot, save_snapshot
    path = tmp_path / "snapshot.json"
    save_snapshot(result, path)
    back = validate(load_snapshot(path), REQUIRED_KEYS["tides"])
    assert back.numbers == result.numbers
    assert [(c.name, c.ours, c.ok) for c in back.checks] == [(c.name, c.ours, c.ok) for c in result.checks]
    assert back.explain == result.explain
    assert [type(f).__name__ for f in back.figures] == [type(f).__name__ for f in result.figures]


def test_saved_snapshot_is_from_the_current_code():
    """The app shows modules/tides/snapshot.json. If analysis.py changed, run `python -m modules.tides`."""
    import json
    from modules.tides.analysis import SNAPSHOT, analyze, code_version
    assert SNAPSHOT.exists(), "no snapshot: run python -m modules.tides"
    assert json.loads(SNAPSHOT.read_text())["code"] == code_version(), \
        "analysis.py changed since the snapshot was made: run python -m modules.tides"
    validate(analyze(), REQUIRED_KEYS["tides"])     # no arguments -> the snapshot, no data needed


def test_figures_do_not_need_webgl(result):
    """A Scattergl plot is empty in a browser without WebGL (graphics acceleration off)."""
    assert all(trace.type != "scattergl" for fig in result.figures if hasattr(fig, "data") for trace in fig.data)


def test_classification_of_non_harmonic_modes():
    """Put in a coupled pair (n = 22.42 + 68.58 = 91, the parent) and a lone non-harmonic (n = 57.3):
    the pair must be typed "coupled pair" with each other as partner, the lone one "free mode"."""
    df, truth = make_koi54_like(seed=3, years=2.0)
    f_orb = 1 / truth["period"]
    x = df.time_bjd.values - truth["t0"]
    extra = sum(2e-4 * np.sin(2 * np.pi * n * f_orb * x + ph) for n, ph in ((22.42, 0.3), (68.58, 1.1), (57.3, 2.0)))
    df = df.assign(flux=df.flux * (1 + extra))
    res = analyze(df, {"period": truth["period"], "t0": truth["t0"]})
    table = res.figures[1]
    row = lambda n: table[(table["n = f / f_orb"].astype(float) - n).abs() < 0.01].iloc[0]  # noqa: E731
    assert row(68.58)["type"] == "coupled pair" and "22.4" in row(68.58)["partner / note"]
    assert row(57.3)["type"] == "free mode"
    assert row(90)["type"] == row(91)["type"] == "harmonic"


def test_numbers_are_number_and_unit(result):
    """Contract: (number, "unit"); n_modes and n_harmonic count modes."""
    assert result.numbers["n_modes"][1] == result.numbers["n_harmonic"][1] == "modes"
    assert all(isinstance(v, (int, float)) and isinstance(u, str) for v, u in result.numbers.values())
