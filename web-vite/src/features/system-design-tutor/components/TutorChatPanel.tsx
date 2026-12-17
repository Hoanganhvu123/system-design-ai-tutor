"use client";

import React from "react";
import AgentPlanPanel, {
  type AgentRubricSummary,
  type AgentSubagentSnapshot,
  type AgentTodoItem,
} from "@/components/chat/home/AgentPlanPanel";
import HitlApprovalCard, {
  type HitlDecisionPayload,
  type PendingInterruptPayload,
} from "@/components/chat/home/HitlApprovalCard";
import TimeTravelPanel, {
  type ForkStateDraft,
  type ThreadCheckpointEntry,
} from "@/components/chat/home/TimeTravelPanel";
import type { SystemDesignLesson, TutorMessage, TutorMode } from "../model/types";
import {
  fetchThreadCheckpoints,
  forkThreadCheckpoint,
  replayThreadCheckpoint,
  resumeTutorThread,
  streamTutorTurn,
} from "../transport/api";
import { AnswerMarkdown, SegmentedControl, ThinkingLine } from "./primitives";

export function TutorChatPanel({
  lesson,
  doneIds,
  open,
  onClose,
  onOpenLesson,
}: {
  lesson: SystemDesignLesson;
  doneIds: ReadonlySet<string>;
  open: boolean;
  onClose: () => void;
  onOpenLesson: (lessonId: string) => void;
}) {
  const [sessionId, setSessionId] = React.useState<string>(() =>
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : `sd-${Date.now()}`,
  );
  const [mode, setMode] = React.useState<TutorMode>("tutor");
  const [input, setInput] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [statusLine, setStatusLine] = React.useState("Đang suy nghĩ…");
  const [liveTodos, setLiveTodos] = React.useState<AgentTodoItem[]>([]);
  const [liveSubagents, setLiveSubagents] = React.useState<AgentSubagentSnapshot[]>([]);
  const [liveRubric, setLiveRubric] = React.useState<AgentRubricSummary | null>(null);
  const [pendingInterrupt, setPendingInterrupt] =
    React.useState<PendingInterruptPayload | null>(null);
  const [timeTravelOpen, setTimeTravelOpen] = React.useState(false);
  const [checkpoints, setCheckpoints] = React.useState<ThreadCheckpointEntry[]>([]);
  const [checkpointsLoading, setCheckpointsLoading] = React.useState(false);
  const [checkpointsError, setCheckpointsError] = React.useState<string | null>(null);
  const [messages, setMessages] = React.useState<TutorMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      content:
        "Chào bạn. Mình là AI Mentor đồng hành giúp bạn nâng tầm lên Senior Dev (chạy trên LangGraph 5-Layer DAG). Hỏi mình bất kỳ kiến thức kỹ thuật, system design, clean code, debugging hay AI agent nào, nhờ **soạn bài giảng 45 phút**, hoặc **phỏng vấn thử** theo chuẩn Senior.",
    },
  ]);

  const scrollRef = React.useRef<HTMLDivElement>(null);
  const textareaRef = React.useRef<HTMLTextAreaElement>(null);
  const abortRef = React.useRef<AbortController | null>(null);
  const timeTravelOpenRef = React.useRef(timeTravelOpen);

  React.useEffect(() => {
    timeTravelOpenRef.current = timeTravelOpen;
  }, [timeTravelOpen]);

  React.useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  React.useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, busy]);

  const refreshCheckpoints = React.useCallback(async (targetThreadId?: string) => {
    const tid = targetThreadId || sessionId;
    setCheckpointsLoading(true);
    setCheckpointsError(null);
    try {
      const data = await fetchThreadCheckpoints(tid, 25);
      setCheckpoints(data?.history ?? []);
    } catch {
      setCheckpointsError("Không tải được lịch sử checkpoint LangGraph.");
    } finally {
      setCheckpointsLoading(false);
    }
  }, [sessionId]);

  React.useEffect(() => {
    if (timeTravelOpen) {
      void refreshCheckpoints(sessionId);
    }
  }, [timeTravelOpen, sessionId, refreshCheckpoints]);

  const sendQuestion = async (rawText: string) => {
    const text = rawText.trim();
    if (!text || busy) return;

    const userMsg: TutorMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      content: text,
    };
    const history = messages
      .filter((m) => m.role === "user" || m.role === "assistant")
      .slice(-14)
      .map((m) => ({ role: m.role, content: m.content }));

    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setBusy(true);
    setStatusLine("Đang suy nghĩ…");
    setLiveTodos([]);
    setLiveSubagents([]);
    setLiveRubric(null);
    setPendingInterrupt(null);

    const assistantId = `a-${Date.now() + 1}`;
    let hasAppendedAssistant = false;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      await streamTutorTurn(
        {
          message: text,
          lesson_id: lesson.id,
          mode,
          session_id: sessionId,
          history,
          completed_lessons: Array.from(doneIds),
        },
        {
          onStatus: (msg) => setStatusLine(msg || "Đang suy nghĩ…"),
          onNodeUpdate: (upd) => {
            const path = upd.ns.length > 0 ? `${upd.ns[0].split(":")[0]} › ${upd.node}` : upd.node;
            setStatusLine(upd.cached ? `LangGraph: ${path} (cached)` : `LangGraph: ${path}`);
          },
          onTodos: (todos) => setLiveTodos(todos),
          onSubagents: (subagents) => setLiveSubagents(subagents),
          onSpecialistBranch: (finding) =>
            setLiveSubagents((prev) => {
              const exists = prev.some((sa) => sa.id === finding.id);
              if (!exists) return [...prev, finding];
              return prev.map((sa) =>
                sa.id === finding.id ? { ...sa, ...finding, status: finding.status || "complete" } : sa,
              );
            }),
          onRubric: (rubric) => setLiveRubric(rubric),
          onInterrupt: (intr) => setPendingInterrupt(intr),
          onUiAction: (action) => {
            if (action.type === "open_lesson" && action.lesson_id) {
              onOpenLesson(action.lesson_id);
            }
          },
          onTextDelta: (delta) => {
            if (!hasAppendedAssistant) {
              hasAppendedAssistant = true;
              setMessages((prev) => [
                ...prev,
                { id: assistantId, role: "assistant", content: delta },
              ]);
            } else {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId ? { ...m, content: m.content + delta } : m,
                ),
              );
            }
          },
          onDone: (meta) => {
            if (meta.session_id) setSessionId(meta.session_id);
            if (meta.pending_interrupt) setPendingInterrupt(meta.pending_interrupt);
            if (timeTravelOpenRef.current) {
              void refreshCheckpoints(meta.session_id || sessionId);
            }
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? {
                      ...m,
                      nodeTrace: meta.node_trace,
                      gateVerdict: meta.gate_verdict,
                      selectedSkill: meta.selected_skill,
                      todos: meta.todos,
                      subagents: meta.subagents,
                      rubric: meta.rubric_evaluation,
                    }
                  : m,
              ),
            );
          },
        },
        controller.signal,
      );
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: "error",
          content: "Không kết nối được tới gia sư LangGraph. Kiểm tra lại backend đang chạy ở `/api/system-design-tutor` nhé.",
        },
      ]);
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
      setBusy(false);
    }
  };

  const handleResumeDecisions = async (decisions: HitlDecisionPayload[]) => {
    if (busy) return;
    setBusy(true);
    setStatusLine("Đang tiếp tục thực thi sau duyệt…");
    try {
      const resumed = await resumeTutorThread(sessionId, decisions, {
        lessonId: lesson.id,
        mode,
      });
      setPendingInterrupt(resumed.pending_interrupt ?? null);
      for (const action of resumed.ui_actions ?? []) {
        if (action.type === "open_lesson" && action.lesson_id) {
          onOpenLesson(action.lesson_id);
        }
      }
      if (resumed.reply) {
        setMessages((prev) => [
          ...prev,
          {
            id: `a-${Date.now()}`,
            role: "assistant",
            content: resumed.reply,
            nodeTrace: resumed.node_trace,
            gateVerdict: resumed.gate_verdict,
            selectedSkill: resumed.selected_skill,
            todos: resumed.todos,
            subagents: resumed.subagents,
            rubric: resumed.rubric_evaluation,
          },
        ]);
      }
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: "error",
          content: "Không thể tiếp tục thread LangGraph sau duyệt HITL.",
        },
      ]);
    } finally {
      setBusy(false);
    }
  };

  const handleReplayCheckpoint = async (checkpointId: string) => {
    if (busy) return;
    setBusy(true);
    setCheckpointsError(null);
    setStatusLine(`Time-Travel Replay từ ${checkpointId.slice(0, 8)}…`);
    try {
      const res = await replayThreadCheckpoint(sessionId, checkpointId, {
        lessonId: lesson.id,
        mode,
      });
      setPendingInterrupt(res.turn?.pending_interrupt ?? null);
      if (res.turn?.reply) {
        for (const action of res.turn.ui_actions ?? []) {
          if (action.type === "open_lesson" && action.lesson_id) {
            onOpenLesson(action.lesson_id);
          }
        }
        setMessages((prev) => [
          ...prev,
          {
            id: `replay-${Date.now()}`,
            role: "assistant",
            content: res.turn!.reply,
            nodeTrace: res.turn!.node_trace,
            gateVerdict: res.turn!.gate_verdict,
            selectedSkill: res.turn!.selected_skill,
            todos: res.turn!.todos,
            subagents: res.turn!.subagents,
            rubric: res.turn!.rubric_evaluation,
          },
        ]);
      }
      await refreshCheckpoints(sessionId);
    } catch {
      setCheckpointsError("Replay checkpoint thất bại. Chọn checkpoint chưa kết thúc (next != rỗng) hoặc dùng Fork.");
    } finally {
      setBusy(false);
    }
  };

  const handleForkCheckpoint = async (checkpointId: string, values: ForkStateDraft) => {
    if (busy) return;
    setBusy(true);
    setCheckpointsError(null);
    setStatusLine(`Time-Travel Fork từ ${checkpointId.slice(0, 8)}…`);
    try {
      const res = await forkThreadCheckpoint(sessionId, checkpointId, values, {
        lessonId: values.target_lesson_id || lesson.id,
        mode: (values.tutor_mode as TutorMode) || mode,
        resume: true,
      });
      setPendingInterrupt(res.turn?.pending_interrupt ?? null);
      if (values.user_message) {
        setMessages((prev) => [
          ...prev,
          {
            id: `fork-u-${Date.now()}`,
            role: "user",
            content: `[Fork ${checkpointId.slice(0, 8)}] ${values.user_message}`,
          },
        ]);
      }
      if (res.turn?.reply) {
        for (const action of res.turn.ui_actions ?? []) {
          if (action.type === "open_lesson" && action.lesson_id) {
            onOpenLesson(action.lesson_id);
          }
        }
        setMessages((prev) => [
          ...prev,
          {
            id: `fork-a-${Date.now()}`,
            role: "assistant",
            content: res.turn!.reply,
            nodeTrace: res.turn!.node_trace,
            gateVerdict: res.turn!.gate_verdict,
            selectedSkill: res.turn!.selected_skill,
            todos: res.turn!.todos,
            subagents: res.turn!.subagents,
            rubric: res.turn!.rubric_evaluation,
          },
        ]);
      }
      await refreshCheckpoints(sessionId);
    } catch {
      setCheckpointsError("Fork checkpoint thất bại. Kiểm tra lại trạng thái thread và thử lại.");
    } finally {
      setBusy(false);
    }
  };

  const suggestedChips = [
    ...lesson.chips,
    "Soạn bài giảng 45 phút cho bài này",
    "Phỏng vấn thử tôi về bài này",
  ];

  return (
    <section
      className={`sd-chat${open ? " sd-chat--open" : ""}`}
      aria-label="Gia sư"
    >
      <div className="sd-chat__hd">
        <span className="sd-avatar" aria-hidden="true">
          <svg
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
          >
            <path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M5.6 18.4l2.1-2.1M16.3 7.7l2.1-2.1" />
          </svg>
        </span>
        <div className="min-w-0 flex-1">
          <b>Gia sư senior</b>
          <small>LangGraph · System design & AI agent</small>
        </div>
        <button
          type="button"
          className={`sd-chip${timeTravelOpen ? " sd-chip--on" : ""}`}
          style={{
            minHeight: 28,
            padding: "0 10px",
            fontSize: 12,
            whiteSpace: "nowrap",
            flexShrink: 0,
          }}
          aria-label="Mở LangGraph Time-Travel"
          aria-expanded={timeTravelOpen}
          onClick={() => setTimeTravelOpen((prev) => !prev)}
        >
          Time-Travel
        </button>
        <button
          type="button"
          className="sd-xclose"
          aria-label="Đóng gia sư"
          onClick={onClose}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="2">
            <path d="M6 6l12 12M18 6L6 18" />
          </svg>
        </button>
      </div>

      <div className="sd-chat__modes">
        <SegmentedControl<TutorMode>
          value={mode}
          onChange={setMode}
          options={[
            { value: "tutor", label: "Mentor" },
            { value: "architect_lesson", label: "Lesson" },
            { value: "mock_interview", label: "Interview" },
            { value: "war_room", label: "War-Room" },
            { value: "code_review", label: "Review" },
            { value: "rfc_research", label: "RFC" },
            { value: "visual_anatomy", label: "Anatomy" },
          ]}
        />
      </div>

      {timeTravelOpen ? (
        <div className="shrink-0 px-3 pt-2">
          <TimeTravelPanel
            threadId={sessionId}
            checkpoints={checkpoints}
            loading={checkpointsLoading}
            busy={busy}
            error={checkpointsError}
            onRefresh={() => void refreshCheckpoints(sessionId)}
            onReplay={(cid) => void handleReplayCheckpoint(cid)}
            onFork={(cid, values) => void handleForkCheckpoint(cid, values)}
            onClose={() => setTimeTravelOpen(false)}
          />
        </div>
      ) : null}

      <div className="sd-msgs" ref={scrollRef} aria-live="polite">
        {messages.map((msg) => {
          if (msg.role === "user") {
            return (
              <div key={msg.id} className="sd-user">
                {msg.content}
              </div>
            );
          }
          if (msg.role === "error") {
            return (
              <div key={msg.id} className="sd-error">
                {msg.content}
              </div>
            );
          }
          return (
            <div key={msg.id}>
              {(msg.todos?.length ||
                msg.subagents?.length ||
                typeof msg.rubric?.score_100 === "number") ? (
                <AgentPlanPanel
                  todos={msg.todos}
                  subagents={msg.subagents}
                  rubric={msg.rubric}
                  compact
                />
              ) : null}
              <AnswerMarkdown text={msg.content} />
            </div>
          );
        })}
        {(busy || Boolean(pendingInterrupt)) &&
        (liveTodos.length > 0 ||
          liveSubagents.length > 0 ||
          typeof liveRubric?.score_100 === "number") ? (
          <AgentPlanPanel
            todos={liveTodos}
            subagents={liveSubagents}
            rubric={liveRubric}
          />
        ) : null}
        {pendingInterrupt ? (
          <HitlApprovalCard
            interrupt={pendingInterrupt}
            busy={busy}
            onSubmitDecisions={(decisions) => void handleResumeDecisions(decisions)}
          />
        ) : null}
        {busy && <ThinkingLine label={statusLine} />}
      </div>

      <div className="sd-ctx">Ngữ cảnh: {lesson.title}</div>

      <div className="sd-chat__chips">
        <div className="sd-chips">
          {suggestedChips.map((chip) => (
            <button
              key={chip}
              type="button"
              className="sd-chip"
              disabled={busy}
              onClick={() => void sendQuestion(chip)}
            >
              {chip}
            </button>
          ))}
        </div>
      </div>

      <form
        className="sd-composer"
        onSubmit={(e) => {
          e.preventDefault();
          void sendQuestion(input);
        }}
      >
        <textarea
          ref={textareaRef}
          rows={1}
          value={input}
          placeholder="Hỏi gia sư… (Enter để gửi)"
          aria-label="Câu hỏi"
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              void sendQuestion(input);
            }
          }}
        />
        <button
          type="submit"
          className="sd-send"
          disabled={busy || !input.trim()}
          aria-label="Gửi"
        >
          <svg
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.2"
          >
            <path d="M12 19V5M5 12l7-7 7 7" />
          </svg>
        </button>
      </form>
    </section>
  );
}
