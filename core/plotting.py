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

FLUX_LABEL = "Normalised flux (quiet level = 1)"
TIME_LABEL = "Time, BJD − 2454833 (d)"
PHASE_LABEL = "Orbital phase (0 = brightening maximum)"
# Every visitor's browser downloads every figure. Point clouds go as float32 (half of float64; 7 digits: 0.1 ppm
# of flux, ~20 s of time on the BJD − 2454833 axis). A periodogram line keeps at most MAX_LINE_POINTS points: the
# highest point of each block, so no peak is lost (a screen is ~1500 pixels wide anyway).
MAX_LINE_POINTS = 4000


def _f32(values):
    return np.asarray(values, dtype=np.float32)


def peaks_only(x, y, n=MAX_LINE_POINTS):
    """For the screen only: the highest point of every block of len(x) / n points; peaks stay where they are."""
    x, y = np.asarray(x), np.asarray(y)
    k = int(np.ceil(len(x) / n))
    if k <= 1:
        return x, y
    pad = -len(x) % k                                  # fill the last block with -inf: never the highest
    blocks = np.concatenate([y, np.full(pad, -np.inf)]).reshape(-1, k)
    idx = np.arange(0, len(x) + pad, k) + np.argmax(blocks, axis=1)
    return x[idx], y[idx]


def _points(x, y, name, color, size=3):
    return go.Scattergl(x=_f32(x), y=_f32(y), mode="markers", name=name,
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
    fig = go.Figure(_points(phase, flux, "points", COLORS["points"], size=2))
    if binned is not None:
        c, m, e = binned[:3]
        fig.add_trace(go.Scatter(x=c, y=m, error_y=dict(array=e, thickness=1, width=0),
                                 mode="markers", name="bin median",
                                 marker=dict(size=8, color=COLORS["model"])))
    if model is not None:
        fig.add_trace(go.Scatter(x=model[0], y=model[1], mode="lines", name="model",
                                 line=dict(width=2, color=COLORS["flare"])))
    fig.update_layout(title=title, xaxis_title=PHASE_LABEL, yaxis_title=FLUX_LABEL)
    return fig


def periodogram(freq, power, harmonics=None, f_orb=None, in_harmonics=False, title=None):
    """Periodogram. harmonics = list of n: dashed lines at n * f_orb, labelled n.
    in_harmonics=True puts f / f_orb on the x axis (then the lines sit on integers)."""
    x = np.asarray(freq) / f_orb if in_harmonics else np.asarray(freq)
    x, y = peaks_only(x, np.asarray(power, dtype=float))
    fig = go.Figure(go.Scatter(x=_f32(x), y=_f32(y), mode="lines", name="power",
                               line=dict(width=1.5, color=COLORS["Kepler"])))
    if harmonics is not None and f_orb is not None:
        for n in harmonics:
            fig.add_vline(x=n if in_harmonics else n * f_orb, line=dict(width=1, dash="dot", color="#888888"),
                          annotation_text=str(n), annotation_position="top")
    fig.update_layout(title=title, showlegend=False,
                      xaxis_title="f / f_orb (orbital harmonic number)" if in_harmonics else "Frequency (1/d)",
                      yaxis_title="Lomb–Scargle power (fraction of variance)")
    return fig
