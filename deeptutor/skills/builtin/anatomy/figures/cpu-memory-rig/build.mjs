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

const PLATE = { x: -162, y: -74, w: 324, d: 148, r: 9 };
const PLATE_H = 12;
const FOOT_H = 5;

const P = k.fitProjection(
  [
    ...k.boxCorners(PLATE, -PLATE_H - FOOT_H, 0),
    [-124, -46, 78],
    [122, -32, 86],
    [40, 36, 94],
  ],
  WIDTH,
  HEIGHT,
  { pad: 30, azimuth: 42 },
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
    id: "l1",
    label: "1 · L1 Cache Hit (1 ns)",
    latencyNs: 1,
    cycles: 4,
    cpi: "1.05",
    ipc: "0.95",
    tierIndex: 0,
    shuttleX: 0,
    probeZ: 49,
    litStage: "cache",
    statusTone: "green",
    note: "L1 Hit (32 KB, 1 ns · 4 cycles): Lệnh chạy thẳng từ ALU -> IPC 0.95 (Full Speed).",
  },
  {
    id: "l2",
    label: "2 · L2 Cache Hit (4 ns)",
    latencyNs: 4,
    cycles: 16,
    cpi: "1.40",
    ipc: "0.71",
    tierIndex: 1,
    shuttleX: 27,
    probeZ: 39,
    litStage: "cache",
    statusTone: "blue",
    note: "L2 Hit (512 KB, 4 ns · 16 cycles): Out-of-order CPU che phần lớn độ trễ bằng ROB.",
  },
  {
    id: "l3",
    label: "3 · L3 Shared Hit (12 ns)",
    latencyNs: 12,
    cycles: 48,
    cpi: "2.30",
    ipc: "0.43",
    tierIndex: 2,
    shuttleX: 57,
    probeZ: 29,
    litStage: "cache",
    statusTone: "blue",
    note: "L3 Hit (16 MB, 12 ns · 48 cycles): Chờ ring/mesh bus giữa các core, bắt đầu nghẽn pipeline.",
  },
  {
    id: "dram",
    label: "4 · DDR5 Cold Miss (100 ns)",
    latencyNs: 100,
    cycles: 400,
    cpi: "9.50",
    ipc: "0.11",
    tierIndex: 3,
    shuttleX: 103,
    probeZ: 54,
    litStage: "dram",
    statusTone: "red",
    note: "DRAM Cold Miss (100 ns · 400 cycles): CPU đứng hình (Stalled) chờ thanh DDR5 nạp cache line 64B!",
  },
];

// Geometry constants
const CPU_BASE = { x: -136, y: -38, w: 84, d: 68, r: 4 };
const RAIL_Y = [-24, 10];
const TIERS = [
  { name: "L1", x: -12, y: -30, w: 18, d: 34, h: 44 },
  { name: "L2", x: 14, y: -30, w: 20, d: 34, h: 34 },
  { name: "L3", x: 42, y: -30, w: 24, d: 34, h: 24 },
];
const PROBE_POST = [-24, -44];
const PROBE_ARM_Z = 78;
const GAUGE_CENTER = [26, 36];
const GAUGE_Z = 36;
const GAUGE_R = 19;
const DRAM_SOCKETS = { x: 92, y: -42, w: 48, d: 78, r: 4 };

function backBuses() {
  const out = [];
  // CPU -> L1/L2/L3 Front-Side Data Bus
  out.push(
    T(
      [
        [CPU_BASE.x + CPU_BASE.w, -14, 14],
        [-30, -14, 14],
        [-12, -14, 14],
      ],
      2.3,
      { caps: false },
      { tone: "hi" },
    ),
  );
  // Memory Channel Bus: L3 -> DDR5 Memory Controller (twin parallel cables)
  out.push(
    T(
      [
        [66, -18, 12],
        [78, -18, 12],
        [DRAM_SOCKETS.x, -18, 12],
      ],
      2.0,
      { caps: false },
      { tone: "hi" },
    ),
  );
  out.push(
    T(
      [
        [66, -6, 10],
        [78, -6, 10],
        [DRAM_SOCKETS.x, -6, 10],
      ],
      1.7,
      { caps: false },
      { tone: "mid" },
    ),
  );
  // Stall telemetry capillary to Latency Gauge
  out.push(
    T(
      [
        [-94, 30, 8],
        [-20, 36, 8],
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
  const strip = { x: -136, y: PLATE.y + PLATE.d - 14, w: 272, d: 7, r: 1 };
  out.push(S(k.slabOf(strip, 0, 0.7, P, 3), { tone: "lo", crease: "none" }));
  const ticks = k.topTicks(strip.x + 6, strip.x + strip.w - 6, 4, 5, strip.y + 0.8, 0.7, [2, 3.6], P);
  out.push(L(ticks.minor, { tone: "lo" }), L(ticks.major, { tone: "mid" }));
  return out.join("");
}

function cpuPipelineStation() {
  const out = [];
  // Substrate socket base
  out.push(S(k.slabOf(CPU_BASE, 0, 11, P, 5, 0.8), { tone: "mid", className: "stage-cpu" }));
  // Twin precision rails
  for (const ry of RAIL_Y) {
    out.push(S(k.slabOf({ x: CPU_BASE.x + 6, y: ry, w: CPU_BASE.w - 12, d: 3.5, r: 0.8 }, 11, 3, P, 2), { tone: "mid" }));
  }
  // 4 CPU pipeline stages: IF -> ID -> EX -> WB
  const stages = ["IF", "ID", "EX", "WB"];
  stages.forEach((label, i) => {
    const st = { x: CPU_BASE.x + 8 + i * 18, y: -18, w: 14, d: 24, r: 1.5 };
    out.push(S(k.slabOf(st, 14, 14, P, 3, 0.5), { tone: "hi", crease: "lo" }));
    out.push(k.faceTextSvg(k.topMatrix([st.x + 3.5, st.y + 15], 28.2, P, "x"), label, { size: 3.2, tone: "hi" }));
  });
  // Clock crystal oscillator cylinder on front-left of CPU
  const osc = [CPU_BASE.x + 18, CPU_BASE.y + CPU_BASE.d - 11];
  out.push(S(k.cylinder(osc[0], osc[1], 7.5, 11, 9, P, 28, 0.5), { tone: "hi" }));
  out.push(L(k.knurl(osc[0], osc[1], 7.5, 14, 20, 24, P, 0.25), { tone: "lo" }));
  out.push(k.faceTextSvg(k.topMatrix([CPU_BASE.x + 6, CPU_BASE.y + CPU_BASE.d + 9], 0.4, P, "x"), "4.0 GHz CPU", { size: 3.1, tone: "hi" }));
  return `<g data-stage="cpu">${out.join("")}</g>`;
}

function cacheTowersAndProbe() {
  const out = [];
  // Cache substrate pad
  out.push(S(k.slabOf({ x: -18, y: -36, w: 90, d: 48, r: 4 }, 0, 5, P, 4, 0.5), { tone: "mid", className: "stage-cache" }));
  // L1, L2, L3 Stepped Silicon Towers (back-to-front left-to-right)
  TIERS.forEach((t, idx) => {
    out.push(
      `<g data-part="tier-${idx}" data-stage="cache" style="cursor:pointer">` +
        S(k.slabOf({ x: t.x, y: t.y, w: t.w, d: t.d, r: 2 }, 5, t.h, P, 3, 0.6), { tone: "hi", crease: "lo", className: "stage-cache" }) +
        L(k.planOutline(k.insetPlan({ x: t.x, y: t.y, w: t.w, d: t.d, r: 2 }, 2.5), 5 + t.h, P, 2), { tone: "faint" }) +
        k.faceTextSvg(k.topMatrix([t.x + 3.5, t.y + t.d - 6], 5.3 + t.h, P, "x"), t.name, { size: 3.3, tone: "hi" }) +
      `</g>`,
    );
  });

  // Probe gantry post behind L1 + sliding horizontal probe bridge
  out.push(S(k.cylinder(PROBE_POST[0], PROBE_POST[1], 5.5, 0, 6, P, 24), { tone: "mid" }));
  out.push(S(k.cylinder(PROBE_POST[0], PROBE_POST[1], 3.2, 6, PROBE_ARM_Z, P, 24), { tone: "mid", crease: "none" }));
  out.push(S(k.slabOf({ x: PROBE_POST[0] - 4, y: -18, w: 142, d: 9, r: 2 }, PROBE_ARM_Z, 5, P, 3, 0.4), { tone: "mid" }));

  // Sliding probe carriage + plunger needle hovering over L1/L2/L3/DRAM bus
  const probeHead =
    S(k.slabOf({ x: -10, y: -19, w: 14, d: 11, r: 2 }, PROBE_ARM_Z - 4, 12, P, 3, 0.4), { tone: "hi" }) +
    `<g data-part="probe-tip" transform="${k.translateAlong(P, [0, 0, 44])}">` +
      S(k.cylinder(-3, -13, 1.5, 0, 32, P, 16), { tone: "hi", lit: true, crease: "none" }) +
    `</g>`;
  out.push(`<g data-part="probe-carriage" transform="${k.translateAlong(P, [0, 0, 0])}">${probeHead}</g>`);
  return out.join("");
}

function dramBankStation() {
  const out = [];
  out.push(S(k.slabOf(DRAM_SOCKETS, 0, 10, P, 4, 0.7), { tone: "mid", className: "stage-dram" }));
  // 4 Vertical DDR5 DIMM Modules
  for (let i = 0; i < 4; i++) {
    const dimm = { x: DRAM_SOCKETS.x + 8 + i * 9.5, y: DRAM_SOCKETS.y + 8, w: 5.2, d: DRAM_SOCKETS.d - 16, r: 1 };
    out.push(S(k.slabOf(dimm, 10, 44, P, 2, 0.35), { tone: "hi", crease: "lo", className: "stage-dram" }));
    out.push(L(k.lineOnTop([dimm.x + 2.6, dimm.y + 4], [dimm.x + 2.6, dimm.y + dimm.d - 4], 54.2, P), { tone: "mid" }));
  }
  out.push(k.faceTextSvg(k.topMatrix([DRAM_SOCKETS.x + 4, DRAM_SOCKETS.y + DRAM_SOCKETS.d + 9], 0.4, P, "x"), "DDR5 DRAM", { size: 3.1, tone: "hi" }));
  return `<g data-stage="dram" style="cursor:pointer">${out.join("")}</g>`;
}

function stallDialGauge() {
  const out = [];
  const [gx, gy] = GAUGE_CENTER;
  out.push(S(k.cylinder(gx, gy, 11, 0, 4, P, 28), { tone: "mid" }));
  out.push(S(k.cylinder(gx, gy, 3.2, 4, GAUGE_Z - 4, P, 20), { tone: "mid", crease: "none" }));
  out.push(S(k.cylinder(gx, gy, GAUGE_R, GAUGE_Z, 9, P, 56, 0.8), { tone: "hi", crease: "lo" }));
  const gTop = GAUGE_Z + 9;
  out.push(L(k.knurl(gx, gy, GAUGE_R, gTop - 3, gTop, 64, P, 0.25), { tone: "lo" }));
  out.push(L(k.ring(gx, gy, GAUGE_R - 2.2, gTop, P, 48), { tone: "lo" }));
  const ticks = k.radialTicks(gx, gy, GAUGE_R - 2.8, 36, 6, gTop, [1.2, 2.6], P, -Math.PI * 0.75, Math.PI * 1.5);
  out.push(L(ticks.minor, { tone: "lo" }), L(ticks.major, { tone: "mid" }));
  out.push(L(k.ring(gx, gy, 1.8, gTop, P, 16), { tone: "hi" }));
  out.push(k.faceTextSvg(k.topMatrix([gx, gy + 8.5], gTop, P, "x"), "WAIT ns", { size: 2.3, tone: "lo", anchor: "middle" }));
  out.push(`<path data-part="ns-needle" class="iso-line" data-tone="lit" data-free="start" d="${needleAt(0.05)}" style="stroke-width:1.25"/>`);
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
  0: [[-52, -14, 14.5], [-12, -14, 14.5], [-3, -14, 49.5]],
  1: [[-52, -14, 14.5], [14, -14, 14.5], [24, -14, 39.5]],
  2: [[-52, -14, 14.5], [42, -14, 14.5], [54, -14, 29.5]],
  3: [[-52, -14, 14.5], [66, -18, 12.5], [DRAM_SOCKETS.x, -18, 12.5], [DRAM_SOCKETS.x + 24, -10, 48]],
};

const svg = k.figureSvg({
  width: WIDTH,
  height: HEIGHT,
  label:
    "Isometric Computer Architecture rig: 4-stage CPU pipeline (IF/ID/EX/WB), L1/L2/L3 cache towers, suspended bus probe, DDR5 DRAM bank, and stall latency gauge.",
  body: [
    plate(),
    backBuses(),
    cpuPipelineStation(),
    dramBankStation(),
    cacheTowersAndProbe(),
    stallDialGauge(),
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
const probeCarriage = svg.querySelector('[data-part="probe-carriage"]');
const probeTip = svg.querySelector('[data-part="probe-tip"]');
const needle = svg.querySelector('[data-part="ns-needle"]');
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

let activeIdx = 0;
let cur = { shuttleX: 0, probeZ: 49, ns: 1 };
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
  readout.textContent =
    m.id.toUpperCase() + " · " + m.latencyNs + " ns (" + m.cycles + " cycles) · IPC " + m.ipc;
}

function renderFrame(dt) {
  const m = MODES[activeIdx];
  const kEase = still.matches ? 1 : 1 - Math.exp(-dt / 0.24);
  cur.shuttleX += (m.shuttleX - cur.shuttleX) * kEase;
  cur.probeZ += (m.probeZ - cur.probeZ) * kEase;
  cur.ns += (m.latencyNs - cur.ns) * kEase;

  probeCarriage.setAttribute("transform", translateAlong(P, [cur.shuttleX, 0, 0]));
  probeTip.setAttribute("transform", translateAlong(P, [0, 0, cur.probeZ]));
  const frac = Math.min(1, Math.log10(Math.max(1, cur.ns)) / Math.log10(120));
  needle.setAttribute("d", needleAt(frac));
  needle.setAttribute("data-tone", m.statusTone === "red" ? "red" : "lit");

  const speed = m.id === "dram" ? 0.20 : 0.48;
  clock += still.matches ? 0 : dt * speed;
  const route = ROUTES[activeIdx];
  const dots = [];
  for (let i = 0; i < 3; i++) {
    const [px, py] = iso(sampleRoute(route, clock + i / 3), P);
    dots.push('<circle cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) + '" r="2.7" fill="var(--anatomy-' + m.statusTone + ')"/>');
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
svg.querySelector('[data-part="tier-0"]')?.addEventListener("click", () => selectMode(0));
svg.querySelector('[data-part="tier-1"]')?.addEventListener("click", () => selectMode(1));
svg.querySelector('[data-part="tier-2"]')?.addEventListener("click", () => selectMode(2));
svg.querySelector('[data-stage="dram"]')?.addEventListener("click", () => selectMode(3));

document.addEventListener("keydown", (e) => {
  if (e.key >= "1" && e.key <= "4") selectMode(Number(e.key) - 1);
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

selectMode(0);
requestAnimationFrame(tick);
`;

const controlsBar = `
<div class="lab-toolbar">
  <div class="lab-pills">
    ${MODES.map(
      (m, i) => `<button type="button" class="lab-pill" data-mode="${m.id}" aria-pressed="${i === 0 ? "true" : "false"}">${m.label}</button>`,
    ).join("")}
  </div>
  <button type="button" class="lab-pill" data-theme-toggle>${theme === "light" ? "Dark" : "Light"}</button>
</div>
<p class="lab-note" data-note>${MODES[0].note}</p>
`;

const plateCard = k.plateHtml({
  fig: "Fig 02 · Computer Architecture",
  title: "CPU Pipeline & Memory Hierarchy",
  hint: "Click L1 / L2 / L3 / DDR5",
  readout: "L1 · 1 ns (4 cycles) · IPC 0.95",
  keys: [
    { mark: "green", label: "Fast L1 cache hit (4 CPU cycles)" },
    { mark: "blue", label: "Shared L2/L3 cache fetch (16–48 cycles)" },
    { mark: "red", label: "DDR5 cold miss stall (400 CPU cycles)" },
  ],
  caption:
    "Bàn đo Kiến trúc Máy tính: CPU 4-stage pipeline (IF/ID/EX/WB) nối trực tiếp tháp cache L1/L2/L3 và ngân hàng DDR5 DRAM; đầu đo và kim đồng hồ phản ánh tức thì chu kỳ chờ (CPU stall).",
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
    title: "Kiến trúc Máy tính · CPU & Memory Rig (Anatomy)",
    theme,
    body: controlsBar + plateCard,
    script: kitScript() + live,
    width: 820,
  })
  .replace("</head>", `${extraCss}</head>`);

for (const dir of OUT_DIRS) {
  mkdirSync(dir, { recursive: true });
  const target = join(dir, "cpu-memory-rig.html");
  writeFileSync(target, html, "utf8");
  console.log("wrote", target);
}
