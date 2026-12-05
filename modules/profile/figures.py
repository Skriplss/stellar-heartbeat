"""Figures of the profile module. Series colours come from core.plotting; the figures are dark, on the background
of Streamlit's dark theme (palette below).
Everything the viewer reads (titles, axes, legends, tables) is in Slovak, numbers with a decimal comma;
code, comments and Result keys stay in English like the rest of the project."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from core import orbit, plotting, stats
from modules.profile.analysis import mean_profile, model_curve

WINDOW = 0.5          # phase plots show the whole orbit, -0.5..0.5 (the fit itself uses |phase| < 0.1)
# Axis labels in Slovak (core.plotting has the English ones; same meaning and units)
TIME_LABEL = "Čas, BJD − 2454833 (d)"
PHASE_LABEL = "Orbitálna fáza (0 = maximum zjasnenia)"
FLUX_LABEL = "Normovaný tok (pokojová úroveň = 1)"
SHAPE_LABEL = "Zjasnenie, škálované (vrchol = 1)"

# Kepler turned by 90° every quarter, so every 4th quarter the star fell on the same CCD again.
# Q0 (10 commissioning days) was taken in the same position as Q1. Colours: categorical slots 4-7 of the
# core palette (1-3 already mean Kepler, TESS and flare), stepped for the dark background and checked for
# colour-blind readers (dataviz validator); labelled directly.
ROLL_COLORS = ["#d18f00", "#d9689a", "#169a35", "#7a5ff0"]
# Dark figures, on the background of Streamlit's dark theme, so they sit in the page. Every colour is set in the
# figure itself: the theme would otherwise colour text elements one by one (it gave white on white before).
BG = "#0e1117"                    # Streamlit's dark background
INK = "#e8e8e8"                   # text
MUTED = "#9aa0a6"                 # subtitles, quarter labels, secondary notes
GRID = "#262b36"                  # hairline grid, one step off the background
AXIS = "#4a5060"                  # axis lines and ticks
CURVE = "#d0d0d0"                 # neutral curves (core.plotting's near-black would vanish on the dark background)
LABEL_INK = INK                   # text on label boxes
LABEL_BG = "rgba(14,17,23,0.85)"  # label boxes: the background colour, a little see-through
# Streamlit's own typeface, so the figures read as part of the page; system sans-serif where it is missing
FONT = '"Source Sans Pro", "Source Sans 3", "Segoe UI", Roboto, sans-serif'


def sk(x, fmt):
    """A number the Slovak way: decimal comma (0,82 instead of 0.82)."""
    return f"{x:{fmt}}".replace(".", ",")


def _in_window(x, *arrays):
    s = np.abs(x) <= WINDOW
    return (x[s],) + tuple(a[s] for a in arrays)


def finish(fig):
    """Last touch for every figure of the tab.

    Colours: the dark palette above, set on every text element (title, legend, axis titles, tick labels,
    sliders), hairline axes, a faint grid, dark hover boxes, a quiet toolbar.
    Size: every visitor's browser downloads all figures: x and y go as float32 instead of float64 (half the
    size). float32 keeps 7 digits: 0.1 ppm of flux, 9 s of time over the 4 Kepler years."""
    fig.update_layout(paper_bgcolor=BG, plot_bgcolor=BG, font=dict(family=FONT, color=INK, size=13),
                      title_font=dict(family=FONT, color=INK, size=20), legend_font_color=INK,
                      legend_bgcolor="rgba(0,0,0,0)", legend_itemsizing="constant",   # 2-px dots: a visible key
                      hoverlabel=dict(bgcolor="#1c2130", bordercolor=AXIS, font=dict(family=FONT, color=INK)),
                      modebar=dict(bgcolor="rgba(0,0,0,0)", color="#5c6270", activecolor=MUTED,
                                   remove=["lasso2d", "select2d", "autoScale2d"]))
    for update in (fig.update_xaxes, fig.update_yaxes):
        update(gridcolor=GRID, gridwidth=1, showline=True, linecolor=AXIS, linewidth=1, zeroline=False,
               ticks="outside", ticklen=4, tickcolor=AXIS, tickfont_color=INK, title_font_color=INK,
               title_standoff=12)
    for slider in fig.layout.sliders:                          # in the palette, not plotly's default grey
        slider.update(font=dict(color=INK, size=13), bgcolor=GRID, activebgcolor=plotting.COLORS["flare"],
                      bordercolor=AXIS, borderwidth=1, tickcolor=AXIS, ticklen=5,
                      currentvalue=dict(font=dict(color=INK, size=15), xanchor="left"))
    for tr in fig.data:
        for axis in ("x", "y"):
            values = getattr(tr, axis, None)
            if values is not None and np.asarray(values).dtype.kind == "f":
                setattr(tr, axis, np.asarray(values, dtype=np.float32))
    return fig


def _titles(fig, title, subtitle, height=None):
    """Short title, one muted line of explanation under it, the legend in its own row just above the plot (beside
    the subtitle it collided with it on narrow screens). separators: decimal comma and a space between
    thousands on the axes, as Slovak readers expect."""
    fig.update_layout(title=dict(text=title, subtitle=dict(text=subtitle, font=dict(size=13, color=MUTED)),
                                 x=0, xanchor="left", xref="paper"),
                      margin=dict(t=125), separators=", ",
                      legend=dict(orientation="h", x=0, xanchor="left", y=1.01, yanchor="bottom"))
    if height:
        fig.update_layout(height=height)
    return fig


def _model_grid():
    """Phase grid for model curves over the whole orbit: 1-h steps around the flare (|phase| < 0.06), where the
    model changes fast, 4-h steps elsewhere, where it is nearly flat. ~370 points; 1-h steps everywhere: 1000."""
    return np.unique(np.concatenate([np.linspace(-0.5, 0.5, 251), np.linspace(-0.06, 0.06, 121)]))


def _relevel(model_at, grid, centers, med):
    """Level offset C again for the whole-orbit data. The fit used flare windows levelled by a line through their
    sides, the whole orbit is levelled by a parabola per orbit (filters.whole_orbit): the zero points differ by
    ~0.02%. Only C moves: the model's quiet level (|phase| > 0.15) is set to the data's; the shape and e stay as
    fitted. Returns the shift to add to the model."""
    return np.nanmedian(med[np.abs(centers) > 0.15]) - np.median(model_at(grid[np.abs(grid) > 0.15]))


def _roll(quarter):
    """0 for Q0, Q1, Q5, Q9, ... ; 1 for Q2, Q6, ... : the four positions of the telescope."""
    return 0 if quarter == 0 else (quarter - 1) % 4


# The browser draws every point as its own SVG element: point clouds are thinned for display only (the analysis
# uses every point). Raw curve: every 3rd point (1.5 h) within ±1.25 d of a flare, so the 21-h peak keeps its
# height; every 32nd (16 h) in the quiet parts, where the level changes slowly: ~3 300 points instead of 16 000
# (in Chrome 350 -> ~100 ms). Profile: every 20th point as the grey haze, ~3 200; its median line uses all.
THIN_FLARE, THIN_QUIET, THIN_PROFILE = 3, 32, 20


def _thin(df, period, t0):
    """Display subset of a light curve: dense near the flares, sparse between them."""
    near = np.abs(stats.fold(df.time_bjd.values, period, t0)) < 0.03
    k = np.arange(len(df))
    return df[np.where(near, k % THIN_FLARE == 0, k % THIN_QUIET == 0)]


def raw_lightcurve(raw, period, t0):
    """Before the filters: raw Kepler SAP flux, each quarter at its own level (different CCD), with drifts."""
    kep = raw[(raw.mission == "Kepler") & np.isfinite(raw.flux)]
    kep = kep.assign(x=kep.time_bjd - plotting.BKJD0, flux=kep.flux / np.median(kep.flux))
    fig = go.Figure()
    shown = []
    for roll in range(4):
        part = _thin(kep[kep.segment.map(_roll) == roll], period, t0)
        quarters = ", ".join(f"Q{q}" for q in sorted(part.segment.unique()))
        fig.add_trace(go.Scatter(x=part.x, y=part.flux, mode="markers", name=f"poloha CCD {roll + 1}: {quarters}",
                                 marker=dict(size=3, color=ROLL_COLORS[roll]),
                                 hovertemplate="%{x:.2f} d, %{y:.4f}<extra></extra>"))
        shown.append(part.flux.values)
    level = kep.groupby("segment").flux.median()
    jump = level.diff().abs().max()                       # largest step between neighbouring quarters
    for q, part in kep.groupby("segment"):
        fig.add_annotation(x=part.x.median(), y=part.flux.quantile(0.99), text=f"Q{q}", showarrow=False,
                           yshift=16, font=dict(size=11, color=MUTED))
    q8 = kep[kep.segment == 8]                                         # a flare in the middle, near level 1
    spike = q8.loc[q8.flux.idxmax()]
    fig.add_annotation(x=spike.x, y=spike.flux, text="zjasnenie: +0,7 %", ax=0, ay=70, arrowcolor=INK,
                       font=dict(size=12, color=LABEL_INK), bgcolor=LABEL_BG)
    # Fixed range: plotly's autorange also makes room for the arrow and the Q labels and stretched the axis to
    # 0.8-1.2, flattening the 0.7% flares. Extra room on top for the Q labels.
    lo, hi = np.min(np.concatenate(shown)), np.max(np.concatenate(shown))
    fig.update_layout(xaxis_title=TIME_LABEL, yaxis_title="Tok SAP / jeho celkový medián", margin=dict(b=120),
                      yaxis_range=[lo - 0.1 * (hi - lo), hi + 0.25 * (hi - lo)])
    _titles(fig, "Surový tok SAP z Keplera, pred našimi filtrami",
            "Každý štvrťrok sa teleskop otočil o 90° a hviezda padla na iný CCD čip: úroveň skáče až o "
            f"{sk(100 * jump, '.1f')} %, "
            "každý 4. štvrťrok sa opakuje. Špičky sú zjasnenia (0,7 %).", height=560)
    fig.update_layout(legend=dict(orientation="h", y=-0.22, x=0, xanchor="left", yanchor="top",
                                  itemsizing="constant"))          # legend dots larger than the 3-px markers
    return fig


def _bracket(fig, x0, x1, y, label, side):
    """A horizontal bracket |----| from x0 to x1 at height y with its label beside it: a flare width that stays
    readable even when the flare is a narrow spike on the whole-orbit axis."""
    fig.add_trace(go.Scatter(x=[x0, x1], y=[y, y], mode="lines+markers", showlegend=False, hoverinfo="skip",
                             line=dict(width=2, color=INK),
                             marker=dict(symbol="line-ns-open", size=12, color=INK, line=dict(width=2))))
    fig.add_annotation(x=x1 if side == "right" else x0, y=y, text=label, showarrow=False,
                       xanchor="left" if side == "right" else "right", xshift=10 if side == "right" else -10,
                       bgcolor=LABEL_BG, font=dict(size=13, color=LABEL_INK))


def profile_with_model(points, centers, med, err, fit, shape, period, t0, n_fit, data_amp):
    """The whole orbit: Kepler points folded (every 20th, ~3 200: light for the browser), the mean profile as a
    line, the fitted model; the flare widths of the smooth model as brackets (shape = its shape_numbers: the
    ripple moves the crossings of the raw profile). No residual panel (the user dropped it): the tidal ripple the
    model leaves out is seen on the profile line itself. points, centers, med, err: the whole-orbit data
    (filters.whole_orbit); n_fit: complete flares in the fit; data_amp: flare height of the data, as in the
    explain and the numbers table, written at the peak of the blue line (the model peaks 0.01 % higher)."""
    phase = stats.fold(points.time_bjd.values, period, t0)
    ph, fl = _in_window(phase[::THIN_PROFILE], points.flux.values[::THIN_PROFILE])
    c, m, _e = _in_window(centers, med, err)
    grid = _model_grid()
    shift = _relevel(lambda x: model_curve(x, fit, period), grid, c, m)

    def model(x):
        return model_curve(x, fit, period) + shift

    fig = go.Figure([
        go.Scatter(x=ph, y=fl, mode="markers", name=f"merania (každé {THIN_PROFILE}.)", hoverinfo="skip",
                   marker=dict(size=2, color=plotting.COLORS["points"], opacity=0.3)),
        go.Scatter(x=c, y=m, mode="lines", name=f"medián, {len(c)} intervalov na obeh",
                   line=dict(width=1.5, color=plotting.COLORS["Kepler"])),
        go.Scatter(x=grid, y=model(grid), mode="lines", name="model (fit)",
                   line=dict(width=2.5, color=plotting.COLORS["flare"])),
    ])
    base, amp = shape["base"] + shift, shape["amplitude"]
    top = np.nanargmax(m)
    fig.add_annotation(x=c[top], y=m[top], text=f"<b>vrchol</b>: +{sk(100 * data_amp, '.2f')} %",
                       ax=70, ay=-5, xanchor="left", arrowcolor=INK, bgcolor=LABEL_BG,
                       font=dict(size=13, color=LABEL_INK))
    _bracket(fig, shape["half_left"], shape["half_right"], base + amp / 2,
             f"FWHM = {sk(shape['fwhm'], '.1f')} h (šírka v polovici výšky)", "right")
    _bracket(fig, shape["tenth_left"], shape["tenth_right"], base + amp / 10,
             f"10 %: nárast {sk(shape['rise_time'], '.1f')} h, pokles {sk(shape['decay_time'], '.1f')} h", "left")
    n_orbits = len(np.unique(np.round((points.time_bjd - t0) / period)))
    _titles(fig, f"Priemerné zjasnenie počas celého obehu: {n_orbits} obehov z Keplera, poskladaných cez seba",
            f"Model fitovaný na {n_fit} úplných zjasneniach, jeho pokojová úroveň prispôsobená tomuto grafu; šírky "
            "na hladkom modeli. Vlnky na modrej čiare: 11-hodinové slapové oscilácie, ktoré model neobsahuje.",
            height=600)
    fig.update_layout(xaxis=dict(title_text=PHASE_LABEL, range=[-WINDOW, WINDOW]),
                      yaxis=dict(title_text=FLUX_LABEL,                    # a few stray points must not
                                 range=[np.nanmin(m) - 0.0006, np.nanmax(m) + 0.0008]))   # squash the profile
    return fig


def numbers_table(shapes, fit, free, e_err, e_boot, e_sys, e_ripple, rp, rp_err):
    """Table: the shape measured four ways side by side (data / data averaged over one ripple period /
    smooth model / model averaged the same way), then the fits. shapes: column name -> shape_numbers()."""
    cols = list(shapes)
    rows = []
    for k, name, unit, scale, fmt in [("fwhm", "šírka v polovici výšky (FWHM)", "h", 1, ".1f"),
                                      ("rise_time", "nárast: 10 % → vrchol", "h", 1, ".1f"),
                                      ("decay_time", "pokles: vrchol → 10 %", "h", 1, ".1f"),
                                      ("asymmetry", "asymetria = pokles / nárast", "", 1, ".2f"),
                                      ("dip_depth", "jamka vedľa vrcholu", "ppm", 1e6, ".0f"),
                                      ("amplitude", "amplitúda", "%", 100, ".3f")]:
        rows.append({"veličina": name, **{c: sk(scale * shapes[c][k], fmt) for c in cols}, "jednotka / poznámka": unit})
    model = cols[2]                                             # fit results go under the smooth-model column

    def fit_row(quantity, value, unit):
        return {"veličina": quantity, **{c: (value if c == model else "") for c in cols}, "jednotka / poznámka": unit}

    rows += [
        fit_row(f"e (fit, i pevne {sk(fit['i'], 'g')}°)", f"{sk(fit['e'], '.3f')} ± {sk(e_err, '.3f')}",
                f"±{sk(e_boot, '.3f')} prevzorkovanie zjasnení, ±{sk(e_sys, '.3f')} okno fitu, "
                f"±{sk(e_ripple, '.3f')} vlnenie"),
        fit_row("e, i, ω pri voľnom i", f"{sk(free['e'], '.3f')}; {free['i']:.0f}°; {free['omega']:.0f}°",
                f"χ²/ν {free['chi2_nu']:.0f} oproti {fit['chi2_nu']:.0f}: sklon sa zamieňa s e"),
        fit_row("vzdialenosť v periastre", f"{sk(rp, '.1f')} ± {sk(rp_err, '.1f')}", "polomery hviezdy"),
        fit_row("χ²/ν fitu", f"{fit['chi2_nu']:.0f}", "≫ 1: slapové oscilácie nie sú v modeli"),
    ]
    return pd.DataFrame(rows)


def chi2_valley(e_values, chi2_fixed, chi2_free, e_fit, e_err, e_catalog, i_catalog):
    """How sharply the light curve picks e: chi^2/nu of the best fit at each fixed e, with the tilt fixed at
    the catalog value and with the tilt free. Narrow valley = e measured; flat valley = e trades off with i.
    The catalog e is a thin labelled line (the grey ±0.05 band was dropped at the user's request)."""
    fig = go.Figure()
    fig.add_vline(x=e_catalog, line=dict(width=1, color=MUTED))
    fig.add_annotation(x=e_catalog, y=0, yref="paper", text=f"katalóg: e = {sk(e_catalog, 'g')}", showarrow=False,
                       xanchor="left", yanchor="bottom", xshift=6, yshift=4, font=dict(color=MUTED))
    for y, name, color in [(chi2_fixed, f"sklon pevne {sk(i_catalog, 'g')}° (katalóg)", plotting.COLORS["flare"]),
                           (chi2_free, "sklon voľný", CURVE)]:
        fig.add_trace(go.Scatter(x=e_values, y=y, mode="lines+markers", name=name, line=dict(width=2, color=color),
                                 marker=dict(size=9, line=dict(width=2, color=BG)),    # ring: dots apart where
                                 hovertemplate="e = %{x:.2f}: χ²/ν = %{y:.0f}<extra></extra>"))  # curves cross
    fig.add_vline(x=e_fit, line=dict(width=1.5, dash="dot", color=plotting.COLORS["flare"]))
    fig.add_annotation(x=e_fit, y=1, yref="paper", text=f"<b>náš fit: e = {sk(e_fit, '.2f')} ± {sk(e_err, '.2f')}</b>",
                       showarrow=False, xanchor="right", yanchor="top", xshift=-6, bgcolor=LABEL_BG,
                       font=dict(color=LABEL_INK))                       # left of our line: the catalog is right
    flat = e_values[chi2_free <= 1.05 * chi2_free.min()]        # within 5% of the best: as good as the best
    fig.update_layout(xaxis_title="excentricita e (pevná pri každom fite)",
                      yaxis_title="χ²/ν najlepšieho fitu (menej = lepšie)",
                      yaxis_range=[0.9 * min(chi2_fixed.min(), chi2_free.min()), 2.5 * chi2_free.min()])
    return _titles(fig, "Ako presne svetelná krivka určuje e",
                   f"So sklonom pevne na katalógových {sk(i_catalog, 'g')}° je údolie úzke. Pri voľnom sklone je dno "
                   f"ploché od {sk(flat.min(), '.2f')} po {sk(flat.max(), '.2f')}: fit vymení sklon za e a opíše dáta "
                   "rovnako dobre.", height=520)


def kepler_vs_tess(centers, med, tess, period, t0):
    """Figure: the same mean profile over the whole orbit from Kepler (2009-13) and TESS (2019-24).
    tess: whole-orbit TESS data (filters.whole_orbit). None if no TESS data."""
    if tess.empty:
        return None
    ct, mt, _et = mean_profile(tess, period, t0, nbins=301)   # TESS caught only a few flares: wider bins
    fig = go.Figure()
    for x, y, name in [(centers, med, "Kepler"), (ct, mt, "TESS")]:
        x, y = _in_window(x, y)
        fig.add_trace(go.Scatter(x=x, y=y, mode="lines", name=name, line=dict(width=1.5, color=plotting.COLORS[name])))
    n_sectors = tess.segment.nunique()
    fig.update_layout(xaxis_title=PHASE_LABEL, yaxis_title=FLUX_LABEL)
    return _titles(fig, "Tá istá hviezda, dva teleskopy: Kepler (2009–13) a TESS (2019–24)",
                   f"TESS videl hviezdu len v {n_sectors} sektoroch po ~27 d, Kepler 4 roky: preto je krivka TESS "
                   "hrubšia.", height=540)


def _scaled(g):
    """Shift and scale a model curve so its window edge is 0 and its largest deviation is 1."""
    edge = 0.5 * (g[0] + g[-1])
    return (g - edge) / np.max(np.abs(g - edge))


SLIDER_DECIMALS = {"e": 3, "i": 1, "omega": 0}   # the fitted value, as shown on the slider: 0.818, 5.5°, 120°
SLIDERS = {
    "e": ("excentricita e", "", [0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95],
          "Ako pretiahnutie dráhy určuje šírku zjasnenia"),
    "i": ("sklon i", "°", [0, 10, 20, 30, 45, 60, 75, 90],
          "Ako sklon dráhy mení tvar (0° = pohľad zhora, ako pri KOI-54)"),
    "omega": ("natočenie ω", "°", [0, 30, 60, 90, 120, 150, 180],
              "Ako natočenie dráhy mení tvar: záleží na ňom, len keď je dráha sklonená"),
}


def _data_scaled(centers, med):
    c, m = _in_window(centers, med)
    edge = np.median(m[np.abs(c) > 0.8 * WINDOW])               # the quiet level near apastron
    return c, (m - edge) / (np.max(m) - edge)


def param_slider(centers, med, fit, period, name, values=None):
    """Interactive (task step 6): our profile and the model with one parameter moved by a slider, the others
    at their fitted values. Only the shape is compared: both are scaled so the peak is 1."""
    label, unit, default, title = SLIDERS[name]
    ours = round(float(fit[name]), SLIDER_DECIMALS[name])     # a step already at this value is reused
    values = sorted(set(default if values is None else values) | {ours})
    c, data = _data_scaled(centers, med)
    grid = _model_grid()

    fig = go.Figure(go.Scatter(x=c, y=data, mode="lines", name="KOI-54, Kepler",
                               line=dict(width=1.2, color=plotting.COLORS["Kepler"])))
    for v in values:
        p = {**fit, name: v}
        g = orbit.heartbeat_model(grid * period, period, p["tp"], p["e"], p["i"], p["omega"], 1.0, 0.0)
        fig.add_trace(go.Scatter(x=grid, y=_scaled(g), mode="lines", name=f"model, {label} = {sk(v, 'g')}{unit}",
                                 visible=False, line=dict(width=2, color=plotting.COLORS["flare"])))
    active = values.index(ours)                                 # start at our fitted value
    fig.data[1 + active].visible = True
    mark = " (katalóg)" if name == "i" else " (fit)"           # i is fixed at the catalog value, not fitted
    steps = [dict(method="update", label=sk(v, "g") + unit + (mark if k == active else ""),
                  args=[{"visible": [True] + [j == k for j in range(len(values))]}])
             for k, v in enumerate(values)]
    fig.update_layout(sliders=[dict(active=active, steps=steps, currentvalue=dict(prefix=f"{label} = "),
                                    pad=dict(t=70))],                  # below the x-axis title, not on it
                      xaxis_title=PHASE_LABEL, yaxis_title=SHAPE_LABEL)
    return _titles(fig, title, "Posuňte posuvník. Modré: náš profil; zelené: model, ostatné parametre ako v našom "
                               "fite (i pevne na katalógovej hodnote). Oboje škálované na vrchol = 1.", height=620)


def orientation_grid(e, period, centers, med, tp=0.0, inclinations=(5.5, 30, 60, 90), omegas=(0, 45, 90, 135)):
    """Grid of model shapes for several i and ω at our e (like Fig. 5 of Thompson et al. 2012).
    Phase is counted from periastron: for a tilted orbit the brightness maximum is elsewhere.
    The KOI-54 row (i = 5.5°, ω unknown: it does not matter there) is green; our profile, moved by the
    fitted time of periastron tp (d), is drawn in its first panel."""
    titles = [f"i = {sk(i, 'g')}°" + (" (KOI-54)" if i == inclinations[0] else "") + f", ω = {w}°"
              for i in inclinations for w in omegas]
    fig = make_subplots(rows=len(inclinations), cols=len(omegas), shared_xaxes=True, shared_yaxes=True,
                        subplot_titles=titles, x_title="Orbitálna fáza (0 = periastrum)", y_title=SHAPE_LABEL,
                        vertical_spacing=0.06)
    grid = _model_grid()
    for r, i in enumerate(inclinations, start=1):
        for col, w in enumerate(omegas, start=1):
            g = orbit.heartbeat_model(grid * period, period, 0.0, e, i, w, 1.0, 0.0)
            color = plotting.COLORS["flare"] if r == 1 else CURVE
            fig.add_trace(go.Scatter(x=grid, y=_scaled(g), mode="lines", showlegend=False,
                                     line=dict(width=2, color=color)), row=r, col=col)
    c, data = _data_scaled(centers, med)
    fig.add_trace(go.Scatter(x=c - tp / period, y=data, mode="lines", name="KOI-54, Kepler", showlegend=False,
                             line=dict(width=1, color=plotting.COLORS["Kepler"])), row=1, col=1)
    return _titles(fig, f"Tvar zjasnenia pri rôznych sklonoch i a natočeniach ω dráhy (e = {sk(e, '.2f')})",
                   "Horný rad: dráha takmer zhora, ako pri KOI-54: tvar nezávisí od ω (naše ω nepoznáme). "
                   "Sklonené dráhy pridávajú poklesy. Modrá čiara: náš profil.", height=850)


def orbit_sketch(e, a, r_star_mean, radii):
    """To scale: the orbit of one star around the other (relative orbit), stars drawn at true size."""
    E = np.linspace(0, 2 * np.pi, 721)
    x, y = a * (np.cos(E) - e), a * np.sqrt(1 - e**2) * np.sin(E)      # focus (star 1) at the origin
    rp, ra = a * (1 - e), a * (1 + e)
    fig = go.Figure(go.Scatter(x=x, y=y, mode="lines", name="dráha", hoverinfo="skip",
                               line=dict(width=1.5, color=MUTED)))

    def star(cx, r, color):
        fig.add_shape(type="circle", x0=cx - r, x1=cx + r, y0=-r, y1=r, fillcolor=color, line_width=0)

    star(0.0, radii[0], plotting.COLORS["Kepler"])
    star(rp, radii[1], plotting.COLORS["TESS"])
    star(-ra, radii[1], plotting.COLORS["TESS"])
    fig.add_shape(type="line", x0=0, x1=rp, y0=0, y1=0, line=dict(width=1, dash="dot", color=MUTED))
    fig.add_annotation(x=0, y=0, text="hviezda 1", showarrow=False, yshift=-22)
    fig.add_annotation(x=rp, y=0, text=f"<b>periastrum</b><br>{sk(rp, '.1f')} R☉ ≈ "
                                       f"{sk(rp / r_star_mean, '.1f')} polomeru hviezdy",
                       ax=20, ay=80, xanchor="left", align="left", bgcolor=LABEL_BG, font=dict(color=LABEL_INK),
                       arrowcolor=INK)
    fig.add_annotation(x=-ra, y=0, text=f"<b>apoastrum</b><br>{ra:.0f} R☉", ax=60, ay=-60, bgcolor=LABEL_BG,
                       font=dict(color=LABEL_INK), arrowcolor=INK)
    pad = 12
    fig.update_xaxes(title_text="x (R☉, polomery Slnka)", range=[-ra - pad, rp + 6 * pad], constrain="domain")
    fig.update_yaxes(title_text="y (R☉, polomery Slnka)", scaleanchor="x", scaleratio=1)
    fig.update_layout(showlegend=False)
    return _titles(fig, f"Dráha v mierke: e = {sk(e, '.2f')}, a = {a:.0f} R☉",
                   "Hviezda 2 obieha okolo hviezdy 1; kruhy majú skutočnú veľkosť hviezd.", height=620)
