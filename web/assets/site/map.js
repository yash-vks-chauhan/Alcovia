// A contour map of a student's mountain with the trails drawn on it. Switching student redraws the ground as it changes.

import { calm, clamp, mix } from '../ui/dom.js';
import { GRID, SIZE } from '../world/land.js';

const N = 110, WEST = -10.5, EAST = 10.5, NORTH = -6.6, SOUTH = 8.4;       // the part of the landscape worth mapping

const sample = land => {
  const out = new Float32Array(N * N);
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    const x = mix(WEST, EAST, i / (N - 1)), z = mix(NORTH, SOUTH, j / (N - 1));
    out[j * N + i] = land.ground[Math.round((z / SIZE + 0.5) * (GRID - 1)) * GRID + Math.round((x / SIZE + 0.5) * (GRID - 1))];
  }
  return out;
};

export function contourMap(canvas) {
  const pen = canvas.getContext('2d');
  let from = null, to = null, t = 1, frame = 0;

  /** @param {{land: object, stops: number[][], done: number[]}} place */
  function show(place) {
    const next = { heights: sample(place.land), place };
    from = to ? { heights: blend(), place: to.place } : next;
    to = next;
    t = calm || from === next ? 1 : 0;
    if (!frame) frame = requestAnimationFrame(tick);
  }
  const blend = () => to.heights.map((h, i) => mix(from.heights[i], h, smooth(t)));
  const smooth = x => x * x * (3 - 2 * x);
  function tick() {
    t = Math.min(1, t + 0.028);
    draw();
    frame = t < 1 ? requestAnimationFrame(tick) : 0;
  }

  function draw() {
    const ratio = Math.min(2, devicePixelRatio || 1), width = canvas.width = canvas.clientWidth * ratio, height = canvas.height = canvas.clientHeight * ratio;
    if (!width || !to) return;
    const ground = blend(), scale = Math.max(width / (EAST - WEST), height / (SOUTH - NORTH)) / ((N - 1) / (EAST - WEST)) , unit = (EAST - WEST) / (N - 1);
    const px = scale * ((N - 1) / (EAST - WEST)), left = width * 0.56 - (0 - WEST) * px, top = height * 0.48 - (-0.4 - NORTH) * px;
    const X = i => left + i * unit * px, Y = j => top + j * ((SOUTH - NORTH) / (N - 1)) * px;
    pen.lineCap = pen.lineJoin = 'round';
    for (let level = 1; level < 26; level++) {
      const at = level * 0.27, strong = level % 5 === 0;
      pen.beginPath();
      pen.strokeStyle = `rgb(19 20 22 / ${strong ? 0.5 : 0.10 + level * 0.008})`;
      pen.lineWidth = (strong ? 1.1 : 0.8) * ratio;
      for (let j = 0; j < N - 1; j++) for (let i = 0; i < N - 1; i++) {
        const q = j * N + i, a = ground[q] - at, b = ground[q + 1] - at, c = ground[q + N + 1] - at, d = ground[q + N] - at, cut = [];
        if (a * b < 0) cut.push(i + a / (a - b), j);
        if (b * c < 0) cut.push(i + 1, j + b / (b - c));
        if (d * c < 0) cut.push(i + d / (d - c), j + 1);
        if (a * d < 0) cut.push(i, j + a / (a - d));
        if (cut.length >= 4) { pen.moveTo(X(cut[0]), Y(cut[1])); pen.lineTo(X(cut[2]), Y(cut[3])); }
      }
      pen.stroke();
    }
    trails(from.place, 1 - smooth(clamp(t * 2.4, 0, 1)), px, left, top, ratio);
    trails(to.place, smooth(clamp(t * 2.4 - 1.4, 0, 1)), px, left, top, ratio);
  }

  function trails({ land, stops, done }, alpha, px, left, top, ratio) {
    if (alpha <= 0) return;
    const at = ([x, , z]) => [left + (x - WEST) * px, top + (z - NORTH) * px];
    pen.globalAlpha = alpha;
    land.trails.forEach((trail, g) => {
      const cut = done[g] ? Math.round(stops[g][done[g] - 1] * (trail.points.length - 1)) : 0;
      for (const [part, dash] of [[trail.points.slice(0, cut + 1), []], [trail.points.slice(cut), [0.1 * ratio, 6 * ratio]]]) {
        pen.beginPath();
        part.forEach((point, i) => pen[i ? 'lineTo' : 'moveTo'](...at(point)));
        pen.setLineDash(dash);
        pen.strokeStyle = '#131416';
        pen.lineWidth = 2.4 * ratio;
        pen.stroke();
      }
      pen.setLineDash([]);
      stops[g].forEach((share, i) => {
        pen.beginPath();
        pen.arc(...at(trail.at(share)), 4.6 * ratio, 0, 7);
        pen.fillStyle = i < done[g] ? '#131416' : '#fff';
        pen.fill();
        pen.lineWidth = 1.8 * ratio;
        pen.stroke();
      });
    });
    pen.globalAlpha = 1;
  }

  new ResizeObserver(() => { if (to && t >= 1) draw(); }).observe(canvas);
  return { show };
}
