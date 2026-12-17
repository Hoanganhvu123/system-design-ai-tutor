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

  function getPalette(tone, dark) {
    var lightMap = {
      neutral: { top: "#f8f7f2", left: "#e6e2d8", right: "#cfc9bc", stroke: "#5c574f", text: "#1f1d1b" },
      plate:   { top: "#f2efe7", left: "#ddd8cb", right: "#c4bdb0", stroke: "#6e675e", text: "#3b3732" },
      accent:  { top: "#f39d7e", left: "#d97757", right: "#a94a2b", stroke: "#642612", text: "#ffffff" },
      ok:      { top: "#6ee7b7", left: "#22c55e", right: "#15803d", stroke: "#0c4a24", text: "#052e16" },
      warn:    { top: "#fcd34d", left: "#f59e0b", right: "#b45309", stroke: "#6b2f04", text: "#451a03" },
      err:     { top: "#fca5a5", left: "#ef4444", right: "#b91c1c", stroke: "#650d0d", text: "#ffffff" },
      blue:    { top: "#93c5fd", left: "#3b82f6", right: "#1d4ed8", stroke: "#172554", text: "#ffffff" },
      dark:    { top: "#64748b", left: "#475569", right: "#1e293b", stroke: "#0f172a", text: "#f8fafc" }
    };
    var darkMap = {
      neutral: { top: "#373530", left: "#292723", right: "#1d1c19", stroke: "#8c8478", text: "#f4f1ea" },
      plate:   { top: "#272522", left: "#1d1c19", right: "#141311", stroke: "#666057", text: "#c9c2b5" },
      accent:  { top: "#ea8c6e", left: "#c45d3c", right: "#8f3c22", stroke: "#ffd0bf", text: "#ffffff" },
      ok:      { top: "#4ade80", left: "#16a34a", right: "#14532d", stroke: "#bbf7d0", text: "#022c22" },
      warn:    { top: "#fbbf24", left: "#d97706", right: "#92400e", stroke: "#fde68a", text: "#1c1917" },
      err:     { top: "#f87171", left: "#dc2626", right: "#991b1b", stroke: "#fecaca", text: "#ffffff" },
      blue:    { top: "#60a5fa", left: "#2563eb", right: "#1e40af", stroke: "#bfdbfe", text: "#ffffff" },
      dark:    { top: "#475569", left: "#334155", right: "#0f172a", stroke: "#94a3b8", text: "#f8fafc" }
    };
    var map = dark ? darkMap : lightMap;
    return map[tone] || map.neutral;
  }

  function createRig(svgEl, opts) {
    opts = opts || {};
    var width = Number(opts.width || 820);
    var height = Number(opts.height || 420);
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

    function rawIso(x, y, z) {
      return {
        x: x * ca - y * sa,
        y: (x * sa + y * ca) * se - z * ce
      };
    }

    function ptsStr(arr) {
      return arr.map(function (p) { return p.x.toFixed(1) + "," + p.y.toFixed(1); }).join(" ");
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

        // 1. Collect sample points for auto-fit camera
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
        gauges.forEach(function (g) {
          var gr = Number(g.r || 32), gx = Number(g.x || 0), gy = Number(g.y || 0), gz = Number(g.z || 0);
          addBoxSamples(gx - gr, gy - gr, gz, gr * 2, gr * 2, gr * 2.2);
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
          var padX = 48, padBottom = 34;
          scale = Math.min((width - padX * 2) / spanX, (height - padTop - padBottom) / spanY, 1.85);
          ox = width * 0.5 - ((minX + maxX) * 0.5) * scale;
          oy = padTop + (height - padTop - padBottom) * 0.5 - ((minY + maxY) * 0.5) * scale;
        }

        function proj(x, y, z) {
          var r = rawIso(x, y, z);
          return { x: ox + r.x * scale, y: oy + r.y * scale };
        }

        // Defs for crisp glow/shadow
        var defs = el("defs", null, svgEl);
        var gridBg = el("rect", {
          x: 1, y: 1, width: width - 2, height: height - 2, rx: 10,
          fill: dark ? "#141413" : "#faf8f3",
          stroke: dark ? "#2f2d2a" : "#e3ddd2",
          "stroke-width": 1
        }, svgEl);
        void gridBg;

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

        // 2. Render Baseplates
        plates.forEach(function (p) {
          var x = Number(p.x || 0), y = Number(p.y || 0), z = Number(p.z !== undefined ? p.z : -14);
          var w = Number(p.w || 300), d = Number(p.d || 220), h = Number(p.h || 14);
          var pal = getPalette("plate", dark);
          drawBox(svgEl, x, y, z, w, d, h, pal, false);
          if (p.screws !== false) {
            var corners = [[x + 10, y + 10], [x + w - 10, y + 10], [x + 10, y + d - 10], [x + w - 10, y + d - 10]];
            corners.forEach(function (c) {
              var pt = proj(c[0], c[1], z + h + 0.5);
              el("circle", { cx: pt.x.toFixed(1), cy: pt.y.toFixed(1), r: Math.max(2, 2.5 * scale), fill: pal.stroke, opacity: 0.45 }, svgEl);
            });
          }
          if (p.ticks !== false) {
            var step = Math.max(20, Math.round(w / 14));
            for (var tx = x + 16; tx < x + w - 12; tx += step) {
              var t0 = proj(tx, y + d, z + h), t1 = proj(tx, y + d - 5, z + h);
              el("line", { x1: t0.x.toFixed(1), y1: t0.y.toFixed(1), x2: t1.x.toFixed(1), y2: t1.y.toFixed(1), stroke: pal.stroke, "stroke-width": 0.8, opacity: 0.45 }, svgEl);
            }
          }
          if (p.label) {
            var lp = proj(x + w * 0.5, y + d + 12, z);
            var pl = el("text", { x: lp.x.toFixed(1), y: (lp.y + 8).toFixed(1), "text-anchor": "middle", "font-size": 10.5, "font-family": "ui-monospace, monospace", fill: pal.text, opacity: 0.8 }, svgEl);
            pl.textContent = String(p.label);
          }
        });

        function drawBox(parent, x, y, z, w, d, h, pal, highlight, label, sublabel) {
          var g = el("g", null, parent);
          var tFL = proj(x, y + d, z + h), tFR = proj(x + w, y + d, z + h);
          var tBR = proj(x + w, y, z + h), tBL = proj(x, y, z + h);
          var bFL = proj(x, y + d, z), bFR = proj(x + w, y + d, z), bBR = proj(x + w, y, z);

          var edgeStroke = highlight ? (dark ? "#ffd166" : "#b45309") : pal.stroke;
          var edgeWidth = highlight ? 1.7 : 0.9;
          el("polygon", { points: ptsStr([tBL, tBR, tFR, tFL]), fill: pal.top, stroke: edgeStroke, "stroke-width": edgeWidth, "stroke-linejoin": "round" }, g);
          el("polygon", { points: ptsStr([tFL, tFR, bFR, bFL]), fill: pal.left, stroke: edgeStroke, "stroke-width": edgeWidth, "stroke-linejoin": "round" }, g);
          el("polygon", { points: ptsStr([tFR, tBR, bBR, bFR]), fill: pal.right, stroke: edgeStroke, "stroke-width": edgeWidth, "stroke-linejoin": "round" }, g);

          if (label) {
            var c = proj(x + w * 0.5, y + d * 0.5, z + h + 2);
            var lbl = String(label);
            var fs = 10.5;
            var pw = Math.max(48, lbl.length * 6.4 + 14);
            var pillBg = dark ? "rgba(20,20,19,0.88)" : "rgba(255,255,255,0.92)";
            var pillStroke = highlight ? edgeStroke : (dark ? "#44403a" : "#d6cfc2");
            el("rect", {
              x: (c.x - pw * 0.5).toFixed(1), y: (c.y - 10).toFixed(1),
              width: pw.toFixed(1), height: sublabel ? 27 : 18, rx: 5,
              fill: pillBg, stroke: pillStroke, "stroke-width": 0.9
            }, g);
            var txt = el("text", {
              x: c.x.toFixed(1), y: (c.y + 3).toFixed(1), "text-anchor": "middle",
              "font-size": fs, "font-weight": 600, "font-family": "system-ui, sans-serif",
              fill: dark ? "#f4f1ea" : "#1f1d1b"
            }, g);
            txt.textContent = lbl;
            if (sublabel) {
              var sub = el("text", {
                x: c.x.toFixed(1), y: (c.y + 13).toFixed(1), "text-anchor": "middle",
                "font-size": 8.5, "font-family": "ui-monospace, monospace",
                fill: dark ? "#a39d93" : "#6b655f"
              }, g);
              sub.textContent = String(sublabel);
            }
          }
        }

        function drawCylinder(parent, x, y, z, r, h, pal, highlight, label, sublabel) {
          var g = el("g", null, parent);
          var steps = 20;
          var topPts = [], botPts = [];
          for (var i = 0; i < steps; i++) {
            var a = (i / steps) * Math.PI * 2;
            topPts.push(proj(x + Math.cos(a) * r, y + Math.sin(a) * r, z + h));
            botPts.push(proj(x + Math.cos(a) * r, y + Math.sin(a) * r, z));
          }
          // Find leftmost and rightmost projected x for silhouette wall
          var minIdx = 0, maxIdx = 0;
          for (var i2 = 1; i2 < steps; i2++) {
            if (topPts[i2].x < topPts[minIdx].x) minIdx = i2;
            if (topPts[i2].x > topPts[maxIdx].x) maxIdx = i2;
          }
          var wallPts = [];
          var idx = minIdx;
          while (true) {
            wallPts.push(botPts[idx]);
            if (idx === maxIdx) break;
            idx = (idx + 1) % steps;
            if (wallPts.length > steps + 2) break;
          }
          var rev = maxIdx;
          while (true) {
            wallPts.push(topPts[rev]);
            if (rev === minIdx) break;
            rev = (rev - 1 + steps) % steps;
            if (wallPts.length > steps * 2 + 4) break;
          }
          var edgeStroke = highlight ? (dark ? "#ffd166" : "#b45309") : pal.stroke;
          var edgeWidth = highlight ? 1.6 : 0.9;
          el("polygon", { points: ptsStr(wallPts), fill: pal.left, stroke: edgeStroke, "stroke-width": edgeWidth, "stroke-linejoin": "round" }, g);
          el("polygon", { points: ptsStr(topPts), fill: pal.top, stroke: edgeStroke, "stroke-width": edgeWidth, "stroke-linejoin": "round" }, g);

          if (label) {
            var c = proj(x, y, z + h + 2);
            var lbl = String(label);
            var pw = Math.max(46, lbl.length * 6.4 + 14);
            el("rect", {
              x: (c.x - pw * 0.5).toFixed(1), y: (c.y - 10).toFixed(1),
              width: pw.toFixed(1), height: sublabel ? 27 : 18, rx: 5,
              fill: dark ? "rgba(20,20,19,0.88)" : "rgba(255,255,255,0.92)",
              stroke: dark ? "#44403a" : "#d6cfc2", "stroke-width": 0.9
            }, g);
            var txt = el("text", { x: c.x.toFixed(1), y: (c.y + 3).toFixed(1), "text-anchor": "middle", "font-size": 10.5, "font-weight": 600, "font-family": "system-ui, sans-serif", fill: dark ? "#f4f1ea" : "#1f1d1b" }, g);
            txt.textContent = lbl;
            if (sublabel) {
              var sub = el("text", { x: c.x.toFixed(1), y: (c.y + 13).toFixed(1), "text-anchor": "middle", "font-size": 8.5, "font-family": "ui-monospace, monospace", fill: dark ? "#a39d93" : "#6b655f" }, g);
              sub.textContent = String(sublabel);
            }
          }
        }

        // 3. Depth-sort and draw solids
        var sorted = solids.map(function (s) {
          var c = s.cfg;
          var cx = s.kind === "cyl" ? Number(c.x || 0) : Number(c.x || 0) + Number(c.w || 60) * 0.5;
          var cy = s.kind === "cyl" ? Number(c.y || 0) : Number(c.y || 0) + Number(c.d || 60) * 0.5;
          var cz = Number(c.z || 0);
          var depth = cx * ca * 0.3 + (cx * sa + cy * ca) + cz * 0.12;
          return { s: s, depth: depth };
        });
        sorted.sort(function (a, b) { return a.depth - b.depth; });

        var solidLayer = el("g", null, svgEl);
        sorted.forEach(function (entry) {
          var s = entry.s, c = s.cfg;
          var pal = getPalette(String(c.tone || "neutral"), dark);
          if (s.kind === "cyl") {
            drawCylinder(solidLayer, Number(c.x || 0), Number(c.y || 0), Number(c.z || 0), Number(c.r || 22), Number(c.h || 40), pal, Boolean(c.highlight), c.label, c.sublabel);
          } else {
            drawBox(solidLayer, Number(c.x || 0), Number(c.y || 0), Number(c.z || 0), Number(c.w || 60), Number(c.d || 60), Number(c.h || 40), pal, Boolean(c.highlight), c.label, c.sublabel);
          }
        });

        // 4. Draw animated 3D conduits / pipes
        var pipeLayer = el("g", null, svgEl);
        pipes.forEach(function (pp) {
          var pts = pp.pts || [];
          if (pts.length < 2) return;
          var cfg = pp.cfg || {};
          var mapped = pts.map(function (pt) { return proj(Number(pt[0] || 0), Number(pt[1] || 0), Number(pt[2] || 0)); });
          var dAttr = "M " + mapped.map(function (m) { return m.x.toFixed(1) + " " + m.y.toFixed(1); }).join(" L ");
          var strokeColor = cfg.color || (cfg.tone ? getPalette(String(cfg.tone), dark).left : (dark ? "#d97757" : "#c45d3c"));
          var pw = Number(cfg.width || 2.8);

          el("path", {
            d: dAttr, fill: "none", stroke: dark ? "#0b0b0a" : "#ffffff",
            "stroke-width": pw + 2.2, "stroke-linecap": "round", "stroke-linejoin": "round", opacity: 0.7
          }, pipeLayer);
          var pathEl = el("path", {
            d: dAttr, fill: "none", stroke: strokeColor,
            "stroke-width": pw, "stroke-linecap": "round", "stroke-linejoin": "round",
            "stroke-dasharray": cfg.dashed ? "6 4" : undefined
          }, pipeLayer);

          if (cfg.animate !== false) {
            pipeSeq += 1;
            var pid = "dt-pipe-" + pipeSeq;
            el("path", { id: pid, d: dAttr, fill: "none" }, defs);
            var cnt = Math.max(1, Math.min(6, Number(cfg.count || 3)));
            var dur = Math.max(0.5, Number(cfg.speed || 1.8));
            for (var k = 0; k < cnt; k++) {
              var dot = el("circle", { r: 3.4, fill: strokeColor, stroke: "#ffffff", "stroke-width": 1 }, pipeLayer);
              var anim = el("animateMotion", {
                dur: dur + "s", begin: (-k * (dur / cnt)).toFixed(2) + "s",
                repeatCount: "indefinite", rotate: "auto"
              }, dot);
              el("mpath", { href: "#" + pid }, anim);
            }
          }
          if (cfg.label && mapped.length >= 2) {
            var mid = mapped[Math.floor(mapped.length / 2)];
            var lt = el("text", { x: mid.x.toFixed(1), y: (mid.y - 8).toFixed(1), "text-anchor": "middle", "font-size": 9.5, "font-weight": 600, "font-family": "ui-monospace, monospace", fill: strokeColor }, pipeLayer);
            lt.textContent = String(cfg.label);
          }
          void pathEl;
        });

        // 5. Draw 3D Dial Gauges
        var gaugeLayer = el("g", null, svgEl);
        gauges.forEach(function (g) {
          var gx = Number(g.x || 0), gy = Number(g.y || 0), gz = Number(g.z || 0);
          var gr = Number(g.r || 32);
          var pal = getPalette("neutral", dark);
          drawCylinder(gaugeLayer, gx, gy, gz, gr * 0.42, 16, pal, false);
          var center = proj(gx, gy, gz + 18 + gr);
          var R = Math.max(24, gr * scale * 0.92);

          el("circle", { cx: center.x.toFixed(1), cy: center.y.toFixed(1), r: R.toFixed(1), fill: dark ? "#1c1b1a" : "#ffffff", stroke: pal.stroke, "stroke-width": 2 }, gaugeLayer);
          el("circle", { cx: center.x.toFixed(1), cy: center.y.toFixed(1), r: (R - 4).toFixed(1), fill: "none", stroke: dark ? "#2f2d2a" : "#e5e0d5", "stroke-width": 3 }, gaugeLayer);

          var val = Math.max(0, Number(g.value || 0));
          var maxVal = Math.max(1, Number(g.max || 100));
          var ratio = Math.min(1, val / maxVal);
          var startDeg = -215, endDeg = 35;
          var needleDeg = startDeg + ratio * (endDeg - startDeg);
          var rad = needleDeg * Math.PI / 180;
          var needleColor = (g.errAt !== undefined && val >= Number(g.errAt)) ? "#ef4444" : ((g.warnAt !== undefined && val >= Number(g.warnAt)) ? "#f59e0b" : (dark ? "#34d399" : "#15803d"));

          var nx = center.x + Math.cos(rad) * (R - 8);
          var ny = center.y + Math.sin(rad) * (R - 8);
          el("line", { x1: center.x.toFixed(1), y1: center.y.toFixed(1), x2: nx.toFixed(1), y2: ny.toFixed(1), stroke: needleColor, "stroke-width": 2.4, "stroke-linecap": "round" }, gaugeLayer);
          el("circle", { cx: center.x.toFixed(1), cy: center.y.toFixed(1), r: 3.5, fill: pal.stroke }, gaugeLayer);

          var vTxt = el("text", { x: center.x.toFixed(1), y: (center.y + R * 0.48).toFixed(1), "text-anchor": "middle", "font-size": 10.5, "font-weight": 700, "font-family": "ui-monospace, monospace", fill: needleColor }, gaugeLayer);
          vTxt.textContent = String(g.value) + (g.unit ? " " + String(g.unit) : "");

          if (g.label) {
            var gl = el("text", { x: center.x.toFixed(1), y: (center.y + R + 13).toFixed(1), "text-anchor": "middle", "font-size": 9.5, "font-weight": 600, "font-family": "ui-monospace, monospace", fill: dark ? "#a39d93" : "#6b655f" }, gaugeLayer);
            gl.textContent = String(g.label);
          }
        });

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
