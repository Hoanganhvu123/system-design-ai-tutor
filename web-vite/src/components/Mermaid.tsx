"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { subscribeToThemeChanges } from "@/lib/theme";
import {
  parseMermaidFallbackSummary,
  sanitizeMermaidChart,
  simplifyMermaidFallback,
} from "@/lib/mermaid-guard";

interface MermaidProps {
  chart: string;
  className?: string;
}

let mermaidLoader: Promise<(typeof import("mermaid"))["default"]> | null = null;

// Read a CSS custom property from :root. We re-derive these on every render
// so the diagram colors track the active theme rather than freezing to the
// first-render palette.
function cssVar(name: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  const value = getComputedStyle(document.documentElement)
    .getPropertyValue(name)
    .trim();
  return value || fallback;
}

function themeVariablesFromCss() {
  // Mermaid expects opaque colors; we pull from the theme's --foreground /
  // --card / --border / --primary tokens so diagrams blend with the chat
  // surface in every theme (light, dark, snow, glass).
  return {
    primaryColor: cssVar("--card", "#ffffff"),
    primaryTextColor: cssVar("--foreground", "#1f1d1b"),
    primaryBorderColor: cssVar("--border", "#dbd4c8"),
    lineColor: cssVar("--muted-foreground", "#6b655f"),
    secondaryColor: cssVar("--muted", "#ece7dd"),
    tertiaryColor: cssVar("--background", "#faf9f6"),
    textColor: cssVar("--foreground", "#1f1d1b"),
    mainBkg: cssVar("--card", "#ffffff"),
  };
}

async function loadMermaid() {
  if (!mermaidLoader) {
    mermaidLoader = import("mermaid").then((module) => module.default);
  }
  return mermaidLoader;
}

// Re-applied on every render so theme changes pick up. mermaid.initialize()
// is idempotent and cheap; the heavy work is the dynamic import which the
// loader above only runs once.
function applyMermaidTheme(mermaid: (typeof import("mermaid"))["default"]) {
  mermaid.initialize({
    startOnLoad: false,
    suppressErrorRendering: true,
    theme: "base",
    securityLevel: "strict",
    fontFamily: "ui-sans-serif, system-ui, sans-serif",
    flowchart: {
      useMaxWidth: true,
      htmlLabels: false,
      curve: "basis",
    },
    themeVariables: themeVariablesFromCss(),
  });
}

function isMermaidErrorSvg(svg: string): boolean {
  const lower = (svg || "").toLowerCase();
  return (
    !lower.includes("<svg") ||
    lower.includes('aria-roledescription="error"') ||
    lower.includes("syntax error in text")
  );
}

function cleanupMermaidOrphans(id: string) {
  try {
    document.getElementById(id)?.remove();
    document.getElementById(`d${id}`)?.remove();
  } catch {
    /* ignore */
  }
}

let mermaidIdCounter = 0;

const DEBOUNCE_MS = 600;

export const Mermaid: React.FC<MermaidProps> = ({ chart, className = "" }) => {
  const { t } = useTranslation();
  const containerRef = useRef<HTMLDivElement>(null);
  const [svg, setSvg] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [stable, setStable] = useState(false);
  const [id] = useState(() => `mermaid-${++mermaidIdCounter}`);
  const [themeToken, setThemeToken] = useState(0);
  const lastChartRef = useRef(chart);

  useEffect(() => {
    lastChartRef.current = chart;
    setStable(false);

    const timer = window.setTimeout(() => {
      if (lastChartRef.current === chart) setStable(true);
    }, DEBOUNCE_MS);

    return () => window.clearTimeout(timer);
  }, [chart]);

  // Bump a token whenever the app's theme changes so the render effect below
  // re-runs with fresh theme variables. Without this the diagram would keep
  // its initial palette across light/dark/glass/snow switches.
  useEffect(() => {
    return subscribeToThemeChanges(() => setThemeToken((t) => t + 1));
  }, []);

  useEffect(() => {
    if (!stable) return;

    let cancelled = false;
    const renderChart = async () => {
      // The error view has no SVG container. A corrected chart must still
      // reach the renderer so success can mount that container again.
      if (!chart.trim()) return;

      try {
        const mermaid = await loadMermaid();
        applyMermaidTheme(mermaid);
        cleanupMermaidOrphans(id);

        // Pass 1: auto-sanitized Mermaid syntax (fixes unquoted labels/arrows/headers)
        const { chart: primaryChart } = sanitizeMermaidChart(chart);
        try {
          const { svg: renderedSvg } = await mermaid.render(id, primaryChart);
          if (isMermaidErrorSvg(renderedSvg)) {
            throw new Error("Mermaid rendered error SVG");
          }
          if (!cancelled) {
            setSvg(renderedSvg);
            setError(null);
          }
          return;
        } catch {
          cleanupMermaidOrphans(id);
        }

        // Pass 2: aggressive simplification fallback before degrading
        const simplifiedChart = simplifyMermaidFallback(chart);
        const { svg: fallbackSvg } = await mermaid.render(`${id}-r`, simplifiedChart);
        cleanupMermaidOrphans(`${id}-r`);
        if (isMermaidErrorSvg(fallbackSvg)) {
          throw new Error("Mermaid fallback rendered error SVG");
        }
        if (!cancelled) {
          setSvg(fallbackSvg);
          setError(null);
        }
      } catch (err) {
        cleanupMermaidOrphans(id);
        cleanupMermaidOrphans(`${id}-r`);
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : t("Failed to render diagram"),
          );
        }
      }
    };

    void renderChart();
    return () => {
      cancelled = true;
    };
  }, [stable, chart, id, t, themeToken]);

  const fallbackSummary = useMemo(
    () => (error ? parseMermaidFallbackSummary(chart) : null),
    [chart, error],
  );

  if (error) {
    const labelById = new Map(
      (fallbackSummary?.nodes ?? []).map((n) => [n.id, n.label]),
    );
    const hasStructuredFlow =
      (fallbackSummary?.edges.length ?? 0) > 0 ||
      (fallbackSummary?.nodes.length ?? 0) > 0;

    return (
      <div
        className={`my-4 rounded-xl border border-[var(--border)] bg-[var(--card)] p-4 ${className}`}
      >
        <div className="mb-2.5 flex items-center justify-between gap-2">
          <span className="text-xs font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
            {fallbackSummary?.diagramType || "Architecture Flow"} · Structured View
          </span>
          <span className="rounded-full border border-[var(--border)] bg-[var(--muted)]/60 px-2 py-0.5 text-[11px] text-[var(--muted-foreground)]">
            Auto-Fallback
          </span>
        </div>

        {hasStructuredFlow ? (
          <div className="space-y-2">
            {fallbackSummary && fallbackSummary.edges.length > 0 ? (
              <div className="flex flex-col gap-1.5">
                {fallbackSummary.edges.slice(0, 14).map((edge, idx) => (
                  <div
                    key={`${edge.from}-${edge.to}-${idx}`}
                    className="flex flex-wrap items-center gap-2 rounded-lg border border-[var(--border)]/70 bg-[var(--muted)]/35 px-3 py-1.5 text-xs"
                  >
                    <span className="rounded bg-[var(--card)] px-2 py-0.5 font-medium text-[var(--foreground)] shadow-xs">
                      {labelById.get(edge.from) || edge.from}
                    </span>
                    <span className="text-[var(--muted-foreground)]">
                      {edge.label ? `── ${edge.label} ──▶` : "──▶"}
                    </span>
                    <span className="rounded bg-[var(--card)] px-2 py-0.5 font-medium text-[var(--foreground)] shadow-xs">
                      {labelById.get(edge.to) || edge.to}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <div className="flex flex-wrap gap-2">
                {fallbackSummary?.nodes.slice(0, 16).map((node) => (
                  <span
                    key={node.id}
                    className="rounded-lg border border-[var(--border)] bg-[var(--muted)]/40 px-2.5 py-1 text-xs font-medium text-[var(--foreground)]"
                  >
                    {node.label}
                  </span>
                ))}
              </div>
            )}
          </div>
        ) : (
          <pre className="overflow-x-auto rounded-lg bg-[var(--muted)]/60 p-3 font-mono text-xs text-[var(--foreground)]">
            {chart}
          </pre>
        )}

        <details className="mt-3">
          <summary className="cursor-pointer text-xs text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
            {t("Show source")}
          </summary>
          <pre className="mt-2 overflow-x-auto rounded-lg bg-[var(--muted)] p-2.5 font-mono text-xs text-[var(--foreground)]">
            {chart}
          </pre>
        </details>
      </div>
    );
  }

  if (!stable && !svg) {
    return (
      <div
        className={`my-4 rounded-xl border border-[var(--border)] bg-[var(--muted)]/50 px-4 py-3 text-sm text-[var(--muted-foreground)] ${className}`}
      >
        {t("Rendering diagram...")}
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className={`my-6 flex justify-center overflow-x-auto ${className}`}
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  );
};

export default Mermaid;
