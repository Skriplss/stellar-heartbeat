"""One plotly style for the whole app. Modules build figures only through these helpers
(plus fig.add_vline / add_annotation to mark events)."""
import numpy as np
import plotly.graph_objects as go
import plotly.io as pio

BKJD0 = 2454833.0  # x axis of light curves: BJD - 2454833 (= Kepler BKJD), TESS shown on the same scale

COLORS = {                      # categorical slots 1-3 (dataviz reference palette), CVD-safe as a set
    "Kepler": "#257de0",
    "TESS": "#f47230",
    "flare": "#00b894",         # flare highlight / found events
    "model": "#191919",         # models and binned medians: text ink, not a series colour
    "points": "#b8b8b8",        # raw points behind binned data
    "grid": "#e6e6e6",
}
TEXT = "#191919"

pio.templates["koi54"] = go.layout.Template(layout=dict(
    font=dict(family="Inter, Segoe UI, Arial, sans-serif", size=14, color=TEXT),
    paper_bgcolor="#ffffff", plot_bgcolor="#ffffff",
    xaxis=dict(gridcolor=COLORS["grid"], zeroline=False, linecolor="#999999", ticks="outside"),
    yaxis=dict(gridcolor=COLORS["grid"], zeroline=False, linecolor="#999999", ticks="outside"),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    margin=dict(l=70, r=20, t=60, b=60),
    hovermode="closest",
))
pio.templates.default = "koi54"

FLUX_LABEL = "Нормированный поток (спокойный уровень = 1)"
TIME_LABEL = "Время, BJD − 2454833 (сут)"
PHASE_LABEL = "Фаза орбиты (0 = максимум вспышки)"


def _points(x, y, name, color, size=3):
    return go.Scattergl(x=x, y=y, mode="markers", name=name,
                        marker=dict(size=size, color=color), hovertemplate="%{x:.4f}, %{y:.5f}")


def lightcurve(df, title=None):
    """Light curve, Kepler and TESS in their own colours, on one BJD axis."""
    fig = go.Figure()
    for mission, part in df.groupby("mission", sort=False):
        fig.add_trace(_points(part.time_bjd - BKJD0, part.flux, mission, COLORS.get(mission, TEXT)))
    fig.update_layout(title=title, xaxis_title=TIME_LABEL, yaxis_title=FLUX_LABEL)
    return fig


def phase_plot(phase, flux, binned=None, model=None, title=None):
    """Folded curve. binned = (centers, median, err) from stats.bin_phase; model = (phase, flux)."""
    fig = go.Figure(_points(phase, flux, "точки", COLORS["points"], size=2))
    if binned is not None:
        c, m, e = binned[:3]
        fig.add_trace(go.Scatter(x=c, y=m, error_y=dict(array=e, thickness=1, width=0),
                                 mode="markers", name="медиана в бине",
                                 marker=dict(size=8, color=COLORS["model"])))
    if model is not None:
        fig.add_trace(go.Scatter(x=model[0], y=model[1], mode="lines", name="модель",
                                 line=dict(width=2, color=COLORS["flare"])))
    fig.update_layout(title=title, xaxis_title=PHASE_LABEL, yaxis_title=FLUX_LABEL)
    return fig


def periodogram(freq, power, harmonics=None, f_orb=None, in_harmonics=False, title=None):
    """Periodogram. harmonics = list of n: dashed lines at n * f_orb, labelled n.
    in_harmonics=True puts f / f_orb on the x axis (then the lines sit on integers)."""
    x = np.asarray(freq) / f_orb if in_harmonics else np.asarray(freq)
    fig = go.Figure(go.Scatter(x=x, y=power, mode="lines", name="мощность",
                               line=dict(width=1.5, color=COLORS["Kepler"])))
    if harmonics is not None and f_orb is not None:
        for n in harmonics:
            fig.add_vline(x=n if in_harmonics else n * f_orb, line=dict(width=1, dash="dot", color="#888888"),
                          annotation_text=str(n), annotation_position="top")
    fig.update_layout(title=title, showlegend=False,
                      xaxis_title="f / f_orb (номер гармоники орбиты)" if in_harmonics else "Частота (1/сут)",
                      yaxis_title="Мощность Ломба–Скаргла (доля дисперсии)")
    return fig
