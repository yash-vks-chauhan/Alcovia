// The sentences the app opens with, and what it does when a reply goes missing. Run with: node --test tests/website.test.mjs

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { as, Refused } from '../web/assets/app/api.js';
import { flag, history, overview, sentence, study } from '../web/assets/app/story.js';
import { clock, day, due, full, instant, join, shortNames, tidy, when } from '../web/assets/app/words.js';

const NOW = '2026-12-21T10:00:00+05:30';
const plain = text => text.replace(/ /g, ' ');
const say = parts => plain(parts.map(part => part.text ?? part).join(''));
const meeting = (start, mentor_name = 'Sneha Pillai', id = 'S1') => ({ session_id: id, start: `${start}:00+05:30`, mentor_name, summary: null });
const step = (title, status, due_date) => ({ title, status, due_date });

function student(changes = {}) {
  return study({
    student: { student_id: 'ST1', name: 'Kabir Sethi', status: 'active', coach_id: 'C1', ...changes.student },
    roadmap: { updated_at: '2026-12-01', goals: [
      { title: 'Capstone', milestones: [step('Build the first prototype', 'done', '2026-12-10'), step('Test with five users', 'in_progress', '2027-01-19')] },
      { title: 'Careers', milestones: [step('Interview two professionals', 'in_progress', '2026-12-20')] },
    ] },
    upcoming: [meeting('2026-12-25T18:00'), meeting('2026-12-26T16:00', 'Karan Oberoi', 'S2')],
    past: [],
    progress: [],
    ...changes.record,
  }, NOW);
}
const parent = { now: NOW, own: false, coach: 'Ritu Saxena' };

test('dates are said the way people say them', () => {
  assert.equal(plain(clock('2026-12-25T18:00:00+05:30')), '6 pm');
  assert.equal(plain(clock('2026-12-25T13:00:00Z')), '6:30 pm');
  assert.equal(plain(full(NOW)), 'Monday 21 December');
  assert.equal(day('2026-12-21T23:00:00+05:30', NOW), 'today');
  assert.equal(day('2026-12-22T00:10:00+05:30', NOW), 'tomorrow');
  assert.equal(plain(when('2026-12-27T17:30:00+05:30', NOW)), 'Sunday at 5:30 pm');
  assert.equal(plain(when('2026-12-28T17:00:00+05:30', NOW)), 'Monday 28 December at 5 pm');
  assert.equal(instant('2026-12-28', '17:00'), '2026-12-28T17:00:00+05:30');
});

test('due dates count calendar days in India', () => {
  for (const [date, said] of [['2026-12-05', 'was due on 5 December'], ['2026-12-20', 'was due yesterday'], ['2026-12-21', 'due today'], ['2026-12-22', 'due tomorrow'], ['2027-01-24', 'due 24 January']]) {
    assert.equal(plain(due(date, NOW)), said);
  }
});

test('names are tidied, and told apart when two people share one', () => {
  assert.equal(tidy('aarav khanna'), 'Aarav Khanna');
  assert.equal(tidy('Meera Iyer'), 'Meera Iyer');
  const names = shortNames([{ student_id: 'A', name: 'Aarav Mehta' }, { student_id: 'B', name: 'aarav khanna' }, { student_id: 'C', name: 'Kiara Shah' }]);
  assert.deepEqual([...names.values()], ['Aarav M.', 'Aarav K.', 'Kiara']);
  assert.equal(join(['Zoya', 'Kabir', 'Diya']).join(''), 'Zoya, Kabir and Diya');
});

test('a parent reads who, when, and the milestone that is late', () => {
  const parts = sentence(student(), parent);
  assert.equal(say(parts), 'Kabir meets Sneha on Friday at 6 pm, then Karan on Saturday at 4 pm. Interview two professionals was due yesterday.');
  assert.deepEqual(parts.filter(part => part.to).map(part => part.to), [['move', 'S1'], ['move', 'S2'], ['roadmap', 1]]);
});

test('a teen is spoken to directly', () => {
  const story = student({ record: { upcoming: [meeting('2026-12-22T17:00')] } });
  assert.match(say(sentence(story, { ...parent, own: true })), /^You meet Sneha tomorrow at 5 pm\. /);
});

test('records that disagree come before anything late', () => {
  const story = student({ record: { progress: [{ date: '2026-12-15', text: 'Build the first prototype is still pending.' }] } });
  assert.match(say(sentence(story, parent)), /The roadmap and the latest note disagree about Build the first prototype\.$/);
  assert.equal(story.focus.title, 'Build the first prototype');
  assert.equal(flag(story, NOW), 'Records disagree');
});

test('an older note does not contradict a newer roadmap', () => {
  const story = student({ record: { progress: [{ date: '2026-11-20', text: 'Build the first prototype is still pending.' }] } });
  assert.equal(story.doubt, undefined);
});

test('paused, unplanned and winter-break cases say what to do', () => {
  const paused = student({ student: { status: 'paused' }, record: { upcoming: [] } });
  assert.match(say(sentence(paused, parent)), /^Kabir's enrolment is paused, so no sessions are booked\. /);
  const bare = student({ record: { roadmap: null, upcoming: [meeting('2027-01-03T18:30')] } });
  assert.equal(say(sentence(bare, parent)), "Kabir meets Sneha on Sunday 3 January at 6:30 pm. That's in the winter break, so check with Ritu first. There's no roadmap on file yet.");
  const free = student({ record: { upcoming: [] } });
  assert.match(say(sentence(free, parent)), /^Kabir has no sessions booked\. /);
});

test('a coach reads who needs a look, and why', () => {
  const zoya = student({ student: { student_id: 'ST2', name: 'Zoya Khan' }, record: { upcoming: [meeting('2026-12-21T17:00')] } });
  const names = new Map([['ST1', 'Kabir'], ['ST2', 'Zoya']]);
  assert.equal(say(overview([student(), zoya], names, NOW)), 'Kabir and Zoya have a milestone past its date. Zoya has a session today. ');
  const calm = student({ record: { roadmap: { updated_at: '2026-12-01', goals: [{ title: 'Capstone', milestones: [step('Pick a problem', 'done', '2026-11-01')] }] } } });
  assert.equal(say(overview([calm], names, NOW)), 'Nothing needs a look today.');
});

test('what happened is newest first, and leaves out sessions without a summary', () => {
  const story = student({ record: {
    past: [{ ...meeting('2026-12-11T17:00'), summary: 'Set tasks for next week.' }, meeting('2026-12-12T17:00')],
    progress: [{ date: '2026-12-14', text: 'Shared notes.' }],
  } });
  assert.deepEqual(history(story).map(entry => plain(entry.meta)), ["14 December, coach's note", '11 December, with Sneha Pillai']);
});

/** Stands in for the network. Each reply is an answer, text that is not JSON, or null for a reply that never comes. */
function network(...replies) {
  const sent = [];
  globalThis.fetch = async (path, { headers = {}, body = 'null' } = {}) => {
    sent.push({ path, key: headers['Idempotency-Key'], body: JSON.parse(body) });
    const reply = replies.shift();
    if (reply === null) throw new TypeError('Failed to fetch');
    return { json: async () => (typeof reply === 'string' ? JSON.parse(reply) : reply) };
  };
  return sent;
}
const refusal = action => action.then(() => assert.fail('expected a refusal'), problem => problem);
const MOVE = ['S032', '2026-12-27T18:00:00+05:30'];

test('a move whose reply was lost is tried again under the same key', async () => {
  const saved = { ok: true, data: { session: { session_id: 'S032' } } };
  const sent = network(null, saved, saved), parent = as({ id: 'P004', role: 'parent' });
  const lost = await refusal(parent.move(...MOVE));
  assert.ok(lost instanceof Refused);
  assert.equal(lost.unsure, true);
  assert.deepEqual(await parent.move(...MOVE), saved.data.session);
  await parent.move(...MOVE);
  assert.equal(sent[0].path, 'tools/reschedule_session');
  assert.deepEqual(sent[0].body, { caller_id: 'P004', role: 'parent', args: { session_id: MOVE[0], new_datetime: MOVE[1] } });
  assert.ok(sent[0].key);
  assert.equal(sent[1].key, sent[0].key);
  assert.notEqual(sent[2].key, sent[1].key);                         // once saved, asking again is a new request
});

test('a refusal is final, and anything else counts as no answer', async () => {
  const no = { ok: false, error: { code: 'invalid_request', message: 'That time is unavailable. Ask for a different slot.' } };
  const sent = network(no, { ok: true, data: {} }, { detail: 'Not Found' }, '<html>Bad gateway</html>', { ok: false, error: 'Too many requests' }, null);
  const parent = as({ id: 'P004', role: 'parent' }), thanks = () => parent.feedback('ST005', 'Thank you.');
  const refused = await refusal(thanks());
  assert.equal(refused.message, no.error.message);
  assert.equal(refused.unsure, false);
  await thanks();
  assert.notEqual(sent[1].key, sent[0].key);                         // refused means nothing was saved
  for (const code of ['unavailable', 'unavailable', 'unavailable', 'offline']) {
    const problem = await refusal(thanks());
    assert.equal(problem.code, code);
    assert.equal(problem.unsure, true);
  }
  assert.equal(new Set(sent.slice(2).map(request => request.key)).size, 1);
});
