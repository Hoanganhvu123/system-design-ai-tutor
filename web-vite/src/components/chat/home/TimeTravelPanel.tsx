"use client";

import React, { useState } from "react";
import { GitBranch, History, Play, RefreshCw, X } from "lucide-react";

export interface ThreadCheckpointEntry {
  thread_id: string;
  checkpoint_id: string;
  parent_checkpoint_id: string | null;
  step: number | null;
  source: string | null;
  created_at?: string | null;
  next?: string[];
  replayable?: boolean;
  can_fork?: boolean;
  state?: {
    node_trace?: string[];
    target_lesson_id?: string;
    tutor_mode?: string;
    intent?: string;
    gate_verdict?: string;
    terminal_outcome?: string;
  };
  values_preview?: {
    user_message?: string;
    final_answer_preview?: string;
    specialist_count?: number;
  };
}

export interface ForkStateDraft {
  user_message?: string;
  tutor_mode?: string;
  target_lesson_id?: string;
}

const FORK_MODE_OPTIONS = [
  { value: "", label: "Giữ nguyên mode" },
  { value: "tutor", label: "Mentor" },
  { value: "architect_lesson", label: "Lesson" },
  { value: "mock_interview", label: "Interview" },
  { value: "war_room", label: "War-Room" },
  { value: "code_review", label: "Review" },
  { value: "rfc_research", label: "RFC" },
  { value: "visual_anatomy", label: "Anatomy" },
];

/**
 * Native LangGraph Time-Travel Inspector: browse thread checkpoints,
 * Replay from an earlier checkpoint, or Fork with edited state.
 */
export function TimeTravelPanel({
  threadId,
  checkpoints,
  loading = false,
  busy = false,
  error = null,
  onRefresh,
  onReplay,
  onFork,
  onClose,
}: {
  threadId: string;
  checkpoints: ThreadCheckpointEntry[];
  loading?: boolean;
  busy?: boolean;
  error?: string | null;
  onRefresh?: () => void;
  onReplay: (checkpointId: string) => void;
  onFork: (checkpointId: string, values: ForkStateDraft) => void;
  onClose?: () => void;
}) {
  const [forkingId, setForkingId] = useState<string | null>(null);
  const [draftMessage, setDraftMessage] = useState("");
  const [draftMode, setDraftMode] = useState("");
  const [draftLesson, setDraftLesson] = useState("");
  const [initialDraft, setInitialDraft] = useState<{
    message: string;
    mode: string;
    lesson: string;
  }>({ message: "", mode: "", lesson: "" });
  const [validationError, setValidationError] = useState<string | null>(null);

  const openForkForm = (entry: ThreadCheckpointEntry) => {
    if (forkingId === entry.checkpoint_id) {
      setForkingId(null);
      setValidationError(null);
      return;
    }
    const initMsg = entry.values_preview?.user_message ?? "";
    const initMode = entry.state?.tutor_mode ?? "";
    const initLesson = entry.state?.target_lesson_id ?? "";
    setForkingId(entry.checkpoint_id);
    setDraftMessage(initMsg);
    setDraftMode(initMode);
    setDraftLesson(initLesson);
    setInitialDraft({ message: initMsg, mode: initMode, lesson: initLesson });
    setValidationError(null);
  };

  const handleForkSubmit = (checkpointId: string) => {
    const patch: ForkStateDraft = {};
    const trimmedMsg = draftMessage.trim();
    const trimmedMode = draftMode.trim();
    const trimmedLesson = draftLesson.trim();
    // Only send modified fields so unchanged 140-char preview messages never truncate full prompts.
    if (trimmedMsg && trimmedMsg !== initialDraft.message.trim()) {
      patch.user_message = trimmedMsg;
    }
    if (trimmedMode && trimmedMode !== initialDraft.mode.trim()) {
      patch.tutor_mode = trimmedMode;
    }
    if (trimmedLesson && trimmedLesson !== initialDraft.lesson.trim()) {
      patch.target_lesson_id = trimmedLesson;
    }
    if (Object.keys(patch).length === 0) {
      setValidationError("Chỉnh sửa ít nhất 1 trường trước khi Fork.");
      return;
    }
    setValidationError(null);
    setForkingId(null);
    onFork(checkpointId, patch);
  };

  return (
    <div
      className="shrink-0 overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--card)] text-xs"
      aria-label="LangGraph Time-Travel"
    >
      <div className="flex items-center justify-between gap-2 border-b border-[var(--border)] px-3 py-2">
        <div className="flex min-w-0 items-center gap-1.5">
          <History size={13} className="shrink-0 text-[var(--primary)]" />
          <span className="truncate font-semibold text-[var(--foreground)]">
            Time-Travel Checkpoints
          </span>
          <span className="rounded-full bg-[var(--muted)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--muted-foreground)]">
            {checkpoints.length}
          </span>
        </div>
        <div className="flex items-center gap-1">
          {onRefresh ? (
            <button
              type="button"
              onClick={onRefresh}
              disabled={loading || busy}
              aria-label="Làm mới lịch sử checkpoint"
              className="rounded-md p-1 text-[var(--muted-foreground)] transition hover:bg-[var(--muted)] hover:text-[var(--foreground)] disabled:opacity-50"
            >
              <RefreshCw size={12} className={loading ? "animate-spin" : ""} />
            </button>
          ) : null}
          {onClose ? (
            <button
              type="button"
              onClick={onClose}
              aria-label="Đóng Time-Travel"
              className="rounded-md p-1 text-[var(--muted-foreground)] transition hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
            >
              <X size={12} />
            </button>
          ) : null}
        </div>
      </div>

      <div className="max-h-40 space-y-2 overflow-y-auto px-3 py-2">
        <div className="truncate font-mono text-[10.5px] text-[var(--muted-foreground)]">
          thread: {threadId}
        </div>

        {error ? (
          <div
            role="alert"
            className="rounded-lg border border-red-500/30 bg-red-500/10 px-2.5 py-1.5 text-[11px] text-red-700 dark:text-red-300"
          >
            {error}
          </div>
        ) : null}

        {loading && checkpoints.length === 0 ? (
          <div className="py-3 text-center text-[11px] text-[var(--muted-foreground)]">
            Đang tải lịch sử checkpoint LangGraph…
          </div>
        ) : checkpoints.length === 0 ? (
          <div className="py-3 text-center text-[11px] text-[var(--muted-foreground)]">
            Chưa có checkpoint nào. Gửi một câu hỏi để tạo lịch sử Time-Travel.
          </div>
        ) : (
          <ul className="space-y-2">
            {checkpoints.map((cp) => {
              const shortId = cp.checkpoint_id.slice(0, 8);
              const nextList = cp.next ?? [];
              const trace = cp.state?.node_trace ?? [];
              const isForkOpen = forkingId === cp.checkpoint_id;
              return (
                <li
                  key={cp.checkpoint_id}
                  className="rounded-lg border border-[var(--border)] bg-[var(--muted)]/20 p-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-1.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="rounded bg-[var(--primary)]/12 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--primary)]">
                        step {cp.step ?? "?"}
                      </span>
                      <span className="font-mono text-[10.5px] text-[var(--foreground)]">
                        {shortId}
                      </span>
                      {cp.state?.target_lesson_id ? (
                        <span className="rounded-full bg-[var(--muted)] px-1.5 py-0.5 text-[10px] text-[var(--muted-foreground)]">
                          {cp.state.target_lesson_id}
                        </span>
                      ) : null}
                      {nextList.length > 0 ? (
                        <span className="rounded-full bg-amber-500/15 px-1.5 py-0.5 font-mono text-[10px] text-amber-800 dark:text-amber-200">
                          next: {nextList.join(", ")}
                        </span>
                      ) : (
                        <span className="rounded-full bg-emerald-500/15 px-1.5 py-0.5 text-[10px] text-emerald-700 dark:text-emerald-300">
                          terminal
                        </span>
                      )}
                    </div>

                    <div className="flex items-center gap-1">
                      {cp.replayable ? (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => onReplay(cp.checkpoint_id)}
                          aria-label={`Replay checkpoint ${shortId}`}
                          className="inline-flex items-center gap-1 rounded-md border border-[var(--border)] bg-[var(--card)] px-2 py-0.5 text-[10.5px] font-medium text-[var(--foreground)] transition hover:bg-[var(--muted)] disabled:opacity-50"
                        >
                          <Play size={10} />
                          Replay
                        </button>
                      ) : null}
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => openForkForm(cp)}
                        aria-label={`Fork checkpoint ${shortId}`}
                        className="inline-flex items-center gap-1 rounded-md border border-[var(--primary)]/35 bg-[var(--primary)]/10 px-2 py-0.5 text-[10.5px] font-medium text-[var(--primary)] transition hover:bg-[var(--primary)]/20 disabled:opacity-50"
                      >
                        <GitBranch size={10} />
                        Fork
                      </button>
                    </div>
                  </div>

                  {cp.values_preview?.user_message ? (
                    <div className="mt-1 truncate text-[11px] text-[var(--foreground)]/90">
                      “{cp.values_preview.user_message}”
                    </div>
                  ) : null}

                  {trace.length > 0 ? (
                    <div className="mt-1 truncate font-mono text-[10px] text-[var(--muted-foreground)]">
                      trace: {trace.join(" → ")}
                    </div>
                  ) : null}

                  {isForkOpen ? (
                    <div className="mt-2 space-y-1.5 rounded-md border border-[var(--border)] bg-[var(--card)] p-2">
                      <label className="block">
                        <span className="mb-0.5 block text-[10px] font-semibold text-[var(--muted-foreground)]">
                          Câu hỏi mới (user_message)
                        </span>
                        <input
                          type="text"
                          value={draftMessage}
                          onChange={(e) => setDraftMessage(e.target.value)}
                          aria-label={`Fork message for ${shortId}`}
                          className="w-full rounded border border-[var(--border)] bg-transparent px-2 py-1 text-[11px] text-[var(--foreground)]"
                          placeholder="Chỉnh câu hỏi để rẽ nhánh…"
                        />
                      </label>
                      <div className="grid grid-cols-2 gap-1.5">
                        <label className="block">
                          <span className="mb-0.5 block text-[10px] font-semibold text-[var(--muted-foreground)]">
                            Chế độ (tutor_mode)
                          </span>
                          <select
                            value={draftMode}
                            onChange={(e) => setDraftMode(e.target.value)}
                            aria-label={`Fork mode for ${shortId}`}
                            className="w-full rounded border border-[var(--border)] bg-[var(--card)] px-1.5 py-1 text-[11px] text-[var(--foreground)]"
                          >
                            {FORK_MODE_OPTIONS.map((opt) => (
                              <option key={opt.value} value={opt.value}>
                                {opt.label}
                              </option>
                            ))}
                          </select>
                        </label>
                        <label className="block">
                          <span className="mb-0.5 block text-[10px] font-semibold text-[var(--muted-foreground)]">
                            Lesson ID
                          </span>
                          <input
                            type="text"
                            value={draftLesson}
                            onChange={(e) => setDraftLesson(e.target.value)}
                            aria-label={`Fork lesson for ${shortId}`}
                            className="w-full rounded border border-[var(--border)] bg-transparent px-2 py-1 text-[11px] text-[var(--foreground)]"
                            placeholder="cache, queue, rag…"
                          />
                        </label>
                      </div>
                      {validationError ? (
                        <div role="alert" className="text-[10.5px] text-red-600">
                          {validationError}
                        </div>
                      ) : null}
                      <div className="flex justify-end gap-1.5 pt-1">
                        <button
                          type="button"
                          onClick={() => setForkingId(null)}
                          className="rounded px-2 py-1 text-[10.5px] text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
                        >
                          Huỷ
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => handleForkSubmit(cp.checkpoint_id)}
                          className="rounded bg-[var(--primary)] px-2.5 py-1 text-[10.5px] font-semibold text-[var(--primary-foreground)] hover:opacity-90 disabled:opacity-50"
                        >
                          Fork &amp; Chạy nhánh mới
                        </button>
                      </div>
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}

export default TimeTravelPanel;
