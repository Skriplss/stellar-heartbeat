"""python -m modules.profile: run analyze() end to end and print the result."""
from core.contract import REQUIRED_KEYS, validate

from . import analyze

res = validate(analyze(), REQUIRED_KEYS["profile"])
for key, (value, unit) in res.numbers.items():
    print(f"{key:28s} {value:>14.6g} {unit}")
for c in res.checks:
    print(f"[{'OK ' if c.ok else 'BAD'}] {c.name}: {c.ours:.6g} vs {c.catalog:.6g} {c.unit} ({c.source})")
print(f"figures: {len(res.figures)}")
print(res.explain)
