// A button that tells you what happened: a ring while it works, then a check.
// Adapted from Vue Bits' Status Mark.

import { calm, el, icon } from './dom.js';

const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

/** Run `work` from a button, showing progress in place. Returns what `work` returned, or throws. */
export async function track(button, busy, done, work) {
  const label = button.textContent;
  const show = (state, text, mark) => {
    button.dataset.state = state;
    button.setAttribute('aria-busy', state === 'busy');
    button.replaceChildren(...[mark, text].filter(Boolean));
  };
  show('busy', busy, el('span', { class: 'ring' }));
  try {
    const [result] = await Promise.all([work(), wait(calm ? 0 : 420)]);       // long enough to be seen, short enough not to annoy
    show('done', done, icon('check'));
    await wait(calm ? 0 : 620);
    return result;
  } catch (problem) {
    show('', label);
    delete button.dataset.state;
    throw problem;
  }
}
