"""KOI-54, the "heartbeat star": Streamlit app.  Run:  streamlit run app.py"""
import math

import numpy as np
import pandas as pd
import streamlit as st

from core import catalog, data, plotting, stats
from core.contract import REQUIRED_KEYS, validate
from core.synthetic import make_koi54_like

st.set_page_config(page_title="KOI-54 — the heartbeat star", layout="wide")


@st.cache_data(show_spinner="Loading light curves…")
def get_lightcurve():
    """Real data from cache/MAST; if that fails, the synthetic curve (and a flag saying so)."""
    try:
        return data.load_all(), catalog.EPHEMERIS["t0"], None
    except Exception as exc:  # noqa: BLE001 — any failure here means "no real data"
        df, truth = make_koi54_like()
        return df, truth["t0"], f"{type(exc).__name__}: {exc}"


@st.cache_data(show_spinner="Running module…")
def run_module(name):
    """Call modules.<name>.analyze(). Returns (result, error_text)."""
    import importlib
    try:
        res = importlib.import_module(f"modules.{name}").analyze()
        return validate(res, REQUIRED_KEYS[name]), None
    except Exception as exc:  # noqa: BLE001 — a broken module must not break the app
        return None, f"{type(exc).__name__}: {exc}"


def is_ready(res):
    return res is not None and not any(
        isinstance(v, float) and math.isnan(v) for v, _ in res.numbers.values())


def fmt(value, unit):
    """Number for display: fractions as %, days and BJD without exponents."""
    if isinstance(value, float) and math.isnan(value):
        return "—"
    if unit == "fraction":
        return f"{value * 100:.3g}%"
    if unit == "d":
        return f"{value:.5f} d"
    if unit == "BJD":
        return f"BJD {value:.4f}"
    if unit == "1/d":
        return f"{value:.5f} 1/d"
    return f"{value:.6g} {unit}".strip()


def show_result(name, title):
    res, err = run_module(name)
    if not is_ready(res):
        st.info(f"Module “{title}” is in progress.")
        if err:
            st.caption(f"Module error: {err}")
        if res is None:
            return
    if res.explain:
        st.markdown(f"> {res.explain}")
    for fig in res.figures:
        if isinstance(fig, pd.DataFrame):
            st.dataframe(fig, width="stretch")
        else:
            st.plotly_chart(fig, width="stretch")
    col1, col2 = st.columns(2)
    col1.subheader("Numbers")
    col1.dataframe(pd.DataFrame([{"quantity": k, "value": fmt(v, u)} for k, (v, u) in res.numbers.items()]),
                   hide_index=True, width="stretch")
    col2.subheader("Catalog checks")
    col2.dataframe(checks_table(res.checks), hide_index=True, width="stretch",
                   height=35 * (len(res.checks) + 1) + 3)  # all rows visible, no inner scroll


def checks_table(checks):
    return pd.DataFrame([{"status": "✅ agrees" if c.ok else "❌ disagrees", "check": c.name,
                          "ours": fmt(c.ours, c.unit), "catalog": fmt(c.catalog, c.unit),
                          "difference": f"{c.rel_diff:.2%}", "tolerance": f"{c.tolerance:.2%}",
                          "source": c.source} for c in checks])


st.title("KOI-54: the heartbeat star")
st.caption(f"HD {catalog.HD} · KIC {catalog.KIC} · catalog: {catalog.SOURCE}")

df, t0, load_error = get_lightcurve()
if load_error:
    st.warning(f"Real data could not be loaded ({load_error}). Showing the synthetic light curve.")

tabs = st.tabs(["Overview", "Period & amplitude", "Profile", "Tidal oscillations", "Slide summary"])

with tabs[0]:
    detrended = st.toggle("Trends removed (detrend, Welsh et al. 2011 method)", value=True)
    shown = data.detrend(df, catalog.PERIOD, t0) if detrended else df
    fig = plotting.lightcurve(shown, title="Full light curve")
    st.plotly_chart(fig, width="stretch")

    st.subheader("One brightening up close")
    peaks = t0 + catalog.PERIOD * np.arange(0, int((df.time_bjd.max() - t0) / catalog.PERIOD) + 1)
    peaks = [p for p in peaks if (np.abs(df.time_bjd - p) < 0.5).sum() > 10]
    k = st.slider("Brightening number", 0, len(peaks) - 1, 0)
    window = shown[np.abs(shown.time_bjd - peaks[k]) < 3]
    fig = plotting.lightcurve(window, title=f"Brightening #{k}")
    fig.add_vline(x=peaks[k] - plotting.BKJD0, line=dict(dash="dot", color=plotting.COLORS["flare"]),
                  annotation_text="expected peak (t0 + n·P)")
    st.plotly_chart(fig, width="stretch")

    st.subheader("All brightenings folded in phase")
    phase = stats.fold(shown.time_bjd.values, catalog.PERIOD, t0)
    near = np.abs(phase) < 0.1
    binned = stats.bin_phase(phase[near] * 5, shown.flux.values[near], 101)  # x5: zoom to |phase| < 0.1
    fig = plotting.phase_plot(phase[near], shown.flux.values[near],
                              binned=(binned[0] / 5, binned[1], binned[2]), title="Folded with period 41.805 d")
    st.plotly_chart(fig, width="stretch")

with tabs[1]:
    show_result("period", "Period & amplitude")
with tabs[2]:
    show_result("profile", "Profile")
with tabs[3]:
    show_result("tides", "Tidal oscillations")

with tabs[4]:
    results = {name: run_module(name)[0] for name in ("period", "profile", "tides")}

    def num(module, key):
        res = results[module]
        return res.numbers[key] if res is not None and key in res.numbers else (math.nan, "")

    p, pe = num("period", "period"), num("period", "period_err")
    f1, f2 = num("tides", "f1"), num("tides", "f2")
    hours = lambda f: fmt(24 / f[0], "h") if f[0] else "—"  # noqa: E731
    rows = [
        {"question": "Is there a period, and what is it?",
         "answer": f"{fmt(*p)} ± {fmt(*pe)}; oscillations {hours(f1)} and {hours(f2)}",
         "how we got it": "brightening times → t_n = t0 + n·P; periodogram of residuals"},
        {"question": "How much does the brightness change?",
         "answer": f"brightening {fmt(*num('period', 'amplitude'))}, beats {fmt(*num('tides', 'beat_amplitude'))}",
         "how we got it": "maximum minus quiet level; envelope of the 90/91 oscillations"},
        {"question": "What does the change look like, and why?",
         "answer": (f"width {fmt(*num('profile', 'fwhm'))}, asymmetry {fmt(*num('profile', 'asymmetry'))}, "
                   f"e = {fmt(*num('profile', 'e'))}, i = {fmt(*num('profile', 'i'))}"),
         "how we got it": "mean phase profile + tidal model of Kumar et al. 1995"},
    ]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.subheader("All catalog checks")
    all_checks = [c for r in results.values() if r is not None for c in r.checks]
    if all_checks:
        st.dataframe(checks_table(all_checks), hide_index=True, width="stretch")
    else:
        st.info("No module has returned checks yet.")
