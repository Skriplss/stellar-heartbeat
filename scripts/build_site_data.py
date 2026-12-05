"""Run the three analysis modules and write one JSON file for the static website: site/data/koi54.json.

Run from the repo root:  python -m scripts.build_site_data
(tides takes about 3 minutes). The file layout is described in site/data/SCHEMA.md.

What happens to a plotly figure:
- every trace with x and y becomes {"name", "kind", "x", "y", "y_err"}; hidden traces (visible=False,
  e.g. the other positions of a slider) are left out;
- a figure with several subplots becomes one entry per subplot: <module>-<k>a, <module>-<k>b, ...;
- if the layout fixes the x range, points outside it are dropped (the reader never saw them);
- at most MAX_POINTS points per trace: lines keep the min and max of each bucket, so narrow peaks
  survive; markers keep every k-th point;
- full-height vertical and full-width horizontal lines (fig.add_vline / add_hline) become "marks".
A pandas DataFrame becomes {"table": {"columns", "rows"}}.
"""
import base64
import datetime
import json
import math
import re
import string
import sys
import time
import traceback
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))            # so that "python scripts/build_site_data.py" also finds core/, modules/

from core.contract import REQUIRED_KEYS, validate  # noqa: E402

OUT = ROOT / "site" / "data" / "koi54.json"
MODULES = ["period", "profile", "tides"]
MAX_POINTS = 3000                       # per trace
SIG_DIGITS = 7                          # plot points: 1500.123 d in BKJD keeps ~1.5 min; Kepler cadence is 30 min
NUMBER_DIGITS = 12                      # numbers and checks: t0 = 2454978.xxxx BJD needs more than 7 digits
SOURCES = [{"label": "Welsh et al. 2011, ApJS 197, 4", "url": "https://arxiv.org/abs/1102.1730"}]


# --- plain JSON values -------------------------------------------------------

def clean(value, digits=SIG_DIGITS):
    """Numpy and pandas values -> plain Python; NaN and inf -> None; floats rounded to `digits` significant digits."""
    if value is None or isinstance(value, str):
        return value
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        if not math.isfinite(value):
            return None
        return float(f"{float(value):.{digits}g}")
    if isinstance(value, dict):
        return {str(k): clean(v, digits) for k, v in value.items()}
    if isinstance(value, (list, tuple, np.ndarray, pd.Series)):
        return [clean(v, digits) for v in value]
    return str(value)


def plain_text(text):
    """Plotly text may hold HTML (<br>, <b>); the website wants plain text."""
    if not text:
        return ""
    text = re.sub(r"<br\s*/?>", " ", str(text))
    return re.sub(r"<[^>]+>", "", text).strip()


# --- fewer points ------------------------------------------------------------

def thin_markers(n):
    """Indices of every k-th point, so that at most MAX_POINTS remain."""
    k = max(1, math.ceil(n / MAX_POINTS))
    return np.arange(0, n, k)


def thin_line(y):
    """Indices for a line (x already sorted): split it into MAX_POINTS / 2 buckets of equal length
    and keep the lowest and the highest point of each. A narrow peak is the highest point of its
    bucket, so it is never lost."""
    n = len(y)
    if n <= MAX_POINTS:
        return np.arange(n)
    keep = []
    for bucket in np.array_split(np.arange(n), MAX_POINTS // 2):
        keep.append(bucket[np.argmin(y[bucket])])
        keep.append(bucket[np.argmax(y[bucket])])
    return np.unique(keep)              # sorted, and a point that is both min and max appears once


# --- one plotly figure -------------------------------------------------------

def axis_layout(fig, ref):
    """'x' -> fig.layout.xaxis, 'x2' -> fig.layout.xaxis2 (same for y)."""
    return fig.layout[ref[0] + "axis" + ref[1:]]


def axis_title(fig, ref):
    """Title of this axis; with shared axes only one of them has a title, so fall back to any
    axis of the same letter, then to a make_subplots(x_title=..., y_title=...) annotation."""
    own = axis_layout(fig, ref).title.text
    if own:
        return plain_text(own)
    letter = ref[0]
    for name in fig.layout:
        if name.startswith(letter + "axis") and fig.layout[name].title.text:
            return plain_text(fig.layout[name].title.text)
    for a in fig.layout.annotations:     # make_subplots: y title is rotated, x title sits below the plot
        if a.xref == "paper" and a.yref == "paper":
            if letter == "y" and a.textangle == -90:
                return plain_text(a.text)
            if letter == "x" and a.textangle != -90 and a.y is not None and a.y <= 0:
                return plain_text(a.text)
    return ""


def subplot_title(fig, xref, yref):
    """make_subplots(subplot_titles=...) puts each title as an annotation centred above its subplot."""
    xd, yd = axis_layout(fig, xref).domain, axis_layout(fig, yref).domain
    if xd is None or yd is None:
        return ""
    for a in fig.layout.annotations:
        if (a.xref == "paper" and a.yref == "paper" and a.x is not None and a.y is not None
                and abs(a.x - (xd[0] + xd[1]) / 2) < 1e-6 and abs(a.y - yd[1]) < 1e-6):
            return plain_text(a.text)
    return ""


def as_floats(values):
    """Trace array -> float numpy array. Plotly stores numpy arrays loaded from JSON as typed arrays,
    {"dtype": "f4", "bdata": <base64>, "shape": ...} (modules that save float32 snapshots); decode those."""
    if isinstance(values, dict) and "bdata" in values:
        out = np.frombuffer(base64.b64decode(values["bdata"]), dtype=np.dtype(values["dtype"]))
        if "shape" in values:
            out = out.reshape([int(n) for n in str(values["shape"]).split(",")])
        return out.astype(float)
    return np.asarray(values, dtype=float)


def convert_trace(trace, x_range):
    x = as_floats(trace.x)
    y = as_floats(trace.y)
    err = None
    if getattr(trace, "error_y", None) is not None and trace.error_y.array is not None:
        err = as_floats(trace.error_y.array)
    mode = getattr(trace, "mode", None) or ""
    kind = "markers" if ("markers" in mode and "lines" not in mode) else "line"
    if getattr(trace, "fill", None) == "toself":
        kind = "band"                                 # a closed polygon: keep the point order, do not thin

    keep = np.isfinite(x) & np.isfinite(y)
    if x_range is not None:
        keep &= (x >= min(x_range)) & (x <= max(x_range))
    idx = np.flatnonzero(keep)
    if kind == "band":
        pass
    elif kind == "line":
        idx = idx[np.argsort(x[idx], kind="stable")]          # lines must have sorted x
        idx = idx[thin_line(y[idx])]
    else:
        idx = idx[thin_markers(len(idx))]
    return {"name": plain_text(trace.name), "kind": kind,
            "x": clean(x[idx]), "y": clean(y[idx]),
            "y_err": clean(err[idx]) if err is not None else None}


def marks_for(fig, xref, yref):
    """Lines from fig.add_vline / add_hline: they span the whole plot, so one end is in 'domain' or
    'paper' units. A label is the annotation sitting at the same data value on the same axis."""
    def spans(ref):
        return ref == "paper" or ref.endswith("domain")

    def label(axis, ref, value):
        for a in fig.layout.annotations:
            if getattr(a, axis + "ref") == ref and getattr(a, axis) is not None \
                    and math.isclose(float(getattr(a, axis)), value, rel_tol=1e-9, abs_tol=1e-12):
                return plain_text(a.text)
        return ""

    marks = []
    for s in fig.layout.shapes:
        if s.type != "line" or s.x0 is None or s.y0 is None:
            continue
        sx, sy = s.xref or "x", s.yref or "y"
        if s.x0 == s.x1 and sx == xref and spans(sy):
            marks.append({"axis": "x", "value": clean(s.x0), "label": label("x", sx, float(s.x0))})
        elif s.y0 == s.y1 and sy == yref and spans(sx):
            marks.append({"axis": "y", "value": clean(s.y0), "label": label("y", sy, float(s.y0))})
    return marks


def convert_figure(fig, fig_id):
    """One plotly figure -> a list of figure entries (one per subplot)."""
    traces = [t for t in fig.data if t.x is not None and t.y is not None and t.visible is not False]
    panels = []                                   # (xref, yref) in order of first appearance
    for t in traces:
        p = (t.xaxis or "x", t.yaxis or "y")
        if p not in panels:
            panels.append(p)

    title = plain_text(fig.layout.title.text)
    entries = []
    for k, (xref, yref) in enumerate(panels):
        x_axis, y_axis = axis_layout(fig, xref), axis_layout(fig, yref)
        x_range = x_axis.range if (x_axis.range is not None and x_axis.autorange is not True) else None
        sub = subplot_title(fig, xref, yref)
        entries.append({
            "id": fig_id + (string.ascii_lowercase[k] if len(panels) > 1 else ""),
            "title": f"{title}: {sub}" if sub else title,
            "x_title": axis_title(fig, xref),
            "y_title": axis_title(fig, yref),
            "x_log": x_axis.type == "log",
            "y_log": y_axis.type == "log",
            "traces": [convert_trace(t, x_range) for t in traces if (t.xaxis or "x", t.yaxis or "y") == (xref, yref)],
            "marks": marks_for(fig, xref, yref),
        })
    return entries


def convert_table(df, fig_id):
    return [{"id": fig_id, "title": "", "table": {
        "columns": [str(c) for c in df.columns],
        "rows": [clean(list(row)) for row in df.itertuples(index=False)],
    }}]


# --- one module --------------------------------------------------------------

def run_module(name):
    """Run modules.<name>.analyze() and convert its Result. Never raises."""
    out = {"status": "ok", "error": None, "explain": "", "numbers": {}, "checks": [], "figures": []}
    skipped = []
    try:
        import importlib
        result = importlib.import_module(f"modules.{name}").analyze()
    except Exception as exc:                      # a broken module must not stop the others
        traceback.print_exc()
        out.update(status="error", error=f"{type(exc).__name__}: {exc}")
        return out, skipped

    try:
        validate(result, REQUIRED_KEYS[name])
    except ValueError as exc:                    # export what we have, but say it is incomplete
        out.update(status="error", error=str(exc))

    out["explain"] = result.explain
    out["numbers"] = {k: {"value": clean(v[0], NUMBER_DIGITS), "unit": v[1]} for k, v in result.numbers.items()}
    for c in result.checks:
        out["checks"].append({"name": c.name, "ours": clean(c.ours, NUMBER_DIGITS), "catalog": clean(c.catalog, NUMBER_DIGITS),
                              "unit": c.unit, "tolerance": clean(c.tolerance, NUMBER_DIGITS),
                              "rel_diff": clean(c.rel_diff, NUMBER_DIGITS), "ok": bool(c.ok),
                              "source": c.source})
    for k, fig in enumerate(result.figures, start=1):
        fig_id = f"{name}-{k}"
        try:
            if isinstance(fig, pd.DataFrame):
                out["figures"] += convert_table(fig, fig_id)
            else:
                out["figures"] += convert_figure(fig, fig_id)
        except Exception as exc:                  # an odd figure is skipped, the rest is kept
            skipped.append(f"{fig_id}: {type(exc).__name__}: {exc}")
    return out, skipped


def main():
    ok = True
    report = []

    t = time.perf_counter()
    try:
        from notebooks.D.scene import build_scene
        scene = build_scene()
        report.append(f"scene     ok     {time.perf_counter() - t:6.1f} s")
    except Exception as exc:
        traceback.print_exc()
        scene, ok = None, False
        report.append(f"scene     ERROR  {time.perf_counter() - t:6.1f} s  {type(exc).__name__}: {exc}")

    modules = {}
    for name in MODULES:
        t = time.perf_counter()
        print(f"running {name} ...", flush=True)
        modules[name], skipped = run_module(name)
        m = modules[name]
        ok &= m["status"] == "ok"
        report.append(f"{name:9s} {m['status']:6s} {time.perf_counter() - t:6.1f} s  {len(m['figures'])} figure entries"
                      + (f"  error: {m['error']}" if m["error"] else ""))
        report += [f"          skipped {s}" for s in skipped]
    if modules.get("period", {}).get("status") == "ok":
        per = modules["period"]
        p, p_err = per["numbers"]["period"]["value"], per["numbers"]["period_err"]["value"]
        for f in per["figures"]:
            if f["id"] == "period-4":           # O - C: no prediction band; the period with all its digits
                f["traces"] = [t for t in f["traces"] if "prediction" not in (t["name"] or "")]
                f["title"] = f["title"].replace(f"{p:.5f} ± {p_err:.5f}", f"{p:.6f} ± {p_err:.6f}")

    site = {
        "generated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "sources": SOURCES,
        "scene": clean(scene),
        "modules": modules,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    # allow_nan=False: if a NaN slipped through clean(), fail here instead of writing invalid JSON
    OUT.write_text(json.dumps(site, ensure_ascii=False, allow_nan=False, separators=(",", ":")), encoding="utf-8")

    print("\n".join(report))
    print(f"wrote {OUT.relative_to(ROOT)}: {OUT.stat().st_size / 1e6:.2f} MB")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
