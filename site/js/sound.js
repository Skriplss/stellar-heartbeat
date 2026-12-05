// Sonification of the real Kepler light curve. Time is sped up so one orbit (P = 41.8 d) lasts exactly 1 s,
// a factor of P * 86400 (about 3.6 million). The brightening then repeats once per second (60 bpm), and the tidal
// oscillations at the 90th and 91st orbital harmonics become tones at exactly 90 Hz and 91 Hz, beating once per second.
//
// How the sound is made from data/koi54.json (scene.lc: the folded light curve, days from peak vs % above quiet):
// the folded curve is periodic with period P, so it is a sum of orbital harmonics k = 1, 2, 3 ... We take its Fourier
// coefficients and add them back up at 44.1 kHz with k cycles per second. That is exact band-limited interpolation
// (no extra smoothing), so the 90/91 ripple keeps its measured amplitude and phase. The two channels:
//   "srdce"    harmonics 1-74 (the brightening). Below 20 Hz it would be inaudible, so its shape is used as the
//              loudness envelope of a 55 Hz tone: tvar úderu = tvar zjasnenia.
//   "zvonenie" harmonics 75-150 (the tidal oscillations), played as they are: tones at 90 and 91 Hz.
// Each channel is normalised to the same peak level; in the star the ringing is about 25x weaker than the beat.
// All frequencies are whole numbers of Hz and the buffers are 1 s long, so they loop without a click.

export const RATE = 44100, K_SPLIT = 75, K_MAX = 150, CARRIER = 55;

/** Fourier coefficients [a_k, b_k] of the folded light curve: flux(t) = sum a_k cos(2 pi k t/P) + b_k sin(...).
 *  Assumes the bins are uniform and cover one orbit, as scripts/build_site_data.py writes them. */
export function harmonics(lc, P, kMax = K_MAX) {
  const { t, flux } = lc, N = t.length, out = [];
  for (let k = 0; k <= kMax; k++) {
    let a = 0, b = 0;
    for (let i = 0; i < N; i++) { const ph = 2 * Math.PI * k * t[i] / P; a += flux[i] * Math.cos(ph); b += flux[i] * Math.sin(ph); }
    const w = (k === 0 ? 1 : 2) / N;
    out.push([a * w, b * w]);
  }
  return out;
}

/** Sum the chosen harmonics over one orbit = `len` samples (sample 0 = the brightening peak). */
function synth(coef, ks, len) {
  const c = new Float32Array(len), s = new Float32Array(len), y = new Float32Array(len);
  for (let n = 0; n < len; n++) { c[n] = Math.cos(2 * Math.PI * n / len); s[n] = Math.sin(2 * Math.PI * n / len); }
  for (const k of ks) {
    const [a, b] = coef[k];
    for (let n = 0, j = 0; n < len; n++, j = (j + k) % len) y[n] += a * c[j] + b * s[j];
  }
  return y;
}
const range = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i);
const normalise = (y, peak = 0.8) => { let m = 0; for (const v of y) m = Math.max(m, Math.abs(v)); if (m > 0) for (let n = 0; n < y.length; n++) y[n] *= peak / m; return y; };

/** All sound tracks as Float32Arrays, one orbit (1 s) each. */
export function buildTracks(lc, P, len = RATE) {
  const coef = harmonics(lc, P);
  const env = synth(coef, range(1, K_SPLIT - 1), len);
  let lo = Infinity, hi = -Infinity; for (const v of env) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
  const heart = new Float32Array(len);
  for (let n = 0; n < len; n++) heart[n] = (env[n] - lo) / (hi - lo) * Math.sin(2 * Math.PI * CARRIER * n / len);
  const amp = k => Math.hypot(...coef[k]) * 1e4;            // % -> ppm
  return {
    heart: normalise(heart),
    ring: normalise(synth(coef, range(K_SPLIT, K_MAX), len)),
    h90: normalise(synth(coef, [90], len)), h91: normalise(synth(coef, [91], len)),
    both: normalise(synth(coef, [90, 91], len)),
    full: normalise(synth(coef, range(1, K_MAX), len)),
    ppm: { 90: amp(90), 91: amp(91) },
  };
}

/** The sound engine: HUD loop (heart + ringing) tied to the story, and the tides player. Nothing plays until clicked. */
export function createSound(scene) {
  let ctx = null, bufs = null, tracks = null, hud = null, player = null, prevT = null, visible = true, mode = 'loop';
  const mix = { heart: 0.8, ring: 0.6 }, state = { on: false };

  function ensure() {
    if (ctx) return ctx;
    ctx = new AudioContext();
    tracks = buildTracks(scene.lc, scene.period_d, ctx.sampleRate);   // 1 s per orbit at the device's own rate
    const buf = y => { const b = ctx.createBuffer(1, y.length, ctx.sampleRate); b.copyToChannel(y, 0); return b; };
    bufs = Object.fromEntries(['heart', 'ring', 'h90', 'h91', 'both', 'full'].map(k => [k, buf(tracks[k])]));
    // gentle limiter, then the master level
    const comp = new DynamicsCompressorNode(ctx, { threshold: -18, knee: 12, ratio: 4, attack: 0.005, release: 0.2 });
    ctx.out = new GainNode(ctx, { gain: 0.9 }); ctx.out.connect(comp).connect(ctx.destination);
    document.addEventListener('visibilitychange', () => (document.hidden ? ctx.suspend() : (state.on || player) && ctx.resume()));
    return ctx;
  }
  const ramp = (g, v, tc = 0.05) => g.gain.setTargetAtTime(v, ctx.currentTime, tc);
  function loopSource(buffer, gain) {
    const src = new AudioBufferSourceNode(ctx, { buffer, loop: true }), g = new GainNode(ctx, { gain: 0 });
    src.connect(g).connect(ctx.out); src.start(); ramp(g, gain);
    return { src, g };
  }
  function stopNode(n) { if (!n) return; ramp(n.g, 0, 0.03); n.src.stop(ctx.currentTime + 0.2); }
  function levels() {
    if (!hud) return;
    const on = state.on && visible;
    ramp(hud.heart.g, on && mode === 'loop' ? mix.heart : 0);
    ramp(hud.ring.g, on ? mix.ring : 0);
  }
  // one heartbeat when the story's stars pass periastron: the heart track from 0.06 orbit before the peak
  function thump() {
    const src = new AudioBufferSourceNode(ctx, { buffer: bufs.heart, loop: true }), g = new GainNode(ctx, { gain: 0 });
    const t0 = ctx.currentTime;
    g.gain.setValueAtTime(0, t0); g.gain.linearRampToValueAtTime(mix.heart, t0 + 0.005);
    g.gain.setValueAtTime(mix.heart, t0 + 0.14); g.gain.linearRampToValueAtTime(0, t0 + 0.15);
    src.connect(g).connect(ctx.out); src.start(t0, 0.94); src.stop(t0 + 0.16);
  }

  return {
    state, mix,
    async setOn(on) {
      state.on = on; ensure(); await ctx.resume();
      if (on && !hud) { const at = ctx.currentTime; hud = { heart: loopSource(bufs.heart, 0), ring: loopSource(bufs.ring, 0), at }; }
      levels();
    },
    setMix(k, v) { mix[k] = v; if (ctx) levels(); },
    /** called when the 3D stage enters or leaves the screen */
    setVisible(v) { visible = v; if (ctx) levels(); },
    /** called every rendered frame with the story state */
    frame(st) {
      const m = st.s < 0.8 ? 'loop' : 'story';            // hero: free-running at 1 s per orbit; story: follow the scene
      if (m !== mode) { mode = m; if (ctx) levels(); }
      if (ctx && state.on && visible && mode === 'story' && prevT !== null) {
        const crossed = (prevT < 0 && st.t >= 0) || (prevT > 0 && st.t <= 0);
        if (crossed && Math.abs(st.t - prevT) < 5) thump();
      }
      prevT = st.t;
    },
    /** tides player: play one track in a loop, or stop it (key = null) */
    async play(key) {
      ensure(); await ctx.resume();
      stopNode(player); player = null;
      if (key) player = loopSource(bufs[key], 1);
      return !!player;
    },
    tracks: () => tracks,
  };
}

// ---------- UI ----------
const SPEAKER = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 6h3l4-3v10l-4-3H2z" fill="currentColor"/><path class="w" d="M11 5.5a3.5 3.5 0 0 1 0 5M12.8 3.8a6 6 0 0 1 0 8.4" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>';
const h = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const speedup = P => (P * 86400 / 1e6).toFixed(1).replace('.', ',');

/** The HUD toggle with its mix panel. `root` is an empty element outside the aria-hidden stage. */
export function mountHudSound(root, sound, P) {
  const btn = h('button', 'sound__toggle'); btn.type = 'button'; btn.setAttribute('aria-pressed', 'false');
  btn.innerHTML = SPEAKER; btn.append(h('span', null, 'Zvuk'), h('span', 'sound__hint', ' · počuť srdce'));
  const more = h('button', 'sound__more', 'mix'); more.type = 'button'; more.setAttribute('aria-expanded', 'false'); more.setAttribute('aria-controls', 'sound-panel');
  const panel = h('div', 'sound__panel'); panel.id = 'sound-panel'; panel.hidden = true;
  for (const [k, label] of [['heart', 'srdce'], ['ring', 'zvonenie']]) {
    const lab = h('label', 'sound__mix'), r = h('input'); r.type = 'range'; r.min = 0; r.max = 1; r.step = 0.05; r.value = sound.mix[k];
    r.addEventListener('input', () => sound.setMix(k, +r.value));
    lab.append(h('span', null, label), r); panel.append(lab);
  }
  panel.append(h('p', 'sound__note', `Skutočná svetelná krivka z Keplera, zrýchlená ${speedup(P)} milióna-krát: 1 obeh = 1 s. Tvar úderu = tvar zjasnenia (nesie ho tón 55 Hz).`));
  btn.addEventListener('click', async () => {
    const on = btn.getAttribute('aria-pressed') !== 'true';
    btn.setAttribute('aria-pressed', String(on));
    try { await sound.setOn(on); } catch (err) { console.warn('audio unavailable', err); btn.setAttribute('aria-pressed', 'false'); }
  });
  more.addEventListener('click', () => { panel.hidden = !panel.hidden; more.setAttribute('aria-expanded', String(!panel.hidden)); });
  root.append(btn, more, panel);
}

/** Small player in the tides act. */
export function mountTidesPlayer(after, sound, P) {
  const box = h('div', 'sound-player');
  box.append(h('p', 'kicker', 'Vypočujte si to'));
  box.append(h('p', 'sound-player__text',
    `Zrýchlime čas ${speedup(P)} milióna-krát, aby jeden obeh trval 1 s: zjasnenie je potom úder raz za sekundu (60 za minútu) `
    + 'a slapové kmity na 90. a 91. harmonickej sú tóny 90 Hz a 91 Hz. Líšia sa o 1 Hz, preto zázneje počuť raz za sekundu, do rytmu srdca. '
    + 'Všetko je vypočítané zo skutočnej svetelnej krivky z Keplera.'));
  const row = h('div', 'sound-player__row'), btns = [];
  for (const [key, label] of [['h90', 'len 90. harmonická (90 Hz)'], ['h91', 'len 91. (91 Hz)'], ['both', 'obe → zázneje'], ['full', 'celá svetelná krivka']]) {
    const b = h('button', 'sound-player__b', label); b.type = 'button'; b.setAttribute('aria-pressed', 'false');
    b.addEventListener('click', async () => {
      const on = b.getAttribute('aria-pressed') !== 'true';
      btns.forEach(x => x.setAttribute('aria-pressed', 'false'));
      try { if (await sound.play(on ? key : null)) b.setAttribute('aria-pressed', 'true'); } catch (err) { console.warn('audio unavailable', err); }
    });
    btns.push(b); row.append(b);
  }
  box.append(row, h('p', 'sound-player__note', 'Opäť kliknite na hrajúce tlačidlo, aby ste ho zastavili. Hlasitosť nastavte pomaly, tóny 90 Hz sú hlboké, na malých reproduktoroch slabšie.'));
  after.after(box);
}
