import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  Columns2,
  Download,
  ExternalLink,
  FileText,
  Image as ImageIcon,
  Layers,
  Loader2,
  Maximize2,
  Printer,
  Sparkles,
  Upload,
} from "lucide-react";

interface DemoItem {
  id: string;
  title: string;
  filename: string;
  description: string;
  size_bytes: number;
}

interface ExtractedFigure {
  file: string;
  page: number;
  source: string;
  width_px: number;
  height_px: number;
  caption?: string;
  url: string;
}

interface LukaJob {
  job_id: string;
  filename: string;
  created_at: string;
  total_pages: number;
  processed_pages: number;
  figures: ExtractedFigure[];
  page_urls: string[];
  original_pdf_url: string;
  output_html_url: string;
  used_llm: boolean;
  llm_model: string;
  llm_error?: string | null;
  translate_figures: boolean;
  qa_passed: boolean;
  embedded_images: number;
  tables_count: number;
  broken_anchors: number;
  output_bytes: number;
}

type ViewMode = "split" | "reader" | "figures";

export default function PdfStudioPage() {
  const [demos, setDemos] = useState<DemoItem[]>([]);
  const [jobs, setJobs] = useState<LukaJob[]>([]);
  const [activeJob, setActiveJob] = useState<LukaJob | null>(null);
  const [selectedDemoId, setSelectedDemoId] = useState<string>("decoding-canine-aging-final");
  const [viewMode, setViewMode] = useState<ViewMode>("split");
  const [translateFigures, setTranslateFigures] = useState<boolean>(true);
  const [busy, setBusy] = useState<boolean>(false);
  const [statusMsg, setStatusMsg] = useState<string>("");
  const [errorMsg, setErrorMsg] = useState<string>("");
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const iframeRef = useRef<HTMLIFrameElement | null>(null);

  const loadCatalog = useCallback(async () => {
    try {
      const resp = await fetch("/api/luka-pdf/demos");
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      const loadedDemos: DemoItem[] = Array.isArray(data.demos) ? data.demos : [];
      const loadedJobs: LukaJob[] = Array.isArray(data.jobs) ? data.jobs : [];
      setDemos(loadedDemos);
      setJobs(loadedJobs);
      if (loadedDemos.length > 0 && !loadedDemos.some((d) => d.id === selectedDemoId)) {
        setSelectedDemoId(loadedDemos[0].id);
      }
      setActiveJob((prev) => prev ?? loadedJobs[0] ?? null);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không thể tải danh sách PDF Studio.");
    }
  }, [selectedDemoId]);

  useEffect(() => {
    void loadCatalog();
  }, [loadCatalog]);

  const runTranslate = async (opts: { demoId?: string; file?: File }) => {
    setBusy(true);
    setErrorMsg("");
    setStatusMsg(
      opts.file
        ? `Đang tách hình ảnh (PyMuPDF) và dịch giữ bố cục "${opts.file.name}"...`
        : `Đang tách hình ảnh (PyMuPDF) và dịch giữ bố cục qua skill-luka-loop...`,
    );
    try {
      const form = new FormData();
      if (opts.file) {
        form.append("file", opts.file);
      } else if (opts.demoId) {
        form.append("demo_id", opts.demoId);
      }
      form.append("translate_figures", translateFigures ? "true" : "false");

      const resp = await fetch("/api/luka-pdf/translate", {
        method: "POST",
        body: form,
      });
      if (!resp.ok) {
        const detail = await resp.text();
        throw new Error(detail || `HTTP ${resp.status}`);
      }
      const job: LukaJob = await resp.json();
      setActiveJob(job);
      setJobs((prev) => [job, ...prev.filter((j) => j.job_id !== job.job_id)]);
      setStatusMsg(
        job.qa_passed
          ? `Hoàn tất Auto-QA (${job.embedded_images} ảnh nhúng, ${job.tables_count} bảng, ${Math.round(job.output_bytes / 1024)} KB).`
          : "Đã hoàn tất xử lý PDF.",
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Lỗi khi dịch PDF.");
      setStatusMsg("");
    } finally {
      setBusy(false);
    }
  };

  const handlePrintPdf = () => {
    const win = iframeRef.current?.contentWindow;
    if (win) {
      win.focus();
      win.print();
    } else if (activeJob) {
      window.open(activeJob.output_html_url, "_blank", "noopener,noreferrer");
    }
  };

  return (
    <div className="flex h-full min-h-0 flex-col overflow-hidden bg-[var(--background)] text-[var(--foreground)]">
      {/* Header + Controls */}
      <header className="shrink-0 border-b border-[var(--border)] bg-[var(--card)] px-5 py-3.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-[10px] border border-[var(--border)] bg-[var(--secondary)]">
              <FileText className="h-4.5 w-4.5" strokeWidth={1.7} />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-[18px] font-semibold tracking-tight">
                  PDF Studio · Luka-Loop
                </h1>
                <span className="rounded border border-[var(--border)] bg-[var(--secondary)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--muted-foreground)]">
                  skill-luka-loop v1.0.40
                </span>
              </div>
              <p className="text-xs text-[var(--muted-foreground)]">
                Tách hình &amp; vector PyMuPDF · Dịch Anh–Việt giữ nguyên bố cục từng trang · Auto-QA HTML
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Demo selector */}
            <div className="flex flex-wrap items-center gap-1.5">
              {demos.map((demo) => {
                const selected = demo.id === selectedDemoId;
                return (
                  <button
                    key={demo.id}
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      setSelectedDemoId(demo.id);
                      const existing = jobs.find((j) => j.filename === demo.filename);
                      if (existing) setActiveJob(existing);
                    }}
                    className={`rounded-[10px] border px-2.5 py-1.5 text-xs font-medium transition ${
                      selected
                        ? "border-[var(--primary)] bg-[var(--primary)] text-[var(--primary-foreground)]"
                        : "border-[var(--border)] bg-[var(--background)] hover:bg-[var(--accent)]"
                    }`}
                  >
                    {demo.title}
                  </button>
                );
              })}
            </div>

            <label className="flex cursor-pointer items-center gap-1.5 rounded-[10px] border border-[var(--border)] bg-[var(--background)] px-2.5 py-1.5 text-xs">
              <input
                type="checkbox"
                checked={translateFigures}
                onChange={(e) => setTranslateFigures(e.target.checked)}
                className="accent-[var(--primary)]"
              />
              <span>Dịch nhãn hình</span>
            </label>

            <input
              ref={fileInputRef}
              type="file"
              accept="application/pdf,.pdf"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) void runTranslate({ file: f });
                e.currentTarget.value = "";
              }}
            />
            <button
              type="button"
              disabled={busy}
              onClick={() => fileInputRef.current?.click()}
              className="inline-flex items-center gap-1.5 rounded-[10px] border border-[var(--border)] bg-[var(--background)] px-3 py-1.5 text-xs font-medium transition hover:bg-[var(--accent)] disabled:opacity-50"
            >
              <Upload className="h-3.5 w-3.5" />
              <span>Tải PDF lên</span>
            </button>

            <button
              type="button"
              disabled={busy}
              onClick={() => void runTranslate({ demoId: selectedDemoId })}
              className="inline-flex items-center gap-1.5 rounded-[10px] bg-[var(--primary)] px-3.5 py-1.5 text-xs font-medium text-[var(--primary-foreground)] transition hover:opacity-90 disabled:opacity-50"
            >
              {busy ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              <span>{busy ? "Đang dịch..." : "Dịch giữ bố cục (AI)"}</span>
            </button>
          </div>
        </div>

        {/* Status / QA bar + View Mode */}
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border)]/60 pt-2.5">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <div className="inline-flex rounded-[10px] border border-[var(--border)] bg-[var(--background)] p-0.5">
              <button
                type="button"
                onClick={() => setViewMode("split")}
                className={`inline-flex items-center gap-1.5 rounded-[8px] px-2.5 py-1 text-xs font-medium transition ${
                  viewMode === "split" ? "bg-[var(--primary)] text-[var(--primary-foreground)]" : "hover:bg-[var(--accent)]"
                }`}
              >
                <Columns2 className="h-3.5 w-3.5" />
                <span>Song song (Gốc | Bản dịch)</span>
              </button>
              <button
                type="button"
                onClick={() => setViewMode("reader")}
                className={`inline-flex items-center gap-1.5 rounded-[8px] px-2.5 py-1 text-xs font-medium transition ${
                  viewMode === "reader" ? "bg-[var(--primary)] text-[var(--primary-foreground)]" : "hover:bg-[var(--accent)]"
                }`}
              >
                <Maximize2 className="h-3.5 w-3.5" />
                <span>Đọc toàn trang</span>
              </button>
              <button
                type="button"
                onClick={() => setViewMode("figures")}
                className={`inline-flex items-center gap-1.5 rounded-[8px] px-2.5 py-1 text-xs font-medium transition ${
                  viewMode === "figures" ? "bg-[var(--primary)] text-[var(--primary-foreground)]" : "hover:bg-[var(--accent)]"
                }`}
              >
                <ImageIcon className="h-3.5 w-3.5" />
                <span>Hình ảnh tách được ({activeJob?.figures.length ?? 0})</span>
              </button>
            </div>

            {jobs.length > 1 && (
              <select
                aria-label="Lịch sử bản dịch"
                value={activeJob?.job_id ?? ""}
                onChange={(e) => {
                  const found = jobs.find((j) => j.job_id === e.target.value);
                  if (found) setActiveJob(found);
                }}
                className="rounded-[8px] border border-[var(--border)] bg-[var(--background)] px-2 py-1 text-xs"
              >
                {jobs.map((j) => (
                  <option key={j.job_id} value={j.job_id}>
                    {j.filename} ({j.figures.length} hình · {j.used_llm ? "AI" : "Fallback"})
                  </option>
                ))}
              </select>
            )}
          </div>

          {activeJob && (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span
                className={`inline-flex items-center gap-1 rounded px-2 py-0.5 font-mono text-[11px] ${
                  activeJob.qa_passed
                    ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                    : "bg-amber-500/15 text-amber-700"
                }`}
              >
                <CheckCircle2 className="h-3 w-3" />
                {activeJob.qa_passed ? "Auto-QA PASS" : "Checked"}
              </span>
              <span className="rounded border border-[var(--border)] px-2 py-0.5 font-mono text-[11px] text-[var(--muted-foreground)]">
                {activeJob.used_llm ? `AI · ${activeJob.llm_model || "gemini"}` : "Structured Fallback"}
              </span>
              <span className="font-mono text-[11px] text-[var(--muted-foreground)]">
                {activeJob.processed_pages}/{activeJob.total_pages} trang · {activeJob.embedded_images} ảnh · {activeJob.tables_count} bảng ·{" "}
                {Math.round(activeJob.output_bytes / 1024)} KB
              </span>
              <a
                href={activeJob.output_html_url}
                download={`${activeJob.filename.replace(/\.pdf$/i, "")}_vi.html`}
                className="inline-flex items-center gap-1 rounded-[8px] border border-[var(--border)] px-2 py-1 hover:bg-[var(--accent)]"
              >
                <Download className="h-3.5 w-3.5" />
                <span>HTML</span>
              </a>
              <button
                type="button"
                onClick={handlePrintPdf}
                className="inline-flex items-center gap-1 rounded-[8px] border border-[var(--border)] px-2 py-1 hover:bg-[var(--accent)]"
              >
                <Printer className="h-3.5 w-3.5" />
                <span>In PDF</span>
              </button>
              <a
                href={activeJob.output_html_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded-[8px] border border-[var(--border)] px-2 py-1 hover:bg-[var(--accent)]"
              >
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>
          )}
        </div>

        {(statusMsg || errorMsg) && (
          <div className={`mt-2 text-xs ${errorMsg ? "text-red-600 dark:text-red-400" : "text-[var(--muted-foreground)]"}`}>
            {errorMsg || statusMsg}
          </div>
        )}
      </header>

      {/* Main Content Area */}
      <main className="min-h-0 flex-1 overflow-hidden">
        {!activeJob ? (
          <div className="flex h-full flex-col items-center justify-center gap-3 p-8 text-center">
            <Layers className="h-10 w-10 text-[var(--muted-foreground)]" />
            <div className="text-base font-semibold">Chưa có bản dịch PDF nào trong phiên này</div>
            <p className="max-w-md text-xs text-[var(--muted-foreground)]">
              Chọn một tài liệu mẫu (như <strong>Decoding Canine Aging</strong> hoặc <strong>50k QPS Distributed Rate Limiter</strong>) hoặc tải tệp <code>.pdf</code> của bạn lên rồi nhấn <strong>Dịch giữ bố cục (AI)</strong>.
            </p>
          </div>
        ) : viewMode === "figures" ? (
          <div className="h-full overflow-y-auto p-6">
            <div className="mx-auto grid max-w-6xl gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {activeJob.figures.map((fig) => (
                <div
                  key={fig.file}
                  className="flex flex-col overflow-hidden rounded-[10px] border border-[var(--border)] bg-[var(--card)]"
                >
                  <div className="flex items-center justify-between border-b border-[var(--border)] px-3 py-2 text-xs">
                    <span className="font-mono font-medium">{fig.file}</span>
                    <span className="rounded bg-[var(--secondary)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--muted-foreground)]">
                      p.{fig.page} · {fig.source} · {fig.width_px}×{fig.height_px}
                    </span>
                  </div>
                  <div className="flex flex-1 items-center justify-center bg-[#f6f8fa] p-3">
                    <img
                      src={fig.url}
                      alt={fig.caption || fig.file}
                      className="max-h-64 w-auto rounded border border-black/10 object-contain"
                    />
                  </div>
                  {fig.caption && (
                    <div className="border-t border-[var(--border)] p-3 text-xs leading-relaxed text-[var(--muted-foreground)]">
                      {fig.caption}
                    </div>
                  )}
                </div>
              ))}
              {activeJob.figures.length === 0 && (
                <div className="col-span-full py-12 text-center text-sm text-[var(--muted-foreground)]">
                  Tài liệu này không chứa hình tách rời (hoặc toàn bộ sơ đồ đã dựng trực tiếp bằng Vector/HTML).
                </div>
              )}
            </div>
          </div>
        ) : viewMode === "reader" ? (
          <iframe
            ref={iframeRef}
            title={`Luka-Loop Reader — ${activeJob.filename}`}
            src={activeJob.output_html_url}
            className="h-full w-full border-0 bg-[#eef2f6]"
          />
        ) : (
          <div className="grid h-full min-h-0 grid-cols-1 divide-y divide-[var(--border)] lg:grid-cols-2 lg:divide-x lg:divide-y-0">
            {/* Left pane: Original PDF page PNGs */}
            <div className="flex min-h-0 flex-col overflow-hidden bg-[#eef2f6]">
              <div className="flex shrink-0 items-center justify-between border-b border-[var(--border)] bg-[var(--card)] px-4 py-2 text-xs font-medium">
                <span>Bản gốc tiếng Anh ({activeJob.filename})</span>
                <span className="font-mono text-[11px] text-[var(--muted-foreground)]">
                  {activeJob.page_urls.length} trang
                </span>
              </div>
              <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4">
                {activeJob.page_urls.map((url, idx) => (
                  <div key={url} className="mx-auto max-w-[880px] overflow-hidden rounded-md bg-white shadow-sm">
                    <img
                      src={url}
                      alt={`Original page ${idx + 1}`}
                      className="block w-full h-auto"
                    />
                  </div>
                ))}
              </div>
            </div>

            {/* Right pane: Layout-Preserving Vietnamese HTML */}
            <div className="flex min-h-0 flex-col overflow-hidden bg-[#eef2f6]">
              <div className="flex shrink-0 items-center justify-between border-b border-[var(--border)] bg-[var(--card)] px-4 py-2 text-xs font-medium">
                <span>Bản dịch tiếng Việt (Luka-Loop giữ bố cục + Auto-QA)</span>
                <span className="font-mono text-[11px] text-emerald-700 dark:text-emerald-400">
                  {activeJob.embedded_images} hình · {activeJob.tables_count} bảng
                </span>
              </div>
              <iframe
                ref={iframeRef}
                title={`Luka-Loop Translation — ${activeJob.filename}`}
                src={activeJob.output_html_url}
                className="min-h-0 w-full flex-1 border-0 bg-[#eef2f6]"
              />
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
