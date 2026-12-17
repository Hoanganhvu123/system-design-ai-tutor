"""Layer 1 public exports: Curriculum catalog, simulators, and dossier gate."""

from .catalog import (
    LESSON_MAP,
    LESSONS,
    find_lesson_by_query,
    get_lesson,
    list_lessons,
    list_modules,
)
from .dossier import audit_tutor_response, grade_quiz, hydrate_lesson_dossier, strip_forbidden_emoji
from .rubric import RUBRIC_BANDS, evaluate_tutor_rubric
from .simulators import (
    SIMULATORS,
    run_simulator,
    simulate_cache,
    simulate_napkin,
    simulate_orchestration,
    simulate_queue,
    simulate_rag_budget,
    simulate_rate_limiter,
    simulate_replication,
)

__all__ = [
    "LESSONS",
    "LESSON_MAP",
    "RUBRIC_BANDS",
    "SIMULATORS",
    "audit_tutor_response",
    "evaluate_tutor_rubric",
    "find_lesson_by_query",
    "get_lesson",
    "grade_quiz",
    "hydrate_lesson_dossier",
    "list_lessons",
    "list_modules",
    "run_simulator",
    "simulate_cache",
    "simulate_napkin",
    "simulate_orchestration",
    "simulate_queue",
    "simulate_rag_budget",
    "simulate_rate_limiter",
    "simulate_replication",
    "strip_forbidden_emoji",
]
