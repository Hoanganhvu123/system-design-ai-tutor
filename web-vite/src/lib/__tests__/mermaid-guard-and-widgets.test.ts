import { describe, expect, it } from "vitest";
import {
  parseMermaidFallbackSummary,
  sanitizeMermaidChart,
  simplifyMermaidFallback,
} from "../mermaid-guard";
import { prepareIframeHtml } from "../iframe-html";
import {
  applySeniorModeToPrompt,
  parseSeniorModePrefix,
  SENIOR_LEARNING_MODES,
} from "../senior-modes";
import {
  detectWidgetArchetype,
  WIDGET_ARCHETYPES,
} from "@/components/widgets/StudioWidgetRenderer";

describe("Mermaid syntax guard & graceful fallback", () => {
  it("quotes unquoted parentheses, colons, slashes, and edge labels in flowcharts", () => {
    const broken = [
      "flowchart LR",
      "  A[Cache-Aside (Redis: 10k QPS)] -->|Miss: 10% (DB)| B[PostgreSQL (Primary)]",
      "  B --> C{p99 > 200ms (Alert)?}",
    ].join("\n");

    const res = sanitizeMermaidChart(broken);
    expect(res.repaired).toBe(true);
    expect(res.chart).toContain('A["Cache-Aside (Redis: 10k QPS)"]');
    expect(res.chart).toContain('|"Miss: 10% (DB)"|');
    expect(res.chart).toContain('B["PostgreSQL (Primary)"]');
    expect(res.chart).toContain('C{"p99 > 200ms (Alert)?"}');
  });

  it("unwraps nested fences, normalizes unicode arrows, and auto-prepends flowchart header", () => {
    const messy = "```mermaid\nClient → API\nAPI ⇒ DB[(PostgreSQL)]\n```";
    const res = sanitizeMermaidChart(messy);
    expect(res.repaired).toBe(true);
    expect(res.chart.startsWith("flowchart TD")).toBe(true);
    expect(res.chart).toContain("Client --> API");
    expect(res.chart).toContain("API ==> DB[(PostgreSQL)]");
  });

  it("second-pass simplifier strips nested brackets and markdown inside labels", () => {
    const tricky = 'flowchart TD\n  A["**Bold** `code` (a[1])"] --> B["Done"];';
    const simplified = simplifyMermaidFallback(tricky);
    expect(simplified).not.toContain("**");
    expect(simplified).not.toContain("`");
    expect(simplified).not.toMatch(/;$/m);
  });

  it("handles pipes inside node labels, bracketed subgraphs, nested round parens, cylinders, and subroutines", () => {
    const complex = [
      "flowchart TD",
      "  subgraph cache[Cache Layer (L1/L2): Redis]",
      "    A[Read | Write] --> B[Hit | Miss]",
      "    C(Cache (Redis)) --> D(DB: (Primary))",
      "    DB[(PostgreSQL (Primary): 5432)] --> Sub[[Async Worker (v2): Retry]]",
      "  end",
    ].join("\n");

    const res = sanitizeMermaidChart(complex);
    expect(res.repaired).toBe(true);
    expect(res.chart).toContain('subgraph cache["Cache Layer (L1/L2): Redis"]');
    expect(res.chart).toContain('A["Read | Write"] --> B["Hit | Miss"]');
    expect(res.chart).toContain('C("Cache (Redis)") --> D("DB: (Primary)")');
    expect(res.chart).not.toContain('("DB: (Primary"))');
    expect(res.chart).toContain('DB[("PostgreSQL (Primary): 5432")]');
    expect(res.chart).toContain('Sub[["Async Worker (v2): Retry"]]');
  });

  it("extracts structured nodes and edges for pass-3 graceful fallback", () => {
    const chart = [
      "flowchart LR",
      '  Edge["API Gateway"] -->|"90% hit"| Cache["Redis L1"]',
      '  Cache -->|"10% miss"| DB["Postgres"]',
    ].join("\n");
    const summary = parseMermaidFallbackSummary(chart);
    expect(summary.diagramType).toBe("flowchart");
    expect(summary.nodes.length).toBe(3);
    expect(summary.edges).toEqual([
      { from: "Edge", to: "Cache", label: "90% hit" },
      { from: "Cache", to: "DB", label: "10% miss" },
    ]);
  });
});

describe("Studio Interactive Widgets (7 archetypes) & theme bridge", () => {
  it("resolves all 7 archetypes by fence tag and content heuristics", () => {
    expect(Object.keys(WIDGET_ARCHETYPES)).toHaveLength(7);
    expect(detectWidgetArchetype("widget:anatomy", "").id).toBe("anatomy");
    expect(detectWidgetArchetype("widget:stepper", "").id).toBe("stepper");
    expect(detectWidgetArchetype("widget:war-room", "").id).toBe("war-room");
    expect(detectWidgetArchetype("widget:calculator", "").id).toBe("calculator");
    expect(detectWidgetArchetype("widget:diff", "").id).toBe("diff");
    expect(detectWidgetArchetype("widget:rubric", "").id).toBe("rubric");
    expect(detectWidgetArchetype("widget:matrix", "").id).toBe("matrix");

    expect(detectWidgetArchetype("widget", "function isoBox(x,y,z){}").id).toBe("anatomy");
    expect(detectWidgetArchetype("widget", "SEV-1 blast radius MTTR").id).toBe("war-room");
  });

  it("injects DeepTutor light/dark/system theme CSS tokens into widget iframes", () => {
    const lightDoc = prepareIframeHtml("<html><head></head><body>Hi</body></html>", "light");
    const darkDoc = prepareIframeHtml("<html><head></head><body>Hi</body></html>", "dark");
    const sysDoc = prepareIframeHtml("<html><head></head><body>Hi</body></html>", "system");
    expect(lightDoc).toContain("--dt-bg:#faf9f5");
    expect(darkDoc).toContain("--dt-bg:#141413");
    expect(sysDoc).toContain("@media (prefers-color-scheme:dark)");
    expect(lightDoc).toContain("window.sendPrompt");
    expect(lightDoc).toContain("window.DTIso");
    // DTIso must be injected into <head> before inline <body> scripts execute
    expect(lightDoc.indexOf("<script data-dt-iso-engine>")).toBeLessThan(
      lightDoc.indexOf("<body>"),
    );

    const isoMatch = lightDoc.match(/<script data-dt-iso-engine>([\s\S]*?)<\/script>/);
    expect(isoMatch).not.toBeNull();
    // Ensure the injected 3D isometric engine is syntactically valid JS and includes Telemetry Dock + CAD cylinders
    expect(isoMatch![1]).toContain("dt-iso-dock");
    expect(isoMatch![1]).toContain("avgY");
    expect(() => new Function(isoMatch![1])).not.toThrow();
  });
});

describe("Senior Dev Learning Modes (6 modes)", () => {
  it("defines 6 modes, applies prompt prefix idempotently, and parses display badge cleanly", () => {
    expect(SENIOR_LEARNING_MODES).toHaveLength(6);
    const wrapped = applySeniorModeToPrompt("Thiết kế rate limiter", "war_room");
    expect(wrapped).toContain("[Senior Mode: Production War-Room");
    expect(wrapped).toContain("Thiết kế rate limiter");
    // Idempotent: second call must not double-prefix
    expect(applySeniorModeToPrompt(wrapped, "war_room")).toBe(wrapped);
    // Display parser extracts mode badge + clean user body
    const parsed = parseSeniorModePrefix(wrapped);
    expect(parsed.modeLabel).toContain("Production War-Room");
    expect(parsed.body).toBe("Thiết kế rate limiter");
    expect(parseSeniorModePrefix("Plain question")).toEqual({
      modeLabel: null,
      body: "Plain question",
    });
    // Null mode or empty text returns untouched
    expect(applySeniorModeToPrompt("Hello", null)).toBe("Hello");
    expect(applySeniorModeToPrompt("   ", "code_review")).toBe("   ");
  });
});
