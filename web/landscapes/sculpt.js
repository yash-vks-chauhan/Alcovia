// Sculpts the mountains: alpine form, erosion, then rock ledges. First of three steps.
//
//   node sculpt.js <build>          all landscapes
//   node sculpt.js <build> north    one landscape
//
// Writes <name>.f32, 1024 x 1024 heights. render.py then adds rock, snow and light, and trails.js lays the paths.

import fs from 'node:fs';
import path from 'node:path';

const SIZE = 24;          // world units along each side
const ROUGH = 512;        // grid for the overall form
const FINE = 1024;        // grid Blender lights

// ---------------------------------------------------------------- noise

function random(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function gradientNoise(seed) {
  const next = random(seed);
  const perm = new Uint8Array(512);
  const grad = [];
  for (let i = 0; i < 256; i++) {
    perm[i] = i;
    const angle = next() * Math.PI * 2;
    grad.push([Math.cos(angle), Math.sin(angle)]);
  }
  for (let i = 255; i > 0; i--) {
    const j = Math.floor(next() * (i + 1));
    [perm[i], perm[j]] = [perm[j], perm[i]];
  }
  for (let i = 0; i < 256; i++) perm[i + 256] = perm[i];
  const fade = t => t * t * t * (t * (t * 6 - 15) + 10);
  return (x, y) => {
    const X = Math.floor(x), Y = Math.floor(y), u = x - X, v = y - Y, xi = X & 255, yi = Y & 255;
    const dot = (ix, iy, dx, dy) => { const g = grad[perm[perm[xi + ix] + yi + iy]]; return g[0] * dx + g[1] * dy; };
    const a = dot(0, 0, u, v), b = dot(1, 0, u - 1, v), c = dot(0, 1, u, v - 1), d = dot(1, 1, u - 1, v - 1);
    const fu = fade(u), fv = fade(v), top = a + (b - a) * fu, low = c + (d - c) * fu;
    return 1.5 * (top + (low - top) * fv);
  };
}

function fbm(noise, x, y, octaves) {
  let sum = 0, amp = 0.5, f = 1;
  for (let i = 0; i < octaves; i++) { sum += amp * noise(x * f, y * f); amp *= 0.5; f *= 2.03; }
  return sum;
}

function ridged(noise, x, y, octaves) {
  let sum = 0, amp = 0.55, f = 1, weight = 1;
  for (let i = 0; i < octaves; i++) {
    let v = 1 - Math.abs(noise(x * f, y * f));
    v *= v * weight;
    weight = Math.min(1, Math.max(0, v * 1.9));
    sum += v * amp;
    amp *= 0.5;
    f *= 2.07;
  }
  return sum;
}

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const smooth = (a, b, v) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const blendMax = (a, b, k) => { const h = Math.max(k - Math.abs(a - b), 0) / k; return Math.max(a, b) + h * h * k * 0.25; };
const turn = a => Math.atan2(Math.sin(a), Math.cos(a));

// ---------------------------------------------------------------- form

// A peak is a star of aretes with concave faces between them; saddles join neighbouring peaks.
function form(def) {
  const n = ROUGH, rock = gradientNoise(def.seed), soft = gradientNoise(def.seed + 91), H = new Float32Array(n * n);
  for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
    const x = (i / (n - 1) - 0.5) * SIZE, z = (j / (n - 1) - 0.5) * SIZE;
    const wx = x + 0.85 * fbm(soft, x * 0.3, z * 0.3, 4), wz = z + 0.85 * fbm(soft, x * 0.3 + 40, z * 0.3 - 13, 4);
    let m = 0;
    def.peaks.forEach((p, k) => {
      const dx = wx - p.x, dz = wz - p.z, rho = Math.hypot(dx, dz), angle = Math.atan2(dz, dx);
      let arete = 0;
      for (const a of p.aretes) {
        const bend = 0.42 * fbm(soft, rho * 0.42 + a * 9, k * 7 + a, 3);
        arete = Math.max(arete, 1 - Math.abs(turn(angle - a - bend)) / 0.62);
      }
      const reach = p.r * (0.62 + 0.46 * smooth(0, 1, Math.max(0, arete)));
      const f = Math.max(0, 1 - rho / reach);
      m = blendMax(m, p.h * Math.pow(f, 1.22 + 0.22 * (1 - Math.max(0, arete))), 0.7);
    });
    for (const [a, b, sag, width] of def.saddles) {
      const A = def.peaks[a], B = def.peaks[b], ex = B.x - A.x, ez = B.z - A.z, t = clamp(((wx - A.x) * ex + (wz - A.z) * ez) / (ex * ex + ez * ez), 0, 1);
      const off = Math.hypot(wx - A.x - ex * t, wz - A.z - ez * t + 0.7 * fbm(soft, t * 5, a * 9 + 3, 3));
      const crest = (A.h + (B.h - A.h) * t) * (1 - sag * 4 * t * (1 - t));
      m = blendMax(m, crest * Math.pow(Math.max(0, 1 - off / width), 1.25), 0.8);
    }
    const broken = ridged(rock, wx * 0.34, wz * 0.34, 6);
    const back = smooth(-6, -10.5, z);
    const low = 0.22 + 0.6 * ridged(rock, wx * 0.21 + 7, wz * 0.21, 5) + 0.22 * fbm(soft, x * 0.5, z * 0.5, 4);
    H[j * n + i] = m * (0.66 + 0.52 * broken) + low * 0.5 + back * (0.9 + 2.5 * ridged(soft, x * 0.21 + 9, z * 0.21, 5)) * 0.82;
  }
  return H;
}

// ---------------------------------------------------------------- weather

// Rain: each drop runs downhill, cutting where it is fast and dropping sediment where it slows.
function rain(H, n, seed, drops, radius, limit) {
  const next = random(seed), brush = [], scale = n / SIZE / 6, before = H.slice();
  let total = 0;
  for (let y = -radius; y <= radius; y++) for (let x = -radius; x <= radius; x++) {
    const d = Math.hypot(x, y);
    if (d < radius) { brush.push([y * n + x, 1 - d / radius]); total += 1 - d / radius; }
  }
  brush.forEach(b => { b[1] /= total; });
  for (let i = 0; i < H.length; i++) H[i] *= scale;
  for (let d = 0; d < drops; d++) {
    let x = 4 + next() * (n - 9), y = 4 + next() * (n - 9), dx = 0, dy = 0, speed = 1, water = 1, load = 0;
    for (let life = 0; life < 48; life++) {
      const X = x | 0, Y = y | 0, u = x - X, v = y - Y, q = Y * n + X;
      const a = H[q], b = H[q + 1], c = H[q + n], e = H[q + n + 1];
      const gx = (b - a) * (1 - v) + (e - c) * v, gy = (c - a) * (1 - u) + (e - b) * u;
      const here = a * (1 - u) * (1 - v) + b * u * (1 - v) + c * (1 - u) * v + e * u * v;
      dx = dx * 0.06 - gx * 0.94;
      dy = dy * 0.06 - gy * 0.94;
      const len = Math.hypot(dx, dy);
      if (len < 1e-6) break;
      x += dx /= len;
      y += dy /= len;
      if (x < 4 || y < 4 || x > n - 5 || y > n - 5) break;
      const X2 = x | 0, Y2 = y | 0, s = x - X2, t = y - Y2, w = Y2 * n + X2;
      const fall = H[w] * (1 - s) * (1 - t) + H[w + 1] * s * (1 - t) + H[w + n] * (1 - s) * t + H[w + n + 1] * s * t - here;
      const room = Math.max(-fall * speed * water * 4, 0.01);
      if (load > room || fall > 0) {
        const put = fall > 0 ? Math.min(fall, load) : (load - room) * 0.28;
        load -= put;
        H[q] += put * (1 - u) * (1 - v);
        H[q + 1] += put * u * (1 - v);
        H[q + n] += put * (1 - u) * v;
        H[q + n + 1] += put * u * v;
      } else {
        const cut = Math.min((room - load) * 0.26, -fall);
        for (const [o, share] of brush) H[q + o] -= cut * share;
        load += cut;
      }
      speed = Math.sqrt(Math.max(0, speed * speed - fall * 4));
      water *= 0.985;
    }
  }
  for (let i = 0; i < H.length; i++) H[i] = clamp(H[i] / scale, before[i] - limit, before[i] + limit * 0.45);
}

// Gravity: anything steeper than the rock can hold slides down.
function settle(H, n, steps, steepest) {
  const most = steepest * SIZE / (n - 1), near = [1, -1, n, -n, n + 1, n - 1, -n + 1, -n - 1];
  for (let s = 0; s < steps; s++) for (let j = 1; j < n - 1; j++) for (let i = 1; i < n - 1; i++) {
    const q = j * n + i;
    let to = q, drop = 0;
    for (const o of near) {
      const d = (H[q] - H[q + o]) / (Math.abs(o) === n || Math.abs(o) === 1 ? 1 : 1.414);
      if (d > drop) { drop = d; to = q + o; }
    }
    if (drop > most) { const move = (drop - most) * 0.3; H[q] -= move; H[to] += move; }
  }
}

function soften(H, n, keep) {
  const c = H.slice(), side = (1 - keep) / 4;
  for (let j = 1; j < n - 1; j++) for (let i = 1; i < n - 1; i++) { const q = j * n + i; H[q] = c[q] * keep + (c[q - 1] + c[q + 1] + c[q - n] + c[q + n]) * side; }
}

function resample(H, n, m) {
  const cubic = (a, b, c, d, t) => b + 0.5 * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a)));
  const get = (i, j) => H[clamp(j, 0, n - 1) * n + clamp(i, 0, n - 1)], out = new Float32Array(m * m);
  for (let j = 0; j < m; j++) for (let i = 0; i < m; i++) {
    const u = i / (m - 1) * (n - 1), v = j / (m - 1) * (n - 1), a = u | 0, b = v | 0, t = u - a;
    const row = k => cubic(get(a - 1, b + k), get(a, b + k), get(a + 1, b + k), get(a + 2, b + k), t);
    out[j * m + i] = cubic(row(-1), row(0), row(1), row(2), v - b);
  }
  return out;
}

// Geology: tilted beds of harder rock stand out as ledges, and cliffs break along them.
function ledges(H, n, seed) {
  const wave = gradientNoise(seed + 211), chip = gradientNoise(seed + 407), from = H.slice(), k = (n - 1) / SIZE / 2;
  for (let j = 1; j < n - 1; j++) for (let i = 1; i < n - 1; i++) {
    const q = j * n + i, x = (i / (n - 1) - 0.5) * SIZE, z = (j / (n - 1) - 0.5) * SIZE;
    const slope = Math.hypot(from[q + 1] - from[q - 1], from[q + n] - from[q - n]) * k, steep = smooth(0.7, 1.5, slope) * smooth(0.8, 2, from[q]);
    if (!steep) { H[q] += 0.012 * fbm(chip, x * 3, z * 3, 4); continue; }
    const step = 0.34, bend = x * 0.16 - z * 0.09 + 0.55 * fbm(wave, x * 0.5, z * 0.5, 4);
    const bed = (from[q] + bend) / step, at = Math.floor(bed), f = bed - at;
    const hard = 0.35 + 0.65 * (Math.sin(at * 12.9898 + seed) * 43758.5453 % 1 + 1) % 1;     // every bed has its own hardness
    const cliff = (at + smooth(0.34, 0.92, f)) * step - bend;
    const shards = 0.2 * (ridged(chip, (x + 0.15 * fbm(wave, x * 2, z * 2, 3)) * 1.35, z * 1.35, 5) - 0.5);
    H[q] += steep * ((cliff - from[q]) * 0.95 * hard + shards + 0.03 * fbm(chip, x * 9, z * 9, 3));
  }
}

// ---------------------------------------------------------------- landscapes

const D = Math.PI / 180;
const LANDSCAPES = {
  north: { seed: 190, saddles: [[1, 0, 0.5, 3.2]], peaks: [
    { x: 2.7, z: -1.5, h: 7.3, r: 8.2, aretes: [8 * D, 96 * D, 178 * D, -84 * D] },
    { x: -5.0, z: -2.5, h: 5.4, r: 6.8, aretes: [20 * D, 112 * D, -160 * D, -70 * D] }] },
  south: { seed: 156, saddles: [[0, 1, 0.54, 3.0]], peaks: [
    { x: -3.7, z: -2.2, h: 5.9, r: 7.0, aretes: [-4 * D, 84 * D, 168 * D, -96 * D] },
    { x: 4.3, z: -1.5, h: 7.2, r: 8.0, aretes: [12 * D, 104 * D, -172 * D, -78 * D] }] },
  west: { seed: 88, saddles: [[0, 1, 0.46, 3.0]], peaks: [
    { x: 3.9, z: -2.6, h: 5.7, r: 6.9, aretes: [0, 78 * D, 170 * D, -92 * D] },
    { x: -2.9, z: -1.4, h: 7.3, r: 8.1, aretes: [18 * D, 100 * D, -166 * D, -80 * D] }] },
  range: { seed: 37, saddles: [[0, 1, 0.42, 2.4], [1, 2, 0.46, 2.4], [2, 3, 0.42, 2.4], [3, 4, 0.44, 2.4]], peaks: [
    { x: -6.8, z: -0.7, h: 5.3, r: 5.1, aretes: [10 * D, 100 * D, 190 * D, -80 * D] },
    { x: -3.5, z: -2.6, h: 6.5, r: 5.6, aretes: [-5 * D, 88 * D, 175 * D, -95 * D] },
    { x: 0, z: -1.2, h: 6.7, r: 5.6, aretes: [14 * D, 104 * D, -170 * D, -76 * D] },
    { x: 3.5, z: -2.7, h: 6.1, r: 5.4, aretes: [0, 82 * D, 168 * D, -90 * D] },
    { x: 6.8, z: -0.9, h: 5.2, r: 5.1, aretes: [8 * D, 96 * D, -176 * D, -84 * D] }] },
};

const [, , out, only] = process.argv;
fs.mkdirSync(out, { recursive: true });
for (const [name, def] of Object.entries(LANDSCAPES)) {
  if (only && only !== name) continue;
  const began = Date.now(), base = form(def);
  rain(base, ROUGH, def.seed + 7, 420000, 3, 0.75);
  settle(base, ROUGH, 90, 1.75);
  soften(base, ROUGH, 0.7);
  const fine = resample(base, ROUGH, FINE);
  ledges(fine, FINE, def.seed);
  rain(fine, FINE, def.seed + 5, 1100000, 2, 0.2);
  settle(fine, FINE, 8, 3.3);
  soften(fine, FINE, 0.8);
  fs.writeFileSync(path.join(out, name + '.f32'), Buffer.from(fine.buffer));
  let low = 1e9, high = -1e9;
  for (const h of fine) { low = Math.min(low, h); high = Math.max(high, h); }
  console.log(name, 'heights', low.toFixed(2), 'to', high.toFixed(2), `in ${((Date.now() - began) / 1000).toFixed(1)}s`);
}
