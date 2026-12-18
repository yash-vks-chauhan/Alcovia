// Labels that sit on the mountain: milestones for a family, summits for a coach.

import { el } from '../ui/dom.js';

export class Pins {
  constructor(root, world) {
    this.root = root;
    this.world = world;
    this.pins = [];
    this.shown = true;
    /** Asked on every frame: the space labels may use, clear of the text beside or below them. Each view sets its own. */
    this.room = () => ({ left: -40, bottom: Infinity });
    world.onframe = () => this.update();
  }

  /** @param {{at: number[], title: string, note?: string, state: 'done'|'now'|'late'|'next', quiet?: boolean, above?: boolean, onPick?: () => void}[]} items */
  set(items) {
    this.land = this.world.land;
    this.pins = items.map(item => {
      const node = el(item.onPick ? 'button' : 'div', { class: `pin ${item.state}${item.quiet ? ' quiet' : ''}${item.above ? ' above' : ''}`, type: item.onPick ? 'button' : null, onclick: item.onPick },
        el('i'), el('span', {}, el('b', {}, item.title), item.note && el('small', {}, item.note)));
      return { ...item, node };
    });
    this.root.replaceChildren(...this.pins.map(pin => pin.node));
    this.pins.forEach(pin => { pin.width = pin.node.offsetWidth; pin.height = pin.node.offsetHeight; });
  }

  /** Light one label up, for example while its row in a list is under the mouse. */
  hot(index) { this.pins.forEach((pin, i) => pin.node.classList.toggle('hot', i === index)); }

  /** Let every label that fails the test recede. Without a test, all are equal again. */
  favour(test = () => true) { this.pins.forEach((pin, i) => pin.node.classList.toggle('faint', !test(i))); }

  update() {
    const { world } = this, away = !this.shown || world.turning || world.land !== this.land, { left, bottom } = this.room(), width = innerWidth;
    for (const pin of this.pins) {
      const at = world.project(pin.at), off = away || at.x < left || at.x > width + 20 || at.y - pin.height / (pin.above ? 1 : 2) < 58 || at.y > bottom;
      if (pin.off !== off) {
        pin.off = off;
        pin.node.classList.toggle('on', !off);
        if (pin.onPick) pin.node.tabIndex = off ? -1 : 0;
      }
      if (off) continue;
      if (pin.behind !== at.hidden) { pin.behind = at.hidden; pin.node.classList.toggle('behind', at.hidden); }
      if (pin.above) { pin.node.style.transform = `translate3d(${at.x.toFixed(1)}px, ${at.y.toFixed(1)}px, 0) translate(-50%, calc(5.5px - 100%))`; continue; }
      const flip = at.x + pin.width > width - (pin.flip ? 44 : 16) && at.x - pin.width > left;       // a margin, so it never flickers
      if (pin.flip !== flip) { pin.flip = flip; pin.node.classList.toggle('flip', flip); }
      pin.node.style.transform = `translate3d(${at.x.toFixed(1)}px, ${at.y.toFixed(1)}px, 0)${flip ? ' translateX(-100%)' : ''} translateY(-50%)`;
    }
  }
}
