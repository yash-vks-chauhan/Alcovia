// One landscape that stays on screen. The site climbs it; the app lives on it.

import * as THREE from '../vendor/three.module.min.js';
import { calm, clamp, mix } from '../ui/dom.js';
import { GRID, LOWLAND_FULL, SIZE, heightAt, openLand } from './land.js';
import { breath, grain } from './grain.js';
import * as shaders from './shaders.js';

const damp = (from, to, rate, dt) => mix(from, to, 1 - Math.exp(-rate * dt));
const ease = t => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2);
const pause = () => new Promise(breath);

/** Where the camera looks (x, y, z), from how far (d) and which way (az, el), and how the air is. */
/** How much film grain the night keeps once the opening is over. */
const STOCK = 0.026;
const POSE = { x: 0, y: 3, z: -1, d: 17, az: 0, el: 0.1, sx: 0, sy: 0, fov: 30, cloud: 0.7, thick: 0, haze: 1, day: 0 };

export class World {
  /** @param {HTMLCanvasElement} canvas @param {{small?: boolean}} options */
  constructor(canvas, { small = false } = {}) {
    this.canvas = canvas;
    this.small = small;
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
    this.renderer.outputEncoding = THREE.LinearEncoding;
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(30, 1, 0.05, 90);
    this.pose = { ...POSE };
    this.goal = { ...POSE };
    this.pace = 2.4;
    this.orbit = { az: 0, el: 0, spin: 0, held: false };
    this.pointer = { x: 0, y: 0, easedX: 0, easedY: 0 };
    this.cursor = { at: new THREE.Vector3(), goal: new THREE.Vector3(), show: 0, goalShow: 0 };
    this.trails = new Map();
    this.cut = { value: new THREE.Vector2(-1, 0) };
    this.air = {
      uTime: { value: 0 }, uDay: { value: 0 }, uStock: { value: STOCK },
      uFog: { value: new THREE.Color(0.066, 0.072, 0.077) }, uPaper: { value: new THREE.Color(0.961, 0.965, 0.969) },
    };
    this.view = { value: new THREE.Vector2(1, 1) };
    this.ratio = { value: 1 };
    this.ratioCap = small ? 1.5 : 1.75;
    this.frames = [];
    this.dolly = 1;                 // the opening's push-in: the camera's distance, as a multiple of where the page puts it
    this.shy = false;               // true while the cursor should light nothing
    this.stock = STOCK;
  }

  /** Film grain belongs to the page's night scenes. The app keeps a clean picture. */
  film(on) { this.air.uStock.value = on ? STOCK : 0; }

  async open(name) {
    // Built a piece at a time, with room between for the page to draw, so that whatever is moving on screen keeps moving.
    this.land = await openLand(name, this.small);
    await pause();
    this.#ground();
    await pause();
    this.#sky();
    this.#clouds();
    this.#particles();
    this.#showTrails(this.land);
    for (const part of this.scene.children) { await pause(); this.renderer.compile(part, this.camera); }       // one shader at a time, not all in the first frame
    for (const map of [this.land.light, this.land.snow, this.land.low]) { await pause(); this.renderer.initTexture(map); }
    this.resize();
  }

  // ------------------------------------------------------------ scene

  #material(shader, uniforms, options = {}) {
    return new THREE.ShaderMaterial({ vertexShader: shader.vertex, fragmentShader: shader.fragment, uniforms: { ...this.air, ...uniforms }, ...options });
  }

  #ground() {
    const step = this.small ? 2 : 1, n = Math.floor((GRID - 1) / step) + 1;
    const place = new Float32Array(n * n * 3), index = new Uint32Array((n - 1) ** 2 * 6);
    for (let j = 0, q = 0; j < n; j++) for (let i = 0; i < n; i++, q += 3) {
      place[q] = (i * step / (GRID - 1) - 0.5) * SIZE;
      place[q + 2] = (j * step / (GRID - 1) - 0.5) * SIZE;
    }
    for (let j = 0, q = 0; j < n - 1; j++) for (let i = 0; i < n - 1; i++) {
      const a = j * n + i;
      index.set([a, a + n, a + 1, a + 1, a + n, a + n + 1], q);
      q += 6;
    }
    const geometry = new THREE.BufferGeometry(), slot = (name, size) => {
      const attribute = new THREE.BufferAttribute(new Float32Array(n * n * size), size);
      geometry.setAttribute(name, attribute);
      return attribute;
    };
    geometry.setAttribute('position', new THREE.BufferAttribute(place, 3));
    geometry.setIndex(new THREE.BufferAttribute(index, 1));
    geometry.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 40);
    this.mesh = { n, step, A: {}, B: {} };
    for (const side of ['A', 'B']) Object.assign(this.mesh[side], { height: slot(`aHeight${side}`, 1), walk: slot(`aWalk${side}`, 2), slope: slot(`aSlope${side}`, 2) });
    this.surface = this.#material(shaders.ground, {
      uMix: { value: 0 }, uSize: { value: SIZE }, uGrain: { value: grain(this.small ? 256 : 512) }, uClose: { value: 1 },
      uLightA: { value: null }, uLightB: { value: null }, uSnowA: { value: null }, uSnowB: { value: null },
      uReveal: { value: 1 }, uSurvey: { value: 1 }, uHaze: { value: 1 }, uCursor: { value: new THREE.Vector3() },
    });
    this.#lay(this.land, 'A');
    this.#lay(this.land, 'B');
    this.scene.add(new THREE.Mesh(geometry, this.surface));
  }

  /** Put a landscape into one of the two slots the ground can blend between. */
  #lay(land, side) {
    const { n, step } = this.mesh, { height, walk, slope } = this.mesh[side], g = land.ground, per = (GRID - 1) / SIZE / 2;
    for (let j = 0, q = 0; j < n; j++) for (let i = 0; i < n; i++, q++) {
      const x = i * step, y = j * step, k = y * GRID + x;
      height.array[q] = g[k];
      walk.array[q * 2] = land.walk[k * 2];
      walk.array[q * 2 + 1] = land.walk[k * 2 + 1];
      slope.array[q * 2] = (g[y * GRID + Math.min(GRID - 1, x + 1)] - g[y * GRID + Math.max(0, x - 1)]) * per;
      slope.array[q * 2 + 1] = (g[Math.min(GRID - 1, y + 1) * GRID + x] - g[Math.max(0, y - 1) * GRID + x]) * per;
    }
    for (const attribute of [height, walk, slope]) attribute.needsUpdate = true;
    this.surface.uniforms[`uLight${side}`].value = land.light;
    this.surface.uniforms[`uSnow${side}`].value = land.snow;
    this.cloudLayers?.forEach(layer => { layer.material.uniforms[`uLow${side}`].value = land.low; });
  }

  #sky() {
    const shared = { uView: this.view, uTilt: { value: 0 }, uRatio: this.ratio };
    this.heavens = this.#material(shaders.sky, shared, { depthTest: false, depthWrite: false });
    const dome = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), this.heavens);
    dome.frustumCulled = false;
    dome.renderOrder = -10;
    this.scene.add(dome);
    const plain = new THREE.Mesh(new THREE.CircleGeometry(80, 48), this.#material(shaders.plain, shared));
    plain.rotation.x = -Math.PI / 2;
    plain.position.y = -0.04;
    plain.renderOrder = -9;
    this.scene.add(plain);
  }

  #clouds() {
    const count = this.small ? 2 : 4;
    this.cloudLayers = Array.from({ length: count }, (_, i) => {
      const layer = new THREE.Mesh(new THREE.PlaneGeometry(46, 46), this.#material(shaders.cloud, {
        uLowA: { value: this.land.low }, uLowB: { value: this.land.low }, uMix: { value: 0 }, uLayer: { value: i / count },
        uSize: { value: SIZE }, uFull: { value: LOWLAND_FULL }, uAmount: { value: 1 }, uThick: { value: 0 },
      }, { transparent: true, depthWrite: false, side: THREE.DoubleSide }));
      layer.rotation.x = -Math.PI / 2;
      layer.renderOrder = 2 + i;
      this.scene.add(layer);
      return layer;
    });
  }

  #particles() {
    const cloud = (count, seeds, shader, uniforms, order) => {
      const geometry = new THREE.BufferGeometry(), random = length => Float32Array.from({ length }, Math.random);
      geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(count * 3), 3));
      geometry.setAttribute('aSeed', new THREE.BufferAttribute(random(count * seeds), seeds));
      const points = new THREE.Points(geometry, this.#material(shader, { uPixel: this.ratio, ...uniforms }, { transparent: true, depthWrite: false }));
      points.frustumCulled = false;
      points.renderOrder = order;
      this.scene.add(points);
      return points;
    };
    this.flakes = cloud(this.small ? 160 : 420, 1, shaders.flakes, { uEye: { value: this.camera.position } }, 9);
    this.flakes.geometry.attributes.position.array.forEach((_, i, all) => { all[i] = Math.random() * (i % 3 === 1 ? 8 : 14); });
    this.spindrift = cloud(this.small ? 420 : 1300, 4, shaders.spindrift, { uShow: { value: 1 } }, 5);
    this.#windOff(this.land);
  }

  #windOff(land) {
    const place = this.spindrift.geometry.attributes.position, tops = land.trails.map(trail => trail.top);
    for (let i = 0; i < place.count; i++) {
      const [tx, , tz] = tops[i % tops.length], x = tx + (Math.random() - 0.5) * 0.8, z = tz + (Math.random() - 0.5) * 0.3;
      place.setXYZ(i, x, heightAt(land, x, z) + 0.02, z);
    }
    place.needsUpdate = true;
  }

  // ------------------------------------------------------------ trails

  #showTrails(land) {
    if (!this.trails.has(land.name)) {
      const group = new THREE.Group(), lines = land.trails.map(trail => {
        const geometry = ribbon(trail), shared = { uDone: { value: 0 }, uDrawn: { value: 1 }, uHot: { value: 0 }, uShow: { value: 0 } };
        for (const ghost of [1, 0]) {                               // once faintly through the rock, once properly
          const line = new THREE.Mesh(geometry, this.#material(shaders.trail, {
            ...shared, uGhost: { value: ghost }, uView: this.view, uRatio: this.ratio, uWidth: { value: 34 }, uCut: this.cut, uHaze: this.surface.uniforms.uHaze,
          }, { transparent: true, premultipliedAlpha: true, depthWrite: false, depthTest: !ghost, side: THREE.DoubleSide }));
          line.frustumCulled = false;
          line.renderOrder = 7 - ghost;
          group.add(line);
        }
        return { ...shared, goal: 1 };
      });
      this.scene.add(group);
      this.trails.set(land.name, { group, lines, show: 0 });
    }
    this.trails.get(land.name).show = 0;
  }

  /** How far up each trail the student has climbed, as shares from 0 to 1. `null` hides a trail. */
  climb(shares) {
    this.trails.get(this.land.name).lines.forEach((line, i) => {
      line.goal = shares[i] == null ? 0 : 1;
      line.uDone.value = shares[i] ?? 0;
    });
  }
  line(i) { return this.trails.get(this.land.name).lines[i]; }

  /** Fade the trails out just above `y`, where text begins. Without it they run on to the edge of the screen. */
  clear(y = Infinity) {
    const { y: height } = this.view.value, from = 1 - y / height;
    this.cut.value.set(...(from > 0.001 ? [from + 12 / height, from + 84 / height] : [-1, 0]));
  }

  /** Brighten one trail and let the others recede. Without a number, all are equal again. */
  favour(index) {
    this.trails.get(this.land.name).lines.forEach((line, i) => {
      line.uHot.value = i === index ? 1 : 0;
      line.share = index === undefined || i === index ? 1 : 0.22;
    });
  }

  // ------------------------------------------------------------ moving between landscapes

  /** Turn the ground into another landscape. */
  async become(name) {
    const land = await openLand(name, this.small);
    if (land === this.land) return;
    if (this.turning) this.#arrive();
    this.#lay(land, 'B');
    this.land = land;
    this.#windOff(land);
    this.#showTrails(land);
    this.turning = { t: calm ? 1 : 0, seconds: 1.5 };
    this.wake();
  }
  #arrive() {
    this.turning = null;
    this.#lay(this.land, 'A');
    this.#mix(0);
  }
  #mix(value) {
    this.surface.uniforms.uMix.value = value;
    this.cloudLayers.forEach(layer => { layer.material.uniforms.uMix.value = value; });
  }

  // ------------------------------------------------------------ camera

  look(pose, pace = 2) { Object.assign(this.goal, pose); this.pace = pace; this.wake(); }
  jump() { Object.assign(this.pose, this.goal); this.#place(); }
  level() { this.orbit.az = this.orbit.el = this.orbit.spin = 0; }

  #place() {
    const { pose, camera, orbit, pointer } = this, { x: width, y: height } = this.view.value;
    const az = pose.az + orbit.az + pointer.easedX * 0.045, el = clamp(pose.el + orbit.el - pointer.easedY * 0.022, 0.02, 1.3), at = camera.position, d = pose.d * this.dolly;
    at.set(pose.x + Math.sin(az) * Math.cos(el) * d, pose.y + Math.sin(el) * d, pose.z + Math.cos(az) * Math.cos(el) * d);
    if (Math.abs(at.x) < SIZE / 2 && Math.abs(at.z) < SIZE / 2) at.y = Math.max(at.y, heightAt(this.land, at.x, at.z) + 0.28);
    camera.lookAt(pose.x, pose.y, pose.z);
    camera.fov = pose.fov;
    camera.aspect = width / height;
    camera.setViewOffset(width, height, -pose.sx * width, pose.sy * height, width, height);
    camera.updateMatrixWorld();
  }

  resize() {
    const { width, height } = this.canvas.parentElement.getBoundingClientRect();
    this.ratio.value = Math.min(devicePixelRatio || 1, this.ratioCap);
    this.renderer.setPixelRatio(this.ratio.value);
    this.renderer.setSize(Math.max(1, width), Math.max(1, height), false);
    this.view.value.set(Math.max(1, width), Math.max(1, height));
    this.wake();
  }

  /** Where a point lands on screen, and whether a ridge hides it. */
  project([x, y, z]) {
    const p = new THREE.Vector3(x, y, z).project(this.camera), { x: width, y: height } = this.view.value, eye = this.camera.position;
    let hidden = p.z > 1;
    for (let i = 2; i < 26 && !hidden; i++) {
      const t = i / 27, sx = mix(x, eye.x, t), sz = mix(z, eye.z, t);
      hidden = Math.abs(sx) < SIZE / 2 && Math.abs(sz) < SIZE / 2 && heightAt(this.land, sx, sz) > mix(y, eye.y, t) + 0.24;
    }
    return { x: (p.x + 1) / 2 * width, y: (1 - p.y) / 2 * height, hidden };
  }

  /** Light the contour lines under the mouse. */
  point(clientX, clientY, over) {
    this.pointer.x = clientX / innerWidth * 2 - 1;
    this.pointer.y = clientY / innerHeight * 2 - 1;
    this.cursor.goalShow = over ? 1 : 0;
    if (!over) return;
    const box = this.canvas.getBoundingClientRect(), eye = this.camera.position;
    const ray = new THREE.Vector3((clientX - box.left) / box.width * 2 - 1, 1 - (clientY - box.top) / box.height * 2, 0.5).unproject(this.camera).sub(eye).normalize();
    for (let t = 1; t < 34; t += 0.12) {
      const x = eye.x + ray.x * t, y = eye.y + ray.y * t, z = eye.z + ray.z * t;
      if (Math.abs(x) < 11.5 && Math.abs(z) < 11.5 && y < heightAt(this.land, x, z)) { this.cursor.goal.set(x, y, z); return; }
    }
    this.cursor.goalShow = 0;
  }

  // ------------------------------------------------------------ the loop

  wake() { if (!this.running && !this.asleep) { this.running = true; this.last = performance.now(); requestAnimationFrame(now => this.#tick(now)); } }
  /** Stop drawing while nothing of the landscape can be seen. */
  sleep(asleep) { this.asleep = asleep; if (!asleep) this.wake(); }

  #tick(now) {
    if (this.asleep) { this.running = false; return; }
    const passed = (now - this.last) / 1000, dt = clamp(passed, 0.001, 0.05), { pose, goal, orbit, pointer, cursor } = this;
    this.last = now;
    if (!calm) this.air.uTime.value += dt;
    for (const key in goal) pose[key] = calm ? goal[key] : damp(pose[key], goal[key], this.pace, dt);
    pointer.easedX = calm ? 0 : damp(pointer.easedX, pointer.x, 3, dt);
    pointer.easedY = calm ? 0 : damp(pointer.easedY, pointer.y, 3, dt);
    if (!orbit.held) { orbit.az = clamp(orbit.az + orbit.spin * dt, -1.1, 1.1); orbit.spin = damp(orbit.spin, 0, 3.2, dt); }
    cursor.at.lerp(cursor.goal, 1 - Math.exp(-7 * dt));
    cursor.show = damp(cursor.show, this.shy ? 0 : cursor.goalShow, 5, dt);
    this.surface.uniforms.uCursor.value.set(cursor.at.x, cursor.show, cursor.at.z);

    if (this.turning) {
      this.turning.t = Math.min(1, this.turning.t + dt / this.turning.seconds);
      this.#mix(ease(this.turning.t));
      if (this.turning.t === 1) this.#arrive();
    }
    for (const [name, set] of this.trails) {
      const here = name === this.land.name && !this.turning;
      set.show = calm ? +here : damp(set.show, +here, here ? 2.4 : 9, dt);
      set.group.visible = set.show > 0.01;
      set.lines.forEach(line => { const aim = line.goal * (line.share ?? 1); line.uShow.value = set.show * (line.shown = calm ? aim : damp(line.shown ?? aim, aim, 4, dt)); });
    }
    this.air.uDay.value = pose.day;
    this.surface.uniforms.uHaze.value = pose.haze;
    this.spindrift.material.uniforms.uShow.value = damp(this.spindrift.material.uniforms.uShow.value, this.turning ? 0 : 1, this.turning ? 12 : 1.2, dt);
    this.#place();
    this.heavens.uniforms.uTilt.value = clamp((this.camera.position.y - pose.y) * -0.02, -0.2, 0.2);
    this.cloudLayers.forEach((layer, i) => {
      layer.position.y = pose.cloud + i * 0.16;
      layer.material.uniforms.uAmount.value = clamp(pose.cloud / 0.5, 0, 1);
      layer.material.uniforms.uThick.value = pose.thick;
    });
    this.renderer.render(this.scene, this.camera);
    this.onframe?.();
    this.#keepUp(passed);
    if (calm && !this.turning) { this.running = false; return; }          // a still picture until something changes
    requestAnimationFrame(next => this.#tick(next));
  }

  /** Draw fewer pixels if this machine cannot hold a smooth rate. */
  #keepUp(passed) {
    if (passed > 0.2 || this.frames.push(passed) < 90) return;
    const average = this.frames.reduce((a, b) => a + b) / this.frames.length;
    this.frames = [];
    if (average > 0.027 && this.ratioCap > 0.8) {
      this.ratioCap = Math.max(0.8, this.ratio.value * 0.75);
      if (average > 0.045) this.surface.uniforms.uClose.value = 0;
      this.resize();
    }
  }
}

/** A strip two vertices wide that the trail shader keeps at a constant width on screen. */
function ribbon(trail) {
  const points = trail.points, n = points.length, total = trail.length[n - 1], list = { position: [], aBefore: [], aAfter: [], aSide: [], aShare: [], aLength: [] }, index = [];
  points.forEach((point, i) => {
    for (const side of [-1, 1]) {
      list.position.push(...point);
      list.aBefore.push(...points[Math.max(0, i - 5)]);
      list.aAfter.push(...points[Math.min(n - 1, i + 5)]);
      list.aSide.push(side);
      list.aShare.push(i / (n - 1));
      list.aLength.push(trail.length[i]);
    }
    if (i < n - 1) index.push(i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 1, i * 2 + 3, i * 2 + 2);
  });
  const geometry = new THREE.BufferGeometry();
  for (const [name, values] of Object.entries(list)) geometry.setAttribute(name, new THREE.Float32BufferAttribute(values, values.length / (n * 2)));
  geometry.setIndex(index);
  return geometry;
}
