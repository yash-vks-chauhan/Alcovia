// GLSL for the landscape. Everything is drawn in one key of grey.

const noise = /* glsl */`
  float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * vec3(.1031, .1030, .0973)); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
  float value(vec2 p) {
    vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
  }
  float fbm(vec2 p) { float s = 0., a = .5; for (int i = 0; i < 5; i++) { s += a * value(p); p = mat2(1.6, 1.2, -1.2, 1.6) * p; a *= .5; } return s; }`;

// The whole scene can dissolve into daylight (uDay), the far distance first.
const daylight = /* glsl */`
  uniform float uTime, uDay, uStock; uniform vec3 uFog, uPaper;
  vec3 finish(vec3 c, float far) {
    float w = clamp(uDay * 1.7 - (1. - far) * .7, 0., 1.);
    w = w * w * (3. - 2. * w);
    c = mix(c, uPaper, w);
    c += (hash(gl_FragCoord.xy + fract(uTime)) - .5) / 90.;            // fine grain, so dark gradients never band
    // By night the picture is on film: coarser grain that never sits still, heaviest while the opening is held (uStock).
    return c + (hash(floor(gl_FragCoord.xy / 1.4) + fract(uTime * 7.31) * vec2(311., 173.)) - .5) * uStock * (1. - w);
  }`;

export const ground = {
  vertex: /* glsl */`
    attribute float aHeightA, aHeightB; attribute vec2 aWalkA, aWalkB, aSlopeA, aSlopeB;
    uniform float uMix, uSize;
    varying vec3 vPlace; varying vec2 vWalkA, vWalkB, vMap, vSlope; varying float vFar, vTurn;
    void main() {
      vTurn = smoothstep(0., 1., clamp(uMix * 1.6 - length(position.xz) * .03, 0., 1.));
      vec3 p = vec3(position.x, mix(aHeightA, aHeightB, vTurn), position.z);
      vPlace = p; vWalkA = aWalkA; vWalkB = aWalkB; vMap = position.xz / uSize + .5; vSlope = mix(aSlopeA, aSlopeB, vTurn);
      vec4 v = viewMatrix * vec4(p, 1.); vFar = -v.z; gl_Position = projectionMatrix * v;
    }`,
  fragment: /* glsl */`
    precision highp float; ${noise} ${daylight}
    uniform sampler2D uLightA, uLightB, uSnowA, uSnowB, uGrain;
    uniform float uReveal, uSurvey, uHaze, uClose; uniform vec3 uCursor;
    varying vec3 vPlace; varying vec2 vWalkA, vWalkB, vMap, vSlope; varying float vFar, vTurn;

    float relief(vec3 p, vec3 w) { return texture2D(uGrain, p.zy).r * w.x + texture2D(uGrain, p.xz).r * w.y + texture2D(uGrain, p.xy).r * w.z; }
    float contour(float h, float gap, float w) { float f = h / gap, d = abs(fract(f - .5) - .5) / max(fwidth(f), 1e-4); return 1. - smoothstep(w - .5, w + .7, d); }

    void main() {
      float light = mix(texture2D(uLightA, vWalkA).r, texture2D(uLightB, vWalkB).r, vTurn);
      float snow = mix(texture2D(uSnowA, vMap).r, texture2D(uSnowB, vMap).r, vTurn);

      // Up close, add the small relief a baked map is too coarse to hold, lit from the same sun.
      float near = (1. - smoothstep(4., 15., vFar)) * uClose;
      if (near > .01) {
        vec3 n = normalize(vec3(-vSlope.x, 1., -vSlope.y)), w = pow(abs(n), vec3(4.)); w /= w.x + w.y + w.z;
        vec3 sun = vec3(-.865, .448, .211), p = vPlace * .85, q = vPlace * 3.1 + .37;
        float lift = relief(p - sun * .014, w) - relief(p + sun * .014, w) + .7 * (relief(q - sun * .02, w) - relief(q + sun * .02, w));
        float bare = 1. - smoothstep(.35, .8, snow) * smoothstep(.30, .62, light);
        light *= 1. + near * lift * mix(.22, 1.9, bare);
        light *= 1. + near * (1. - bare) * (value(vec2(dot(vPlace.xz, vec2(.8, .6)) * 24. + fbm(vPlace.xz * 3.) * 7., dot(vPlace.xz, vec2(-.6, .8)) * 5.)) - .5) * .07;
      }

      // Cloud shadows drift across the range.
      light *= mix(.80, 1.22, smoothstep(.32, .60, fbm(vPlace.xz * .17 + vec2(uTime * .018, uTime * .006))));
      light = light < .66 ? light : .66 + .30 * (1. - exp(-(light - .66) / .30));

      // Contour lines belong to the cursor and to the opening, when the map becomes a mountain.
      float lines = max(contour(vPlace.y, .16, .35) * .55, contour(vPlace.y, .8, .8)) * (1. - smoothstep(9., 24., vFar));
      float hand = exp(-pow(distance(vPlace.xz, uCursor.xz) / 1.3, 2.)) * uCursor.y;
      vec3 c = vec3(light * .985, light, light * 1.012);
      c = mix(c, vec3(.94, .96, .98), lines * hand * .62 * (1. - smoothstep(.45, .8, light)));
      c *= 1. - lines * hand * .40 * smoothstep(.45, .8, light);
      if (uReveal < 1.) {
        float drawn = lines * (.4 + .6 * smoothstep(0., 4.5, vPlace.y));
        vec3 draft = vec3(.035, .039, .042) + drawn * vec3(.50, .53, .55) + light * .09 + drawn * hand * .34;
        float edge = uReveal * 8.6 - 1. - (fbm(vPlace.xz * 2.4) - .5) * 1.2;
        c = mix(draft, c, smoothstep(edge + .14, edge - .14, vPlace.y));
        c += exp(-pow((vPlace.y - edge) / .07, 2.)) * .45;
      }

      float far = 1. - exp(-pow(max(vFar - 5., 0.) * .05 * uHaze, 1.7));
      float rim = smoothstep(8.8, 11.8, max(abs(vPlace.x), abs(vPlace.z)));
      float mist = (1. - smoothstep(.1, 1.7, vPlace.y)) * smoothstep(6., 18., vFar) * .5;
      float fog = clamp(max(max(far, rim), mist), 0., 1.);
      c = mix(c, uFog, fog);
      // Before the map there is only a shape against the stars. The survey climbs from the valley with a faint line of light (uSurvey).
      if (uSurvey < 1.) {
        float high = vPlace.y + (fbm(vPlace.xz * 2.4) - .5) * 1.2, top = uSurvey * 9.8 - 1.7, seen = smoothstep(top + .3, top - .3, high);
        c = mix(mix(vec3(.040, .044, .048), min(c, vec3(.068)), .8), c, seen) + exp(-pow((high - top) / .12, 2.)) * .16 * (1. - fog);
      }
      gl_FragColor = vec4(finish(c, fog), 1.);
    }`,
};

// The sky without its stars: fading fog, and the last light low on the left.
const heaven = /* glsl */`
  uniform vec2 uView; uniform float uTilt;
  vec3 heaven(vec2 at) {
    vec2 g = (at - vec2(.14, .58)) * vec2(uView.x / uView.y * .58, 1.);
    return mix(uFog, vec3(.028, .031, .034), smoothstep(.40, 1.05, at.y + uTilt)) + vec3(.135, .142, .148) * exp(-dot(g, g) * 4.6);
  }`;

// Level ground beyond the landscape, so the valley has no edge. Far away it is the colour of the sky behind it.
export const plain = {
  vertex: 'varying vec3 vPlace; void main() { vec4 p = modelMatrix * vec4(position, 1.); vPlace = p.xyz; gl_Position = projectionMatrix * viewMatrix * p; }',
  fragment: /* glsl */`
    precision highp float; ${noise} ${daylight} ${heaven}
    uniform float uRatio; varying vec3 vPlace;
    void main() { gl_FragColor = vec4(finish(mix(uFog, heaven(gl_FragCoord.xy / (uView * uRatio)), smoothstep(13., 36., length(vPlace.xz))), 1.), 1.); }`,
};

export const sky = {
  vertex: 'varying vec2 vAt; void main() { vAt = uv; gl_Position = vec4(position.xy, 1., 1.); }',
  fragment: /* glsl */`
    precision highp float; ${noise} ${daylight} ${heaven}
    varying vec2 vAt;
    float stars(vec2 p, float size, float share) {
      vec2 cell = floor(p / size), at = (vec2(hash(cell + 7.1), hash(cell + 3.7)) * .8 + .1) * size;
      float there = step(hash(cell), share), bright = pow(hash(cell + 11.3), 5.);
      float d = length(p - cell * size - at), r = .55 + .75 * bright;
      return there * smoothstep(r, r * .25, d) * (.10 + .80 * bright) * (.85 + .15 * sin(uTime * (.6 + bright) + hash(cell) * 90.));
    }
    void main() {
      float y = vAt.y + uTilt, aspect = uView.x / uView.y;
      vec3 c = heaven(vAt);
      float band = exp(-pow((vAt.y - .30 - vAt.x * .62) / .17, 2.));
      c += band * .030 * (fbm(vec2(vAt.x * aspect * 3., vAt.y * 4.)) + .2) * smoothstep(.45, .9, y);   // a trace of the Milky Way
      vec2 p = vAt * uView;                                                                           // in CSS pixels, so stars stay small
      c += (stars(p, 46., .34) + stars(p + 300., 24., .20 + .22 * band) * .55) * smoothstep(.48, .92, y);
      gl_FragColor = vec4(finish(c, 1.), 1.);
    }`,
};

export const cloud = {
  vertex: 'varying vec3 vPlace; varying float vFar; void main() { vec4 p = modelMatrix * vec4(position, 1.); vPlace = p.xyz; vec4 v = viewMatrix * p; vFar = -v.z; gl_Position = projectionMatrix * v; }',
  fragment: /* glsl */`
    precision highp float; ${noise} ${daylight}
    uniform sampler2D uLowA, uLowB; uniform float uMix, uLayer, uSize, uFull, uAmount, uThick; varying vec3 vPlace; varying float vFar;
    void main() {
      vec2 at = vPlace.xz / uSize + .5;
      float inside = step(0., at.x) * step(at.x, 1.) * step(0., at.y) * step(at.y, 1.);
      float ground = mix(texture2D(uLowA, at).r, texture2D(uLowB, at).r, uMix) * uFull * inside;
      vec2 p = vPlace.xz * .2 + vec2(uTime * .014, uTime * .005) + uLayer * 3.7;
      float d = fbm(p + fbm(p * 1.7 + uTime * .009) * .9);
      float a = smoothstep(.36 + uLayer * .2 - uThick * .36, .80 - uThick * .2, d) * smoothstep(0., .8, vPlace.y - ground);
      a *= smoothstep(3., 9., vFar) * (1. - smoothstep(11., 22., length(vPlace.xz)));
      float lit = .09 + uThick * .16 + .30 * smoothstep(.4, .85, d) + .10 * uLayer + .12 * smoothstep(4., -9., vPlace.x);
      vec3 c = mix(vec3(lit * .97, lit, lit * 1.02), uFog * 1.5, smoothstep(10., 27., vFar) * .8);
      gl_FragColor = vec4(finish(c, .75), a * (.58 + .38 * uThick) * uAmount);
    }`,
};

export const flakes = {
  vertex: /* glsl */`
    uniform float uTime, uPixel; uniform vec3 uEye; attribute float aSeed; varying float vShow;
    void main() {
      vec3 box = vec3(14., 8., 14.), p = position + vec3(uTime * (.18 + aSeed * .2), -uTime * (.12 + aSeed * .16), sin(uTime * .4 + aSeed * 30.) * .3);
      p = mod(p - uEye + box * .5, box) - box * .5 + uEye;
      vec4 v = viewMatrix * vec4(p, 1.); float d = -v.z;
      vShow = smoothstep(1.6, 3., d) * (1. - smoothstep(6., 10., d)) * (.15 + .45 * aSeed);
      gl_PointSize = uPixel * (.9 + aSeed * 1.1) * (5. / max(d, 1.6)); gl_Position = projectionMatrix * v;
    }`,
  fragment: 'precision mediump float; uniform float uDay; varying float vShow; void main() { float d = length(gl_PointCoord - .5); gl_FragColor = vec4(vec3(.96), vShow * smoothstep(.5, .1, d) * (1. - uDay)); }',
};

// Snow torn off the summits by the wind.
export const spindrift = {
  vertex: /* glsl */`
    uniform float uTime, uPixel, uShow; attribute vec4 aSeed; varying float vShow;
    void main() {
      float gust = .5 + .5 * sin(uTime * .33 + position.x * 2.1 + position.z) * sin(uTime * .19 + position.x * .7 + 2.);
      float t = fract(aSeed.x + uTime * (.05 + .05 * aSeed.y)), spread = t * t;
      vec3 p = position + vec3(t * (.55 + aSeed.z) * (.55 + gust * .6), t * .26 * (aSeed.y - .2) - spread * .55 * aSeed.w, (aSeed.w - .5) * spread * .9 + t * .3);
      p.y += .09 * sin(t * 7. + aSeed.z * 9. + uTime * .8 + position.x * 4.) * t; p.z += .07 * sin(t * 9. + uTime * .6 + aSeed.y * 12.) * t;
      vec4 v = viewMatrix * vec4(p, 1.); float d = -v.z;
      vShow = smoothstep(0., .16, t) * pow(1. - t, 1.5) * (.05 + .62 * gust * gust) * uShow * (1. - smoothstep(24., 40., d));
      gl_PointSize = uPixel * (20. + 92. * spread + 26. * aSeed.z) * (9. / max(d, 1.)); gl_Position = projectionMatrix * v;
    }`,
  fragment: /* glsl */`
    precision mediump float; uniform float uDay; varying float vShow;
    void main() { float d = length(gl_PointCoord - .5) * 2.; gl_FragColor = vec4(vec3(.90, .92, .94), exp(-d * d * 3.2) * (1. - smoothstep(.8, 1., d)) * vShow * .10 * (1. - uDay)); }`,
};

// A line of nearly constant width on screen, thinner far away. The climbed part is solid; the rest is round-ended dashes.
export const trail = {
  vertex: /* glsl */`
    attribute vec3 aBefore, aAfter; attribute float aSide, aShare, aLength; uniform vec2 uView; uniform float uWidth;
    varying float vSide, vShare, vLength, vFar, vThin;
    void main() {
      mat4 m = projectionMatrix * viewMatrix; vec4 a = m * vec4(aBefore, 1.), b = m * vec4(aAfter, 1.), c = m * vec4(position, 1.);
      vThin = clamp(27. / c.w, .4, 1.);                                          // far away, a wide glow would fold over itself in the bends
      vec2 along = normalize((b.xy / b.w - a.xy / a.w) * uView + 1e-5), out_ = vec2(-along.y, along.x) * aSide * uWidth * vThin / uView;
      vSide = aSide; vShare = aShare; vLength = aLength; vFar = c.w;
      c.z -= .0016 * c.w; c.xy += out_ * c.w; gl_Position = c;
    }`,
  fragment: /* glsl */`
    precision highp float;
    uniform float uTime, uDone, uDrawn, uShow, uGhost, uHot, uDay, uWidth, uRatio, uHaze; uniform vec2 uView, uCut;
    varying float vSide, vShare, vLength, vFar, vThin;
    void main() {
      if (vShare > uDrawn) discard;
      float off = abs(vSide) * uWidth * vThin * .5, radius = (1.2 + .3 * uHot) * mix(.7, 1., vThin);      // CSS pixels from the middle of the line
      float soft = off * off / (vThin * vThin);
      float unit = max(fwidth(vLength), 1e-5) * uRatio, gap = .30;               // world units covered by one CSS pixel
      float along = max(abs(fract(vLength / gap) - .5) * gap - .078, 0.) / unit;
      float dashes = smoothstep(4., 9., gap / unit), climbed = 1. - step(uDone, vShare);
      float d = length(vec2(along * dashes * (1. - climbed), off));
      float core = (1. - smoothstep(radius - .6, radius + .6, d)) * mix(mix(.45, .92, dashes), 1., climbed);
      float casing = (1. - smoothstep(radius + .4, radius + 4.5 * vThin, d)) * .42;      // a dark edge keeps the line readable on snow
      float lit = climbed * smoothstep(0., .02, uDone - vShare);                 // the glow eases out before the line changes
      float glow = exp(-soft / 42.) * lit * (.20 + .22 * uHot);
      glow += exp(-soft / 30.) * lit * .55 * exp(-pow((fract(vShare - uTime * .055) - .5) * 15., 2.));
      glow += exp(-soft / 40.) * exp(-pow((vShare - uDrawn) * 70., 2.)) * step(uDrawn, .995);
      float show = mix(1., .10, uGhost) * uShow * (1. - uDay) * (1. - smoothstep(27., 52., vFar * min(1., uHaze * 1.6)));
      show *= smoothstep(0., .03, vShare);                                        // it emerges from the valley floor
      show *= smoothstep(uCut.x, uCut.y, gl_FragCoord.y / (uView.y * uRatio));   // and it clears away behind text
      gl_FragColor = vec4(vec3(core + glow), core + (1. - core) * casing * (1. - uGhost)) * show;
    }`,
};
