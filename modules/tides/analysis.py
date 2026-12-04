"""Module tides — owner C. Stub from the skeleton: replace with the real analysis (see CLAUDE.md)."""
import math

from core.contract import REQUIRED_KEYS, Result


def analyze(lc=None, ephemeris=None) -> Result:
    """lc=None -> core.data.load_all(); ephemeris=None -> core.catalog.EPHEMERIS."""
    return Result(
        module="tides",
        figures=[],
        numbers={k: (math.nan, "") for k in REQUIRED_KEYS["tides"]},
        checks=[],
        explain="Not implemented yet.",
    )
