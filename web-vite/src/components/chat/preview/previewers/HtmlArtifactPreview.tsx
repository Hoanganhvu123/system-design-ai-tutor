"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Check,
  Code2,
  Copy,
  Download,
  ExternalLink,
  Eye,
  Maximize2,
  Minimize2,
  RotateCw,
  X,
} from "lucide-react";
import { prepareIframeHtml, type WidgetColorScheme } from "@/lib/iframe-html";
import {
  getStoredThemePreference,
  resolveTheme,
  subscribeToThemeChanges,
  type Theme,
} from "@/lib/theme";
import type { FilePreviewSource } from "../previewerFor";

interface HtmlArtifactPreviewProps {
  source: FilePreviewSource;
  previewUrl: string | null;
  onClose?: () => void;
  isFullscreen?: boolean;
  onToggleFullscreen?: () => void;
  isResizing?: boolean;
}

function wrapRawSvgAsHtml(svgMarkup: string, title: string): string {
  return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>${title.replace(/</g, "&lt;")}</title>
<style>
  body {
    margin: 0;
    min-height: 100vh;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 20px;
    background: var(--dt-bg, #ffffff);
  }
  svg {
    max-width: 100%;
    height: auto;
    display: block;
  }
</style>
</head>
<body>
${svgMarkup}
</body>
</html>`;
}

export default function HtmlArtifactPreview({
  source,
  previewUrl,
  onClose,
  isFullscreen = false,
  onToggleFullscreen,
  isResizing = false,
}: HtmlArtifactPreviewProps) {
  const [viewMode, setViewMode] = useState<"preview" | "code">("preview");
  const [fetchedHtml, setFetchedHtml] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string>("");
  const [copied, setCopied] = useState<boolean>(false);
  const [reloadNonce, setReloadNonce] = useState<number>(0);
  const [theme, setTheme] = useState<Theme>(() =>
    resolveTheme(getStoredThemePreference()),
  );

  useEffect(() => {
    setTheme(resolveTheme(getStoredThemePreference()));
    return subscribeToThemeChanges(() => {
      setTheme(resolveTheme(getStoredThemePreference()));
    });
  }, []);

  useEffect(() => {
    if (source.htmlContent) {
      setFetchedHtml("");
      setError("");
      setLoading(false);
      return;
    }
    if (!previewUrl) return;

    let cancelled = false;
    setLoading(true);
    setError("");
    fetch(previewUrl)
      .then(async (resp) => {
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        return resp.text();
      })
      .then((txt) => {
        if (!cancelled) setFetchedHtml(txt);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load HTML artifact.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [source.htmlContent, previewUrl]);

  useEffect(() => {
    const onMessage = (event: MessageEvent) => {
      const data = event.data;
      if (data && data.type === "dt:send-prompt" && typeof data.text === "string") {
        window.dispatchEvent(
          new CustomEvent("dt:visualize-prompt", { detail: data.text }),
        );
      }
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, []);

  const rawCode = source.htmlContent ?? fetchedHtml;

  const preparedHtml = useMemo(() => {
    if (!rawCode.trim()) return "";
    const isSvgOnly =
      source.mimeType === "image/svg+xml" ||
      (/^\s*<svg[\s>]/i.test(rawCode) && !/<html[\s>]/i.test(rawCode));
    const docHtml = isSvgOnly
      ? wrapRawSvgAsHtml(rawCode, source.filename || "SVG Artifact")
      : rawCode;
    const scheme: WidgetColorScheme = theme === "dark" ? "dark" : "light";
    return prepareIframeHtml(docHtml, scheme);
  }, [rawCode, source.filename, source.mimeType, theme]);

  const handleCopyCode = useCallback(async () => {
    if (!rawCode) return;
    try {
      await navigator.clipboard.writeText(rawCode);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Ignore clipboard failures in restricted contexts.
    }
  }, [rawCode]);

  const handleDownload = useCallback(() => {
    if (!preparedHtml) return;
    const blob = new Blob([preparedHtml], { type: "text/html;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    const base = (source.filename || "artifact").replace(/\.(html?|svg)$/i, "");
    a.download = `${base}.html`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }, [preparedHtml, source.filename]);

  const handleOpenTab = useCallback(() => {
    if (!preparedHtml) return;
    const blob = new Blob([preparedHtml], { type: "text/html;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    window.open(url, "_blank", "noopener,noreferrer");
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  }, [preparedHtml]);

  const studioTitle = source.filename || "anatomy.html";

  return (
    <div className="flex h-full flex-col overflow-hidden bg-[var(--background)]">
      {/* Unified 44px Studio Header */}
      <div className="flex h-11 shrink-0 items-center justify-between gap-2 border-b border-[var(--border)] bg-[var(--card)] px-3">
        <div className="flex min-w-0 items-center gap-2">
          <div className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md border border-[var(--border)] bg-[var(--muted)]/50 text-[var(--primary)]">
            <Code2 size={13} strokeWidth={1.9} />
          </div>
          <span className="truncate text-[12.5px] font-semibold text-[var(--foreground)]">
            {studioTitle}
          </span>
          {source.subtitle && (
            <span className="hidden truncate rounded border border-[var(--border)] bg-[var(--muted)]/45 px-1.5 py-0.5 font-mono text-[9.5px] font-medium uppercase tracking-wide text-[var(--muted-foreground)] sm:inline-flex">
              {source.subtitle.split("·")[0]?.trim() || source.subtitle}
            </span>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          <div className="inline-flex h-7 items-center rounded-lg border border-[var(--border)] bg-[var(--muted)]/40 p-0.5">
            <button
              type="button"
              onClick={() => setViewMode("preview")}
              className={`inline-flex h-6 items-center gap-1 rounded-md px-2 text-[11px] font-medium transition ${
                viewMode === "preview"
                  ? "bg-[var(--card)] text-[var(--foreground)] shadow-xs"
                  : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
              }`}
            >
              <Eye size={11.5} />
              <span>Preview</span>
            </button>
            <button
              type="button"
              onClick={() => setViewMode("code")}
              className={`inline-flex h-6 items-center gap-1 rounded-md px-2 text-[11px] font-medium transition ${
                viewMode === "code"
                  ? "bg-[var(--card)] text-[var(--foreground)] shadow-xs"
                  : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
              }`}
            >
              <Code2 size={11.5} />
              <span>Code</span>
            </button>
          </div>

          <div className="h-4 w-px bg-[var(--border)]" />

          <button
            type="button"
            onClick={() => setReloadNonce((n) => n + 1)}
            title="Reload preview"
            aria-label="Reload preview"
            className="inline-flex h-7 w-7 items-center justify-center rounded-md text-[var(--muted-foreground)] transition hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
          >
            <RotateCw size={13} />
          </button>
          <button
            type="button"
            onClick={() => void handleCopyCode()}
            title="Copy source"
            aria-label="Copy source"
            className="inline-flex h-7 items-center gap-1 rounded-md px-2 text-[11px] font-medium text-[var(--muted-foreground)] transition hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
          >
            {copied ? (
              <Check size={12.5} className="text-emerald-500" />
            ) : (
              <Copy size={12.5} />
            )}
            <span className="hidden md:inline">{copied ? "Copied" : "Copy"}</span>
          </button>
          <button
            type="button"
            onClick={handleDownload}
            title="Download HTML"
            aria-label="Download HTML"
            className="inline-flex h-7 w-7 items-center justify-center rounded-md text-[var(--muted-foreground)] transition hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
          >
            <Download size={13} />
          </button>
          <button
            type="button"
            onClick={handleOpenTab}
            title="Open in new tab"
            aria-label="Open in new tab"
            className="inline-flex h-7 w-7 items-center justify-center rounded-md text-[var(--muted-foreground)] transition hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
          >
            <ExternalLink size={13} />
          </button>
          {onToggleFullscreen && (
            <button
              type="button"
              onClick={onToggleFullscreen}
              title={isFullscreen ? "Exit fullscreen" : "Fullscreen"}
              aria-label={isFullscreen ? "Exit fullscreen" : "Fullscreen"}
              className="inline-flex h-7 w-7 items-center justify-center rounded-md text-[var(--muted-foreground)] transition hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
            >
              {isFullscreen ? <Minimize2 size={13} /> : <Maximize2 size={13} />}
            </button>
          )}
          {onClose && (
            <button
              type="button"
              onClick={onClose}
              title="Close (Esc)"
              aria-label="Close"
              className="inline-flex h-7 w-7 items-center justify-center rounded-md text-[var(--muted-foreground)] transition hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
            >
              <X size={14} strokeWidth={1.9} />
            </button>
          )}
        </div>
      </div>

      {/* Body */}
      <div
        className={`min-h-0 flex-1 overflow-hidden ${
          isResizing ? "pointer-events-none select-none" : ""
        }`}
      >
        {loading ? (
          <div className="flex h-full items-center justify-center text-xs text-[var(--muted-foreground)]">
            Loading HTML artifact...
          </div>
        ) : error ? (
          <div className="flex h-full items-center justify-center p-6 text-center text-xs text-red-600 dark:text-red-400">
            {error}
          </div>
        ) : viewMode === "preview" ? (
          <iframe
            key={`${reloadNonce}-${theme}`}
            title={source.filename || "Interactive HTML Artifact"}
            srcDoc={preparedHtml}
            sandbox="allow-scripts allow-same-origin allow-forms"
            className="h-full w-full border-0 bg-[var(--background)]"
          />
        ) : (
          <pre className="h-full overflow-auto bg-[#0f172a] p-4 font-mono text-[12px] leading-relaxed text-[#e2e8f0]">
            <code>{rawCode}</code>
          </pre>
        )}
      </div>
    </div>
  );
}
