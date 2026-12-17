"""Layer 3: LangGraph nodes executing the core AgentLoop state machine."""

from __future__ import annotations

from typing import Any

from langchain_core.runnables import RunnableConfig

from deeptutor.agent.states import AgentLoopGraphState, extract_loop_counters
from deeptutor.core.capability_protocol import CapabilityPrerequisiteError
from deeptutor.services.llm import LLMProviderTransportError


def _get_host(config: RunnableConfig | None) -> Any:
    configurable = (config or {}).get("configurable") or {}
    host = configurable.get("loop_host")
    if host is None:
        raise RuntimeError("Missing loop_host in LangGraph configurable")
    return host


def _trace(state: AgentLoopGraphState, node_name: str) -> list[str]:
    return [*list(state.get("node_trace") or []), node_name]


async def loop_budget_node(
    state: AgentLoopGraphState,
    config: RunnableConfig,
) -> AgentLoopGraphState:
    """Enforce exploration vs. settlement budgets and prepare recovery when exhausted."""
    host = _get_host(config)
    counters = extract_loop_counters(state)
    settling = counters["exploration_rounds"] >= int(state["exploration_budget"])
    recovery_used = bool(state.get("recovery_used", False))
    settlement_started = bool(state.get("settlement_started", False))

    if settling:
        if counters["settlement_rounds"] >= int(state["settlement_budget"]):
            if recovery_used:
                await host.invoke("reject_finish", {}, counters)
                return {
                    "settling": settling,
                    "next_step": "end",
                    "node_trace": _trace(state, "budget_gate"),
                }
            recovery = await host.invoke("prepare_recovery", {}, counters)
            if recovery["rejected"]:
                await host.invoke("reject_finish", {}, counters)
                return {
                    "settling": settling,
                    "next_step": "end",
                    "node_trace": _trace(state, "budget_gate"),
                }
            if not recovery["available"]:
                return {
                    "settling": settling,
                    "force_finish_reason": "budget",
                    "force_finish_error": "",
                    "next_step": "forced_finish",
                    "node_trace": _trace(state, "budget_gate"),
                }
            recovery_used = True
        if not settlement_started:
            await host.invoke("begin_settlement", {}, counters)
            settlement_started = True

    return {
        "settling": settling,
        "recovery_used": recovery_used,
        "settlement_started": settlement_started,
        "next_step": "model_round",
        "node_trace": _trace(state, "budget_gate"),
    }


async def loop_model_node(
    state: AgentLoopGraphState,
    config: RunnableConfig,
) -> AgentLoopGraphState:
    """Execute one LLM inference round via AgentLoopHost and classify next branch."""
    host = _get_host(config)
    counters = extract_loop_counters(state)
    settling = bool(state.get("settling", False))

    try:
        result = await host.invoke(
            "call_round",
            {"settling": settling, "first": counters["rounds"] == 0},
            counters,
        )
    except Exception as exc:
        if (
            isinstance(exc, CapabilityPrerequisiteError)
            or counters["rounds"] == 0
            or (isinstance(exc, LLMProviderTransportError) and exc.partial_response)
        ):
            raise
        return {
            "force_finish_reason": "error",
            "force_finish_error": str(exc),
            "next_step": "forced_finish",
            "node_trace": _trace(state, "model_round"),
        }

    counters["rounds"] += 1
    counters["settlement_rounds" if settling else "exploration_rounds"] += 1

    if result.get("recoveryRejected"):
        await host.invoke("reject_finish", {}, dict(counters))
        return {
            **counters,
            "last_call_result": dict(result),
            "next_step": "end",
            "node_trace": _trace(state, "model_round"),
        }

    if not result["hasTools"]:
        if result["truncated"] or result["reasoningBudgetExhausted"] or not result["hasText"]:
            next_step = "recovery"
        else:
            next_step = "finish_check"
    else:
        next_step = "tool_dispatch"

    return {
        **counters,
        "last_call_result": dict(result),
        "next_step": next_step,
        "node_trace": _trace(state, "model_round"),
    }


async def loop_recovery_node(
    state: AgentLoopGraphState,
    config: RunnableConfig,
) -> AgentLoopGraphState:
    """Handle truncated output, reasoning-budget exhaustion, or empty responses."""
    host = _get_host(config)
    counters = extract_loop_counters(state)
    result = dict(state.get("last_call_result") or {})

    if result.get("truncated") or result.get("reasoningBudgetExhausted"):
        if result.get("reasoningBudgetExhausted"):
            if counters["reasoning_budget_recoveries"] >= 1:
                await host.invoke("raise_reasoning_budget", {}, dict(counters))
            counters["reasoning_budget_recoveries"] += 1
        await host.invoke("continue_truncated", {}, dict(counters))
        return {
            "reasoning_budget_recoveries": counters["reasoning_budget_recoveries"],
            "next_step": "budget_gate",
            "node_trace": _trace(state, "recovery"),
        }

    empty_recoveries = int(state.get("empty_recoveries", 0)) + 1
    force = empty_recoveries >= int(state["empty_recovery_budget"])
    await host.invoke("recover_empty", {"force": force}, dict(counters))
    if force:
        return {
            "empty_recoveries": empty_recoveries,
            "force_finish_reason": "budget",
            "force_finish_error": "",
            "next_step": "forced_finish",
            "node_trace": _trace(state, "recovery"),
        }
    return {
        "empty_recoveries": empty_recoveries,
        "next_step": "budget_gate",
        "node_trace": _trace(state, "recovery"),
    }


async def loop_finish_check_node(
    state: AgentLoopGraphState,
    config: RunnableConfig,
) -> AgentLoopGraphState:
    """Validate completion gates, allowing at most one redirect before finishing."""
    host = _get_host(config)
    counters = extract_loop_counters(state)
    decision = await host.invoke("check_finish", {}, dict(counters))
    if decision["redirect"]:
        if state.get("finish_redirect_used"):
            await host.invoke("reject_finish", {}, dict(counters))
            return {
                "next_step": "end",
                "node_trace": _trace(state, "finish_check"),
            }
        await host.invoke("redirect_finish", {}, dict(counters))
        return {
            "finish_redirect_used": True,
            "next_step": "budget_gate",
            "node_trace": _trace(state, "finish_check"),
        }
    await host.invoke("finish", {"override": decision["override"]}, dict(counters))
    return {
        "next_step": "end",
        "node_trace": _trace(state, "finish_check"),
    }


async def loop_tool_dispatch_node(
    state: AgentLoopGraphState,
    config: RunnableConfig,
) -> AgentLoopGraphState:
    """Dispatch tool calls, handle interactive pause/resume, and fold post-tool state."""
    host = _get_host(config)
    counters = extract_loop_counters(state)
    dispatch = await host.invoke("dispatch_tools", {}, dict(counters))
    counters["tool_steps"] += 1

    if dispatch["pause"]:
        if await host.invoke("resolve_pause", {}, dict(counters)):
            return {
                "tool_steps": counters["tool_steps"],
                "next_step": "budget_gate",
                "node_trace": _trace(state, "tool_dispatch"),
            }
        return {
            "tool_steps": counters["tool_steps"],
            "next_step": "end",
            "node_trace": _trace(state, "tool_dispatch"),
        }

    decision = await host.invoke("after_tools", {}, dict(counters))
    if decision["override"]:
        await host.invoke("finish", {"override": True}, dict(counters))
        return {
            "tool_steps": counters["tool_steps"],
            "next_step": "end",
            "node_trace": _trace(state, "tool_dispatch"),
        }
    if decision["terminate"]:
        await host.invoke("terminate", {}, dict(counters))
        return {
            "tool_steps": counters["tool_steps"],
            "next_step": "end",
            "node_trace": _trace(state, "tool_dispatch"),
        }

    return {
        "tool_steps": counters["tool_steps"],
        "next_step": "budget_gate",
        "node_trace": _trace(state, "tool_dispatch"),
    }


async def loop_forced_finish_node(
    state: AgentLoopGraphState,
    config: RunnableConfig,
) -> AgentLoopGraphState:
    """Execute forced settlement when budgets or non-fatal round errors trigger fallback."""
    host = _get_host(config)
    counters = extract_loop_counters(state)
    result = await host.invoke(
        "forced_finish",
        {
            "reason": state.get("force_finish_reason") or "budget",
            "error": state.get("force_finish_error") or "",
        },
        dict(counters),
    )
    counters["rounds"] += int(result["extraRounds"])
    return {
        "rounds": counters["rounds"],
        "next_step": "end",
        "node_trace": _trace(state, "forced_finish"),
    }
