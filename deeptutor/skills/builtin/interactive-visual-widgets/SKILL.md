---
name: interactive-visual-widgets
description: Studio-grade design specification for DeepTutor's 7 interactive widget archetypes, safe Mermaid syntax, and native JSON widgets (`widget-json`, `rubric`, `matrix`, `flashcards`, `code-diff`) to teach Senior Software Engineering, System Design, and AI Agent internals visually.
---

# Interactive Visual Widgets — Studio Specification (7 Archetypes)

Use this skill whenever teaching a system, algorithm, incident, architecture decision, or code refactor via `visualize` OR inline inside `/chat` using fenced blocks:
- ```` ```widget ```` or ```` ```widget:<archetype> ```` (self-contained HTML + CSS + vanilla JS rendered in a themed sandboxed iframe)
- ```` ```widget-json ```` (native React interactive widgets: `rubric`, `matrix`, `flashcards`, `code-diff` — zero JS runtime error risk)
- ```` ```mermaid ```` (safe, properly quoted architecture/sequence/DAG diagrams)
- ```` ```svg ```` (clean crisp diagrams)

## Theme Tokens Available Automatically Inside Every `widget` Iframe

DeepTutor's host bridge automatically injects CSS custom properties into every ```` ```widget ```` document matching the active Light/Dark theme, plus `window.sendPrompt(text)` so widget buttons can prefill follow-up questions in the chat composer:
- `--dt-bg`, `--dt-card`, `--dt-fg`, `--dt-muted`, `--dt-border`
- `--dt-accent`, `--dt-ok`, `--dt-warn`, `--dt-err`

Use these variables with sensible fallbacks (e.g. `var(--dt-card, #ffffff)`) so every widget looks editorial in both Light and Dark mode.

## The 7 Studio Interactive Widget Archetypes

Choose the archetype that best fits the learning goal (and optionally declare it on the fence, e.g. ```` ```widget:war-room ````):

### 1. Anatomy 4-Tone 3D Isometric Rig (`widget:anatomy`)
- **Best for**: Hardware, CPU caches (L1/L2/L3/RAM), networking, load balancers, rate limiters, storage engines, LLM Transformer inference, pipeline mechanisms.
- **Built-in Engine (`window.DTIso` — ALREADY pre-injected into every widget iframe)**:
  Do NOT write low-level isometric math by hand and do NOT call `read_skill("anatomy")`. Call `window.DTIso.createRig(svgEl, { fig, title, width: 820, height: 410 })` with:
  - `.plate({ x, y, w, d, h: 14, label })` — machined baseplate with corner screws & ruler ticks.
  - `.box({ x, y, z, w, d, h, tone, label, sublabel, detail, highlight })` — Industrial CAD 4-tone 3D solid. Default inactive solids to `tone: "neutral"` (`highlight: false`); set `highlight: true` + `"accent"|"ok"|"warn"|"err"|"blue"` ONLY on the active hot-path module. Clicking any solid displays its `detail` in the bottom Inspector Dock.
  - `.cylinder({ x, y, z, r, h, tone, label, sublabel, detail, highlight })` — 3D isometric cylinder/bank/shard (clickable for detail).
  - `.pipe([[x1,y1,z1], [x2,y2,z2], ...], { tone, color, dashed, animate: true, count: 3, speed: 1.5, label })` — 3D conduit with animated flowing packet dots.
  - `.gauge({ value, max, label, unit, warnAt, errAt })` — auto-rendered cleanly in the Telemetry Dock below the 3D SVG (never clutters the 3D floor).
  - `.render()` — auto-fits camera, sorts by painter's depth, renders crisp Light/Dark SVG + Telemetry & Click-to-Inspect Dock.
- **Minimal Example Pattern**:
  ```html
  <div style="font-family:system-ui;background:var(--dt-bg);color:var(--dt-fg);padding:12px">
    <div id="controls" style="display:flex;gap:8px;flex-wrap:nowrap;overflow-x:auto;margin-bottom:10px"></div>
    <svg id="rig" style="width:100%;height:auto;display:block"></svg>
    <div id="readout" style="margin-top:8px;font:13px/1.5 ui-monospace,monospace"></div>
  </div>
  <script>
    const svg = document.getElementById("rig");
    function draw(mode) {
      const rig = window.DTIso.createRig(svg, { fig: "Fig 01", title: "CPU CACHE RIG" });
      rig.plate({ x: -20, y: -20, w: 420, d: 220, label: "MEMORY HIERARCHY" })
         .box({ x: 10, y: 20, z: 0, w: 70, d: 70, h: 75, tone: "neutral", label: "CPU Core", detail: "Pipeline execution core issuing load/store uops.", highlight: true })
         .box({ x: 110, y: 25, z: 0, w: 55, d: 60, h: 55, tone: mode === "l1" ? "ok" : "neutral", label: "L1 32KB", sublabel: "1 ns", detail: "Private per-core L1d cache (64B line, ~4 cycles).", highlight: mode === "l1" })
         .cylinder({ x: 280, y: 120, z: 0, r: 36, h: 85, tone: mode === "ram" ? "warn" : "neutral", label: "DDR5", sublabel: "100 ns", detail: "Main DRAM bank accessed on LLC miss (~100 ns).", highlight: mode === "ram" })
         .pipe([[80,55,40],[110,55,35],[280,120,45]], { tone: mode === "l1" ? "ok" : "err", animate: true, speed: mode === "l1" ? 0.9 : 2.8 })
         .gauge({ value: mode === "l1" ? 1 : 100, max: 120, unit: "ns", label: "Latency", warnAt: 15, errAt: 60 })
         .render();
    }
    draw("l1");
  </script>
  ```

### 2. Execution Trace & Algorithm Stepper (`widget:stepper`)
- **Best for**: LangGraph StateGraph execution, Raft consensus, MVCC transactions, event loops, algorithm traces, retry/backoff flows.
- **Must include**:
  - Step controls (`Prev`, `Next`, `Auto Play`, `Reset` + speed control).
  - Animated SVG flow/DAG highlighting the active node/edge (`active` accent, `done` green, `failed` red).
  - Live State Inspector panel showing variables, queue/stack contents, and step rationale.

### 3. Production Incident War-Room Simulator (`widget:war-room`)
- **Best for**: SEV-1 outages, thundering herd, connection pool exhaustion, cascading timeouts, Kafka consumer lag, split-brain.
- **Must include**:
  - Live telemetry strip (`p99 ms`, `5xx Error %`, `Saturation %`, `MTTR`) + real-time SVG latency sparkline.
  - Actionable mitigation controls (*Enable Circuit Breaker*, *Shed Load 429*, *Failover Replica*, *Flush Hot Key*, *Rollback*) that immediately change metrics and SVG node health.
  - Scrolling live incident log + `window.sendPrompt(...)` handoff to submit a postmortem.

### 4. Architecture Trade-off & Capacity Calculator (`widget:calculator`)
- **Best for**: Napkin math, cache sizing, DB sharding, RAG token budgets, LLM cost/latency planning.
- **Must include**:
  - Sliders (`DAU`, `Peak ×`, `Write %`, `Cache Hit %`, `Payload KB`) + Scenario Presets (*Startup*, *10x Spike*, *Black Friday*).
  - Live SVG load-distribution topology updating node colors at bottleneck thresholds + concrete derived KPIs (`QPS avg/peak`, `DB load %`, `Storage TB/yr`, `Est. Cost`).

### 5. Interactive Code Diff & Refactor Arena (`widget:diff` or ```` ```widget-json ```` `type: "code-diff"`)
- **Best for**: Staff PR reviews, concurrency bug fixes, N+1 elimination, idempotency, clean architecture refactors.
- **Must include**:
  - Side-by-side or toggleable *Before (Junior/Fragile)* vs *After (Senior/Production)* code with clickable annotated hotspot callouts explaining the failure mode, complexity delta, and test invariant.

### 6. Live Quiz & 100-Point Senior Rubric Grader (`widget:rubric` or ```` ```widget-json ```` `type: "rubric"`)
- **Best for**: Mock interviews, homework grading, architecture self-assessment.
- **Must include**:
  - 4 weighted criteria sliders/toggles (*Architecture & Boundaries 30%*, *Failure Modes & Edge Cases 25%*, *Simplicity 20%*, *Testing & Observability 25%*), live total `/100`, band verdict (`Junior` / `Mid` / `Senior` / `Staff`), and a button calling `window.sendPrompt(...)` to send the score breakdown to the mentor.

### 7. Interactive Flashcard & Architecture Decision Matrix (`widget:matrix` or ```` ```widget-json ```` `type: "matrix"` / `"flashcards"`)
- **Best for**: RFC/ADR technology comparisons (Kafka vs RabbitMQ vs Redis Streams; Postgres vs DynamoDB; RAG strategies) and spaced-repetition Senior trade-off recall.
- **Must include**:
  - Interactive criterion weight sliders (`Latency`, `Consistency`, `Ops Burden`, `Cost`) dynamically recomputing weighted totals and highlighting the winning option, OR flip-able trade-off flashcards with mastery tracking.

## Native Declarative `widget-json` Schemas (Zero-Error Interactive Cards)

When emitting a Rubric Grader, ADR Decision Matrix, Flashcard Deck, or Code Diff Arena, you may output a clean JSON block inside ```` ```widget-json ```` for instant native rendering:

- **Rubric**: `{"type":"rubric","title":"...","criteria":[{"name":"...","weight":30,"score":80,"hint":"..."}]}`
- **ADR Matrix**: `{"type":"matrix","title":"...","criteria":[{"id":"lat","label":"Latency","weight":4}],"options":[{"name":"Kafka","summary":"...","scores":{"lat":9}}]}`
- **Flashcards**: `{"type":"flashcards","title":"...","cards":[{"front":"...","back":"...","tag":"Trade-off"}]}`
- **Code Diff**: `{"type":"code-diff","title":"...","language":"python","beforeTitle":"Junior (Fragile)","afterTitle":"Senior (Production)","before":"...","after":"...","hotspots":[{"label":"Idempotency","note":"..."}]}`

## Mandatory Mermaid Syntax Guard Rules (Zero Diagram Errors)

To prevent Mermaid parser failures across all themes and languages:
1. **Always quote node labels** with double quotes whenever they contain parentheses `()`, colons `:`, commas `,`, brackets `[]`, slashes `/`, or Vietnamese punctuation:
   - GOOD: `A["Cache-Aside (Redis: 10k QPS)"] -->|"Miss 10%"| B["PostgreSQL Primary"]`
   - BAD: `A[Cache-Aside (Redis: 10k QPS)] -->|Miss: 10%| B[PostgreSQL (Primary)]`
2. **Never use Markdown formatting** (`**bold**`, `` `code` ``) or raw quotes `"` inside node labels; use plain text and `<br/>` for line breaks.
3. **Always start with a valid header** (`flowchart LR`, `flowchart TD`, `sequenceDiagram`, `stateDiagram-v2`).
4. **Keep diagrams sparse**: max 4–6 nodes per row, concise labels (`<= 6` words), no plain-number `$...$` LaTeX wrapping.

## Publication Sheet & Luka-Loop Group-A Illustration Craft (when rendering `widget` papers/diagrams)

- **Typography**: Use `'Inter', system-ui, sans-serif` with `font-variant-numeric: tabular-nums` inside comparison tables and metric badges so Vietnamese diacritics stay crisp inside narrow columns.
- **Zero Clipping**: Never set fixed heights with `overflow: hidden` on paper/callout containers (`height: auto`), since Vietnamese prose expands ~15–25% relative to English.
- **Editorial Callouts & Vector Flows**: For conceptual flows (Token Bucket, Cache-Aside, Prefill vs. Decode, Raft log replication), prefer pure HTML/CSS grid cards + inline `<svg>` nodes/paths with rounded pill badges on connectors (`border-radius: 999px`) rather than unstyled ASCII boxes.
