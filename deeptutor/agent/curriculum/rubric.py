"""Layer 1: Deterministic 100-point Senior Engineering Rubric Grader.

Implements the DeepAgents runtime rubric-grading pattern (`rubric.md`):
evaluates candidate responses against weighted Senior Dev criteria, assigns
a 0-100 score and band (Junior / Mid / Senior / Staff), and returns a
structured verdict (`satisfied`, `needs_revision`, `max_iterations_reached`,
or `failed`) with per-criterion actionable feedback.

Strict DAG rule: imports ONLY Python stdlib and Layer 0 (`deeptutor.agent.schemas`).
"""

from __future__ import annotations

import re
from typing import Literal

from deeptutor.agent.schemas import RubricCriterion, RubricEvaluation

RUBRIC_BANDS: tuple[tuple[int, Literal["Junior", "Mid", "Senior", "Staff"]], ...] = (
    (90, "Staff"),
    (75, "Senior"),
    (55, "Mid"),
    (0, "Junior"),
)

_QUANT_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:qps|rps|ms|s|sec|tb|gb|mb|kb|%|x|×|dau|mau|p99|p95|p50|sla|token|k|m)\b",
    re.IGNORECASE,
)
_TRADEOFF_TOKENS = (
    "trade-off",
    "đánh đổi",
    "chi phí",
    "cost",
    "latency",
    "độ trễ",
    "consistency",
    "nhất quán",
    "throughput",
    "băng thông",
    "overhead",
    "complexity",
    "độ phức tạp",
)
_FAILURE_TOKENS = (
    "failure",
    "lỗi",
    "timeout",
    "retry",
    "bottleneck",
    "nút thắt",
    "edge case",
    "deadlock",
    "race",
    "stampede",
    "backpressure",
    "split-brain",
    "fallback",
    "mitigation",
    "postmortem",
    "rollback",
    "circuit breaker",
    "idempotency",
    "blast radius",
)
_OBSERVABILITY_TOKENS = (
    "metric",
    "log",
    "trace",
    "alert",
    "slo",
    "sla",
    "test",
    "verify",
    "kiểm chứng",
    "benchmark",
    "eval",
    "observability",
    "canary",
    "rollback",
    "dashboard",
)


def _score_to_band(score: int) -> Literal["Junior", "Mid", "Senior", "Staff"]:
    for floor, band in RUBRIC_BANDS:
        if score >= floor:
            return band
    return "Junior"


def _has_any(lowered: str, tokens: tuple[str, ...]) -> int:
    return sum(1 for tok in tokens if tok in lowered)


def evaluate_tutor_rubric(
    text: str,
    *,
    intent: str = "tutor_qa",
    lesson_title: str = "",
    iteration: int = 0,
    max_iterations: int = 1,
) -> RubricEvaluation:
    """Grade a tutor/architecture draft on a 100-point Senior Engineering Rubric."""
    candidate = (text or "").strip()
    if not candidate:
        return RubricEvaluation(
            verdict="failed",
            score_100=0,
            band="Junior",
            iteration=iteration,
            explanation="Empty response cannot satisfy the Senior Dev rubric.",
            criteria=[
                RubricCriterion(
                    name="Completeness",
                    weight=100,
                    score=0,
                    passed=False,
                    feedback="Response is empty.",
                )
            ],
        )

    lowered = candidate.lower()
    criteria: list[RubricCriterion] = []

    # Criterion 1: Mode Structure & Architectural Clarity (30%)
    if intent in {"lecture_plan", "architect_lesson"}:
        groups = (
            ("mục tiêu", "objective"),
            ("dàn ý", "outline", "agenda"),
            ("bài tập", "homework", "exercise", "rubric"),
        )
        hits = sum(1 for g in groups if any(tok in lowered for tok in g))
        struct_score = round((hits / len(groups)) * 100)
        struct_pass = hits == len(groups)
        struct_fb = (
            "Covers objectives, agenda, and exercises."
            if struct_pass
            else "Missing one or more required 45-minute lesson sections (Objectives, Agenda, Exercises)."
        )
    elif intent == "mock_interview":
        has_q = "?" in candidate
        has_num = bool(_QUANT_RE.search(candidate))
        struct_score = (65 if has_q else 20) + (35 if has_num else 0)
        struct_pass = has_q
        struct_fb = (
            "Prompts learner with a quantified production interview question."
            if struct_pass
            else "Mock interview turn must pose a direct question ending with '?'."
        )
    elif intent == "war_room":
        war_tokens = ("sev", "incident", "sự cố", "triage", "mitigation", "postmortem", "mttr", "alert")
        hits = _has_any(lowered, war_tokens)
        struct_score = min(100, 40 + hits * 20)
        struct_pass = hits >= 2
        struct_fb = (
            "Includes incident triage and mitigation structure."
            if struct_pass
            else "War-Room mode should state incident severity, telemetry signals, and mitigation/triage steps."
        )
    elif intent == "code_review":
        review_tokens = ("bug", "refactor", "before", "after", "diff", "clean", "complexity", "edge", "```")
        hits = _has_any(lowered, review_tokens)
        struct_score = min(100, 35 + hits * 18)
        struct_pass = hits >= 2
        struct_fb = (
            "Provides structured Senior PR review findings and refactor direction."
            if struct_pass
            else "Code Review mode should call out concrete defects and provide before/after refactor guidance."
        )
    elif intent == "rfc_research":
        rfc_tokens = ("context", "bối cảnh", "requirement", "yêu cầu", "option", "phương án", "rollout", "rfc", "adr")
        hits = _has_any(lowered, rfc_tokens)
        struct_score = min(100, 35 + hits * 18)
        struct_pass = hits >= 2
        struct_fb = (
            "Follows structured RFC/ADR decision layout."
            if struct_pass
            else "RFC mode should structure Context, Requirements, Options Matrix, and Rollout plan."
        )
    elif intent == "visual_anatomy":
        vis_tokens = ("```mermaid", "```widget", "```svg", "isometric", "sơ đồ", "diagram", "flow", "node")
        hits = _has_any(lowered, vis_tokens)
        struct_score = min(100, 40 + hits * 25)
        struct_pass = hits >= 1
        struct_fb = (
            "Contains visual architecture / interactive diagram structure."
            if struct_pass
            else "Visual Anatomy mode should include a visual diagram or interactive plate breakdown."
        )
    else:
        has_headings_or_bullets = ("###" in candidate) or ("\n- " in candidate) or ("**" in candidate)
        struct_score = 90 if has_headings_or_bullets and len(candidate) >= 120 else 72
        struct_pass = True
        struct_fb = "Clear conclusion-first technical explanation."

    criteria.append(
        RubricCriterion(
            name="Architecture & Mode Structure",
            weight=30,
            score=struct_score,
            passed=struct_pass,
            feedback=struct_fb,
        )
    )

    # Criterion 2: Quantitative Rigor & Concrete Trade-offs (25%)
    quant_hits = len(_QUANT_RE.findall(candidate))
    tradeoff_hits = _has_any(lowered, _TRADEOFF_TOKENS)
    rigor_score = min(100, 45 + min(3, quant_hits) * 12 + min(3, tradeoff_hits) * 10)
    rigor_pass = (quant_hits >= 1 or tradeoff_hits >= 1) or intent == "open_lesson"
    criteria.append(
        RubricCriterion(
            name="Trade-offs & Quantitative Rigor",
            weight=25,
            score=rigor_score,
            passed=rigor_pass,
            feedback=(
                "Quantifies assumptions and architectural trade-offs."
                if rigor_pass
                else "Add concrete numbers (QPS, p99 ms, cost) and explicit trade-offs."
            ),
        )
    )

    # Criterion 3: Failure Modes & Edge Cases (25%)
    failure_hits = _has_any(lowered, _FAILURE_TOKENS)
    failure_score = min(100, 50 + min(4, failure_hits) * 13)
    failure_pass = failure_hits >= 1 or intent in {"open_lesson", "quiz_coach"}
    criteria.append(
        RubricCriterion(
            name="Failure Modes & Production Edge Cases",
            weight=25,
            score=failure_score,
            passed=failure_pass,
            feedback=(
                "Addresses realistic bottlenecks and production failure paths."
                if failure_pass
                else "Highlight at least one production failure mode or bottleneck."
            ),
        )
    )

    # Criterion 4: Verification, Testing & Actionable Next Step (20%)
    obs_hits = _has_any(lowered, _OBSERVABILITY_TOKENS)
    has_action = ("?" in candidate) or ("bài tập" in lowered) or ("thử" in lowered) or obs_hits >= 1
    verify_score = min(100, 55 + min(3, obs_hits) * 12 + (15 if has_action else 0))
    verify_pass = has_action or len(candidate) >= 160
    criteria.append(
        RubricCriterion(
            name="Verification & Observability",
            weight=20,
            score=verify_score,
            passed=verify_pass,
            feedback=(
                "Includes verification, observability, or an actionable exercise."
                if verify_pass
                else "Add a concrete verification check, metric, or follow-up challenge."
            ),
        )
    )

    weighted_total = round(sum(c.score * c.weight for c in criteria) / 100)
    band = _score_to_band(weighted_total)
    failed_criteria = [c for c in criteria if not c.passed]

    if not failed_criteria:
        verdict: Literal["satisfied", "needs_revision", "max_iterations_reached", "failed"] = "satisfied"
        explanation = (
            f"Rubric satisfied ({weighted_total}/100, {band}) for {intent}"
            + (f" [{lesson_title}]" if lesson_title else "")
            + "."
        )
    elif iteration >= max_iterations:
        verdict = "max_iterations_reached"
        explanation = (
            f"Reached max rubric iterations ({iteration}/{max_iterations}); "
            f"score {weighted_total}/100 ({band}). Remaining: "
            + "; ".join(c.name for c in failed_criteria)
        )
    else:
        verdict = "needs_revision"
        explanation = (
            f"Rubric needs revision ({weighted_total}/100, {band}): "
            + "; ".join(f"{c.name}: {c.feedback}" for c in failed_criteria)
        )

    return RubricEvaluation(
        verdict=verdict,
        score_100=weighted_total,
        band=band,
        iteration=iteration,
        explanation=explanation,
        criteria=criteria,
    )
