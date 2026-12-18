// A segmented control whose thumb stretches towards the new choice, then gathers itself.
// Adapted from Vue Bits' Rubber Segment.

import { el, spring } from './dom.js';

/** @param {[string, string][]} items  Pairs of value and label. */
export function segment(root, items, value, label, onPick) {
  const thumb = el('span', { class: 'thumb' });
  const buttons = items.map(([key, text]) => el('button', { type: 'button', 'data-key': key, onclick: () => pick(key) }, text));
  root.className = 'segment';
  root.setAttribute('role', 'group');
  root.setAttribute('aria-label', label);
  root.replaceChildren(thumb, ...buttons);
  let left = null, right = null, stops = [];

  const paint = () => { thumb.style.transform = `translateX(${left}px)`; thumb.style.width = `${Math.max(8, right - left)}px`; };

  function place(jump) {
    const button = buttons.find(b => b.dataset.key === value);
    buttons.forEach(b => b.setAttribute('aria-pressed', b === button));
    thumb.hidden = !button;
    if (!button?.offsetWidth) { left = null; return; }
    const l = button.offsetLeft, r = l + button.offsetWidth, ahead = { stiffness: 620, damping: 38 }, behind = { stiffness: 210, damping: 26 };
    stops.forEach(stop => stop());
    if (left === null || jump) { left = l; right = r; paint(); return; }
    const forward = l > left;                                    // the leading edge runs ahead of the trailing one
    stops = [
      spring(left, l, forward ? behind : ahead, x => { left = x; paint(); }),
      spring(right, r, forward ? ahead : behind, x => { right = x; paint(); }),
    ];
  }

  function pick(key) {
    if (key === value) return;
    value = key;
    place();
    onPick(key);
  }

  place(true);
  new ResizeObserver(() => place(true)).observe(root);
  document.fonts?.ready.then(() => place(true));
  return { set(key, jump) { value = key; place(jump); } };
}
