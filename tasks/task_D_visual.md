# Task D: visualising the KOI-54 system (Dmytro)

> Created, not started. Details to be filled in once A, B and C have first numbers.

Paste this text as your first message to Claude. Before that, Claude must read `CLAUDE.md` in the repo root.

---

I own the module `modules/visual/` and the visualisation tab of the app. I work there, in `app.py` and in `notebooks/D/`. I do not touch modules A, B and C; I only read their `Result.numbers`.

## Idea

Build a "solar system" view of KOI-54: two stars on an elongated orbit that you can rotate and animate, linked to the light curve. As the stars come close, the "heart" beats on the plot next to them at the same moment. This is the wow slide for the opening and the end of the presentation.

## What should be on screen (draft)

- Two stars to scale: radii, a periastron distance of about 6 R★, many times larger at apastron. Colour from temperature, 8500 and 8800 K (blackbody → RGB), not "just white".
- The orbit with e, i, ω from module B, period and t0 from A. Until they exist, use the values from `core.catalog`.
- Animation in time with a slider. Next to it the light curve with a moving "now" marker.
- At periastron: tidal stretching (exaggerated, labelled "scale ×N") and heating.
- "View from Earth": the orbit is almost face-on (i ≈ 5.5°), hence no eclipses. A switch "top view / view from Earth".
- Optional: the stars "ringing" (oscillations at the 90th and 91st harmonics from C) as a strongly exaggerated pulsation of the surface.

## Technology (decide at the start)

- Plotly first (a 3D scene plus animation frames). No new dependencies, shared style via `core.plotting`.
- If Plotly cannot make it beautiful: a custom Streamlit component on three.js. That is a new dependency and needs a supply-chain check first.

## Physics you must be able to explain

- The orbit is computed with `core.orbit` (Kepler's equation, true anomaly, r/a). Do not write your own kinematics.
- Both stars orbit their common centre of mass; their distances from it are inversely proportional to their masses.
- Why the stars move faster at periastron (Kepler's second law), and how that shows in the animation.

## Traps

- Always label exaggeration (sizes, stretching, amplitudes) on screen, otherwise the jury will take it for data.
- Synchronise the animation time with the same t0 and period as the light curve.

## What to return

Not decided yet. Most likely a function that returns a Plotly figure, plus a "System" tab in `app.py`. No required keys in the contract.
