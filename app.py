"""KOI-54, the "heartbeat star": Streamlit app.  Run:  streamlit run app.py"""
import math

import numpy as np
import pandas as pd
import streamlit as st

from core import catalog, data, plotting, stats
from core.contract import REQUIRED_KEYS, validate
from core.synthetic import make_koi54_like

st.set_page_config(page_title="KOI-54 — звезда-сердцебиение", layout="wide")


@st.cache_data(show_spinner="Загружаю кривые блеска…")
def get_lightcurve():
    """Real data from cache/MAST; if that fails, the synthetic curve (and a flag saying so)."""
    try:
        return data.load_all(), catalog.EPHEMERIS["t0"], None
    except Exception as exc:  # noqa: BLE001 — any failure here means "no real data"
        df, truth = make_koi54_like()
        return df, truth["t0"], f"{type(exc).__name__}: {exc}"


@st.cache_data(show_spinner="Считаю модуль…")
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
    return "—" if isinstance(value, float) and math.isnan(value) else f"{value:.6g} {unit}".strip()


def show_result(name, title):
    res, err = run_module(name)
    if not is_ready(res):
        st.info(f"Модуль «{title}» в работе.")
        if err:
            st.caption(f"Ошибка модуля: {err}")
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
    col1.subheader("Числа")
    col1.dataframe(pd.DataFrame([{"величина": k, "значение": fmt(v, u)} for k, (v, u) in res.numbers.items()]),
                   hide_index=True, width="stretch")
    col2.subheader("Сверка с каталогом")
    col2.dataframe(checks_table(res.checks), hide_index=True, width="stretch")


def checks_table(checks):
    return pd.DataFrame([{"статус": "✅ сходится" if c.ok else "❌ не сходится", "что": c.name,
                          "наше": f"{c.ours:.6g} {c.unit}", "каталог": f"{c.catalog:.6g} {c.unit}",
                          "разница": f"{c.rel_diff:.2%}", "допуск": f"{c.tolerance:.2%}",
                          "источник": c.source} for c in checks])


st.title("KOI-54: звезда-сердцебиение")
st.caption(f"HD {catalog.HD} · KIC {catalog.KIC} · каталог: {catalog.SOURCE}")

df, t0, load_error = get_lightcurve()
if load_error:
    st.warning(f"Реальные данные не загрузились ({load_error}). Показываю синтетическую кривую.")

tabs = st.tabs(["Обзор", "Период и амплитуда", "Профиль", "Приливные колебания", "Сводка для слайда"])

with tabs[0]:
    detrended = st.toggle("После удаления трендов (detrend, метод Welsh et al. 2011)", value=True)
    shown = data.detrend(df, catalog.PERIOD, t0) if detrended else df
    fig = plotting.lightcurve(shown, title="Полная кривая блеска")
    st.plotly_chart(fig, width="stretch")

    st.subheader("Одна вспышка крупно")
    peaks = t0 + catalog.PERIOD * np.arange(0, int((df.time_bjd.max() - t0) / catalog.PERIOD) + 1)
    peaks = [p for p in peaks if (np.abs(df.time_bjd - p) < 0.5).sum() > 10]
    k = st.slider("Номер вспышки", 0, len(peaks) - 1, 0)
    window = shown[np.abs(shown.time_bjd - peaks[k]) < 3]
    fig = plotting.lightcurve(window, title=f"Вспышка № {k}")
    fig.add_vline(x=peaks[k] - plotting.BKJD0, line=dict(dash="dot", color=plotting.COLORS["flare"]),
                  annotation_text="ожидаемый пик (t0 + n·P)")
    st.plotly_chart(fig, width="stretch")

    st.subheader("Все вспышки по фазе")
    phase = stats.fold(shown.time_bjd.values, catalog.PERIOD, t0)
    near = np.abs(phase) < 0.1
    binned = stats.bin_phase(phase[near] * 5, shown.flux.values[near], 101)  # x5: zoom to |phase| < 0.1
    fig = plotting.phase_plot(phase[near], shown.flux.values[near],
                              binned=(binned[0] / 5, binned[1], binned[2]), title="Сложено с периодом 41,805 сут")
    st.plotly_chart(fig, width="stretch")

with tabs[1]:
    show_result("period", "Период и амплитуда")
with tabs[2]:
    show_result("profile", "Профиль")
with tabs[3]:
    show_result("tides", "Приливные колебания")

with tabs[4]:
    results = {name: run_module(name)[0] for name in ("period", "profile", "tides")}

    def num(module, key):
        res = results[module]
        return res.numbers[key] if res is not None and key in res.numbers else (math.nan, "")

    p, pe = num("period", "period"), num("period", "period_err")
    f1, f2 = num("tides", "f1"), num("tides", "f2")
    hours = lambda f: fmt(24 / f[0], "ч") if f[0] else "—"  # noqa: E731
    rows = [
        {"вопрос": "Есть ли период и какой?",
         "ответ": f"{fmt(*p)} ± {fmt(*pe)}; колебания {hours(f1)} и {hours(f2)}",
         "как получили": "моменты вспышек → t_n = t0 + n·P; периодограмма остатков"},
        {"вопрос": "Насколько меняется яркость?",
         "ответ": f"вспышка {fmt(*num('period', 'amplitude'))}, биения {fmt(*num('tides', 'beat_amplitude'))}",
         "как получили": "максимум минус спокойный уровень; огибающая колебаний 90 и 91"},
        {"вопрос": "Как выглядит изменение и почему?",
         "ответ": (f"ширина {fmt(*num('profile', 'fwhm'))}, асимметрия {fmt(*num('profile', 'asymmetry'))}, "
                   f"e = {fmt(*num('profile', 'e'))}, i = {fmt(*num('profile', 'i'))}"),
         "как получили": "средний профиль по фазе + модель прилива Kumar et al. 1995"},
    ]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.subheader("Все сверки с каталогом")
    all_checks = [c for r in results.values() if r is not None for c in r.checks]
    if all_checks:
        st.dataframe(checks_table(all_checks), hide_index=True, width="stretch")
    else:
        st.info("Модули ещё не вернули сверок.")
