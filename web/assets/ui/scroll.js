// Scrolling the rest of the page can keep time with, and text that comes into focus as it passes.

import { calm, clamp, el, mix, mouse } from './dom.js';

const RATE = 9;                                                    // how quickly the page catches up with the wheel, per second
const KEYS = new Set([' ', 'PageUp', 'PageDown', 'Home', 'End', 'ArrowUp', 'ArrowDown']);
const smoother = t => t * t * t * (t * (t * 6 - 15) + 10);

/** True when something between the pointer and the page scrolls by itself, such as an open panel. */
function ownScroller(node) {
  for (; node && node !== document.body && node.nodeType === 1; node = node.parentElement) {
    const flow = getComputedStyle(node).overflowY;
    if ((flow === 'auto' || flow === 'scroll') && node.scrollHeight > node.clientHeight + 1) return true;
  }
  return false;
}

/**
 * Wheel and trackpad scrolling, eased on the page's own clock (after Lenis, which Vue Bits' Scroll Stack runs on).
 * A browser scrolls on another thread, a frame or two ahead of anything a script draws. Moving the page from here
 * puts the words, the trail and the camera in the same frame. Touch, keys and the scrollbar stay the browser's.
 * `onMove` is called in that frame, straight after the page has moved.
 */
export function smooth(onMove) {
  const end = () => Math.max(0, document.documentElement.scrollHeight - innerHeight);
  if (calm || !mouse) return { to: (top, jump) => scrollTo({ top, behavior: jump || calm ? 'auto' : 'smooth' }) };
  let at = scrollY, goal = at, frame = 0, last = 0, trip = null;
  const rest = () => { cancelAnimationFrame(frame); frame = 0; trip = null; at = goal = scrollY; };
  const step = now => {
    const passed = Math.min(0.05, (now - last) / 1000);
    last = now;
    if (trip) {
      const t = Math.min(1, (now - trip.began) / trip.time);
      at = mix(trip.from, goal, smoother(t));
      if (t === 1) trip = null;
    } else {
      at += (goal - at) * (1 - Math.exp(-passed * RATE));
      if (Math.abs(goal - at) < 0.3) at = goal;
    }
    scrollTo(0, at);
    onMove();
    frame = trip || at !== goal ? requestAnimationFrame(step) : 0;
  };
  const run = () => { if (!frame) { last = performance.now(); frame = requestAnimationFrame(step); } };

  addEventListener('wheel', event => {
    if (event.defaultPrevented || event.ctrlKey || Math.abs(event.deltaX) > Math.abs(event.deltaY) || ownScroller(event.target)) return;
    const unit = event.deltaMode === 1 ? 18 : event.deltaMode === 2 ? innerHeight : 1;
    const next = clamp((trip ? at : goal) + event.deltaY * unit, 0, end());
    if (next === goal && !frame) return;                           // at either end of the page the gesture is the browser's
    event.preventDefault();
    trip = null;
    goal = next;
    run();
  }, { passive: false });
  addEventListener('scroll', () => { if (!frame) at = goal = scrollY; }, { passive: true });          // keys, the scrollbar, a search
  addEventListener('keydown', event => { if (frame && KEYS.has(event.key)) rest(); });
  addEventListener('pointerdown', () => { if (frame) rest(); });

  return {
    /** Travel to a place on the page, taking longer the further it is, or `jump` there at once. */
    to(top, jump) {
      rest();
      goal = clamp(top, 0, end());
      if (jump) { scrollTo(0, goal); at = goal; onMove(); return; }
      trip = { from: at, began: performance.now(), time: clamp((Math.abs(goal - at) / innerHeight) * 520, 650, 2200) };
      run();
    },
  };
}

/** GSAP's back.inOut: a little wind-up, a little overshoot. */
export function backInOut(t, overshoot = 2) {
  if (t > 0.999) return 1;
  const s = overshoot * 1.525, u = t * 2;
  return u < 1 ? 0.5 * u * u * ((s + 1) * u - s) : 0.5 * ((u - 2) ** 2 * ((s + 1) * (u - 2) + s) + 2);
}

/**
 * Break a heading into letters that can move one at a time. Each word stays whole, and hides whatever is below
 * its own line. Screen readers are given the heading as one piece.
 */
export function letters(node) {
  const text = node.textContent.trim(), made = [];
  node.setAttribute('aria-label', text);
  node.replaceChildren(...text.split(/(\s+)/).filter(Boolean).map(part => (part.trim()
    ? el('span', { class: 'word', 'aria-hidden': 'true' }, [...part].map(char => { made.push(el('span', { class: 'char' }, char)); return made.at(-1); }))
    : ' ')));
  return made;
}

/**
 * Letters rise out of their line, stretched tall, and settle one after another as `t` goes from 0 to 1
 * (after Vue Bits' Scroll Float: yPercent 120, scale 0.7 by 2.3, back.inOut(2), 0.03 apart).
 */
export function float(chars, t) {
  const whole = 1 + 0.03 * (chars.length - 1);
  chars.forEach((char, i) => {
    const e = backInOut(clamp(t * whole - i * 0.03, 0, 1));
    char.style.opacity = clamp(e, 0, 1).toFixed(3);
    char.style.transform = e === 1 ? '' : `translateY(${((1 - e) * 120).toFixed(1)}%) scale(${mix(0.7, 1, e).toFixed(3)}, ${mix(2.3, 1, e).toFixed(3)})`;
  });
}

/**
 * Words, or whole rows, come out of a blur into focus one after another as `t` goes from 0 to 1
 * (after Vue Bits' Scroll Reveal: opacity from 0.1, blur from 4px, 0.05 apart).
 */
export function focus(pieces, t, { from = 0.1, blur = 4, apart = 0.05, each = 0.5 } = {}) {
  const whole = each + apart * (pieces.length - 1);
  pieces.forEach((piece, i) => {
    const near = clamp((t * whole - i * apart) / each, 0, 1), e = near > 0.999 ? 1 : near;              // exactly 1 at the end, so no filter is left behind
    piece.style.opacity = mix(from, 1, e).toFixed(3);
    piece.style.filter = e === 1 ? '' : `blur(${((1 - e) * blur).toFixed(2)}px)`;
  });
}
