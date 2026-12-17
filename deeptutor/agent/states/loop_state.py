"""Layer 0: Checkpoint-safe LangGraph state schema for the AgentLoop Subgraph."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypedDict


class AgentLoopGraphState(TypedDict, total=False):
    """Serializable state carried across AgentLoop Subgraph nodes."""

    rounds: int
    exploration_rounds: int
    settlement_rounds: int
    tool_steps: int
    reasoning_budget_recoveries: int
    settlement_started: bool
    empty_recoveries: int
    finish_redirect_used: bool
    recovery_used: bool
    settling: bool
    exploration_budget: int
    settlement_budget: int
    empty_recovery_budget: int
    last_call_result: dict[str, Any]
    force_finish_reason: str
    force_finish_error: str
    next_step: str
    node_trace: list[str]


def fresh_loop_state(config: Mapping[str, int]) -> AgentLoopGraphState:
    """Create clean turn-isolated initial state for one AgentLoop Subgraph run."""
    return AgentLoopGraphState(
        rounds=0,
        exploration_rounds=0,
        settlement_rounds=0,
        tool_steps=0,
        reasoning_budget_recoveries=0,
        settlement_started=False,
        empty_recoveries=0,
        finish_redirect_used=False,
        recovery_used=False,
        settling=False,
        exploration_budget=int(config.get("explorationBudget", 10)),
        settlement_budget=int(config.get("settlementBudget", 4)),
        empty_recovery_budget=int(config.get("emptyRecoveryBudget", 3)),
        last_call_result={},
        force_finish_reason="",
        force_finish_error="",
        next_step="budget_gate",
        node_trace=[],
    )


def extract_loop_counters(state: Mapping[str, Any]) -> dict[str, int]:
    """Return the canonical 5 counters synchronized with AgentLoopHost."""
    return {
        "rounds": int(state.get("rounds", 0)),
        "exploration_rounds": int(state.get("exploration_rounds", 0)),
        "settlement_rounds": int(state.get("settlement_rounds", 0)),
        "tool_steps": int(state.get("tool_steps", 0)),
        "reasoning_budget_recoveries": int(state.get("reasoning_budget_recoveries", 0)),
    }
