"""Layer 1: Curriculum dossier hydration, quiz grading, and pedagogical gate.

Modeled after our Layer 1 evidence & claim-gate pattern:
deterministic, side-effect-free verification that imports ONLY Layer 0.
"""

from __future__ import annotations

import re
from typing import Any

from deeptutor.agent.curriculum.catalog import LESSONS, find_lesson_by_query, get_lesson
from deeptutor.agent.schemas import GateFinding, LessonSpec, QuizCheckResult

# Matches common Unicode emoji ranges so DeepTutor System Design's strict
# "no emoji in UI or tutor answers" rule is enforced deterministically.
_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001F6FF"
    "\U0001F900-\U0001FAFF"
    "\u2600-\u26FF"
    "\u2700-\u27BF"
    "]+",
    flags=re.UNICODE,
)


def hydrate_lesson_dossier(lesson_id: str, query: str = "") -> dict[str, Any]:
    """Hydrate a grounded curriculum dossier for the active or matched lesson."""
    explicit_lesson: LessonSpec | None = get_lesson(lesson_id)
    query_lesson: LessonSpec | None = find_lesson_by_query(query) if query else None

    if explicit_lesson is not None:
        lesson = explicit_lesson
        matched_by = "explicit"
    elif query_lesson is not None:
        lesson = query_lesson
        matched_by = "query"
    else:
        lesson = LESSONS[0]
        matched_by = "default"

    idx = next((i for i, item in enumerate(LESSONS) if item.id == lesson.id), 0)
    prev_lesson = LESSONS[idx - 1].id if idx > 0 else None
    next_lesson = LESSONS[idx + 1].id if idx + 1 < len(LESSONS) else None

    return {
        "lesson_id": lesson.id,
        "order": lesson.order,
        "module": lesson.module,
        "title": lesson.title,
        "eyebrow": lesson.eyebrow,
        "lead": lesson.lead,
        "demo": lesson.demo,
        "key_takeaways": list(lesson.key_takeaways),
        "quiz": lesson.quiz.model_dump(),
        "chips": list(lesson.chips),
        "skills": list(lesson.skills),
        "prev_lesson_id": prev_lesson,
        "next_lesson_id": next_lesson,
        "matched_by": matched_by,
        "query_matched_lesson_id": query_lesson.id if query_lesson is not None else "",
        "off_catalog": matched_by == "default",
        "catalog_summary": [f"{item.id}: {item.title}" for item in LESSONS],
    }


def grade_quiz(lesson_id: str, selected_index: int) -> QuizCheckResult:
    """Deterministically grade a multiple-choice quiz answer."""
    lesson = get_lesson(lesson_id)
    if lesson is None:
        raise ValueError(f"Unknown lesson_id: {lesson_id}")
    if selected_index < 0 or selected_index >= len(lesson.quiz.options):
        raise ValueError(
            f"selected_index {selected_index} out of range for lesson '{lesson_id}'"
        )
    is_correct = selected_index == lesson.quiz.answer_index
    return QuizCheckResult(
        lesson_id=lesson.id,
        selected_index=selected_index,
        correct_index=lesson.quiz.answer_index,
        is_correct=is_correct,
        explanation=lesson.quiz.explanation,
    )


def strip_forbidden_emoji(text: str) -> tuple[str, bool]:
    """Remove emoji characters per DeepTutor System Design typography rules."""
    cleaned = _EMOJI_RE.sub("", text)
    if cleaned != text:
        cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
        return cleaned.strip(), True
    return text, False


def audit_tutor_response(
    text: str,
    *,
    intent: str = "tutor_qa",
    lesson_title: str = "",
) -> tuple[str, str, list[GateFinding]]:
    """Run deterministic quality checks on a System Design Tutor response.

    Returns ``(sanitized_text, verdict, findings)`` where verdict is one of
    ``'approved' | 'repaired' | 'failed'``.
    """
    findings: list[GateFinding] = []
    candidate = (text or "").strip()

    if not candidate:
        findings.append(
            GateFinding(
                code="empty_response",
                severity="error",
                message="Tutor response is empty.",
                auto_fixed=False,
            )
        )
        return candidate, "failed", findings

    cleaned, had_emoji = strip_forbidden_emoji(candidate)
    if had_emoji:
        findings.append(
            GateFinding(
                code="forbidden_emoji_stripped",
                severity="warning",
                message="Stripped emoji to preserve DeepTutor System Design editorial voice.",
                auto_fixed=True,
            )
        )
        candidate = cleaned

    if intent in {"lecture_plan", "architect_lesson"}:
        lowered = candidate.lower()
        required_groups: tuple[tuple[str, tuple[str, ...]], ...] = (
            ("mục tiêu / objectives", ("mục tiêu", "objective")),
            ("dàn ý / outline", ("dàn ý", "lộ trình", "kế hoạch", "outline", "agenda")),
            ("bài tập / exercises", ("bài tập", "thực hành", "homework", "exercise", "assignment", "practice")),
        )
        missing = [
            label
            for label, aliases in required_groups
            if not any(alias in lowered for alias in aliases)
        ]
        if missing:
            findings.append(
                GateFinding(
                    code="lecture_plan_incomplete",
                    severity="warning",
                    message=f"Lecture plan missing sections: {', '.join(missing)}.",
                    auto_fixed=False,
                )
            )

    if intent == "mock_interview" and "?" not in candidate:
        findings.append(
            GateFinding(
                code="mock_interview_no_question",
                severity="warning",
                message=f"Mock interview response for '{lesson_title}' does not prompt the learner with a question.",
                auto_fixed=False,
            )
        )

    if intent == "war_room":
        lowered = candidate.lower()
        if not any(tok in lowered for tok in ("sev", "incident", "sự cố", "triage", "mitigation", "postmortem", "alert")):
            findings.append(
                GateFinding(
                    code="war_room_missing_triage",
                    severity="warning",
                    message="War-Room response should include incident context, telemetry signals, or triage/mitigation steps.",
                    auto_fixed=False,
                )
            )

    if intent == "code_review":
        lowered = candidate.lower()
        if not any(tok in lowered for tok in ("refactor", "bug", "diff", "edge", "before", "after", "```", "lỗi")):
            findings.append(
                GateFinding(
                    code="code_review_missing_findings",
                    severity="warning",
                    message="Code Review response should call out concrete issues or refactoring suggestions.",
                    auto_fixed=False,
                )
            )

    if intent == "rfc_research":
        lowered = candidate.lower()
        if not any(tok in lowered for tok in ("option", "phương án", "trade-off", "đánh đổi", "rfc", "adr", "rollout", "bối cảnh")):
            findings.append(
                GateFinding(
                    code="rfc_missing_decision_structure",
                    severity="warning",
                    message="RFC/Research response should include context, options trade-offs, or rollout considerations.",
                    auto_fixed=False,
                )
            )

    if any(
        f.severity == "error" or (not f.auto_fixed and f.severity == "warning")
        for f in findings
    ):
        verdict = "failed"
    elif any(f.auto_fixed for f in findings):
        verdict = "repaired"
    else:
        verdict = "approved"
    return candidate, verdict, findings
