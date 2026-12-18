// The opening. A held black, the mark drawn as a route while the count runs, the range surveyed as a map,
// then the map becomes the mountain while the title travels to the header.
// The whole of it is one function of time, so every part keeps the same clock. It starts before the rest of the
// site's code has arrived: the count follows the real loading up to 70, and the survey takes it to 100.

import { calm, clamp, mix } from './dom.js';

const DARK = 0.45, MIN = 2.1, SURVEY = 1.6, REST = 0.5, OPEN = 3.2, LAST = 3.7;      // seconds: black, the count, the map, a held breath, the mountain, the labels
const HELD = { lens: 0.62, stock: 0.05 }, PUSH = 0.055;                              // how dark the corners and how coarse the film while it is held; how far the camera pushes in

const span = (t, a, b) => clamp((t - a) / (b - a), 0, 1);
const out = t => 1 - (1 - t) ** 5, inOut = t => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2), soft = t => t * t * (3 - 2 * t);
const $ = id => document.getElementById(id), all = query => [...document.querySelectorAll(query)];

const page = document.documentElement, root = $('splash');
// Not with reduced motion, and not for a link into the middle of the page.
const on = Boolean(root) && !calm && (location.hash.length < 2 || /^#[A-Z]+\d+$/.test(location.hash));
const KEYS = new Set([' ', 'PageUp', 'PageDown', 'Home', 'End', 'ArrowUp', 'ArrowDown']);

function open() {
  page.dataset.splash = 'on';                                              // nothing is painted between here and the first moment, set below
  const el = {
    stage: $('stage'), canvas: $('world'), lens: document.querySelector('.lens'), shade: document.querySelector('.shade'), pins: $('pins'),
    site: $('site'), app: $('app'), bar: $('bar'), wordmark: document.querySelector('.wordmark .wm'), nav: all('#bar nav > *, #bar .viewer'), lead: document.querySelector('.lead'),
    mattes: all('.matte'), lockup: root.querySelector('.lockup'), halo: root.querySelector('.halo'), crest: root.querySelector('.crest'),
    ghost: root.querySelector('.ghost'), route: root.querySelector('.route'), lamp: root.querySelector('.lamp'),
    title: root.querySelector('.title'), word: root.querySelector('.title .wm'), chars: all('#splash .title .wm span'), tally: root.querySelector('.tally'), reels: all('#splash .reel'),
  };
  const was = new Map();
  /** Write a style only when it changes. */
  const set = (node, prop, value) => { let seen = was.get(node); if (!seen) was.set(node, seen = {}); if (seen[prop] !== value) { seen[prop] = value; if (prop.startsWith('--')) node.style.setProperty(prop, value); else node.style[prop] = value; } };
  const length = el.route.getTotalLength();
  const S = {
    t: 0, last: performance.now(), T0: null, from: 0.7, shown: 0, loaded: 0, ready: false, world: null, site: null, letters: null,
    px: -1e4, py: -1e4, over: false, trip: null, places: null, swell: el.chars.map(() => 0), locked: true, done: false,
  };

  // ---------------------------------------------------------------- nothing scrolls or takes focus until the page has arrived

  const stay = event => { if (S.locked && (event.type !== 'keydown' || KEYS.has(event.key))) event.preventDefault(); };
  history.scrollRestoration = 'manual';
  scrollTo(0, 0);
  for (const kind of ['wheel', 'touchmove', 'keydown']) addEventListener(kind, stay, { passive: false, capture: true });
  for (const part of [el.site, el.app, el.bar]) part.inert = true;
  function unlock() {
    S.locked = false;
    for (const kind of ['wheel', 'touchmove', 'keydown']) removeEventListener(kind, stay, { capture: true });
    for (const part of [el.site, el.app, el.bar]) part.inert = false;
  }

  // ---------------------------------------------------------------- one moment of the opening

  function frame(t, dt) {
    const { world } = S, live = world && !world.still;

    // How far along: the real loading up to 70, then the map is drawn to 100.
    const before = 0.7 * (1 - (1 - span(t, DARK + 0.1, MIN)) ** 2.2);
    let p;
    if (S.T0 !== null && t >= S.T0) p = mix(S.from, 1, inOut(span(t, S.T0 + 0.3, S.T0 + SURVEY)));
    else {
      const goal = Math.min(before, 0.06 * span(t, DARK, DARK + 0.3) + 0.64 * S.loaded);
      S.shown += (goal - S.shown) * (1 - Math.exp(-12 * dt));
      p = S.shown;
      if (S.ready && t >= MIN && S.shown > 0.69 && !world.turning) { S.T0 = t; S.from = S.shown; }
    }
    const known = S.T0 !== null, T0 = known ? S.T0 : 1e9, T1 = T0 + SURVEY, T2 = T1 + REST, TR = T2 + 0.12, x = t - T2;
    const survey = inOut(span(t, T0 + 0.3, T1)), opened = span(t, TR, TR + OPEN), reveal = opened >= 1 ? 1 : 1 - (1 - opened) ** 2.4;

    // The title card drifts towards the lens, very slowly, for as long as it is held.
    const near = 0.985 + 0.011 * Math.min(t, T2);
    set(el.lockup, 'transform', `scale(${near.toFixed(4)})`);

    // The mark is the route: dotted until it has been climbed, with a light at the head of the line.
    const gone = span(x, 0, 0.5), spot = el.route.getPointAtLength(length * p);
    set(el.ghost, 'opacity', (0.42 * span(t, DARK, DARK + 0.7)).toFixed(3));
    set(el.route, 'strokeDashoffset', (100 * (1 - p)).toFixed(2));
    set(el.route, 'opacity', p > 0.004 ? '1' : '0');
    el.lamp.setAttribute('cx', spot.x.toFixed(2));
    el.lamp.setAttribute('cy', spot.y.toFixed(2));
    set(el.lamp, 'opacity', (span(t, DARK, DARK + 0.35) * (1 - span(p, 0.955, 1))).toFixed(3));
    set(el.crest, 'opacity', (1 - gone).toFixed(3));
    set(el.crest, 'filter', gone > 0 && gone < 1 ? `blur(${(gone * 10).toFixed(1)}px)` : '');
    set(el.halo, 'opacity', (soft(span(t, T0, T0 + 0.8)) * (1 - span(x, 0.1, 0.9))).toFixed(3));

    // The name comes out of the dark like a title card: each letter out of a blur, opening from narrow to wide, the spacing closing up.
    set(el.word, 'letterSpacing', `${mix(0.2, -0.032, out(span(t, DARK + 0.1, DARK + 2.5))).toFixed(4)}em`);
    el.chars.forEach((char, i) => {
      const e = soft(span(t, DARK + 0.15 + i * 0.09, DARK + 1.5 + i * 0.09)), s = S.swell[i];
      set(char, 'opacity', e >= 1 ? '' : e.toFixed(3));
      set(char, 'filter', e > 0 && e < 1 ? `blur(${((1 - e) * 12).toFixed(1)}px)` : '');
      set(char, 'fontVariationSettings', `"wdth" ${(mix(84, 118, e) + s * 7).toFixed(1)}, "wght" ${(mix(380, 600, e) + s * 220).toFixed(0)}`);
    });

    // The count rolls like an odometer (after Vue Bits' Counter).
    const counted = out(span(t, DARK + 0.6, DARK + 1.4)) * (1 - gone), v = p * 100, units = v % 10;
    set(el.tally, 'opacity', counted.toFixed(3));
    set(el.tally, 'filter', counted < 1 && counted > 0 ? `blur(${((1 - counted) * 8).toFixed(1)}px)` : '');
    [Math.floor(v / 100) + Math.max(0, (v % 100) - 99), Math.floor(v / 10) % 10 + Math.max(0, units - 9), units]
      .forEach((digit, i) => set(el.reels[i], 'transform', `translateY(${(-digit).toFixed(3)}em)`));

    // Then the name travels to the header and stays there as the site's wordmark.
    const trip = inOut(span(x, 0.04, 1.3));
    if (trip > 0 && trip < 1) {
      if (!S.trip) {
        set(el.title, 'transform', '');
        const a = el.word.getBoundingClientRect(), b = el.wordmark.getBoundingClientRect();
        S.trip = { x: (b.left - a.left) / near, y: (b.top - a.top) / near, s: b.width / a.width };
      }
      set(el.title, 'transform', `translate(${(S.trip.x * trip).toFixed(2)}px, ${(S.trip.y * trip).toFixed(2)}px) scale(${mix(1, S.trip.s, trip).toFixed(4)})`);
    } else if (trip === 0) set(el.title, 'transform', '');
    set(el.title, 'opacity', trip >= 1 ? '0' : '1');
    set(el.wordmark, 'opacity', trip >= 1 ? '1' : '0');

    // The mattes open as the light comes up, and the page arrives: its header, its headline letter by letter, its words.
    const wide = inOut(span(x, 0.1, 2.3));
    el.mattes.forEach(matte => set(matte, 'transform', `scaleY(${(1 - wide).toFixed(4)})`));
    el.nav.forEach((link, i) => {
      const e = out(span(x, 1.1 + i * 0.08, 2 + i * 0.08));
      set(link, 'opacity', e >= 1 ? '' : e.toFixed(3));
      set(link, 'filter', e > 0 && e < 1 ? `blur(${((1 - e) * 6).toFixed(1)}px)` : '');
      set(link, 'visibility', e > 0 ? '' : 'hidden');
    });
    S.letters ??= S.site && all('#headline .letter');
    set(el.site, 'visibility', S.letters ? '' : 'hidden');                 // until the page has been built there is nothing to bring in
    S.letters?.forEach((letter, i) => {
      const e = out(span(x, 0.8 + i * 0.03, 2.1 + i * 0.03));
      set(letter, 'opacity', e >= 1 ? '' : e.toFixed(3));
      set(letter, 'filter', e > 0 && e < 1 ? `blur(${((1 - e) * 14).toFixed(1)}px)` : '');
      set(letter, 'transform', e >= 1 ? '' : `translateY(${((1 - e) * 0.3).toFixed(3)}em)`);
    });
    const lead = out(span(x, 1.5, 2.6));
    set(el.lead, 'opacity', lead >= 1 ? '' : lead.toFixed(3));
    set(el.lead, 'transform', lead >= 1 ? '' : `translateY(${((1 - lead) * 8).toFixed(1)}px)`);
    set(el.lead, 'visibility', lead > 0 ? '' : 'hidden');
    const app = out(span(x, 0.8, 2.1));                                    // someone who arrived straight in the app gets their sentence the same way
    set(el.app, 'opacity', app >= 1 ? '' : app.toFixed(3));
    set(el.app, 'filter', app > 0 && app < 1 ? `blur(${((1 - app) * 14).toFixed(1)}px)` : '');
    set(el.shade, 'opacity', soft(span(x, 0.3, 2.2)).toFixed(3));
    set(el.pins, 'opacity', span(t, TR + 2.6, TR + 3.6).toFixed(3));
    if (S.locked && x >= 1.5) unlock();

    // Behind it all, the mountain: held in the dark through the count, then a slow push-in from the first star to the last of the light.
    const rest = document.body.classList.contains('on-app') ? 0 : 1;      // the app keeps a clean picture
    set(el.lens, '--lens', (mix(HELD.lens, 0.16 * rest, reveal) / HELD.lens).toFixed(4));
    if (live) {
      set(el.stage, 'opacity', '1');
      set(el.canvas, 'opacity', soft(span(t, T0, T0 + 1.2)).toFixed(3));
      world.surface.uniforms.uSurvey.value = survey;
      world.surface.uniforms.uReveal.value = reveal;
      world.trails.get(world.land.name)?.lines.forEach(line => { line.uDrawn.value = Math.min(1.001, Math.max(0, opened * 1.5 - 0.45)); });
      world.air.uStock.value = mix(HELD.stock, world.stock * rest, reveal);
      world.dolly = (1 + PUSH) / (1 + PUSH * (1 - (1 - span(t, T0, TR + OPEN)) ** 2));
      world.shy = !((survey > 0.5 && x < 0) || t > TR + 0.3);
    } else set(el.stage, 'opacity', world ? soft(span(x, 0, 1.8)).toFixed(3) : '0');     // without WebGL the finished view simply fades in

    // Letters widen a little as the mouse passes while the title waits (after Vue Bits' Variable Proximity).
    if (!S.places && t > DARK + 2.6 && x < 0) S.places = el.chars.map(char => { const box = char.getBoundingClientRect(); return [box.left + box.width / 2, box.top + box.height / 2]; });
    const rate = 1 - Math.exp(-7.5 * dt);
    S.swell.forEach((value, i) => {
      const goal = S.over && S.places && x < 0 ? Math.exp(-(((S.places[i][0] - S.px) ** 2 + (S.places[i][1] - S.py) ** 2) / 120 ** 2)) : 0;
      S.swell[i] = Math.abs(goal - value) > 0.004 ? value + (goal - value) * rate : goal;
    });

    return known && t >= TR + LAST;
  }

  /** Hand everything back exactly as the page expects to find it. */
  function finish() {
    S.done = true;
    const { world, site } = S;
    if (S.locked) unlock();
    if (world && !world.still) {
      world.surface.uniforms.uSurvey.value = world.surface.uniforms.uReveal.value = 1;
      world.dolly = 1;
      world.shy = false;
      world.film(!document.body.classList.contains('on-app'));
    }
    page.dataset.splash = 'done';
    for (const node of [el.canvas, el.stage, el.shade, el.pins, el.wordmark, el.app, el.site]) for (const prop of ['opacity', 'filter', 'visibility']) node.style[prop] = '';
    el.lens.style.removeProperty('--lens');
    root.remove();
    el.mattes.forEach(matte => matte.remove());
    removeEventListener('pointermove', moved);
    removeEventListener('resize', resized);
    document.removeEventListener('pointerleave', left);
    site?.remeasure?.();                                                   // the headline was measured while its letters were still out of place
  }

  // ---------------------------------------------------------------- the clock

  /** Time that only passes while frames are drawn, so a busy moment or a hidden tab holds the opening instead of skipping part of it. */
  function tick(now) {
    if (S.done) return;
    const dt = clamp((now - S.last) / 1000, 0.001, 0.1);
    S.last = now;
    S.t += dt;
    if (frame(S.t, dt)) finish(); else requestAnimationFrame(tick);
  }
  const moved = event => { S.px = event.clientX; S.py = event.clientY; S.over = true; };
  const left = () => { S.over = false; };
  const resized = () => { S.trip = S.places = null; };
  addEventListener('pointermove', moved, { passive: true });
  addEventListener('resize', resized);
  document.addEventListener('pointerleave', left);
  (document.fonts?.ready ?? Promise.resolve()).then(() => { S.loaded = Math.min(0.75, S.loaded + 0.25); S.trip = S.places = null; });

  frame(0, 0.001);
  requestAnimationFrame(tick);

  return {
    on: true,
    /** One more of the things the page needs has arrived. */
    step() { S.loaded = Math.min(0.75, S.loaded + 0.25); },
    /** The mountain and the page are ready to be shown. */
    begin({ world, site }) {
      Object.assign(S, { world, site, loaded: 1, ready: true });
      if (world.still) return;
      set(el.canvas, 'opacity', '0.000');
      world.surface.uniforms.uSurvey.value = world.surface.uniforms.uReveal.value = 0;
      world.trails.get(world.land.name)?.lines.forEach(line => { line.uDrawn.value = 0; });
      world.air.uStock.value = HELD.stock;
      world.dolly = 1 + PUSH;
      world.shy = true;
    },
  };
}

function skip() {
  page.dataset.splash = 'off';
  return { on: false, step() {}, begin() {} };
}

export const splash = on ? open() : skip();
