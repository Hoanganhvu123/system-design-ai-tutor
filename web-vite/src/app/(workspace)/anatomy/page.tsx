import React, { useEffect, useRef, useState } from "react";
import { ExternalLink, Layers, Moon, Sun } from "lucide-react";
import { StudioAnatomyIcon, StudioSystemDesignIcon } from "@/components/brand/ArchitectIcons";

type RigId = "llm" | "network" | "computer";

const RIGS: Array<{
  id: RigId;
  title: string;
  subtitle: string;
  src: string;
  notes: string[];
}> = [
  {
    id: "llm",
    title: "Kiến trúc LLM · Transformer Core Rig",
    subtitle:
      "BPE Tokenizer + RoPE · Multi-Head QKV Attention & KV Cache · SwiGLU FFN + Residual · Autoregressive LM Head",
    src: "/anatomy/llm-transformer-rig.html",
    notes: [
      "Prefill chạy Q/K/V song song trên toàn bộ prompt nên Compute-bound (nghẽn Tensor Core); Decode sinh từng token nên Memory-BW bound.",
      "KV Cache lưu các vector Key/Value quá khứ trong HBM để tránh tính lại O(N²), nhưng context 128K có thể ngốn ~24 GB — cần GQA & PagedAttention.",
      "Pre-RMSNorm + đường Residual Stream (x + Attn + FFN) giúp dòng gradient ổn định, trong khi SwiGLU FFN và Top-p Sampler quyết định đầu ra từng token.",
    ],
  },
  {
    id: "network",
    title: "Kiến trúc Mạng · Edge Switchboard",
    subtitle: "Token Bucket Rate Limiter · L7 Router · Redis Edge Cache · Primary DB & p99 Gauge",
    src: "/anatomy/network-switchboard.html",
    notes: [
      "Token Bucket xả burst (429) ở rìa mạng để giữ QPS xuống DB luôn ổn định dưới ngưỡng bão hòa.",
      "Cache Stampede (hot key hết hạn ở 50k QPS, hit tụt 40%) đẩy 30,000 QPS xuống DB khiến p99 vọt 420 ms.",
      "Singleflight / Lock gộp miss đồng thời + TTL jitter giúp giữ p99 ở ~35 ms dù traffic đột biến 10x.",
    ],
  },
  {
    id: "computer",
    title: "Kiến trúc Máy tính · CPU & Memory Rig",
    subtitle: "CPU Pipeline (IF/ID/EX/WB) · Tháp Cache L1 / L2 / L3 · Memory Bus & DDR5 DRAM",
    src: "/anatomy/cpu-memory-rig.html",
    notes: [
      "L1 Cache Hit (32 KB, ~1 ns ≈ 4 cycles) giữ ALU chạy liên tục với IPC ≈ 0.95.",
      "L3 Shared Hit (16 MB, ~12 ns ≈ 48 cycles) bắt đầu tạo stall nhẹ trên ROB của CPU Out-of-Order.",
      "DDR5 Cold Miss (~100 ns ≈ 400 cycles) làm CPU treo chờ nạp cache line 64B (IPC tụt còn 0.11).",
    ],
  },
];

export default function AnatomyLabPage() {
  const [activeId, setActiveId] = useState<RigId>("llm");
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const iframeRef = useRef<HTMLIFrameElement | null>(null);
  const rig = RIGS.find((item) => item.id === activeId) ?? RIGS[0];

  useEffect(() => {
    const syncHost = () => {
      setTheme(document.documentElement.classList.contains("dark") ? "dark" : "light");
    };
    syncHost();
    const observer = new MutationObserver(syncHost);
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class"],
    });
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    iframeRef.current?.contentWindow?.postMessage({ theme }, "*");
  }, [theme, activeId]);

  const iframeUrl = `${rig.src}?theme=${theme}`;

  return (
    <div className="flex h-full min-h-0 flex-col overflow-y-auto bg-[var(--background)] px-6 py-5 text-[var(--foreground)]">
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-4">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] pb-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-[10px] border border-[var(--border)] bg-[var(--secondary)] text-[var(--foreground)]">
              <StudioAnatomyIcon className="h-5 w-5" strokeWidth={1.6} />
            </div>
            <div>
              <h1 className="text-[22px] font-semibold leading-[1.33] tracking-tight text-[var(--foreground)]">
                Anatomy Isometric Lab
              </h1>
              <p className="text-xs text-[var(--muted-foreground)]">
                Mô hình phần cứng tương tác 4-tone Isometric SVG (core{" "}
                <code className="font-mono">wheresryan22/anatomy</code>)
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {RIGS.map((item) => {
              const Icon =
                item.id === "llm"
                  ? Layers
                  : item.id === "network"
                    ? StudioSystemDesignIcon
                    : StudioAnatomyIcon;
              const selected = item.id === activeId;
              const label =
                item.id === "llm"
                  ? "LLM & Transformer"
                  : item.id === "network"
                    ? "Kiến trúc Mạng"
                    : "Kiến trúc Máy tính";
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setActiveId(item.id)}
                  className={`inline-flex items-center gap-1.5 rounded-[10px] border px-3 py-1.5 text-xs font-medium transition ${
                    selected
                      ? "border-[var(--primary)] bg-[var(--primary)] text-[var(--primary-foreground)]"
                      : "border-[var(--border)] bg-[var(--card)] text-[var(--foreground)] hover:bg-[var(--accent)]"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span>{label}</span>
                </button>
              );
            })}

            <button
              type="button"
              onClick={() => setTheme((prev) => (prev === "light" ? "dark" : "light"))}
              className="inline-flex items-center gap-1.5 rounded-[10px] border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5 text-xs transition hover:bg-[var(--accent)]"
              title="Đổi giao diện mô hình"
            >
              {theme === "light" ? <Moon className="h-3.5 w-3.5" /> : <Sun className="h-3.5 w-3.5" />}
              <span>{theme === "light" ? "Tối" : "Sáng"}</span>
            </button>

            <a
              href={iframeUrl}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-[10px] border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5 text-xs transition hover:bg-[var(--accent)]"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              <span>Mở toàn màn hình</span>
            </a>
          </div>
        </header>

        <div className="overflow-hidden rounded-[10px] border border-[var(--border)] bg-[var(--card)]">
          <iframe
            ref={iframeRef}
            key={rig.src}
            src={iframeUrl}
            title={rig.title}
            className="h-[760px] w-full border-0"
          />
        </div>

        <section className="grid gap-3 rounded-[10px] border border-[var(--border)] bg-[var(--card)] p-4 md:grid-cols-3">
          {rig.notes.map((line, index) => (
            <div key={index} className="rounded-[10px] border border-[var(--border)] p-3">
              <div className="mb-1 font-mono text-[11px] uppercase tracking-wider text-[var(--muted-foreground)]">
                Điểm chốt #{index + 1}
              </div>
              <p className="text-xs leading-relaxed text-[var(--foreground)]">{line}</p>
            </div>
          ))}
        </section>
      </div>
    </div>
  );
}
