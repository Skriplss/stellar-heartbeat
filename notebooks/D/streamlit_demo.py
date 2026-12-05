"""Feasibility check: the three.js scene inside Streamlit.  Run: streamlit run notebooks/D/streamlit_demo.py"""
import json
import sys
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from notebooks.D.scene import build_scene  # noqa: E402

st.set_page_config(page_title="KOI-54 system", layout="wide")
st.title("KOI-54 — the system to scale")
st.caption("three.js scene embedded with st.components.v1.html; physics from core.orbit, light curve from real Kepler data.")


@st.cache_data
def page():
    html = (Path(__file__).parent / "threejs_template.html").read_text(encoding="utf-8")
    return html.replace("__SCENE__", json.dumps(build_scene()))


components.html(page(), height=760)
