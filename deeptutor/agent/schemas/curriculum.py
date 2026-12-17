"""Layer 0: Pure Pydantic contracts for the Tech/IT & System Design Tutor."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class QuizSpec(BaseModel):
    """Single quick-check multiple-choice question at the end of a lesson."""

    model_config = ConfigDict(extra="forbid")

    question: str
    options: list[str]
    answer_index: int = Field(ge=0)
    explanation: str


class LessonSpec(BaseModel):
    """Canonical structured lesson matching DeepTutor System Design."""

    model_config = ConfigDict(extra="forbid")

    id: str
    order: int
    module: str
    title: str
    eyebrow: str
    lead: str
    demo: str
    demo_title: str
    body_html: str
    key_takeaways: list[str] = Field(default_factory=list)
    quiz: QuizSpec
    chips: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)


class QuizCheckResult(BaseModel):
    """Deterministic quiz grading result."""

    model_config = ConfigDict(extra="forbid")

    lesson_id: str
    selected_index: int
    correct_index: int
    is_correct: bool
    explanation: str


class GateFinding(BaseModel):
    """Typed pedagogical quality gate finding."""

    model_config = ConfigDict(extra="forbid")

    code: str
    severity: Literal["info", "warning", "error"] = "warning"
    message: str
    auto_fixed: bool = False


class ToolEnvelope(BaseModel):
    """Canonical unified tool execution envelope."""

    model_config = ConfigDict(extra="forbid")

    ok: bool
    data: Any = None
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RubricCriterion(BaseModel):
    """Single weighted criterion in the 100-point Senior Engineering Rubric."""

    model_config = ConfigDict(extra="forbid")

    name: str
    weight: int = Field(ge=0, le=100)
    score: int = Field(ge=0, le=100)
    passed: bool
    feedback: str = ""


class RubricEvaluation(BaseModel):
    """Runtime LLM/deterministic rubric grading verdict (DeepAgents rubric pattern)."""

    model_config = ConfigDict(extra="forbid")

    verdict: Literal[
        "satisfied",
        "needs_revision",
        "max_iterations_reached",
        "failed",
        "grader_error",
    ]
    score_100: int = Field(ge=0, le=100)
    band: Literal["Junior", "Mid", "Senior", "Staff"]
    iteration: int = Field(default=0, ge=0)
    explanation: str = ""
    criteria: list[RubricCriterion] = Field(default_factory=list)


class TodoItem(BaseModel):
    """Real-time agent task plan item synced from state (DeepAgents TodoList pattern)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    content: str
    status: Literal["pending", "in_progress", "completed"] = "pending"
    active_form: str = ""


class SubagentSnapshot(BaseModel):
    """Lightweight discovery snapshot for a specialist subagent."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    role: str
    status: Literal["pending", "running", "complete", "error"] = "running"
    tool_calls_count: int = Field(default=0, ge=0)
    summary: str = ""


class HitlDecision(BaseModel):
    """Human-in-the-loop review decision (DeepAgents HITL pattern)."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["approve", "edit", "reject", "respond"]
    edited_action: dict[str, Any] | None = None
    message: str | None = None


class HitlResumeRequest(BaseModel):
    """HTTP contract to resume a paused LangGraph thread via Command(resume=...)."""

    model_config = ConfigDict(extra="forbid")

    decisions: list[HitlDecision] = Field(min_length=1)
    lesson_id: str = Field(default="napkin", max_length=64)
    mode: Literal[
        "tutor",
        "lecture_plan",
        "architect_lesson",
        "mock_interview",
        "quiz_coach",
        "war_room",
        "code_review",
        "rfc_research",
        "visual_anatomy",
    ] = "tutor"
    language: str = Field(default="vi", max_length=16)


class SeniorModeInfo(BaseModel):
    """Metadata describing one 1-click Senior Dev Learning Mode."""

    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    short_label: str
    description: str
    recommended_widget: str
    starter_prompts: list[str] = Field(default_factory=list)


class TutorTurnRequest(BaseModel):
    """HTTP / SDK request contract for the System Design & AI Agent Tutor."""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=8000)
    lesson_id: str = Field(default="napkin", max_length=64)
    mode: Literal[
        "tutor",
        "lecture_plan",
        "architect_lesson",
        "mock_interview",
        "quiz_coach",
        "war_room",
        "code_review",
        "rfc_research",
        "visual_anatomy",
    ] = "tutor"
    session_id: str = Field(default="", max_length=128)
    user_id: str = Field(default="", max_length=128)
    language: str = Field(default="vi", max_length=16)
    history: list[dict[str, str]] = Field(default_factory=list)
    completed_lessons: list[str] = Field(default_factory=list)
    interrupt_on: dict[str, Any] | None = None


class TutorTurnResponse(BaseModel):
    """HTTP / SDK response contract for one LangGraph tutor turn."""

    model_config = ConfigDict(extra="forbid")

    session_id: str
    lesson_id: str
    reply: str
    intent: str
    selected_skill: str = ""
    ui_actions: list[dict[str, Any]] = Field(default_factory=list)
    gate_verdict: str = "approved"
    gate_findings: list[dict[str, Any]] = Field(default_factory=list)
    rubric_evaluation: dict[str, Any] = Field(default_factory=dict)
    todos: list[dict[str, Any]] = Field(default_factory=list)
    subagents: list[dict[str, Any]] = Field(default_factory=list)
    specialist_findings: list[dict[str, Any]] = Field(default_factory=list)
    context_compaction: dict[str, Any] = Field(default_factory=dict)
    pending_interrupt: dict[str, Any] | None = None
    node_trace: list[str] = Field(default_factory=list)
    used_llm: bool = False
    terminal_outcome: str = "completed"
    checkpoint_id: str | None = None


class TimeTravelReplayRequest(BaseModel):
    """HTTP contract to replay a LangGraph thread from a prior checkpoint_id."""

    model_config = ConfigDict(extra="forbid")

    checkpoint_id: str = Field(min_length=1, max_length=128)
    lesson_id: str = Field(default="napkin", max_length=64)
    mode: Literal[
        "tutor",
        "lecture_plan",
        "architect_lesson",
        "mock_interview",
        "quiz_coach",
        "war_room",
        "code_review",
        "rfc_research",
        "visual_anatomy",
    ] = "tutor"
    language: str = Field(default="vi", max_length=16)


class TimeTravelForkRequest(BaseModel):
    """HTTP contract to fork a prior LangGraph checkpoint with state edits and optionally resume."""

    model_config = ConfigDict(extra="forbid")

    checkpoint_id: str = Field(min_length=1, max_length=128)
    values: dict[str, Any] = Field(default_factory=dict)
    as_node: str | None = Field(default=None, max_length=64)
    resume: bool = True
    lesson_id: str = Field(default="napkin", max_length=64)
    mode: Literal[
        "tutor",
        "lecture_plan",
        "architect_lesson",
        "mock_interview",
        "quiz_coach",
        "war_room",
        "code_review",
        "rfc_research",
        "visual_anatomy",
    ] = "tutor"
    language: str = Field(default="vi", max_length=16)


class TimeTravelResponse(BaseModel):
    """HTTP response returned by LangGraph Time-Travel replay/fork endpoints."""

    model_config = ConfigDict(extra="forbid")

    thread_id: str
    action: Literal["replay", "fork"]
    source_checkpoint_id: str
    fork_checkpoint_id: str | None = None
    new_checkpoint_id: str | None = None
    resumed: bool = True
    turn: TutorTurnResponse | None = None
    history_count: int = 0
