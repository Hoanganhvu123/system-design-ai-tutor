"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  Activity,
  Award,
  Box,
  Calculator,
  CheckCircle2,
  GitCompare,
  Layers,
  PanelRightOpen,
  Play,
  RotateCcw,
  Send,
  Table2,
} from "lucide-react";

export type WidgetArchetypeId =
  | "anatomy"
  | "stepper"
  | "war-room"
  | "calculator"
  | "diff"
  | "rubric"
  | "matrix";

export interface WidgetArchetypeMeta {
  id: WidgetArchetypeId;
  label: string;
  badge: string;
}

export const WIDGET_ARCHETYPES: Record<WidgetArchetypeId, WidgetArchetypeMeta> = {
  anatomy: {
    id: "anatomy",
    label: "Anatomy 4-Tone Isometric Rig",
    badge: "Isometric Lab",
  },
  stepper: {
    id: "stepper",
    label: "Execution Trace & Algorithm Stepper",
    badge: "Trace Stepper",
  },
  "war-room": {
    id: "war-room",
    label: "Production Incident War-Room Simulator",
    badge: "SEV-1 War-Room",
  },
  calculator: {
    id: "calculator",
    label: "Architecture Trade-off & Capacity Calculator",
    badge: "Capacity Studio",
  },
  diff: {
    id: "diff",
    label: "Interactive Code Diff & Refactor Arena",
    badge: "Refactor Arena",
  },
  rubric: {
    id: "rubric",
    label: "Live Quiz & 100-Point Senior Rubric Grader",
    badge: "100-Pt Rubric",
  },
  matrix: {
    id: "matrix",
    label: "Flashcard & Architecture Decision Matrix",
    badge: "ADR Matrix",
  },
};

export function detectWidgetArchetype(lang: string, raw: string): WidgetArchetypeMeta {
  const lowerLang = (lang || "").toLowerCase();
  const explicit = lowerLang.replace(/^(?:widget|html-widget|interactive)[:_-]?/, "");
  if (explicit === "anatomy" || explicit === "isometric" || explicit === "anatomy-isometric") {
    return WIDGET_ARCHETYPES.anatomy;
  }
  if (explicit === "stepper" || explicit === "trace" || explicit === "execution-stepper") {
    return WIDGET_ARCHETYPES.stepper;
  }
  if (explicit === "war-room" || explicit === "warroom" || explicit === "war-room-simulator") {
    return WIDGET_ARCHETYPES["war-room"];
  }
  if (explicit === "calculator" || explicit === "capacity" || explicit === "capacity-calculator") {
    return WIDGET_ARCHETYPES.calculator;
  }
  if (explicit === "diff" || explicit === "code-diff" || explicit === "code-diff-arena") {
    return WIDGET_ARCHETYPES.diff;
  }
  if (explicit === "rubric" || explicit === "quiz" || explicit === "rubric-quiz-grader") {
    return WIDGET_ARCHETYPES.rubric;
  }
  if (explicit === "matrix" || explicit === "adr" || explicit === "flashcards" || explicit === "adr-decision-matrix") {
    return WIDGET_ARCHETYPES.matrix;
  }

  const probe = (raw || "").slice(0, 1800).toLowerCase();
  if (probe.includes("isobox") || probe.includes("isometric")) return WIDGET_ARCHETYPES.anatomy;
  if (probe.includes("sev-1") || probe.includes("war-room") || probe.includes("mttr") || probe.includes("blast radius")) {
    return WIDGET_ARCHETYPES["war-room"];
  }
  if (probe.includes("rubric") || probe.includes("/100")) return WIDGET_ARCHETYPES.rubric;
  if (probe.includes("decision matrix") || probe.includes("flashcard")) return WIDGET_ARCHETYPES.matrix;
  if (probe.includes("before") && probe.includes("after") && probe.includes("refactor")) {
    return WIDGET_ARCHETYPES.diff;
  }
  if (probe.includes("step") && (probe.includes("play") || probe.includes("trace"))) {
    return WIDGET_ARCHETYPES.stepper;
  }
  return WIDGET_ARCHETYPES.calculator;
}

function ArchetypeIcon({ id }: { id: WidgetArchetypeId }) {
  switch (id) {
    case "anatomy":
      return <Box size={13} strokeWidth={1.8} />;
    case "stepper":
      return <Play size={13} strokeWidth={1.8} />;
    case "war-room":
      return <Activity size={13} strokeWidth={1.8} />;
    case "calculator":
      return <Calculator size={13} strokeWidth={1.8} />;
    case "diff":
      return <GitCompare size={13} strokeWidth={1.8} />;
    case "rubric":
      return <Award size={13} strokeWidth={1.8} />;
    case "matrix":
      return <Table2 size={13} strokeWidth={1.8} />;
  }
}

export function StudioWidgetFrame({
  archetype,
  title,
  onOpenArtifact,
  children,
}: {
  archetype: WidgetArchetypeMeta;
  title?: string;
  onOpenArtifact?: () => void;
  children: React.ReactNode;
}) {
  return (
    <div className="my-4 overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--card)] shadow-xs">
      <div className="flex items-center justify-between gap-2 border-b border-[var(--border)] bg-[var(--muted)]/40 px-3.5 py-2">
        <div className="flex min-w-0 items-center gap-2 text-xs font-medium text-[var(--foreground)]">
          <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-[var(--primary)]/10 text-[var(--primary)]">
            <ArchetypeIcon id={archetype.id} />
          </span>
          <span className="truncate">{title || archetype.label}</span>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <span className="rounded-full border border-[var(--border)] bg-[var(--card)] px-2 py-0.5 text-[10.5px] font-medium text-[var(--muted-foreground)]">
            {archetype.badge}
          </span>
          {onOpenArtifact ? (
            <button
              type="button"
              onClick={onOpenArtifact}
              className="inline-flex items-center gap-1 rounded-md border border-[var(--border)] bg-[var(--card)] px-2 py-0.5 text-[11px] font-medium text-[var(--foreground)] transition hover:bg-[var(--accent)]"
            >
              <PanelRightOpen size={12} />
              <span>Mở Artifact</span>
            </button>
          ) : null}
        </div>
      </div>
      <div className="p-2">{children}</div>
    </div>
  );
}

function sendPromptToComposer(text: string) {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("dt:visualize-prompt", { detail: text }));
  }
}

/* ---------- Native Interactive Rubric Grader ---------- */
interface RubricSpec {
  type: "rubric";
  title?: string;
  criteria: Array<{ name: string; weight: number; score?: number; hint?: string }>;
}

function RubricGraderWidget({ spec }: { spec: RubricSpec }) {
  const [scores, setScores] = useState<number[]>(() =>
    spec.criteria.map((c) => Math.max(0, Math.min(100, Number(c.score ?? 75)))),
  );
  useEffect(() => {
    setScores(
      spec.criteria.map((c) => Math.max(0, Math.min(100, Number(c.score ?? 75)))),
    );
  }, [spec.criteria]);
  const totalWeight = useMemo(
    () => spec.criteria.reduce((acc, c) => acc + Math.max(0, Number(c.weight || 0)), 0) || 100,
    [spec.criteria],
  );
  const weightedScore = useMemo(() => {
    const sum = spec.criteria.reduce(
      (acc, c, idx) => acc + (scores[idx] ?? 0) * Math.max(0, Number(c.weight || 0)),
      0,
    );
    return Math.round(sum / totalWeight);
  }, [scores, spec.criteria, totalWeight]);

  const band =
    weightedScore >= 90
      ? "Staff"
      : weightedScore >= 75
        ? "Senior"
        : weightedScore >= 55
          ? "Mid"
          : "Junior";

  return (
    <StudioWidgetFrame archetype={WIDGET_ARCHETYPES.rubric} title={spec.title}>
      <div className="space-y-3 p-2">
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border)] bg-[var(--muted)]/35 px-3 py-2">
          <div>
            <div className="text-[11px] uppercase tracking-wide text-[var(--muted-foreground)]">
              Senior Engineering Score
            </div>
            <div className="text-xl font-bold text-[var(--foreground)]">
              {weightedScore}
              <span className="text-sm font-normal text-[var(--muted-foreground)]"> / 100</span>
            </div>
          </div>
          <span className="rounded-full bg-[var(--primary)]/15 px-3 py-1 text-xs font-semibold text-[var(--primary)]">
            Band: {band}
          </span>
        </div>

        <div className="space-y-2.5">
          {spec.criteria.map((criterion, idx) => (
            <div key={`${criterion.name}-${idx}`} className="space-y-1">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-[var(--foreground)]">
                  {criterion.name}{" "}
                  <span className="text-[var(--muted-foreground)]">({criterion.weight}%)</span>
                </span>
                <span className="font-mono font-semibold text-[var(--foreground)]">
                  {scores[idx]}/100
                </span>
              </div>
              <input
                type="range"
                min={0}
                max={100}
                step={5}
                value={scores[idx]}
                onChange={(e) => {
                  const nextVal = Number(e.target.value);
                  setScores((prev) => prev.map((v, i) => (i === idx ? nextVal : v)));
                }}
                className="w-full accent-[var(--primary)]"
              />
              {criterion.hint ? (
                <p className="text-[11px] text-[var(--muted-foreground)]">{criterion.hint}</p>
              ) : null}
            </div>
          ))}
        </div>

        <div className="flex justify-end pt-1">
          <button
            type="button"
            onClick={() => {
              const summary = spec.criteria
                .map((c, idx) => `${c.name}: ${scores[idx]}/100`)
                .join(", ");
              sendPromptToComposer(
                `Mình tự chấm theo rubric được ${weightedScore}/100 (${band}) [${summary}]. Hãy phản biện điểm yếu nhất và đề xuất 1 bước nâng lên mức cao hơn.`,
              );
            }}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3 py-1.5 text-xs font-medium text-[var(--primary-foreground)] transition hover:opacity-90"
          >
            <Send size={12} />
            Gửi điểm cho Mentor phản biện
          </button>
        </div>
      </div>
    </StudioWidgetFrame>
  );
}

/* ---------- Native Interactive ADR Decision Matrix ---------- */
interface MatrixSpec {
  type: "matrix";
  title?: string;
  criteria: Array<{ id: string; label: string; weight: number }>;
  options: Array<{ name: string; summary?: string; scores: Record<string, number> }>;
}

function AdrMatrixWidget({ spec }: { spec: MatrixSpec }) {
  const [weights, setWeights] = useState<Record<string, number>>(() =>
    Object.fromEntries(spec.criteria.map((c) => [c.id, Number(c.weight ?? 3)])),
  );
  useEffect(() => {
    setWeights(
      Object.fromEntries(spec.criteria.map((c) => [c.id, Number(c.weight ?? 3)])),
    );
  }, [spec.criteria]);

  const ranked = useMemo(() => {
    const totalW =
      Object.values(weights).reduce((acc, w) => acc + Math.max(0, w), 0) || 1;
    return spec.options
      .map((opt) => {
        const raw = spec.criteria.reduce(
          (acc, c) => acc + Number(opt.scores?.[c.id] ?? 0) * (weights[c.id] ?? 1),
          0,
        );
        return { ...opt, total: Math.round((raw / totalW) * 10) / 10 };
      })
      .sort((a, b) => b.total - a.total);
  }, [spec.criteria, spec.options, weights]);

  return (
    <StudioWidgetFrame archetype={WIDGET_ARCHETYPES.matrix} title={spec.title}>
      <div className="space-y-3 p-2">
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {spec.criteria.map((c) => (
            <label
              key={c.id}
              className="rounded-lg border border-[var(--border)] bg-[var(--muted)]/30 p-2 text-xs"
            >
              <div className="flex justify-between font-medium text-[var(--foreground)]">
                <span className="truncate">{c.label}</span>
                <span className="font-mono text-[var(--primary)]">×{weights[c.id]}</span>
              </div>
              <input
                type="range"
                min={1}
                max={5}
                step={1}
                value={weights[c.id] ?? 3}
                onChange={(e) =>
                  setWeights((prev) => ({ ...prev, [c.id]: Number(e.target.value) }))
                }
                className="mt-1 w-full accent-[var(--primary)]"
              />
            </label>
          ))}
        </div>

        <div className="overflow-x-auto rounded-lg border border-[var(--border)]">
          <table className="w-full border-collapse text-xs">
            <thead>
              <tr className="bg-[var(--muted)]/50 text-left text-[var(--foreground)]">
                <th className="px-3 py-2 font-semibold">Phương án</th>
                {spec.criteria.map((c) => (
                  <th key={c.id} className="px-2 py-2 text-center font-medium">
                    {c.label}
                  </th>
                ))}
                <th className="px-3 py-2 text-right font-semibold">Weighted</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {ranked.map((opt, idx) => (
                <tr
                  key={opt.name}
                  className={idx === 0 ? "bg-[var(--primary)]/[0.06]" : ""}
                >
                  <td className="px-3 py-2">
                    <div className="flex items-center gap-1.5 font-medium text-[var(--foreground)]">
                      {idx === 0 ? (
                        <CheckCircle2 size={13} className="shrink-0 text-[var(--primary)]" />
                      ) : null}
                      <span>{opt.name}</span>
                    </div>
                    {opt.summary ? (
                      <div className="text-[11px] text-[var(--muted-foreground)]">
                        {opt.summary}
                      </div>
                    ) : null}
                  </td>
                  {spec.criteria.map((c) => (
                    <td
                      key={c.id}
                      className="px-2 py-2 text-center font-mono text-[var(--muted-foreground)]"
                    >
                      {opt.scores?.[c.id] ?? "—"}/10
                    </td>
                  ))}
                  <td className="px-3 py-2 text-right font-mono font-bold text-[var(--foreground)]">
                    {opt.total.toFixed(1)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </StudioWidgetFrame>
  );
}

/* ---------- Native Interactive Flashcards ---------- */
interface FlashcardsSpec {
  type: "flashcards";
  title?: string;
  cards: Array<{ front: string; back: string; tag?: string }>;
}

function FlashcardsWidget({ spec }: { spec: FlashcardsSpec }) {
  const [index, setIndex] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [mastered, setMastered] = useState<Set<number>>(() => new Set());
  const card = spec.cards[index] ?? spec.cards[0];

  if (!card) return null;

  return (
    <StudioWidgetFrame archetype={WIDGET_ARCHETYPES.matrix} title={spec.title || "Senior Trade-off Flashcards"}>
      <div className="space-y-3 p-2">
        <div className="flex items-center justify-between text-xs text-[var(--muted-foreground)]">
          <span>
            Thẻ {index + 1} / {spec.cards.length}
          </span>
          <span>Đã nắm: {mastered.size}/{spec.cards.length}</span>
        </div>

        <button
          type="button"
          onClick={() => setFlipped((v) => !v)}
          className="w-full rounded-xl border border-[var(--border)] bg-[var(--muted)]/30 p-5 text-left transition hover:border-[var(--primary)]/50"
        >
          {card.tag ? (
            <span className="mb-2 inline-block rounded-full bg-[var(--primary)]/10 px-2 py-0.5 text-[10.5px] font-medium text-[var(--primary)]">
              {card.tag}
            </span>
          ) : null}
          <div className="text-sm font-medium leading-relaxed text-[var(--foreground)]">
            {flipped ? card.back : card.front}
          </div>
          <div className="mt-3 text-[11px] text-[var(--muted-foreground)]">
            {flipped ? "Đang xem lời giải Senior · Bấm để lật lại" : "Bấm vào thẻ để xem góc nhìn Senior"}
          </div>
        </button>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex gap-1.5">
            <button
              type="button"
              onClick={() => {
                setIndex((i) => (i - 1 + spec.cards.length) % spec.cards.length);
                setFlipped(false);
              }}
              className="rounded-lg border border-[var(--border)] px-2.5 py-1 text-xs text-[var(--foreground)] hover:bg-[var(--muted)]"
            >
              Trước
            </button>
            <button
              type="button"
              onClick={() => {
                setIndex((i) => (i + 1) % spec.cards.length);
                setFlipped(false);
              }}
              className="rounded-lg border border-[var(--border)] px-2.5 py-1 text-xs text-[var(--foreground)] hover:bg-[var(--muted)]"
            >
              Tiếp
            </button>
          </div>
          <button
            type="button"
            onClick={() => {
              setMastered((prev) => {
                const next = new Set(prev);
                if (next.has(index)) next.delete(index);
                else next.add(index);
                return next;
              });
            }}
            className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium ${
              mastered.has(index)
                ? "bg-emerald-600/15 text-emerald-700 dark:text-emerald-300"
                : "border border-[var(--border)] text-[var(--foreground)] hover:bg-[var(--muted)]"
            }`}
          >
            <CheckCircle2 size={12} />
            {mastered.has(index) ? "Đã nắm vững" : "Đánh dấu đã nắm"}
          </button>
        </div>
      </div>
    </StudioWidgetFrame>
  );
}

/* ---------- Native Interactive Code Diff & Refactor Arena ---------- */
interface CodeDiffSpec {
  type: "code-diff";
  title?: string;
  language?: string;
  beforeTitle?: string;
  afterTitle?: string;
  before: string;
  after: string;
  hotspots?: Array<{ label: string; note: string }>;
}

function CodeDiffArenaWidget({ spec }: { spec: CodeDiffSpec }) {
  const [view, setView] = useState<"split" | "before" | "after">("split");
  const [activeHotspot, setActiveHotspot] = useState<number>(0);

  return (
    <StudioWidgetFrame archetype={WIDGET_ARCHETYPES.diff} title={spec.title}>
      <div className="space-y-3 p-2">
        <div className="flex items-center justify-between gap-2">
          <div className="inline-flex rounded-lg border border-[var(--border)] bg-[var(--muted)]/40 p-0.5 text-xs">
            {(["split", "before", "after"] as const).map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => setView(mode)}
                className={`rounded-md px-2.5 py-1 font-medium transition ${
                  view === mode
                    ? "bg-[var(--card)] text-[var(--foreground)] shadow-xs"
                    : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                }`}
              >
                {mode === "split" ? "So sánh 2 cột" : mode === "before" ? "Junior (Before)" : "Senior (After)"}
              </button>
            ))}
          </div>
          {spec.language ? (
            <span className="font-mono text-[11px] uppercase text-[var(--muted-foreground)]">
              {spec.language}
            </span>
          ) : null}
        </div>

        <div className={view === "split" ? "grid gap-2 md:grid-cols-2" : "grid gap-2"}>
          {view !== "after" ? (
            <div className="overflow-hidden rounded-lg border border-red-500/30 bg-[var(--muted)]/30">
              <div className="border-b border-red-500/20 bg-red-500/10 px-3 py-1.5 text-xs font-semibold text-red-700 dark:text-red-300">
                {spec.beforeTitle || "Before — Junior / Fragile"}
              </div>
              <pre className="overflow-x-auto p-3 font-mono text-xs leading-relaxed text-[var(--foreground)]">
                {spec.before}
              </pre>
            </div>
          ) : null}

          {view !== "before" ? (
            <div className="overflow-hidden rounded-lg border border-emerald-500/30 bg-[var(--muted)]/30">
              <div className="border-b border-emerald-500/20 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-700 dark:text-emerald-300">
                {spec.afterTitle || "After — Senior / Production"}
              </div>
              <pre className="overflow-x-auto p-3 font-mono text-xs leading-relaxed text-[var(--foreground)]">
                {spec.after}
              </pre>
            </div>
          ) : null}
        </div>

        {spec.hotspots && spec.hotspots.length > 0 ? (
          <div className="space-y-1.5 rounded-lg border border-[var(--border)] bg-[var(--muted)]/25 p-2.5">
            <div className="flex flex-wrap gap-1.5">
              {spec.hotspots.map((h, idx) => (
                <button
                  key={h.label}
                  type="button"
                  onClick={() => setActiveHotspot(idx)}
                  className={`rounded-md px-2 py-1 text-[11px] font-medium transition ${
                    activeHotspot === idx
                      ? "bg-[var(--primary)] text-[var(--primary-foreground)]"
                      : "border border-[var(--border)] bg-[var(--card)] text-[var(--foreground)]"
                  }`}
                >
                  <Layers size={11} className="mr-1 inline" />
                  {h.label}
                </button>
              ))}
            </div>
            <p className="text-xs leading-relaxed text-[var(--foreground)]">
              {spec.hotspots[activeHotspot]?.note}
            </p>
          </div>
        ) : null}
      </div>
    </StudioWidgetFrame>
  );
}

export function StudioJsonWidgetRenderer({
  raw,
  fallbackType,
}: {
  raw: string;
  fallbackType?: "rubric" | "matrix" | "flashcards" | "code-diff";
}) {
  const parsed = useMemo(() => {
    try {
      const obj = JSON.parse(raw.trim()) as Record<string, unknown>;
      if (obj && typeof obj === "object") {
        if (!obj.type && fallbackType) obj.type = fallbackType;
        return obj;
      }
      return null;
    } catch {
      return null;
    }
  }, [raw, fallbackType]);

  if (!parsed) {
    return (
      <div className="my-4 rounded-xl border border-[var(--border)] bg-[var(--muted)]/40 p-3 text-xs text-[var(--muted-foreground)]">
        <div className="mb-1 flex items-center gap-1.5 font-medium text-[var(--foreground)]">
          <RotateCcw size={12} />
          Đang tải widget dữ liệu…
        </div>
        <pre className="overflow-x-auto font-mono text-[11px]">{raw}</pre>
      </div>
    );
  }

  if (parsed.type === "rubric" && Array.isArray(parsed.criteria)) {
    return <RubricGraderWidget spec={parsed as unknown as RubricSpec} />;
  }
  if (
    parsed.type === "matrix" &&
    Array.isArray(parsed.criteria) &&
    Array.isArray(parsed.options)
  ) {
    return <AdrMatrixWidget spec={parsed as unknown as MatrixSpec} />;
  }
  if (parsed.type === "flashcards" && Array.isArray(parsed.cards)) {
    return <FlashcardsWidget spec={parsed as unknown as FlashcardsSpec} />;
  }
  if (
    parsed.type === "code-diff" &&
    typeof parsed.before === "string" &&
    typeof parsed.after === "string"
  ) {
    return <CodeDiffArenaWidget spec={parsed as unknown as CodeDiffSpec} />;
  }

  return (
    <pre className="my-4 overflow-x-auto rounded-xl border border-[var(--border)] bg-[var(--muted)]/40 p-3 font-mono text-xs text-[var(--foreground)]">
      {raw}
    </pre>
  );
}
