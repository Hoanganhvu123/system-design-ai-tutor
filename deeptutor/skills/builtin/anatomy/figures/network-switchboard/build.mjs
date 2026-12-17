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
    [-125, -45, 76],
    [125, 25, 86],
    [98, -28, 92],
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

const SCENARIOS = [
  {
    id: "normal",
    label: "1 · Bình thường",
    qps: 5000,
    hitPct: 96,
    dropPct: 0,
    dbQps: 200,
    p99Ms: 14,
    bucketLevel: 0.92,
    carriageShift: 0,
    cacheLift: [4, 2, 0, 0],
    litStage: "cache",
    statusTone: "green",
    note: "Cache hit 96% -> DB chỉ gánh 200 QPS, token bucket còn đầy 92%.",
  },
  {
    id: "flash",
    label: "2 · Flash Sale 10x",
    qps: 50000,
    hitPct: 98,
    dropPct: 0,
    dbQps: 1000,
    p99Ms: 28,
    bucketLevel: 0.64,
    carriageShift: 8,
    cacheLift: [7, 7, 5, 3],
    litStage: "router",
    statusTone: "blue",
    note: "50k QPS đổ vào L7 Router, edge Redis hấp thụ 98%, DB ổn định 1,000 QPS.",
  },
  {
    id: "stampede",
    label: "3 · Cache Stampede",
    qps: 50000,
    hitPct: 40,
    dropPct: 0,
    dbQps: 30000,
    p99Ms: 420,
    bucketLevel: 0.85,
    carriageShift: 18,
    cacheLift: [0, 0, 0, 0],
    litStage: "db",
    statusTone: "red",
    note: "Hot key hết hạn không có lock -> 30,000 QPS xuyên thẳng xuống DB, p99 vọt 420 ms!",
  },
  {
    id: "shielded",
    label: "4 · Rate Limit + Singleflight",
    qps: 50000,
    hitPct: 96.5,
    dropPct: 32,
    dbQps: 1190,
    p99Ms: 35,
    bucketLevel: 0.28,
    carriageShift: -8,
    cacheLift: [6, 6, 4, 2],
    litStage: "limiter",
    statusTone: "green",
    note: "Token bucket xả tải 32% (HTTP 429) + singleflight gộp miss -> DB an toàn 1,190 QPS.",
  },
];

// Coordinates of the 4 stations along the bench
const LIM_CENTER = [-116, 4];
const ROUTER_BOX = { x: -56, y: -32, w: 46, d: 64, r: 3 };
const CACHE_BASE = { x: 18, y: -34, w: 50, d: 52, r: 3 };
const DB_CENTER = [118, -16];
const GAUGE_CENTER = [118, 36];
const GAUGE_Z = 42;
const GAUGE_R = 19;

// Conduits (back layer before front towers)
function backConduits() {
  const out = [];
  // Ingress fiber into Token Bucket Limiter (from back-left edge)
  out.push(
    T(
      [
        [-152, -26, 4],
        [-138, -26, 4],
        [-134, -14, 14],
        [LIM_CENTER[0], -10, 14],
      ],
      2.1,
      { rings: { pitch: 3.4, twist: 0.5, cross: true, tone: "mid" } },
      { tone: "hi" },
    ),
  );
  // Overflow 429 shed vent tube (to front-left port)
  out.push(
    T(
      [
        [LIM_CENTER[0], LIM_CENTER[1] + 12, 16],
        [LIM_CENTER[0], 42, 16],
        [-126, 52, 4],
        [-150, 52, 4],
      ],
      1.8,
      { caps: [false, true] },
      { tone: "mid" },
    ),
  );
  // Trunk 1: Limiter -> L7 Router
  out.push(
    T(
      [
        [LIM_CENTER[0] + 12, LIM_CENTER[1], 14],
        [-84, 4, 14],
        [-72, 0, 10],
        [ROUTER_BOX.x, 0, 10],
      ],
      2.2,
      { caps: false },
      { tone: "hi" },
    ),
  );
  // Trunk 2: L7 Router -> Redis Cache Bank
  out.push(
    T(
      [
        [ROUTER_BOX.x + ROUTER_BOX.w, -14, 14],
        [2, -14, 14],
        [CACHE_BASE.x, -14, 14],
      ],
      2.0,
      { caps: false },
      { tone: "hi" },
    ),
  );
  // Trunk 3: Router/Cache -> DB Cylinders (Miss / Write path)
  out.push(
    T(
      [
        [ROUTER_BOX.x + ROUTER_BOX.w, 16, 8],
        [10, 26, 8],
        [82, 26, 8],
        [94, -12, 14],
        [DB_CENTER[0] - 18, DB_CENTER[1], 14],
      ],
      2.0,
      { caps: false },
      { tone: "hi" },
    ),
  );
  // Telemetry capillary from DB to p99 Dial Gauge
  out.push(
    T(
      [
        [DB_CENTER[0], DB_CENTER[1] + 18, 12],
        [DB_CENTER[0], 14, 12],
        [GAUGE_CENTER[0], GAUGE_CENTER[1], 12],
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
  // Ruler along front edge
  const strip = { x: -136, y: PLATE.y + PLATE.d - 14, w: 272, d: 7, r: 1 };
  out.push(S(k.slabOf(strip, 0, 0.7, P, 3), { tone: "lo", crease: "none" }));
  const ticks = k.topTicks(strip.x + 6, strip.x + strip.w - 6, 4, 5, strip.y + 0.8, 0.7, [2, 3.6], P);
  out.push(L(ticks.minor, { tone: "lo" }), L(ticks.major, { tone: "mid" }));
  return out.join("");
}

function rateLimiterStation() {
  const out = [];
  const [cx, cy] = LIM_CENTER;
  const base = { x: cx - 20, y: cy - 22, w: 40, d: 44, r: 4 };
  out.push(S(k.slabOf(base, 0, 10, P, 5, 0.7), { tone: "mid", className: "stage-limiter" }));
  out.push(D([at([base.x + 5, base.y + 5, 10]), at([base.x + base.w - 5, base.y + base.d - 5, 10])], { size: 0.45 }));
  // Outer protective bucket cylinder
  out.push(S(k.cylinder(cx, cy, 14, 10, 42, P, 36, 0.6), { tone: "hi", crease: "lo", className: "stage-limiter" }));
  out.push(L(k.sideArc(cx, cy, 14, 24, P, 24), { tone: "faint" }));
  out.push(L(k.sideArc(cx, cy, 14, 38, P, 24), { tone: "faint" }));
  // Moving token piston (animated vertically in z=14..48)
  const piston = S(k.cylinder(cx, cy, 10.5, 0, 7, P, 32, 0.5), { tone: "hi", lit: true });
  out.push(`<g data-part="bucket-piston" transform="${k.translateAlong(P, [0, 0, 42])}">${piston}</g>`);
  // Top knurled valve collar
  out.push(S(k.cylinder(cx, cy, 15.2, 52, 6, P, 40, 0.7), { tone: "hi" }));
  out.push(L(k.knurl(cx, cy, 15.2, 52, 58, 44, P, 0.35), { tone: "lo" }));
  out.push(k.faceTextSvg(k.topMatrix([cx - 12, cy + 28], 0.4, P, "x"), "LIMITER", { size: 3.1, tone: "hi" }));
  return `<g data-stage="limiter" style="cursor:pointer">${out.join("")}</g>`;
}

function l7RouterStation() {
  const out = [];
  out.push(S(k.slabOf(ROUTER_BOX, 0, 22, P, 4, 0.8), { tone: "mid", className: "stage-router" }));
  out.push(L(k.planOutline(k.insetPlan(ROUTER_BOX, 3), 22, P, 3), { tone: "faint" }));
  // Rails for routing selector shuttle
  for (const x of [ROUTER_BOX.x + 8, ROUTER_BOX.x + ROUTER_BOX.w - 8]) {
    out.push(S(k.slabOf({ x: x - 1.5, y: ROUTER_BOX.y + 6, w: 3, d: ROUTER_BOX.d - 12, r: 0.8 }, 22, 3.5, P, 2), { tone: "mid" }));
  }
  // Sliding switching shuttle
  const shuttle = S(k.slabOf({ x: ROUTER_BOX.x + 6, y: -9, w: ROUTER_BOX.w - 12, d: 18, r: 2 }, 25.5, 9, P, 4, 0.5), {
    tone: "hi",
    lit: true,
  });
  out.push(`<g data-part="router-shuttle" transform="${k.translateAlong(P, [0, 0, 0])}">${shuttle}</g>`);
  // Front port LEDs
  const portDots = k.dotGrid(ROUTER_BOX.x + 8, ROUTER_BOX.y + ROUTER_BOX.d - 7, 5, 1, 7.5, 22.3, P);
  out.push(D(portDots, { size: 0.85, tone: "hi", pulse: true }));
  out.push(k.faceTextSvg(k.topMatrix([ROUTER_BOX.x + 4, ROUTER_BOX.y + ROUTER_BOX.d + 9], 0.4, P, "x"), "L7 ROUTER", { size: 3.1, tone: "hi" }));
  return `<g data-stage="router" style="cursor:pointer">${out.join("")}</g>`;
}

function redisCacheStation() {
  const out = [];
  out.push(S(k.slabOf(CACHE_BASE, 0, 8, P, 4, 0.6), { tone: "mid", className: "stage-cache" }));
  // 4 Redis shard blades sorted back-to-front
  for (let i = 0; i < 4; i++) {
    const bladePlan = {
      x: CACHE_BASE.x + 5 + i * 10.5,
      y: CACHE_BASE.y + 6,
      w: 8,
      d: CACHE_BASE.d - 12,
      r: 1.4,
    };
    const bladeSvg =
      S(k.slabOf(bladePlan, 8, 34, P, 3, 0.5), { tone: "hi", crease: "lo" }) +
      L(k.lineOnTop([bladePlan.x + 2, bladePlan.y + 4], [bladePlan.x + 2, bladePlan.y + bladePlan.d - 4], 42, P), { tone: "mid" });
    out.push(`<g data-part="cache-blade-${i}" transform="${k.translateAlong(P, [0, 0, SCENARIOS[0].cacheLift[i]])}">${bladeSvg}</g>`);
  }
  out.push(k.faceTextSvg(k.topMatrix([CACHE_BASE.x + 2, CACHE_BASE.y + CACHE_BASE.d + 9], 0.4, P, "x"), "REDIS CACHE", { size: 3.1, tone: "hi" }));
  return `<g data-stage="cache" style="cursor:pointer">${out.join("")}</g>`;
}

function dbAndGaugeStation() {
  const out = [];
  // Primary + Replica Stacked Database Platters
  const [dx, dy] = DB_CENTER;
  out.push(S(k.cylinder(dx, dy, 25, 0, 6, P, 40, 0.5), { tone: "mid", className: "stage-db" }));
  for (let platter = 0; platter < 3; platter++) {
    const z = 8 + platter * 14;
    out.push(S(k.cylinder(dx, dy, 21.5, z, 11, P, 44, 0.7), { tone: "hi", crease: "lo", className: "stage-db" }));
    out.push(L(k.knurl(dx, dy, 21.5, z + 2, z + 9, 48, P, 0.3), { tone: "lo" }));
  }
  out.push(S(k.cylinder(dx, dy, 5, 50, 3, P, 24), { tone: "hi", lit: true }));
  out.push(k.faceTextSvg(k.topMatrix([dx - 12, dy + 28], 0.4, P, "x"), "PRIMARY DB", { size: 3.0, tone: "hi" }));

  // p99 Latency Dial Gauge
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
  out.push(k.faceTextSvg(k.topMatrix([gx, gy + 8.5], gTop, P, "x"), "p99 ms", { size: 2.3, tone: "lo", anchor: "middle" }));
  out.push(`<path data-part="p99-needle" class="iso-line" data-tone="lit" data-free="start" d="${needleAt(0.08)}" style="stroke-width:1.25"/>`);
  return `<g data-stage="db" style="cursor:pointer">${out.join("")}</g>`;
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

// Animated packet flow routes overlay (drawn after geometry)
const ROUTES = {
  main: [
    [-148, -26, 4.5],
    [-138, -26, 4.5],
    [-134, -14, 14.5],
    [LIM_CENTER[0], -10, 14.5],
    [LIM_CENTER[0] + 12, LIM_CENTER[1], 14.5],
    [-84, 4, 14.5],
    [-72, 0, 10.5],
    [ROUTER_BOX.x, 0, 10.5],
    [ROUTER_BOX.x + ROUTER_BOX.w, -14, 14.5],
    [CACHE_BASE.x + 25, -14, 14.5],
  ],
  dbMiss: [
    [ROUTER_BOX.x + ROUTER_BOX.w, 16, 8.5],
    [10, 26, 8.5],
    [82, 26, 8.5],
    [94, -12, 14.5],
    [DB_CENTER[0] - 18, DB_CENTER[1], 14.5],
  ],
};

const svg = k.figureSvg({
  width: WIDTH,
  height: HEIGHT,
  label:
    "Isometric Networking Architecture switchboard: Token Bucket Rate Limiter, L7 Load Balancer, Redis Cache Bank, Primary Database, and p99 Latency Gauge.",
  body: [
    plate(),
    backConduits(),
    rateLimiterStation(),
    l7RouterStation(),
    redisCacheStation(),
    dbAndGaugeStation(),
    `<g data-part="packets"></g>`,
  ],
});

const live = `
const P = ${JSON.stringify(P)};
const SCENARIOS = ${JSON.stringify(SCENARIOS)};
const ROUTES = ${JSON.stringify(ROUTES)};
const GAUGE_CENTER = ${JSON.stringify(GAUGE_CENTER)};
const GAUGE_Z = ${GAUGE_Z};
const GAUGE_R = ${GAUGE_R};
const needleAt = ${needleAt.toString().replace("k.lineOnTop", "lineOnTop")};
const svg = document.querySelector(".iso-svg");
const readout = document.querySelector("[data-readout]");
const noteEl = document.querySelector("[data-note]");
const controls = [...document.querySelectorAll("[data-scenario]")];
const themeBtn = document.querySelector("[data-theme-toggle]");
const piston = svg.querySelector('[data-part="bucket-piston"]');
const shuttle = svg.querySelector('[data-part="router-shuttle"]');
const needle = svg.querySelector('[data-part="p99-needle"]');
const packetsGroup = svg.querySelector('[data-part="packets"]');
const blades = [0, 1, 2, 3].map((i) => svg.querySelector('[data-part="cache-blade-' + i + '"]'));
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
let cur = {
  bucket: SCENARIOS[0].bucketLevel,
  shift: SCENARIOS[0].carriageShift,
  p99: SCENARIOS[0].p99Ms,
  lifts: [...SCENARIOS[0].cacheLift],
};
let clock = 0;
let lastTs = 0;

function applyLit(stageName) {
  svg.querySelectorAll("[data-stage]").forEach((el) => {
    const lit = el.getAttribute("data-stage") === stageName;
    el.querySelectorAll(".iso-solid").forEach((s) => {
      if (lit) s.setAttribute("data-lit", "");
      else s.removeAttribute("data-lit");
    });
  });
}

function selectScenario(idx) {
  activeIdx = Math.max(0, Math.min(SCENARIOS.length - 1, idx));
  const sc = SCENARIOS[activeIdx];
  controls.forEach((btn, i) => btn.setAttribute("aria-pressed", i === activeIdx ? "true" : "false"));
  applyLit(sc.litStage);
  if (noteEl) noteEl.textContent = sc.note;
  readout.textContent =
    (sc.qps / 1000).toFixed(0) + "k QPS · Hit " + sc.hitPct + "% · DB " + sc.dbQps.toLocaleString() + " · p99 " + sc.p99Ms + " ms";
}

function renderFrame(dt) {
  const sc = SCENARIOS[activeIdx];
  const kEase = still.matches ? 1 : 1 - Math.exp(-dt / 0.24);
  cur.bucket += (sc.bucketLevel - cur.bucket) * kEase;
  cur.shift += (sc.carriageShift - cur.shift) * kEase;
  cur.p99 += (sc.p99Ms - cur.p99) * kEase;
  for (let i = 0; i < 4; i++) cur.lifts[i] += (sc.cacheLift[i] - cur.lifts[i]) * kEase;

  piston.setAttribute("transform", translateAlong(P, [0, 0, 14 + cur.bucket * 30]));
  shuttle.setAttribute("transform", translateAlong(P, [0, cur.shift, 0]));
  for (let i = 0; i < 4; i++) {
    blades[i].setAttribute("transform", translateAlong(P, [0, 0, cur.lifts[i]]));
  }
  const needleFrac = Math.min(1, Math.log10(Math.max(5, cur.p99) / 5) / Math.log10(500 / 5));
  needle.setAttribute("d", needleAt(needleFrac));
  needle.setAttribute("data-tone", sc.statusTone === "red" ? "red" : "lit");

  const speed = sc.qps >= 50000 ? 0.55 : 0.26;
  clock += still.matches ? 0 : dt * speed;
  const dots = [];
  const mainCount = sc.qps >= 50000 ? 6 : 3;
  for (let i = 0; i < mainCount; i++) {
    const [px, py] = iso(sampleRoute(ROUTES.main, clock + i / mainCount), P);
    dots.push('<circle cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) + '" r="2.6" fill="var(--anatomy-' + (sc.statusTone === "red" ? "red" : "green") + ')"/>');
  }
  const dbCount = sc.id === "stampede" ? 5 : 1;
  for (let i = 0; i < dbCount; i++) {
    const [px, py] = iso(sampleRoute(ROUTES.dbMiss, clock * 1.15 + i / dbCount), P);
    dots.push('<circle cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) + '" r="2.6" fill="var(--anatomy-' + (sc.id === "stampede" ? "red" : "blue") + ')"/>');
  }
  packetsGroup.innerHTML = dots.join("");
}

function tick(ts) {
  const dt = lastTs ? Math.min((ts - lastTs) / 1000, 0.05) : 0.016;
  lastTs = ts;
  renderFrame(dt);
  requestAnimationFrame(tick);
}

controls.forEach((btn, i) => btn.addEventListener("click", () => selectScenario(i)));
svg.querySelector('[data-stage="limiter"]')?.addEventListener("click", () => selectScenario(3));
svg.querySelector('[data-stage="router"]')?.addEventListener("click", () => selectScenario(1));
svg.querySelector('[data-stage="cache"]')?.addEventListener("click", () => selectScenario(0));
svg.querySelector('[data-stage="db"]')?.addEventListener("click", () => selectScenario(2));

document.addEventListener("keydown", (e) => {
  if (e.key >= "1" && e.key <= "4") selectScenario(Number(e.key) - 1);
  if (e.key === "ArrowRight") selectScenario((activeIdx + 1) % SCENARIOS.length);
  if (e.key === "ArrowLeft") selectScenario((activeIdx - 1 + SCENARIOS.length) % SCENARIOS.length);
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

selectScenario(0);
requestAnimationFrame(tick);
`;

const controlsBar = `
<div class="lab-toolbar">
  <div class="lab-pills">
    ${SCENARIOS.map(
      (s, i) => `<button type="button" class="lab-pill" data-scenario="${s.id}" aria-pressed="${i === 0 ? "true" : "false"}">${s.label}</button>`,
    ).join("")}
  </div>
  <button type="button" class="lab-pill" data-theme-toggle>${theme === "light" ? "Dark" : "Light"}</button>
</div>
<p class="lab-note" data-note>${SCENARIOS[0].note}</p>
`;

const plateCard = k.plateHtml({
  fig: "Fig 01 · Networking",
  title: "Edge Switchboard & DB Shield",
  hint: "Click hardware / keys 1–4",
  readout: "5k QPS · Hit 96% · DB 200 · p99 14 ms",
  keys: [
    { mark: "green", label: "Protected fast-path packets (Edge / Singleflight)" },
    { mark: "red", label: "Stampede miss flood penetrating to Primary DB" },
    { mark: "raised", label: "4 Redis shard cartridges + Token Bucket piston + p99 dial" },
  ],
  caption:
    "Mạch phần cứng mô phỏng Kiến trúc Mạng: Token Bucket Rate Limiter (trái) bảo vệ L7 Router, tầng Redis Cache Blades hấp thụ traffic đọc trước khi chạm Primary DB và kim p99 Latency.",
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
    title: "Kiến trúc Mạng · Isometric Switchboard (Anatomy)",
    theme,
    body: controlsBar + plateCard,
    script: kitScript() + live,
    width: 820,
  })
  .replace("</head>", `${extraCss}</head>`);

for (const dir of OUT_DIRS) {
  mkdirSync(dir, { recursive: true });
  const target = join(dir, "network-switchboard.html");
  writeFileSync(target, html, "utf8");
  console.log("wrote", target);
}
