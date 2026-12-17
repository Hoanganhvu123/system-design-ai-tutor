"""Layer 2: Persistent User-Scoped Learner Memory (DeepAgents memory.md pattern).

Implements filesystem-backed long-term memory scoped by `(user_id,)`:
- `LEARNER_PROFILE.md`: Human-readable semantic preferences & engineering goals
  injected into the system prompt at turn startup (like `preferences.md` / `AGENTS.md`).
- `mastery_ledger.json`: Structured episodic ledger tracking completed lessons,
  100-point Senior rubric scores by mode/topic, and recurring weak criteria so
  the mentor adapts across threads without leaking data between users.
"""

from __future__ import annotations

from datetime import UTC, datetime
import json
import os
from pathlib import Path
import re
from typing import Any

from .store import bump_memory_revision


def _safe_user_id(user_id: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", (user_id or "default").strip())
    return cleaned[:64] or "default"


def resolve_learner_memory_dir(base_dir: str | Path | None = None) -> Path:
    """Resolve persistent learner memory root directory."""
    if base_dir is not None:
        return Path(base_dir)
    env_override = os.environ.get("DEEPTUTOR_LEARNER_MEMORY_DIR", "").strip()
    if env_override:
        return Path(env_override)
    home = os.environ.get("DEEPTUTOR_HOME", "").strip()
    if home:
        return Path(home) / "user" / "learner_memory"
    return Path("data") / "user" / "learner_memory"


class LearnerMemoryStore:
    """Filesystem-backed user-scoped persistent memory for Senior Dev coaching."""

    def __init__(self, base_dir: str | Path | None = None) -> None:
        self._base_dir = resolve_learner_memory_dir(base_dir)

    def _user_dir(self, user_id: str) -> Path:
        return self._base_dir / _safe_user_id(user_id)

    def _profile_path(self, user_id: str) -> Path:
        return self._user_dir(user_id) / "LEARNER_PROFILE.md"

    def _ledger_path(self, user_id: str) -> Path:
        return self._user_dir(user_id) / "mastery_ledger.json"

    def _read_ledger(self, user_id: str) -> dict[str, Any]:
        path = self._ledger_path(user_id)
        if not path.exists():
            return {
                "user_id": _safe_user_id(user_id),
                "preferences": {},
                "completed_lessons": [],
                "rubric_history": [],
                "weak_spots": {},
                "updated_at": None,
            }
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
        return {
            "user_id": _safe_user_id(user_id),
            "preferences": {},
            "completed_lessons": [],
            "rubric_history": [],
            "weak_spots": {},
            "updated_at": None,
        }

    def _write_ledger(self, user_id: str, ledger: dict[str, Any]) -> None:
        udir = self._user_dir(user_id)
        udir.mkdir(parents=True, exist_ok=True)
        ledger["updated_at"] = datetime.now(UTC).isoformat()
        self._ledger_path(user_id).write_text(
            json.dumps(ledger, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        self._sync_profile_markdown(user_id, ledger)
        bump_memory_revision(user_id)

    def _sync_profile_markdown(self, user_id: str, ledger: dict[str, Any]) -> None:
        prefs = ledger.get("preferences") or {}
        completed = ledger.get("completed_lessons") or []
        weak_spots = ledger.get("weak_spots") or {}
        history = ledger.get("rubric_history") or []

        lines = [f"# Learner Profile ({_safe_user_id(user_id)})", ""]
        if prefs:
            lines.append("## Preferences")
            for k, v in sorted(prefs.items()):
                lines.append(f"- {k}: {v}")
            lines.append("")
        if completed:
            lines.append("## Completed Lessons")
            lines.append("- " + ", ".join(str(x) for x in completed))
            lines.append("")
        if weak_spots:
            lines.append("## Recurring Growth Areas (Focus Next)")
            ranked = sorted(weak_spots.items(), key=lambda item: -int(item[1]))[:5]
            for name, count in ranked:
                lines.append(f"- {name} (flagged {count}x)")
            lines.append("")
        if history:
            recent = history[-5:]
            lines.append("## Recent Rubric Evaluations")
            for entry in recent:
                lines.append(
                    f"- [{entry.get('mode')}] {entry.get('topic')}: "
                    f"{entry.get('score_100')}/100 ({entry.get('band')})"
                )
            lines.append("")

        self._profile_path(user_id).write_text("\n".join(lines).strip() + "\n", encoding="utf-8")

    def get_snapshot(self, user_id: str) -> dict[str, Any]:
        """Return both structured ledger and markdown profile for API/UI inspection."""
        ledger = self._read_ledger(user_id)
        profile_path = self._profile_path(user_id)
        profile_md = profile_path.read_text(encoding="utf-8") if profile_path.exists() else ""
        return {
            "user_id": _safe_user_id(user_id),
            "profile_markdown": profile_md,
            "ledger": ledger,
        }

    def upsert_preference(self, user_id: str, key: str, value: str) -> dict[str, Any]:
        """Persist a semantic preference or goal for this learner."""
        clean_key = (key or "").strip()[:80]
        clean_val = (value or "").strip()[:500]
        if not clean_key:
            raise ValueError("Preference key must not be empty.")
        ledger = self._read_ledger(user_id)
        prefs = dict(ledger.get("preferences") or {})
        prefs[clean_key] = clean_val
        ledger["preferences"] = prefs
        self._write_ledger(user_id, ledger)
        return ledger

    def record_rubric_result(
        self,
        user_id: str,
        *,
        mode: str,
        topic: str,
        score_100: int,
        band: str,
        weak_criteria: list[str] | None = None,
        completed_lessons: list[str] | None = None,
    ) -> dict[str, Any]:
        """Append one rubric grading result and update recurring weak spots."""
        ledger = self._read_ledger(user_id)
        history = list(ledger.get("rubric_history") or [])
        history.append(
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "mode": mode,
                "topic": topic[:120],
                "score_100": int(score_100),
                "band": band,
                "weak_criteria": list(weak_criteria or []),
            }
        )
        # Bound ledger history to latest 50 entries so files stay compact.
        ledger["rubric_history"] = history[-50:]

        weak_spots = dict(ledger.get("weak_spots") or {})
        for crit in weak_criteria or []:
            key = str(crit).strip()
            if key:
                weak_spots[key] = int(weak_spots.get(key, 0)) + 1
        ledger["weak_spots"] = weak_spots

        if completed_lessons:
            merged = list(dict.fromkeys([*(ledger.get("completed_lessons") or []), *completed_lessons]))
            ledger["completed_lessons"] = merged

        self._write_ledger(user_id, ledger)
        return ledger

    def load_prompt_summary(self, user_id: str, *, max_chars: int = 900) -> str:
        """Load compact user-scoped memory summary for prompt injection."""
        if not (user_id or "").strip():
            return ""
        profile_path = self._profile_path(user_id)
        if not profile_path.exists():
            return ""
        text = profile_path.read_text(encoding="utf-8").strip()
        if len(text) > max_chars:
            text = text[: max_chars - 1].rstrip() + "…"
        return text
