import { useEffect, useRef, useState } from "react";

export type OrbState = "idle" | "listening" | "thinking" | "speaking";

const VERT = `#version 300 es
precision highp float;
out vec2 vUv;
void main() {
  vec2 uv = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
  vUv = uv;
  gl_Position = vec4(uv * 2.0 - 1.0, 0.0, 1.0);
}
`;

// Volumetric matte-velvet fluid-cloud sphere (inspired by React Bits Signal Orb; zero deps).
// Responds with organic liquid radial wobble to live mic volume during listening and speech.
const FRAG = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 fragColor;

uniform float uTime;
uniform float uListen;
uniform float uThink;
uniform float uSpeak;
uniform float uEnergy;
uniform float uSmall;
uniform vec3 uTint;
uniform vec3 uLight;
uniform vec3 uDeep;

float hash(vec2 p) {
  vec3 p3 = fract(vec3(p.xyx) * 0.1031);
  p3 += dot(p3, p3.yzx + 33.33);
  return fract((p3.x + p3.y) * p3.z);
}

float noise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x),
    mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x),
    u.y
  );
}

const mat2 ROT = mat2(1.69, 1.27, -1.27, 1.69);

float fbm(vec2 p) {
  float v = 0.0;
  float a = 0.5;
  for (int i = 0; i < 4; i++) {
    v += a * noise(p);
    p = ROT * p + vec2(1.7, 9.2);
    a *= 0.5;
  }
  return v;
}

float organicWobble(float angle, float t, float energy) {
  float wave =
    0.46 * sin(angle * 2.0 - t * 2.8) +
    0.32 * sin(angle * 3.0 + t * 3.6) +
    0.22 * cos(angle * 4.0 - t * 4.3) +
    0.12 * sin(angle * 5.0 + t * 5.4);
  return wave * (0.012 + 0.092 * energy);
}

void main() {
  vec2 p = vUv * 2.0 - 1.0;
  float t = uTime;

  // Subtle fluid drift when actively hearing voice (ChatGPT-like live buoyancy).
  float active = max(uListen, uSpeak);
  p += vec2(sin(t * 2.3), cos(t * 2.9)) * (0.02 * uEnergy * active);

  // Thinking gently flattens the orb and rolls a smooth crest across its outline.
  float swell = 0.5 + 0.5 * sin(t * 2.1);
  vec2 squash = mix(vec2(1.0), vec2(1.032, 0.941), uThink);
  vec2 pt = p / squash;
  float crest = sin(pt.x * 2.4 - t * 2.6);
  pt.y -= uThink * (0.03 + 0.019 * swell) * crest;

  float r = length(pt);
  float angle = atan(pt.y, pt.x);

  float baseR = 0.84 + 0.006 * sin(t * 2.0);
  baseR -= uListen * 0.025;
  baseR += uListen * (0.055 * uEnergy);
  baseR -= uSpeak * 0.03;
  float wobble = (uListen * 1.15 + uSpeak * 0.95) * organicWobble(angle, t, uEnergy);
  float targetR = clamp(baseR + wobble, 0.62, 0.94);

  float d = r - targetR;
  float aa = max(fwidth(d), 0.006);
  float mask = 1.0 - smoothstep(-aa, aa, d);
  if (mask <= 0.001) {
    fragColor = vec4(0.0);
    return;
  }

  vec2 np = pt / max(targetR, 0.001);
  float rr = min(1.0, dot(np, np));
  float z = sqrt(max(0.0, 1.0 - rr));
  float arc = 1.0 - z;

  // 3D-wrapped double domain-warped fBM clouds for matte atmospheric depth.
  float twist = mix(1.0, 0.37, uThink) * (0.55 * arc);
  float cs = cos(twist);
  float sn = sin(twist);
  vec2 q = mat2(cs, -sn, sn, cs) * (np * (1.0 + 0.8 * arc));

  vec2 drift = vec2(t * 0.24, -t * 0.14 + uListen * 0.22 + uSpeak * 0.16);
  vec2 warp = vec2(
    fbm(q * 1.4 + drift),
    fbm(q * 1.4 - drift.yx + vec2(3.1, 1.4))
  );
  vec2 flow = q * 1.65 + (warp - 0.5) * (1.25 + 0.58 * uEnergy);
  float vapor = fbm(flow + vec2(0.0, t * 0.18));
  float wisps = fbm(flow * vec2(2.6, 6.4) + vec2(t * 0.28, -t * 0.12));

  // Thinking rolls a soft horizontal luminous band through the sphere.
  float band = exp(-pow((np.y - 0.18 * sin(np.x * 2.1 - t * 2.8)) * 2.9, 2.0));
  float lift = mix(vapor * 0.72 + wisps * 0.28, mix(vapor, band, 0.58), uThink);
  lift = smoothstep(0.24, 0.82, lift + 0.14 * np.y + 0.16 * uEnergy * active);

  vec3 mist = mix(uLight, vec3(1.0, 0.96, 0.91), 0.58);
  vec3 albedo = mix(uDeep, uTint, smoothstep(0.08, 0.68, lift));
  albedo = mix(albedo, uLight, smoothstep(0.46, 0.88, lift) * 0.84);
  albedo = mix(albedo, mist, smoothstep(0.76, 1.0, lift) * (0.48 + 0.22 * uEnergy));

  // Matte wrapped diffuse lighting — zero hard plastic specular dot.
  vec3 n = normalize(vec3(np, z));
  vec3 keyDir = normalize(vec3(-0.50, 0.58, 0.64));
  float key = max(0.0, dot(n, keyDir) * 0.68 + 0.32);
  float shade = mix(0.28, 1.0, smoothstep(0.0, 0.95, key));
  vec3 col = albedo * shade;

  // Soft lit-hemisphere veil, bottom bounce fill, and squared Fresnel rim.
  col = mix(col, mist, smoothstep(0.66, 1.0, key) * 0.15);
  float fill = max(0.0, dot(n, normalize(vec3(0.48, -0.58, 0.55))));
  col += uTint * fill * (0.16 + 0.55 * arc) * 0.48;
  float rim = arc * arc;
  col = mix(col, uLight, rim * (0.34 + 0.26 * uListen + 0.2 * uSpeak));

  // Subtle film-grain dithering kills gradient banding without looking noisy.
  float grain = (hash(gl_FragCoord.xy + fract(t) * 97.0) - 0.5) * 0.055 * (1.0 - uSmall);
  col = clamp(col + grain, 0.0, 1.0);

  fragColor = vec4(col * mask, mask);
}
`;

type RGB = readonly [number, number, number];

const WARM_TINT: RGB = [0.784, 0.243, 0.106]; // #c83e1b chili-terracotta
const WARM_LIGHT: RGB = [1.0, 0.725, 0.541]; // #ffb98a sunlit saffron-peach
const WARM_DEEP: RGB = [0.22, 0.088, 0.062]; // rich roasted espresso-sienna

const HERB_TINT: RGB = [0.09, 0.38, 0.239]; // #17613d culinary herb
const HERB_LIGHT: RGB = [0.545, 0.878, 0.706]; // #8be0b4 soft mint-sage
const HERB_DEEP: RGB = [0.045, 0.125, 0.088]; // deep forest-pine

const VELOCITY: Record<OrbState, number> = {
  idle: 0.08,
  listening: 0.48,
  thinking: 0.82,
  speaking: 0.94,
};

function blend(a: RGB, b: RGB, w: number): [number, number, number] {
  return [a[0] + (b[0] - a[0]) * w, a[1] + (b[1] - a[1]) * w, a[2] + (b[2] - a[2]) * w];
}

function rgba(c: readonly [number, number, number], a: number) {
  return `rgba(${Math.round(c[0] * 255)}, ${Math.round(c[1] * 255)}, ${Math.round(c[2] * 255)}, ${a})`;
}

function compile(gl: WebGL2RenderingContext, type: number, source: string) {
  const shader = gl.createShader(type);
  if (!shader) return null;
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    gl.deleteShader(shader);
    return null;
  }
  return shader;
}

function createProgram(gl: WebGL2RenderingContext) {
  const vs = compile(gl, gl.VERTEX_SHADER, VERT);
  const fs = compile(gl, gl.FRAGMENT_SHADER, FRAG);
  if (!vs || !fs) return null;
  const program = gl.createProgram();
  if (!program) return null;
  gl.attachShader(program, vs);
  gl.attachShader(program, fs);
  gl.linkProgram(program);
  gl.deleteShader(vs);
  gl.deleteShader(fs);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    gl.deleteProgram(program);
    return null;
  }
  return program;
}

// Generate a soft organic fBM cloud texture once (offscreen) so the Canvas 2D fallback
// renders true atmospheric swirling vapor clouds at <0.2 ms/frame — zero flat radial look.
function makeCloudSprite(light: RGB, tint: RGB, deep: RGB): HTMLCanvasElement | null {
  const size = 128;
  const off = document.createElement("canvas");
  off.width = size;
  off.height = size;
  const octx = off.getContext("2d");
  if (!octx) return null;
  const img = octx.createImageData(size, size);
  const hash = (x: number, y: number) => {
    const h = Math.sin(x * 127.1 + y * 311.7) * 43758.5453123;
    return h - Math.floor(h);
  };
  const vnoise = (x: number, y: number) => {
    const ix = Math.floor(x);
    const iy = Math.floor(y);
    const fx = x - ix;
    const fy = y - iy;
    const ux = fx * fx * (3 - 2 * fx);
    const uy = fy * fy * (3 - 2 * fy);
    const a = hash(ix, iy);
    const b = hash(ix + 1, iy);
    const c = hash(ix, iy + 1);
    const d = hash(ix + 1, iy + 1);
    return (a + (b - a) * ux) * (1 - uy) + (c + (d - c) * ux) * uy;
  };
  const fbm = (x: number, y: number) => {
    let v = 0;
    let a = 0.5;
    let px = x;
    let py = y;
    for (let i = 0; i < 4; i++) {
      v += a * vnoise(px, py);
      const nx = 1.69 * px + 1.27 * py + 1.7;
      const ny = -1.27 * px + 1.69 * py + 9.2;
      px = nx;
      py = ny;
      a *= 0.5;
    }
    return v;
  };
  const mist: RGB = [light[0] * 0.42 + 0.58, light[1] * 0.42 + 0.5568, light[2] * 0.42 + 0.5278];
  const smooth = (e0: number, e1: number, x: number) => {
    const t = Math.max(0, Math.min(1, (x - e0) / (e1 - e0)));
    return t * t * (3 - 2 * t);
  };
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const u = (x / size) * 2 - 1;
      const v = (y / size) * 2 - 1;
      const edge = 1 - smooth(0.55, 0.98, Math.hypot(u, v));
      const wx = fbm(u * 1.9 + 1.3, v * 1.9 - 0.7);
      const wy = fbm(u * 1.9 - 2.1, v * 1.9 + 1.4);
      const lift = smooth(
        0.26,
        0.8,
        fbm((u + (wx - 0.5) * 1.1) * 2.2, (v + (wy - 0.5) * 1.1) * 2.2),
      );
      let col = blend(deep, tint, smooth(0.08, 0.65, lift));
      col = blend(col, light, smooth(0.45, 0.86, lift) * 0.85);
      col = blend(col, mist, smooth(0.75, 1, lift) * 0.68);
      const idx = (y * size + x) * 4;
      img.data[idx] = Math.round(col[0] * 255);
      img.data[idx + 1] = Math.round(col[1] * 255);
      img.data[idx + 2] = Math.round(col[2] * 255);
      img.data[idx + 3] = Math.round(edge * 225);
    }
  }
  octx.putImageData(img, 0, 0);
  return off;
}

// Canvas 2D fluid-cloud fallback so the orb never degrades to a flat CSS circle when
// WebGL2 is unavailable, blocked, software-disabled, or loses context mid-session.
function drawOrb2d(
  ctx: CanvasRenderingContext2D,
  px: number,
  time: number,
  listen: number,
  think: number,
  speak: number,
  energy: number,
  warmCloud: HTMLCanvasElement | null,
  herbCloud: HTMLCanvasElement | null,
) {
  ctx.clearRect(0, 0, px, px);
  const half = px * 0.5;
  const active = Math.max(listen, speak);
  const driftX = Math.sin(time * 2.3) * 0.02 * energy * active * half;
  const driftY = Math.cos(time * 2.9) * 0.02 * energy * active * half;
  const cx = half + driftX;
  const cy = half + driftY;
  const baseR =
    (0.84 +
      0.006 * Math.sin(time * 2.0) -
      listen * 0.025 +
      listen * 0.055 * energy -
      speak * 0.03) *
    half;
  const scaleX = 1 + 0.032 * think;
  const scaleY = 1 - 0.059 * think;

  ctx.save();
  ctx.beginPath();
  const steps = 72;
  for (let i = 0; i <= steps; i++) {
    const a = (i / steps) * Math.PI * 2;
    const wave =
      0.46 * Math.sin(a * 2 - time * 2.8) +
      0.32 * Math.sin(a * 3 + time * 3.6) +
      0.22 * Math.cos(a * 4 - time * 4.3) +
      0.12 * Math.sin(a * 5 + time * 5.4);
    const wobble = (listen * 1.15 + speak * 0.95) * wave * (0.012 + 0.092 * energy) * half;
    const rad = Math.max(half * 0.62, Math.min(half * 0.94, baseR + wobble));
    const x = cx + Math.cos(a) * rad * scaleX;
    const y = cy + Math.sin(a) * rad * scaleY;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  ctx.closePath();
  ctx.clip();

  const tint = blend(WARM_TINT, HERB_TINT, speak);
  const light = blend(WARM_LIGHT, HERB_LIGHT, speak);
  const deep = blend(WARM_DEEP, HERB_DEEP, speak);

  // Rich wrapped matte sphere base (espresso-sienna shadow -> chili-terracotta midtone).
  const base = ctx.createRadialGradient(
    cx - baseR * 0.34,
    cy - baseR * 0.36,
    baseR * 0.08,
    cx,
    cy,
    baseR * 1.12,
  );
  base.addColorStop(0, rgba(light, 0.92));
  base.addColorStop(0.45, rgba(tint, 1));
  base.addColorStop(1, rgba(deep, 1));
  ctx.fillStyle = base;
  ctx.fillRect(0, 0, px, px);

  // Two counter-rotating volumetric fBM cloud layers for authentic smoky depth.
  const drawLayer = (sprite: HTMLCanvasElement | null, alpha: number) => {
    if (!sprite || alpha <= 0.01) return;
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(time * 0.16);
    ctx.globalAlpha = alpha * 0.92;
    const span = baseR * (2.8 + 0.24 * energy);
    ctx.drawImage(sprite, -span * 0.5, -span * 0.5, span, span);
    ctx.rotate(-time * 0.38 + 1.8);
    ctx.globalCompositeOperation = "screen";
    ctx.globalAlpha = alpha * (0.48 + 0.18 * energy);
    ctx.drawImage(sprite, -span * 0.48, -span * 0.48, span * 0.96, span * 0.96);
    ctx.restore();
  };
  drawLayer(warmCloud, 1 - speak);
  drawLayer(herbCloud, speak);

  // Matte wrapped shading + soft Fresnel rim crescent.
  const shade = ctx.createRadialGradient(
    cx - baseR * 0.38,
    cy - baseR * 0.42,
    baseR * 0.15,
    cx + baseR * 0.12,
    cy + baseR * 0.16,
    baseR * 1.16,
  );
  shade.addColorStop(0, rgba(light, 0.14));
  shade.addColorStop(0.62, "rgba(0,0,0,0)");
  shade.addColorStop(1, rgba(deep, 0.58));
  ctx.fillStyle = shade;
  ctx.fillRect(0, 0, px, px);

  const rim = ctx.createRadialGradient(cx, cy, baseR * 0.62, cx, cy, baseR * 1.02);
  rim.addColorStop(0, rgba(light, 0));
  rim.addColorStop(0.84, rgba(tint, 0.14));
  rim.addColorStop(1, rgba(light, 0.42 + 0.2 * listen + 0.15 * speak));
  ctx.fillStyle = rim;
  ctx.fillRect(0, 0, px, px);

  ctx.restore();
}

export function SignalOrb({
  state,
  size = "lg",
  speechActive = false,
  levelRef,
  speechTick = 0,
}: {
  state: OrbState;
  size?: "sm" | "lg";
  speechActive?: boolean;
  levelRef?: { readonly current: number };
  speechTick?: number;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const propsRef = useRef({ state, speechActive, levelRef, speechTick });
  propsRef.current = { state, speechActive, levelRef, speechTick };
  // Separate <canvas> per backend: HTML5 forbids calling getContext("2d") on a canvas
  // after getContext("webgl2") has returned non-null, even if shader compilation failed.
  const [renderer, setRenderer] = useState<"webgl2" | "2d">("webgl2");

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const reduceQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    let reduce = reduceQuery.matches;
    const onReduce = (e: MediaQueryListEvent) => {
      reduce = e.matches;
    };
    reduceQuery.addEventListener("change", onReduce);

    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      const css = Math.max(1, Math.round(rect.width));
      const dpr = size === "sm" ? 3 : Math.min(window.devicePixelRatio || 1, 2);
      const px = Math.min(900, Math.round(css * dpr));
      if (canvas.width !== px || canvas.height !== px) {
        canvas.width = px;
        canvas.height = px;
      }
      return px;
    };

    if (renderer === "2d") {
      const ctx = canvas.getContext("2d");
      if (!ctx) {
        reduceQuery.removeEventListener("change", onReduce);
        return;
      }
      const warmCloud = makeCloudSprite(WARM_LIGHT, WARM_TINT, WARM_DEEP);
      const herbCloud = makeCloudSprite(HERB_LIGHT, HERB_TINT, HERB_DEEP);
      let px = resize();
      const observer =
        typeof ResizeObserver === "function"
          ? new ResizeObserver(() => {
              px = resize();
            })
          : null;
      observer?.observe(canvas);
      canvas.dataset.ready = "";
      let listen = propsRef.current.state === "listening" ? 1 : 0;
      let think = propsRef.current.state === "thinking" ? 1 : 0;
      let speak = propsRef.current.state === "speaking" ? 1 : 0;
      let vel = VELOCITY[propsRef.current.state];
      let energy = 0;
      let burst = 0;
      let seenTick = propsRef.current.speechTick;
      let time = 1.4;
      let last = performance.now();
      let raf = 0;
      const render2d = (now: number) => {
        const dt = Math.min(0.05, Math.max(0.001, (now - last) / 1000));
        last = now;
        const cur = propsRef.current;
        const k = 1 - Math.exp(-dt * 7.5);
        if (cur.speechTick !== seenTick) {
          seenTick = cur.speechTick;
          burst = Math.min(1, burst + 0.62);
        }
        burst *= Math.exp(-dt * 4.2);
        listen += ((cur.state === "listening" ? 1 : 0) - listen) * k;
        think += ((cur.state === "thinking" ? 1 : 0) - think) * k;
        speak += ((cur.state === "speaking" ? 1 : 0) - speak) * k;
        vel += (VELOCITY[cur.state] - vel) * k;
        const mic = cur.levelRef?.current ?? 0;
        const targetEnergy =
          cur.state === "speaking"
            ? 0.24 + 0.68 * Math.abs(Math.sin(time * 8.0) * Math.sin(time * 5.4 + 0.72))
            : cur.state === "listening"
              ? Math.max(
                  mic,
                  burst * 0.78,
                  (cur.speechActive ? 0.34 : 0.08) + 0.08 * Math.sin(time * 3.8),
                )
              : 0;
        const energyRate = targetEnergy > energy ? 20 : 6.5;
        energy += ((reduce ? 0 : targetEnergy) - energy) * (1 - Math.exp(-dt * energyRate));
        if (!reduce) time += dt * (vel + (listen + speak) * energy * 1.1) * 1.15;
        drawOrb2d(ctx, px, time, listen, think, speak, energy, warmCloud, herbCloud);
        raf = requestAnimationFrame(render2d);
      };
      raf = requestAnimationFrame(render2d);
      return () => {
        cancelAnimationFrame(raf);
        observer?.disconnect();
        reduceQuery.removeEventListener("change", onReduce);
      };
    }

    let gl: WebGL2RenderingContext | null = null;
    try {
      gl = canvas.getContext("webgl2", {
        alpha: true,
        antialias: true,
        premultipliedAlpha: true,
        powerPreference: "low-power",
      });
    } catch {
      gl = null;
    }
    const program = gl ? createProgram(gl) : null;

    if (!gl || !program) {
      reduceQuery.removeEventListener("change", onReduce);
      setRenderer("2d");
      return;
    }

    const loc = {
      time: gl.getUniformLocation(program, "uTime"),
      listen: gl.getUniformLocation(program, "uListen"),
      think: gl.getUniformLocation(program, "uThink"),
      speak: gl.getUniformLocation(program, "uSpeak"),
      energy: gl.getUniformLocation(program, "uEnergy"),
      small: gl.getUniformLocation(program, "uSmall"),
      tint: gl.getUniformLocation(program, "uTint"),
      light: gl.getUniformLocation(program, "uLight"),
      deep: gl.getUniformLocation(program, "uDeep"),
    };

    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    // biome-ignore lint/correctness/useHookAtTopLevel: WebGL2 API method, not a React hook.
    gl.useProgram(program);
    gl.clearColor(0, 0, 0, 0);

    const resizeGl = () => {
      resize();
      gl.viewport(0, 0, canvas.width, canvas.height);
    };
    resizeGl();

    const observer = typeof ResizeObserver === "function" ? new ResizeObserver(resizeGl) : null;
    observer?.observe(canvas);
    canvas.dataset.ready = "";

    let listen = propsRef.current.state === "listening" ? 1 : 0;
    let think = propsRef.current.state === "thinking" ? 1 : 0;
    let speak = propsRef.current.state === "speaking" ? 1 : 0;
    let vel = VELOCITY[propsRef.current.state];
    let energy = 0;
    let burst = 0;
    let seenTick = propsRef.current.speechTick;
    let time = 1.4; // Start on a balanced sculpted cloud crest.
    let last = performance.now();
    let lost = false;
    let raf = 0;

    const render = (now: number) => {
      if (lost) return;
      const dt = Math.min(0.05, Math.max(0.001, (now - last) / 1000));
      last = now;
      const cur = propsRef.current;
      const k = 1 - Math.exp(-dt * 7.5);

      if (cur.speechTick !== seenTick) {
        seenTick = cur.speechTick;
        burst = Math.min(1, burst + 0.62);
      }
      burst *= Math.exp(-dt * 4.2);

      listen += ((cur.state === "listening" ? 1 : 0) - listen) * k;
      think += ((cur.state === "thinking" ? 1 : 0) - think) * k;
      speak += ((cur.state === "speaking" ? 1 : 0) - speak) * k;
      vel += (VELOCITY[cur.state] - vel) * k;

      const mic = cur.levelRef?.current ?? 0;
      const targetEnergy =
        cur.state === "speaking"
          ? 0.24 + 0.68 * Math.abs(Math.sin(time * 8.0) * Math.sin(time * 5.4 + 0.72))
          : cur.state === "listening"
            ? Math.max(
                mic,
                burst * 0.78,
                (cur.speechActive ? 0.34 : 0.08) + 0.08 * Math.sin(time * 3.8),
              )
            : 0;
      // Fast attack on syllables, soft fluid settle between words.
      const energyRate = targetEnergy > energy ? 20 : 6.5;
      energy += ((reduce ? 0 : targetEnergy) - energy) * (1 - Math.exp(-dt * energyRate));
      if (!reduce) time += dt * (vel + (listen + speak) * energy * 1.1) * 1.15;

      const tint = blend(WARM_TINT, HERB_TINT, speak);
      const light = blend(WARM_LIGHT, HERB_LIGHT, speak);
      const deep = blend(WARM_DEEP, HERB_DEEP, speak);

      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.uniform1f(loc.time, time);
      gl.uniform1f(loc.listen, listen);
      gl.uniform1f(loc.think, think);
      gl.uniform1f(loc.speak, speak);
      gl.uniform1f(loc.energy, energy);
      gl.uniform1f(loc.small, size === "sm" ? 1 : 0);
      gl.uniform3f(loc.tint, tint[0], tint[1], tint[2]);
      gl.uniform3f(loc.light, light[0], light[1], light[2]);
      gl.uniform3f(loc.deep, deep[0], deep[1], deep[2]);
      gl.drawArrays(gl.TRIANGLES, 0, 3);

      raf = requestAnimationFrame(render);
    };

    const onLost = (e: Event) => {
      e.preventDefault();
      lost = true;
      cancelAnimationFrame(raf);
      delete canvas.dataset.ready;
      setRenderer("2d");
    };
    canvas.addEventListener("webglcontextlost", onLost);

    raf = requestAnimationFrame(render);

    return () => {
      cancelAnimationFrame(raf);
      observer?.disconnect();
      reduceQuery.removeEventListener("change", onReduce);
      canvas.removeEventListener("webglcontextlost", onLost);
      gl.deleteVertexArray(vao);
      gl.deleteProgram(program);
    };
  }, [size, renderer]);

  return (
    <span
      className="signal-orb"
      data-state={state}
      data-size={size}
      data-speech={speechActive ? "active" : "waiting"}
      aria-hidden="true"
    >
      <span className="signal-orb__glow" />
      <canvas key={renderer} ref={canvasRef} className="signal-orb__surface" />
    </span>
  );
}
