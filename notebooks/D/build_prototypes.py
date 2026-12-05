"""Build the two prototypes from one scene: three.js (koi54_threejs.html) and Plotly (koi54_plotly.html).

Run from the repo root:  python -m notebooks.D.build_prototypes
"""
import json
from pathlib import Path

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from core import plotting  # noqa: F401  (registers the project plot template)
from notebooks.D.scene import build_scene

HERE = Path(__file__).parent


def sphere(cx, cy, R, color, name):
    u, v = np.meshgrid(np.linspace(0, 2 * np.pi, 40), np.linspace(0, np.pi, 20))
    return go.Surface(x=cx + R * np.cos(u) * np.sin(v), y=cy + R * np.sin(u) * np.sin(v), z=R * np.cos(v),
                      colorscale=[[0, color], [1, color]], showscale=False, name=name, hoverinfo="name",
                      lighting=dict(ambient=0.9, diffuse=0.2))


def plotly_figure(s, k):
    fig = make_subplots(rows=1, cols=2, column_widths=[0.6, 0.4], specs=[[{"type": "scene"}, {"type": "xy"}]],
                        subplot_titles=("KOI-54 to scale (R☉)", "Kepler light curve, folded"))
    for j, b in enumerate(s["bodies"]):
        xy = np.array(s["frames"]["xy"][j])
        fig.add_trace(go.Scatter3d(x=xy[:, 0], y=xy[:, 1], z=0 * xy[:, 0], mode="lines",
                                   line=dict(color=b["color"], width=3), name=f"{b['name']} orbit"), 1, 1)
        fig.add_trace(sphere(*xy[k], b["R"], b["color"], b["name"]), 1, 1)
    for ref in s["refs"]:
        E = np.linspace(0, 2 * np.pi, 300)
        fig.add_trace(go.Scatter3d(x=ref["a"] * (np.cos(E) - ref["e"]), y=ref["a"] * np.sqrt(1 - ref["e"] ** 2) * np.sin(E),
                                   z=0 * E, mode="lines", line=dict(color="#f0b35a", width=2, dash="dash"),
                                   name=ref["name"]), 1, 1)
    t = s["frames"]["t"][k]
    fig.add_trace(go.Scatter(x=s["lc"]["t"], y=s["lc"]["flux"], mode="lines", name="brightness",
                             line=dict(color=plotting.COLORS["Kepler"], width=2)), 1, 2)
    fig.add_vline(x=t, line=dict(color="#f0b35a"), row=1, col=2)
    fig.update_scenes(aspectmode="data", bgcolor="#04060c",
                      xaxis=dict(title="x (R☉)", backgroundcolor="#04060c", color="#9aa3b5"),
                      yaxis=dict(title="y (R☉)", backgroundcolor="#04060c", color="#9aa3b5"),
                      zaxis=dict(title="z (R☉)", backgroundcolor="#04060c", color="#9aa3b5"),
                      camera=dict(eye=dict(x=-0.5, y=-1.1, z=0.7)))
    fig.update_xaxes(title_text="Days from periastron", row=1, col=2)
    fig.update_yaxes(title_text="Brightness above quiet level (%)", row=1, col=2)
    fig.update_layout(width=1400, height=720, title=f"Plotly prototype · t = {t:+.2f} d from periastron")
    return fig


if __name__ == "__main__":
    s = build_scene()
    (HERE / "scene.json").write_text(json.dumps(s), encoding="utf-8")   # for blender_render.py
    html = (HERE / "threejs_template.html").read_text(encoding="utf-8").replace("__SCENE__", json.dumps(s))
    (HERE / "koi54_threejs.html").write_text(html, encoding="utf-8")
    rm = (HERE / "raymarch_template.html").read_text(encoding="utf-8").replace("__SCENE__", json.dumps(s))
    (HERE / "koi54_raymarch.html").write_text(rm, encoding="utf-8")
    k_peri = int(np.argmin(s["frames"]["sep"]))
    plotly_figure(s, k_peri + 5).write_html(HERE / "koi54_plotly.html", include_plotlyjs="cdn")
    print("written:", HERE / "koi54_threejs.html", HERE / "koi54_plotly.html")
