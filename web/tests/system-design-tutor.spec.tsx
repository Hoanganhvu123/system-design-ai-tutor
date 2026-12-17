import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  SYSTEM_DESIGN_LESSONS,
  SystemDesignTutorApp,
} from "@/features/system-design-tutor";
import { AnswerMarkdown, QuizCard } from "@/features/system-design-tutor/components/primitives";
import { LessonSimulation } from "@/features/system-design-tutor/components/Simulations";
import { streamTutorTurn } from "@/features/system-design-tutor/transport/api";

describe("SystemDesignTutor frontend", () => {
  it("renders all 13 interactive simulations without throwing", () => {
    for (const lesson of SYSTEM_DESIGN_LESSONS) {
      const { unmount } = render(<LessonSimulation demo={lesson.demo} />);
      unmount();
    }
  });

  it("renders AnswerMarkdown headings, lists, inline code, and unclosed fenced code blocks", () => {
    const md = [
      "### Kết luận",
      "Dùng **cache-aside** với `TTL=60s`.",
      "- Bước 1",
      "- Bước 2",
      "```python",
      "qps = dau * 20 / 86400",
    ].join("\n");
    const { container } = render(<AnswerMarkdown text={md} />);
    expect(screen.getByText("Kết luận")).toBeInTheDocument();
    expect(container.querySelector("strong")?.textContent).toBe("cache-aside");
    expect(container.querySelector("code")?.textContent).toBe("TTL=60s");
    expect(container.querySelector("pre.sd-trace")?.textContent).toContain("qps = dau * 20 / 86400");
  });

  it("ignores stale async quiz grading results when switching lessons mid-flight", async () => {
    const deferred: {
      resolve?: (v: { is_correct: boolean; correct_index: number; explanation: string }) => void;
    } = {};
    const verifyRemote = vi.fn(
      () =>
        new Promise<{ is_correct: boolean; correct_index: number; explanation: string }>((resolve) => {
          deferred.resolve = resolve;
        }),
    );
    const onSolved = vi.fn();

    const first = SYSTEM_DESIGN_LESSONS[0];
    const second = SYSTEM_DESIGN_LESSONS[1];
    const { rerender } = render(
      <QuizCard
        lessonId={first.id}
        quiz={first.quiz}
        onSolved={onSolved}
        onVerifyRemote={verifyRemote}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: first.quiz.options[1] }));

    rerender(
      <QuizCard
        lessonId={second.id}
        quiz={second.quiz}
        onSolved={onSolved}
        onVerifyRemote={verifyRemote}
      />,
    );

    deferred.resolve?.({ is_correct: true, correct_index: 1, explanation: "Stale explanation" });
    await Promise.resolve();

    expect(onSolved).not.toHaveBeenCalled();
    expect(screen.queryByText(/Stale explanation/)).not.toBeInTheDocument();
  });

  it("parses SSE frames with CRLF and trailing buffer without final double newline", async () => {
    const encoder = new TextEncoder();
    const payload = [
      'event: data-thought-start\r\ndata: {"message":"Đang nạp ngữ cảnh"}\r\n\r\n',
      'event: data-ui-action\r\ndata: {"type":"open_lesson","lesson_id":"cache"}\r\n\r\n',
      'event: data-text-delta\r\ndata: {"delta":"Kết luận ngắn."}\r\n\r\n',
      'event: data-done\r\ndata: {"session_id":"s1","lesson_id":"cache","node_trace":["supervisor"]}',
    ].join("");

    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(encoder.encode(payload));
        controller.close();
      },
    });
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(stream, {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      }),
    );

    const statuses: string[] = [];
    const actions: Array<{ type: string; lesson_id?: string }> = [];
    const deltas: string[] = [];
    let doneMeta: { session_id?: string; lesson_id?: string } | null = null;

    const text = await streamTutorTurn(
      {
        message: "Mở bài caching",
        lesson_id: "napkin",
        mode: "tutor",
        session_id: "s1",
        history: [],
        completed_lessons: [],
      },
      {
        onStatus: (m) => statuses.push(m),
        onUiAction: (a) => actions.push(a),
        onTextDelta: (d) => deltas.push(d),
        onDone: (meta) => {
          doneMeta = meta;
        },
      },
    );

    expect(text).toBe("Kết luận ngắn.");
    expect(statuses).toEqual(["Đang nạp ngữ cảnh"]);
    expect(actions).toEqual([{ type: "open_lesson", lesson_id: "cache" }]);
    expect(deltas).toEqual(["Kết luận ngắn."]);
    expect(doneMeta).toEqual({
      session_id: "s1",
      lesson_id: "cache",
      gate_verdict: undefined,
      selected_skill: undefined,
      node_trace: ["supervisor"],
    });
  });

  it("mounts SystemDesignTutorApp, switches lessons, and never leaks internal node names in chat UI", async () => {
    const encoder = new TextEncoder();
    const ssePayload = [
      'event: data-text-delta\ndata: {"delta":"Kết luận: dùng Redis cache-aside."}\n\n',
      'event: data-done\ndata: {"session_id":"s2","lesson_id":"cache","gate_verdict":"approved","node_trace":["supervisor","grounding","tutor","quality_gate"]}\n\n',
    ].join("");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
      if (url.includes("/api/system-design-tutor/lessons")) {
        return new Response(JSON.stringify({ total: 13, lessons: SYSTEM_DESIGN_LESSONS }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      const stream = new ReadableStream<Uint8Array>({
        start(controller) {
          controller.enqueue(encoder.encode(ssePayload));
          controller.close();
        },
      });
      return new Response(stream, {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      });
    });

    render(<SystemDesignTutorApp />);
    expect(screen.getByRole("heading", { level: 1, name: "Napkin math" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Caching/ }));
    expect(screen.getByRole("heading", { level: 1, name: "Caching" })).toBeInTheDocument();

    const textarea = screen.getByLabelText("Câu hỏi");
    fireEvent.change(textarea, { target: { value: "Giải thích cache-aside" } });
    fireEvent.click(screen.getByRole("button", { name: "Gửi" }));

    await waitFor(() => {
      expect(screen.getByText(/dùng Redis cache-aside/)).toBeInTheDocument();
    });
    // DeepTutor System Design spec: never display internal node names or gate IDs in chat UI.
    expect(screen.queryByText(/quality_gate/)).not.toBeInTheDocument();
    expect(screen.queryByText(/supervisor →/)).not.toBeInTheDocument();
  });
});
