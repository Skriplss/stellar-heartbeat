"""Tests of module period on synthetic data, where the true answer is known. Run: python -m pytest modules/period"""
import numpy as np
import pytest

from core import catalog, data
from core.contract import REQUIRED_KEYS, validate
from core.synthetic import make_koi54_like
from modules.period.analysis import analyze, find_brightenings


@pytest.mark.parametrize("seed", [0, 1])
def test_returns_the_period_put_in(seed):
    df, truth = make_koi54_like(seed=seed)
    res = validate(analyze(df, {"period": catalog.PERIOD, "t0": truth["t0"]}), REQUIRED_KEYS["period"])
    period, err = res.numbers["period"][0], res.numbers["period_err"][0]
    assert err < 1e-4
    assert abs(period - truth["period"]) < 3 * err
    assert res.numbers["period_periodogram"][0] == pytest.approx(truth["period"], abs=0.01)


def test_does_not_just_return_the_input_period():
    """The data have 41.79 d, the module is told 41.805 d: it must find 41.79."""
    df, truth = make_koi54_like(seed=2, period=41.79)
    res = analyze(df, {"period": 41.805, "t0": truth["t0"]})
    period, err = res.numbers["period"][0], res.numbers["period_err"][0]
    assert abs(period - 41.79) < 3 * err
    assert abs(period - 41.805) > 100 * err


def test_brightening_with_a_gap_at_the_maximum_is_dropped():
    df, truth = make_koi54_like()
    period, t0 = truth["period"], truth["t0"]

    def used_cycles(table):
        ev = find_brightenings(data.detrend(table, period, t0), period, t0)
        return set(ev.n[ev.used])

    before = used_cycles(df)
    assert 5 in before
    gap = np.abs(df.time_bjd - t0 - 5 * period) < 0.3
    assert used_cycles(df[~gap]) == before - {5}


def test_figures_do_not_need_webgl():
    """A Scattergl plot is empty in a browser without WebGL."""
    df, truth = make_koi54_like()
    res = analyze(df, {"period": truth["period"], "t0": truth["t0"]})
    assert all(trace.type != "scattergl" for fig in res.figures for trace in fig.data)


def test_amplitude_put_in():
    """Within 5%: the parabola cuts the sharp top a little (about 4%)."""
    df, truth = make_koi54_like()
    res = analyze(df, {"period": truth["period"], "t0": truth["t0"]})
    assert res.numbers["amplitude"][0] == pytest.approx(truth["amplitude"], rel=0.05)
