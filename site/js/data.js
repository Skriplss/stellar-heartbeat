import { fixed } from './format.js';

// Loading the site data and small helpers that read the scene (orbit frames and light curve).

const REAL = 'data/koi54.json';
const SAMPLE = 'data/koi54.sample.json';

async function getJSON(url) {
  const r = await fetch(url, { cache: 'no-cache' });
  if (!r.ok) throw Object.assign(new Error(`${url}: HTTP ${r.status}`), { status: r.status });
  return r.json();
}

/** Real data first; the sample only when the real file is missing (404). Returns { data, sample }. */
export async function loadData() {
  try {
    return { data: await getJSON(REAL), sample: false };
  } catch (err) {
    if (err.status !== 404) console.warn('koi54.json could not be read, falling back to the sample:', err);
    return { data: await getJSON(SAMPLE), sample: true };
  }
}

/** Wrap a time to one orbit, [-P/2, P/2). Periastron is at t = 0. */
export const wrapT = (t, P) => ((((t + P / 2) % P) + P) % P) - P / 2;

/** Everything the renderers need from the scene, computed once. */
export function prepareScene(S) {
  const P = S.period_d, F = S.frames, N = F.t.length;
  const dt = P / N;                       // frames are uniform in time, t from -P/2
  const sepMin = Math.min(...F.sep), sepMax = Math.max(...F.sep);

  /** Positions [x, y] of both stars (R☉, centre of mass at 0) at time t, linear between frames. */
  function positions(t) {
    const f = (wrapT(t, P) + P / 2) / dt, k = Math.floor(f) % N, w = f - Math.floor(f), k2 = (k + 1) % N;
    return F.xy.map(path => [path[k][0] * (1 - w) + path[k2][0] * w, path[k][1] * (1 - w) + path[k2][1] * w]);
  }

  const LT = S.lc.t, LF = S.lc.flux;
  /** Folded Kepler light curve at t: brightness above the quiet level, %. */
  function flux(t) {
    t = wrapT(t, P);
    if (t <= LT[0]) return LF[0];
    if (t >= LT[LT.length - 1]) return LF[LF.length - 1];
    let lo = 0, hi = LT.length - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (LT[m] <= t) lo = m; else hi = m; }
    const w = (t - LT[lo]) / (LT[hi] - LT[lo]);
    return LF[lo] * (1 - w) + LF[hi] * w;
  }

  return { S, P, positions, flux, sepMin, sepMax, bodies: S.bodies, rStar: S.bodies[0].R };
}

/** Fill <span data-scene="..."> with numbers derived from the scene, so the text never drifts from the data. */
export function fillSceneText(sc) {
  const v = {
    period: fixed(sc.P, 1),
    sepMin: fixed(sc.sepMin, 1),
    sepMax: fixed(sc.sepMax, 0),
    sepMinRstar: fixed(sc.sepMin / ((sc.bodies[0].R + sc.bodies[1].R) / 2), 1),
  };
  document.querySelectorAll('[data-scene]').forEach(el => {
    const k = el.dataset.scene;
    if (k in v) el.textContent = v[k];
  });
}
