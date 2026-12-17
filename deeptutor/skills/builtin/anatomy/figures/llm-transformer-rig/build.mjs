import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import * as k from "../../kit/iso-kit.mjs";
import { tubePieces, tubeSvg } from "../../kit/tube.mjs";
import { kitScript } from "../../scripts/inline-kit.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = resolve(HERE, "..", "..", "..", "..", "..", "..");
const OUT_DIRS = [
  join(REPO_ROOT, "web-vite", "public", "anatomy"),
  join(REPO_ROOT, "web", "public", "anatomy"),
];
const theme = process.argv.includes("--light") ? "light" : "dark";

const WIDTH = 740;
const HEIGHT = 430;

const PLATE = { x: -168, y: -76, w: 336, d: 152, r: 9 };
const PLATE_H = 12;
const FOOT_H = 5;

const P = k.fitProjection(
  [
    ...k.boxCorners(PLATE, -PLATE_H - FOOT_H, 0),
    [-142, -50, 76],
    [136, -42, 82],
    [98, 48, 66],
  ],
  WIDTH,
  HEIGHT,
  { pad: 28, azimuth: 42 },
);

const at = (pt) => k.iso(pt, P);
const S = (paths, style) => k.solidSvg(paths, style);
const L = (d, style) => k.lineSvg(d, style);
const D = (pts, style) => k.dotsSvg(pts, style);
const T = (points3, r, opts = {}, style = {}) =>
  tubePieces(points3, r, P, { spacing: 2, ...opts }).map((piece) => tubeSvg(piece, style)).join("");
const byDepth = (pts) =>
  [...pts].sort((a, b) => k.depthOf([a[0], a[1], 0], P) - k.depthOf([b[0], b[1], 0], P));

const MODES = [
  {
    id: "tokenize",
    label: "1 · Tokenize + RoPE",
    readoutText: "BPE + RoPE · 0.4 ms · d_model=4096 · 128K vocab",
    msVal: 0.4,
    gaugeFrac: 0.08,
    shuttleX: -124,
    litStage: "tokenizer",
    statusTone: "green",
    note: "BPE cắt prompt thành token ID, tra bảng Embedding (d=4096) và xoay pha RoPE để mã hóa vị trí tương đối.",
  },
  {
    id: "prefill",
    label: "2 · Prefill (QKV Song song)",
    readoutText: "PREFILL · 180 ms TTFT · 4K tokens · Compute-bound",
    msVal: 180,
    gaugeFrac: 0.62,
    shuttleX: -48,
    litStage: "attention",
    statusTone: "blue",
    note: "Toàn bộ 4,096 token chạy song song qua Q/K/V matmul + FlashAttention causal mask — nghẽn bởi Tensor Core FLOPS.",
  },
  {
    id: "decode",
    label: "3 · Decode + KV Cache Hit",
    readoutText: "DECODE · 14.7 ms/tok · 68 tok/s · KV Cache Hit",
    msVal: 14.7,
    gaugeFrac: 0.28,
    shuttleX: 118,
    litStage: "lmhead",
    statusTone: "green",
    note: "Sinh từng token: tái sử dụng K/V đã lưu trong HBM, đẩy vector qua LM Head + Top-p sampler ở 68 tok/s.",
  },
  {
    id: "ffn",
    label: "4 · SwiGLU FFN + Residual",
    readoutText: "SwiGLU FFN · 4.2 ms/layer · x + Attn(x) + FFN(x)",
    msVal: 4.2,
    gaugeFrac: 0.19,
    shuttleX: 44,
    litStage: "ffn",
    statusTone: "blue",
    note: "Residual Stream (x + Attn -> x + FFN) giữ gradient & thông tin xuyên suốt 32–80 layer; SwiGLU lưu tri thức tham số.",
  },
  {
    id: "kv128k",
    label: "5 · KV Pressure (128K ctx)",
    readoutText: "128K CTX · 91 ms/tok · 11 tok/s · ~24 GB KV HBM",
    msVal: 91,
    gaugeFrac: 0.90,
    shuttleX: -48,
    litStage: "kv",
    statusTone: "red",
    note: "Ngữ cảnh 128K làm KV Cache phình tới ~24 GB HBM — mỗi token decode phải đọc băng thông HBM lớn, tụt còn 11 tok/s!",
  },
];

// Geometry constants
const TOK_BASE = { x: -148, y: -42, w: 46, d: 74, r: 4 };
const KV_BASE = { x: -78, y: -62, w: 72, d: 28, r: 3 };
const ATTN_BASE = { x: -82, y: -24, w: 76, d: 58, r: 4 };
const FFN_BASE = { x: 12, y: -42, w: 64, d: 74, r: 4 };
const LM_BASE = { x: 94, y: -42, w: 50, d: 74, r: 4 };
const RAIL_Z = 72;
const GAUGE_CENTER = [44, 42];
const GAUGE_Z = 32;
const GAUGE_R = 18;

function plate() {
  const out = [`<path class="iso-halo" d="${k.haloOf(PLATE, -PLATE_H - FOOT_H, PLATE_H, P)}"/>`];
  for (const [x, y] of byDepth(k.corners(PLATE, 24))) {
    out.push(S(k.cylinder(x, y, 7.5, -PLATE_H - FOOT_H, 1.8, P, 28), { tone: "lo" }));
    out.push(S(k.cylinder(x, y, 5.6, -PLATE_H - FOOT_H + 1.8, FOOT_H - 1.8, P, 28), { tone: "mid" }));
  }
  out.push(S(k.slabOf(PLATE, -PLATE_H, PLATE_H, P, 9, 1.6), { tone: "mid" }));
  out.push(L(k.planOutline(k.insetPlan(PLATE, 5.5), 0, P), { tone: "lo" }));
  const screws = k.corners(PLATE, 10);
  out.push(L(screws.map(([x, y]) => k.ring(x, y, 2.2, 0, P, 16)).join(""), { tone: "lo" }));
  out.push(D(screws.map(([x, y]) => at([x, y, 0])), { size: 0.5 }));
  const strip = { x: -142, y: PLATE.y + PLATE.d - 14, w: 284, d: 7, r: 1 };
  out.push(S(k.slabOf(strip, 0, 0.7, P, 3), { tone: "lo", crease: "none" }));
  const ticks = k.topTicks(strip.x + 6, strip.x + strip.w - 6, 4, 5, strip.y + 0.8, 0.7, [2, 3.6], P);
  out.push(L(ticks.minor, { tone: "lo" }), L(ticks.major, { tone: "mid" }));
  return out.join("");
}

function backBuses() {
  const out = [];
  // Autoregressive Feedback Loop along far back edge (LM Head -> Tokenizer / KV)
  out.push(
    T(
      [
        [118, LM_BASE.y, 18],
        [118, -68, 18],
        [-125, -68, 18],
        [-125, TOK_BASE.y, 18],
      ],
      1.9,
      { caps: false },
      { tone: "mid" },
    ),
  );
  // KV Cache <-> Q/K/V Attention twin conduits
  out.push(
    T(
      [
        [-52, KV_BASE.y + KV_BASE.d, 14],
        [-52, ATTN_BASE.y, 14],
      ],
      2.1,
      { caps: false },
      { tone: "hi" },
    ),
  );
  out.push(
    T(
      [
        [-30, KV_BASE.y + KV_BASE.d, 14],
        [-30, ATTN_BASE.y, 14],
      ],
      1.9,
      { caps: false },
      { tone: "hi" },
    ),
  );
  // Tokenizer -> Attention Q/K/V trunk
  out.push(
    T(
      [
        [TOK_BASE.x + TOK_BASE.w, -4, 14],
        [ATTN_BASE.x, -4, 14],
      ],
      2.4,
      { caps: false },
      { tone: "hi" },
    ),
  );
  // Attention -> SwiGLU FFN trunk
  out.push(
    T(
      [
        [ATTN_BASE.x + ATTN_BASE.w, -4, 14],
        [FFN_BASE.x, -4, 14],
      ],
      2.4,
      { caps: false },
      { tone: "hi" },
    ),
  );
  // FFN -> LM Head trunk
  out.push(
    T(
      [
        [FFN_BASE.x + FFN_BASE.w, -4, 14],
        [LM_BASE.x, -4, 14],
      ],
      2.4,
      { caps: false },
      { tone: "hi" },
    ),
  );
  // Telemetry capillary -> Latency Dial Gauge
  out.push(
    T(
      [
        [-28, 34, 8],
        [GAUGE_CENTER[0], 34, 8],
        [GAUGE_CENTER[0], GAUGE_CENTER[1], 8],
        [GAUGE_CENTER[0], GAUGE_CENTER[1], GAUGE_Z],
      ],
      1.3,
      { caps: false },
      { tone: "mid" },
    ),
  );
  return out.join("");
}

function tokenizerStation() {
  const out = [];
  out.push(S(k.slabOf(TOK_BASE, 0, 10, P, 4, 0.7), { tone: "mid", className: "stage-tokenizer" }));
  // Embedding Matrix Rack (tall back block)
  const emb = { x: TOK_BASE.x + 8, y: TOK_BASE.y + 8, w: 30, d: 24, r: 2 };
  out.push(S(k.slabOf(emb, 10, 40, P, 3, 0.5), { tone: "hi", crease: "lo", className: "stage-tokenizer" }));
  out.push(k.faceTextSvg(k.topMatrix([emb.x + 4, emb.y + 15], 50.3, P, "x"), "BPE", { size: 3.3, tone: "hi" }));
  // RoPE Rotary Positional Encoding Drum (front cylinder with knurls)
  const rx = TOK_BASE.x + 23;
  const ry = TOK_BASE.y + 52;
  out.push(S(k.cylinder(rx, ry, 12, 10, 16, P, 32, 0.5), { tone: "hi", className: "stage-tokenizer" }));
  out.push(L(k.knurl(rx, ry, 12, 14, 25, 24, P, 0.25), { tone: "lo" }));
  out.push(k.faceTextSvg(k.topMatrix([rx, ry + 1.5], 26.3, P, "x"), "RoPE", { size: 2.6, tone: "hi", anchor: "middle" }));
  out.push(
    k.faceTextSvg(
      k.topMatrix([TOK_BASE.x + 4, TOK_BASE.y + TOK_BASE.d + 9], 0.4, P, "x"),
      "TOKEN + RoPE",
      { size: 3.0, tone: "hi" },
    ),
  );
  return `<g data-stage="tokenizer" style="cursor:pointer">${out.join("")}</g>`;
}

function kvCacheBank() {
  const out = [];
  out.push(S(k.slabOf(KV_BASE, 0, 8, P, 3, 0.6), { tone: "mid", className: "stage-kv" }));
  for (let i = 0; i < 4; i++) {
    const fin = { x: KV_BASE.x + 6 + i * 16, y: KV_BASE.y + 5, w: 11, d: KV_BASE.d - 10, r: 1.5 };
    out.push(S(k.slabOf(fin, 8, 44, P, 2, 0.45), { tone: "hi", crease: "lo", className: "stage-kv" }));
    out.push(L(k.lineOnTop([fin.x + 2, fin.y + 8], [fin.x + fin.w - 2, fin.y + 8], 52.3, P), { tone: "mid" }));
  }
  out.push(
    k.faceTextSvg(
      k.topMatrix([KV_BASE.x + KV_BASE.w / 2, KV_BASE.y - 4], 0.4, P, "x"),
      "KV CACHE HBM",
      { size: 2.8, tone: "hi", anchor: "middle" },
    ),
  );
  return `<g data-stage="kv" style="cursor:pointer">${out.join("")}</g>`;
}

function attentionStation() {
  const out = [];
  out.push(S(k.slabOf(ATTN_BASE, 0, 9, P, 4, 0.6), { tone: "mid", className: "stage-attention" }));
  // Q, K, V Projection Prisms (back-to-front along Y)
  const qkv = [
    { name: "K", y: ATTN_BASE.y + 7, h: 36 },
    { name: "Q", y: ATTN_BASE.y + 23, h: 42 },
    { name: "V", y: ATTN_BASE.y + 39, h: 32 },
  ];
  qkv.forEach((p) => {
    const box = { x: ATTN_BASE.x + 8, y: p.y, w: 22, d: 12, r: 1.5 };
    out.push(S(k.slabOf(box, 9, p.h, P, 2, 0.45), { tone: "hi", crease: "lo", className: "stage-attention" }));
    out.push(k.faceTextSvg(k.topMatrix([box.x + 11, box.y + 8], 9.3 + p.h, P, "x"), p.name, { size: 3.2, tone: "hi", anchor: "middle" }));
  });
  // Scaled Dot-Product Attention & Causal Mask Matrix Block
  const mat = { x: ATTN_BASE.x + 36, y: ATTN_BASE.y + 10, w: 32, d: 38, r: 2 };
  out.push(S(k.slabOf(mat, 9, 46, P, 3, 0.5), { tone: "hi", crease: "lo", className: "stage-attention" }));
  out.push(L(k.planOutline(k.insetPlan(mat, 4), 55.2, P, 1), { tone: "lo" }));
  out.push(k.faceTextSvg(k.topMatrix([mat.x + 16, mat.y + 21], 55.3, P, "x"), "ATTN", { size: 3.1, tone: "hi", anchor: "middle" }));
  out.push(
    k.faceTextSvg(
      k.topMatrix([ATTN_BASE.x + 6, ATTN_BASE.y + ATTN_BASE.d + 9], 0.4, P, "x"),
      "QKV ATTENTION",
      { size: 3.0, tone: "hi" },
    ),
  );
  return `<g data-stage="attention" style="cursor:pointer">${out.join("")}</g>`;
}

function ffnAndResidualStation() {
  const out = [];
  out.push(S(k.slabOf(FFN_BASE, 0, 9, P, 4, 0.6), { tone: "mid", className: "stage-ffn" }));
  // 3 SwiGLU FFN Towers (GATE, UP, DOWN)
  const cols = [
    { name: "GATE", x: FFN_BASE.x + 7, h: 46 },
    { name: "UP", x: FFN_BASE.x + 25, h: 52 },
    { name: "DOWN", x: FFN_BASE.x + 43, h: 40 },
  ];
  cols.forEach((c) => {
    const col = { x: c.x, y: FFN_BASE.y + 14, w: 14, d: 44, r: 1.8 };
    out.push(S(k.slabOf(col, 9, c.h, P, 2, 0.45), { tone: "hi", crease: "lo", className: "stage-ffn" }));
    out.push(k.faceTextSvg(k.topMatrix([col.x + 7, col.y + 25], 9.3 + c.h, P, "x"), c.name[0], { size: 3.2, tone: "hi", anchor: "middle" }));
  });
  out.push(
    k.faceTextSvg(
      k.topMatrix([FFN_BASE.x + 4, FFN_BASE.y + FFN_BASE.d + 9], 0.4, P, "x"),
      "SwiGLU FFN",
      { size: 3.0, tone: "hi" },
    ),
  );
  return `<g data-stage="ffn" style="cursor:pointer">${out.join("")}</g>`;
}

function residualRailAndProbe() {
  const out = [];
  // Residual Stream Overhead Gantry Rail spanning Tokenizer -> LM Head
  out.push(S(k.cylinder(-138, -28, 3.4, 10, RAIL_Z - 10, P, 20), { tone: "mid", crease: "none" }));
  out.push(S(k.cylinder(134, -28, 3.4, 10, RAIL_Z - 10, P, 20), { tone: "mid", crease: "none" }));
  out.push(S(k.slabOf({ x: -142, y: -32, w: 280, d: 8, r: 2 }, RAIL_Z, 5, P, 3, 0.4), { tone: "mid" }));
  out.push(k.faceTextSvg(k.topMatrix([-2, -26], RAIL_Z + 5.3, P, "x"), "RESIDUAL STREAM  x + Attn(x) + FFN(x)", { size: 2.7, tone: "hi", anchor: "middle" }));

  // Sliding Stage Shuttle Carriage on the Residual Rail
  const shuttle =
    S(k.slabOf({ x: -8, y: -33, w: 16, d: 10, r: 2 }, RAIL_Z - 4, 12, P, 3, 0.4), { tone: "hi", lit: true }) +
    S(k.cylinder(0, -28, 1.6, 56, RAIL_Z - 56, P, 16), { tone: "hi", lit: true, crease: "none" });
  out.push(`<g data-part="stage-shuttle" transform="${k.translateAlong(P, [-124, 0, 0])}">${shuttle}</g>`);
  return out.join("");
}

function lmHeadStation() {
  const out = [];
  out.push(S(k.slabOf(LM_BASE, 0, 10, P, 4, 0.7), { tone: "mid", className: "stage-lmhead" }));
  const proj = { x: LM_BASE.x + 8, y: LM_BASE.y + 8, w: 34, d: 28, r: 2 };
  out.push(S(k.slabOf(proj, 10, 44, P, 3, 0.5), { tone: "hi", crease: "lo", className: "stage-lmhead" }));
  out.push(k.faceTextSvg(k.topMatrix([proj.x + 17, proj.y + 17], 54.3, P, "x"), "128K", { size: 3.2, tone: "hi", anchor: "middle" }));
  // Top-p / Temperature Sampler Drum
  const sx = LM_BASE.x + 25;
  const sy = LM_BASE.y + 54;
  out.push(S(k.cylinder(sx, sy, 11, 10, 18, P, 28, 0.5), { tone: "hi", className: "stage-lmhead" }));
  out.push(k.faceTextSvg(k.topMatrix([sx, sy + 1.5], 28.3, P, "x"), "TOP-P", { size: 2.4, tone: "hi", anchor: "middle" }));
  out.push(
    k.faceTextSvg(
      k.topMatrix([LM_BASE.x + 4, LM_BASE.y + LM_BASE.d + 9], 0.4, P, "x"),
      "LM HEAD",
      { size: 3.0, tone: "hi" },
    ),
  );
  return `<g data-stage="lmhead" style="cursor:pointer">${out.join("")}</g>`;
}

function latencyGauge() {
  const out = [];
  const [gx, gy] = GAUGE_CENTER;
  out.push(S(k.cylinder(gx, gy, 10, 0, 4, P, 28), { tone: "mid" }));
  out.push(S(k.cylinder(gx, gy, 3.0, 4, GAUGE_Z - 4, P, 20), { tone: "mid", crease: "none" }));
  out.push(S(k.cylinder(gx, gy, GAUGE_R, GAUGE_Z, 9, P, 56, 0.8), { tone: "hi", crease: "lo" }));
  const gTop = GAUGE_Z + 9;
  out.push(L(k.knurl(gx, gy, GAUGE_R, gTop - 3, gTop, 64, P, 0.25), { tone: "lo" }));
  out.push(L(k.ring(gx, gy, GAUGE_R - 2.2, gTop, P, 48), { tone: "lo" }));
  const ticks = k.radialTicks(gx, gy, GAUGE_R - 2.8, 36, 6, gTop, [1.2, 2.6], P, -Math.PI * 0.75, Math.PI * 1.5);
  out.push(L(ticks.minor, { tone: "lo" }), L(ticks.major, { tone: "mid" }));
  out.push(L(k.ring(gx, gy, 1.8, gTop, P, 16), { tone: "hi" }));
  out.push(k.faceTextSvg(k.topMatrix([gx, gy + 8], gTop, P, "x"), "ms/TOK", { size: 2.2, tone: "lo", anchor: "middle" }));
  out.push(`<path data-part="tok-needle" class="iso-line" data-tone="lit" data-free="start" d="${needleAt(0.08)}" style="stroke-width:1.25"/>`);
  return out.join("");
}

function needleAt(frac) {
  const angle = -Math.PI * 0.75 + frac * Math.PI * 1.5;
  const [gx, gy] = GAUGE_CENTER;
  const gTop = GAUGE_Z + 9.25;
  return k.lineOnTop(
    [gx - Math.sin(angle) * 3.2, gy + Math.cos(angle) * 3.2],
    [gx + Math.sin(angle) * (GAUGE_R - 3.6), gy - Math.cos(angle) * (GAUGE_R - 3.6)],
    gTop,
    P,
  );
}

const ROUTES = {
  0: [[-142, -4, 14.5], [-124, -4, 34], [-102, -4, 14.5]],
  1: [[-102, -4, 14.5], [-74, -4, 14.5], [-52, -16, 48], [-32, -4, 14.5]],
  2: [[-52, -52, 24], [-52, -24, 14.5], [12, -4, 14.5], [94, -4, 14.5], [118, 12, 28]],
  3: [[-6, -4, 14.5], [18, -14, 48], [44, -14, 54], [76, -4, 14.5]],
  4: [[118, -42, 18.5], [118, -68, 18.5], [-52, -68, 18.5], [-52, -50, 42], [-30, -24, 14.5]],
};

const svg = k.figureSvg({
  width: WIDTH,
  height: HEIGHT,
  label:
    "Isometric LLM Core & Transformer Rig: BPE Tokenizer & RoPE, KV Cache HBM Bank, Multi-Head QKV Attention, SwiGLU FFN + Residual Stream Rail, Autoregressive LM Head, and ms/tok Dial Gauge.",
  body: [
    plate(),
    backBuses(),
    kvCacheBank(),
    tokenizerStation(),
    attentionStation(),
    ffnAndResidualStation(),
    lmHeadStation(),
    residualRailAndProbe(),
    latencyGauge(),
    `<g data-part="bus-pulses"></g>`,
  ],
});

const live = `
const P = ${JSON.stringify(P)};
const MODES = ${JSON.stringify(MODES)};
const ROUTES = ${JSON.stringify(ROUTES)};
const GAUGE_CENTER = ${JSON.stringify(GAUGE_CENTER)};
const GAUGE_Z = ${GAUGE_Z};
const GAUGE_R = ${GAUGE_R};
const needleAt = ${needleAt.toString().replace("k.lineOnTop", "lineOnTop")};
const svg = document.querySelector(".iso-svg");
const readout = document.querySelector("[data-readout]");
const noteEl = document.querySelector("[data-note]");
const controls = [...document.querySelectorAll("[data-mode]")];
const themeBtn = document.querySelector("[data-theme-toggle]");
const shuttle = svg.querySelector('[data-part="stage-shuttle"]');
const needle = svg.querySelector('[data-part="tok-needle"]');
const pulsesGroup = svg.querySelector('[data-part="bus-pulses"]');
const still = matchMedia("(prefers-reduced-motion: reduce)");

function sampleRoute(pts, u) {
  const segs = [];
  let total = 0;
  for (let i = 1; i < pts.length; i++) {
    const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1], pts[i][2] - pts[i - 1][2]);
    segs.push(d);
    total += d;
  }
  let target = ((u % 1) + 1) % 1 * total;
  for (let i = 0; i < segs.length; i++) {
    if (target <= segs[i] || i === segs.length - 1) {
      const f = segs[i] ? target / segs[i] : 0;
      return [
        pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f,
        pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f,
        pts[i][2] + (pts[i + 1][2] - pts[i][2]) * f,
      ];
    }
    target -= segs[i];
  }
  return pts[0];
}

let activeIdx = 2;
let cur = { shuttleX: MODES[2].shuttleX, frac: MODES[2].gaugeFrac };
let clock = 0;
let lastTs = 0;

function applyLit(mode) {
  svg.querySelectorAll("[data-stage]").forEach((el) => {
    const lit = el.getAttribute("data-stage") === mode.litStage;
    el.querySelectorAll(".iso-solid").forEach((s) => {
      if (lit) s.setAttribute("data-lit", "");
      else s.removeAttribute("data-lit");
    });
  });
}

function selectMode(idx) {
  activeIdx = Math.max(0, Math.min(MODES.length - 1, idx));
  const m = MODES[activeIdx];
  controls.forEach((btn, i) => btn.setAttribute("aria-pressed", i === activeIdx ? "true" : "false"));
  applyLit(m);
  if (noteEl) noteEl.textContent = m.note;
  readout.textContent = m.readoutText;
}

function renderFrame(dt) {
  const m = MODES[activeIdx];
  const kEase = still.matches ? 1 : 1 - Math.exp(-dt / 0.24);
  cur.shuttleX += (m.shuttleX - cur.shuttleX) * kEase;
  cur.frac += (m.gaugeFrac - cur.frac) * kEase;

  shuttle.setAttribute("transform", translateAlong(P, [cur.shuttleX, 0, 0]));
  needle.setAttribute("d", needleAt(cur.frac));
  needle.setAttribute("data-tone", m.statusTone === "red" ? "red" : "lit");

  const speed = m.id === "kv128k" ? 0.22 : m.id === "prefill" ? 0.65 : 0.48;
  clock += still.matches ? 0 : dt * speed;
  const route = ROUTES[activeIdx];
  const dots = [];
  for (let i = 0; i < 4; i++) {
    const [px, py] = iso(sampleRoute(route, clock + i / 4), P);
    dots.push('<circle cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) + '" r="2.6" fill="var(--anatomy-' + m.statusTone + ')"/>');
  }
  pulsesGroup.innerHTML = dots.join("");
}

function tick(ts) {
  const dt = lastTs ? Math.min((ts - lastTs) / 1000, 0.05) : 0.016;
  lastTs = ts;
  renderFrame(dt);
  requestAnimationFrame(tick);
}

controls.forEach((btn, i) => btn.addEventListener("click", () => selectMode(i)));
svg.querySelector('[data-stage="tokenizer"]')?.addEventListener("click", () => selectMode(0));
svg.querySelector('[data-stage="attention"]')?.addEventListener("click", () => selectMode(1));
svg.querySelector('[data-stage="lmhead"]')?.addEventListener("click", () => selectMode(2));
svg.querySelector('[data-stage="ffn"]')?.addEventListener("click", () => selectMode(3));
svg.querySelector('[data-stage="kv"]')?.addEventListener("click", () => selectMode(4));

document.addEventListener("keydown", (e) => {
  if (e.key >= "1" && e.key <= "5") selectMode(Number(e.key) - 1);
  if (e.key === "ArrowRight") selectMode((activeIdx + 1) % MODES.length);
  if (e.key === "ArrowLeft") selectMode((activeIdx - 1 + MODES.length) % MODES.length);
});

function setTheme(next) {
  document.body.setAttribute("data-theme", next);
  if (themeBtn) themeBtn.textContent = next === "light" ? "Dark" : "Light";
}
themeBtn?.addEventListener("click", () => setTheme(document.body.getAttribute("data-theme") === "light" ? "dark" : "light"));
const qpTheme = new URLSearchParams(location.search).get("theme");
if (qpTheme === "light" || qpTheme === "dark") setTheme(qpTheme);
window.addEventListener("message", (ev) => {
  if (ev.data && (ev.data.theme === "light" || ev.data.theme === "dark")) setTheme(ev.data.theme);
});

selectMode(2);
requestAnimationFrame(tick);
`;

const controlsBar = `
<div class="lab-toolbar">
  <div class="lab-pills">
    ${MODES.map(
      (m, i) => `<button type="button" class="lab-pill" data-mode="${m.id}" aria-pressed="${i === 2 ? "true" : "false"}">${m.label}</button>`,
    ).join("")}
  </div>
  <button type="button" class="lab-pill" data-theme-toggle>${theme === "light" ? "Dark" : "Light"}</button>
</div>
<p class="lab-note" data-note>${MODES[2].note}</p>
`;

const plateCard = k.plateHtml({
  fig: "Fig 03 · LLM Core & Transformer",
  title: "Transformer Inference & KV Cache Architecture",
  hint: "Click Token/RoPE · KV HBM · QKV · FFN · LM Head",
  readout: "DECODE · 14.7 ms/tok · 68 tok/s · KV Cache Hit",
  keys: [
    { mark: "green", label: "Fast Tokenize / KV Cache Hit Decode (68 tok/s)" },
    { mark: "blue", label: "Parallel Prefill QKV & SwiGLU FFN Compute" },
    { mark: "red", label: "128K Context KV Pressure (Memory-BW bound, 11 tok/s)" },
  ],
  caption:
    "Giải phẫu lõi Transformer: Prompt qua BPE Tokenizer + RoPE → Multi-Head QKV Attention đọc/ghi KV Cache HBM → SwiGLU FFN + đường Residual Stream xuyên tầng → LM Head Top-p Sampler hồi tiếp tự hồi quy.",
  body: `<div class="iso-stage">${svg}</div>`,
});

const extraCss = `
<style>
.iso-page{width:min(820px,100% - 24px);margin:18px auto 32px}
.lab-toolbar{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px}
.lab-pills{display:flex;flex-wrap:wrap;gap:6px}
.lab-pill{background:var(--anatomy-card);color:var(--anatomy-text);border:1px solid var(--anatomy-lo);padding:6px 11px;font:12px/1.2 var(--anatomy-mono);cursor:pointer;transition:all .16s ease}
.lab-pill:hover{border-color:var(--anatomy-hi);color:var(--anatomy-strong)}
.lab-pill[aria-pressed="true"]{background:var(--anatomy-strong);color:var(--anatomy-page);border-color:var(--anatomy-strong)}
.lab-note{margin:0 0 12px;font-size:12.5px;color:var(--anatomy-text);font-family:var(--anatomy-mono)}
.iso-figure{margin:0}
</style>`;

const html = k
  .pageHtml({
    title: "Kiến trúc LLM · Transformer Core Rig (Anatomy)",
    theme,
    body: controlsBar + plateCard,
    script: kitScript() + live,
    width: 820,
  })
  .replace("</head>", `${extraCss}</head>`);

for (const dir of OUT_DIRS) {
  mkdirSync(dir, { recursive: true });
  const target = join(dir, "llm-transformer-rig.html");
  writeFileSync(target, html, "utf8");
  console.log("wrote", target);
}
