// A short confirmation with a thin line that burns down as it expires. Swipe or tap to dismiss.
// Adapted from Vue Bits' Swipe Toast.

import { $, el, icon } from './dom.js';

let timer;

export function toast(title, detail, trouble = false) {
  const root = $('toast');
  const hide = () => { clearTimeout(timer); root.classList.remove('on'); };
  const life = trouble ? 7000 : 4200;
  root.replaceChildren(
    el('button', { type: 'button', class: trouble ? 'trouble' : '', onclick: hide },
      icon(trouble ? 'close' : 'check'),
      el('span', {}, el('b', {}, title), detail && el('small', {}, detail)),
      el('i', { class: 'fuse', style: { 'animation-duration': `${life}ms` } })),
  );
  root.classList.remove('on');
  void root.offsetWidth;
  root.classList.add('on');
  clearTimeout(timer);
  timer = setTimeout(hide, life);
}
