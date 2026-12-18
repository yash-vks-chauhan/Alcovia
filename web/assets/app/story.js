// Turns a student's records into what matters today, and into the sentence the app opens with.

import { capital, date, day, daysBetween, due, first, join, when } from './words.js';

/** Read one student's records together. */
export async function readStudent(api, student) {
  const id = student.student_id;
  const [roadmap, upcoming, past, progress] = await Promise.all([
    api.roadmap(id), api.sessions(id, 'upcoming'), api.sessions(id, 'past'), api.progress(id),
  ]);
  return { student, roadmap, upcoming, past, progress };
}

/** Add what the records imply: what is late, what is next, and where two records disagree. */
export function study(record, now) {
  const goals = (record.roadmap?.goals ?? []).map(goal => ({
    title: goal.title,
    steps: goal.milestones.map(step => {
      const doubt = step.status === 'done' && record.progress.findLast(
        note => note.date > record.roadmap.updated_at && note.text.includes(step.title) && /pending|not (yet )?(done|submitted)/i.test(note.text),
      );
      const state = step.status === 'done' ? 'done' : daysBetween(now, step.due_date) < 0 ? 'late' : step.status === 'in_progress' ? 'now' : 'next';
      return { title: step.title, due: step.due_date, state, doubt: doubt || null };
    }),
  }));
  const steps = goals.flatMap((goal, g) => goal.steps.map((step, s) => ({ ...step, goal: g, step: s })));
  const soonest = state => steps.filter(step => step.state === state).sort((a, b) => a.due.localeCompare(b.due))[0];
  const late = soonest('late'), ahead = soonest('now') ?? soonest('next'), doubt = steps.find(step => step.doubt);
  return {
    ...record, goals, steps, late, ahead, doubt,
    focus: doubt ?? late ?? ahead,                     // the one milestone worth looking at first
    done: steps.filter(step => step.state === 'done').length,
  };
}

/** Sessions falling between 30 December and 3 January. The programme is closed, so someone should check. */
export const inBreak = session => /-(12-3[01]|01-0[1-3])T/.test(session.start);

const link = (text, ...to) => ({ text, to });

/** The opening sentence for one student, as plain strings and links to panels. */
export function sentence(story, { now, own, coach }) {
  const { student, upcoming, roadmap, late, ahead, doubt } = story, name = own ? 'You' : first(student.name), words = [];

  if (student.status !== 'active') {
    words.push(own ? 'Your enrolment is paused' : `${name}'s enrolment is paused`, upcoming.length ? '. ' : ', so no sessions are booked. ');
  }
  if (upcoming.length) {
    upcoming.slice(0, 2).forEach((session, i) => {
      const said = when(session.start, now), on = day(session.start, now).startsWith('on ') ? 'on ' : '';
      words.push(i ? `, then ${first(session.mentor_name)} ${on}` : `${name} ${own ? 'meet' : 'meets'} ${first(session.mentor_name)} ${on}`, link(said, 'move', session.session_id));
    });
    words.push('. ');
    if (upcoming.slice(0, 2).some(inBreak)) words.push(coach ? `That's in the winter break, so check with ${first(coach)} first. ` : "That's in the winter break, so confirm it first. ");
  } else if (student.status === 'active') {
    words.push(`${name} ${own ? 'have' : 'has'} no sessions booked. `);
  }

  if (!roadmap) words.push(`There's no roadmap on file yet.`);
  else if (doubt) words.push('The roadmap and the latest note disagree about ', link(doubt.title, 'roadmap', doubt.goal), '.');
  else if (late) words.push(link(late.title, 'roadmap', late.goal), ` ${due(late.due, now)}.`);
  else if (ahead) words.push('Next milestone: ', link(ahead.title, 'roadmap', ahead.goal), `, ${due(ahead.due, now)}.`);
  else words.push('Every milestone is done.');
  return words;
}

/** The opening sentence for a coach: who needs a look today, and why. */
export function overview(stories, names, now) {
  const who = test => stories.filter(test).map(story => link(names.get(story.student.student_id), 'student', story.student.student_id));
  const have = list => (list.length > 1 ? 'have' : 'has');
  const late = who(s => s.late), doubt = who(s => s.doubt), bare = who(s => !s.roadmap), holiday = who(s => s.upcoming.some(inBreak)), words = [];
  if (late.length) words.push(...join(late), ` ${have(late)} a milestone past its date. `);
  doubt.forEach(one => words.push(link(`${one.text}'s`, ...one.to), ' roadmap and notes disagree. '));
  for (const [away, said] of [[0, 'today'], [1, 'tomorrow']]) {
    const soon = who(s => s.upcoming[0] && daysBetween(now, s.upcoming[0].start) === away);
    if (soon.length) words.push(...join(soon), ` ${have(soon)} a session ${said}. `);
  }
  const same = holiday.length > 0 && holiday.length === bare.length && holiday.every((one, i) => one.text === bare[i].text);
  if (holiday.length) words.push(...join(holiday), ` ${have(holiday)} a session in the winter break${same ? ', and no roadmap yet' : ''}. `);
  if (bare.length && !same) words.push(...join(bare), ` ${have(bare)} no roadmap yet. `);
  return words.length ? words : ['Nothing needs a look today.'];
}

/** Why a student is worth a look, in two or three words, for the label on their summit. */
export function flag(story, now) {
  if (story.student.status !== 'active') return 'Paused';
  if (story.doubt) return 'Records disagree';
  if (story.late) return 'Past its date';
  if (!story.roadmap) return 'No roadmap yet';
  if (story.upcoming.some(inBreak)) return 'Session in the break';
  if (story.upcoming[0] && daysBetween(now, story.upcoming[0].start) <= 1) return `Session ${day(story.upcoming[0].start, now)}`;
  return '';
}

/** What happened lately: summaries written for the family, and the coach's notes, newest first. */
export function history(story) {
  return [
    ...story.past.filter(session => session.summary).map(session => ({ at: session.start, text: session.summary, from: `with ${session.mentor_name}` })),
    ...story.progress.map(note => ({ at: note.date, text: note.text, from: "coach's note" })),
  ].sort((a, b) => b.at.localeCompare(a.at)).map(entry => ({ ...entry, meta: `${capital(date(entry.at))}, ${entry.from}` }));
}
