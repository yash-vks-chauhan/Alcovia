// Dates and names the way people say them. Every date is read in India's time zone, wherever the reader is.

const ZONE = 'Asia/Kolkata', OFFSET = '+05:30';
const format = options => new Intl.DateTimeFormat('en-GB', { timeZone: ZONE, ...options });
const FULL = format({ weekday: 'long', day: 'numeric', month: 'long' });
const SHORT = format({ weekday: 'short', day: 'numeric', month: 'short' });
const DATE = format({ day: 'numeric', month: 'long' });
const DATED = format({ day: 'numeric', month: 'long', year: 'numeric' });
const CLOCK = format({ hour: 'numeric', minute: '2-digit', hour12: true });
const KEY = new Intl.DateTimeFormat('en-CA', { timeZone: ZONE, year: 'numeric', month: '2-digit', day: '2-digit' });
const SPACE = ' ';                                                 // keeps "6 pm" and "25 December" on one line

/** A moment, or a plain date such as a due date, which is read as midday so no time zone can shift it. */
const moment = value => new Date(value.length === 10 ? `${value}T12:00:00${OFFSET}` : value);
const plain = (formatter, value) => formatter.format(moment(value)).replace(',', '');
const days = value => Date.parse(KEY.format(moment(value))) / 864e5;

export const daysBetween = (from, to) => days(to) - days(from);
export const full = value => plain(FULL, value).replace(/ (\d+) /, `${SPACE}$1${SPACE}`);
export const short = value => plain(SHORT, value).replace(/ /g, SPACE);
export const date = value => plain(DATE, value).replace(' ', SPACE);
export const dated = value => plain(DATED, value).replace(/ /g, SPACE);
export const dayKey = value => KEY.format(moment(value));
export const timeKey = value => moment(value).toLocaleTimeString('en-GB', { timeZone: ZONE, hour: '2-digit', minute: '2-digit' });
export const instant = (day, time) => `${day}T${time}:00${OFFSET}`;

/** "6 pm", "6:30 pm" */
export function clock(value) {
  const parts = Object.fromEntries(CLOCK.formatToParts(moment(value)).map(part => [part.type, part.value]));
  return `${parts.hour}${parts.minute === '00' ? '' : `:${parts.minute}`}${SPACE}${parts.dayPeriod.toLowerCase().replace(/\W/g, '')}`;
}

/** "tomorrow", "on Friday", "on Monday 28 December" */
export function day(value, now) {
  const away = daysBetween(now, value);
  if (away === 0) return 'today';
  if (away === 1) return 'tomorrow';
  return `on ${away > 1 && away < 7 ? full(value).split(SPACE)[0] : full(value)}`;
}

/** "Friday at 6 pm", without the leading "on". A line may break before "at", never after it. */
export const when = (value, now) => `${day(value, now).replace(/^on /, '')} at${SPACE}${clock(value)}`;

/** "was due yesterday", "was due on 5 December", "due 24 January" */
export function due(value, now) {
  const away = daysBetween(now, value);
  if (away === -1) return 'was due yesterday';
  if (away < 0) return `was due on${SPACE}${date(value)}`;
  if (away === 0) return 'due today';
  return away === 1 ? 'due tomorrow' : `due${SPACE}${date(value)}`;
}

export const tidy = name => (name === name.toLowerCase() ? name.replace(/(^|[\s'-])\p{L}/gu, c => c.toUpperCase()) : name);
export const first = name => tidy(name).split(' ')[0];
export const capital = text => text.charAt(0).toUpperCase() + text.slice(1);

/** "Zoya", "Zoya and Kabir", "Zoya, Kabir and Diya", interleaving whatever the caller passes. */
export function join(items) {
  return items.flatMap((item, i) => (i === 0 ? [item] : [i === items.length - 1 ? ' and ' : ', ', item]));
}

/** First names, with an initial where two people share one. */
export function shortNames(people) {
  const taken = new Map();
  people.forEach(({ name }) => taken.set(first(name), (taken.get(first(name)) ?? 0) + 1));
  return new Map(people.map(({ student_id, name }) => [
    student_id, taken.get(first(name)) > 1 ? `${first(name)} ${tidy(name).split(' ').at(-1)[0]}.` : first(name),
  ]));
}
