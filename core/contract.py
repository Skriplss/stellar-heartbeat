"""What every analysis module returns.

Each module exposes `analyze(lc=None, ephemeris=None) -> Result`.
The app builds its tabs and the summary slide from these objects only.
"""
import math
from dataclasses import dataclass, field

REQUIRED_KEYS = {
    "period": ["period", "period_err", "t0", "amplitude", "amplitude_scatter",
               "amplitude_kepler", "amplitude_tess"],
    "profile": ["e", "i", "omega", "fwhm", "rise_time", "decay_time", "asymmetry",
                "periastron_distance_rstar"],
    "tides": ["f1", "f2", "f1_harmonic", "f2_harmonic", "beat_period", "beat_amplitude",
              "n_modes", "n_harmonic"],
}


@dataclass
class Check:
    """Our number against the catalog.

    tolerance is RELATIVE: ok when |ours - catalog| / |catalog| <= tolerance.
    An absolute tolerance (e.g. e within 0.05) is passed as 0.05 / catalog.
    """
    name: str
    ours: float
    catalog: float
    unit: str
    source: str
    tolerance: float

    @property
    def rel_diff(self) -> float:
        return abs(self.ours - self.catalog) / abs(self.catalog)

    @property
    def ok(self) -> bool:
        d = self.rel_diff
        return not math.isnan(d) and d <= self.tolerance


@dataclass
class Result:
    """module: "period" | "profile" | "tides".
    figures: plotly figures (or pandas DataFrames for tables), shown in order.
    numbers: key -> (value, "unit"); required keys in REQUIRED_KEYS.
    checks: comparisons with the catalog.
    explain: 3-5 short sentences to read aloud.
    """
    module: str
    figures: list = field(default_factory=list)
    numbers: dict = field(default_factory=dict)
    checks: list = field(default_factory=list)
    explain: str = ""


def validate(result: Result, required_keys) -> Result:
    """Raise ValueError if a required key is missing or a value is not a (float, str) pair."""
    problems = [f"нет ключа {k!r}" for k in required_keys if k not in result.numbers]
    for k, v in result.numbers.items():
        ok = (isinstance(v, tuple) and len(v) == 2 and isinstance(v[1], str)
              and isinstance(v[0], (int, float)) and not isinstance(v[0], bool))
        if not ok:
            problems.append(f"{k!r}: ожидается (число, 'единица'), получено {v!r}")
    if problems:
        raise ValueError(f"{result.module}: " + "; ".join(problems))
    return result
