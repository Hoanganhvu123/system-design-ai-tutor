"use client";

import React from "react";
import {
  Activity,
  Box,
  FileText,
  GitCompare,
  GraduationCap,
  Mic2,
  X,
} from "lucide-react";
import {
  SENIOR_LEARNING_MODES,
  type SeniorLearningModeDef,
  type SeniorLearningModeId,
} from "@/lib/senior-modes";
import Tooltip from "@/shared/ui/Tooltip";

function ModeIcon({ id }: { id: SeniorLearningModeId }) {
  switch (id) {
    case "architect_lesson":
      return <GraduationCap size={13} strokeWidth={1.8} />;
    case "mock_interview":
      return <Mic2 size={13} strokeWidth={1.8} />;
    case "war_room":
      return <Activity size={13} strokeWidth={1.8} />;
    case "code_review":
      return <GitCompare size={13} strokeWidth={1.8} />;
    case "rfc_research":
      return <FileText size={13} strokeWidth={1.8} />;
    case "visual_anatomy":
      return <Box size={13} strokeWidth={1.8} />;
  }
}

export function SeniorModeBar({
  activeMode,
  onChange,
  onPickStarter,
  compact = false,
  disabled = false,
}: {
  activeMode: SeniorLearningModeId | null;
  onChange: (mode: SeniorLearningModeId | null) => void;
  onPickStarter?: (prompt: string) => void;
  compact?: boolean;
  disabled?: boolean;
}) {
  const selected: SeniorLearningModeDef | null =
    SENIOR_LEARNING_MODES.find((m) => m.id === activeMode) ?? null;

  return (
    <div className={`mx-auto w-full max-w-[768px] px-4 ${compact ? "pb-1.5" : "pb-2"}`}>
      <div
        role="group"
        aria-label="Senior Dev Learning Modes"
        className="flex flex-wrap items-center gap-1.5"
      >
        {SENIOR_LEARNING_MODES.map((mode) => {
          const isActive = activeMode === mode.id;
          return (
            <Tooltip key={mode.id} label={mode.description} side="top" delay={350}>
              <button
                type="button"
                disabled={disabled}
                aria-pressed={isActive}
                onClick={() => onChange(isActive ? null : mode.id)}
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11.5px] font-medium transition-all active:scale-[0.98] disabled:opacity-50 ${
                  isActive
                    ? "border-[var(--primary)] bg-[var(--primary)]/12 text-[var(--primary)] shadow-xs"
                    : "border-[var(--border)] bg-[var(--card)]/80 text-[var(--muted-foreground)] hover:border-[var(--foreground)]/25 hover:text-[var(--foreground)]"
                }`}
              >
                <ModeIcon id={mode.id} />
                <span>{compact ? mode.shortLabel : mode.label}</span>
              </button>
            </Tooltip>
          );
        })}

        {selected ? (
          <button
            type="button"
            onClick={() => onChange(null)}
            aria-label="Clear Senior learning mode"
            className="inline-flex h-6 w-6 items-center justify-center rounded-full text-[var(--muted-foreground)] transition hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
          >
            <X size={12} />
          </button>
        ) : null}
      </div>

      {selected && !compact && onPickStarter ? (
        <div className="mt-2 flex flex-wrap items-center gap-1.5 rounded-xl border border-[var(--border)] bg-[var(--card)]/70 px-3 py-2">
          <span className="text-[11px] font-medium text-[var(--muted-foreground)]">
            {selected.label}:
          </span>
          {selected.starterPrompts.map((prompt) => (
            <button
              key={prompt}
              type="button"
              disabled={disabled}
              onClick={() => onPickStarter(prompt)}
              className="max-w-full truncate rounded-lg border border-[var(--border)] bg-[var(--background)] px-2.5 py-1 text-left text-[11.5px] text-[var(--foreground)] transition hover:border-[var(--primary)]/50 hover:text-[var(--primary)]"
            >
              {prompt}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}

export default SeniorModeBar;
