// The 3D background: a faceted "guardian" orb, a wire shell, orbit rings with six satellites (one per
// search engine) and a field of drifting particles. Plain WebGL2, no library: the page stays small and
// the content security policy stays strict. The orb follows whichever [data-orb] element is on screen,
// and its colour and shape follow the state of the check (idle, scanning, or the verdict).

const VS_ORB = `#version 300 es
precision highp float;
in vec3 aPos;
uniform mat4 uVP, uM;
uniform float uTime, uSpike;
out vec3 vW; out vec3 vL; out float vD;
float wave(vec3 p, float t) {
  return sin(p.x * 3.1 + t) * sin(p.y * 3.7 + t * 1.3) * sin(p.z * 2.9 + t * 0.7)
       + 0.5 * sin(p.x * 6.3 - t * 1.1) * sin(p.y * 5.9 + t * 0.9) * sin(p.z * 6.7 + t * 1.7);
}
void main() {
  float n = wave(aPos, uTime);
  float d = sign(n) * pow(abs(n), 0.7) * uSpike;
  vec3 p = aPos * (1.0 + d);
  vec4 w = uM * vec4(p, 1.0);
  vW = w.xyz; vL = aPos; vD = d;
  gl_Position = uVP * w;
}`;

const FS_ORB = `#version 300 es
precision highp float;
in vec3 vW; in vec3 vL; in float vD;
uniform vec3 uCam, uA, uB;
uniform float uTime, uScan, uAlpha;
out vec4 o;
void main() {
  vec3 n = normalize(cross(dFdx(vW), dFdy(vW)));
  vec3 v = normalize(uCam - vW);
  if (dot(n, v) < 0.0) n = -n;
  float fres = pow(1.0 - max(dot(n, v), 0.0), 2.4);
  float key = max(dot(n, normalize(vec3(0.5, 0.8, 0.6))), 0.0);
  float fill = max(dot(n, normalize(vec3(-0.7, -0.3, 0.4))), 0.0);
  vec3 col = vec3(0.022, 0.026, 0.045);
  col += uA * (fres * 1.25 + pow(key, 6.0) * 0.55);
  col += uB * (fill * 0.28 + max(vD, 0.0) * 1.6);
  float band = smoothstep(0.045, 0.0, abs(fract(vL.y * 1.5 - uTime * 0.45) - 0.5) - 0.012);
  col += uA * band * uScan * 0.9;
  o = vec4(col * uAlpha, uAlpha);
}`;

const VS_LINE = `#version 300 es
precision highp float;
in vec3 aPos;
uniform mat4 uVP, uM;
void main() { gl_Position = uVP * uM * vec4(aPos, 1.0); }`;

const FS_LINE = `#version 300 es
precision highp float;
uniform vec3 uA; uniform float uAlpha;
out vec4 o;
void main() { o = vec4(uA * uAlpha, 0.0); }`;

const VS_PTS = `#version 300 es
precision highp float;
in vec4 aPos; // xyz, seed
uniform mat4 uVP, uM;
uniform float uTime, uSize, uPx;
out float vA;
void main() {
  vec4 w = uM * vec4(aPos.xyz, 1.0);
  w.y += sin(uTime * 0.25 + aPos.w * 40.0) * 0.12;
  vec4 c = uVP * w;
  gl_Position = c;
  float tw = 0.55 + 0.45 * sin(uTime * (0.6 + aPos.w) + aPos.w * 90.0);
  gl_PointSize = max(1.0, uSize * uPx * (0.4 + aPos.w) / c.w);
  vA = tw * smoothstep(22.0, 6.0, c.w);
}`;

const FS_PTS = `#version 300 es
precision highp float;
in float vA;
uniform vec3 uA; uniform float uAlpha;
out vec4 o;
void main() {
  float d = length(gl_PointCoord - 0.5);
  float a = smoothstep(0.5, 0.0, d);
  o = vec4(uA * a * a * vA * uAlpha, 0.0);
}`;

const VS_HALO = `#version 300 es
precision highp float;
in vec2 aPos;
uniform mat4 uVP; uniform vec3 uC; uniform float uR, uAspect, uF;
out vec2 vP;
void main() {
  vP = aPos;
  vec4 c = uVP * vec4(uC, 1.0);
  gl_Position = vec4(c.xy + aPos * vec2(uF / uAspect, uF) * uR * 2.7, c.zw);
}`;

const FS_HALO = `#version 300 es
precision highp float;
in vec2 vP;
uniform vec3 uA, uB; uniform float uAlpha;
out vec4 o;
void main() {
  float d = length(vP);
  float g = pow(max(1.0 - d, 0.0), 2.2);
  vec3 col = mix(uB, uA, smoothstep(0.0, 0.7, d)) * g * 0.55;
  o = vec4(col * uAlpha, 0.0);
}`;

const hex = (s) => [1, 3, 5].map((i) => parseInt(s.slice(i, i + 2), 16) / 255);
export const MOODS = {
  idle: { a: hex("#6fe3ff"), b: hex("#ff4d2e"), spike: 0.1, speed: 1, scan: 0 },
  scan: { a: hex("#6fe3ff"), b: hex("#c8f6ff"), spike: 0.2, speed: 3.2, scan: 1 },
  HIGH_RISK: { a: hex("#ff3b4e"), b: hex("#ff8a3d"), spike: 0.46, speed: 2.2, scan: 0 },
  SUSPICIOUS: { a: hex("#ffb020"), b: hex("#ff7a1a"), spike: 0.28, speed: 1.5, scan: 0 },
  LOW_RISK: { a: hex("#2fe6a0"), b: hex("#6fe3ff"), spike: 0.04, speed: 0.7, scan: 0 },
  UNVERIFIED: { a: hex("#a8a3ff"), b: hex("#6f7cff"), spike: 0.14, speed: 0.8, scan: 0 },
};

// ---------------------------------------------------------------- small maths
function perspective(fov, aspect, near, far) {
  const f = 1 / Math.tan(fov / 2);
  const nf = 1 / (near - far);
  return [f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0];
}
function mul(a, b) {
  const o = new Array(16);
  for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) {
    o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] + a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3];
  }
  return o;
}
const translate = (x, y, z) => [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1];
const scale = (s) => [s, 0, 0, 0, 0, s, 0, 0, 0, 0, s, 0, 0, 0, 0, 1];
const rotX = (a) => { const c = Math.cos(a), s = Math.sin(a); return [1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1]; };
const rotY = (a) => { const c = Math.cos(a), s = Math.sin(a); return [c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1]; };
const rotZ = (a) => { const c = Math.cos(a), s = Math.sin(a); return [c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]; };
const chain = (...m) => m.reduce(mul);

function icosphere(level) {
  const t = (1 + Math.sqrt(5)) / 2;
  let verts = [[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t], [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]]
    .map((v) => { const l = Math.hypot(...v); return v.map((x) => x / l); });
  let faces = [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8],
    [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]];
  for (let l = 0; l < level; l++) {
    const cache = new Map();
    const mid = (a, b) => {
      const key = a < b ? a * 100000 + b : b * 100000 + a;
      if (cache.has(key)) return cache.get(key);
      const m = [0, 1, 2].map((i) => (verts[a][i] + verts[b][i]) / 2);
      const len = Math.hypot(...m);
      verts.push(m.map((x) => x / len));
      cache.set(key, verts.length - 1);
      return verts.length - 1;
    };
    faces = faces.flatMap(([a, b, c]) => { const ab = mid(a, b), bc = mid(b, c), ca = mid(c, a); return [[a, ab, ca], [b, bc, ab], [c, ca, bc], [ab, bc, ca]]; });
  }
  const edges = new Set();
  for (const [a, b, c] of faces) for (const [p, q] of [[a, b], [b, c], [c, a]]) edges.add(p < q ? `${p},${q}` : `${q},${p}`);
  return {
    positions: new Float32Array(verts.flat()),
    triangles: new Uint16Array(faces.flat()),
    lines: new Uint16Array([...edges].flatMap((e) => e.split(",").map(Number))),
  };
}

// ---------------------------------------------------------------- scene
export function createScene(canvas, { still = false } = {}) {
  const gl = canvas.getContext("webgl2", { alpha: true, antialias: true, premultipliedAlpha: true, powerPreference: "high-performance" });
  if (!gl) return null;

  const program = (vs, fs) => {
    const p = gl.createProgram();
    for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const s = gl.createShader(type);
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) || "shader");
      gl.attachShader(p, s);
    }
    gl.bindAttribLocation(p, 0, "aPos");
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p) || "link");
    const u = {};
    const n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
    for (let i = 0; i < n; i++) { const name = gl.getActiveUniform(p, i).name; u[name] = gl.getUniformLocation(p, name); }
    return { p, u };
  };
  const mesh = (data, size, index) => {
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    const vbo = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, size, gl.FLOAT, false, 0, 0);
    if (index) { gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, index, gl.STATIC_DRAW); }
    gl.bindVertexArray(null);
    return { vao, vbo, count: index ? index.length : data.length / size };
  };

  let orbP, lineP, ptsP, haloP;
  try {
    orbP = program(VS_ORB, FS_ORB); lineP = program(VS_LINE, FS_LINE); ptsP = program(VS_PTS, FS_PTS); haloP = program(VS_HALO, FS_HALO);
  } catch (err) { console.warn("3D background off:", err.message); return null; }

  const phone = Math.min(window.innerWidth, window.innerHeight) < 600;
  const body = icosphere(4);
  const shell = icosphere(1);
  const orb = mesh(body.positions, 3, body.triangles);
  const wire = mesh(shell.positions, 3, shell.lines);
  const circle = new Float32Array(Array.from({ length: 128 }, (_, i) => { const a = (i / 128) * Math.PI * 2; return [Math.cos(a), 0, Math.sin(a)]; }).flat());
  const ring = mesh(circle, 3);
  const halo = mesh(new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), 2);
  const N = phone ? 500 : 1300;
  const dust = new Float32Array(N * 4);
  let seed = 7;
  const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; }; // same sky on every visit
  for (let i = 0; i < N; i++) {
    dust[i * 4] = (rnd() - 0.5) * 26; dust[i * 4 + 1] = (rnd() - 0.5) * 16; dust[i * 4 + 2] = -rnd() * 16 + 3; dust[i * 4 + 3] = rnd();
  }
  const stars = mesh(dust, 4);
  const sats = mesh(new Float32Array(6 * 4), 4);
  const RINGS = [[1.45, 0.35, 0.2, 0.5], [1.7, -0.5, 0.9, -0.36], [2.0, 1.05, -0.4, 0.27]]; // radius, tilt x, tilt z, speed

  const FOV = (38 * Math.PI) / 180;
  const CAM_Z = 7;
  const cur = { a: [...MOODS.idle.a], b: [...MOODS.idle.b], spike: 0.1, speed: 1, scan: 0, x: 0, y: 0, r: 1.2, alpha: 0, px: 0, py: 0 };
  let mood = MOODS.idle;
  let pointer = [0, 0];
  let spin = 0;
  let time = 0;
  let last = 0;
  let raf = 0;
  let dead = false;
  let pulse = 0;
  let w = 0, h = 0, dpr = 1;

  const resize = () => {
    dpr = Math.min(window.devicePixelRatio || 1, phone ? 1.5 : 2);
    w = canvas.clientWidth; h = canvas.clientHeight;
    const pw = Math.max(1, Math.round(w * dpr)), ph = Math.max(1, Math.round(h * dpr));
    if (canvas.width !== pw || canvas.height !== ph) { canvas.width = pw; canvas.height = ph; }
    gl.viewport(0, 0, pw, ph);
  };

  // Where the orb should sit: the on-screen [data-orb] element nearest the middle of the viewport.
  const target = () => {
    let best = null, bestD = Infinity;
    for (const el of document.querySelectorAll("[data-orb]")) {
      const r = el.getBoundingClientRect();
      if (!r.width || r.bottom < -200 || r.top > h + 200) continue;
      const d = Math.abs(r.top + r.height / 2 - h / 2);
      if (d < bestD) { bestD = d; best = { r, alpha: parseFloat(el.dataset.orb) || 1 }; }
    }
    if (!best) return { x: cur.x, y: cur.y, r: cur.r, alpha: 0 };
    const half = Math.tan(FOV / 2) * CAM_Z; // world units from the centre to the top edge at z = 0
    const { r } = best;
    return {
      x: (((r.left + r.width / 2) / w) * 2 - 1) * half * (w / h),
      y: -(((r.top + r.height / 2) / h) * 2 - 1) * half,
      r: (Math.min(r.width, r.height) / h) * half * 0.5,
      alpha: best.alpha,
    };
  };

  const draw = (now) => {
    raf = 0;
    if (dead) return;
    const dt = Math.min(0.05, (now - last) / 1000 || 0.016);
    last = now;
    resize();
    const k = still ? 1 : 1 - Math.pow(0.002, dt); // frame-rate independent easing
    const tg = target();
    for (const key of ["x", "y", "r", "alpha"]) cur[key] += (tg[key] - cur[key]) * (still ? 1 : Math.min(1, k * 1.2));
    const km = still ? 1 : k * 0.6;
    for (const key of ["spike", "speed", "scan"]) cur[key] += (mood[key] - cur[key]) * km;
    for (let i = 0; i < 3; i++) { cur.a[i] += (mood.a[i] - cur.a[i]) * km; cur.b[i] += (mood.b[i] - cur.b[i]) * km; }
    cur.px += (pointer[0] - cur.px) * k * 0.5; cur.py += (pointer[1] - cur.py) * k * 0.5;
    pulse *= Math.pow(0.04, dt);
    if (!still) { time += dt; spin += dt * cur.speed; }

    const aspect = w / h;
    const eye = [cur.px * 0.45, cur.py * 0.3, CAM_Z];
    const view = chain(rotX(-cur.py * 0.035), rotY(cur.px * 0.05), translate(-eye[0], -eye[1], -eye[2]));
    const vp = mul(perspective(FOV, aspect, 0.1, 60), view);
    const scroll = window.scrollY || 0;
    const R = cur.r * (1 + pulse * 0.18);
    const place = chain(translate(cur.x, cur.y, 0), rotY(spin * 0.22 + cur.px * 0.5), rotX(0.3 + cur.py * 0.4 + Math.sin(time * 0.3) * 0.08));

    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

    // dust
    gl.disable(gl.DEPTH_TEST);
    gl.useProgram(ptsP.p);
    gl.uniformMatrix4fv(ptsP.u.uVP, false, vp);
    gl.uniformMatrix4fv(ptsP.u.uM, false, chain(translate(0, (scroll * 0.0016) % 16, 0), rotY(time * 0.012)));
    gl.uniform1f(ptsP.u.uTime, time); gl.uniform1f(ptsP.u.uSize, 26); gl.uniform1f(ptsP.u.uPx, dpr * (h / 900));
    gl.uniform3f(ptsP.u.uA, 0.55 + cur.a[0] * 0.45, 0.6 + cur.a[1] * 0.4, 0.7 + cur.a[2] * 0.3);
    gl.uniform1f(ptsP.u.uAlpha, 0.75);
    gl.bindVertexArray(stars.vao);
    gl.drawArrays(gl.POINTS, 0, N);

    if (cur.alpha > 0.01) {
      // halo
      gl.useProgram(haloP.p);
      gl.uniformMatrix4fv(haloP.u.uVP, false, vp);
      gl.uniform3f(haloP.u.uC, cur.x, cur.y, 0); gl.uniform1f(haloP.u.uR, R); gl.uniform1f(haloP.u.uAspect, aspect); gl.uniform1f(haloP.u.uF, 1 / Math.tan(FOV / 2));
      gl.uniform3fv(haloP.u.uA, cur.a); gl.uniform3fv(haloP.u.uB, cur.b); gl.uniform1f(haloP.u.uAlpha, cur.alpha * (0.8 + pulse));
      gl.bindVertexArray(halo.vao);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

      // orb
      gl.enable(gl.DEPTH_TEST);
      gl.depthMask(true);
      gl.useProgram(orbP.p);
      gl.uniformMatrix4fv(orbP.u.uVP, false, vp);
      gl.uniformMatrix4fv(orbP.u.uM, false, mul(place, scale(R)));
      gl.uniform3fv(orbP.u.uCam, eye); gl.uniform3fv(orbP.u.uA, cur.a); gl.uniform3fv(orbP.u.uB, cur.b);
      gl.uniform1f(orbP.u.uTime, time * (0.5 + cur.speed * 0.5)); gl.uniform1f(orbP.u.uSpike, cur.spike + pulse * 0.2);
      gl.uniform1f(orbP.u.uScan, cur.scan); gl.uniform1f(orbP.u.uAlpha, cur.alpha);
      gl.bindVertexArray(orb.vao);
      gl.drawElements(gl.TRIANGLES, orb.count, gl.UNSIGNED_SHORT, 0);

      // wire shell, rings and satellites
      gl.depthMask(false);
      gl.useProgram(lineP.p);
      gl.uniformMatrix4fv(lineP.u.uVP, false, vp);
      gl.uniform3fv(lineP.u.uA, cur.a);
      gl.uniform1f(lineP.u.uAlpha, 0.2 * cur.alpha);
      gl.uniformMatrix4fv(lineP.u.uM, false, chain(translate(cur.x, cur.y, 0), rotY(-spin * 0.13), rotX(spin * 0.07), scale(R * (1.42 + cur.spike * 0.5))));
      gl.bindVertexArray(wire.vao);
      gl.drawElements(gl.LINES, wire.count, gl.UNSIGNED_SHORT, 0);

      const pts = new Float32Array(24);
      gl.bindVertexArray(ring.vao);
      RINGS.forEach(([rad, tx, tz, sp], i) => {
        const m = chain(translate(cur.x, cur.y, 0), rotZ(tz + cur.px * 0.2), rotX(tx + cur.py * 0.2), scale(R * rad));
        gl.uniform1f(lineP.u.uAlpha, (0.13 + cur.scan * 0.12) * cur.alpha);
        gl.uniformMatrix4fv(lineP.u.uM, false, m);
        gl.drawArrays(gl.LINE_LOOP, 0, 128);
        for (let j = 0; j < 2; j++) {
          const a = spin * sp + j * Math.PI + i;
          const c = Math.cos(a), s = Math.sin(a);
          const o = (i * 2 + j) * 4;
          pts[o] = m[0] * c + m[8] * s + m[12]; pts[o + 1] = m[1] * c + m[9] * s + m[13]; pts[o + 2] = m[2] * c + m[10] * s + m[14]; pts[o + 3] = 0.9;
        }
      });
      gl.useProgram(ptsP.p);
      gl.uniformMatrix4fv(ptsP.u.uM, false, translate(0, 0, 0));
      gl.uniform1f(ptsP.u.uSize, 150 * Math.min(1.4, R)); gl.uniform3fv(ptsP.u.uA, cur.b); gl.uniform1f(ptsP.u.uAlpha, cur.alpha * 1.6);
      gl.bindVertexArray(sats.vao);
      gl.bindBuffer(gl.ARRAY_BUFFER, sats.vbo);
      gl.bufferSubData(gl.ARRAY_BUFFER, 0, pts);
      gl.drawArrays(gl.POINTS, 0, 6);
      gl.depthMask(true);
    }
    gl.bindVertexArray(null);
    if (!still && !document.hidden) raf = requestAnimationFrame(draw);
  };

  const kick = () => { if (!raf && !dead) raf = requestAnimationFrame(draw); };
  const onPointer = (e) => { pointer = [(e.clientX / window.innerWidth) * 2 - 1, -((e.clientY / window.innerHeight) * 2 - 1)]; };
  const onLost = (e) => { e.preventDefault(); dead = true; canvas.hidden = true; };
  if (!still) window.addEventListener("pointermove", onPointer, { passive: true });
  window.addEventListener("resize", kick);
  window.addEventListener("scroll", kick, { passive: true });
  document.addEventListener("visibilitychange", kick);
  canvas.addEventListener("webglcontextlost", onLost);
  kick();

  return {
    setMood(name) { mood = MOODS[name] || MOODS.idle; if (!still && name !== "idle") pulse = 1; kick(); },
    refresh: kick,
  };
}
