// Ask about the programme in your own words.
// The field follows Vue Bits' Prompt Bar.

import { calm, el, focusIn, icon, ripple, words } from '../ui/dom.js';
import { dated } from './words.js';

const HINTS = ['What is the refund policy?', 'Can the programme be paused?', 'Can I change my mentor?', 'Is there a winter break?'];
let count = 0;

/**
 * @param {HTMLElement} root
 * @param {(question: string) => Promise<{answer: string, updated_at: string}>} find  Looks a policy up.
 * @param {{who?: string, onPassOn?: (question: string) => void, sample?: string}} options  Who to offer when there is no answer.
 */
export function askBar(root, find, { who, onPassOn, sample } = {}) {
  const input = el('input', { id: `ask-${++count}`, type: 'text', autocomplete: 'off', enterkeyhint: 'search', 'aria-label': 'Ask about the programme', placeholder: 'Ask about the programme' });
  const reply = el('div', { class: 'reply', 'aria-live': 'polite' });
  const hints = el('div', { class: 'hints' }, HINTS.map(text => el('button', { type: 'button', onclick: () => { input.value = text; go(text); } }, text)));
  let turn = 0;
  /** Three suggestions at a time, never the question that was just asked. */
  const suggest = asked => { [...hints.children].filter(hint => !(hint.hidden = hint.textContent === asked)).forEach((hint, i) => { hint.hidden = i > 2; hint.classList.toggle('spare', i > 1); }); };
  /** Change what is in the reply and let everything around it ease to its new place. */
  const fill = (...parts) => {
    const before = reply.offsetHeight;
    reply.replaceChildren(...parts.filter(Boolean));
    const after = reply.offsetHeight;
    if (!calm && before !== after) reply.animate([{ height: `${before}px` }, { height: `${after}px` }], { duration: 480, easing: 'cubic-bezier(.23, 1, .32, 1)' });
  };
  root.className = 'ask';
  root.replaceChildren(
    el('form', { onsubmit: event => { event.preventDefault(); go(input.value); } }, input, el('button', { type: 'submit', 'aria-label': 'Ask' }, icon('up'))),
    reply, hints,
  );

  async function go(question) {
    const asked = question.trim(), mine = ++turn;
    if (!asked) { input.focus(); return; }
    suggest(asked);
    fill(el('p', { class: 'thinking' }, ripple(), 'Checking the programme guide'));
    const [found] = await Promise.allSettled([find(asked), new Promise(resolve => setTimeout(resolve, 520))]);
    if (mine !== turn) return;                                          // a newer question has been asked since
    show(found, asked);
  }

  function show({ value, reason }, asked) {
    const say = (text, note, extra) => {
      const line = el('p', {}, words(text));
      fill(line, note && el('small', {}, note), extra);
      focusIn(line, 16);
    };
    if (value) say(value.answer, `From the programme guide, updated ${dated(value.updated_at)}`);
    else if (reason.code === 'needs_clarification') say('That covers more than one topic. Try asking about one at a time.');
    else if (reason.code === 'not_found') {
      say("There's no published answer for that.", null, onPassOn && el('button', { type: 'button', class: 'button quiet', onclick: () => onPassOn(asked) }, `Ask ${who} instead`));
    } else say(reason.message);
  }

  suggest(sample?.question);
  if (sample) { input.value = sample.question; show({ value: sample }, sample.question); }
}
