"""Layer 2: Context Engineering & Compaction (DeepAgents context-engineering pattern).

Implements two complementary mechanisms from DeepAgents context-engineering patterns:
1. **Tool-Result Offloading**: Persists oversized tool outputs (above a token threshold)
   to disk or an isolated artifact directory and substitutes a compact reference pointer
   plus a 10-line preview so active working memory stays lean.
2. **History Compaction / Summarization**: When conversation history crosses the
   configured budget threshold (default 85% of `max_context_tokens`), older turns beyond
   `keep_recent` are compacted into a structured `[Compacted Session Summary]` preserving
   engineering constraints, learner assumptions, and artifacts, while optionally writing
   the canonical transcript to disk.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import re
from typing import Any

DEFAULT_OFFLOAD_TOKEN_THRESHOLD = 2_000
DEFAULT_MAX_CONTEXT_TOKENS = 16_000
DEFAULT_COMPACTION_RATIO = 0.85
DEFAULT_KEEP_RECENT_TURNS = 6
DEFAULT_PREVIEW_LINES = 10


def estimate_tokens(text: str) -> int:
    """Fast deterministic token estimator (~4 chars/token with word floor)."""
    if not text:
        return 0
    chars_est = (len(text) + 3) // 4
    words_est = len(text.split())
    return max(1, max(chars_est, words_est))


def estimate_messages_tokens(messages: Sequence[dict[str, Any]]) -> int:
    """Estimate total tokens across a sequence of chat message dicts."""
    total = 0
    for msg in messages:
        content = str(msg.get("content") or "")
        total += estimate_tokens(content) + 4
    return total


def _safe_slug(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", (value or "default").strip())
    return cleaned[:64] or "default"


def offload_large_tool_result(
    tool_name: str,
    payload: Any,
    *,
    session_id: str = "default",
    threshold_tokens: int = DEFAULT_OFFLOAD_TOKEN_THRESHOLD,
    store_dir: str | Path | None = None,
    preview_lines: int = DEFAULT_PREVIEW_LINES,
) -> tuple[Any, dict[str, Any]]:
    """Offload an oversized tool payload to disk and return a compact pointer + preview.

    Returns ``(result_or_pointer, meta)`` where ``meta["offloaded"]`` is ``True``
    if offloading occurred.
    """
    serialized = (
        payload
        if isinstance(payload, str)
        else json.dumps(payload, ensure_ascii=False, indent=2, default=str)
    )
    tokens = estimate_tokens(serialized)
    if tokens <= max(64, int(threshold_tokens)):
        return payload, {"offloaded": False, "tokens": tokens}

    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:12]
    filename = f"{_safe_slug(tool_name)}_{digest}.txt"
    ref_path = f"offloaded/{_safe_slug(session_id)}/{filename}"

    if store_dir is not None:
        target_dir = Path(store_dir) / _safe_slug(session_id)
        target_dir.mkdir(parents=True, exist_ok=True)
        full_path = target_dir / filename
        full_path.write_text(serialized, encoding="utf-8")
        ref_path = str(full_path)

    lines = serialized.splitlines()
    preview = "\n".join(lines[: max(1, int(preview_lines))])
    pointer = {
        "offloaded": True,
        "tool": tool_name,
        "artifact_ref": ref_path,
        "total_lines": len(lines),
        "original_tokens": tokens,
        "preview": preview,
        "note": (
            f"Tool output ({tokens} tokens, {len(lines)} lines) offloaded to {ref_path}. "
            "Showing first preview lines; inspect the artifact reference if full detail is needed."
        ),
    }
    return pointer, {
        "offloaded": True,
        "tokens": tokens,
        "saved_tokens": max(0, tokens - estimate_tokens(preview) - 40),
        "artifact_ref": ref_path,
    }


def _extract_turn_bullet(role: str, content: str, max_chars: int = 160) -> str:
    compact = re.sub(r"\s+", " ", (content or "").strip())
    if len(compact) > max_chars:
        compact = compact[: max_chars - 1].rstrip() + "…"
    prefix = "Learner" if role == "user" else "Mentor"
    return f"- {prefix}: {compact}"


def compact_conversation_history(
    history: Sequence[dict[str, str]],
    *,
    max_context_tokens: int = DEFAULT_MAX_CONTEXT_TOKENS,
    compaction_ratio: float = DEFAULT_COMPACTION_RATIO,
    keep_recent: int = DEFAULT_KEEP_RECENT_TURNS,
    session_id: str = "default",
    store_dir: str | Path | None = None,
) -> tuple[list[dict[str, str]], str, dict[str, Any]]:
    """Compact conversation history when estimated tokens cross ``compaction_ratio``.

    Returns ``(kept_messages, summary_block, telemetry)``.
    """
    valid: list[dict[str, str]] = [
        {"role": str(item.get("role")), "content": str(item.get("content") or "").strip()}
        for item in history
        if item.get("role") in {"user", "assistant"} and str(item.get("content") or "").strip()
    ]
    total_tokens = estimate_messages_tokens(valid)
    budget_limit = max(256, int(max_context_tokens * compaction_ratio))

    if total_tokens <= budget_limit or len(valid) <= keep_recent:
        return (
            valid[-max(keep_recent, 14) :],
            "",
            {
                "compacted": False,
                "original_messages": len(valid),
                "kept_messages": min(len(valid), max(keep_recent, 14)),
                "original_tokens": total_tokens,
                "compacted_tokens": total_tokens,
                "saved_tokens": 0,
                "budget_limit": budget_limit,
                "transcript_ref": None,
            },
        )

    keep_n = max(2, int(keep_recent))
    older = valid[:-keep_n]
    recent = valid[-keep_n:]

    transcript_ref: str | None = None
    if store_dir is not None:
        target_dir = Path(store_dir) / _safe_slug(session_id)
        target_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        digest = hashlib.sha256(
            json.dumps(older, ensure_ascii=False).encode("utf-8")
        ).hexdigest()[:8]
        transcript_path = target_dir / f"transcript_{stamp}_{digest}.md"
        transcript_lines = [
            f"# Archived Conversation Transcript ({session_id})",
            "",
            *[f"## {m['role'].upper()}\n{m['content']}\n" for m in older],
        ]
        transcript_path.write_text("\n".join(transcript_lines), encoding="utf-8")
        transcript_ref = str(transcript_path)

    # Preserve key signals: earliest learner intent + key quantitative constraints + recent older turns
    highlights: list[str] = []
    if older:
        highlights.append(_extract_turn_bullet(older[0]["role"], older[0]["content"], max_chars=180))
    for msg in older[1:]:
        if len(highlights) >= 8:
            break
        highlights.append(_extract_turn_bullet(msg["role"], msg["content"], max_chars=140))

    summary_lines = [
        f"[Compacted Session Summary — {len(older)} earlier messages compressed]",
        *highlights,
    ]
    if transcript_ref:
        summary_lines.append(f"Full archived transcript: `{transcript_ref}`")
    summary_block = "\n".join(summary_lines)

    compacted_tokens = estimate_tokens(summary_block) + estimate_messages_tokens(recent)
    return (
        recent,
        summary_block,
        {
            "compacted": True,
            "original_messages": len(valid),
            "compacted_messages": len(older),
            "kept_messages": len(recent),
            "original_tokens": total_tokens,
            "compacted_tokens": compacted_tokens,
            "saved_tokens": max(0, total_tokens - compacted_tokens),
            "budget_limit": budget_limit,
            "transcript_ref": transcript_ref,
        },
    )
