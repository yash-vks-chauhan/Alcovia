// Lays a walkable trail up each peak and packs a landscape for the website. Last of three steps.
//
//   node trails.js <build> <land> [name]
//
// Reads <name>.u16, the 512 x 512 heights render.py lit, and writes <name>.json: those heights, the trails,
// and the mapping setting the browser must share with the render.

import fs from 'node:fs';
import path from 'node:path';

const SIZE = 24, FULL = 7, N = 512;       // as in land.js
const POINTS = 260;                       // along each trail

// Where each trail starts, then the places it should pass on its way to the summit, as [x, z].
// A student's trails leave from one base camp: one person, two goals.
const ROUTES = {
  north: [[[-0.9, 8.9], [1.6, 6.3], [-0.9, 4.0], [1.0, 1.9], [0.55, 0.2], [1.5, -0.6]], [[-0.9, 8.9], [-2.2, 6.0], [-4.9, 3.6], [-3.0, 1.2], [-4.75, -0.9]]],
  south: [[[0.6, 8.9], [-1.9, 6.7], [-0.3, 4.3], [-2.3, 2.2], [-1.9, 0.3], [-2.8, -1.2]], [[0.6, 8.9], [2.7, 6.6], [0.6, 4.2], [2.1, 2.0], [1.8, 0.2], [3.1, -0.8]]],
  west: [[[0.6, 8.9], [2.9, 6.7], [1.2, 4.3], [3.0, 2.2], [2.3, 0.3], [3.3, -1.4]], [[0.6, 8.9], [-1.9, 6.6], [-0.2, 4.4], [-2.3, 2.4], [-1.6, 0.6], [-2.4, -0.6]]],
  range: [[[-5.2, 7.9], [-6.9, 5.0], [-6.2, 2.2], [-6.0, 0.5]], [[-2.6, 8.1], [-2.1, 5.4], [-3.0, 2.8], [-2.4, 0.2]], [[0.2, 8.2], [0.8, 5.4], [-0.3, 2.9], [0.1, 0.6]], [[2.9, 8.1], [4.0, 5.4], [3.0, 2.8], [3.6, 0.2]], [[5.6, 7.9], [7.0, 5.2], [6.1, 2.6], [6.5, 0.5]]],
};
const SUMMITS = {
  north: [[2.7, -1.5], [-5.0, -2.5]], south: [[-3.7, -2.2], [4.3, -1.5]], west: [[3.9, -2.6], [-2.9, -1.4]],
  range: [[-6.8, -0.7], [-3.5, -2.6], [0, -1.2], [3.5, -2.7], [6.8, -0.9]],
};

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

function height(ground, x, z) {
  const u = clamp((x / SIZE + 0.5) * (N - 1), 0, N - 1.001), v = clamp((z / SIZE + 0.5) * (N - 1), 0, N - 1.001);
  const i = u | 0, j = v | 0, a = u - i, b = v - j, q = j * N + i;
  return (ground[q] * (1 - a) + ground[q + 1] * a) * (1 - b) + (ground[q + N] * (1 - a) + ground[q + N + 1] * a) * b;
}

function summit(ground, [x, z]) {
  let best = -1, top = [x, z];
  for (let a = -1.4; a <= 1.4; a += 0.04) for (let b = -1.4; b <= 1.4; b += 0.04) {
    const h = height(ground, x + a, z + b);
    if (h > best) { best = h; top = [x + a, z + b]; }
  }
  return top;
}

// Dijkstra over the ground: short is good, steep is bad, and the far side of a peak is out of sight.
function walk(ground, from, to, behind) {
  const m = 200, step = SIZE / (m - 1), world = k => (k / (m - 1) - 0.5) * SIZE, cell = w => Math.round((w / SIZE + 0.5) * (m - 1));
  const cost = new Float32Array(m * m).fill(1e9), prev = new Int32Array(m * m).fill(-1), heap = [];
  const push = item => { heap.push(item); for (let k = heap.length - 1; k > 0;) { const p = (k - 1) >> 1; if (heap[p][0] <= heap[k][0]) break; [heap[p], heap[k]] = [heap[k], heap[p]]; k = p; } };
  const pop = () => {
    const first = heap[0], last = heap.pop();
    if (heap.length) { heap[0] = last; for (let k = 0; ;) { let c = 2 * k + 1; if (c >= heap.length) break; if (c + 1 < heap.length && heap[c + 1][0] < heap[c][0]) c++; if (heap[k][0] <= heap[c][0]) break; [heap[k], heap[c]] = [heap[c], heap[k]]; k = c; } }
    return first;
  };
  const start = cell(from[1]) * m + cell(from[0]), goal = cell(to[1]) * m + cell(to[0]);
  cost[start] = 0;
  push([0, start]);
  while (heap.length) {
    const [c, q] = pop();
    if (c > cost[q]) continue;
    if (q === goal) break;
    const x = q % m, y = (q / m) | 0, h = height(ground, world(x), world(y));
    for (let a = -2; a <= 2; a++) for (let b = -2; b <= 2; b++) {
      const X = x + a, Y = y + b;
      if ((!a && !b) || X < 2 || Y < 2 || X > m - 3 || Y > m - 3) continue;
      const d = Math.hypot(a, b) * step, rise = Math.abs(height(ground, world(X), world(Y)) - h) / d, hidden = Math.max(0, behind - world(Y));
      const k = c + d * (1 + 2.4 * rise * rise + 14 * hidden), t = Y * m + X;
      if (k < cost[t]) { cost[t] = k; prev[t] = q; push([k, t]); }
    }
  }
  const line = [];
  for (let q = goal; q >= 0; q = prev[q]) line.unshift([world(q % m), world((q / m) | 0)]);
  return line;
}

function trail(ground, places, peak) {
  const top = summit(ground, peak), stops = [...places, top];
  let line = [];
  for (let i = 1; i < stops.length; i++) line.push(...walk(ground, stops[i - 1], stops[i], top[1] + 0.05).slice(i > 1 ? 1 : 0));
  line[line.length - 1] = top;
  for (let k = 0; k < 70; k++) line = line.map((p, i) => (i && i < line.length - 1 ? [0, 1].map(c => (line[i - 1][c] + 2 * p[c] + line[i + 1][c]) / 4) : p));

  const along = [0], out = [];
  for (let i = 1; i < line.length; i++) along.push(along[i - 1] + Math.hypot(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1], height(ground, ...line[i]) - height(ground, ...line[i - 1])));
  for (let k = 0, i = 1; k < POINTS; k++) {
    const l = along[along.length - 1] * k / (POINTS - 1);
    while (i < along.length - 1 && along[i] < l) i++;
    const t = (l - along[i - 1]) / (along[i] - along[i - 1] || 1);
    out.push([0, 1].map(c => line[i - 1][c] + (line[i][c] - line[i - 1][c]) * t));
  }

  // The line follows the slope and passes just over the steps and stones on it, so it never saws or kinks.
  const spread = (values, reach) => values.map((_, i) => {
    let sum = 0, weight = 0;
    for (let k = -3 * reach; k <= 3 * reach; k++) {
      const w = Math.exp(-k * k / (2 * reach * reach)), at = i + k, end = POINTS - 1;       // mirrored at the ends, so both stay put
      sum += w * (at < 0 ? 2 * values[0] - values[-at] : at > end ? 2 * values[end] - values[2 * end - at] : values[at]);
      weight += w;
    }
    return sum / weight;
  });
  const rock = out.map(p => height(ground, ...p)), slope = spread(rock, 7), bumps = rock.map((h, i) => h - slope[i]);
  const over = spread(bumps.map((_, i) => Math.max(...bumps.slice(Math.max(0, i - 4), i + 5))), 3);
  const settle = i => Math.min(1, (POINTS - 1 - i) / 14);                                  // and it touches down on the summit
  return out.map(([x, z], i) => [x, slope[i] + Math.max(bumps[i], over[i] * settle(i)) + 0.02 + 0.025 * settle(i), z].map(v => +v.toFixed(3)));
}

const [, , raw, land, only] = process.argv;
for (const name of Object.keys(ROUTES)) {
  if ((only && only !== name) || !fs.existsSync(path.join(raw, `${name}.u16`))) continue;
  const bytes = fs.readFileSync(path.join(raw, `${name}.u16`)), stored = new Uint16Array(bytes.buffer, bytes.byteOffset, N * N);
  const ground = Float32Array.from(stored, h => h * FULL / 65535), packed = Buffer.alloc(N * N * 2);
  // Row deltas, low bytes then high bytes: the same numbers, but they compress to a third of the size.
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    const q = j * N + i, delta = (stored[q] - (i ? stored[q - 1] : j ? stored[q - N] : 0)) & 65535;
    packed[q] = delta & 255;
    packed[q + N * N] = delta >> 8;
  }
  const trails = ROUTES[name].map((places, i) => trail(ground, places, SUMMITS[name][i]));
  const { soft } = JSON.parse(fs.readFileSync(path.join(raw, `${name}-baked.json`)));               // how render.py mapped the light
  fs.writeFileSync(path.join(land, `${name}.json`), JSON.stringify({ soft, trails, heights: packed.toString('base64') }));
  console.log(name, 'summits', trails.map(t => t[t.length - 1].join(', ')).join(' | '));
}
