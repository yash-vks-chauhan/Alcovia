// The website's only way to reach the service: the eight tools, plus two read-only views.

/** The service declined, with a message that is safe to show. */
export class Refused extends Error {
  constructor({ code, message }) {
    super(message);
    this.code = code;
  }

  /** True when no answer arrived, so the action may or may not have been saved. */
  get unsure() { return this.code === 'offline' || this.code === 'unavailable'; }
}

async function http(path, body, key) {
  let reply;
  try {
    reply = await fetch(path, body && {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...(key && { 'Idempotency-Key': key }) },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Refused({ code: 'offline', message: "We couldn't reach Alcovia. Check your connection and try again." });
  }
  // Anything but the service's own answer, such as a gateway's error page, counts as no answer at all.
  const answer = await reply.json().catch(() => null);
  if (answer?.ok === true || typeof answer?.error?.message === 'string') return answer;
  return { ok: false, error: { code: 'unavailable', message: 'Alcovia is having trouble right now. Try again in a moment.' } };
}

/** The single-file demo answers from the page itself; everywhere else this is HTTP. */
const send = globalThis.alcoviaService ?? http;

async function ask(path, body, key) {
  const answer = await send(path, body, key);
  if (answer.ok) return answer.data;
  throw new Refused(answer.error);
}

export const people = () => ask('site/people');
export const startOver = () => ask('reset', {});

/** Everything one person may see and do. In a real deployment the signed-in session supplies `person`. */
export function as(person) {
  const tool = (name, args, key) => ask(`tools/${name}`, { caller_id: person.id, role: person.role, args }, key);
  // When a reply never arrives, nobody knows whether the action was saved. Trying again reuses its key, so it is saved once.
  const unsure = new Map();
  const act = async (name, args) => {
    const what = JSON.stringify([name, args]), key = unsure.get(what) ?? globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`;
    unsure.delete(what);
    try { return await tool(name, args, key); } catch (problem) {
      if (problem.unsure) unsure.set(what, key);
      throw problem;
    }
  };
  return {
    students: async () => (await tool('list_students', {})).students,
    roadmap: async student_id => {
      try { return await tool('get_roadmap', { student_id }); } catch (problem) {
        if (problem.code === 'not_found') return null;                 // no plan on file is a normal answer
        throw problem;
      }
    },
    sessions: async (student_id, status) => (await tool('list_sessions', { student_id, status })).sessions,
    progress: async student_id => (await tool('get_progress', { student_id })).entries,
    policy: async query => (await tool('search_faqs', { query })).results[0],
    openTimes: session_id => ask('site/open-times', { caller_id: person.id, role: person.role, args: { session_id } }),
    move: async (session_id, new_datetime) => (await act('reschedule_session', { session_id, new_datetime })).session,
    askCoach: (student_id, reason, summary) => act('escalate_to_coach', { student_id, reason, summary }),
    feedback: (student_id, text) => act('log_feedback', { student_id, text }),
  };
}
