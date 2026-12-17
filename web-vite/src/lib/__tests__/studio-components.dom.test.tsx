// @vitest-environment jsdom
import React from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { HitlApprovalCard } from "@/components/chat/home/HitlApprovalCard";
import { AgentPlanPanel } from "@/components/chat/home/AgentPlanPanel";
import { TimeTravelPanel } from "@/components/chat/home/TimeTravelPanel";
import { StudioJsonWidgetRenderer } from "@/components/widgets/StudioWidgetRenderer";
import { AnswerMarkdown } from "@/features/system-design-tutor/components/primitives";

afterEach(() => {
  cleanup();
});

describe("HitlApprovalCard DOM interactions", () => {
  it("preserves edited args after closing editor and across multi-action batches", () => {
    const onSubmit = vi.fn();
    render(
      <HitlApprovalCard
        interrupt={{
          type: "tool_approval",
          action_requests: [
            { name: "open_lesson", args: { id: "cache" } },
            { name: "memory_write", args: { key: "stack", value: "Go" } },
          ],
          review_configs: [
            { action_name: "open_lesson", allowed_decisions: ["approve", "edit", "reject"] },
            { action_name: "memory_write", allowed_decisions: ["approve", "edit", "reject"] },
          ],
        }}
        onSubmitDecisions={onSubmit}
      />,
    );

    // Edit action 0, then click "Xong chỉnh sửa" — edits MUST survive closing editor
    const editButtons = screen.getAllByText("Sửa tham số");
    fireEvent.click(editButtons[0]);
    const editor0 = screen.getByLabelText("Edit arguments for open_lesson");
    fireEvent.change(editor0, { target: { value: '{"id": "queue"}' } });
    fireEvent.click(screen.getByText("Xong chỉnh sửa"));

    // Also edit action 1
    fireEvent.click(screen.getAllByText("Sửa tham số")[1]);
    const editor1 = screen.getByLabelText("Edit arguments for memory_write");
    fireEvent.change(editor1, { target: { value: '{"key": "stack", "value": "Rust"}' } });

    fireEvent.click(screen.getByText("Lưu sửa & Duyệt"));
    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(onSubmit).toHaveBeenCalledWith([
      { type: "edit", edited_action: { name: "open_lesson", args: { id: "queue" } } },
      { type: "edit", edited_action: { name: "memory_write", args: { key: "stack", value: "Rust" } } },
    ]);
  });

  it("rejects non-object JSON edits and respects allowed_decisions", () => {
    const onSubmit = vi.fn();
    render(
      <HitlApprovalCard
        interrupt={{
          type: "tool_approval",
          action_requests: [{ name: "open_lesson", args: { id: "cache" } }],
          review_configs: [{ action_name: "open_lesson", allowed_decisions: ["approve", "edit"] }],
        }}
        onSubmitDecisions={onSubmit}
      />,
    );

    // Reject button must not be shown when 'reject' is disallowed
    expect(screen.queryByText("Từ chối")).toBeNull();

    fireEvent.click(screen.getByText("Sửa tham số"));
    fireEvent.change(screen.getByLabelText("Edit arguments for open_lesson"), {
      target: { value: "[1, 2, 3]" },
    });
    fireEvent.click(screen.getByText("Lưu sửa & Duyệt"));

    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByRole("alert").textContent).toContain("JSON object");
  });
});

describe("AgentPlanPanel & StudioJsonWidgetRenderer & AnswerMarkdown DOM", () => {
  it("renders AgentPlanPanel even when rubric score_100 is 0", () => {
    render(
      <AgentPlanPanel
        rubric={{ score_100: 0, band: "Junior", verdict: "failed" }}
      />,
    );
    expect(screen.getByText("0/100 · Junior")).toBeTruthy();
  });

  it("renders native rubric, matrix, flashcards, and code-diff JSON widgets interactively", () => {
    const { rerender } = render(
      <StudioJsonWidgetRenderer
        raw={JSON.stringify({
          type: "rubric",
          title: "Rate Limiter Rubric",
          criteria: [
            { name: "Architecture", weight: 50, score: 80 },
            { name: "Failure Modes", weight: 50, score: 90 },
          ],
        })}
      />,
    );
    expect(screen.getByText("Rate Limiter Rubric")).toBeTruthy();
    expect(screen.getByText("Band: Senior")).toBeTruthy();

    rerender(
      <StudioJsonWidgetRenderer
        raw={JSON.stringify({
          type: "code-diff",
          title: "Idempotent Payment",
          before: "charge(userId)",
          after: "charge(userId, idempotencyKey)",
          hotspots: [{ label: "Idempotency", note: "Prevents double-charge on retry." }],
        })}
      />,
    );
    expect(screen.getByText("Idempotent Payment")).toBeTruthy();
    expect(screen.getByText("Prevents double-charge on retry.")).toBeTruthy();
  });

  it("renders widget:war-room HTML fence in AnswerMarkdown as sandboxed iframe instead of raw pre", () => {
    const md = [
      "### SEV-1 Triage",
      "```widget:war-room",
      "<div><h1>SEV-1 War-Room</h1><button>Enable Circuit Breaker</button></div>",
      "```",
    ].join("\n");

    const { container } = render(<AnswerMarkdown text={md} />);
    const iframe = container.querySelector("iframe");
    expect(iframe).not.toBeNull();
    expect(iframe?.getAttribute("sandbox")).toBe("allow-scripts");
    expect(iframe?.getAttribute("srcdoc")).toContain("SEV-1 War-Room");
    expect(iframe?.getAttribute("srcdoc")).toContain("--dt-bg:");
    expect(container.querySelector("pre.sd-trace")).toBeNull();
  });

  it("renders TimeTravelPanel checkpoints and dispatches Replay and Fork state edits", () => {
    const onReplay = vi.fn();
    const onFork = vi.fn();
    render(
      <TimeTravelPanel
        threadId="sess-tt-42"
        checkpoints={[
          {
            thread_id: "sess-tt-42",
            checkpoint_id: "ckpt-end-1111",
            parent_checkpoint_id: "ckpt-mid-2222",
            step: 2,
            source: "loop",
            next: [],
            replayable: false,
            state: {
              target_lesson_id: "cache",
              tutor_mode: "tutor",
              node_trace: ["supervisor", "grounding", "tutor", "quality_gate"],
            },
            values_preview: { user_message: "Giải thích caching" },
          },
          {
            thread_id: "sess-tt-42",
            checkpoint_id: "ckpt-mid-2222",
            parent_checkpoint_id: null,
            step: 1,
            source: "loop",
            next: ["tutor_pipeline"],
            replayable: true,
            state: {
              target_lesson_id: "cache",
              tutor_mode: "tutor",
              node_trace: ["supervisor"],
            },
            values_preview: { user_message: "Giải thích caching" },
          },
        ]}
        onReplay={onReplay}
        onFork={onFork}
      />,
    );

    // Only replayable checkpoint renders Replay button
    const replayBtn = screen.getByLabelText("Replay checkpoint ckpt-mid");
    fireEvent.click(replayBtn);
    expect(onReplay).toHaveBeenCalledWith("ckpt-mid-2222");

    // Open Fork form on terminal checkpoint, edit message + mode + lesson, and submit
    fireEvent.click(screen.getByLabelText("Fork checkpoint ckpt-end"));
    fireEvent.change(screen.getByLabelText("Fork message for ckpt-end"), {
      target: { value: "Chuyển sang phân tích War-Room SEV-1" },
    });
    fireEvent.change(screen.getByLabelText("Fork mode for ckpt-end"), {
      target: { value: "war_room" },
    });
    fireEvent.change(screen.getByLabelText("Fork lesson for ckpt-end"), {
      target: { value: "queue" },
    });
    fireEvent.click(screen.getByText("Fork & Chạy nhánh mới"));

    expect(onFork).toHaveBeenCalledTimes(1);
    expect(onFork).toHaveBeenCalledWith("ckpt-end-1111", {
      user_message: "Chuyển sang phân tích War-Room SEV-1",
      tutor_mode: "war_room",
      target_lesson_id: "queue",
    });

    // Re-open Fork form and change ONLY tutor_mode — unchanged preview message must NOT be sent
    fireEvent.click(screen.getByLabelText("Fork checkpoint ckpt-mid"));
    fireEvent.click(screen.getByText("Fork & Chạy nhánh mới"));
    expect(screen.getByRole("alert").textContent).toContain("Chỉnh sửa ít nhất 1 trường");
    fireEvent.change(screen.getByLabelText("Fork mode for ckpt-mid"), {
      target: { value: "rfc_research" },
    });
    fireEvent.click(screen.getByText("Fork & Chạy nhánh mới"));
    expect(onFork).toHaveBeenCalledTimes(2);
    expect(onFork).toHaveBeenLastCalledWith("ckpt-mid-2222", {
      tutor_mode: "rfc_research",
    });
  });
});
