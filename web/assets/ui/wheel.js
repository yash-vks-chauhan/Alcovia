// A wheel of options. One is in focus; the others curve away and soften.
// Adapted from Vue Bits' Option Wheel, with a flick, snapping and full keyboard support.

import { calm, clamp, el } from './dom.js';

let count = 0;

/**
 * @param {HTMLElement} root  Element to turn into a wheel.
 * @param {object} options
 * @param {string} options.label  What is being chosen, for screen readers.
 * @param {'left'|'right'} options.hub  Which side the wheel turns on. Two wheels with opposite hubs mesh.
 * @param {boolean} [options.scroll]  Let the mouse wheel turn it. Leave off where the page itself scrolls.
 * @param {(value: *) => void} options.onChange
 */
export function wheel(root, { label, hub, scroll = true, onChange }) {
  const id = `wheel-${++count}`, side = hub === 'left' ? 1 : -1, tilt = 5.6 * Math.PI / 180;
  let items = [], rows = [], position = 0, target = 0, chosen = 0, frame = 0, last = 0, drag = null, dragged = 0, rest;

  root.classList.add('wheel', `hub-${hub}`);
  root.tabIndex = 0;
  root.setAttribute('role', 'listbox');
  root.setAttribute('aria-label', label);

  const rowHeight = () => parseFloat(getComputedStyle(root).getPropertyValue('--row')) || 52;

  // Options sit on a circle. Its radius keeps the gap between neighbours equal to one row.
  function paint() {
    const radius = rowHeight() / tilt;
    rows.forEach((row, i) => {
      const away = i - position, far = Math.abs(away), angle = clamp(away * tilt, -1.5, 1.5);
      row.style.visibility = far > 4 ? 'hidden' : 'visible';
      if (far > 4) return;
      const x = -side * radius * (1 - Math.cos(angle)), y = radius * Math.sin(angle);
      row.style.transform = `translate(${x.toFixed(2)}px, calc(${y.toFixed(2)}px - 50%)) rotate(${(side * angle * 57.2958).toFixed(2)}deg)`;
      row.style.opacity = clamp(1 - far * 0.27 - clamp(far - 0.3, 0, 0.4) * 0.5, 0, 1).toFixed(3);
      row.style.filter = far > 1.2 ? `blur(${((far - 1.2) * 0.9).toFixed(2)}px)` : 'none';
    });
  }

  function turn(now) {
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    position += (target - position) * (1 - Math.exp(-dt / 0.085));
    if (Math.abs(target - position) < 0.002) { position = target; frame = 0; paint(); return; }
    paint();
    frame = requestAnimationFrame(turn);
  }

  function aim(value, snap) {
    const end = items.length - 1;
    target = snap ? clamp(Math.round(value), 0, end) : clamp(value, -0.4, end + 0.4);
    const next = clamp(Math.round(target), 0, end);
    if (next !== chosen) {
      chosen = next;
      mark();
      if (drag) navigator.vibrate?.(3);
      onChange(items[chosen].value);
    }
    if (calm) { position = target; paint(); } else if (!frame) { last = performance.now(); frame = requestAnimationFrame(turn); }
  }

  function mark() {
    rows.forEach((row, i) => row.setAttribute('aria-selected', i === chosen));
    root.setAttribute('aria-activedescendant', rows[chosen]?.id ?? '');
  }

  root.addEventListener('pointerdown', event => {
    if (event.button) return;
    drag = { id: event.pointerId, y: event.clientY, from: target, moved: false, trace: [] };
  });
  root.addEventListener('pointermove', event => {
    if (!drag || drag.id !== event.pointerId) return;
    const dy = event.clientY - drag.y;
    if (!drag.moved) {
      if (Math.abs(dy) < 5) return;
      drag.moved = true;
      root.setPointerCapture(drag.id);
      root.classList.add('turning');
    }
    drag.trace.push([event.timeStamp, event.clientY]);
    if (drag.trace.length > 6) drag.trace.shift();
    aim(drag.from - dy / rowHeight(), false);
  });
  const release = event => {
    if (!drag || drag.id !== event.pointerId) return;
    const { moved, trace } = drag;
    drag = null;
    root.classList.remove('turning');
    if (!moved) return;
    dragged = performance.now();
    const [t0, y0] = trace[0], [t1, y1] = trace[trace.length - 1], resting = event.timeStamp - t1 > 110;
    const speed = t1 > t0 && !resting ? (y1 - y0) / (t1 - t0) : 0;
    aim(target - speed * 130 / rowHeight(), true);          // a flick carries on for a moment, a pause does not
  };
  root.addEventListener('pointerup', release);
  root.addEventListener('pointercancel', release);

  if (scroll) root.addEventListener('wheel', event => {
    event.preventDefault();
    const amount = event.deltaMode ? event.deltaY * 24 : event.deltaY;
    aim(target + clamp(amount / rowHeight(), -1, 1), false);
    clearTimeout(rest);
    rest = setTimeout(() => aim(target, true), 130);
  }, { passive: false });

  root.addEventListener('keydown', event => {
    const by = { ArrowUp: -1, ArrowLeft: -1, ArrowDown: 1, ArrowRight: 1, PageUp: -3, PageDown: 3, Home: -1e3, End: 1e3 }[event.key];
    if (!by) return;
    event.preventDefault();
    aim(Math.round(target) + by, true);
  });
  new ResizeObserver(paint).observe(root);

  return {
    get value() { return items[chosen]?.value; },
    /** Replace the options. `settle` turns the wheel into place, which shows that it can be turned. */
    set(list, value, settle = 0) {
      items = list;
      chosen = Math.max(0, list.findIndex(item => item.value === value));
      rows = list.map((item, i) => el('div', {
        class: 'row', role: 'option', id: `${id}-${i}`, 'aria-label': item.now ? `${item.label}, booked now` : null,
        onclick: () => { if (performance.now() - dragged > 80) aim(i, true); },
      }, item.label, item.now && el('i', { class: 'now' })));
      root.replaceChildren(...rows);
      target = chosen;
      position = settle && !calm ? chosen + settle : chosen;
      mark();
      paint();
      aim(chosen, true);
    },
  };
}
