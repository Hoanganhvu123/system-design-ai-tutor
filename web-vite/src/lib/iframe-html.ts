/**
 * Helpers for rendering AI-generated HTML inside a sandboxed `<iframe>`:
 * - {@link injectKaTeX} ensures the page can render `$...$` / `$$...$$`
 *   even if the model didn't include KaTeX itself.
 * - {@link injectColorScheme} themes the widget canvas to match the app's
 *   resolved palette, so an HTML widget is never an opaque light panel
 *   inside a dark card (#2600).
 * - {@link sanitizeIframeHtml} strips navigation escapes while leaving
 *   interactive scripts isolated by the caller's sandboxed iframe.
 *
 * These were originally written for the (now-deprecated) Guided Learning
 * page; the visualize capability now reuses them for `render_mode=html`.
 */

const KATEX_RESOURCES = [
  '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.9/dist/katex.min.css" crossorigin="anonymous">',
  '<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.9/dist/katex.min.js" crossorigin="anonymous"><' +
    "/script>",
  '<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.9/dist/contrib/auto-render.min.js" crossorigin="anonymous"><' +
    "/script>",
].join("\n  ");

// Math a widget writes after load (step-by-step reveals, slider readouts) is
// rendered too: DOM changes schedule another pass, and the observer is
// disconnected while KaTeX writes so its own output does not loop.
const KATEX_INIT_SCRIPT =
  `<script data-katex-init>
(function () {
  var options = {
    delimiters: [
      { left: "$$", right: "$$", display: true },
      { left: "$", right: "$", display: false },
      { left: "\\\\(", right: "\\\\)", display: false },
      { left: "\\\\[", right: "\\\\]", display: true }
    ],
    ignoredClasses: ["katex"],
    throwOnError: false
  };
  var observed = { characterData: true, childList: true, subtree: true };
  var observer = null;
  var scheduled = 0;

  function render() {
    try {
      renderMathInElement(document.body, options);
    } catch (error) {
      console.error("[KaTeX] Error:", error);
    }
  }

  function rerender() {
    scheduled = 0;
    observer.disconnect();
    render();
    observer.takeRecords();
    observer.observe(document.body, observed);
  }

  function start() {
    render();
    if (typeof MutationObserver === "undefined") return;
    observer = new MutationObserver(function () {
      if (!scheduled) scheduled = setTimeout(rerender, 80);
    });
    observer.observe(document.body, observed);
  }

  document.addEventListener("DOMContentLoaded", function () {
    var tries = 0;
    var timer = setInterval(function () {
      if (typeof renderMathInElement === "function") {
        clearInterval(timer);
        start();
      } else if (++tries > 50) {
        clearInterval(timer);
        console.warn("[KaTeX] Timeout");
      }
    }, 100);
  });
})();
<` + "/script>";

const KATEX_HEAD = KATEX_RESOURCES + "\n  " + KATEX_INIT_SCRIPT;

/**
 * Inject KaTeX (CSS + JS + auto-render init) into the document's `<head>`.
 * No-op if the document already references KaTeX.
 */
export function injectKaTeX(html: string): string {
  const lower = html.toLowerCase();
  const hasKaTeX =
    lower.includes("katex.min.css") ||
    lower.includes("katex.min.js") ||
    lower.includes("katex@") ||
    lower.includes("cdn.jsdelivr.net/npm/katex") ||
    lower.includes("unpkg.com/katex");

  if (hasKaTeX) return html;

  // Replacer functions, not strings: in a replacement string "$$" means "$",
  // which would turn the "$$" delimiter above into "$".
  if (html.includes("</head>")) {
    return html.replace("</head>", () => KATEX_HEAD + "\n</head>");
  }
  if (html.includes("<head>")) {
    return html.replace(
      /<head([^>]*)>/i,
      (_tag, attributes: string) => `<head${attributes}>\n` + KATEX_HEAD,
    );
  }
  if (html.includes("<html")) {
    return html.replace(
      /(<html[^>]*>)/i,
      (tag: string) =>
        tag +
        '\n<head>\n  <meta charset="UTF-8">\n  <meta name="viewport" content="width=device-width, initial-scale=1.0">\n' +
        KATEX_HEAD +
        "\n</head>",
    );
  }

  return (
    '<!DOCTYPE html>\n<html lang="en">\n<head>\n  <meta charset="UTF-8">\n  <meta name="viewport" content="width=device-width, initial-scale=1.0">\n' +
    KATEX_HEAD +
    "\n</head>\n<body>\n" +
    html +
    "\n</body>\n</html>"
  );
}

/**
 * Light defense-in-depth on top of `sandbox="allow-scripts"` (without
 * `allow-same-origin`): strip `javascript:` URLs and (best-effort) any
 * `<a target="_top">` / `target="_parent"` so a misbehaving model cannot
 * navigate the parent frame. We deliberately keep `<script>` tags and
 * inline `on*=` handlers because the model is *expected* to ship
 * interactive JS — and the sandbox already isolates it in a null origin
 * with no access to the host page.
 */
export function sanitizeIframeHtml(html: string): string {
  return html
    .replace(
      /\s(href|src|formaction)\s*=\s*(['"])\s*javascript:[\s\S]*?\2/gi,
      "",
    )
    .replace(/\starget\s*=\s*(['"])_(top|parent)\1/gi, ' target="_self"');
}

/**
 * The scheme the host resolves for the widget canvas:
 * - `light` / `dark` — the app shows an explicit palette (Snow / Dark / Glass).
 * - `system` — the app follows the OS, so the canvas supports both and the
 *   browser picks per `prefers-color-scheme`, exactly like the app does.
 */
export type WidgetColorScheme = "light" | "dark" | "system";

const COLOR_SCHEME_CONTENT: Record<WidgetColorScheme, string> = {
  light: "light",
  dark: "dark",
  system: "dark light",
};

/** True when the document declares its own color-scheme — the host must not override it. */
function declaresColorScheme(html: string): boolean {
  const lower = html.toLowerCase();
  if (
    lower.includes('name="color-scheme"') ||
    lower.includes("name='color-scheme'")
  ) {
    return true;
  }
  return /color-scheme\s*:/.test(lower);
}

/**
 * Declare the iframe document's color-scheme so the browser gives the widget
 * a canvas matching the app's palette. Without it the srcdoc document has no
 * declared scheme and renders an opaque light canvas in dark themes, whatever
 * the app shows around it (#2600). A document that declares a scheme itself
 * wins — the host only fills the gap.
 */
export function injectColorScheme(
  html: string,
  scheme: WidgetColorScheme,
): string {
  const lightVars =
    "--dt-bg:#faf9f5;--dt-card:#ffffff;--dt-fg:#1f1d1b;--dt-muted:#6b655f;--dt-border:#e3ddd2;--dt-accent:#c45d3c;--dt-ok:#15803d;--dt-warn:#b45309;--dt-err:#b91c1c;";
  const darkVars =
    "--dt-bg:#141413;--dt-card:#1c1b1a;--dt-fg:#f4f1ea;--dt-muted:#a39d93;--dt-border:#2f2d2a;--dt-accent:#d97757;--dt-ok:#34d399;--dt-warn:#fbbf24;--dt-err:#f87171;";
  const tokensCss =
    scheme === "dark"
      ? `<style data-dt-theme-tokens>:root{${darkVars}}</style>`
      : scheme === "system"
        ? `<style data-dt-theme-tokens>:root{${lightVars}}@media (prefers-color-scheme:dark){:root{${darkVars}}}</style>`
        : `<style data-dt-theme-tokens>:root{${lightVars}}</style>`;
  const meta = declaresColorScheme(html)
    ? tokensCss
    : `<meta name="color-scheme" content="${COLOR_SCHEME_CONTENT[scheme]}">\n  ${tokensCss}`;
  if (html.includes("</head>")) {
    return html.replace("</head>", `${meta}\n</head>`);
  }
  if (/<head[^>]*>/i.test(html)) {
    return html.replace(/(<head[^>]*>)/i, `$1\n  ${meta}`);
  }
  if (/<html[^>]*>/i.test(html)) {
    return html.replace(
      /(<html[^>]*>)/i,
      `$1\n<head>\n  ${meta}\n</head>`,
    );
  }
  return `<!DOCTYPE html>\n<html lang="en">\n<head>\n  <meta charset="UTF-8">\n  <meta name="viewport" content="width=device-width, initial-scale=1.0">\n  ${meta}\n</head>\n<body>\n${html}\n</body>\n</html>`;
}

/**
 * Bridge injected into every widget iframe. The iframe runs in a null origin
 * (sandbox="allow-scripts", no allow-same-origin), so it talks to the host only
 * via postMessage:
 *   - `window.sendPrompt(text)` → posts a follow-up question; the host prefills
 *     it into the composer (the widget analogue of an SVG node's data-prompt).
 *   - observers post the current body content height so the host can grow and
 *     shrink the iframe instead of retaining an old viewport height.
 */
const BRIDGE_SCRIPT =
  `<script data-dt-bridge>
(function () {
  window.sendPrompt = function (text) {
    try {
      parent.postMessage({
        type: "dt:visualize-prompt",
        text: String(text || "")
      }, "*");
    } catch (error) {}
  };

  function reportHeight() {
    try {
      var body = document.body;
      var root = document.documentElement;
      // root.scrollHeight is at least the iframe viewport height. Once the host
      // grows that viewport it becomes a historical floor, so body content is
      // the primary measurement and the root is only a defensive fallback.
      var height = body && body.scrollHeight > 0
        ? body.scrollHeight
        : root.scrollHeight;
      if (!height || !isFinite(height)) height = root.scrollHeight || 0;
      parent.postMessage({
        type: "dt:visualize-height",
        height: height
      }, "*");
    } catch (error) {}
  }

  var scheduledFrame = 0;
  function scheduleHeightReport() {
    if (scheduledFrame) return;
    var run = function () {
      scheduledFrame = 0;
      reportHeight();
    };
    scheduledFrame = typeof requestAnimationFrame === "function"
      ? requestAnimationFrame(run)
      : setTimeout(run, 0);
  }

  function startHeightObservers() {
    try {
      var body = document.body;
      if (body && typeof ResizeObserver !== "undefined") {
        var resizeObserver = new ResizeObserver(scheduleHeightReport);
        resizeObserver.observe(body);
      }
      if (body && typeof MutationObserver !== "undefined") {
        var mutationObserver = new MutationObserver(scheduleHeightReport);
        mutationObserver.observe(body, {
          attributes: true,
          characterData: true,
          childList: true,
          subtree: true
        });
      }
      scheduleHeightReport();
    } catch (error) {
      reportHeight();
    }
  }

  // Gate on document.body, not readyState. This script is injected just
  // before </body>, so the body already exists while readyState is still
  // "loading" — and deferred scripts (the KaTeX tags injectKaTeX adds) must
  // all run before DOMContentLoaded fires. Waiting for that event means a
  // blocked or slow CDN leaves the observers unattached and every
  // visualization frozen at the iframe's initial height.
  if (document.body) {
    startHeightObservers();
  } else {
    document.addEventListener("DOMContentLoaded", startHeightObservers, { once: true });
  }
  window.addEventListener("load", scheduleHeightReport);
})();
<` + "/script>";

/**
 * Zero-dependency 4-Tone 3D Isometric Micro-Engine exposed globally inside every
 * widget & artifact iframe as `window.DTIso`. Keeps inline `widget:anatomy` code
 * concise and crash-proof while delivering real depth-sorted 3D isometric rigs.
 */
const ISO_ENGINE_SCRIPT =
  `<script data-dt-iso-engine>
(function () {
  var NS = "http://www.w3.org/2000/svg";
  function el(tag, attrs, parent) {
    var node = document.createElementNS(NS, tag);
    if (attrs) {
      for (var k in attrs) {
        if (Object.prototype.hasOwnProperty.call(attrs, k) && attrs[k] !== undefined && attrs[k] !== null) {
          node.setAttribute(k, String(attrs[k]));
        }
      }
    }
    if (parent) parent.appendChild(node);
    return node;
  }

  function isDarkMode() {
    try {
      var bg = getComputedStyle(document.documentElement).getPropertyValue("--dt-bg").trim().toLowerCase();
      if (bg && (bg.indexOf("#1") === 0 || bg.indexOf("#0") === 0 || bg === "rgb(20, 20, 19)")) return true;
      var meta = document.querySelector('meta[name="color-scheme"]');
      if (meta && String(meta.getAttribute("content") || "").toLowerCase() === "dark") return true;
    } catch (e) {}
    return false;
  }

  function ensureDockStyles() {
    if (document.querySelector('style[data-dt-iso-dock-style]')) return;
    var st = document.createElement("style");
    st.setAttribute("data-dt-iso-dock-style", "1");
    st.textContent = [
      ".dt-iso-dock{margin-top:10px;display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;font-family:system-ui,-apple-system,sans-serif;}",
      ".dt-iso-gauges{display:flex;flex-wrap:wrap;gap:8px;align-items:stretch;}",
      ".dt-iso-gauge-card{flex:1 1 128px;min-width:120px;display:flex;align-items:center;gap:10px;padding:8px 11px;border-radius:10px;border:1px solid rgba(0,0,0,0.1);background:#ffffff;}",
      ".dt-iso-gauge-meta{display:flex;flex-direction:column;min-width:0;}",
      ".dt-iso-gauge-val{font:700 13px/1.2 ui-monospace,monospace;color:#0d0d0d;}",
      ".dt-iso-gauge-lbl{font:500 11px/1.3 system-ui,sans-serif;color:#5d5d5d;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}",
      ".dt-iso-inspector{padding:10px 13px;border-radius:10px;border:1px solid rgba(0,0,0,0.1);background:#f9f9f9;display:flex;flex-direction:column;justify-content:center;gap:3px;}",
      ".dt-iso-inspector-head{display:flex;align-items:center;justify-content:space-between;gap:8px;}",
      ".dt-iso-inspector-title{font:600 12.5px/1.3 system-ui,sans-serif;color:#0d0d0d;}",
      ".dt-iso-inspector-badge{font:600 10px/1 ui-monospace,monospace;padding:3px 6px;border-radius:4px;background:rgba(0,0,0,0.06);color:#5d5d5d;text-transform:uppercase;}",
      ".dt-iso-inspector-sub{font:500 11px/1.35 ui-monospace,monospace;color:#5d5d5d;}",
      ".dt-iso-inspector-detail{font:400 12px/1.45 system-ui,sans-serif;color:#3b3834;margin-top:2px;}",
      ".dt-iso-dark .dt-iso-gauge-card{background:#1c1b1a;border-color:#2f2d2a;}",
      ".dt-iso-dark .dt-iso-gauge-val{color:#f4f1ea;}",
      ".dt-iso-dark .dt-iso-gauge-lbl{color:#a39d93;}",
      ".dt-iso-dark .dt-iso-inspector{background:#171615;border-color:#2f2d2a;}",
      ".dt-iso-dark .dt-iso-inspector-title{color:#f4f1ea;}",
      ".dt-iso-dark .dt-iso-inspector-badge{background:rgba(255,255,255,0.08);color:#c2bbb0;}",
      ".dt-iso-dark .dt-iso-inspector-sub{color:#a39d93;}",
      ".dt-iso-dark .dt-iso-inspector-detail{color:#d5cfc5;}",
      "[data-iso-solid]{cursor:pointer;transition:opacity 140ms ease;}",
      "[data-iso-solid]:hover{opacity:0.92;}"
    ].join("");
    (document.head || document.documentElement).appendChild(st);
  }

  function getPalette(tone, dark, highlight) {
    // Calm Industrial CAD monochrome palettes by default; focused semantic accents when highlighted
    var lightCalm = {
      neutral: { top: "#f8f7f3", left: "#e8e4da", right: "#d3cdc0", stroke: "#6e685f", text: "#181715", rim: "#c96240" },
      plate:   { top: "#f2efe7", left: "#ded9cd", right: "#c7c0b2", stroke: "#7b746a", text: "#3b3732", rim: "#6e685f" },
      dark:    { top: "#525866", left: "#383d47", right: "#22252c", stroke: "#14161b", text: "#f8fafc", rim: "#94a3b8" },
      accent:  { top: "#f3e6e0", left: "#e2cac0", right: "#cca99b", stroke: "#7c584a", text: "#2b1d17", rim: "#c96240" },
      ok:      { top: "#e6efe9", left: "#cedfd4", right: "#b0c9b9", stroke: "#4f6b5a", text: "#17261d", rim: "#1f7a4d" },
      warn:    { top: "#f5eedc", left: "#e4d5b4", right: "#ccb88c", stroke: "#756038", text: "#29200e", rim: "#b45309" },
      err:     { top: "#f3e4e4", left: "#e0c4c4", right: "#c99f9f", stroke: "#784848", text: "#2e1515", rim: "#b91c1c" },
      blue:    { top: "#e4ecf5", left: "#c9d7e8", right: "#aabed6", stroke: "#4d6480", text: "#162230", rim: "#2563eb" }
    };
    var lightHot = {
      neutral: { top: "#f5e3db", left: "#df8a6c", right: "#b85535", stroke: "#782f18", text: "#ffffff", rim: "#b44622" },
      plate:   { top: "#ece7dc", left: "#d6cfc0", right: "#bdb5a4", stroke: "#5c554b", text: "#1f1d1b", rim: "#b45309" },
      dark:    { top: "#64748b", left: "#475569", right: "#1e293b", stroke: "#0f172a", text: "#f8fafc", rim: "#d97757" },
      accent:  { top: "#f2a68a", left: "#d97757", right: "#a94a2b", stroke: "#692813", text: "#ffffff", rim: "#9a3412" },
      ok:      { top: "#8fd9b6", left: "#3d9970", right: "#246b4b", stroke: "#14422d", text: "#ffffff", rim: "#15803d" },
      warn:    { top: "#fbd37d", left: "#e0911f", right: "#a66208", stroke: "#693b04", text: "#291802", rim: "#b45309" },
      err:     { top: "#f59d9d", left: "#dc5252", right: "#a12828", stroke: "#631212", text: "#ffffff", rim: "#b91c1c" },
      blue:    { top: "#9dc2f7", left: "#437ed9", right: "#2352a3", stroke: "#153266", text: "#ffffff", rim: "#1d4ed8" }
    };
    var darkCalm = {
      neutral: { top: "#383530", left: "#2a2824", right: "#1e1c19", stroke: "#827a6f", text: "#f4f1ea", rim: "#ea8c6e" },
      plate:   { top: "#272522", left: "#1d1b19", right: "#141311", stroke: "#615b52", text: "#c9c2b5", rim: "#827a6f" },
      dark:    { top: "#475569", left: "#334155", right: "#0f172a", stroke: "#94a3b8", text: "#f8fafc", rim: "#cbd5e1" },
      accent:  { top: "#4a3832", left: "#382924", right: "#291d19", stroke: "#9e7769", text: "#f7ebe6", rim: "#ea8c6e" },
      ok:      { top: "#2f4237", left: "#22332a", right: "#18241d", stroke: "#6f9680", text: "#e6f4ec", rim: "#4ade80" },
      warn:    { top: "#453b29", left: "#332b1c", right: "#241e13", stroke: "#9c8354", text: "#faf0dc", rim: "#fbbf24" },
      err:     { top: "#473030", left: "#362222", right: "#261616", stroke: "#a16868", text: "#fae6e6", rim: "#f87171" },
      blue:    { top: "#2f3d4f", left: "#232f3d", right: "#18212b", stroke: "#708eb3", text: "#e6f0fa", rim: "#60a5fa" }
    };
    var darkHot = {
      neutral: { top: "#e58f70", left: "#c25b39", right: "#8a3a20", stroke: "#ffd2c2", text: "#ffffff", rim: "#ffd166" },
      plate:   { top: "#322f2a", left: "#24221e", right: "#171613", stroke: "#a39a8c", text: "#f4f1ea", rim: "#fbbf24" },
      dark:    { top: "#64748b", left: "#475569", right: "#1e293b", stroke: "#cbd5e1", text: "#f8fafc", rim: "#ea8c6e" },
      accent:  { top: "#ea8c6e", left: "#c45d3c", right: "#8f3c22", stroke: "#ffd0bf", text: "#ffffff", rim: "#ffd166" },
      ok:      { top: "#52c48c", left: "#25855a", right: "#17593b", stroke: "#bbf7d0", text: "#ffffff", rim: "#4ade80" },
      warn:    { top: "#fbbf24", left: "#d97706", right: "#92400e", stroke: "#fde68a", text: "#1c1917", rim: "#fde68a" },
      err:     { top: "#f87171", left: "#dc2626", right: "#991b1b", stroke: "#fecaca", text: "#ffffff", rim: "#fecaca" },
      blue:    { top: "#60a5fa", left: "#2563eb", right: "#1e40af", stroke: "#bfdbfe", text: "#ffffff", rim: "#93c5fd" }
    };
    var table = dark ? (highlight ? darkHot : darkCalm) : (highlight ? lightHot : lightCalm);
    return table[tone] || table.neutral;
  }

  function createRig(svgEl, opts) {
    opts = opts || {};
    var width = Number(opts.width || 820);
    var height = Number(opts.height || 410);
    var azimuth = Number(opts.azimuth !== undefined ? opts.azimuth : 42) * Math.PI / 180;
    var elevation = Number(opts.elevation !== undefined ? opts.elevation : 30) * Math.PI / 180;
    var ca = Math.cos(azimuth), sa = Math.sin(azimuth);
    var se = Math.sin(elevation), ce = Math.cos(elevation);
    var figLabel = opts.fig ? String(opts.fig) : "";
    var titleLabel = opts.title ? String(opts.title) : "";
    var autoFit = opts.autoFit !== false;

    var plates = [];
    var solids = [];
    var pipes = [];
    var gauges = [];
    var pipeSeq = 0;
    var selectedSolidId = null;

    function rawIso(x, y, z) {
      return {
        x: x * ca - y * sa,
        y: (x * sa + y * ca) * se - z * ce
      };
    }

    function ptsStr(arr) {
      return arr.map(function (p) { return p.x.toFixed(1) + "," + p.y.toFixed(1); }).join(" ");
    }

    function shortText(s, maxLen) {
      var str = String(s || "");
      return str.length > maxLen ? str.slice(0, maxLen - 1) + "…" : str;
    }

    function getOrCreateDock() {
      if (!svgEl || !svgEl.parentNode) return null;
      ensureDockStyles();
      var sib = svgEl.nextElementSibling;
      if (sib && sib.classList && sib.classList.contains("dt-iso-dock")) {
        return sib;
      }
      var dock = document.createElement("div");
      dock.className = "dt-iso-dock";
      svgEl.parentNode.insertBefore(dock, svgEl.nextSibling);
      return dock;
    }

    function buildGaugeSvg(g, dark) {
      var R = 19, cx = 23, cy = 23;
      var val = Math.max(0, Number(g.value || 0));
      var maxVal = Math.max(1, Number(g.max || 100));
      var ratio = Math.max(0, Math.min(1, val / maxVal));
      var startDeg = -215, endDeg = 35;
      var totalDeg = endDeg - startDeg;
      var curDeg = startDeg + ratio * totalDeg;
      var color = (g.errAt !== undefined && val >= Number(g.errAt))
        ? "#dc2626"
        : ((g.warnAt !== undefined && val >= Number(g.warnAt)) ? "#d97706" : (dark ? "#34d399" : "#15803d"));

      function polar(deg, rad) {
        var r = deg * Math.PI / 180;
        return { x: cx + Math.cos(r) * rad, y: cy + Math.sin(r) * rad };
      }
      function arcPath(d0, d1, rad) {
        var p0 = polar(d0, rad), p1 = polar(d1, rad);
        var large = (d1 - d0) > 180 ? 1 : 0;
        return "M " + p0.x.toFixed(1) + " " + p0.y.toFixed(1) + " A " + rad + " " + rad + " 0 " + large + " 1 " + p1.x.toFixed(1) + " " + p1.y.toFixed(1);
      }

      var trackStroke = dark ? "#2f2d2a" : "#e6e2d8";
      var needleTip = polar(curDeg, R - 4);
      var s = el("svg", { width: 46, height: 46, viewBox: "0 0 46 46", style: "flex:0 0 46px;" });
      el("path", { d: arcPath(startDeg, endDeg, R), fill: "none", stroke: trackStroke, "stroke-width": 4, "stroke-linecap": "round" }, s);
      if (ratio > 0.01) {
        el("path", { d: arcPath(startDeg, curDeg, R), fill: "none", stroke: color, "stroke-width": 4, "stroke-linecap": "round" }, s);
      }
      el("line", { x1: cx, y1: cy, x2: needleTip.x.toFixed(1), y2: needleTip.y.toFixed(1), stroke: color, "stroke-width": 2, "stroke-linecap": "round" }, s);
      el("circle", { cx: cx, cy: cy, r: 2.6, fill: dark ? "#f4f1ea" : "#0d0d0d" }, s);
      return { svg: s, color: color };
    }

    function renderDock(dark, solidRecords) {
      var dock = getOrCreateDock();
      if (!dock) return;
      dock.innerHTML = "";
      dock.className = dark ? "dt-iso-dock dt-iso-dark" : "dt-iso-dock";

      var labeledSolids = solidRecords.filter(function (rec) { return Boolean(rec.label); });
      if (gauges.length === 0 && labeledSolids.length === 0) {
        dock.style.display = "none";
        return;
      }
      dock.style.display = "grid";

      if (gauges.length > 0) {
        var gWrap = document.createElement("div");
        gWrap.className = "dt-iso-gauges";
        gauges.forEach(function (g) {
          var card = document.createElement("div");
          card.className = "dt-iso-gauge-card";
          var dial = buildGaugeSvg(g, dark);
          card.appendChild(dial.svg);

          var meta = document.createElement("div");
          meta.className = "dt-iso-gauge-meta";
          var valEl = document.createElement("div");
          valEl.className = "dt-iso-gauge-val";
          valEl.style.color = dial.color;
          valEl.textContent = String(g.value) + (g.unit ? " " + String(g.unit) : "");
          meta.appendChild(valEl);

          if (g.label) {
            var lblEl = document.createElement("div");
            lblEl.className = "dt-iso-gauge-lbl";
            lblEl.textContent = String(g.label);
            meta.appendChild(lblEl);
          }
          card.appendChild(meta);
          gWrap.appendChild(card);
        });
        dock.appendChild(gWrap);
      }

      if (labeledSolids.length > 0) {
        var activeRec = null;
        for (var i = 0; i < labeledSolids.length; i++) {
          if (selectedSolidId && labeledSolids[i].id === selectedSolidId) { activeRec = labeledSolids[i]; break; }
        }
        if (!activeRec) {
          for (var j = 0; j < labeledSolids.length; j++) {
            if (labeledSolids[j].highlight) { activeRec = labeledSolids[j]; break; }
          }
        }
        if (!activeRec) activeRec = labeledSolids[0];

        var insp = document.createElement("div");
        insp.className = "dt-iso-inspector";

        var head = document.createElement("div");
        head.className = "dt-iso-inspector-head";
        var tEl = document.createElement("div");
        tEl.className = "dt-iso-inspector-title";
        tEl.textContent = String(activeRec.label || "Component");
        var badge = document.createElement("span");
        badge.className = "dt-iso-inspector-badge";
        badge.textContent = activeRec.highlight ? "ACTIVE" : (activeRec.kind === "cyl" ? "CYLINDER" : "MODULE");
        head.appendChild(tEl);
        head.appendChild(badge);
        insp.appendChild(head);

        if (activeRec.sublabel) {
          var sEl = document.createElement("div");
          sEl.className = "dt-iso-inspector-sub";
          sEl.textContent = String(activeRec.sublabel);
          insp.appendChild(sEl);
        }

        var dEl = document.createElement("div");
        dEl.className = "dt-iso-inspector-detail";
        dEl.textContent = activeRec.detail
          ? String(activeRec.detail)
          : "Nhấp vào bất kỳ khối 3D nào trên sơ đồ để kiểm tra thông số và trạng thái luồng thực thi.";
        insp.appendChild(dEl);
        dock.appendChild(insp);
      }
    }

    var rig = {
      clear: function () {
        plates = []; solids = []; pipes = []; gauges = []; pipeSeq = 0;
        if (svgEl) { while (svgEl.firstChild) svgEl.removeChild(svgEl.firstChild); }
        return rig;
      },
      plate: function (cfg) {
        plates.push(cfg || {});
        return rig;
      },
      box: function (cfg) {
        solids.push({ kind: "box", cfg: cfg || {} });
        return rig;
      },
      cylinder: function (cfg) {
        solids.push({ kind: "cyl", cfg: cfg || {} });
        return rig;
      },
      pipe: function (points3D, cfg) {
        pipes.push({ pts: points3D || [], cfg: cfg || {} });
        return rig;
      },
      gauge: function (cfg) {
        gauges.push(cfg || {});
        return rig;
      },
      render: function () {
        if (!svgEl) return rig;
        while (svgEl.firstChild) svgEl.removeChild(svgEl.firstChild);
        var dark = isDarkMode();
        svgEl.setAttribute("viewBox", "0 0 " + width + " " + height);
        svgEl.setAttribute("preserveAspectRatio", "xMidYMid meet");

        // 1. Collect sample points for auto-fit camera (plates, solids, pipes only — gauges live in dock)
        var rawPts = [];
        function addBoxSamples(x, y, z, w, d, h) {
          var xs = [x, x + w], ys = [y, y + d], zs = [z, z + h];
          for (var i = 0; i < 2; i++) for (var j = 0; j < 2; j++) for (var k = 0; k < 2; k++) {
            rawPts.push(rawIso(xs[i], ys[j], zs[k]));
          }
        }
        plates.forEach(function (p) {
          addBoxSamples(Number(p.x || 0), Number(p.y || 0), Number(p.z !== undefined ? p.z : -14), Number(p.w || 300), Number(p.d || 220), Number(p.h || 14));
        });
        solids.forEach(function (s) {
          var c = s.cfg;
          if (s.kind === "cyl") {
            var r = Number(c.r || 22), cx = Number(c.x || 0), cy = Number(c.y || 0), cz = Number(c.z || 0), ch = Number(c.h || 40);
            addBoxSamples(cx - r, cy - r, cz, r * 2, r * 2, ch);
          } else {
            addBoxSamples(Number(c.x || 0), Number(c.y || 0), Number(c.z || 0), Number(c.w || 60), Number(c.d || 60), Number(c.h || 40));
          }
        });
        pipes.forEach(function (pp) {
          (pp.pts || []).forEach(function (pt) {
            rawPts.push(rawIso(Number(pt[0] || 0), Number(pt[1] || 0), Number(pt[2] || 0)));
          });
        });

        var scale = Number(opts.scale || 1);
        var ox = Number(opts.originX !== undefined ? opts.originX : width * 0.5);
        var oy = Number(opts.originY !== undefined ? opts.originY : height * 0.55);
        if (autoFit && rawPts.length > 0) {
          var minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
          for (var idx = 0; idx < rawPts.length; idx++) {
            if (rawPts[idx].x < minX) minX = rawPts[idx].x;
            if (rawPts[idx].x > maxX) maxX = rawPts[idx].x;
            if (rawPts[idx].y < minY) minY = rawPts[idx].y;
            if (rawPts[idx].y > maxY) maxY = rawPts[idx].y;
          }
          var spanX = Math.max(40, maxX - minX);
          var spanY = Math.max(40, maxY - minY);
          var padTop = (figLabel || titleLabel) ? 48 : 26;
          var padX = 48, padBottom = 36;
          scale = Math.min((width - padX * 2) / spanX, (height - padTop - padBottom) / spanY, 1.85);
          ox = width * 0.5 - ((minX + maxX) * 0.5) * scale;
          oy = padTop + (height - padTop - padBottom) * 0.5 - ((minY + maxY) * 0.5) * scale;
        }

        function proj(x, y, z) {
          var r = rawIso(x, y, z);
          return { x: ox + r.x * scale, y: oy + r.y * scale };
        }

        var defs = el("defs", null, svgEl);
        el("rect", {
          x: 1, y: 1, width: width - 2, height: height - 2, rx: 10,
          fill: dark ? "#141413" : "#faf8f3",
          stroke: dark ? "#2f2d2a" : "#e3ddd2",
          "stroke-width": 1
        }, svgEl);

        if (figLabel || titleLabel) {
          if (figLabel) {
            var ft = el("text", {
              x: 18, y: 24, "font-size": 11, "font-weight": 600, "font-family": "ui-monospace, monospace",
              fill: dark ? "#a39d93" : "#6b655f"
            }, svgEl);
            ft.textContent = figLabel;
          }
          if (titleLabel) {
            var tt = el("text", {
              x: width - 18, y: 24, "text-anchor": "end", "font-size": 11, "font-weight": 600,
              "letter-spacing": "0.06em", "font-family": "ui-monospace, monospace",
              fill: dark ? "#a39d93" : "#6b655f"
            }, svgEl);
            tt.textContent = titleLabel.toUpperCase();
          }
        }

        var placedLabels = [];
        function placeLabelBox(cx, cy, w, h) {
          var x1 = cx - w * 0.5, x2 = cx + w * 0.5;
          var offsets = [0, -22, 22, -40, 40];
          for (var o = 0; o < offsets.length; o++) {
            var tryY = Math.max(30 + h * 0.5, Math.min(height - 16 - h * 0.5, cy + offsets[o]));
            var y1 = tryY - h * 0.5, y2 = tryY + h * 0.5;
            var hit = false;
            for (var p = 0; p < placedLabels.length; p++) {
              var b = placedLabels[p];
              if (x1 < b.x2 + 4 && x2 > b.x1 - 4 && y1 < b.y2 + 3 && y2 > b.y1 - 3) {
                hit = true;
                break;
              }
            }
            if (!hit || o === offsets.length - 1) {
              placedLabels.push({ x1: x1, y1: y1, x2: x2, y2: y2 });
              return { x: cx, y: tryY, shifted: Math.abs(tryY - cy) > 6 };
            }
          }
          return { x: cx, y: cy, shifted: false };
        }

        function drawLabelPill(g, anchor, label, sublabel, edgeStroke, highlight, selected) {
          if (!label) return;
          var lbl = shortText(label, 26);
          var sub = sublabel ? shortText(sublabel, 30) : "";
          var pw = Math.max(50, Math.max(lbl.length * 6.2, sub.length * 5.0) + 16);
          var ph = sub ? 27 : 18;
          var pos = placeLabelBox(anchor.x, anchor.y - 4, pw, ph);

          if (pos.shifted) {
            el("line", {
              x1: anchor.x.toFixed(1), y1: anchor.y.toFixed(1),
              x2: pos.x.toFixed(1), y2: pos.y.toFixed(1),
              stroke: edgeStroke, "stroke-width": 0.75, "stroke-dasharray": "2 2", opacity: 0.75
            }, g);
          }

          var pillBg = dark ? "rgba(20,20,19,0.92)" : "rgba(255,255,255,0.94)";
          var pillStroke = (selected || highlight) ? edgeStroke : (dark ? "#44403a" : "#d6cfc2");
          el("rect", {
            x: (pos.x - pw * 0.5).toFixed(1), y: (pos.y - ph * 0.5).toFixed(1),
            width: pw.toFixed(1), height: ph, rx: 5,
            fill: pillBg, stroke: pillStroke, "stroke-width": (selected || highlight) ? 1.15 : 0.75
          }, g);
          if (highlight) {
            el("circle", {
              cx: (pos.x - pw * 0.5 + 7).toFixed(1), cy: (pos.y - (sub ? 3 : 0)).toFixed(1),
              r: 2.3, fill: edgeStroke
            }, g);
          }
          var txt = el("text", {
            x: (pos.x + (highlight ? 3 : 0)).toFixed(1), y: (pos.y + (sub ? -1.5 : 3.5)).toFixed(1),
            "text-anchor": "middle", "font-size": 10.2, "font-weight": 600, "font-family": "system-ui, sans-serif",
            fill: dark ? "#f4f1ea" : "#1f1d1b"
          }, g);
          txt.textContent = lbl;
          if (sub) {
            var subEl = el("text", {
              x: pos.x.toFixed(1), y: (pos.y + 9.5).toFixed(1), "text-anchor": "middle",
              "font-size": 8.4, "font-family": "ui-monospace, monospace",
              fill: dark ? "#a39d93" : "#6b655f"
            }, g);
            subEl.textContent = sub;
          }
        }

        function drawBox(parent, x, y, z, w, d, h, pal, highlight, selected, label, sublabel, interactiveId) {
          var g = el("g", interactiveId ? { "data-iso-solid": interactiveId } : null, parent);
          var tFL = proj(x, y + d, z + h), tFR = proj(x + w, y + d, z + h);
          var tBR = proj(x + w, y, z + h), tBL = proj(x, y, z + h);
          var bFL = proj(x, y + d, z), bFR = proj(x + w, y + d, z), bBR = proj(x + w, y, z);

          var edgeStroke = selected ? (dark ? "#fbbf24" : "#0d0d0d") : (highlight ? pal.rim : pal.stroke);
          var edgeWidth = selected ? 1.55 : (highlight ? 1.25 : 0.75);
          el("polygon", { points: ptsStr([tBL, tBR, tFR, tFL]), fill: pal.top, stroke: edgeStroke, "stroke-width": edgeWidth, "stroke-linejoin": "round" }, g);
          el("polygon", { points: ptsStr([tFL, tFR, bFR, bFL]), fill: pal.left, stroke: edgeStroke, "stroke-width": edgeWidth, "stroke-linejoin": "round" }, g);
          el("polygon", { points: ptsStr([tFR, tBR, bBR, bFR]), fill: pal.right, stroke: edgeStroke, "stroke-width": edgeWidth, "stroke-linejoin": "round" }, g);

          if (label) {
            var c = proj(x + w * 0.5, y + d * 0.5, z + h + 2);
            drawLabelPill(g, c, label, sublabel, edgeStroke, highlight, selected);
          }
          return g;
        }

        function drawCylinder(parent, x, y, z, r, h, pal, highlight, selected, label, sublabel, interactiveId) {
          var g = el("g", interactiveId ? { "data-iso-solid": interactiveId } : null, parent);
          var steps = 28;
          var topPts = [], botPts = [];
          for (var i = 0; i < steps; i++) {
            var a = (i / steps) * Math.PI * 2;
            topPts.push(proj(x + Math.cos(a) * r, y + Math.sin(a) * r, z + h));
            botPts.push(proj(x + Math.cos(a) * r, y + Math.sin(a) * r, z));
          }

          // Silhouette tangents: leftmost and rightmost projected x
          var minIdx = 0, maxIdx = 0;
          for (var i2 = 1; i2 < steps; i2++) {
            if (botPts[i2].x < botPts[minIdx].x) minIdx = i2;
            if (botPts[i2].x > botPts[maxIdx].x) maxIdx = i2;
          }

          // Choose the front half (larger average screen Y, facing the camera)
          function collectArc(stepDir) {
            var arr = [], sumY = 0, cur = minIdx;
            while (true) {
              arr.push(cur);
              sumY += botPts[cur].y;
              if (cur === maxIdx) break;
              cur = (cur + stepDir + steps) % steps;
              if (arr.length > steps + 2) break;
            }
            return { indices: arr, avgY: sumY / Math.max(1, arr.length) };
          }
          var arcFwd = collectArc(1);
          var arcBwd = collectArc(-1);
          var frontIndices = arcFwd.avgY >= arcBwd.avgY ? arcFwd.indices : arcBwd.indices;

          var wallPts = [];
          for (var fi = 0; fi < frontIndices.length; fi++) {
            wallPts.push(botPts[frontIndices[fi]]);
          }
          for (var ri = frontIndices.length - 1; ri >= 0; ri--) {
            wallPts.push(topPts[frontIndices[ri]]);
          }

          // Right-half shaded strip for crisp cylindrical 4-tone modeling
          var midCut = Math.floor(frontIndices.length * 0.52);
          var rightShadePts = [];
          for (var si = midCut; si < frontIndices.length; si++) {
            rightShadePts.push(botPts[frontIndices[si]]);
          }
          for (var sri = frontIndices.length - 1; sri >= midCut; sri--) {
            rightShadePts.push(topPts[frontIndices[sri]]);
          }

          var edgeStroke = selected ? (dark ? "#fbbf24" : "#0d0d0d") : (highlight ? pal.rim : pal.stroke);
          var edgeWidth = selected ? 1.55 : (highlight ? 1.25 : 0.75);
          el("polygon", { points: ptsStr(wallPts), fill: pal.left, stroke: edgeStroke, "stroke-width": edgeWidth, "stroke-linejoin": "round" }, g);
          if (rightShadePts.length >= 4) {
            el("polygon", { points: ptsStr(rightShadePts), fill: pal.right, opacity: 0.65 }, g);
            el("polygon", { points: ptsStr(wallPts), fill: "none", stroke: edgeStroke, "stroke-width": edgeWidth, "stroke-linejoin": "round" }, g);
          }
          el("polygon", { points: ptsStr(topPts), fill: pal.top, stroke: edgeStroke, "stroke-width": edgeWidth, "stroke-linejoin": "round" }, g);

          if (label) {
            var c = proj(x, y, z + h + 2);
            drawLabelPill(g, c, label, sublabel, edgeStroke, highlight, selected);
          }
          return g;
        }

        // 2. Render Baseplates
        plates.forEach(function (p) {
          var x = Number(p.x || 0), y = Number(p.y || 0), z = Number(p.z !== undefined ? p.z : -14);
          var w = Number(p.w || 300), d = Number(p.d || 220), h = Number(p.h || 14);
          var pal = getPalette("plate", dark, false);
          drawBox(svgEl, x, y, z, w, d, h, pal, false, false);
          if (p.screws !== false) {
            var corners = [[x + 10, y + 10], [x + w - 10, y + 10], [x + 10, y + d - 10], [x + w - 10, y + d - 10]];
            corners.forEach(function (c) {
              var pt = proj(c[0], c[1], z + h + 0.5);
              el("circle", { cx: pt.x.toFixed(1), cy: pt.y.toFixed(1), r: Math.max(1.8, 2.3 * scale), fill: pal.stroke, opacity: 0.4 }, svgEl);
            });
          }
          if (p.ticks !== false) {
            var step = Math.max(22, Math.round(w / 14));
            for (var tx = x + 16; tx < x + w - 12; tx += step) {
              var t0 = proj(tx, y + d, z + h), t1 = proj(tx, y + d - 5, z + h);
              el("line", { x1: t0.x.toFixed(1), y1: t0.y.toFixed(1), x2: t1.x.toFixed(1), y2: t1.y.toFixed(1), stroke: pal.stroke, "stroke-width": 0.75, opacity: 0.4 }, svgEl);
            }
          }
          if (p.label) {
            var lp = proj(x + w * 0.5, y + d + 12, z);
            var pl = el("text", { x: lp.x.toFixed(1), y: (lp.y + 8).toFixed(1), "text-anchor": "middle", "font-size": 10, "font-family": "ui-monospace, monospace", fill: pal.text, opacity: 0.78 }, svgEl);
            pl.textContent = String(p.label);
          }
        });

        // 3. Depth-sort and draw interactive solids
        var sorted = solids.map(function (s, idx) {
          var c = s.cfg;
          var cx = s.kind === "cyl" ? Number(c.x || 0) : Number(c.x || 0) + Number(c.w || 60) * 0.5;
          var cy = s.kind === "cyl" ? Number(c.y || 0) : Number(c.y || 0) + Number(c.d || 60) * 0.5;
          var cz = Number(c.z || 0);
          var depth = cx * ca * 0.3 + (cx * sa + cy * ca) + cz * 0.12;
          var sid = "solid-" + (c.id || idx);
          return { s: s, depth: depth, sid: sid };
        });
        sorted.sort(function (a, b) { return a.depth - b.depth; });

        var solidLayer = el("g", null, svgEl);
        var solidRecords = [];
        sorted.forEach(function (entry) {
          var s = entry.s, c = s.cfg, sid = entry.sid;
          var highlight = Boolean(c.highlight);
          var selected = Boolean(selectedSolidId && selectedSolidId === sid);
          var pal = getPalette(String(c.tone || "neutral"), dark, highlight);
          var node;
          if (s.kind === "cyl") {
            node = drawCylinder(solidLayer, Number(c.x || 0), Number(c.y || 0), Number(c.z || 0), Number(c.r || 22), Number(c.h || 40), pal, highlight, selected, c.label, c.sublabel, sid);
          } else {
            node = drawBox(solidLayer, Number(c.x || 0), Number(c.y || 0), Number(c.z || 0), Number(c.w || 60), Number(c.d || 60), Number(c.h || 40), pal, highlight, selected, c.label, c.sublabel, sid);
          }
          var rec = { id: sid, kind: s.kind, label: c.label, sublabel: c.sublabel, detail: c.detail, highlight: highlight };
          solidRecords.push(rec);
          if (node) {
            node.addEventListener("click", function () {
              selectedSolidId = (selectedSolidId === sid) ? null : sid;
              rig.render();
            });
          }
        });

        // 4. Draw animated 3D conduits / pipes
        var pipeLayer = el("g", { style: "pointer-events:none;" }, svgEl);
        pipes.forEach(function (pp) {
          var pts = pp.pts || [];
          if (pts.length < 2) return;
          var cfg = pp.cfg || {};
          var mapped = pts.map(function (pt) { return proj(Number(pt[0] || 0), Number(pt[1] || 0), Number(pt[2] || 0)); });
          var dAttr = "M " + mapped.map(function (m) { return m.x.toFixed(1) + " " + m.y.toFixed(1); }).join(" L ");
          var strokeColor = cfg.color || (cfg.tone ? getPalette(String(cfg.tone), dark, true).left : (dark ? "#ea8c6e" : "#c96240"));
          var pw = Number(cfg.width || 2.5);

          el("path", {
            d: dAttr, fill: "none", stroke: dark ? "#0b0b0a" : "#ffffff",
            "stroke-width": pw + 2.0, "stroke-linecap": "round", "stroke-linejoin": "round", opacity: 0.72
          }, pipeLayer);
          el("path", {
            d: dAttr, fill: "none", stroke: strokeColor,
            "stroke-width": pw, "stroke-linecap": "round", "stroke-linejoin": "round",
            "stroke-dasharray": cfg.dashed ? "5 4" : undefined
          }, pipeLayer);

          if (cfg.animate !== false) {
            pipeSeq += 1;
            var pid = "dt-pipe-" + pipeSeq;
            el("path", { id: pid, d: dAttr, fill: "none" }, defs);
            var cnt = Math.max(1, Math.min(6, Number(cfg.count || 3)));
            var dur = Math.max(0.5, Number(cfg.speed || 1.8));
            for (var k = 0; k < cnt; k++) {
              var dot = el("circle", { r: 3.1, fill: strokeColor, stroke: "#ffffff", "stroke-width": 0.9 }, pipeLayer);
              var anim = el("animateMotion", {
                dur: dur + "s", begin: (-k * (dur / cnt)).toFixed(2) + "s",
                repeatCount: "indefinite", rotate: "auto"
              }, dot);
              el("mpath", { href: "#" + pid }, anim);
            }
          }
          if (cfg.label && mapped.length >= 2) {
            var mid = mapped[Math.floor(mapped.length / 2)];
            var lt = el("text", { x: mid.x.toFixed(1), y: (mid.y - 8).toFixed(1), "text-anchor": "middle", "font-size": 9.2, "font-weight": 600, "font-family": "ui-monospace, monospace", fill: strokeColor }, pipeLayer);
            lt.textContent = String(cfg.label);
          }
        });

        // 5. Render Telemetry & Inspector Dock below SVG (clean floor, zero overlapping dials)
        renderDock(dark, solidRecords);

        return rig;
      }
    };
    return rig;
  }

  window.DTIso = { createRig: createRig };
})();
<` + "/script>";

function injectBridge(html: string): string {
  // Inject `ISO_ENGINE_SCRIPT` BEFORE any <body> scripts execute so inline
  // initial renders (`window.DTIso.createRig(...)`) succeed immediately on mount.
  let out = html;
  if (out.includes("</head>")) {
    out = out.replace("</head>", `${ISO_ENGINE_SCRIPT}\n</head>`);
  } else if (/<body[^>]*>/i.test(out)) {
    out = out.replace(/(<body[^>]*>)/i, `$1\n${ISO_ENGINE_SCRIPT}`);
  } else {
    out = `${ISO_ENGINE_SCRIPT}\n${out}`;
  }

  if (out.includes("</body>")) {
    return out.replace("</body>", `${BRIDGE_SCRIPT}\n</body>`);
  }
  if (out.includes("</html>")) {
    return out.replace("</html>", `${BRIDGE_SCRIPT}\n</html>`);
  }
  return `${out}\n${BRIDGE_SCRIPT}`;
}

/**
 * Convenience: inject KaTeX, sanitize, optionally declare the color-scheme,
 * then add the host bridge. Suitable for a one-shot iframe `srcdoc` write.
 * `colorScheme` is omitted for callers that don't theme (or that want the
 * widget's own declaration to stand alone).
 */
export function prepareIframeHtml(
  html: string,
  colorScheme?: WidgetColorScheme,
): string {
  const sanitized = sanitizeIframeHtml(injectKaTeX(html));
  return injectBridge(
    colorScheme ? injectColorScheme(sanitized, colorScheme) : sanitized,
  );
}
