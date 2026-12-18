// The app: one sentence about a student, the mountain it describes, and one panel at a time.

import { $, calm, clamp, el, focusIn, icon, swap, words } from '../ui/dom.js';
import { segment } from '../ui/segment.js';
import { toast } from '../ui/toast.js';
import { as } from './api.js';
import { askBar } from './ask.js';
import { closeButton, movePanel, roadmapPanel, sessionsPanel, writePanel } from './panels.js';
import { flag, overview, readStudent, sentence, study } from './story.js';
import { capital, due, first, full, shortNames, tidy } from './words.js';

const PANELS = { move: movePanel, sessions: sessionsPanel, roadmap: roadmapPanel, write: writePanel };

/** Students share three landscapes. Neighbouring ids never get the same one, so siblings always differ. */
const LANDS = ['south', 'west', 'north'];
const landOf = id => LANDS[Number(id.slice(2)) % 3];

const WIDE = matchMedia('(min-width: 1001px)'), PHONE = matchMedia('(max-width: 720px)');

export class App {
  constructor({ world, pins, people, now }) {
    Object.assign(this, { world, pins, now, people, draft: '', stories: [], story: null, panel: null });
    this.coaches = new Map(people.filter(person => person.role === 'coach').map(person => [person.id, person.name]));
    this.#sheet();
    this.#orbit();
    const watch = new ResizeObserver(() => { if (this.me && !WIDE.matches) this.arrange(); });
    watch.observe($('home'));
    watch.observe($('panel'));
    addEventListener('keydown', event => { if (event.key === 'Escape' && this.me && this.panel) this.close(); });
    addEventListener('scroll', () => { if (this.me) $('stage').style.setProperty('--dim', clamp(scrollY / (innerHeight * 0.26), 0, 1).toFixed(3)); }, { passive: true });
  }

  get isCoach() { return this.me?.role === 'coach'; }
  get own() { return this.me?.role === 'teen'; }
  get coachName() { return this.story && !this.isCoach ? this.coaches.get(this.story.student.coach_id) : null; }

  // ------------------------------------------------------------ opening

  /** See Alcovia as one person. */
  async enter(person) {
    const visit = this.visitId = Symbol(person.id);
    this.me = person;
    this.api = as(person);
    this.draft = '';
    this.stories = [];
    this.story = null;
    this.close(true);
    $('home').classList.add('waiting');
    this.pins.set([]);                                                   // nothing of the last person stays on screen
    this.pins.room = () => this.#keepClear();
    this.world.climb([]);
    let students, stories;
    try {
      students = await this.api.students();
      stories = await Promise.all(students.map(async student => study(await readStudent(this.api, student), this.now)));
    } catch {
      if (visit === this.visitId) this.#trouble();
      return;
    }
    if (visit !== this.visitId) return;
    this.stories = stories;
    this.names = shortNames(students);
    await this.show(this.isCoach ? null : stories[0].student.student_id);
  }

  leave() { this.visitId = null; this.close(true); this.me = this.story = null; }

  /** Show one student, or with `null` the coach's whole range. */
  async show(id) {
    this.close(true);
    this.story = this.stories.find(story => story.student.student_id === id) ?? null;
    this.draft = '';
    this.#home();
    await this.#land();
  }

  /** Read the student again after something changed. */
  async refresh() {
    const { story } = this, record = await readStudent(this.api, story.student).catch(() => null);
    if (story !== this.story) return;                                    // someone else is on screen by now
    if (!record) { await this.enter(this.me); return; }                  // which says so, and offers to try again
    this.story = study(record, this.now);
    this.stories[this.stories.indexOf(story)] = this.story;
    this.#say(true);
  }

  // ------------------------------------------------------------ the home view

  #home() {
    const { story } = this, context = $('context'), ways = $('ways'), today = el('span', { class: 'note' }, full(this.now)), held = context.contains(document.activeElement);
    if (this.isCoach && story) {
      context.replaceChildren(el('button', { type: 'button', class: 'link back', onclick: () => this.show(null) }, icon('back'), 'All students'), el('span', { class: 'note' }, `${tidy(story.student.name)}, grade ${story.student.grade}`));
    } else if (!this.isCoach && this.stories.length > 1) {
      const tabs = el('div');
      context.replaceChildren(tabs, today);
      segment(tabs, this.stories.map(({ student }) => [student.student_id, first(student.name)]), story.student.student_id, 'Choose a child', id => this.show(id));
    } else context.replaceChildren(today);

    ways.hidden = !story;
    $('ask').hidden = false;
    if (story) {
      const way = (text, ...to) => el('button', { type: 'button', class: 'link', onclick: () => this.open(...to) }, text);
      ways.replaceChildren(way('Sessions', 'sessions'), way('Roadmap', 'roadmap'), way(this.isCoach ? 'Leave a note' : `Write to ${first(this.coachName)}`, 'write'));
    }
    askBar($('ask'), question => this.api.policy(question), this.coachName ? { who: first(this.coachName), onPassOn: text => this.open('write', { text, reason: 'programme_question' }) } : {});
    $('home').classList.remove('waiting');
    this.#say();
    // Whatever was pressed may be gone. Keep the place of someone on a keyboard, and let a screen reader start at the sentence.
    ((held && context.querySelector('[aria-pressed="true"]')) || $('sentence')).focus({ preventScroll: true });
  }

  /** The records could not be read. Say so where the sentence would be, with a way to try again. */
  #trouble() {
    const again = el('a', { href: '#', role: 'button', class: 'w', onclick: event => { event.preventDefault(); this.enter(this.me); } }, 'Try again');
    $('context').replaceChildren();
    $('ways').hidden = $('ask').hidden = true;
    $('sentence').replaceChildren(...words("We couldn't load this just now. "), again, '.');
    $('home').classList.remove('waiting');
    focusIn($('sentence'));
    $('sentence').focus({ preventScroll: true });
  }

  /** Write the sentence. After a change, only the words that differ move. */
  #say(quietly) {
    const { story, now } = this, root = $('sentence');
    const parts = story ? sentence(story, { now, own: this.own, coach: this.coachName ?? this.coaches.get(story.student.coach_id) }) : overview(this.stories, this.names, now);
    const links = [...root.querySelectorAll('a')], next = parts.filter(part => part.to);
    const alike = quietly && links.length === next.length && parts.filter(part => !part.to).join('') === this.plain;
    if (alike) links.forEach((node, i) => { swap(node, next[i].text); node.onclick = this.#follow(next[i].to); });
    else {
      root.replaceChildren(...parts.flatMap(part => (part.to ? [el('a', { href: '#', role: 'button', class: 'w', onclick: null }, part.text)] : words(part))));
      [...root.querySelectorAll('a')].forEach((node, i) => { node.onclick = this.#follow(next[i].to); node.onkeydown = event => { if (event.key === ' ') node.onclick(event); }; });
      focusIn(root);
    }
    this.plain = parts.filter(part => !part.to).join('');
  }
  #follow([panel, value]) {
    return event => { event.preventDefault(); if (panel === 'student') this.show(value); else this.open(panel, value); };
  }

  // ------------------------------------------------------------ one panel at a time

  open(kind, value) {
    const root = $('panel'), body = el('div', { class: `body ${kind}` });
    clearTimeout(this.closing);
    this.opener ??= document.activeElement;
    this.panel = kind;
    root.replaceChildren(el('div', { class: 'grip' }), closeButton(() => this.close()), body);
    root.className = '';
    root.style.transform = '';
    root.hidden = false;
    root.scrollTop = 0;
    document.body.classList.add('has-panel');
    if (kind !== 'roadmap') { this.point(); this.world.look(this.#frame()); }
    PANELS[kind](body, this, value);
    body.querySelector('h1')?.focus({ preventScroll: true });
    if (!WIDE.matches) scrollTo({ top: 0, behavior: calm ? 'auto' : 'smooth' });
  }

  close(atOnce) {
    if (!this.panel) return;
    const root = $('panel'), gone = () => { root.hidden = true; root.replaceChildren(); root.className = ''; root.style.transform = ''; };
    this.panel = this.seen = null;
    document.body.classList.remove('has-panel');
    clearTimeout(this.closing);
    if (atOnce || calm) gone(); else { root.className = 'closing'; this.closing = setTimeout(gone, PHONE.matches ? 300 : 180); }
    this.point();
    if (!atOnce) { this.world.look(this.#frame()); this.opener?.isConnected && this.opener.focus({ preventScroll: true }); }
    this.opener = null;
  }

  // ------------------------------------------------------------ the mountain

  /** Where the text begins on a small screen. `settled` ignores any movement that is still under way. */
  #edge(settled) {
    const root = this.panel && PHONE.matches ? $('panel') : $('home');
    return settled ? root.offsetTop : root.getBoundingClientRect().top;
  }

  /** Where the camera rests: the whole landscape, beside the text on a wide screen and in the space above it on a small one. */
  #frame(goal = this.#focus()) {
    const shape = innerWidth / innerHeight, air = { fov: 30, cloud: 0.7, thick: 0, day: 0, sx: 0 };
    if (WIDE.matches) {
      if (!this.story) return { ...air, x: 0.1, y: 2.7, z: -1, d: Math.max(28, 52 / shape), az: 0, el: 0.14, sx: 0.215, sy: 0.02, haze: 0.5 };
      const [a, b] = this.world.land.trails;
      return { ...air, x: (a.top[0] + b.top[0]) / 2, y: 2.9, z: -1, d: Math.max(22.5, 36 / shape), az: -0.04, el: 0.11, sx: 0.205, sy: 0.025, haze: 0.7 };
    }
    const head = 84, top = this.#edge(true), sky = clamp((top - head) / innerHeight, 0.2, 1), sy = 0.5 - (head + top) / 2 / innerHeight;
    if (!this.story) return { ...air, x: 0, y: 2.6, z: -1, d: Math.max(30, 30.5 / shape), az: 0, el: 0.11, sy: sy - 0.09, haze: 0.2 };
    return { ...air, x: this.world.land.trails[goal].top[0] + 0.4, y: 3.2, z: -1, d: clamp(11 / sky, 22, 36), az: -0.04, el: 0.11, sy: sy + 0.045, haze: 0.66 };
  }
  #focus() { return Math.min(1, this.story?.focus?.goal ?? 0); }

  async #land() {
    const { world, story } = this, visit = this.visitId;
    world.level();
    this.pins.set([]);
    await world.become(story ? landOf(story.student.student_id) : 'range').catch(() => {});     // offline, the landscape on screen will do
    if (visit !== this.visitId || story !== this.story) return;
    world.look(this.#frame(), 1.7);
    const trails = world.land.trails;
    if (story) {
      const stops = trails.map((trail, g) => trail.stops(story.goals[g]?.steps.length ?? 1));
      this.stops = stops;
      world.climb(trails.map((_, g) => { const goal = story.goals[g]; return goal ? this.#climbed(goal.steps, stops[g]) : null; }));
      const about = story.focus;
      this.spots = story.goals.flatMap((goal, g) => goal.steps.map((step, s) => ({ g, s, step })));
      this.pins.set(this.spots.map(({ g, s, step }) => ({
        at: trails[g].at(stops[g][s]), title: step.title, state: step.state,
        note: step.doubt ? 'Records disagree' : step.state === 'done' ? 'Done' : capital(due(step.due, this.now)),
        quiet: !(about && about.goal === g && about.step === s) && s !== story.goals[g].steps.length - 1,
        onPick: () => { if (this.panel !== 'roadmap') this.open('roadmap', g); this.visit(g, s); },
      })));
    } else {
      world.climb(this.stories.map(one => (one.done ? trails[0].stops(one.steps.length)[one.done - 1] : 0)));
      this.spots = [];
      this.pins.set(this.stories.slice(0, trails.length).map((one, i) => {
        const id = one.student.student_id, said = flag(one, this.now);
        return { at: trails[i].top, title: this.names.get(id), note: PHONE.matches ? '' : said || `${one.done} of ${one.steps.length} done`, state: said ? 'late' : 'done', above: PHONE.matches, onPick: () => this.show(id) };
      }));
    }
    this.top = null;
  }

  /** Keep the trails, their labels and the shade out of the way of the text, wherever it has grown to. */
  #keepClear() {
    if (WIDE.matches) { this.world.clear(); return { left: $('home').getBoundingClientRect().right + 12, bottom: innerHeight - 24 }; }
    const top = Math.round(this.#edge());
    if (top !== this.top) { this.top = top; this.world.clear(top); $('stage').style.setProperty('--top', `${top}px`); }
    return { left: -20, bottom: top - 40 };
  }

  /** The share of a trail that is behind the student: up to the last milestone done in a row. */
  #climbed(steps, stops) {
    const next = steps.findIndex(step => step.state !== 'done'), done = next < 0 ? steps.length : next;
    return done ? stops[done - 1] + 0.004 : 0;
  }

  /** Fly to a goal, or to one milestone on it. */
  visit(goal, step) {
    const trail = this.world.land.trails[goal], whole = step === undefined, at = trail.at(whole ? 0.62 : this.stops[goal][step]), wide = WIDE.matches, rest = this.#frame(goal);
    this.world.orbit.spin = 0;
    this.seen = [goal, step];
    if (whole && !wide) this.world.look(rest, 1.9);
    else {
      this.world.look({
        ...rest, x: at[0], y: whole ? trail.top[1] * 0.56 : at[1] + 0.1, z: at[2], el: 0.15, az: at[0] > 0 ? 0.2 : -0.2, haze: 0.9,
        d: whole ? 15.5 : wide ? 9 : 12, sy: wide ? 0.02 : rest.sy - 0.045, sx: wide ? 0.2 : PHONE.matches ? -0.12 : 0,
      }, 1.9);
    }
    this.point(goal, step);
  }
  /** Bring a goal forward, and one milestone on it. Without either, everything is equal again. */
  point(goal, step) {
    this.pins.hot(step === undefined ? null : this.spots.findIndex(spot => spot.g === goal && spot.s === step));
    this.pins.favour(goal === undefined ? undefined : i => this.spots[i].g === goal);
    this.world.favour(goal);
  }

  /** Fit the scene around the text after either has changed size. */
  arrange() {
    this.top = null;
    if (this.panel === 'roadmap' && this.seen) this.visit(...this.seen); else this.world.look(this.#frame(), 1.7);
  }

  /** Turn the mountain by dragging anywhere on it. */
  #orbit() {
    const stage = $('stage'), { orbit } = this.world;
    let drag = null;
    stage.addEventListener('pointerdown', event => {
      if (!this.me || event.button) return;
      drag = { x: event.clientX, y: event.clientY, az: orbit.az, el: orbit.el, t: event.timeStamp, speed: 0, live: false };
    });
    stage.addEventListener('pointermove', event => {
      if (!drag) return;
      const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
      if (!drag.live) {
        if (Math.hypot(dx, dy) < 7) return;                             // still a tap, so milestones stay clickable
        drag.live = orbit.held = true;
        stage.setPointerCapture(event.pointerId);
        stage.classList.add('turning');
      }
      const before = orbit.az;
      orbit.az = clamp(drag.az - dx * 0.0042, -1.1, 1.1);
      orbit.el = clamp(drag.el + dy * 0.003, -0.08, 0.5);
      drag.speed = (orbit.az - before) / Math.max(0.008, (event.timeStamp - drag.t) / 1000);
      drag.t = event.timeStamp;
      this.world.wake();
    });
    const drop = () => {
      if (drag?.live) { orbit.held = false; orbit.spin = clamp(drag.speed, -1.6, 1.6) * 0.6; stage.classList.remove('turning'); }
      drag = null;
    };
    stage.addEventListener('pointerup', drop);
    stage.addEventListener('pointercancel', drop);
  }

  /** On a phone the panel is a sheet that can be pulled down by its title. */
  #sheet() {
    const root = $('panel');
    let from = null, began = 0, dy = 0;
    root.addEventListener('pointerdown', event => {
      if (!PHONE.matches || !event.target.closest('.grip')) return;
      from = event.clientY; began = event.timeStamp; dy = 0;
      root.setPointerCapture(event.pointerId);
      root.style.transition = 'none';
    });
    root.addEventListener('pointermove', event => {
      if (from === null) return;
      dy = event.clientY - from;
      root.style.transform = `translateY(${dy < 0 ? dy * 0.2 : dy}px)`;
    });
    const drop = event => {
      if (from === null) return;
      from = null;
      root.style.transition = '';
      if (dy > 110 || (dy > 30 && dy / Math.max(1, event.timeStamp - began) > 0.55)) this.close(); else root.style.transform = '';
    };
    root.addEventListener('pointerup', drop);
    root.addEventListener('pointercancel', drop);
  }

  /** Put the sample data back the way it came. */
  async startOver(reset) {
    await reset();
    toast('Back to the start', 'Every move and note made here is cleared');
    await this.enter(this.me);
  }
}
