"""Small, explainable statistics used by all modules."""
import numpy as np
from astropy.timeseries import LombScargle


def mad_sigma(x):
    """Robust noise estimate.

    sigma ~= 1.4826 * median(|x_i - median(x)|)
    x_i — the data points; 1.4826 makes it equal to the standard deviation for Gaussian noise.
    Unlike np.std it is barely moved by flares or outliers. NaNs are ignored.
    """
    x = np.asarray(x, float)
    return 1.4826 * np.nanmedian(np.abs(x - np.nanmedian(x)))


def zscore(x):
    """How many sigmas each point lies above the typical level.

    z_i = (x_i - median(x)) / sigma,  sigma = mad_sigma(x)
    """
    x = np.asarray(x, float)
    return (x - np.nanmedian(x)) / mad_sigma(x)


def find_runs(z, k=3, n=3):
    """Runs of at least n consecutive points with z > k.

    Returns a list of (start, end) index pairs, end inclusive.
    A single point above 3 sigma happens by chance (0.135% of Gaussian points);
    n in a row almost never does, so a run is a real event.
    """
    above = np.asarray(z) > k
    runs, start = [], None
    for i, a in enumerate(above):
        if a and start is None:
            start = i
        elif not a and start is not None:
            if i - start >= n:
                runs.append((start, i - 1))
            start = None
    if start is not None and len(above) - start >= n:
        runs.append((start, len(above) - 1))
    return runs


def fold(time, period, t0):
    """Orbital phase in [-0.5, 0.5); the flare (time t0) sits at phase 0.

    phase = ((t - t0) / P + 0.5) mod 1 - 0.5
    t — time (BJD, d), P — period (d), t0 — time of a flare maximum (BJD).
    """
    return np.mod((np.asarray(time, float) - t0) / period + 0.5, 1.0) - 0.5


def bin_phase(phase, flux, nbins):
    """Median flux in nbins equal phase bins over [-0.5, 0.5).

    Returns centers, median, err, count. err is the MAD error of the median:
    err = mad_sigma(bin) / sqrt(N_bin). Empty bins give NaN.
    """
    phase, flux = np.asarray(phase, float), np.asarray(flux, float)
    edges = np.linspace(-0.5, 0.5, nbins + 1)
    idx = np.clip(np.digitize(phase, edges) - 1, 0, nbins - 1)
    med = np.full(nbins, np.nan)
    err = np.full(nbins, np.nan)
    count = np.bincount(idx, minlength=nbins)
    for b in np.nonzero(count)[0]:
        v = flux[idx == b]
        med[b] = np.median(v)
        err[b] = mad_sigma(v) / np.sqrt(len(v)) if len(v) > 1 else np.nan
    return 0.5 * (edges[:-1] + edges[1:]), med, err, count


def lomb_scargle(time, flux, fmin, fmax, oversample=10, fap=0.01):
    """Lomb–Scargle periodogram (astropy).

    At every trial frequency f it fits y(t) = A sin(2 pi f t) + B cos(2 pi f t) + C;
    power (0..1) = share of the variance that sinusoid explains.
    Grid step df = 1 / (T * oversample), T = time span: 1/T is the frequency resolution.
    Returns freq (1/d), power, level — the power a pure-noise peak exceeds with probability `fap`.
    """
    t, y = np.asarray(time, float), np.asarray(flux, float)
    good = np.isfinite(t) & np.isfinite(y)
    t, y = t[good], y[good]
    T = t.max() - t.min()
    freq = np.arange(fmin, fmax, 1.0 / (T * oversample))
    ls = LombScargle(t, y)
    power = ls.power(freq, method="fast")
    level = float(ls.false_alarm_level(fap, minimum_frequency=fmin, maximum_frequency=fmax))
    return freq, power, level
