// The product page: a climb told by scrolling, then the app's main pieces to try.

import { $, calm, clamp, el, mix, mouse, swap, words } from '../ui/dom.js';
import { float, focus, letters, smooth } from '../ui/scroll.js';
import { segment } from '../ui/segment.js';
import { toast } from '../ui/toast.js';
import { as } from '../app/api.js';
import { askBar } from '../app/ask.js';
import { picker } from '../app/panels.js';
import { capital, clock, day, daysBetween, due, first, short, when } from '../app/words.js';
import { openLand } from '../world/land.js';
import { contourMap } from './map.js';
import { NOW, kabir, milestones, openDays, refund, sight } from './sample.js';

const wide = () => innerWidth > 1000;
const gentle = t => t * t * t * (t * (t * 6 - 15) + 10);

export class Site {
  constructor({ world, pins }) {
    Object.assign(this, { world, pins, shots: [], marks: {}, open: true });
    this.sessions = kabir.sessions.map(session => ({ ...session }));
    this.rail = [...$('rail').children];
    this.#headline();
    this.#climb();
    this.#line();
    this.#demos();
    this.#ticker();
    this.#scenes();
    this.scroll = smooth(() => this.update());
    document.addEventListener('click', event => {
      const link = event.target.closest('[data-to]');
      if (link) { event.preventDefault(); this.goTo(link.dataset.to); }
    });
    document.addEventListener('focusin', event => {                        // a control reached with Tab brings its scene with it
      const scene = this.open && event.target.closest('a, button') && this.scenes.find(one => one.node.contains(event.target));
      if (scene?.length && scene.shown < 0.9 && event.target.matches(':focus-visible')) this.goTo(scene.node.id);
    });
    let queued = false;
    addEventListener('scroll', () => { if (!queued && this.open) { queued = true; requestAnimationFrame(() => { queued = false; this.update(); }); } }, { passive: true });
    new ResizeObserver(() => { if (this.open) this.measure(); }).observe($('site'));
  }

  /** Take over the mountain. */
  async show() {
    this.open = true;
    const { world, pins } = this;
    await world.become('north');
    if (!this.open) return;
    const trail = world.land.trails[0], phone = innerWidth <= 720;
    this.stops = trail.stops(4);
    world.climb([this.stops[1] + 0.004, null]);
    pins.set(kabir.capstone.map((step, i) => ({
      at: trail.at(this.stops[i]), title: step.title, state: step.state, note: step.state === 'done' ? 'Done' : capital(due(step.due, NOW)), quiet: step.state === 'done' || (phone && i === 3),
    })));
    pins.room = () => ({ left: -40, bottom: wide() ? innerHeight - 20 : this.clear - 40 });
    this.measure();
    this.update();
  }
  hide() { this.open = false; document.body.classList.remove('by-day', 'on-paper', 'climbing'); }

  /** Travel to a part of the page. A scene is reached where it holds still, fully in focus. */
  goTo(id) {
    const scene = this.scenes.find(one => one.node.id === (id === 'climb' ? 'goals' : id));
    if (scene?.length) { this.scroll.to(scene.from + scene.length * (scene.hero ? 0 : scene.last ? 1 : 0.5)); return; }
    const target = $(id), box = target.getBoundingClientRect(), top = box.top + scrollY, chapter = target.classList.contains('chapter');
    const extra = chapter ? (wide() ? box.height / 2 - innerHeight / 2 : box.height - innerHeight) : id === 'climb' ? innerHeight * 0.16 : id === 'try' ? -130 : id === 'doors' ? box.height - innerHeight : 0;
    this.scroll.to(top + extra);
  }

  // ------------------------------------------------------------ the camera follows the scroll

  #poses() {
    const trail = this.world.land.trails[0], at = i => trail.at(this.stops[i]), w = wide(), side = x => (w ? x : 0), air = { fov: 30, day: 0, haze: 1, thick: 0, sx: 0, sy: w ? 0 : 0.17 };
    const by = ([x, y, z], more) => ({ ...air, x, y: y + 0.2, z, ...more }), top = trail.top, far = { ...air, x: w ? -0.6 : 2.3, z: -1.6 };
    return {
      hero: { ...air, x: w ? 0.9 : 2.4, y: w ? 2.85 : 3.3, z: -0.6, d: w ? 17.4 : 20.5, az: -0.16, el: 0.1, sx: side(0.145), sy: w ? -0.015 : 0.11, cloud: 0.7 },
      goals: by(at(0), { d: w ? 9.5 : 11, az: 0.28, el: 0.19, sx: side(0.2), cloud: 0.7 }),
      mentors: by(at(1), { d: w ? 8.6 : 10.5, az: -0.34, el: 0.15, sx: side(-0.21), cloud: 0.9 }),
      progress: by(at(2), { d: w ? 8 : 9.5, az: 0.40, el: 0.14, sx: side(0.2), cloud: 1.3 }),
      summit: by(top, { y: top[1] - 0.9, d: w ? 9.6 : 11.5, az: -0.14, el: 0.05, sx: side(-0.19), cloud: 3.0, thick: 0.55 }),
      cloud: by(top, { y: top[1] - 0.3, d: 7.4, az: -0.3, el: 0.28, cloud: 5.0, thick: 1, day: 0.42 }),
      dayIn: by(top, { d: 6.4, az: -0.3, el: 0.4, cloud: 6.0, thick: 1, day: 1 }),
      dayOut: { ...far, y: 4.6, d: w ? 15 : 21, az: 0.62, el: 0.22, cloud: 2.9, thick: 1, day: 1 },
      above: { ...far, y: 4.7, d: w ? 14.6 : 21, az: 0.5, el: 0.19, cloud: 2.9, thick: 1, day: 0.3 },
      doors: { ...far, y: w ? 4.3 : 4.1, d: w ? 15.6 : 21, az: 0.26, el: 0.15, sy: w ? 0.1 : 0.18, cloud: 2.8, thick: 1, haze: 0.85 },
    };
  }

  /** Where on the page each view is reached. Between them the camera glides. */
  measure() {
    if (!this.stops) return;
    const pose = this.#poses(), H = innerHeight, place = node => { const box = node.getBoundingClientRect(); return [box.top + scrollY, box.height]; };
    for (const scene of this.scenes) {
      const [top, height] = place(scene.node);
      Object.assign(scene, { from: top, length: Math.max(0, height - scene.frame.offsetHeight), at: null });        // no length: nothing is held, as with reduced motion
    }
    const held = Object.fromEntries(this.scenes.map(scene => [scene.node.id, scene]));
    this.shots = [...document.querySelectorAll('[data-shot]')].flatMap(node => {
      const [top, height] = place(node), name = node.dataset.shot, scene = held[node.id];
      if (scene?.length) {                                                 // the camera arrives as the words do, and waits while they hold
        const when = part => scene.from + scene.length * part + H * 0.5;
        return scene.hero ? [[when(0), pose.hero], [when(0.3), pose.hero]] : scene.last ? [[when(0.2), pose.doors]] : [[when(0.26), pose[name]], [when(0.74), pose[name]]];
      }
      if (name === 'hero') return [[H * 0.5, pose.hero], [H * 0.72, pose.hero]];
      if (name === 'day') return [[top + H * 0.25, pose.dayIn], [top + height - H * 0.25, pose.dayOut]];
      if (name === 'doors') return [[top + Math.min(height, H) * 0.3, pose.doors]];
      if (node.classList.contains('chapter')) return [[top + height * 0.42, pose[name]], [top + height * 0.6, pose[name]]];
      return [[top + height * 0.5, pose[name]]];
    });
    this.marks = Object.fromEntries(this.rail.map(({ dataset: { to } }) => {
      const scene = held[to];
      return [to, to === 'top' ? -1 : scene?.length ? scene.from + scene.length * (scene.last ? -0.5 : 0.02) : place($(to))[0] - H * 0.45];
    }));
    this.drawn = null;
  }

  update() {
    if (!this.open || !this.shots.length || scrollY === this.drawn) return;
    this.drawn = scrollY;
    const { world, shots } = this, H = innerHeight, at = scrollY + H * 0.5, next = clamp(shots.findIndex(([y]) => y >= at), 1, shots.length - 1) || shots.length - 1;
    const [a, from] = shots[next - 1], [b, to] = shots[next], t = gentle(clamp((at - a) / Math.max(1, b - a), 0, 1)), pose = {};
    for (const key in from) pose[key] = mix(from[key], to[key], t);
    world.look(pose, 5);
    const paper = $('day').getBoundingClientRect(), { classList } = document.body;
    world.sleep(paper.top <= 0 && paper.bottom >= H);
    classList.toggle('by-day', pose.day > 0.24 || (paper.top < 60 && paper.bottom > 60));
    classList.toggle('on-paper', paper.top < 60 && paper.bottom > 20);
    classList.toggle('climbing', scrollY > H * 0.5);
    this.pins.shown = pose.day < 0.04 && paper.top > 0;
    $('stage').style.setProperty('--shade', 1 - pose.day);
    this.#play();
    this.#clearTrail();
    this.#light();
    if (paper.top < H * 1.2 && paper.bottom > -H * 0.2) this.#arrive();
    const current = this.rail.findLast(link => scrollY >= this.marks[link.dataset.to]) ?? this.rail[0];
    this.rail.forEach(link => (link === current ? link.setAttribute('aria-current', 'true') : link.removeAttribute('aria-current')));
  }

  /** Split each scene's heading into letters and its text into words once, so that scrolling only has to move them. */
  #scenes() {
    this.scenes = [...document.querySelectorAll('.scene')].map((node, i, all) => {
      const frame = node.firstElementChild, hero = i === 0, last = i === all.length - 1, box = frame.querySelector('.copy') ?? frame, title = box.querySelector('h2');
      const scene = { node, frame, box, hero, last, text: hero ? $('headline') : last ? title : box, shown: hero || calm ? 1 : 0, chars: [], texts: [], said: [], rows: [] };
      if (calm || hero) return scene;
      scene.chars = letters(title);
      scene.texts = [...box.querySelectorAll(':scope > p:not(.count)')];
      scene.texts.forEach(text => text.replaceChildren(...words(text.textContent)));
      scene.said = [...box.querySelectorAll(':scope > p:not(.count) .w')];
      scene.rows = [...box.querySelectorAll(':scope > .plainlist > li, :scope > .quote, :scope > .count, .door, footer')];
      return scene;
    });
  }

  /**
   * Each scene, by how far the page has carried it past. Its heading rises out of its line (Vue Bits' Scroll Float),
   * its words come into focus (Scroll Reveal), everything holds, then it dissolves as the camera moves on.
   */
  #play() {
    for (const scene of this.scenes) {
      if (!scene.length) continue;
      const { box, hero, last } = scene, p = (scrollY - scene.from) / scene.length, at = p < -0.05 ? -1 : p > 1.05 ? 2 : p;
      if (at === scene.at) continue;
      scene.at = at;
      const r = hero ? 1 : clamp(p / (last ? 0.62 : 0.32), 0, 1), d = last ? 0 : clamp((p - (hero ? 0.1 : 0.72)) / (hero ? 0.9 : 0.28), 0, 1);
      scene.shown = Math.min(clamp(r / 0.14, 0, 1), (1 - d) ** 1.5);
      box.style.opacity = scene.shown.toFixed(3);
      box.style.filter = d ? `blur(${(d * d * 14).toFixed(2)}px)` : '';
      box.style.scale = d ? (1 + d * 0.025).toFixed(4) : '';
      box.classList.toggle('away', scene.shown < 0.5);
      if (hero || r === scene.r) continue;
      scene.r = r;
      const said = clamp((r - 0.2) / 0.8, 0, 1);
      float(scene.chars, clamp(r / 0.62, 0, 1));
      focus(scene.said, said);
      scene.texts.forEach(text => { text.style.rotate = said === 1 ? '' : `${((1 - said) * 3).toFixed(2)}deg`; });
      focus(scene.rows, clamp((r - 0.4) / 0.6, 0, 1), { from: 0, blur: 8, apart: 0.34, each: 1 });
      if (r > 0.75 && scene.node.id === 'demo-day') this.roll?.();
    }
  }

  /** On the paper, each piece comes into focus as it enters. Nothing slides, and nothing stays soft once it has arrived. */
  #arrive() {
    if (calm) return;
    this.pieces ??= [...document.querySelectorAll('#day .statement h2, #day .statement .aside, #day .cell, #day .drift')].map(node => ({ node, was: null }));
    const H = innerHeight;
    this.pieces.forEach((piece, i) => {
      const { style } = piece.node, t = clamp((H * (0.99 - (i % 2) * 0.06) - piece.node.getBoundingClientRect().top) / (H * 0.3), 0, 1), e = 1 - (1 - t) ** 3;
      if (e === piece.was) return;
      piece.was = e;
      style.opacity = e === 1 ? '' : e.toFixed(3);
      style.filter = e === 1 ? '' : `blur(${((1 - e) * 10).toFixed(2)}px)`;
      style.scale = e === 1 ? '' : mix(0.955, 1, e).toFixed(4);
    });
  }

  /** The trail fades out where text begins: below every block on a phone, and behind the doors on a wide screen. */
  #clearTrail() {
    const H = innerHeight, w = wide();
    this.clear = Math.min(Infinity, ...this.scenes.map(scene => {
      if (scene.shown < 0.02 || (w && !scene.last)) return Infinity;
      const box = scene.text.getBoundingClientRect();
      return box.bottom < 0 || box.top > H ? Infinity : mix(H, Math.max(0, box.top), scene.shown);     // a block that is fading lets go of the trail
    }));
    this.world.clear(this.clear);
  }

  // ------------------------------------------------------------ chapters

  /** Letters widen a little as the mouse passes (after Vue Bits' Variable Proximity). */
  #headline() {
    const lines = [...document.querySelectorAll('h1 [data-line]')], letters = [];
    for (const line of lines) {
      const text = line.textContent;
      line.setAttribute('aria-hidden', 'true');
      line.replaceChildren(...[...text].map(char => {
        const letter = el('span', { class: 'letter', style: { '--i': letters.length } }, char === ' ' ? ' ' : char);
        letters.push(letter);
        return letter;
      }));
    }
    if (!mouse || calm) return;
    const swell = letters.map(() => 0);
    let x = -1e4, y = -1e4, places = [], frame = 0;
    const measure = () => { places = letters.map(letter => { const box = letter.getBoundingClientRect(); return [box.left + box.width / 2, box.top + box.height / 2 + scrollY]; }); };
    const tick = () => {
      let moving = false;
      letters.forEach((letter, i) => {
        const [lx, ly] = places[i], goal = Math.exp(-(((lx - x) ** 2 + (ly - scrollY - y) ** 2) / 190 ** 2));
        swell[i] += (goal - swell[i]) * 0.12;
        if (Math.abs(goal - swell[i]) > 0.004) moving = true;
        letter.style.fontVariationSettings = `"wdth" ${(106 + swell[i] * 16).toFixed(1)}, "wght" ${(470 + swell[i] * 210).toFixed(0)}`;
      });
      frame = moving ? requestAnimationFrame(tick) : 0;
    };
    this.remeasure = measure;                                              // for the opening, which moves the letters into place later than this
    setTimeout(measure, 1500);
    addEventListener('resize', () => setTimeout(measure, 200));
    addEventListener('pointermove', event => {
      if (!places.length || !this.open || scrollY > innerHeight) return;
      x = event.clientX; y = event.clientY;
      frame ||= requestAnimationFrame(tick);
    }, { passive: true });
  }

  #climb() {
    $('capstone').replaceChildren(...kabir.capstone.map((step, i) => el('li', {
      class: step.state, onpointerenter: () => this.pins.hot(i), onpointerleave: () => this.pins.hot(null),
    }, el('i'), el('b', {}, step.title), el('small', {}, step.state === 'done' ? 'Done' : capital(due(step.due, NOW))))));
    $('booked').replaceChildren(...kabir.sessions.map(session => el('li', {}, el('b', {}, `${short(session.start)}, ${clock(session.start)}`), el('small', {}, session.mentor_name))));

    // One note at a time, changing on its own until someone takes over.
    const quote = el('blockquote'), from = el('figcaption'), ticks = el('div', { class: 'ticks' });
    let at = 0, seen = false;
    const turn = i => { at = i; swap(quote, kabir.notes[i].text); swap(from, kabir.notes[i].from); [...ticks.children].forEach((tick, k) => (k === i ? tick.setAttribute('aria-current', 'true') : tick.removeAttribute('aria-current'))); };
    ticks.append(...kabir.notes.map((_, i) => el('button', { type: 'button', 'aria-label': `Note ${i + 1}`, onclick: () => { clearInterval(timer); turn(i); } })));
    $('notes').replaceChildren(quote, from, ticks);
    quote.textContent = kabir.notes[0].text;
    from.textContent = kabir.notes[0].from;
    turn(0);
    const timer = calm ? 0 : setInterval(() => { if (seen && !document.hidden && !$('notes').matches(':hover')) turn((at + 1) % kabir.notes.length); }, 4200);
    new IntersectionObserver(([entry]) => { seen = entry.isIntersecting; }).observe($('notes'));

    // The day count rolls into place like an odometer (after Vue Bits' Counter).
    const left = String(daysBetween(NOW, kabir.demoDay)), box = $('days');
    box.setAttribute('aria-label', left);
    const digits = [...left].map(digit => el('span', { class: 'digit', 'aria-hidden': 'true', style: { transform: `translateY(-${digit}em)` } }, [...'0123456789'].map(n => el('span', {}, n))));
    box.replaceChildren(...digits);
    if (calm) return;
    this.roll = () => {                                                    // once, when its scene comes into focus
      this.roll = null;
      digits.forEach(digit => { const end = digit.style.transform; digit.style.transition = 'none'; digit.style.transform = 'translateY(0)'; void digit.offsetWidth; digit.style.transition = ''; digit.style.transform = end; });
    };
  }

  // ------------------------------------------------------------ the sentence

  #line(changed) {
    const line = $('line'), [a, b] = [...this.sessions].sort((x, y) => x.start.localeCompare(y.start)), open = (text, hash) => el('a', { href: hash, class: 'w' }, text);
    const on = session => (day(session.start, NOW).startsWith('on ') ? 'on ' : '');
    const parts = [`Kabir meets ${first(a.mentor_name)} ${on(a)}`, when(a.start, NOW), `, then ${first(b.mentor_name)} ${on(b)}`, when(b.start, NOW)];
    if (changed && this.parts?.[0] === parts[0] && this.parts[2] === parts[2]) {
      const links = line.querySelectorAll('a');
      swap(links[0], parts[1]);
      swap(links[1], parts[3]);
    } else {
      line.replaceChildren(...words(parts[0]), open(parts[1], '#P004'), ...words(parts[2]), open(parts[3], '#P004'), ...words('. '), open(kabir.late.title, '#P004'), ...words(` ${due(kabir.late.due, NOW)}.`));
    }
    this.parts = parts;
    this.lit = null;
    this.#light();
  }
  /** Words come out of a blur and the line straightens as it scrolls in (after Vue Bits' Scroll Reveal). */
  #light() {
    const line = $('line'), all = line.querySelectorAll('.w'), t = calm ? 2 : clamp((innerHeight * 0.92 - line.getBoundingClientRect().top) / (innerHeight * 0.46), -0.1, 1.7);
    if (t === this.lit) return;
    this.lit = t;
    all.forEach((word, i) => {
      const lit = clamp(t * 1.5 - i / all.length, 0, 1);
      word.style.setProperty('--lit', lit.toFixed(3));
      word.style.filter = lit === 1 ? '' : `blur(${((1 - lit) * 4).toFixed(2)}px)`;
    });
    line.style.rotate = t >= 1 ? '' : `${(clamp(1 - t, 0, 1) * 2.4).toFixed(2)}deg`;
  }

  // ------------------------------------------------------------ things to try

  #demos() {
    const move = () => {
      const root = $('demo-move'), wheels = el('div'), button = el('button', { type: 'button', class: 'button', disabled: true }, 'Pick a new time'), [session] = this.sessions;
      let chosen = null;
      root.replaceChildren(wheels, el('div', { class: 'foot' }, el('span', { class: 'note' }, `With ${session.mentor_name}`), button));
      picker(wheels, { start: session.start, days: openDays }, {
        scroll: false,
        onChange: next => { chosen = next; button.disabled = !next; button.textContent = next ? `Move to ${when(next, NOW)}` : 'Pick a new time'; },
      });
      button.addEventListener('click', () => {
        session.start = chosen;
        this.#line(true);
        toast(`Moved ${day(chosen, NOW)} at ${clock(chosen)}`, 'The sentence above changed too');
        move();
      });
    };
    move();

    const guest = as({ id: 'P004', role: 'parent' });
    askBar($('demo-ask'), question => guest.policy(question), { sample: refund });

    const rows = sight.map(([title, text, seenBy]) => el('div', { 'data-seen': seenBy }, el('dt', {}, title), el('dd', {}, text)));
    $('demo-veil').replaceChildren(...rows);
    const look = who => rows.forEach(row => {
      const hidden = !row.dataset.seen.split(' ').includes(who);
      row.classList.toggle('hidden', hidden);
      row.lastChild.setAttribute('aria-hidden', hidden);
    });
    segment($('demo-who'), [['parent', 'Parent'], ['teen', 'Teen'], ['coach', 'Coach'], ['nobody', 'Anyone else']], 'parent', 'Who is looking', look);
    look('parent');

    const map = contourMap($('demo-map')), students = { Kabir: ['north', [4, 4], [2, 1]], Anaya: ['south', [3, 4], [2, 2]], Zoya: ['west', [4, 4], [2, 1]] };
    const draw = async name => {
      const [place, counts, done] = students[name], land = await openLand(place, this.world.small);
      map.show({ land, done, stops: land.trails.map((trail, i) => trail.stops(counts[i])) });
    };
    segment($('demo-student'), Object.keys(students).map(name => [name, name]), 'Kabir', 'Whose mountain', name => draw(name).catch(() => toast("That map didn't load", 'Check your connection and try again', true)));
    const near = new IntersectionObserver(([entry]) => { if (entry.isIntersecting) { near.disconnect(); draw('Kabir').catch(() => {}); } }, { rootMargin: '900px' });
    near.observe($('demo-map'));
  }

  /**
   * Real milestones drift past in two rows that run opposite ways. They speed up with the page and turn round
   * when it scrolls back (after Vue Bits' Scroll Velocity).
   */
  #ticker() {
    const root = $('ticker'), rows = [milestones, [...milestones].reverse()].map(list => el('div', {}, [0, 1, 2].flatMap(() => list.map((text, i) => el('span', {}, el('i', { class: i % 3 ? 'next' : '' }), text)))));
    root.setAttribute('aria-label', milestones.join(', '));
    root.replaceChildren(...rows);
    if (calm) return;
    let x = 0, pull = 0, way = 1, last = scrollY, seen = false;
    const roll = () => {
      if (!seen) return;
      pull = mix(pull, scrollY - last, 0.1);
      last = scrollY;
      if (Math.abs(pull) > 0.4) way = Math.sign(pull);
      x += way * (0.5 + Math.abs(pull) * 0.3);
      rows.forEach((row, i) => {
        const width = row.scrollWidth / 3;
        row.style.transform = `translate3d(${-(((((i ? -x : x) % width) + width) % width)).toFixed(1)}px, 0, 0)`;
      });
      requestAnimationFrame(roll);
    };
    new IntersectionObserver(([entry]) => { const was = seen; seen = entry.isIntersecting; if (seen && !was) { last = scrollY; requestAnimationFrame(roll); } }).observe(root);
  }
}
