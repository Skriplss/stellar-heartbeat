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


def _titles(fig, title, subtitle, height=None):
    """Short title, one grey line of explanation under it, legend on the right above the plot."""
    fig.update_layout(title=dict(text=title, subtitle=dict(text=subtitle, font=dict(size=13, color="#666666")),
                                 x=0, xanchor="left", xref="paper"),
                      margin=dict(t=110), legend=dict(y=1.02, x=1, xanchor="right"))
    if height:
        fig.update_layout(height=height)
    return fig


# Kepler turned by 90° every quarter, so every 4th quarter the star fell on the same CCD again.
# Q0 (10 commissioning days) was taken in the same position as Q1. Colours: categorical slots 4-7 of the
# core palette (1-3 already mean Kepler, TESS and flare), checked for colour-blind readers; labelled directly.
ROLL_COLORS = ["#f2a600", "#ee7fac", "#008a17", "#6a4ce2"]


def _roll(quarter):
    """0 for Q0, Q1, Q5, Q9, ... ; 1 for Q2, Q6, ... : the four positions of the telescope."""
    return 0 if quarter == 0 else (quarter - 1) % 4


def _no_webgl(fig):
    """core.plotting draws points with Scattergl (WebGL); a browser without WebGL shows nothing at all.
    Swap them for plain Scatter: same look, works everywhere (our point counts are small enough)."""
    out = go.Figure(layout=fig.layout)
    for tr in fig.data:
        out.add_trace(go.Scatter({k: v for k, v in tr.to_plotly_json().items() if k != "type"})
                      if tr.type == "scattergl" else tr)
    return out


def raw_lightcurve(raw):
    """Before the filters: raw Kepler SAP flux, each quarter at its own level (different CCD), with drifts."""
    kep = raw[(raw.mission == "Kepler") & np.isfinite(raw.flux)]
    kep = kep.assign(x=kep.time_bjd - plotting.BKJD0, flux=kep.flux / np.median(kep.flux))
    fig = go.Figure()
    for roll in range(4):
        part = kep[kep.segment.map(_roll) == roll].iloc[::4]         # every 4th point (~2 h): display only
        quarters = ", ".join(f"Q{q}" for q in sorted(part.segment.unique()))
        fig.add_trace(go.Scatter(x=part.x, y=part.flux, mode="markers", name=f"CCD position {roll + 1}: {quarters}",
                                 marker=dict(size=3, color=ROLL_COLORS[roll]),
                                 hovertemplate="%{x:.2f} d, %{y:.4f}<extra></extra>"))
    for q, part in kep.groupby("segment"):
        fig.add_annotation(x=part.x.median(), y=part.flux.quantile(0.99), text=f"Q{q}", showarrow=False,
                           yshift=16, font=dict(size=11, color="#666666"))
    q8 = kep[kep.segment == 8]                                         # a flare in the middle, near level 1
    spike = q8.loc[q8.flux.idxmax()]
    fig.add_annotation(x=spike.x, y=spike.flux, text="a flare: +0.7%", ax=0, ay=70, font=dict(size=12),
                       bgcolor="white")
    fig.update_layout(xaxis_title=plotting.TIME_LABEL, yaxis_title="SAP flux / its overall median",
                      margin=dict(b=120))
    _titles(fig, "Raw Kepler SAP flux, before our filters",
            "Each quarter the telescope turned by 90° and the star fell on another CCD: the level jumps by up to 6%, "
            "every 4th quarter it repeats. The spikes are the flares (0.7%).", height=560)
    fig.update_layout(legend=dict(orientation="h", y=-0.22, x=0, xanchor="left", yanchor="top"))
    return fig


def profile_with_model(kepler, centers, med, err, fit, shape, period, t0):
    """Top: all cleaned Kepler points folded, the mean profile, the fitted model; peak and widths marked.
    Bottom: residuals data − model — what the model leaves out (tidal oscillations, mutual heating)."""
    phase = stats.fold(kepler.time_bjd.values, period, t0)
    ph, fl = _in_window(phase, kepler.flux.values)
    c, m, e = _in_window(centers, med, err)
    grid = np.linspace(-WINDOW, WINDOW, 2001)
    top = _no_webgl(plotting.phase_plot(ph, fl, binned=(c, m, e), model=(grid, model_curve(grid, fit, period))))

    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.7, 0.3], vertical_spacing=0.04)
    for trace in top.data:
        fig.add_trace(trace, row=1, col=1)
    resid = (m - model_curve(c, fit, period)) * 1e6
    fig.add_trace(go.Scatter(x=c, y=resid, mode="lines+markers", name="data − model",
                             marker=dict(size=4, color=plotting.COLORS["model"]),
                             line=dict(width=1, color=plotting.COLORS["model"])), row=2, col=1)
    fig.add_hline(y=0, line=dict(width=1, color="#888888"), row=2, col=1)

    marks = [(shape["peak_phase"], "peak", "top"),                    # half height below: no crowding at the top
             (shape["half_left"], "half height", "bottom"), (shape["half_right"], "half height", "bottom"),
             (shape["tenth_left"], "10% (start)", "top"), (shape["tenth_right"], "10% (end)", "top")]
    for x, label, where in marks:
        fig.add_vline(x=x, line=dict(width=1, dash="dot", color=plotting.COLORS["flare"]), row=1, col=1,
                      annotation_text=label, annotation_position=where)
    fig.add_annotation(x=0.5 * (shape["half_left"] + shape["half_right"]), y=shape["base"] + shape["amplitude"] / 2,
                       text=f"FWHM = {shape['fwhm']:.1f} h", showarrow=False, yshift=14, row=1, col=1)
    ripple = 1 / 90                                  # one cycle of the 90th orbital harmonic, in phase
    fig.add_vrect(x0=0, x1=ripple, fillcolor=plotting.COLORS["flare"], opacity=0.15, line_width=0, row=2, col=1,
                  annotation_text=f"one tidal oscillation, P/90 ≈ {_hours(ripple, period):.0f} h",
                  annotation_position="top left")
    n_flares = len(np.unique(np.round((kepler.time_bjd - t0) / period)))
    _titles(fig, f"Mean brightening: {n_flares} Kepler flares on top of each other",
            "Top: our cleaned SAP points (grey), their median (black), the tidal model (green). "
            "Bottom: what the model leaves out, the 11-hour tidal oscillations.", height=700)
    fig.update_yaxes(title_text=plotting.FLUX_LABEL, row=1, col=1,         # a few stray points must not
                     range=[np.min(m) - 0.0015, np.max(m) + 0.001])          # squash the profile
    fig.update_yaxes(title_text=RESID_LABEL, row=2, col=1)
    fig.update_xaxes(title_text=plotting.PHASE_LABEL, range=[-WINDOW, WINDOW], row=2, col=1)
    return fig


def numbers_table(shape, model_shape, fit, e_err, e_sys, rp, rp_err):
    """Table: shape measured on the data and on the smooth model side by side, then the fit."""
    rows = [{"quantity": name, "from the data": f"{shape[k]:.3g}", "from the model": f"{model_shape[k]:.3g}",
             "unit": unit} for k, name, unit in [
                ("fwhm", "width at half height (FWHM)", "h"),
                ("rise_time", "rise: 10% → peak", "h"),
                ("decay_time", "decay: peak → 10%", "h"),
                ("asymmetry", "asymmetry = decay / rise", "")]]
    rows.append({"quantity": "dip next to the peak", "from the data": f"{1e6 * shape['dip_depth']:.0f}",
                 "from the model": f"{1e6 * model_shape['dip_depth']:.0f}", "unit": "ppm"})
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
    n_tess = len(np.unique(np.round((tess.time_bjd - t0) / period)))
    fig.update_layout(xaxis_title=plotting.PHASE_LABEL, yaxis_title=plotting.FLUX_LABEL)
    return _titles(fig, "Same star, two telescopes: Kepler (2009–13) and TESS (2019–24)",
                   f"TESS caught only {n_tess} complete flares, so its curve is coarser; "
                   "it also observes in a redder band.", height=520)


def _scaled(g):
    """Shift and scale a model curve so its window edge is 0 and its largest deviation is 1."""
    edge = 0.5 * (g[0] + g[-1])
    return (g - edge) / np.max(np.abs(g - edge))


SLIDERS = {
    "e": ("eccentricity e", [0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95],
          "How the orbit's elongation sets the width of the flash"),
    "i": ("inclination i, deg", [0, 10, 20, 30, 45, 60, 75, 90],
          "How the tilt of the orbit changes the shape (0° = seen from above, like KOI-54)"),
    "omega": ("orientation ω, deg", [0, 30, 60, 90, 120, 150, 180],
              "How the turn of the orbit changes the shape: it only matters when the orbit is tilted"),
}


def _data_scaled(centers, med):
    c, m = _in_window(centers, med)
    edge = np.median(m[np.abs(c) > 0.8 * WINDOW])
    return c, (m - edge) / (np.max(m) - edge)


def param_slider(centers, med, fit, period, name, values=None):
    """Interactive (task step 6): our profile and the model with one parameter moved by a slider, the others
    at their fitted values. Only the shape is compared: both are scaled so the peak is 1."""
    label, default, title = SLIDERS[name]
    values = sorted(set(default if values is None else values) | {round(float(fit[name]), 3)})
    c, data = _data_scaled(centers, med)
    grid = np.linspace(-WINDOW, WINDOW, 1001)

    fig = go.Figure(go.Scatter(x=c, y=data, mode="markers", name="KOI-54, Kepler",
                               marker=dict(size=4, color=plotting.COLORS["Kepler"])))
    for v in values:
        p = {**fit, name: v}
        g = orbit.heartbeat_model(grid * period, period, p["tp"], p["e"], p["i"], p["omega"], 1.0, 0.0)
        fig.add_trace(go.Scatter(x=grid, y=_scaled(g), mode="lines", name=f"model, {label} = {v}", visible=False,
                                 line=dict(width=2, color=plotting.COLORS["flare"])))
    active = values.index(round(float(fit[name]), 3))           # start at our fitted value
    fig.data[1 + active].visible = True
    steps = [dict(method="update", label=f"{v:g}" + (" (fit)" if k == active else ""),
                  args=[{"visible": [True] + [j == k for j in range(len(values))]}])
             for k, v in enumerate(values)]
    fig.update_layout(sliders=[dict(active=active, steps=steps, currentvalue=dict(prefix=f"{label} = "),
                                    pad=dict(t=70))],                  # below the x-axis title, not on it
                      xaxis_title=plotting.PHASE_LABEL, yaxis_title=SHAPE_LABEL)
    return _titles(fig, title, "Move the slider. Blue: our profile; green: the model, the other parameters "
                               "at their fitted values. Both scaled to peak = 1.", height=620)


def orientation_grid(e, period, centers, med, inclinations=(5.5, 30, 60, 90), omegas=(0, 45, 90, 135)):
    """Grid of model shapes for several i and ω at our e (like Fig. 5 of Thompson et al. 2012).
    The KOI-54 row (i = 5.5°) is highlighted and our measured profile is drawn in its first panel."""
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
    c, data = _data_scaled(centers, med)
    fig.add_trace(go.Scatter(x=c, y=data, mode="markers", name="KOI-54, Kepler", showlegend=False,
                             marker=dict(size=3, color=plotting.COLORS["Kepler"])), row=1, col=1)
    return _titles(fig, f"Flare shape for different tilts i and turns ω of the orbit (e = {e:.2f})",
                   "Top row: nearly face-on, like KOI-54: the shape does not depend on ω. "
                   "Tilted orbits add dips. Blue points: our profile.", height=850)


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
    fig.add_shape(type="line", x0=0, x1=rp, y0=0, y1=0, line=dict(width=1, dash="dot", color="#888888"))
    fig.add_annotation(x=0, y=0, text="star 1", showarrow=False, yshift=-22)
    fig.add_annotation(x=rp, y=0, text=f"<b>periastron</b><br>{rp:.1f} R☉ ≈ {rp / r_star_mean:.1f} stellar radii",
                       ax=20, ay=80, xanchor="left", align="left", bgcolor="white")
    fig.add_annotation(x=-ra, y=0, text=f"<b>apastron</b><br>{ra:.0f} R☉", ax=60, ay=-60, bgcolor="white")
    pad = 12
    fig.update_xaxes(title_text="x (R☉, solar radii)", range=[-ra - pad, rp + 6 * pad], constrain="domain")
    fig.update_yaxes(title_text="y (R☉, solar radii)", scaleanchor="x", scaleratio=1)
    fig.update_layout(showlegend=False)
    return _titles(fig, f"The orbit to scale: e = {e:.2f}, a = {a:.0f} R☉",
                   "Star 2 around star 1; circles are the stars' real sizes.", height=620)
