// The four things a family can open: move a session, see sessions, see the roadmap, write to the coach.
// Each builds its own content; app.js decides when it is shown.

import { el, icon, ripple } from '../ui/dom.js';
import { track } from '../ui/button.js';
import { glide } from '../ui/glide.js';
import { segment } from '../ui/segment.js';
import { toast } from '../ui/toast.js';
import { wheel } from '../ui/wheel.js';
import { history, inBreak } from './story.js';
import { capital, clock, date, day, dayKey, due, first, full, instant, short, timeKey, when } from './words.js';

const head = (title, note) => [el('h1', { id: 'panel-title', tabindex: '-1' }, title), note && el('p', { class: 'note' }, note)].filter(Boolean);
const empty = (text, ...extra) => el('div', { class: 'empty' }, el('p', {}, text), ...extra);

/**
 * Two wheels that meet in the middle, so the chosen day and time read as one line.
 * Only starts the service would accept are on them, which is why nothing is ever marked as taken.
 */
export function picker(root, { start, days }, { scroll = true, onChange }) {
  const here = { day: dayKey(start), time: timeKey(start) }, open = new Map(days.map(({ date: key, times }) => [key, [...times]]));
  open.set(here.day, [...new Set([...(open.get(here.day) ?? []), here.time])].sort());         // the present booking stays on the wheels
  const label = key => short(key), option = key => ({ value: key, label: label(key), now: key === here.day });
  const times = key => open.get(key).map(time => ({ value: time, label: clock(instant(key, time)), now: key === here.day && time === here.time }));
  const dayRoot = el('div'), timeRoot = el('div');
  root.className = 'picker';
  root.replaceChildren(dayRoot, timeRoot);
  const tell = () => {
    const changed = dayWheel.value !== here.day || timeWheel.value !== here.time;
    onChange(changed ? instant(dayWheel.value, timeWheel.value) : null);
  };
  const nearest = (key, time) => open.get(key).reduce((a, b) => (Math.abs(minutes(b) - minutes(time)) < Math.abs(minutes(a) - minutes(time)) ? b : a));
  const minutes = time => time.split(':').reduce((h, m) => h * 60 + +m, 0);
  let wanted = here.time;                                              // kept while passing days on which it is taken
  const timeWheel = wheel(timeRoot, { label: 'Time', hub: 'right', scroll, onChange: time => { wanted = time; tell(); } });
  const dayWheel = wheel(dayRoot, { label: 'Day', hub: 'left', scroll, onChange: key => { timeWheel.set(times(key), nearest(key, wanted)); tell(); } });
  dayWheel.set([...open.keys()].sort().map(option), here.day, 1.5);
  timeWheel.set(times(here.day), here.time, -1.5);
}

export async function movePanel(root, app, id) {
  const { api, story, now } = app, session = story.upcoming.find(one => one.session_id === id), mentor = first(session.mentor_name);
  root.append(...head(`Move the session with ${mentor}`, `Now ${full(session.start)} at ${clock(session.start)}`));
  // The panel takes its full height at once, so nothing jumps when the open times arrive.
  const wheels = el('div', { class: 'picker loading' }, ripple()), left = el('span', { class: 'note' }), button = el('button', { type: 'button', class: 'button', disabled: true }, 'Pick a new time');
  const foot = el('div', { class: 'foot' }, left, button);
  root.append(wheels, foot);
  let offer;
  try {
    if (new Date(session.start) - new Date(now) < 12 * 36e5) throw new Error('It starts in less than 12 hours, so it can no longer be moved here.');
    offer = await api.openTimes(id);
  } catch (problem) {
    wheels.remove();
    foot.remove();
    root.append(empty(problem.message, app.coachName && el('button', { type: 'button', class: 'button quiet', onclick: () => app.open('write', { text: `Could we find another time for the session with ${session.mentor_name}?`, reason: 'session_change' }) }, `Ask ${first(app.coachName)}`)));
    return;
  }
  const abroad = new Date(session.start).getTimezoneOffset() !== -330 ? ', times in India' : '';
  left.textContent = (offer.moves_left === 1 ? 'Last move this month' : `${offer.moves_left} moves left this month`) + abroad;
  let chosen = null;
  picker(wheels, { start: session.start, days: offer.days }, {
    onChange: next => {
      chosen = next;
      button.disabled = !next;
      button.textContent = next ? `Move to ${when(next, now)}` : 'Pick a new time';
    },
  });
  button.addEventListener('click', async () => {
    const target = chosen;
    try {
      await track(button, 'Moving', 'Moved', () => api.move(id, target));
    } catch (problem) {
      toast(problem.unsure ? "That didn't save" : 'That time just went', problem.message, true);
      if (!problem.unsure) app.open('move', id);                          // taken meanwhile, so show what is open now
      return;
    }
    toast(`Moved ${day(target, now)} at ${clock(target)}`, `${session.mentor_name}, ${session.duration_min} minutes`);
    await app.refresh();
    app.close();
  });
}

export function sessionsPanel(root, app) {
  const { story, now } = app, earlier = history(story);
  const coming = el('div', { class: 'rows' }, story.upcoming.map(session => el('button', { type: 'button', onclick: () => app.open('move', session.session_id) },
    el('span', {}, el('b', {}, `${capital(day(session.start, now).replace(/^on /, ''))}, ${clock(session.start)}`), el('small', {}, `${session.mentor_name}${inBreak(session) ? ', in the winter break' : ''}`)),
    el('em', {}, 'Move'))));
  root.append(...head('Sessions'));
  if (story.upcoming.length) { root.append(coming); glide(coming); } else root.append(empty('Nothing is booked.'));
  root.append(el('h2', {}, 'What happened'));
  root.append(earlier.length ? el('ul', { class: 'log' }, earlier.map(entry => el('li', {}, el('p', {}, entry.text), el('small', {}, entry.meta)))) : empty('No notes yet.'));
}

export function roadmapPanel(root, app, goal) {
  const { story, now } = app;
  root.append(...head(app.own ? 'Your roadmap' : `${first(story.student.name)}'s roadmap`));
  if (!story.roadmap) { root.append(empty('There is no roadmap on file yet.', app.coachName && writeLink('Is there a roadmap we can see?', 'roadmap_missing'))); return; }
  let at = goal ?? story.focus?.goal ?? 0;
  const tabs = el('div'), list = el('ol', { class: 'steps' });

  function writeLink(text, reason) {
    return app.coachName && el('button', { type: 'button', class: 'link', onclick: () => app.open('write', { text, reason }) }, `Ask ${first(app.coachName)} about this`);
  }
  function show() {
    const { steps } = story.goals[at];
    list.replaceChildren(...steps.map((step, i) => el('li', { class: step.state }, el('button', {
      type: 'button',
      onclick: () => app.visit(at, i),
      onpointerenter: () => app.point(at, i),
      onpointerleave: () => app.point(at),
    }, el('i'), el('span', {}, el('b', {}, step.title), el('small', {}, step.doubt ? `Done, but a note from ${date(step.doubt.date)} says it's still pending` : step.state === 'done' ? 'Done' : capital(due(step.due, now))))))));
    glide(list);
    app.visit(at);
  }
  if (story.goals.length > 1) segment(tabs, story.goals.map((one, i) => [String(i), one.title]), String(at), 'Goal', key => { at = +key; show(); });
  const about = story.focus;
  root.append(tabs, list, el('div', { class: 'foot' }, el('span', { class: 'note' }, `Updated ${date(story.roadmap.updated_at)}`),
    about && writeLink(`Could you update us on "${about.title}"?`, 'milestone_update')));
  show();
}

export function writePanel(root, app, { text = '', reason = 'family_question' } = {}) {
  const { api, story, coachName, isCoach } = app, name = first(story.student.name), id = story.student.student_id;
  const kinds = isCoach
    ? { task: ['A task for me', `Goes on your task list for ${name}.`, 'What needs doing?', 'Add task'], feedback: ['Feedback', 'Saved on record. Nobody is asked to follow up.', 'What was said?', 'Save feedback'] }
    : { task: ['Ask for help', `Goes on ${first(coachName)}'s task list${app.own ? '' : `, with ${name} attached`}.`, `What should ${first(coachName)} help with?`, `Give this to ${first(coachName)}`], feedback: ['Share feedback', 'Saved on record. Nobody is asked to follow up.', 'What would you like to say?', 'Save feedback'] };
  let kind = 'task';
  const tabs = el('div'), hint = el('p', { class: 'note' }), box = el('textarea', { id: 'message', rows: 5 }), label = el('label', { for: 'message' }), button = el('button', { type: 'button', class: 'button' });
  const show = () => { [, hint.textContent, label.textContent, button.textContent] = kinds[kind]; button.disabled = !box.value.trim(); };
  box.value = text || app.draft;
  box.addEventListener('input', () => { app.draft = box.value; button.disabled = !box.value.trim(); });
  root.append(...head(isCoach ? `A note about ${name}` : `Write to ${coachName}`), tabs, hint, label, box, el('div', { class: 'foot' }, button));
  segment(tabs, Object.entries(kinds).map(([key, [title]]) => [key, title]), kind, 'What should happen next', key => { kind = key; show(); });
  show();
  button.addEventListener('click', async () => {
    const said = box.value.trim(), task = kind === 'task';
    try {
      await track(button, 'Saving', 'Saved', () => (task ? api.askCoach(id, reason, said) : api.feedback(id, said)));
    } catch (problem) { toast("That didn't save", problem.message, true); return; }
    app.draft = '';
    if (task) toast(isCoach ? 'Added to your tasks' : `On ${first(coachName)}'s task list`, `About ${app.own ? 'you' : name}`); else toast('Feedback saved', 'Thank you');
    app.close();
  });
}

export const closeButton = onclick => el('button', { type: 'button', class: 'close', 'aria-label': 'Close', onclick }, icon('close'));
