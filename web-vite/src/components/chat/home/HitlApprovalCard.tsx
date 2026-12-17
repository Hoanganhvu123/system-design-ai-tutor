"use client";

import React, { useState } from "react";
import { Check, Edit3, ShieldAlert, X } from "lucide-react";

export interface HitlActionRequest {
  name: string;
  args: Record<string, unknown>;
}

export interface HitlReviewConfig {
  action_name: string;
  allowed_decisions: string[];
}

export interface PendingInterruptPayload {
  type?: string;
  action_requests?: HitlActionRequest[];
  review_configs?: HitlReviewConfig[];
}

export interface HitlDecisionPayload {
  type: "approve" | "edit" | "reject";
  edited_action?: { name: string; args: Record<string, unknown> };
  message?: string;
}

/**
 * LangGraph Human-in-the-Loop Approval Card (`interrupt` -> `Command(resume=...)`).
 * Inspired by LangGraph / DeepAgents Human-in-the-Loop interrupt patterns.
 */
export function HitlApprovalCard({
  interrupt,
  busy = false,
  onSubmitDecisions,
}: {
  interrupt: PendingInterruptPayload;
  busy?: boolean;
  onSubmitDecisions: (decisions: HitlDecisionPayload[]) => void;
}) {
  const actions = interrupt.action_requests ?? [];
  const configMap = new Map(
    (interrupt.review_configs ?? []).map((c) => [c.action_name, c]),
  );

  const serializeActions = (items: HitlActionRequest[]) =>
    Object.fromEntries(items.map((a, i) => [i, JSON.stringify(a.args ?? {}, null, 2)]));

  const [openEditors, setOpenEditors] = useState<Set<number>>(() => new Set());
  const [editedArgs, setEditedArgs] = useState<Record<number, string>>(() =>
    serializeActions(actions),
  );
  const [rejectReason, setRejectReason] = useState("");
  const [parseError, setParseError] = useState<string | null>(null);

  React.useEffect(() => {
    setOpenEditors(new Set());
    setEditedArgs(serializeActions(interrupt.action_requests ?? []));
    setRejectReason("");
    setParseError(null);
  }, [interrupt]);

  if (actions.length === 0) return null;

  const isActionModified = (idx: number, action: HitlActionRequest): boolean => {
    const raw = editedArgs[idx];
    if (raw === undefined) return false;
    return raw.trim() !== JSON.stringify(action.args ?? {}, null, 2).trim();
  };

  const anyModified = actions.some((action, idx) => {
    const review = configMap.get(action.name);
    const canEdit = !review || review.allowed_decisions.includes("edit");
    return canEdit && isActionModified(idx, action);
  });

  const canRejectAny = actions.every((action) => {
    const review = configMap.get(action.name);
    return !review || review.allowed_decisions.includes("reject");
  });

  const handleApproveAll = () => {
    setParseError(null);
    const decisions: HitlDecisionPayload[] = [];
    for (let i = 0; i < actions.length; i++) {
      const action = actions[i];
      const review = configMap.get(action.name);
      const canEdit = !review || review.allowed_decisions.includes("edit");
      if (canEdit && isActionModified(i, action)) {
        try {
          const parsed: unknown = JSON.parse(editedArgs[i] || "{}");
          if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
            setParseError(`Tham số cho tool \`${action.name}\` phải là JSON object ({...}).`);
            return;
          }
          decisions.push({
            type: "edit",
            edited_action: { name: action.name, args: parsed as Record<string, unknown> },
          });
        } catch {
          setParseError(`JSON tham số không hợp lệ cho tool \`${action.name}\`.`);
          return;
        }
      } else {
        decisions.push({ type: "approve" });
      }
    }
    onSubmitDecisions(decisions);
  };

  const handleRejectAll = () => {
    setParseError(null);
    const msg =
      rejectReason.trim() ||
      "Người dùng từ chối thực thi công cụ này. Không thử lại trừ khi được yêu cầu.";
    onSubmitDecisions(actions.map(() => ({ type: "reject", message: msg })));
  };

  const toggleEditor = (idx: number) => {
    setOpenEditors((prev) => {
      const next = new Set(prev);
      if (next.has(idx)) next.delete(idx);
      else next.add(idx);
      return next;
    });
  };

  return (
    <div className="my-3 rounded-xl border border-amber-500/40 bg-amber-500/5 p-3.5 text-xs">
      <div className="mb-2 flex items-center gap-2 font-semibold text-amber-800 dark:text-amber-300">
        <ShieldAlert size={15} />
        <span>Human-in-the-Loop Approval Required (LangGraph Interrupt)</span>
      </div>

      <div className="space-y-2">
        {actions.map((action, idx) => {
          const review = configMap.get(action.name);
          const canEdit = !review || review.allowed_decisions.includes("edit");
          const isEditing = openEditors.has(idx);
          const modified = canEdit && isActionModified(idx, action);
          return (
            <div
              key={`${action.name}-${idx}`}
              className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-2.5"
            >
              <div className="mb-1.5 flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <code className="rounded bg-[var(--muted)] px-1.5 py-0.5 font-mono text-[11.5px] font-semibold text-[var(--foreground)]">
                    {action.name}
                  </code>
                  {modified ? (
                    <span className="rounded-full bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-medium text-amber-700 dark:text-amber-300">
                      Đã sửa
                    </span>
                  ) : null}
                </div>
                {canEdit ? (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => toggleEditor(idx)}
                    className="inline-flex items-center gap-1 text-[11px] text-[var(--primary)] hover:underline"
                  >
                    <Edit3 size={11} />
                    {isEditing ? "Xong chỉnh sửa" : "Sửa tham số"}
                  </button>
                ) : null}
              </div>

              {isEditing ? (
                <textarea
                  rows={4}
                  aria-label={`Edit arguments for ${action.name}`}
                  value={editedArgs[idx] ?? "{}"}
                  onChange={(e) =>
                    setEditedArgs((prev) => ({ ...prev, [idx]: e.target.value }))
                  }
                  className="w-full rounded-md border border-[var(--border)] bg-[var(--background)] p-2 font-mono text-[11px] text-[var(--foreground)]"
                />
              ) : (
                <pre className="overflow-x-auto rounded-md bg-[var(--muted)]/50 p-2 font-mono text-[11px] text-[var(--foreground)]">
                  {modified
                    ? editedArgs[idx]
                    : JSON.stringify(action.args ?? {}, null, 2)}
                </pre>
              )}
            </div>
          );
        })}
      </div>

      {parseError ? (
        <p role="alert" className="mt-2 text-[11px] font-medium text-red-600">{parseError}</p>
      ) : null}

      <div className="mt-2.5 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <input
          type="text"
          value={rejectReason}
          onChange={(e) => setRejectReason(e.target.value)}
          placeholder="Lý do nếu từ chối (tuỳ chọn)…"
          disabled={busy || !canRejectAny}
          className="flex-1 rounded-lg border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5 text-xs text-[var(--foreground)]"
        />
        <div className="flex shrink-0 items-center gap-1.5">
          {canRejectAny ? (
            <button
              type="button"
              disabled={busy}
              onClick={handleRejectAll}
              className="inline-flex items-center gap-1 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-1.5 font-medium text-red-700 transition hover:bg-red-500/20 disabled:opacity-50 dark:text-red-300"
            >
              <X size={13} />
              Từ chối
            </button>
          ) : null}
          <button
            type="button"
            disabled={busy}
            onClick={handleApproveAll}
            className="inline-flex items-center gap-1 rounded-lg bg-[var(--primary)] px-3 py-1.5 font-medium text-[var(--primary-foreground)] transition hover:opacity-90 disabled:opacity-50"
          >
            <Check size={13} />
            {anyModified ? "Lưu sửa & Duyệt" : "Duyệt & Tiếp tục"}
          </button>
        </div>
      </div>
    </div>
  );
}

export default HitlApprovalCard;
