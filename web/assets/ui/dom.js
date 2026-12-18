// Small helpers for building pages and moving things around.

export const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
export const mouse = matchMedia('(hover: hover) and (pointer: fine)').matches;

export const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
export const mix = (a, b, t) => a + (b - a) * t;
export const $ = id => document.getElementById(id);

/**
 * Build an element. Text is always set as text, so names and notes can never become markup.
 * `style` takes an object, set one property at a time, so the page needs no inline styles.
 */
export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === 'class') node.className = value;
    else if (key === 'style') for (const [name, setting] of Object.entries(value)) node.style.setProperty(name, setting);
    else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (key in node && typeof value !== 'string') node[key] = value;
    else node.setAttribute(key, value === true ? '' : value);
  }
  node.append(...children.flat().filter(child => child !== null && child !== undefined && child !== false));
  return node;
}

const SHAPES = {
  close: 'M6 6l12 12M18 6 6 18',
  right: 'M5 12h13M13 6.5 18.5 12 13 17.5',
  up: 'M12 19V6M6 11.5 12 5.5l6 6',
  back: 'M19 12H6M11 6.5 5.5 12l5.5 5.5',
  down: 'm7 10 5 5 5-5',
  check: 'm5.5 12.5 4.2 4.2 8.8-9.4',
};

export function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('class', `icon icon-${name}`);
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  path.setAttribute('d', SHAPES[name]);
  path.setAttribute('pathLength', '1');
  svg.append(path);
  return svg;
}

/** Nine dots that ripple while something is looked up (after Vue Bits' Lattice Loader). */
export const ripple = () => el('span', { class: 'lattice' }, Array.from({ length: 9 }, (_, i) => el('i', { style: { '--i': (i % 3) + Math.floor(i / 3) } })));

/** A damped spring from one number to another. Returns a function that stops it. */
export function spring(from, to, { stiffness = 320, damping = 30, velocity = 0 } = {}, step, done) {
  if (calm) { step(to); done?.(); return () => {}; }
  let x = from, v = velocity, last = performance.now(), frame;
  const tick = now => {
    const slice = Math.min(0.032, (now - last) / 1000) / 4;
    last = now;
    for (let i = 0; i < 4; i++) { v += (-stiffness * (x - to) - damping * v) * slice; x += v * slice; }
    if (Math.abs(x - to) < 0.05 && Math.abs(v) < 0.5) { step(to); done?.(); return; }
    step(x);
    frame = requestAnimationFrame(tick);
  };
  frame = requestAnimationFrame(tick);
  return () => cancelAnimationFrame(frame);
}

/** Words come into focus one after another (after Vue Bits' Blur Text). */
export function focusIn(node, delay = 28) {
  if (calm) return;
  [...node.querySelectorAll('.w')].forEach((word, i) => {
    word.animate(
      [{ opacity: 0, filter: 'blur(10px)', translate: '0 0.28em' }, { opacity: 1, filter: 'blur(0)', translate: '0 0' }],
      { duration: 620, delay: i * delay, easing: 'cubic-bezier(.23, 1, .32, 1)', fill: 'backwards' },
    );
  });
}

/**
 * Split text into words that can be animated. Spaces stay ordinary text, and a comma or full stop never starts a line.
 * Words joined by a no-break space stay in one piece, or a line could end between "16" and "January".
 */
export function words(text) {
  return text.split(/([^\S\u00a0]+)/).filter(Boolean).map(part => (part.trim() ? el('span', { class: /^[.,]/.test(part) ? 'w mark' : 'w' }, part) : part));
}

/** Change a few words in place: the old ones blur away, the new ones come into focus. */
export function swap(node, text) {
  if (node.textContent === text) return;
  if (calm) { node.textContent = text; return; }
  node.animate([{ opacity: 1, filter: 'blur(0)' }, { opacity: 0, filter: 'blur(8px)' }], { duration: 240, fill: 'forwards' })
    .finished.then(old => {
      node.textContent = text;
      old.cancel();
      node.animate([{ opacity: 0, filter: 'blur(8px)' }, { opacity: 1, filter: 'blur(0)' }], { duration: 520, easing: 'ease-out' });
    });
}
