// Loads a landscape: the ground, the trails up its peaks, and the light Blender baked onto it.

import * as THREE from '../vendor/three.module.min.js';
import { clamp, mix } from '../ui/dom.js';

export const SIZE = 24;        // world units along each side
export const GRID = 512;       // heights along each side
const FULL = 7;                // height stored as 65535
const cache = new Map();

/** Files normally; the single-file demo supplies the same things from a script. */
const shelf = globalThis.alcoviaLands ?? {
  async open(name, small) {
    const reply = await fetch(`assets/land/${name}.json`);
    if (!reply.ok) throw new Error(`Landscape ${name} is missing`);
    const { heights, trails, soft } = await reply.json();
    return { heights, trails, soft, light: `assets/land/${name}${small ? '-small' : ''}.webp`, snow: `assets/land/${name}-snow.jpg` };
  },
};

export function openLand(name, small) {
  if (!cache.has(name)) {
    const land = read(name, small);
    land.catch(() => cache.delete(name));              // a failed download can be tried again
    cache.set(name, land);
  }
  return cache.get(name);
}

async function read(name, small) {
  const { heights, trails, soft, light, snow } = await shelf.open(name, small);
  const [lit, white] = await Promise.all([picture(light), picture(snow)]);
  const ground = decode(heights);
  return {
    name, ground,
    walk: unwrap(ground, soft),
    light: texture(lit, small ? 4 : 12),
    snow: texture(white, 2),
    low: lowland(ground),
    trails: trails.map(points => new Trail(points)),
  };
}

async function picture(url) {
  const image = new Image();
  image.src = url;
  await image.decode();
  return image;
}

function texture(image, anisotropy) {
  const made = new THREE.Texture(image);
  Object.assign(made, {
    format: THREE.RedFormat, flipY: false, generateMipmaps: true, anisotropy,
    minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter, needsUpdate: true,
  });
  return made;
}

/** Undo the row deltas written by sculpt.js: low bytes first, then high bytes. */
function decode(base64) {
  const bytes = atob(base64), count = GRID * GRID, ground = new Float32Array(count);
  let rowStart = 0;
  for (let i = 0; i < count; i++) {
    const delta = bytes.charCodeAt(i) | (bytes.charCodeAt(i + count) << 8), first = i % GRID === 0;
    ground[i] = (delta + (first ? (i ? rowStart : 0) : ground[i - 1])) & 65535;
    if (first) rowStart = ground[i];
  }
  for (let i = 0; i < count; i++) ground[i] *= FULL / 65535;
  return ground;
}

/**
 * Texture coordinates by distance walked over the ground, so a cliff gets as many pixels as a plain.
 * render.py bakes the light with the same numbers, on ground softened by `soft`, which each landscape brings with it.
 */
function unwrap(ground, soft) {
  const n = GRID, cell = SIZE / (n - 1), walk = new Float32Array(n * n * 2), mid = i => (i + 0.5) * cell - SIZE / 2;
  const across = i => 0.3 + 0.7 * (1 - clamp((Math.abs(mid(i)) - 8) / 3.5, 0, 1));
  const depth = i => 0.3 + 0.7 * (1 - clamp((-4.5 - mid(i)) / 4, 0, 1)) * (1 - clamp((mid(i) - 3.5) / 4.5, 0, 1));
  const eased = ease(ground, soft), line = new Float64Array(n);
  const measure = (start, step, weight, offset) => {
    line[0] = 0;
    for (let i = 1; i < n; i++) {
      const rise = eased[start + i * step] - eased[start + (i - 1) * step];
      line[i] = line[i - 1] + Math.sqrt(cell * cell + rise * rise) * weight(i - 1);
    }
    for (let i = 0; i < n; i++) walk[(start + i * step) * 2 + offset] = line[i] / line[n - 1];
  };
  for (let k = 0; k < n; k++) { measure(k * n, 1, across, 0); measure(k, n, depth, 1); }
  return walk;
}

/**
 * Three running averages along each axis, close to a Gaussian. Distances measured on this softened surface agree
 * from one row to the next. Measured on the rock itself they do not, and the texture folds over itself beside every spire.
 */
function ease(ground, reach) {
  const n = GRID, width = 2 * reach + 1;
  let from = Float64Array.from(ground), to = new Float64Array(from.length);
  for (const [step, next] of [[1, n], [n, 1]]) for (let pass = 0; pass < 3; pass++) {
    for (let k = 0; k < n; k++) {
      const at = i => from[k * next + clamp(i, 0, n - 1) * step];
      let sum = 0;
      for (let i = -reach; i <= reach; i++) sum += at(i);
      for (let i = 0; i < n; i++) { to[k * next + i * step] = sum / width; sum += at(i + reach + 1) - at(i - reach); }
    }
    [from, to] = [to, from];
  }
  return from;
}

/** A small height map the clouds use to lap softly against the slopes. */
function lowland(ground) {
  const n = 128, data = new Uint8Array(n * n);
  for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
    const h = ground[Math.round(j / (n - 1) * (GRID - 1)) * GRID + Math.round(i / (n - 1) * (GRID - 1))];
    data[j * n + i] = clamp(h / FULL, 0, 1) * 255;
  }
  const made = new THREE.DataTexture(data, n, n, THREE.RedFormat);
  made.minFilter = made.magFilter = THREE.LinearFilter;
  made.needsUpdate = true;
  return made;
}
export const LOWLAND_FULL = FULL;

/** Height of the ground anywhere, in world units. */
export function heightAt(land, x, z) {
  const n = GRID, u = clamp((x / SIZE + 0.5) * (n - 1), 0, n - 1.001), v = clamp((z / SIZE + 0.5) * (n - 1), 0, n - 1.001);
  const i = u | 0, j = v | 0, a = u - i, b = v - j, q = j * n + i, g = land.ground;
  return mix(mix(g[q], g[q + 1], a), mix(g[q + n], g[q + n + 1], a), b);
}

/** A path from the valley to a summit. Milestones are stops along it. */
class Trail {
  constructor(points) {
    this.points = points;
    this.top = points[points.length - 1];
    this.length = [0];
    for (let i = 1; i < points.length; i++) {
      const [a, b] = [points[i - 1], points[i]];
      this.length.push(this.length[i - 1] + Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]));
    }
  }

  /** The point a given share of the way up, as [x, y, z]. */
  at(share) {
    const f = clamp(share, 0, 1) * (this.points.length - 1), i = Math.min(this.points.length - 2, f | 0);
    return this.points[i].map((value, k) => mix(value, this.points[i + 1][k], f - i));
  }

  /** Where `count` milestones belong: spread by height as much as by distance, the last on the summit. */
  stops(count) {
    const low = this.points[0][1], rise = this.top[1] - low, last = this.points.length - 1;
    return Array.from({ length: count }, (_, i) => {
      if (i === count - 1) return 1;
      const share = 0.16 + 0.84 * i / (count - 1), climbed = this.points.findIndex(p => p[1] >= low + rise * share);
      return 0.5 * climbed / last + 0.5 * (0.2 + 0.8 * share);
    });
  }
}
