"""Layer 0: Canonical LangGraph state schema for DeepTutor.

Strict DAG rule: Layer 0 has ZERO internal imports from Layers 1-4.
Only Python stdlib and typing primitives live here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Annotated, Any, Literal, TypedDict

TURN_RESET_SENTINEL = "__TURN_RESET__"


def _append_list(left: list[Any], right: list[Any]) -> list[Any]:
    """Reducer for per-turn append channels that cleanly reset on a new turn."""
    if right and right[0] == TURN_RESET_SENTINEL:
        return list(right[1:])
    if not left:
        return list(right)
    if not right:
        return list(left)
    return [*left, *right]


class TurnIntent(StrEnum):
    """Canonical intent classes routed by the LangGraph supervisor node."""

    TUTOR_QA = "tutor_qa"
    LECTURE_PLAN = "lecture_plan"
    MOCK_INTERVIEW = "mock_interview"
    QUIZ_COACH = "quiz_coach"
    WAR_ROOM = "war_room"
    CODE_REVIEW = "code_review"
    RFC_RESEARCH = "rfc_research"
    VISUAL_ANATOMY = "visual_anatomy"
    OPEN_LESSON = "open_lesson"
    SIMULATE = "simulate"
    CAPABILITY_DELEGATE = "capability_delegate"


class TerminalOutcome(StrEnum):
    """Explicit terminal outcomes so every graph turn ends predictably."""

    COMPLETED = "completed"
    REPAIRED = "repaired"
    DELEGATED = "delegated"
    AWAITING_APPROVAL = "awaiting_approval"
    FALLBACK = "fallback"
    FAILED = "failed"


TutorModeLiteral = Literal[
    "tutor",
    "lecture_plan",
    "architect_lesson",
    "mock_interview",
    "quiz_coach",
    "war_room",
    "code_review",
    "rfc_research",
    "visual_anatomy",
]


@dataclass(frozen=True, slots=True)
class RunContext:
    """Immutable per-turn runtime context passed via RunnableConfig."""

    session_id: str
    turn_id: str = ""
    user_id: str = ""
    language: str = "vi"
    capability_name: str = "chat"
    tutor_mode: TutorModeLiteral = "tutor"
    lesson_id: str = ""
    max_tool_rounds: int = 3
    max_repair_rounds: int = 1
    metadata: dict[str, Any] = field(default_factory=dict)


class DeepTutorState(TypedDict, total=False):
    """Unified LangGraph StateGraph schema for DeepTutor.

    Non-serializable runtime handles (StreamBus, TurnCapability, LLM client)
    are intentionally passed through RunnableConfig['configurable'], keeping
    state checkpoint-safe for MemorySaver / SQLite / Postgres savers.
    """

    # Turn identity & inputs
    session_id: str
    turn_id: str
    user_id: str
    user_message: str
    language: str
    requested_capability: str
    tutor_mode: str
    lesson_id: str
    history: list[dict[str, str]]
    completed_lessons: list[str]

    # Supervisor routing outputs
    intent: str
    target_capability: str
    selected_skill: str
    target_lesson_id: str
    route_reason: str

    # Layer 1 curriculum grounding & persistent learner memory outputs
    lesson_dossier: dict[str, Any]
    simulation_snapshot: dict[str, Any]
    learner_memory_summary: str

    # DeepAgents planning, subagent discovery & context compaction channels
    todos: list[dict[str, Any]]
    subagents: list[dict[str, Any]]
    specialist_tasks: list[dict[str, Any]]
    specialist_findings: Annotated[list[dict[str, Any]], _append_list]
    context_compaction: dict[str, Any]

    # Tool loop & HITL interrupt channels (bounded)
    pending_tool_calls: list[dict[str, Any]]
    tool_results: Annotated[list[dict[str, Any]], _append_list]
    tool_round: int
    max_tool_rounds: int
    model_calls: int
    ui_actions: Annotated[list[dict[str, Any]], _append_list]
    pending_interrupt: dict[str, Any] | None

    # Tutor / capability outputs
    draft_answer: str
    final_answer: str
    used_llm: bool
    capability_delegated: bool

    # Quality gate, 100-pt Senior rubric & bounded self-repair channels
    gate_verdict: str  # approved | repaired | failed
    gate_findings: Annotated[list[dict[str, Any]], _append_list]
    rubric_evaluation: dict[str, Any]
    needs_repair: bool
    repair_feedback: str
    repair_round: int
    max_repair_rounds: int

    # Telemetry & lifecycle
    node_trace: Annotated[list[str], _append_list]
    terminal_outcome: str
    error: str | None


class TutorPipelineInput(TypedDict, total=False):
    """Input schema for the mounted `tutor_pipeline` subgraph.

    Intentionally excludes `_append_list` reducer channels (`node_trace`,
    `tool_results`, `ui_actions`, `gate_findings`, `specialist_findings`) so
    the compiled subgraph emits clean per-turn deltas back to the parent
    `DeepTutorState` without duplicating parent prefix items.
    """

    session_id: str
    turn_id: str
    user_id: str
    user_message: str
    language: str
    requested_capability: str
    tutor_mode: str
    lesson_id: str
    history: list[dict[str, str]]
    completed_lessons: list[str]
    intent: str
    target_capability: str
    selected_skill: str
    target_lesson_id: str
    route_reason: str
    lesson_dossier: dict[str, Any]
    simulation_snapshot: dict[str, Any]
    learner_memory_summary: str
    todos: list[dict[str, Any]]
    subagents: list[dict[str, Any]]
    specialist_tasks: list[dict[str, Any]]
    context_compaction: dict[str, Any]
    pending_tool_calls: list[dict[str, Any]]
    tool_round: int
    max_tool_rounds: int
    model_calls: int
    pending_interrupt: dict[str, Any] | None
    draft_answer: str
    final_answer: str
    used_llm: bool
    capability_delegated: bool
    gate_verdict: str
    rubric_evaluation: dict[str, Any]
    needs_repair: bool
    repair_feedback: str
    repair_round: int
    max_repair_rounds: int
    terminal_outcome: str
    error: str | None


class SpecialistWorkerInput(TypedDict, total=False):
    """Per-branch input payload dispatched via native LangGraph `Send()`."""

    specialist: dict[str, Any]
    user_message: str
    user_id: str
    intent: str
    language: str
    lesson_dossier: dict[str, Any]
    simulation_snapshot: dict[str, Any]
