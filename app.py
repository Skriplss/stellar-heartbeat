"""KOI-54, the "heartbeat star": Streamlit app.  Run:  streamlit run app.py"""
import math
import shutil
from pathlib import Path


def seed_cache():
    """On a fresh server (Streamlit Cloud) cache/ is empty, and filling it from MAST takes minutes after every
    restart. cache_seed/ holds the cleaned light curves (a few MB, no raw FITS) and the profile Result: copy
    whatever cache/ lacks. Runs before core is imported, because core.catalog reads cache/ephemeris.json then.
    Files already in cache/ are never overwritten, so a local cache stays as it is."""
    root = Path(__file__).resolve().parent
    for src in (root / "cache_seed").rglob("*"):
        dst = root / "cache" / src.relative_to(root / "cache_seed")
        if src.is_file() and not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)


seed_cache()

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import catalog, data, plotting, stats
from core.contract import REQUIRED_KEYS, validate
from core.synthetic import make_koi54_like
import modules.explore as explore
from modules.explore import data as explore_data

st.set_page_config(page_title="KOI-54 — the heartbeat star", layout="wide")


@st.cache_data(show_spinner="Loading light curves…")
def get_lightcurve():
    """Real data from cache/MAST; if that fails, the synthetic curve (and a flag saying so)."""
    try:
        return data.load_all(), catalog.EPHEMERIS["t0"], None
    except Exception as exc:  # noqa: BLE001 — any failure here means "no real data"
        df, truth = make_koi54_like()
        return df, truth["t0"], f"{type(exc).__name__}: {exc}"


@st.cache_data(show_spinner="Removing trends…")
def detrended_lightcurve():
    """The light curve divided by the slow trends; computed once, not on every slider move."""
    df, t0, _ = get_lightcurve()
    return data.detrend(df, catalog.PERIOD, t0)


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


# figures a module still returns but the app does not show (the presenter's choice)
HIDDEN_TITLES = ("Zoom: 2.5 days",)
MAX_MARKERS = 3000   # per point cloud: tens of thousands of SVG markers freeze the browser tab
MAX_MARKERS_GL = 20000   # WebGL clouds draw fast, but every rerun sends them to the browser again


def lighten(fig):
    """Copy of the figure where every point cloud keeps at most MAX_MARKERS points (every k-th point).
    Only the display is thinned; the module's numbers come from all the data. Lines (models) stay whole."""
    fig = go.Figure(fig)
    for tr in fig.data:
        n = 0 if tr.x is None else len(tr.x)
        cap = {"scatter": MAX_MARKERS, "scattergl": MAX_MARKERS_GL}.get(tr.type)
        if cap and "markers" in (tr.mode or "markers") and n > cap:
            k = -(-n // cap)
            for key in ("x", "y", "customdata", "text", "hovertext"):
                if tr[key] is not None and not isinstance(tr[key], str) and len(tr[key]) == n:
                    tr[key] = tr[key][::k]
            if tr.marker.color is not None and not isinstance(tr.marker.color, str) and len(tr.marker.color) == n:
                tr.marker.color = tr.marker.color[::k]
    return fig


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
        elif not (fig.layout.title.text or "").startswith(HIDDEN_TITLES):
            st.plotly_chart(lighten(fig), width="stretch")

    col1, col2 = st.columns(2)
    col1.subheader("Numbers")
    col1.dataframe(pd.DataFrame([{"quantity": k, "value": fmt(v, u)} for k, (v, u) in res.numbers.items()]),
                   hide_index=True, width="stretch")
    col2.subheader("Catalog checks")
    col2.dataframe(checks_table(res.checks), hide_index=True, width="stretch",
                   height=35 * (len(res.checks) + 1) + 3)  # all rows visible, no inner scroll


# the light curve alone only bounds the inclination: the fit is equally good for any i from 0 to 30 deg
# and clearly worse from 40 deg (notebooks/D/inclination_ripple.py), so i is shown as that range
I_RANGE = (0, 30)


def is_free_i(check):
    return check.name.startswith("sklon i")


def checks_table(checks):
    rows = []
    for c in checks:
        if is_free_i(c):
            inside = I_RANGE[0] <= c.catalog <= I_RANGE[1]
            rows.append({"status": "✅ in range" if inside else "❌ out of range", "check": "inclination i, light curve only",
                         "ours": f"{I_RANGE[0]}–{I_RANGE[1]} deg", "catalog": fmt(c.catalog, c.unit),
                         "difference": "", "tolerance": "", "source": c.source})
            continue
        rows.append({"status": "✅ agrees" if c.ok else "❌ disagrees", "check": c.name,
                     "ours": fmt(c.ours, c.unit), "catalog": fmt(c.catalog, c.unit),
                     "difference": f"{c.rel_diff:.2%}", "tolerance": f"{c.tolerance:.2%}",
                     "source": c.source})
    return pd.DataFrame(rows)


# --- "Other stars" tab (module explore, owner D): the methods of A, B, C on any Kepler star -------------

@st.cache_data(show_spinner=False)
def explore_load(query):
    """KIC number of a typed target; its raw Kepler table is downloaded once into cache/explore/<KIC>/.
    Exceptions are not cached: after a MAST failure the next click tries again."""
    kic = explore_data.resolve(query)
    explore_data.load_raw(kic)
    return kic


@st.cache_data(show_spinner=False, max_entries=20)
def explore_analyze(kic, use_pdcsap, label):
    """The whole pipeline for one star (~30 s), then cached per (star, flux)."""
    res = explore.analyze(explore_data.load_raw(kic), explore.preset_for(kic), use_pdcsap=use_pdcsap, label=label)
    return res, explore.figures(res)


EXPLORE_ROWS = [   # key in res["numbers"], what the presenter reads, key of its error (or None)
    ("period", "Period", "period_err"), ("period_comb", "Period from the comb (periodogram)", None),
    ("t0", "t0, maximum of a brightening", None), ("n_brightenings", "Brightenings timed", None),
    ("oc_scatter", "Scatter of the brightening times (O − C)", None),
    ("amplitude", "Brightening amplitude (median)", None), ("amplitude_scatter", "… scatter between brightenings", None),
    ("e", "Eccentricity e (tilt i free)", "e_err"), ("e_catalog_i", "Eccentricity e (i fixed at the catalog)", None),
    ("i", "Inclination i (light curve only: poorly constrained)", "i_err"),
    ("omega", "Argument of periastron ω (this project's convention)", None),
    ("fwhm", "Width of the model brightening at half height", None),
    ("model_r2", "Share of the folded profile explained by the model", None),
    ("n_modes", f"Oscillations with S/N ≥ {explore.analysis.SN_MODE:g}", None),
    ("n_harmonic", "… of them at whole multiples of f_orb", None),
    ("f1", "Strongest oscillation f1", None), ("f1_harmonic", "f1 / f_orb", None), ("f1_amp", "f1 amplitude", None),
]


def explore_numbers(res):
    rows = []
    for key, name, err_key in EXPLORE_ROWS:
        if key not in res["numbers"]:
            continue
        value, unit = res["numbers"][key]
        text = fmt(value, unit)
        if err_key and not math.isnan(res["numbers"][err_key][0]) and res["numbers"][err_key][0] > 0:
            text = f"{fmt(value, unit)} ± {fmt(*res['numbers'][err_key])}"
        cat = res["catalog"].get(key)
        rows.append({"quantity": name, "ours": text, "catalog": fmt(cat[0], unit) if cat else "",
                     "source": cat[1] if cat else ""})
    return pd.DataFrame(rows)


def show_explore(query, label, use_pdcsap):
    with st.spinner(f"Loading the Kepler light curve of {label} (from MAST the first time: up to a minute)…"):
        try:
            kic = explore_load(query)
        except explore_data.MastUnavailable as exc:
            st.error(f"MAST, NASA's archive, could not be reached, so {label} cannot be loaded now. Stars loaded "
                     f"before work offline. Details: {exc}")
            return
        except explore_data.NoKeplerData as exc:
            st.warning(f"{label}: no Kepler data, so there is nothing to analyse here. {exc}.")
            return
        except Exception as exc:  # noqa: BLE001 — a bad target must not break the app
            st.error(f"{label} could not be loaded: {type(exc).__name__}: {exc}")
            return
    if not label.endswith(str(kic)) and str(kic) not in label:
        label = f"{label} (KIC {kic})"
    with st.spinner("Analysing: period from the comb → cleaning F1–F4 + detrend → timing the brightenings "
                    "(O − C) → tidal-model fit → oscillation spectrum. About 30 s the first time…"):
        try:
            res, figs = explore_analyze(kic, use_pdcsap, label)
        except Exception as exc:  # noqa: BLE001
            st.error(f"The analysis of {label} failed: {type(exc).__name__}: {exc}")
            return

    verdict = res["verdict"]
    if verdict["is_heartbeat"]:
        st.success(f"{label}: looks like a heartbeat star (all four checks pass).")
    else:
        st.warning(f"{label}: does not look like a heartbeat star (see the checks).")
    st.markdown(f"> {res['explain']}")
    for note in res["notes"]:
        st.caption(f"Note: {note}")
    st.dataframe(pd.DataFrame([{"": "✅" if c["ok"] else "❌", "check": c["check"], "measured": c["detail"]}
                               for c in verdict["checks"]]), hide_index=True, width="stretch")
    col1, col2 = st.columns(2)
    col1.subheader("Numbers")
    col1.dataframe(explore_numbers(res), hide_index=True, width="stretch")
    col2.subheader("Steps")
    col2.dataframe(pd.DataFrame(res["steps"]), hide_index=True, width="stretch")
    for name in ("lightcurve", "comb", "comb_score", "profile", "oc", "spectrum"):
        if name in figs:
            st.plotly_chart(figs[name], width="stretch")
    modes = res["modes"]
    if len(modes):
        st.subheader("Oscillations found (strongest first)")
        st.dataframe(pd.DataFrame({
            "f (1/d)": modes.f.map("{:.5f}".format), "n = f / f_orb": modes.n.round(3),
            "n − nearest integer": modes.n_off.round(3), "amplitude (ppm)": (modes.amp * 1e6).round(1),
            "S/N": modes.sn.round(1), "whole harmonic": modes.harmonic.map({True: "yes", False: "no"})}),
            hide_index=True, width="stretch")


st.title("KOI-54: the heartbeat star")
st.caption(f"HD {catalog.HD} · KIC {catalog.KIC} · catalog: {catalog.SOURCE}")

df, t0, load_error = get_lightcurve()
if load_error:
    st.warning(f"Real data could not be loaded ({load_error}). Showing the synthetic light curve.")

# on_change="rerun": only the open tab runs and is sent to the browser (all six at once froze the page)
tabs = st.tabs(["Overview", "Period & amplitude", "Profile", "Tidal oscillations", "Slide summary",
                "Other stars"], key="tab", on_change="rerun")

with tabs[0]:
    if tabs[0].open:
        detrended = st.toggle("Trends removed (detrend, Welsh et al. 2011 method)", value=True)
        shown = detrended_lightcurve() if detrended else df
        fig = plotting.lightcurve(shown, title="Full light curve")
        st.plotly_chart(lighten(fig), width="stretch")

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
        st.plotly_chart(lighten(fig), width="stretch")

with tabs[1]:
    if tabs[1].open:
        show_result("period", "Period & amplitude")
with tabs[2]:
    if tabs[2].open:
        show_result("profile", "Profile")
with tabs[3]:
    if tabs[3].open:
        show_result("tides", "Tidal oscillations")

with tabs[4]:
    if tabs[4].open:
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
                       f"e = {fmt(*num('profile', 'e'))}, i = {I_RANGE[0]}–{I_RANGE[1]} deg (light curve only bounds it)"),
             "how we got it": "mean phase profile + tidal model of Kumar et al. 1995"},
        ]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        st.subheader("All catalog checks")
        all_checks = [c for r in results.values() if r is not None for c in r.checks]
        if all_checks:
            st.dataframe(checks_table(all_checks), hide_index=True, width="stretch")
        else:
            st.info("No module has returned checks yet.")

with tabs[5]:
    if tabs[5].open:
        st.markdown("The methods of the KOI-54 tabs (period, profile, tides) on another Kepler star: is it a heartbeat "
                    "star too? Catalog values only where checked in the paper (Thompson et al. 2012, Table 1).")
        OTHER = "Other star: type a name…"
        c1, c2, c3 = st.columns([2, 2, 1])
        choice = c1.selectbox("Star", list(explore.PRESETS) + [OTHER], key="explore_choice")
        typed = c2.text_input("KOI-n, KIC n, TIC n or a star name", value="KOI-51", key="explore_typed",
                              disabled=choice != OTHER)
        pdcsap = c3.toggle("PDCSAP flux", key="explore_pdcsap",
                           help="Default: raw SAP flux, cleaned by our own filters (as modules A, B, C). PDCSAP is "
                                "NASA's corrected flux, for comparison.")
        if st.button("Analyze", type="primary", key="explore_go"):
            if choice in explore.PRESETS:
                st.session_state["explore_run"] = (f"KIC {explore.PRESETS[choice]['kic']}", choice, pdcsap)
            elif typed.strip():
                name = explore_data.normalise_query(typed)
                st.session_state["explore_run"] = (name, name, pdcsap)
            else:
                st.warning("Type a star name first.")
        if "explore_run" in st.session_state:
            show_explore(*st.session_state["explore_run"])
