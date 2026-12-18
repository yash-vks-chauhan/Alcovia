// "View as": choose whose eyes to look through. Stands in for signing in while the data is synthetic.

import { $, el, icon } from '../ui/dom.js';
import { glide } from '../ui/glide.js';
import { segment } from '../ui/segment.js';
import { tidy } from './words.js';

const ROLES = [['parent', 'Parents'], ['teen', 'Teens'], ['coach', 'Coaches']];

export function menu({ people, onPick, onStartOver }) {
  const button = $('who'), root = $('menu');
  let current = null, role = 'parent', sure = false;

  const list = el('div', { class: 'people' }), tabs = el('div'), again = el('button', { type: 'button', class: 'again' });
  root.append(el('p', { class: 'hint' }, 'View as'), tabs, list, again);
  const choose = segment(tabs, ROLES, role, 'Role', next => { role = next; fill(); });

  function fill() {
    list.replaceChildren(...people.filter(person => person.role === role).map(person => el('button', {
      type: 'button', 'aria-current': person === current ? 'true' : null, onclick: () => { close(); onPick(person); },
    }, el('span', {}, tidy(person.name)), el('small', {}, person.id), person === current && icon('check'))));
    glide(list);
    list.scrollTop = 0;
    list.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest' });
  }

  function ready(asked) { sure = asked; again.textContent = asked ? 'Clear every move and note made here?' : 'Start the demo over'; again.classList.toggle('sure', asked); }
  again.addEventListener('click', () => { if (!sure) { ready(true); return; } close(); onStartOver(); });

  function open() {
    role = current?.role ?? 'parent';
    root.hidden = false;
    button.setAttribute('aria-expanded', 'true');
    choose.set(role, true);
    fill();
    ready(false);
    (list.querySelector('[aria-current]') ?? list.querySelector('button')).focus({ preventScroll: true });
  }
  function close(back) {
    if (root.hidden) return;
    root.hidden = true;
    button.setAttribute('aria-expanded', 'false');
    if (back) button.focus();
  }

  button.addEventListener('click', () => (root.hidden ? open() : close()));
  document.addEventListener('pointerdown', event => { if (!root.contains(event.target) && !button.contains(event.target)) close(); });
  root.addEventListener('keydown', event => {
    if (event.key === 'Escape') { event.stopPropagation(); close(true); }
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
    const rows = [...list.querySelectorAll('button')], at = rows.indexOf(document.activeElement);
    event.preventDefault();
    rows[(at + (event.key === 'ArrowDown' ? 1 : rows.length - 1)) % rows.length]?.focus();
  });

  return {
    set(person) { close(); current = person; button.replaceChildren(el('span', {}, tidy(person.name)), icon('down')); },
  };
}
