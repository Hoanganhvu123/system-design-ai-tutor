"use client";

import React from "react";
import type { SystemDesignLesson, TutorMessage, TutorMode } from "../model/types";
import { streamTutorTurn } from "../transport/api";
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
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? {
                      ...m,
                      nodeTrace: meta.node_trace,
                      gateVerdict: meta.gate_verdict,
                      selectedSkill: meta.selected_skill,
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
        <div>
          <b>Gia sư senior</b>
          <small>LangGraph · System design & AI agent</small>
        </div>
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
            { value: "tutor", label: "Hỏi đáp" },
            { value: "lecture_plan", label: "Soạn bài" },
            { value: "mock_interview", label: "Phỏng vấn" },
          ]}
        />
      </div>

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
              <AnswerMarkdown text={msg.content} />
            </div>
          );
        })}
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
