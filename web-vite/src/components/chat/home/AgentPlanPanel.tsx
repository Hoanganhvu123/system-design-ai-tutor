"use client";

import React, { useState } from "react";
import { Award, Bot, ChevronDown, ChevronRight, ListTodo } from "lucide-react";

export interface AgentTodoItem {
  id: string;
  content: string;
  status: "pending" | "in_progress" | "completed";
  active_form?: string;
}

export interface AgentSubagentSnapshot {
  id: string;
  name: string;
  role: string;
  status: "pending" | "running" | "complete" | "error";
  tool_calls_count?: number;
  summary?: string;
}

export interface AgentRubricSummary {
  verdict?: string;
  score_100?: number;
  band?: string;
  explanation?: string;
  criteria?: Array<{
    name: string;
    weight: number;
    score: number;
    passed: boolean;
    feedback?: string;
  }>;
}

/**
 * DeepAgents Todo-List + Subagent Discovery Cards + 100-Pt Rubric Panel.
 * Inspired by DeepAgents frontend todo-list and subagent streaming patterns.
 */
export function AgentPlanPanel({
  todos = [],
  subagents = [],
  rubric,
  compact = false,
}: {
  todos?: AgentTodoItem[];
  subagents?: AgentSubagentSnapshot[];
  rubric?: AgentRubricSummary | null;
  compact?: boolean;
}) {
  const [expanded, setExpanded] = useState(!compact);
  const [expandedSubagent, setExpandedSubagent] = useState<string | null>(null);

  if (
    todos.length === 0 &&
    subagents.length === 0 &&
    typeof rubric?.score_100 !== "number"
  ) {
    return null;
  }

  const completed = todos.filter((t) => t.status === "completed").length;
  const pct = todos.length > 0 ? Math.round((completed / todos.length) * 100) : 0;

  return (
    <div className="my-2.5 overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--card)] text-xs">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left transition hover:bg-[var(--muted)]/40"
      >
        <div className="flex min-w-0 items-center gap-2">
          {expanded ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
          <ListTodo size={13} className="shrink-0 text-[var(--primary)]" />
          <span className="truncate font-semibold text-[var(--foreground)]">
            Agent Plan & Specialists
          </span>
          {todos.length > 0 ? (
            <span className="rounded-full bg-[var(--muted)] px-2 py-0.5 font-mono text-[10.5px] text-[var(--muted-foreground)]">
              {completed}/{todos.length} · {pct}%
            </span>
          ) : null}
        </div>

        {rubric && typeof rubric.score_100 === "number" ? (
          <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-[var(--primary)]/12 px-2 py-0.5 text-[10.5px] font-semibold text-[var(--primary)]">
            <Award size={11} />
            {rubric.score_100}/100 · {rubric.band || "Senior"}
          </span>
        ) : null}
      </button>

      {expanded ? (
        <div className="space-y-2.5 border-t border-[var(--border)] px-3 py-2.5">
          {todos.length > 0 ? (
            <div className="space-y-2">
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--muted)]">
                <div
                  className="h-full rounded-full bg-emerald-500 transition-all duration-500"
                  style={{ width: `${pct}%` }}
                />
              </div>
              <ul className="space-y-1">
                {todos.map((todo) => {
                  const isDone = todo.status === "completed";
                  const isRunning = todo.status === "in_progress";
                  return (
                    <li
                      key={todo.id}
                      className={`flex items-start gap-2 rounded-lg border px-2.5 py-1.5 ${
                        isDone
                          ? "border-emerald-500/20 bg-emerald-500/5 text-emerald-800 dark:text-emerald-300"
                          : isRunning
                            ? "border-amber-500/30 bg-amber-500/10 text-amber-900 dark:text-amber-200"
                            : "border-[var(--border)]/60 bg-[var(--muted)]/25 text-[var(--muted-foreground)]"
                      }`}
                    >
                      <span
                        className={`mt-0.5 shrink-0 font-mono text-xs ${
                          isRunning ? "animate-pulse text-amber-500" : isDone ? "text-emerald-600" : ""
                        }`}
                      >
                        {isDone ? "✓" : isRunning ? "◉" : "○"}
                      </span>
                      <span className={isDone ? "line-through opacity-85" : "font-medium"}>
                        {todo.content}
                      </span>
                    </li>
                  );
                })}
              </ul>
            </div>
          ) : null}

          {subagents.length > 0 ? (
            <div className="space-y-1.5">
              <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
                Specialist Subagents ({subagents.filter((s) => s.status === "complete").length}/{subagents.length})
              </div>
              <div className="grid gap-1.5 sm:grid-cols-2">
                {subagents.map((sa) => {
                  const open = expandedSubagent === sa.id;
                  return (
                    <div
                      key={sa.id}
                      className="rounded-lg border border-[var(--border)] bg-[var(--muted)]/25"
                    >
                      <button
                        type="button"
                        onClick={() => setExpandedSubagent(open ? null : sa.id)}
                        className="flex w-full items-center justify-between gap-2 px-2.5 py-1.5 text-left"
                      >
                        <div className="flex min-w-0 items-center gap-1.5">
                          <Bot size={12} className="shrink-0 text-[var(--primary)]" />
                          <div className="min-w-0">
                            <div className="truncate font-semibold text-[var(--foreground)]">
                              {sa.name}
                            </div>
                            <div className="truncate text-[10.5px] text-[var(--muted-foreground)]">
                              {sa.role}
                            </div>
                          </div>
                        </div>
                        <span
                          className={`shrink-0 rounded-full px-1.5 py-0.5 text-[10px] font-medium ${
                            sa.status === "complete"
                              ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                              : sa.status === "error"
                                ? "bg-red-500/15 text-red-700 dark:text-red-300"
                                : "bg-amber-500/15 text-amber-800 dark:text-amber-300"
                          }`}
                        >
                          {sa.status}
                        </span>
                      </button>
                      {open && sa.summary ? (
                        <div className="border-t border-[var(--border)]/70 px-2.5 py-1.5 text-[11px] text-[var(--muted-foreground)]">
                          {sa.summary}
                        </div>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            </div>
          ) : null}

          {rubric?.criteria && rubric.criteria.length > 0 ? (
            <div className="space-y-1 border-t border-[var(--border)]/70 pt-2">
              <div className="text-[10.5px] font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
                100-Point Senior Rubric Breakdown
              </div>
              <div className="grid gap-1 sm:grid-cols-2">
                {rubric.criteria.map((c) => (
                  <div
                    key={c.name}
                    className="flex items-center justify-between rounded-md bg-[var(--muted)]/35 px-2 py-1 text-[11px]"
                  >
                    <span className="truncate text-[var(--foreground)]">
                      {c.passed ? "✓" : "!"} {c.name}
                    </span>
                    <span className="ml-2 shrink-0 font-mono font-semibold text-[var(--foreground)]">
                      {c.score}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

export default AgentPlanPanel;
