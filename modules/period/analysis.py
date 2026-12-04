"""Module period — owner A. Stub from the skeleton: replace with the real analysis (see CLAUDE.md)."""
import math

from core.contract import REQUIRED_KEYS, Result


def analyze(lc=None, ephemeris=None) -> Result:
    """lc=None -> core.data.load_all(); ephemeris=None -> core.catalog.EPHEMERIS."""
    return Result(
        module="period",
        figures=[],
        numbers={k: (math.nan, "") for k in REQUIRED_KEYS["period"]},
        checks=[],
        explain="Not implemented yet.",
    )
