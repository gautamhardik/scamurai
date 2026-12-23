// The background scene, drawn like a woodblock print: a flat sun disc and drifting ink specks, in plain
// WebGL2 with no library. The sun follows whichever [data-orb] element is on screen, and its colour
// follows the state of the check (idle, searching, or the verdict).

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
  float k = a * a * vA * uAlpha;
  o = vec4(uA * k, k);
}`;

const VS_HALO = `#version 300 es
precision highp float;
in vec2 aPos;
uniform mat4 uVP; uniform vec3 uC; uniform float uR, uAspect, uF;
out vec2 vP;
void main() {
  vP = aPos;
  vec4 c = uVP * vec4(uC, 1.0);
  gl_Position = vec4(c.xy + aPos * vec2(uF / uAspect, uF) * uR * 2.75, c.zw);
}`;

const FS_HALO = `#version 300 es
precision highp float;
in vec2 vP;
uniform vec3 uA; uniform float uAlpha;
out vec4 o;
void main() {
  float d = length(vP);
  float k = smoothstep(0.62, 0.6, d) * uAlpha;
  o = vec4(uA * k, k);
}`;

const hex = (s) => [1, 3, 5].map((i) => parseInt(s.slice(i, i + 2), 16) / 255);
const INK = hex("#16130f");
export const MOODS = {
  idle: { a: hex("#d93a1f"), b: INK, spike: 0.1, speed: 1, scan: 0 },
  scan: { a: hex("#27456b"), b: INK, spike: 0.2, speed: 3.2, scan: 1 },
  HIGH_RISK: { a: hex("#c2260f"), b: INK, spike: 0.46, speed: 2.2, scan: 0 },
  SUSPICIOUS: { a: hex("#c98a12"), b: INK, spike: 0.28, speed: 1.5, scan: 0 },
  LOW_RISK: { a: hex("#2f7d5b"), b: INK, spike: 0.04, speed: 0.7, scan: 0 },
  UNVERIFIED: { a: hex("#6a6f8c"), b: INK, spike: 0.14, speed: 0.8, scan: 0 },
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
const rotX = (a) => { const c = Math.cos(a), s = Math.sin(a); return [1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1]; };
const rotY = (a) => { const c = Math.cos(a), s = Math.sin(a); return [c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1]; };
const chain = (...m) => m.reduce(mul);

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
  const mesh = (data, size) => {
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    const vbo = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, size, gl.FLOAT, false, 0, 0);
    gl.bindVertexArray(null);
    return { vao, vbo };
  };

  let ptsP, haloP;
  try {
    ptsP = program(VS_PTS, FS_PTS); haloP = program(VS_HALO, FS_HALO);
  } catch (err) { console.warn("3D background off:", err.message); return null; }

  const phone = Math.min(window.innerWidth, window.innerHeight) < 600;
  const halo = mesh(new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), 2);
  const N = phone ? 500 : 1300;
  const dust = new Float32Array(N * 4);
  let seed = 7;
  const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; }; // same sky on every visit
  for (let i = 0; i < N; i++) {
    dust[i * 4] = (rnd() - 0.5) * 26; dust[i * 4 + 1] = (rnd() - 0.5) * 16; dust[i * 4 + 2] = -rnd() * 16 + 3; dust[i * 4 + 3] = rnd();
  }
  const stars = mesh(dust, 4);
  const FOV = (38 * Math.PI) / 180;
  const CAM_Z = 7;
  const cur = { a: [...MOODS.idle.a], b: [...MOODS.idle.b], spike: 0.1, speed: 1, scan: 0, x: 0, y: 0, r: 1.2, alpha: 0, px: 0, py: 0 };
  let mood = MOODS.idle;
  let pointer = [0, 0];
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
    if (!still) time += dt * (0.6 + cur.speed * 0.4);

    const aspect = w / h;
    const eye = [cur.px * 0.45, cur.py * 0.3, CAM_Z];
    const view = chain(rotX(-cur.py * 0.035), rotY(cur.px * 0.05), translate(-eye[0], -eye[1], -eye[2]));
    const lens = perspective(FOV, aspect, 0.1, 60);
    const vp = mul(lens, view);
    const fixedVp = mul(lens, translate(0, 0, -CAM_Z)); // the sun must stay exactly on its element, wherever the pointer is
    const scroll = window.scrollY || 0;
    const R = cur.r * (1 + pulse * 0.12 + (still ? 0 : cur.scan * 0.05 * Math.sin(time * 3)));
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

    // dust
    gl.disable(gl.DEPTH_TEST);
    gl.useProgram(ptsP.p);
    gl.uniformMatrix4fv(ptsP.u.uVP, false, vp);
    gl.uniformMatrix4fv(ptsP.u.uM, false, chain(translate(0, (scroll * 0.0016) % 16, 0), rotY(time * 0.012)));
    gl.uniform1f(ptsP.u.uTime, time); gl.uniform1f(ptsP.u.uSize, 20); gl.uniform1f(ptsP.u.uPx, dpr * (h / 900));
    gl.uniform3fv(ptsP.u.uA, INK);
    gl.uniform1f(ptsP.u.uAlpha, 0.3);
    gl.bindVertexArray(stars.vao);
    gl.drawArrays(gl.POINTS, 0, N);

    if (cur.alpha > 0.01) {
      gl.useProgram(haloP.p);
      gl.uniformMatrix4fv(haloP.u.uVP, false, fixedVp);
      gl.uniform3f(haloP.u.uC, cur.x, cur.y, 0); gl.uniform1f(haloP.u.uR, R); gl.uniform1f(haloP.u.uAspect, aspect); gl.uniform1f(haloP.u.uF, 1 / Math.tan(FOV / 2));
      gl.uniform3fv(haloP.u.uA, cur.a); gl.uniform1f(haloP.u.uAlpha, cur.alpha);
      gl.bindVertexArray(halo.vao);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }
    gl.bindVertexArray(null);
    if (!still && !document.hidden) raf = requestAnimationFrame(draw);
  };

  const kick = () => { if (!raf && !dead) raf = requestAnimationFrame(draw); };
  const onPointer = (e) => { pointer = [(e.clientX / window.innerWidth) * 2 - 1, -((e.clientY / window.innerHeight) * 2 - 1)]; };
  const onLost = (e) => { e.preventDefault(); dead = true; canvas.hidden = true; document.documentElement.classList.add("no-3d"); };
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
