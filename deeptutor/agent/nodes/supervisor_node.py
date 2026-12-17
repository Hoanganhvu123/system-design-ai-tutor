"""Layer 3: LangGraph Supervisor Node — routes every turn across capabilities & tutor modes."""

from __future__ import annotations

import re
from typing import Any
import unicodedata

from langchain_core.runnables import RunnableConfig

from deeptutor.agent.curriculum import find_lesson_by_query, get_lesson
from deeptutor.agent.events import AgentEventEmitter
from deeptutor.agent.states import DeepTutorState, TurnIntent

_OPEN_LESSON_HINTS = (
    "mo bai",
    "chuyen sang bai",
    "chuyen bai",
    "sang bai",
    "open lesson",
    "hoc bai",
)
_LECTURE_HINTS = (
    "soan bai giang",
    "soan bai hoc",
    "tao bai hoc",
    "viet bai hoc",
    "tao bai giang",
    "bai hoc ve",
    "giao an",
    "bai giang 45",
    "lesson plan",
    "generate lesson",
    "outline",
)
_INTERVIEW_HINTS = ("phong van thu", "mock interview", "interviewer", "hoi phong van")
_QUIZ_HINTS = ("kiem tra nhanh", "trac nghiem", "quiz", "ra bai tap", "cho toi 3 bai tap")
_WAR_ROOM_HINTS = ("war-room", "war room", "sev-1", "sev1", "dien tap su co", "gia lap su co")
_CODE_REVIEW_HINTS = ("review pr", "review code", "code review arena", "so sanh code junior")
_RFC_HINTS = ("viet rfc", "soan rfc", "viet adr", "soan adr", "rfc writer", "decision matrix")
_ANATOMY_HINTS = ("visual anatomy", "anatomy lab", "isometric plate", "giai phau 3d")


def _fold(text: str) -> str:
    folded = (text or "").lower().replace("đ", "d")
    norm = unicodedata.normalize("NFKD", folded)
    return "".join(ch for ch in norm if not unicodedata.combining(ch))


def _resolve_mentioned_lesson(message: str, folded: str, fallback_id: str) -> str:
    matched = find_lesson_by_query(message)
    if matched is not None:
        return matched.id
    explicit_id_match = re.search(r"\bbai\s+(\d{1,2})\b", folded)
    if explicit_id_match:
        num = int(explicit_id_match.group(1))
        from deeptutor.agent.curriculum import LESSONS

        if 1 <= num <= len(LESSONS):
            return LESSONS[num - 1].id
    return fallback_id


def _detect_tutor_intent(message: str, explicit_mode: str, current_lesson_id: str) -> tuple[TurnIntent, str, str]:
    folded = _fold(message)

    if explicit_mode in {"lecture_plan", "architect_lesson"} or any(h in folded for h in _LECTURE_HINTS):
        target = _resolve_mentioned_lesson(message, folded, current_lesson_id)
        return TurnIntent.LECTURE_PLAN, target, "Detected senior architect lesson / lecture-plan request."

    if explicit_mode == "mock_interview" or any(h in folded for h in _INTERVIEW_HINTS):
        target = _resolve_mentioned_lesson(message, folded, current_lesson_id)
        return TurnIntent.MOCK_INTERVIEW, target, "Detected senior mock-interview request."

    if explicit_mode == "war_room" or any(h in folded for h in _WAR_ROOM_HINTS):
        target = _resolve_mentioned_lesson(message, folded, current_lesson_id)
        return TurnIntent.WAR_ROOM, target, "Detected production war-room / postmortem simulation."

    if explicit_mode == "code_review" or any(h in folded for h in _CODE_REVIEW_HINTS):
        target = _resolve_mentioned_lesson(message, folded, current_lesson_id)
        return TurnIntent.CODE_REVIEW, target, "Detected senior code review & refactor request."

    if explicit_mode == "rfc_research" or any(h in folded for h in _RFC_HINTS):
        target = _resolve_mentioned_lesson(message, folded, current_lesson_id)
        return TurnIntent.RFC_RESEARCH, target, "Detected RFC / ADR deep research request."

    if explicit_mode == "visual_anatomy" or any(h in folded for h in _ANATOMY_HINTS):
        target = _resolve_mentioned_lesson(message, folded, current_lesson_id)
        return TurnIntent.VISUAL_ANATOMY, target, "Detected visual anatomy lab request."

    if any(h in folded for h in _OPEN_LESSON_HINTS):
        matched = find_lesson_by_query(message)
        if matched is not None:
            return (
                TurnIntent.OPEN_LESSON,
                matched.id,
                f"Detected explicit lesson navigation to '{matched.id}'.",
            )

    if explicit_mode == "quiz_coach" or any(h in folded for h in _QUIZ_HINTS):
        target = _resolve_mentioned_lesson(message, folded, current_lesson_id)
        return TurnIntent.QUIZ_COACH, target, "Detected quiz / practice request."

    # Check if user explicitly asks about another lesson by number
    explicit_id_match = re.search(r"\bbai\s+(\d{1,2})\b", folded)
    if explicit_id_match:
        num = int(explicit_id_match.group(1))
        from deeptutor.agent.curriculum import LESSONS

        if 1 <= num <= len(LESSONS):
            return (
                TurnIntent.OPEN_LESSON,
                LESSONS[num - 1].id,
                f"Matched lesson number {num} -> '{LESSONS[num - 1].id}'.",
            )

    # Route standard Q&A to a mentioned catalog lesson if one is clearly referenced.
    matched_qa_lesson = find_lesson_by_query(message)
    if matched_qa_lesson is not None:
        return (
            TurnIntent.TUTOR_QA,
            matched_qa_lesson.id,
            f"Standard Q&A grounded to mentioned lesson '{matched_qa_lesson.id}'.",
        )

    return TurnIntent.TUTOR_QA, current_lesson_id, "Standard system-design & AI agent Q&A."


async def supervisor_node(state: DeepTutorState, config: RunnableConfig) -> dict[str, Any]:
    """Classify the turn and decide between DeepTutor capability delegation vs. Tutor workflow."""
    configurable = (config or {}).get("configurable", {})
    emitter: AgentEventEmitter | None = configurable.get("emitter")
    capability = configurable.get("capability")
    requested_cap = str(state.get("requested_capability") or "chat")

    if emitter is not None:
        await emitter.stage("supervisor", "Đang định tuyến lượt hội thoại")

    # Preserve 100% of existing DeepTutor capabilities when invoked via ChatOrchestrator.
    if capability is not None:
        return {
            "intent": TurnIntent.CAPABILITY_DELEGATE.value,
            "target_capability": requested_cap,
            "route_reason": f"Delegating turn to registered capability '{requested_cap}'.",
            "node_trace": ["supervisor"],
        }

    current_lesson = str(state.get("lesson_id") or "")
    if current_lesson and get_lesson(current_lesson) is None:
        current_lesson = ""

    intent, target_lesson_id, reason = _detect_tutor_intent(
        str(state.get("user_message") or ""),
        str(state.get("tutor_mode") or "tutor"),
        current_lesson,
    )

    pending_tools: list[dict[str, Any]] = []
    if intent == TurnIntent.OPEN_LESSON and target_lesson_id:
        pending_tools.append({"name": "open_lesson", "arguments": {"id": target_lesson_id}})

    return {
        "intent": intent.value,
        "target_capability": "system_design_tutor",
        "target_lesson_id": target_lesson_id,
        "route_reason": reason,
        "pending_tool_calls": pending_tools,
        "node_trace": ["supervisor"],
    }
