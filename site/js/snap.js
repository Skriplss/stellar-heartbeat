// Stop-to-stop scrolling for mouse wheel and keyboard: one gesture glides to the next stop (hero, each story card,
// results head, each screen of an act: intro, one per chart; the closing summary; end of page). CSS scroll snap is not used for
// this because Chrome snaps a single wheel notch back to where it started; touch screens get CSS snap instead
// (css/base.css), which handles flicks well.
// A stop taller than the screen scrolls normally inside; the glide starts once its edge is reached.
// Off for prefers-reduced-motion and on touch-only devices.

const ease = x => (x < 0.5 ? 4 * x * x * x : 1 - (-2 * x + 2) ** 3 / 2);
const top = el => el.getBoundingClientRect().top + scrollY;

export function initSnap(stopEls) {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches || matchMedia('(hover: none)').matches) return;
  let anim = null, lastWheel = 0, mode = null;   // mode of the current wheel gesture: 'glide' or 'native'

  const stops = () => {
    const end = document.documentElement.scrollHeight - innerHeight;
    return [...stopEls.map(top), end].map(y => Math.min(Math.round(y), end)).sort((a, b) => a - b);
  };
  // the tall block (act) the viewport is currently inside, if scrolling in `dir` should stay native
  function insideTall(dir) {
    const y = scrollY;
    return stopEls.some(el => {
      const t = top(el), b = t + el.offsetHeight;
      if (el.offsetHeight <= innerHeight + 2) return false;
      return dir > 0 ? y >= t - 2 && y + innerHeight < b - 2 : y > t + 2 && y < b;
    });
  }
  function glide(dir) {
    const y = scrollY, list = stops();
    const to = dir > 0 ? list.find(s => s > y + 2) : list.reverse().find(s => s < y - 2);
    if (to === undefined) return;
    const from = y, dur = Math.min(1100, 550 + Math.abs(to - from) * 0.25), t0 = performance.now();
    anim = true;
    const step = now => {
      const k = Math.min(1, (now - t0) / dur);
      scrollTo({ top: from + (to - from) * ease(k), behavior: 'instant' });
      if (k < 1) requestAnimationFrame(step); else anim = null;
    };
    requestAnimationFrame(step);
  }

  // One gesture = one stop. A gesture is a burst of wheel events without a 180 ms pause, so a trackpad's inertia
  // tail belongs to the gesture that started it: it is swallowed after a glide and stops at the edge of a long act.
  addEventListener('wheel', e => {
    if (e.ctrlKey || Math.abs(e.deltaY) < Math.abs(e.deltaX)) return;
    const modal = document.querySelector('dialog[open]');   // a help dialog scrolls itself; the page stays put
    if (modal) { if (!modal.contains(e.target)) e.preventDefault(); return; }
    const now = e.timeStamp;            // when the event was made, not when a busy main thread got to it
    if (now - lastWheel > 180) mode = null;
    lastWheel = now;
    if (anim || mode === 'glide') { e.preventDefault(); return; }
    const dir = Math.sign(e.deltaY);
    if (insideTall(dir)) { mode = 'native'; return; }    // free scrolling inside a long act
    e.preventDefault();
    if (mode === 'native') return;                        // reached the act's edge: the next gesture moves on
    mode = 'glide'; glide(dir);
  }, { passive: false });

  document.addEventListener('close', () => { mode = null; lastWheel = 0; anim = null; }, true);   // 'close' does not bubble

  const KEYS = { PageDown: 1, ArrowDown: 1, ' ': 1, PageUp: -1, ArrowUp: -1 };
  addEventListener('keydown', e => {
    if (e.altKey || e.ctrlKey || e.metaKey || document.querySelector('dialog[open]')) return;
    // typing fields keep every key; a focused button (chart switch, "?", player) keeps only Space, which presses it;
    // a focused chart uses only ← →, which are not navigation keys here
    if (e.target.closest?.('input, textarea, select, [contenteditable]')) return;
    if (e.key === ' ' && e.target.closest?.('button')) return;
    if (e.key === 'Home' || e.key === 'End') return;   // native jumps are fine
    let dir = KEYS[e.key]; if (!dir) return;
    if (e.key === ' ' && e.shiftKey) dir = -1;
    if (!anim && insideTall(dir)) return;
    e.preventDefault();
    if (!anim && !e.repeat) glide(dir);                   // one press = one stop; a held key does not run on
  });
}
