"""python -m modules.tides: run the full analysis end to end, print it, and save the snapshot
that analyze() returns in the app (modules/tides/snapshot.json). Run again after changing analysis.py."""
from core.contract import REQUIRED_KEYS, validate

from .analysis import SNAPSHOT, compute, save_snapshot

res = validate(compute(), REQUIRED_KEYS["tides"])
for key, (value, unit) in res.numbers.items():
    print(f"{key:28s} {value:>14.6g} {unit}")
for c in res.checks:
    print(f"[{'OK ' if c.ok else 'BAD'}] {c.name}: {c.ours:.6g} vs {c.catalog:.6g} {c.unit} ({c.source})")
print(f"figures: {len(res.figures)}")
print(res.explain)
save_snapshot(res)
print(f"snapshot saved: {SNAPSHOT} ({SNAPSHOT.stat().st_size / 1e3:.0f} kB)")
