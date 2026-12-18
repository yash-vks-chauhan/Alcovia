// Stands in for the live mountain on devices without WebGL 2. It has the same shape as World but draws nothing,
// so the app and the site never need to know which one they have.

import { openLand } from './land.js';

const none = () => {};

export class Still {
  constructor({ small }) {
    Object.assign(this, {
      still: true, small, look: none, jump: none, level: none, resize: none, wake: none, sleep: none, point: none, climb: none, favour: none, clear: none, film: none,
      orbit: {}, pace: 1,
    });
    document.body.classList.add('still');
  }
  async open(name) { this.land = await openLand(name, true).catch(() => EMPTY); }
  async become(name) { await this.open(name); }
  line() { return { uHot: {}, uDrawn: {} }; }
  project() { return { x: -1e4, y: 0, hidden: true }; }
}

const trail = { points: [[0, 0, 0]], top: [0, 0, 0], at: () => [0, 0, 0], stops: count => Array(count).fill(0) };
const EMPTY = { trails: [trail, trail, trail, trail, trail] };
