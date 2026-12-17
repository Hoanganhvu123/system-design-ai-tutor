"""Layer 4 (bottom of L4): Runtime execution profiles & recursion budgets."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TutorRuntimeProfile:
    name: str
    max_tool_rounds: int = 3
    max_repair_rounds: int = 1
    recursion_limit: int = 16


RUNTIME_PROFILES: dict[str, TutorRuntimeProfile] = {
    "tutor": TutorRuntimeProfile(name="tutor", max_tool_rounds=3, max_repair_rounds=1, recursion_limit=16),
    "lecture_plan": TutorRuntimeProfile(name="lecture_plan", max_tool_rounds=2, max_repair_rounds=1, recursion_limit=16),
    "architect_lesson": TutorRuntimeProfile(name="architect_lesson", max_tool_rounds=2, max_repair_rounds=1, recursion_limit=16),
    "mock_interview": TutorRuntimeProfile(name="mock_interview", max_tool_rounds=2, max_repair_rounds=1, recursion_limit=16),
    "quiz_coach": TutorRuntimeProfile(name="quiz_coach", max_tool_rounds=2, max_repair_rounds=1, recursion_limit=16),
    "war_room": TutorRuntimeProfile(name="war_room", max_tool_rounds=3, max_repair_rounds=1, recursion_limit=18),
    "code_review": TutorRuntimeProfile(name="code_review", max_tool_rounds=2, max_repair_rounds=1, recursion_limit=16),
    "rfc_research": TutorRuntimeProfile(name="rfc_research", max_tool_rounds=3, max_repair_rounds=1, recursion_limit=18),
    "visual_anatomy": TutorRuntimeProfile(name="visual_anatomy", max_tool_rounds=2, max_repair_rounds=1, recursion_limit=16),
    "capability": TutorRuntimeProfile(name="capability", max_tool_rounds=1, max_repair_rounds=0, recursion_limit=10),
}


def resolve_runtime_profile(mode: str | None) -> TutorRuntimeProfile:
    key = (mode or "tutor").strip().lower()
    return RUNTIME_PROFILES.get(key, RUNTIME_PROFILES["tutor"])
