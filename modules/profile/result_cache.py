"""Disk cache of the profile Result: a restarted app shows the tab at once instead of refitting for ~15 s.

The saved Result is used only if nothing it depends on has changed: the code of this module and of core/,
the raw data file and the ephemeris. Their SHA-256 is the key; any change gives a new key and a fresh
computation, so a stale tab cannot appear. The file lives in cache/ (never committed).
"""
import hashlib
import json
import os
import pickle
from pathlib import Path

from core import data

FILE = data.CACHE / "profile_result.pkl"
ROOT = Path(__file__).resolve().parents[2]


def fingerprint(ephemeris):
    """SHA-256 of everything the Result depends on. Tests are left out: they do not change the Result."""
    files = [f for f in [*ROOT.glob("modules/profile/*.py"), *ROOT.glob("core/*.py")]
             if not f.name.startswith("test_")]
    h = hashlib.sha256()
    for f in sorted(files) + [data.CACHE / "raw_sap.parquet"]:
        h.update(f.name.encode())
        h.update(f.read_bytes())
    h.update(json.dumps(ephemeris, sort_keys=True).encode())
    return h.hexdigest()


def load_or_compute(key, compute, path=FILE):
    """The saved result if it was made with this key; otherwise compute() it and save it for next time."""
    try:
        with open(path, "rb") as f:
            saved_key, result = pickle.load(f)   # our own file in cache/, written below
        if saved_key == key:
            return result
    except Exception:  # noqa: BLE001 — missing, half-written or from an old version: just compute again
        pass
    result = compute()
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")   # write aside, then rename: two server processes
    with open(tmp, "wb") as f:                              # never read a half-written file
        pickle.dump((key, result), f)
    os.replace(tmp, path)
    return result
