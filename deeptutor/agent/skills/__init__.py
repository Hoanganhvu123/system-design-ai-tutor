"""Layer 2 public exports: Skill routing & Senior Learning Modes catalog."""

from .router import (
    SENIOR_LEARNING_MODES,
    SKILL_PACKS,
    SkillPack,
    is_senior_engineering_query,
    list_senior_learning_modes,
    resolve_skill_pack,
)

__all__ = [
    "SENIOR_LEARNING_MODES",
    "SKILL_PACKS",
    "SkillPack",
    "is_senior_engineering_query",
    "list_senior_learning_modes",
    "resolve_skill_pack",
]
