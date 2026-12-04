"""Download every KOI-54 light curve into cache/ once and print what we have.

Run from the repo root:  python -m scripts.prefetch
"""
from core import catalog, data


def describe(df, label):
    if df.empty:
        print(f"{label}: нет данных")
        return
    print(f"{label}: {len(df)} точек, BJD {df.time_bjd.min():.3f} … {df.time_bjd.max():.3f} "
          f"({df.time_bjd.max() - df.time_bjd.min():.1f} сут)")
    for seg, part in df.groupby("segment"):
        print(f"   {'Q' if label == 'Kepler' else 'S'}{seg:<3d} {len(part):6d} точек, "
              f"шаг {part.cadence_min.iloc[0]} мин, "
              f"BJD {part.time_bjd.min():.2f} … {part.time_bjd.max():.2f}")


if __name__ == "__main__":
    kepler = data.load_kepler()
    describe(kepler, "Kepler")
    tess = data.load_tess()
    describe(tess, "TESS")
    t0 = catalog.EPHEMERIS["t0"]
    print(f"\nt0 = BJD {t0:.4f}  (BKJD {t0 - 2454833:.4f}), период {catalog.PERIOD} сут "
          f"-> cache/ephemeris.json")
