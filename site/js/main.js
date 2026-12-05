// Entry point: load data, build the results, start the pinned 3D story (or its 2D fallback).
import { loadData, prepareScene, fillSceneText } from './data.js';
import { createStory, createHud } from './story.js';
import { createScene2D } from './scene2d.js';
import { renderResults } from './results.js';
import { initSnap } from './snap.js';
import { createSound, mountHudSound, mountTidesPlayer } from './sound.js';
import { APP_URL } from './config.js';

// the hand-off to the Streamlit app; its address lives only in config.js (the HTML href is the no-JS fallback)
for (const a of document.querySelectorAll('[data-app-link]')) a.href = APP_URL;

const $ = id => document.getElementById(id);
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
const params = new URLSearchParams(location.search);

function hasWebGL() {
  if (params.get('fallback') === '1') return false;          // ?fallback=1 forces the 2D view (testing, weak laptops)
  try {
    const c = document.createElement('canvas');
    return !!(window.WebGLRenderingContext && (c.getContext('webgl2') || c.getContext('webgl')));
  } catch { return false; }
}

async function createView(container, sc) {
  if (hasWebGL()) {
    try {
      const { createScene3D } = await import('./scene3d.js');
      return createScene3D(container, sc, { reduced });
    } catch (err) {
      console.warn('WebGL view failed, using the 2D fallback:', err);
      container.replaceChildren();
    }
  }
  const view = createScene2D(container, sc);
  const note = document.createElement('p');
  note.className = 'fallback-note';
  note.textContent = params.get('fallback') === '1' ? 'Zjednodušené 2D zobrazenie (vynútené parametrom ?fallback=1)'
    : 'Zjednodušené 2D zobrazenie (tento prehliadač nepodporuje WebGL)';
  $('stage').append(note);
  return view;
}

function footer(data, sample) {
  const list = $('sources');
  for (const s of data.sources || []) {
    if (!s.url || list.textContent.includes(s.url.replace(/^https?:\/\/[^/]+\/abs\//, ''))) continue;
    const li = document.createElement('li'), a = document.createElement('a');
    a.href = s.url; a.textContent = s.label || s.url; li.append(a); list.append(li);
  }
  $('generated').textContent = (sample ? 'Ukážkové dáta · ' : '') + (data.generated ? 'Dáta zostavené ' + data.generated.replace('T', ' ').slice(0, 16) + ' UTC' : '');
}

async function main() {
  let loaded;
  try { loaded = await loadData(); }
  catch (err) {
    console.error(err);
    $('acts').textContent = 'Nepodarilo sa načítať data/koi54.json. Stránku treba otvoriť cez HTTP server: python -m http.server 8000 -d site';
    return;
  }
  const { data, sample } = loaded;
  if (sample) $('sample-banner').hidden = false;
  footer(data, sample);
  try { renderResults($('acts'), data, sample); } catch (err) { console.error('results failed', err); }
  // sound: off until clicked; the HUD toggle follows the story, the tides act gets its own small player
  let sound = null;
  if (window.AudioContext && data.scene?.lc?.t?.length) {
    sound = createSound(data.scene);
    mountHudSound($('sound'), sound, data.scene.period_d);
    // the player sits with the spectrum of the tidal oscillations, the 90th and 91st harmonics (act 04), else at the end of the act
    const spectrum = [...document.querySelectorAll('#act-tides .fig-block')].find(b => /kmity|oscillations/i.test(b.querySelector('.chart__title')?.textContent || ''));
    const host = spectrum?.querySelector('.fig-block__text > :last-child') || document.querySelector('#act-tides .act__notes');   // the player is placed right after it
    if (host) mountTidesPlayer(host, sound, data.scene.period_d);
  }
  initSnap([...document.querySelectorAll('.steps .step, .results__head, .act__block, .outro')]);

  const sc = prepareScene(data.scene);
  fillSceneText(sc);
  const stageEl = $('stage'), viewEl = $('view');
  const view = await createView(viewEl, sc);
  const story = createStory({ sc, steps: [...document.querySelectorAll('.steps .step')], reduced });
  const hud = createHud({ sc, labelsEl: $('labels'), noteEl: $('exag'),
    avoid: [...document.querySelectorAll('.hero__title, .hero__sub, .hero .kicker, .scroll-cue, .steps .card, #sound')] });
  const cards = [...document.querySelectorAll('.steps .card')];

  // render only while the stage is on screen and the tab is visible
  let onScreen = true, running = false, last = performance.now();
  new IntersectionObserver(([e]) => {
    onScreen = e.isIntersecting && e.intersectionRatio > 0; kick();   // edge contact (results heading flush at the top) is not on screen
    $('sound').classList.toggle('is-off', !onScreen);     // the HUD sound control belongs to the story
    sound?.setVisible(onScreen);
  }, { threshold: [0, 0.001] }).observe(stageEl);
  document.addEventListener('visibilitychange', kick);
  addEventListener('resize', () => { view.resize(); kick(); });
  addEventListener('scroll', kick, { passive: true });

  function frame(now) {
    const dt = Math.min((now - last) / 1000, 0.1); last = now;
    const st = story.update(dt, viewEl.clientWidth / Math.max(1, viewEl.clientHeight));
    view.render(st);
    hud(st, view.project);
    sound?.frame(st);
    cards.forEach((c, k) => c.classList.toggle('is-active', st.beat === k + 1));
    // reduced motion: draw on demand only (scroll, resize); otherwise keep the stars alive
    if (onScreen && !document.hidden && !reduced) requestAnimationFrame(frame); else running = false;
  }
  function kick() {
    if (running || !onScreen || document.hidden) return;
    running = true; last = performance.now(); requestAnimationFrame(frame);
  }
  kick();
}

main();
