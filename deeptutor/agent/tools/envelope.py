"""Layer 2: Canonical tool envelope contract."""

from __future__ import annotations

import time
from typing import Any

from deeptutor.agent.schemas import ToolEnvelope


def ok_envelope(
    data: Any,
    *,
    tool: str,
    action: str = "execute",
    started_at: float | None = None,
    source: str = "deeptutor_agent",
    **extra_metadata: Any,
) -> dict[str, Any]:
    """Wrap a successful tool result in the canonical ToolEnvelope."""
    duration_ms = round((time.perf_counter() - started_at) * 1000.0, 2) if started_at else 0.0
    return ToolEnvelope(
        ok=True,
        data=data,
        error=None,
        metadata={
            "tool": tool,
            "action": action,
            "duration_ms": duration_ms,
            "source": source,
            **extra_metadata,
        },
    ).model_dump()


def error_envelope(
    error: str,
    *,
    tool: str,
    action: str = "execute",
    started_at: float | None = None,
    source: str = "deeptutor_agent",
    **extra_metadata: Any,
) -> dict[str, Any]:
    """Wrap a structured tool error so the LLM can recover instead of crashing the turn."""
    duration_ms = round((time.perf_counter() - started_at) * 1000.0, 2) if started_at else 0.0
    return ToolEnvelope(
        ok=False,
        data=None,
        error=str(error),
        metadata={
            "tool": tool,
            "action": action,
            "duration_ms": duration_ms,
            "source": source,
            **extra_metadata,
        },
    ).model_dump()
