// One soft highlight that glides between rows instead of every row lighting up on its own.
// Adapted from Vue Bits' Glide Select.

import { el, mouse } from './dom.js';

export function glide(list, selector = 'button') {
  const light = el('span', { class: 'glide', 'aria-hidden': 'true' });
  list.classList.add('gliding');
  list.prepend(light);
  let shown = false;
  const to = row => {
    if (!shown) light.style.transition = 'none';
    light.style.transform = `translateY(${row.offsetTop}px)`;
    light.style.height = `${row.offsetHeight}px`;
    if (!shown) { void light.offsetWidth; light.style.transition = ''; }
    shown = true;
    light.style.opacity = 1;
  };
  const away = () => { shown = false; light.style.opacity = 0; };
  if (mouse) {
    list.addEventListener('pointerover', event => { const row = event.target.closest(selector); if (row && list.contains(row)) to(row); });
    list.addEventListener('pointerleave', away);
  }
  list.addEventListener('focusin', event => { if (event.target.matches(':focus-visible')) to(event.target.closest(selector) ?? event.target); });
  list.addEventListener('focusout', away);
}
