"""Layer 3: LangGraph Capability Delegation Node.

Bridges LangGraph StateGraph directly to every existing DeepTutor TurnCapability
(chat, deep_solve, deep_research, deep_question, visualize, math_animator,
mastery_path, immersive_reading, video_lesson, ask_questions, handoff) with
100% behavioral preservation.
"""

from __future__ import annotations

from typing import Any

from langchain_core.runnables import RunnableConfig

from deeptutor.agent.states import DeepTutorState, TerminalOutcome


async def capability_node(state: DeepTutorState, config: RunnableConfig) -> dict[str, Any]:
    """Run the resolved DeepTutor TurnCapability on the turn's StreamBus."""
    configurable = (config or {}).get("configurable", {})
    capability = configurable.get("capability")
    context = configurable.get("unified_context")
    stream_bus = configurable.get("stream_bus")

    if capability is None or context is None or stream_bus is None:
        return {
            "capability_delegated": False,
            "terminal_outcome": TerminalOutcome.FAILED.value,
            "error": "Missing capability, unified_context, or stream_bus in RunnableConfig.",
            "node_trace": ["capability"],
        }

    # Exceptions intentionally propagate so ChatOrchestrator preserves exact
    # error_code / retryable / partial_response / DONE emission semantics.
    await capability.run(context, stream_bus)

    agent_output = str(getattr(getattr(context, "capability_output", None), "agent_output", "") or "")
    return {
        "capability_delegated": True,
        "final_answer": agent_output,
        "terminal_outcome": TerminalOutcome.DELEGATED.value,
        "node_trace": ["capability"],
    }
