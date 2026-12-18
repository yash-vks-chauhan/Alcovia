// Starts Alcovia and decides what is on screen: the product page, or the app as one person (#P004, #ST006, #C01).

import { $, calm, mouse } from './ui/dom.js';
import { toast } from './ui/toast.js';
import { people, startOver } from './app/api.js';
import { App } from './app/app.js';
import { menu } from './app/menu.js';
import { tidy } from './app/words.js';
import { Site } from './site/site.js';
import { Pins } from './world/pins.js';
import { World } from './world/world.js';
import { Still } from './world/still.js';
import { splash } from './ui/splash.js';

const small = Math.min(innerWidth, innerHeight) < 600;
splash.step();                                                           // the opening has been counting since before this file arrived
let world, pins, site, app, views, known = [], resting = 0;

/** The mountain needs WebGL 2. Without it everything still works over a photograph of the same place. */
async function openWorld() {
  try {
    const made = new World($('world'), { small });
    await made.open('north');
    return made;
  } catch (problem) {
    console.warn('Showing a still picture instead of the live mountain.', problem);
    const still = new Still({ small });
    await still.open('north');
    return still;
  }
}

/** The opening without its title card, for a visit that skips it: a contour map that becomes a mountain. ui/splash.js plays the full one. */
function reveal() {
  if (calm || world.still || !document.body.classList.contains('fresh')) return;
  const began = performance.now(), { uReveal } = world.surface.uniforms, lines = [world.line(0), world.line(1)];
  const step = now => {
    const t = Math.min(1, (now - began) / 2800);
    uReveal.value = 1 - (1 - t) ** 2.4;
    lines.forEach(line => { line.uDrawn.value = Math.min(1.001, Math.max(0, t * 1.5 - 0.45)); });
    if (t < 1) requestAnimationFrame(step);
  };
  uReveal.value = 0;
  requestAnimationFrame(step);
}

/** Learn who there is to view as. Tried again on the next visit if the service could not be reached. */
async function meet() {
  if (known.length) return;
  let now;
  ({ people: known, now } = await people());
  app = new App({ world, pins, people: known, now });
  views = menu({
    people: known,
    onPick: person => { location.hash = person.id; },
    onStartOver: () => app.startOver(startOver).catch(problem => toast("That didn't work", problem.message, true)),
  });
}

async function route() {
  const id = location.hash.slice(1), { classList } = document.body;
  if (/^[A-Z]+\d+$/.test(id)) await meet().catch(problem => { toast("That didn't open", problem.message, true); history.replaceState(null, '', location.pathname); });
  const person = known.find(one => one.id === id);
  if (person) {
    if (site.open) { resting = scrollY; site.hide(); }
    $('site').hidden = true;
    $('app').hidden = false;
    classList.replace('on-site', 'on-app');
    scrollTo(0, 0);
    world.sleep(false);
    world.film(false);
    app.pins.shown = true;
    views.set(person);
    document.title = `${tidy(person.name)} · Alcovia`;
    try { await app.enter(person); } catch (problem) { toast("That didn't load", problem.message, true); }
    return;
  }
  if (site.open && !$('site').hidden) return;
  app?.leave();
  $('app').hidden = true;
  $('site').hidden = false;
  classList.replace('on-app', 'on-site');
  $('stage').style.removeProperty('--dim');
  document.title = 'Alcovia';
  world.film(true);
  world.level();
  scrollTo(0, resting);
  $('headline').focus({ preventScroll: true });
  await site.show();
}

async function start() {
  world = await openWorld();
  splash.step();
  // Arriving within about a second, the live mountain opens by itself. Later than that, a still has begun to show, and it takes over from that.
  document.body.classList.toggle('fresh', !splash.on && !world.still && performance.now() < 1200);
  pins = new Pins($('pins'), world);
  site = new Site({ world, pins });
  await meet().catch(() => {});                                          // the product page needs no service
  if (known.some(one => one.id === location.hash.slice(1))) await route();
  else { await site.show(); reveal(); }
  world.jump();
  $('stage').classList.add('ready');
  splash.begin({ world, site });

  addEventListener('hashchange', route);
  $('bar').querySelector('.wordmark').addEventListener('click', event => {
    event.preventDefault();
    if (site.open) site.goTo('top');
    else { history.pushState(null, '', location.pathname); route(); }
  });
  let settle;
  addEventListener('resize', () => {
    clearTimeout(settle);
    settle = setTimeout(() => { world.resize(); if (site.open) { site.measure(); site.update(); } else app.arrange(); }, 120);
  });
  addEventListener('pointermove', event => {
    if (mouse) world.point(event.clientX, event.clientY, event.target.closest?.('#stage, #site') && !event.target.closest('a, button, .cell'));
  }, { passive: true });
  document.addEventListener('visibilitychange', () => { if (document.hidden) world.sleep(true); else { world.sleep(false); site.update(); } });
  document.documentElement.dataset.ready = '';
}

start();
