// A tileable patch of broken rock, for relief that only shows up close.
// It takes a tenth of a second to make, so it is made a few milliseconds at a time: the page keeps drawing meanwhile,
// and the ground is simply smooth until the patch is ready.

import * as THREE from '../vendor/three.module.min.js';

/** Come back to `work` once the browser has had its turn. Unlike a timer, this is not slowed in a hidden tab. */
export function breath(work) {
  const line = new MessageChannel();
  line.port1.onmessage = () => { line.port1.close(); work(); };
  line.port2.postMessage(0);
}

export function grain(size = 512) {
  const data = new Uint8Array(size * size), height = new Float32Array(size * size);
  const made = new THREE.DataTexture(data, size, size, THREE.RedFormat);
  Object.assign(made, {
    wrapS: THREE.RepeatWrapping, wrapT: THREE.RepeatWrapping, generateMipmaps: true, anisotropy: 4,
    minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter, needsUpdate: true,
  });
  const dice = (x, y, salt) => {
    let h = Math.imul(x, 374761393) ^ Math.imul(y, 668265263) ^ Math.imul(salt, 1274126177);
    h = Math.imul(h ^ (h >>> 13), 1103515245);
    return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
  };
  const wrap = (i, n) => ((i % n) + n) % n;

  function* rows() {
    // Tilted blocks at three sizes: each pixel belongs to its nearest block, with a crack where two meet.
    for (const [cells, strength, salt] of [[7, 1, 1], [17, 0.55, 2], [41, 0.3, 3]]) {
      const px = new Float32Array(cells * cells), py = px.slice(), tx = px.slice(), ty = px.slice(), up = px.slice();
      for (let i = 0; i < cells * cells; i++) {
        const x = i % cells, y = (i / cells) | 0;
        px[i] = dice(x, y, salt); py[i] = dice(x, y, salt + 10);
        tx[i] = dice(x, y, salt + 20) - 0.5; ty[i] = dice(x, y, salt + 30) - 0.5; up[i] = dice(x, y, salt + 40) - 0.5;
      }
      for (let j = 0; j < size; j++) {
        for (let i = 0; i < size; i++) {
          const u = i / size * cells, v = j / size * cells, cx = Math.floor(u), cy = Math.floor(v);
          let best = 9, second = 9, face = 0;
          for (let b = -1; b <= 1; b++) for (let a = -1; a <= 1; a++) {
            const k = wrap(cy + b, cells) * cells + wrap(cx + a, cells), dx = cx + a + px[k] - u, dy = cy + b + py[k] - v, d = dx * dx + dy * dy;
            if (d < best) { second = best; best = d; face = up[k] + (dx * tx[k] + dy * ty[k]) * 2.4; } else if (d < second) second = d;
          }
          const crack = Math.min(1, (Math.sqrt(second) - Math.sqrt(best)) * 5);
          height[j * size + i] += strength * (face * 0.8 - (1 - crack) * 0.35);
        }
        yield;
      }
    }
    let low = Infinity, high = -Infinity;
    for (const h of height) { low = Math.min(low, h); high = Math.max(high, h); }
    for (let i = 0; i < data.length; i++) data[i] = (height[i] - low) / (high - low) * 255;
    made.needsUpdate = true;
  }
  const work = rows();
  const turn = () => { const until = performance.now() + 5; while (!work.next().done) if (performance.now() > until) { breath(turn); return; } };
  breath(turn);
  return made;
}
