"""Figures of the profile module. Style, colours and axis labels come from core.plotting."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from core import orbit, plotting, stats
from modules.profile.analysis import mean_profile, model_curve

WINDOW = 0.1          # plots zoom on |phase| < 0.1, the part detrend leaves untouched and the fit uses
RESID_LABEL = "Data − model (ppm)"
SHAPE_LABEL = "Brightening, scaled (peak = 1)"


def _in_window(x, *arrays):
    s = np.abs(x) < WINDOW
    return (x[s],) + tuple(a[s] for a in arrays)


def _hours(phase, period):
    return phase * period * 24


def raw_lightcurve(raw):
    """Before the filters: raw Kepler SAP flux, each quarter at its own level (different CCD), with drifts."""
    kep = raw[(raw.mission == "Kepler") & np.isfinite(raw.flux)]
    fig = plotting.lightcurve(kep.assign(flux=kep.flux / np.median(kep.flux)),
                              title="Raw Kepler SAP flux, before our filters: jumps between quarters, drifts")
    fig.update_layout(yaxis_title="SAP flux / its overall median")
    return fig


def profile_with_model(kepler, centers, med, err, fit, shape, period, t0):
    """Figure: all cleaned Kepler points folded, the mean profile, the fitted model; peak and widths marked."""
    phase = stats.fold(kepler.time_bjd.values, period, t0)
    ph, fl = _in_window(phase, kepler.flux.values)
    c, m, e = _in_window(centers, med, err)
    grid = np.linspace(-WINDOW, WINDOW, 2001)
    fig = plotting.phase_plot(ph, fl, binned=(c, m, e), model=(grid, model_curve(grid, fit, period)),
                              title=f"Mean brightening, Kepler SAP after our filters "
                                    f"({len(np.unique(np.round((kepler.time_bjd - t0) / period)))} flares folded) "
                                    "and the tidal model")
    marks = [(shape["peak_phase"], "peak"),
             (shape["half_left"], "half height"), (shape["half_right"], "half height"),
             (shape["tenth_left"], "10% (start)"), (shape["tenth_right"], "10% (end)")]
    for x, label in marks:
        fig.add_vline(x=x, line=dict(width=1, dash="dot", color=plotting.COLORS["flare"]),
                      annotation_text=label, annotation_position="top")
    fig.add_annotation(x=0.5 * (shape["half_left"] + shape["half_right"]), y=shape["base"] + shape["amplitude"] / 2,
                       text=f"FWHM = {shape['fwhm']:.1f} h", showarrow=False, yshift=14)
    fig.update_xaxes(range=[-WINDOW, WINDOW])
    return fig


def residuals(centers, med, fit, period):
    """Figure 2: what the model leaves out (tidal oscillations, mutual heating)."""
    c, m = _in_window(centers, med)
    r = (m - model_curve(c, fit, period)) * 1e6
    fig = go.Figure(go.Scatter(x=c, y=r, mode="lines+markers", name="data − model",
                               marker=dict(size=4, color=plotting.COLORS["model"]),
                               line=dict(width=1, color=plotting.COLORS["model"])))
    fig.add_hline(y=0, line=dict(width=1, color="#888888"))
    ripple = 1 / 90                                  # one cycle of the 90th harmonic, in phase
    fig.add_vrect(x0=0, x1=ripple, fillcolor=plotting.COLORS["flare"], opacity=0.15, line_width=0,
                  annotation_text=f"one oscillation, P/90 ≈ {_hours(ripple, period):.0f} h",
                  annotation_position="top left")
    fig.update_layout(title="Residuals: the ripple is the tidal oscillations (harmonics 90, 91)",
                      xaxis_title=plotting.PHASE_LABEL, yaxis_title=RESID_LABEL, showlegend=False)
    fig.update_xaxes(range=[-WINDOW, WINDOW])
    return fig


def numbers_table(shape, model_shape, fit, e_err, e_sys, rp, rp_err):
    """Table: shape measured on the data and on the smooth model side by side, then the fit."""
    rows = [{"quantity": name, "from the data": f"{shape[k]:.3g}", "from the model": f"{model_shape[k]:.3g}",
             "unit": unit} for k, name, unit in [
                ("fwhm", "width at half height (FWHM)", "h"),
                ("rise_time", "rise: 10% → peak", "h"),
                ("decay_time", "decay: peak → 10%", "h"),
                ("asymmetry", "asymmetry = decay / rise", ""),
                ("dip_depth", "dip next to the peak", "fraction")]]
    rows.append({"quantity": "amplitude", "from the data": f"{100 * shape['amplitude']:.3f}",
                 "from the model": f"{100 * model_shape['amplitude']:.3f}", "unit": "%"})
    rows += [
        {"quantity": "e (fit)", "from the data": "", "from the model": f"{fit['e']:.3f} ± {e_err:.3f}",
         "unit": f"of which ±{e_sys:.3f} from the fit window"},
        {"quantity": "i (fit)", "from the data": "", "from the model": f"{fit['i']:.1f} ± {fit['i_err']:.1f}",
         "unit": "deg, poorly constrained"},
        {"quantity": "ω (fit)", "from the data": "", "from the model": f"{fit['omega']:.0f} ± {fit['omega_err']:.0f}",
         "unit": "deg, poorly constrained"},
        {"quantity": "periastron distance", "from the data": "", "from the model": f"{rp:.1f} ± {rp_err:.1f}",
         "unit": "stellar radii"},
        {"quantity": "χ²/ν of the fit", "from the data": "", "from the model": f"{fit['chi2_nu']:.0f}",
         "unit": "≫ 1: ripple and heating are not in the model"},
    ]
    return pd.DataFrame(rows)


def kepler_vs_tess(centers, med, tess, period, t0):
    """Figure: the same mean profile from Kepler (2009-13) and TESS (2019-24). None if no TESS data."""
    if tess.empty:
        return None
    ct, mt, _et = mean_profile(tess, period, t0, nbins=301)   # TESS caught only a few flares: wider bins
    fig = go.Figure()
    for x, y, name in [(centers, med, "Kepler"), (ct, mt, "TESS")]:
        x, y = _in_window(x, y)
        fig.add_trace(go.Scatter(x=x, y=y, mode="lines+markers", name=name, marker=dict(size=4),
                                 line=dict(width=1.5, color=plotting.COLORS[name])))
    fig.update_layout(title="Same star, two telescopes: Kepler vs TESS (TESS sees a redder band)",
                      xaxis_title=plotting.PHASE_LABEL, yaxis_title=plotting.FLUX_LABEL)
    return fig


def _scaled(g):
    """Shift and scale a model curve so its window edge is 0 and its largest deviation is 1."""
    edge = 0.5 * (g[0] + g[-1])
    return (g - edge) / np.max(np.abs(g - edge))


def e_slider(centers, med, fit, period):
    """Interactive: a slider for e redraws the model shape over our profile (only the shape is compared)."""
    c, m = _in_window(centers, med)
    edge = np.median(m[np.abs(c) > 0.8 * WINDOW])
    data_scaled = (m - edge) / (np.max(m) - edge)
    grid = np.linspace(-WINDOW, WINDOW, 1001)
    e_values = sorted(set(np.round(np.arange(0.5, 0.96, 0.05), 2)) | {round(float(fit["e"]), 3)})

    fig = go.Figure(go.Scatter(x=c, y=data_scaled, mode="markers", name="KOI-54, Kepler",
                               marker=dict(size=4, color=plotting.COLORS["Kepler"])))
    for e in e_values:
        g = orbit.heartbeat_model(grid * period, period, fit["tp"], e, fit["i"], fit["omega"], 1.0, 0.0)
        fig.add_trace(go.Scatter(x=grid, y=_scaled(g), mode="lines", name=f"model, e = {e}", visible=False,
                                 line=dict(width=2, color=plotting.COLORS["flare"])))
    active = e_values.index(round(float(fit["e"]), 3))
    fig.data[1 + active].visible = True
    steps = [dict(method="update", label=f"{e}",
                  args=[{"visible": [True] + [j == k for j in range(len(e_values))]}])
             for k, e in enumerate(e_values)]
    fig.update_layout(sliders=[dict(active=active, steps=steps, currentvalue=dict(prefix="eccentricity e = "))],
                      title="How the orbit's elongation sets the width: move the slider",
                      xaxis_title=plotting.PHASE_LABEL, yaxis_title=SHAPE_LABEL)
    return fig


def orientation_grid(e, period, inclinations=(5.5, 30, 60, 90), omegas=(0, 45, 90, 135)):
    """Grid of model shapes for several i and ω at our e (like Fig. 5 of Thompson et al. 2012).
    The KOI-54 row (i = 5.5°) is highlighted: there all four look the same."""
    titles = [f"i = {i}°, ω = {w}°" + ("  ← KOI-54" if i == inclinations[0] and w == omegas[0] else "")
              for i in inclinations for w in omegas]
    fig = make_subplots(rows=len(inclinations), cols=len(omegas), shared_xaxes=True, shared_yaxes=True,
                        subplot_titles=titles, x_title=plotting.PHASE_LABEL, y_title=SHAPE_LABEL,
                        vertical_spacing=0.06)
    grid = np.linspace(-WINDOW, WINDOW, 801)
    for r, i in enumerate(inclinations, start=1):
        for col, w in enumerate(omegas, start=1):
            g = orbit.heartbeat_model(grid * period, period, 0.0, e, i, w, 1.0, 0.0)
            color = plotting.COLORS["flare"] if r == 1 else plotting.COLORS["model"]
            fig.add_trace(go.Scatter(x=grid, y=_scaled(g), mode="lines", showlegend=False,
                                     line=dict(width=2, color=color)), row=r, col=col)
    fig.update_layout(title=f"Shape for different tilts i and orientations ω (e = {e:.2f}); "
                            "nearly face-on (top row) the shape does not depend on ω",
                      height=800)
    return fig


def orbit_sketch(e, a, r_star_mean, radii):
    """To scale: the orbit of one star around the other (relative orbit), stars drawn at true size."""
    E = np.linspace(0, 2 * np.pi, 721)
    x, y = a * (np.cos(E) - e), a * np.sqrt(1 - e**2) * np.sin(E)      # focus (star 1) at the origin
    rp, ra = a * (1 - e), a * (1 + e)
    fig = go.Figure(go.Scatter(x=x, y=y, mode="lines", name="orbit", line=dict(color=plotting.COLORS["model"])))

    def star(cx, r, color):
        fig.add_shape(type="circle", x0=cx - r, x1=cx + r, y0=-r, y1=r, fillcolor=color, line_width=0)

    star(0.0, radii[0], plotting.COLORS["Kepler"])
    star(rp, radii[1], plotting.COLORS["TESS"])
    star(-ra, radii[1], plotting.COLORS["TESS"])
    fig.add_annotation(x=rp, y=0, text=f"periastron: {rp:.1f} R☉ ≈ {rp / r_star_mean:.1f} stellar radii",
                       ax=40, ay=-60)
    fig.add_annotation(x=-ra, y=0, text=f"apastron: {ra:.0f} R☉", ax=0, ay=-50)
    fig.update_layout(title=f"The orbit to scale (e = {e:.2f}, a = {a:.0f} R☉); circles are the stars' real sizes",
                      xaxis_title="x (R☉, solar radii)", yaxis_title="y (R☉, solar radii)", showlegend=False)
    fig.update_yaxes(scaleanchor="x", scaleratio=1)
    return fig
