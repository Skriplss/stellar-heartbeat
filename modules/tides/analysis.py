"""Module tides (owner C): tidally excited oscillations of KOI-54 at exact orbital harmonics.

The same steps as notebooks/C (see the notebooks for the long explanations and extra checks):
  1. remove the brightening with the smooth model core.orbit.heartbeat_model (never a phase template)
  2. amplitude spectrum of what is left (Lomb-Scargle), frequencies also as n = f / f_orb
  3. prewhitening: take the most noticeable peak, fit a sinusoid, subtract, repeat until S/N < 4;
     done twice, with outliers dropped by MAD in between
  4. all modes fitted together; final S/N; harmonic test |n - round(n)| < 1 / (T f_orb)
  5. beats of the two main modes (90th and 91st harmonics)
  6. one TESS sector against Kepler: are 90 and 91 resolved

Data: raw SAP flux (the plain sum of the pixels around the star), cleaned with the same filters as
modules period and profile (modules/profile/filters.py, F1-F4), then core.data.detrend(). Not PDCSAP:
NASA's correction takes ~1.3% off the 90th and 91st harmonics (SAP 289.0 / 224.7 ppm, PDCSAP
285.4 / 221.3 ppm) and ~1.5% off the brightening (notebooks/B/pdc_vs_sap.py), and core.data.load_kepler()
drops ~20% of the points as outliers. With SAP + F1-F4: 64 922 points instead of 52 256, point noise
57 ppm instead of 71, spectrum noise 1.6 times lower, so many more weak modes pass S/N 7.
Kepler gives the analysis (4 years -> fine frequency resolution); TESS only figure 4.
Amplitudes are fractions in the code, ppm or % only for display.

Snapshot: the full analysis needs the light curves (cache/, never committed) and ~7 min of CPU. So it is
run once with `python -m modules.tides`, which saves the Result to modules/tides/snapshot.json (numbers,
checks, explain, figures; no light curves). analyze() with no arguments returns that saved Result, so the
app shows the tab at once on any machine or server, without data and without the computation.
analyze(lc, ephemeris) with arguments always computes from scratch.
"""
import hashlib
import io
import json
from dataclasses import asdict
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from scipy.optimize import curve_fit

from core import catalog, data, orbit, plotting, stats
from core.contract import Check, Result
from modules.profile import filters

FMIN, FMAX = 0.1, 5.0    # 1/d, spectrum range; the 90th harmonic is at 2.15 1/d
SN_STOP = 4.0            # prewhitening stops below this S/N (Breger et al. 1993)
SN_STRONG = 7.0          # the catalog counts modes with S/N > 7 (Welsh et al. 2011, abstract)
T_WELSH = 321.7          # d, data span of Welsh et al. 2011 (Q0-Q4, section 2.1); we have ~1470 d
NOISE_HALF = 1.0         # 1/d: noise = mean spectrum amplitude within +-1 1/d
N_MIN = 30               # below n = 30: brightening leftovers and slow instrumental drift
OUTLIER_CUT = 5.0        # points further than 5 MAD sigma from the model are dropped
MAX_MODES = 150          # safety limit on the loop. With SAP (lower noise) it IS reached: the loop
                         # stops at peaks of S/N ~5, not at 4. The loop takes the most noticeable peak first, so every
                         # mode above S/N ~5 is found: the S/N >= 7 and >= 15 counts do not depend on it.
I_FIXED = catalog.INCL   # deg; the brightening fit here is only for subtraction, B does the full one
OMEGA_FIXED = 0.0        # deg; enters via 3 sin^2(5.5 deg) ~ 0.03, i.e. < 3% of the peak


# ---------------------------------------------------------------- 0. data
def load_sap():
    """Raw SAP of Kepler and TESS, cleaned step by step with the filters of module profile:
    F1 no empty points, F2 no points with a bad NASA quality flag, F3 each quarter / sector divided by
    its quiet level, F4 no single-point outliers (never inside a brightening). Same as module period."""
    raw = data.load_raw_sap()
    period, t0 = catalog.EPHEMERIS["period"], catalog.EPHEMERIS["t0"]   # read after loading: t0 is set
    lc, _ = filters.drop_empty(raw)
    lc, _ = filters.drop_bad_quality(lc)
    lc = filters.normalise_segments(lc, period, t0)
    lc, _ = filters.drop_outliers(lc, period, t0)
    return lc


# ---------------------------------------------------------------- 1. brightening
def fit_brightening(time, flux, period, t0):
    """heartbeat_model with P, i, omega fixed; e, tp (periastron time), S (size), C (level) free."""
    def model(t, e, tp, S, C):
        return orbit.heartbeat_model(t, period, tp, e, I_FIXED, OMEGA_FIXED, S, C)

    e0 = catalog.ECC
    p0 = [e0, t0, catalog.HEARTBEAT_AMP * (1 - e0) ** 3, 1.0]   # peak S / (1 - e)^3 ~ 0.7%
    bounds = ([0.5, t0 - 1.0, 0.0, 0.9], [0.95, t0 + 1.0, 1.0, 1.1])
    (e, tp, S, C), _ = curve_fit(model, time, flux, p0=p0, bounds=bounds,
                                 x_scale=[0.01, 0.01, 1e-6, 1e-4])
    return e, tp, flux - model(time, e, tp, S, C)


def remove_brightening_same_orbit(time, flux, period, tp, e):
    """For TESS: same orbit (shape from the Kepler fit), only the size S and level C refitted.
    The model S * shape + C is linear in S and C: one least-squares solve."""
    shape = orbit.heartbeat_model(time, period, tp, e, I_FIXED, OMEGA_FIXED, 1.0, 0.0)
    A = np.column_stack([shape, np.ones_like(time)])
    (S, C), *_ = np.linalg.lstsq(A, flux, rcond=None)
    return flux - (S * shape + C)


# ---------------------------------------------------------------- 2. spectrum and noise
def amplitude_spectrum(time, y, fmin=FMIN, fmax=FMAX):
    """Lomb-Scargle power P = share of the variance; a sinusoid of amplitude A has variance A^2 / 2,
    so A = sqrt(2 P var(y))."""
    freq, power, _ = stats.lomb_scargle(time, y, fmin, fmax)
    return freq, np.sqrt(2 * power * np.var(y))


def noise_curve(freq, amp, half=NOISE_HALF):
    """Mean amplitude within +-half (1/d) of every frequency (running mean; shorter at the ends).
    Sum over a window = difference of two cumulative sums."""
    w = int(round(half / (freq[1] - freq[0])))
    csum = np.concatenate([[0.0], np.cumsum(amp)])
    i = np.arange(amp.size)
    lo, hi = np.clip(i - w, 0, amp.size), np.clip(i + w + 1, 0, amp.size)
    return (csum[hi] - csum[lo]) / (hi - lo)


# ---------------------------------------------------------------- 3. prewhitening
def sinusoids(time, t_mid, c, f, a, b):
    """c + sum_k a_k sin x_k + b_k cos x_k,  x_k = 2 pi f_k (t - t_mid). Time from the middle of the
    data, so that a small change of f does not swing the phase at the far end."""
    x = 2 * np.pi * np.outer(time - t_mid, f)
    return c + np.sin(x) @ a + np.cos(x) @ b


def fit_one(time, y, f_start, t_mid):
    """One sinusoid: a, b, c from a straight linear fit, then f, a, b, c refined together."""
    x = 2 * np.pi * f_start * (time - t_mid)
    (a, b, c), *_ = np.linalg.lstsq(np.column_stack([np.sin(x), np.cos(x), np.ones_like(x)]), y, rcond=None)
    (f, a, b, c), _ = curve_fit(lambda t, f, a, b, c: sinusoids(t, t_mid, c, [f], [a], [b]),
                                time, y, p0=[f_start, a, b, c])
    return f, a, b, c


def prewhiten(time, y, t_mid):
    """Find the most noticeable peak (amplitude / local noise), fit it, subtract it, repeat while
    S/N >= SN_STOP. Returns the frequencies found (in order) and what is left of y."""
    freq, amp = amplitude_spectrum(time, y)
    found = []
    for _ in range(MAX_MODES):
        i_peak = np.argmax(amp / noise_curve(freq, amp))
        f, a, b, c = fit_one(time, y, freq[i_peak], t_mid)
        y_new = y - sinusoids(time, t_mid, c, [f], [a], [b])
        freq, amp_new = amplitude_spectrum(time, y_new)
        noise = noise_curve(freq, amp_new)[np.argmin(np.abs(freq - f))]
        if np.hypot(a, b) / noise < SN_STOP:
            break
        found.append(f)
        y, amp = y_new, amp_new
    return np.array(found), y


# ---------------------------------------------------------------- 4. all modes together
def fit_all(time, y, freqs, t_mid):
    """All sinusoids at once (better frequencies, and an error for each). Exact derivatives
    (jacobian) make it fast: d/da = sin x, d/db = cos x, d/df = 2 pi (t - t_mid)(a cos x - b sin x)."""
    K = len(freqs)
    dt = time - t_mid

    def model(t, *p):
        return sinusoids(t, t_mid, p[0], np.array(p[1::3]), np.array(p[2::3]), np.array(p[3::3]))

    def jacobian(t, *p):
        f, a, b = np.array(p[1::3]), np.array(p[2::3]), np.array(p[3::3])
        x = 2 * np.pi * np.outer(dt, f)
        s, c = np.sin(x), np.cos(x)
        J = np.empty((t.size, 1 + 3 * K))
        J[:, 0] = 1.0
        J[:, 1::3] = 2 * np.pi * dt[:, None] * (a * c - b * s)
        J[:, 2::3] = s
        J[:, 3::3] = c
        return J

    # start: a, b from one linear fit at the prewhitening frequencies
    x = 2 * np.pi * np.outer(dt, freqs)
    coef, *_ = np.linalg.lstsq(np.column_stack([np.ones_like(time), np.sin(x), np.cos(x)]), y, rcond=None)
    p0 = np.empty(1 + 3 * K)
    p0[0], p0[1::3], p0[2::3], p0[3::3] = coef[0], freqs, coef[1:K + 1], coef[K + 1:]
    popt, pcov = curve_fit(model, time, y, p0=p0, jac=jacobian)
    perr = np.sqrt(np.diag(pcov))
    modes = pd.DataFrame({"f": popt[1::3], "f_err": perr[1::3], "a": popt[2::3], "b": popt[3::3]})
    modes["amp"] = np.hypot(modes.a, modes.b)
    return modes, y - model(time, *popt)


def find_modes(time, y, period):
    """Steps 3-4. Returns the mode table, the data used (outliers dropped), what is left, t_mid."""
    t_mid = time.mean()
    # pass 1, then drop outliers against brightening model + modes (a few periastron passages are off
    # by 1000-2000 ppm: light of the saturated star leaking out of the aperture), then pass 2
    _, left = prewhiten(time, y, t_mid)
    keep = np.abs(left) < OUTLIER_CUT * stats.mad_sigma(left)
    time, y = time[keep], y[keep]
    freqs, _ = prewhiten(time, y, t_mid)

    # a peak closer than 1.5 / T to an earlier, stronger one is its leftover, not a new mode
    T = time.max() - time.min()
    keep_f = [k for k in range(len(freqs)) if not np.any(np.abs(freqs[:k] - freqs[k]) < 1.5 / T)]
    modes, left = fit_all(time, y, freqs[keep_f], t_mid)
    # against this better model a few more points stand out: same rule, then fit again
    keep = np.abs(left) < OUTLIER_CUT * stats.mad_sigma(left)
    time, y = time[keep], y[keep]
    modes, left = fit_all(time, y, modes.f.values, t_mid)

    # final S/N: against the spectrum of what is left after removing ALL modes
    freq_l, amp_l = amplitude_spectrum(time, left)
    modes["noise"] = np.interp(modes.f, freq_l, noise_curve(freq_l, amp_l))
    modes["sn"] = modes.amp / modes.noise
    modes = modes[modes.sn >= SN_STOP]

    f_orb = 1 / period
    modes["n"] = modes.f / f_orb
    modes["n_off"] = modes.n - modes.n.round()
    modes["harmonic"] = np.abs(modes.n_off) < 1 / (T * f_orb)    # closer to an integer than resolvable
    modes = modes.sort_values("amp", ascending=False).reset_index(drop=True)
    return modes, time, y, t_mid


# ---------------------------------------------------------------- figures
def _add_line(fig, x, y, name, color, width=2):
    """A line on top of a core.plotting figure.
    TODO(Dmytro): core.plotting has no helper for this yet (requested); swap when it exists."""
    fig.add_trace(go.Scatter(x=x, y=y, mode="lines", name=name, line=dict(width=width, color=color)))


def _no_webgl(fig):
    """core.plotting draws points with Scattergl (WebGL): in a browser without graphics acceleration the
    plot is empty. Same traces as plain Scatter (as module period does). TODO(Dmytro): in core.plotting."""
    traces = []
    for tr in fig.data:
        d = tr.to_plotly_json()
        if d.pop("type") == "scattergl":
            tr = go.Scatter(**d)
        traces.append(tr)
    fig.data = []
    fig.add_traces(traces)


def figure_spectrum(time, y, f_orb):
    # only the part that is shown (harmonics 25-100): a third of the points, a lighter page
    freq, amp = amplitude_spectrum(time, y, (N_MIN - 5) * f_orb, 100 * f_orb)
    fig = plotting.periodogram(freq, amp * 1e6, harmonics=[90, 91], f_orb=f_orb, in_harmonics=True,
                               title="Oscillations after removing the brightening (Kepler)")
    fig.update_yaxes(title="Amplitude (ppm)")
    fig.update_xaxes(range=[N_MIN - 5, 100])
    return fig


def mode_table(modes):
    clean = modes[modes.n >= N_MIN]
    return pd.DataFrame({
        "f (1/d)": clean.f.round(5),
        "n = f / f_orb": clean.n.round(3),
        "n − nearest integer": clean.n_off.round(3),
        "period (h)": (24 / clean.f).round(2),
        "amplitude (ppm)": (clean.amp * 1e6).round(1),
        "S/N": clean.sn.round(1),
        "exact harmonic": np.where(clean.harmonic, "yes", "no"),
    }).reset_index(drop=True).rename(index=lambda k: k + 1)


def figure_beats(time, y_two, m1, m2, t_mid, period, tp, loud_times):
    """Three orbits: data with all other modes removed, the two-mode model, its envelope."""
    k0 = np.ceil((time.min() - tp) / period)
    starts = tp + (k0 + np.arange(max(int((time.max() - time.min()) / period) - 3, 1))) * period
    counts = [np.sum((time >= s) & (time < s + 3 * period)) for s in starts]
    t_a = starts[int(np.argmax(counts))] - 0.25 * period      # a quarter orbit before a periastron
    t_b = t_a + 3 * period
    sel = (time >= t_a) & (time < t_b)

    grid = np.linspace(t_a, t_b, 8000)            # ~30 points per 11-h oscillation: smooth enough
    two = sinusoids(grid, t_mid, 0.0, [m1.f, m2.f], [m1.a, m2.a], [m1.b, m2.b])
    # the envelope changes slowly (once per ~42 d): 600 points are plenty
    grid_env = np.linspace(t_a, t_b, 600)
    dphi = 2 * np.pi * (m2.f - m1.f) * (grid_env - t_mid) + np.arctan2(m2.b, m2.a) - np.arctan2(m1.b, m1.a)
    env = np.sqrt(m1.amp ** 2 + m2.amp ** 2 + 2 * m1.amp * m2.amp * np.cos(dphi))

    fig = plotting.lightcurve(pd.DataFrame({"time_bjd": time[sel], "flux": y_two[sel] * 1e6,
                                            "mission": "Kepler"}),
                              title="Beats of the 90th and 91st harmonics repeat once per orbit")
    _no_webgl(fig)
    x = grid - plotting.BKJD0
    _add_line(fig, x, two * 1e6, "90th + 91st harmonic", plotting.COLORS["model"], width=1)
    x_env = grid_env - plotting.BKJD0
    _add_line(fig, x_env, env * 1e6, "envelope (beats)", plotting.COLORS["flare"])
    _add_line(fig, x_env, -env * 1e6, "envelope (beats)", plotting.COLORS["flare"])
    fig.data[-1].showlegend = False
    for k in range(int(np.ceil((t_a - tp) / period)), int((t_b - tp) / period) + 1):
        fig.add_vline(x=tp + k * period - plotting.BKJD0, line=dict(dash="dot", width=1.5, color="#888888"),
                      annotation_text="periastron (brightening)", annotation_position="top left")
    for tl in loud_times[(loud_times >= t_a) & (loud_times < t_b)]:
        fig.add_annotation(x=tl - plotting.BKJD0, y=(m1.amp + m2.amp) * 1e6, text="loudest", ay=-25)
    fig.update_yaxes(title="Flux minus brightening and other modes (ppm)")
    fig.update_xaxes(range=[t_a - plotting.BKJD0, t_b - plotting.BKJD0])
    return fig


def figure_tess(kepler_t, kepler_y, tess_t, tess_y, sector, f_orb):
    """Kepler and one TESS sector around harmonics 90/91, on one axis."""
    fmin, fmax = 86 * f_orb, 95 * f_orb
    fk, ak = amplitude_spectrum(kepler_t, kepler_y, fmin, fmax)
    ft, at = amplitude_spectrum(tess_t, tess_y, fmin, fmax)
    T = tess_t.max() - tess_t.min()
    fig = plotting.periodogram(fk, ak * 1e6, harmonics=[90, 91], f_orb=f_orb, in_harmonics=True,
                               title=f"Kepler (4 years) resolves 90 and 91; one TESS sector ({T:.0f} d) does not")
    fig.data[0].name = "Kepler, 4 years"
    _add_line(fig, ft / f_orb, at * 1e6, f"TESS sector {sector}, {T:.0f} d", plotting.COLORS["TESS"])
    fig.update_layout(showlegend=True)
    fig.update_yaxes(title="Amplitude (ppm)")
    return fig


# ---------------------------------------------------------------- the module
def ordinal(x):
    """90 -> '90th', 91 -> '91st' (for the explain text)."""
    n = int(round(x))
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


# ---------------------------------------------------------------- snapshot of the result
SNAPSHOT = Path(__file__).with_name("snapshot.json")


def code_version():
    """Short fingerprint of this file: the snapshot remembers which code made it (a test compares)."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12]


def _light(fig):
    """A copy of the figure with its long number arrays as float32: half the size, the same picture
    (7 significant digits: n = 90.0001 and times to ~10 s stay exact on screen)."""
    fig = go.Figure(fig)
    for tr in fig.data:
        for axis in ("x", "y"):
            values = getattr(tr, axis, None)
            if values is not None and len(values) > 100:
                setattr(tr, axis, np.asarray(values, dtype=np.float32))
    return fig


def save_snapshot(res, path=SNAPSHOT):
    """Result -> JSON: numbers and checks as they are, figures as plotly JSON, tables as pandas JSON."""
    figures = [{"table": f.to_json(orient="split")} if isinstance(f, pd.DataFrame)
               else {"plotly": _light(f).to_json()} for f in res.figures]
    out = {"made": date.today().isoformat(), "code": code_version(),
           "numbers": {k: [v, u] for k, (v, u) in res.numbers.items()},
           "checks": [asdict(c) for c in res.checks], "explain": res.explain, "figures": figures}
    Path(path).write_text(json.dumps(out, ensure_ascii=False))


def load_snapshot(path=SNAPSHOT):
    """JSON -> Result, the same object analyze() computes."""
    d = json.loads(Path(path).read_text())
    figures = [pd.read_json(io.StringIO(f["table"]), orient="split") if "table" in f else pio.from_json(f["plotly"])
               for f in d["figures"]]
    return Result(module="tides", figures=figures, numbers={k: (v, u) for k, (v, u) in d["numbers"].items()},
                  checks=[Check(**c) for c in d["checks"]], explain=d["explain"])


def analyze(lc=None, ephemeris=None) -> Result:
    """No arguments -> the saved snapshot (no data, no computation); see the module docstring.
    With lc or ephemeris -> the full analysis, compute()."""
    if lc is None and ephemeris is None and SNAPSHOT.exists():
        return load_snapshot()
    return compute(lc, ephemeris)


def compute(lc=None, ephemeris=None) -> Result:
    """The full analysis. lc=None -> load_sap() (raw SAP, our filters); ephemeris=None -> catalog.EPHEMERIS."""
    if lc is None:
        lc = load_sap()
    if ephemeris is None:
        ephemeris = catalog.EPHEMERIS
    period, t0 = ephemeris["period"], ephemeris["t0"]
    f_orb = 1 / period

    # 1. Kepler without the brightening (NOT lc.flatten(): its 2-day window would eat the brightening)
    has_kepler = bool((lc.mission == "Kepler").any())
    kepler = lc[lc.mission == "Kepler"] if has_kepler else lc
    kepler = data.detrend(kepler, period, t0)
    time, flux = kepler.time_bjd.values, kepler.flux.values
    e_fit, tp, resid = fit_brightening(time, flux, period, t0)

    # 2-4. modes
    modes, time, resid, t_mid = find_modes(time, resid, period)
    T = time.max() - time.min()
    clean = modes[modes.n >= N_MIN]
    strong = clean[clean.sn >= SN_STRONG]
    # To compare with the catalog: noise in the spectrum falls as 1 / sqrt(data span), so a mode Welsh et
    # al. saw at S/N = 7 in 322 d has S/N = 7 * sqrt(T / 322 d) ~ 15 in our ~1470 d.
    sn_welsh = SN_STRONG * np.sqrt(T / T_WELSH)
    as_welsh = clean[clean.sn >= sn_welsh]

    # 5. beats of the two strongest modes. Only among n >= N_MIN: below that a leftover of the
    # brightening or a slow drift can be stronger than the real pulsations.
    if len(clean) < 2:
        raise RuntimeError(f"fewer than two oscillations found above n = {N_MIN}")
    i1, i2 = clean.index[:2]                        # modes is sorted by amplitude
    m1, m2 = sorted([modes.loc[i1], modes.loc[i2]], key=lambda m: m.f)      # f1 < f2
    # expected: two exact neighbouring harmonics (90 and 91); say so in explain if not
    pair_ok = bool(m1.harmonic and m2.harmonic and round(m2.n) - round(m1.n) == 1)
    df_beat = m2.f - m1.f
    beat_period = 1 / df_beat
    beat_amplitude = 2 * (m1.amp + m2.amp)          # crest to trough when the two are in step
    others = modes.drop(index=[i1, i2])
    y_two = resid - sinusoids(time, t_mid, 0.0, others.f.values, others.a.values, others.b.values)
    # loudest when the two phases agree: dphi = 0 (mod 2 pi)
    t_loud = t_mid - (np.arctan2(m2.b, m2.a) - np.arctan2(m1.b, m1.a)) / (2 * np.pi * df_beat)
    loud_times = t_loud + np.arange(-100, 101) / df_beat
    loud_times = loud_times[(loud_times > time.min()) & (loud_times < time.max())]
    loud_phase = float(np.mean(stats.fold(loud_times, period, tp)))

    figures = [figure_spectrum(time, resid, f_orb), mode_table(modes),
               figure_beats(time, y_two, m1, m2, t_mid, period, tp, loud_times)]

    # 6. one TESS sector (the one with the most points)
    tess = lc[lc.mission == "TESS"]
    tess_note = ""
    if len(tess):
        tess = data.detrend(tess, period, t0)
        sector = int(tess.segment.value_counts().idxmax())
        one = tess[tess.segment == sector]
        tess_y = remove_brightening_same_orbit(one.time_bjd.values, one.flux.values, period, tp, e_fit)
        figures.append(figure_tess(time, resid, one.time_bjd.values, tess_y, sector, f_orb))
        tess_note = (f" One TESS sector lasts only {one.time_bjd.max() - one.time_bjd.min():.0f} days, "
                     f"shorter than one orbit, so there the two merge into a single peak: "
                     f"the discovery needed Kepler's years of observing.")

    numbers = {
        "f1": (float(m1.f), "1/d"),
        "f2": (float(m2.f), "1/d"),
        "f1_harmonic": (float(m1.n), "× f_orb"),
        "f2_harmonic": (float(m2.n), "× f_orb"),
        "beat_period": (float(beat_period), "d"),
        "beat_amplitude": (float(beat_amplitude), "fraction"),
        "n_modes": (int(len(strong)), f"modes with S/N ≥ {SN_STRONG:g}, n ≥ {N_MIN}"),
        "n_harmonic": (int(strong.harmonic.sum()), "of them exact harmonics"),
    }

    src = catalog.SOURCE
    checks = [
        Check("f1, the 90th harmonic", float(m1.f), catalog.F1, "1/d", src, 0.001 / catalog.F1),
        Check("f2, the 91st harmonic", float(m2.f), catalog.F2, "1/d", src, 0.001 / catalog.F2),
        Check("beat amplitude", float(beat_amplitude), catalog.BEAT_AMP, "fraction", src, 0.3),
        Check(f"modes Welsh et al. could see: S/N > {SN_STRONG:g} in {T_WELSH:.0f} d = S/N > {sn_welsh:.0f} "
              f"in our {T:.0f} d", float(len(as_welsh)), 30.0, "", src, 10 / 30),
        Check("beat period = orbital period", float(beat_period), float(period), "d",
              "orbital period of the ephemeris", 0.01),
    ]

    # 5 sentences (CLAUDE.md: 3-5, read aloud, every number with its unit). Warnings only if something is off.
    explain = (
        f"Between brightenings the tide of each close pass sets the two stars ringing like struck bells: "
        f"we found {len(strong)} oscillations (signal at least {SN_STRONG:g} times the noise), and "
        f"{int(strong.harmonic.sum())} of them make exactly a whole number of swings per orbit. "
        f"Counted the way the catalog did with its {T_WELSH:.0f} days of data, that is {len(as_welsh)} "
        f"(catalog about 30); the rest were too weak to see then. "
        f"The two strongest, with periods of {24 / m1.f:.1f} and {24 / m2.f:.1f} hours, are exactly the "
        f"{ordinal(m1.n)} and {ordinal(m2.n)} multiples of the orbital frequency: {m1.f:.5f} and {m2.f:.5f} "
        f"cycles per day (catalog {catalog.F1} and {catalog.F2}), {m1.amp * 1e6:.0f} and "
        f"{m2.amp * 1e6:.0f} ppm (parts per million of the brightness). "
        f"Together they beat (drift in and out of step) every {beat_period:.2f} days, the orbital period "
        f"within {abs(beat_period / period - 1):.1%}, with a full swing of {beat_amplitude:.2%} "
        f"(catalog about {catalog.BEAT_AMP:.1%}), loudest {abs(loud_phase) * period:.1f} days "
        f"{'before' if loud_phase < 0 else 'after'} closest approach."
        + tess_note
    )
    if not pair_ok:
        explain += (f" Warning: the two strongest oscillations are not two neighbouring exact harmonics "
                    f"(n = {m1.n:.3f} and {m2.n:.3f}); check the period and the data.")
    if not has_kepler:
        explain += (" Warning: no Kepler data, only TESS: its sectors are too short to separate "
                    "the 90th and 91st harmonics.")
    return Result(module="tides", figures=figures, numbers=numbers, checks=checks, explain=explain)
