"""Layer 0: Fresh turn state factory for LangGraph invocations."""

from __future__ import annotations

from typing import Any

from .tutor_state import (
    TURN_RESET_SENTINEL,
    DeepTutorState,
    TerminalOutcome,
    TurnIntent,
)


def fresh_turn_state(
    *,
    user_message: str,
    session_id: str = "",
    turn_id: str = "",
    user_id: str = "",
    language: str = "vi",
    requested_capability: str = "chat",
    tutor_mode: str = "tutor",
    lesson_id: str = "",
    history: list[dict[str, str]] | None = None,
    completed_lessons: list[str] | None = None,
    max_tool_rounds: int = 3,
    max_repair_rounds: int = 1,
) -> DeepTutorState:
    """Build a clean, checkpoint-safe initial state for one LangGraph turn."""
    return DeepTutorState(
        session_id=session_id,
        turn_id=turn_id,
        user_id=user_id or "",
        user_message=user_message,
        language=language or "vi",
        requested_capability=requested_capability or "chat",
        tutor_mode=tutor_mode or "tutor",
        lesson_id=lesson_id or "",
        history=list(history or []),
        completed_lessons=list(completed_lessons or []),
        intent=TurnIntent.CAPABILITY_DELEGATE.value,
        target_capability=requested_capability or "chat",
        selected_skill="",
        target_lesson_id=lesson_id or "",
        route_reason="",
        lesson_dossier={},
        simulation_snapshot={},
        learner_memory_summary="",
        todos=[],
        subagents=[],
        specialist_tasks=[],
        specialist_findings=[TURN_RESET_SENTINEL],  # type: ignore[list-item]
        context_compaction={},
        pending_tool_calls=[],
        tool_results=[TURN_RESET_SENTINEL],  # type: ignore[list-item]
        tool_round=0,
        max_tool_rounds=max(1, int(max_tool_rounds)),
        model_calls=0,
        ui_actions=[TURN_RESET_SENTINEL],  # type: ignore[list-item]
        pending_interrupt=None,
        draft_answer="",
        final_answer="",
        used_llm=False,
        capability_delegated=False,
        gate_verdict="approved",
        gate_findings=[TURN_RESET_SENTINEL],  # type: ignore[list-item]
        rubric_evaluation={},
        needs_repair=False,
        repair_feedback="",
        repair_round=0,
        max_repair_rounds=max(0, int(max_repair_rounds)),
        node_trace=[TURN_RESET_SENTINEL],
        terminal_outcome=TerminalOutcome.COMPLETED.value,
        error=None,
    )


def summarize_state(state: DeepTutorState) -> dict[str, Any]:
    """Extract a compact diagnostic summary safe for telemetry/API payloads."""
    return {
        "session_id": state.get("session_id", ""),
        "turn_id": state.get("turn_id", ""),
        "user_id": state.get("user_id", ""),
        "intent": state.get("intent", ""),
        "target_capability": state.get("target_capability", ""),
        "selected_skill": state.get("selected_skill", ""),
        "lesson_id": state.get("target_lesson_id") or state.get("lesson_id", ""),
        "gate_verdict": state.get("gate_verdict", "approved"),
        "gate_findings": [x for x in state.get("gate_findings", []) if x != TURN_RESET_SENTINEL],
        "rubric_evaluation": dict(state.get("rubric_evaluation") or {}),
        "todos": list(state.get("todos") or []),
        "subagents": list(state.get("subagents") or []),
        "specialist_findings": [
            x for x in state.get("specialist_findings", []) if x != TURN_RESET_SENTINEL
        ],
        "context_compaction": dict(state.get("context_compaction") or {}),
        "pending_interrupt": state.get("pending_interrupt"),
        "ui_actions": [x for x in state.get("ui_actions", []) if x != TURN_RESET_SENTINEL],
        "node_trace": [x for x in state.get("node_trace", []) if x != TURN_RESET_SENTINEL],
        "used_llm": bool(state.get("used_llm", False)),
        "terminal_outcome": state.get("terminal_outcome", TerminalOutcome.COMPLETED.value),
        "error": state.get("error"),
    }
