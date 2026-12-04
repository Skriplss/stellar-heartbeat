"""How much does NASA's pipeline (PDC) change the flare? Compares raw SAP with PDCSAP point by point.

For every Kepler flare: ratio = SAP / PDCSAP at the same timestamps, a straight line through the ratio on
both sides (4.2-6.3 d from the peak) removes the drift, then the excess of the ratio in the core
(|phase| < 0.02, about ±20 h) and in the wings (0.02-0.08) is the part of the flare PDC took away.
PDCSAP from core.data.load_kepler() is divided by a constant per quarter; the line absorbs that.
Run from the repo root: python notebooks/B/pdc_vs_sap.py
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core import catalog, data, stats  # noqa: E402


def main():
    pdc = data.load_kepler()                                   # also sets t0
    raw = data.load_raw_sap()
    period, t0 = catalog.EPHEMERIS["period"], catalog.EPHEMERIS["t0"]
    sap = raw[(raw.mission == "Kepler") & np.isfinite(raw.flux) & (raw.quality == 0)]
    both = sap.merge(pdc[["time_bjd", "flux"]], on="time_bjd", suffixes=("_sap", "_pdc"))

    t = both.time_bjd.values
    phase = stats.fold(t, period, t0)
    flare = np.round((t - t0) / period)
    ratio = both.flux_sap.values / both.flux_pdc.values
    cores, wings = [], []
    for n in np.unique(flare):
        this = flare == n
        side = this & (np.abs(phase) > 0.1) & (np.abs(phase) < 0.15)
        one_quarter = len(np.unique(both.segment.values[this & (np.abs(phase) < 0.15)])) == 1
        if (side & (phase < 0)).sum() < 30 or (side & (phase > 0)).sum() < 30 or not one_quarter:
            continue                                           # no honest drift line: skip this flare
        x0 = t[side].mean()
        line = np.polyval(np.polyfit(t[side] - x0, ratio[side], 1), t - x0)
        excess = 1e6 * (ratio / line - 1)                      # ppm
        core = this & (np.abs(phase) < 0.02)
        wing = this & (np.abs(phase) > 0.02) & (np.abs(phase) < 0.08)
        if core.sum() > 10 and wing.sum() > 30:
            cores.append(np.median(excess[core]))
            wings.append(np.median(excess[wing]))

    cores, wings = np.array(cores), np.array(wings)
    print(f"{len(cores)} flares (both sides covered, one quarter)")
    for name, v in (("core  |phase| < 0.02", cores), ("wings 0.02-0.08", wings)):
        print(f"{name}: SAP above PDCSAP by median {np.median(v):.0f} ppm "
              f"(16-84%: {np.percentile(v, 16):.0f}..{np.percentile(v, 84):.0f}), "
              f"in {np.sum(v > 0)} of {len(v)} flares")


if __name__ == "__main__":
    main()
