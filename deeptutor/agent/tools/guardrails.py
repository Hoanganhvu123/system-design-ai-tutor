"""Layer 2: Fault Tolerance & Tool Guardrails (DeepAgents fault-tolerance.md).

Provides composable, deterministic resilience primitives:
- `CallBudgetGuard`: caps model calls & tool calls per run to stop runaway loops.
- `RetryPolicy` & `run_with_retry`: exponential backoff for transient errors ONLY
  (timeouts, connection errors, rate limits), never retrying deterministic errors.
- `ToolErrorPolicy`: converts LLM-recoverable tool errors (`ValueError`, `KeyError`,
  `TypeError`) into structured `ToolEnvelope` messages with actionable hints so the
  model can self-correct, while allowing fatal exceptions to propagate if desired.
- `is_model_refusal` & `invoke_with_model_fallbacks`: detects provider refusals
  and cascades through ordered fallback callables on outage or refusal.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any, TypeVar

from deeptutor.agent.tools.envelope import error_envelope

T = TypeVar("T")

_REFUSAL_MARKERS: tuple[str, ...] = (
    "i cannot fulfill this request",
    "i'm unable to assist with that",
    "i cannot assist with this request",
    "as an ai, i cannot comply",
    "request refused by safety policy",
)


class CallLimitExceededError(RuntimeError):
    """Raised when a run exceeds its configured model or tool call budget."""


class ModelRefusalError(RuntimeError):
    """Raised when an LLM returns a policy refusal instead of a genuine answer."""


@dataclass(slots=True)
class CallBudgetGuard:
    """Tracks and caps model & tool invocations within a single turn/run."""

    model_run_limit: int = 8
    tool_run_limit: int = 24
    model_calls: int = 0
    tool_calls: int = 0

    def consume_model_call(self) -> int:
        if self.model_calls >= max(1, self.model_run_limit):
            raise CallLimitExceededError(
                f"Model call limit exceeded ({self.model_calls}/{self.model_run_limit})."
            )
        self.model_calls += 1
        return self.model_calls

    def consume_tool_call(self, count: int = 1) -> int:
        step = max(1, int(count))
        if self.tool_calls + step > max(1, self.tool_run_limit):
            raise CallLimitExceededError(
                f"Tool call limit exceeded ({self.tool_calls + step}/{self.tool_run_limit})."
            )
        self.tool_calls += step
        return self.tool_calls


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """Exponential-backoff retry policy scoped to transient failures."""

    max_retries: int = 2
    backoff_factor: float = 2.0
    initial_delay: float = 0.05
    retry_on: tuple[type[BaseException], ...] = (TimeoutError, ConnectionError)


async def run_with_retry(
    operation: Callable[[], Awaitable[T]],
    *,
    policy: RetryPolicy | None = None,
) -> tuple[T, int]:
    """Execute an async operation with bounded exponential backoff on transient errors.

    Returns ``(result, attempts_used)``.
    """
    cfg = policy or RetryPolicy()
    attempt = 0
    delay = max(0.0, float(cfg.initial_delay))
    while True:
        attempt += 1
        try:
            return await operation(), attempt
        except Exception as exc:
            is_retryable = isinstance(exc, cfg.retry_on) or bool(getattr(exc, "is_retryable", False))
            if not is_retryable or attempt > max(0, int(cfg.max_retries)):
                raise
            if delay > 0:
                await asyncio.sleep(delay)
            delay *= max(1.0, float(cfg.backoff_factor))


def is_model_refusal(text: str) -> bool:
    """Detect explicit provider refusal replies so fallback chains can trigger."""
    normalized = (text or "").strip().lower()
    if not normalized or len(normalized) > 320:
        return False
    return any(marker in normalized for marker in _REFUSAL_MARKERS)


async def invoke_with_model_fallbacks(
    callables: Sequence[Callable[[], Awaitable[str | None]]],
    *,
    retry_policy: RetryPolicy | None = None,
    budget_guard: CallBudgetGuard | None = None,
) -> tuple[str | None, dict[str, Any]]:
    """Invoke primary + fallback LLM callables with retry, budget cap, and refusal guard."""
    errors: list[str] = []
    attempts_total = 0

    for idx, fn in enumerate(callables):
        if budget_guard is not None:
            budget_guard.consume_model_call()
        try:
            raw, used = await run_with_retry(fn, policy=retry_policy)
            attempts_total += used
            text = str(raw or "").strip()
            if not text:
                errors.append(f"model[{idx}]: empty response")
                continue
            if is_model_refusal(text):
                errors.append(f"model[{idx}]: refusal detected")
                continue
            return text, {
                "provider_index": idx,
                "used_fallback": idx > 0,
                "attempts": attempts_total,
                "errors": errors,
            }
        except CallLimitExceededError:
            raise
        except Exception as exc:
            attempts_total += 1
            errors.append(f"model[{idx}]: {type(exc).__name__}: {exc}")

    return None, {
        "provider_index": -1,
        "used_fallback": len(callables) > 1,
        "attempts": attempts_total,
        "errors": errors,
    }


class ToolErrorPolicy:
    """Classifies tool exceptions into LLM-recoverable error envelopes vs fatal errors."""

    def __init__(
        self,
        *,
        recoverable_types: tuple[type[BaseException], ...] = (
            ValueError,
            KeyError,
            TypeError,
            TimeoutError,
            ConnectionError,
        ),
        propagate_unexpected: bool = False,
    ) -> None:
        self.recoverable_types = recoverable_types
        self.propagate_unexpected = propagate_unexpected

    def handle(
        self,
        exc: Exception,
        *,
        tool_name: str,
        action: str = "error",
        started_at: float | None = None,
    ) -> dict[str, Any]:
        if isinstance(exc, self.recoverable_types):
            hint = (
                f"Tool `{tool_name}` failed with {type(exc).__name__}: {exc}. "
                "Adjust the arguments or choose an alternative tool and retry."
            )
            return error_envelope(
                hint,
                tool=tool_name,
                action=action,
                started_at=started_at,
                recoverable=True,
                error_type=type(exc).__name__,
            )
        if self.propagate_unexpected:
            raise exc
        return error_envelope(
            f"Unexpected tool failure ({type(exc).__name__}): {exc}",
            tool=tool_name,
            action=action,
            started_at=started_at,
            recoverable=False,
            error_type=type(exc).__name__,
        )
