"""Layer 4: Unidirectional conditional edge routers for DeepTutorGraph."""

from __future__ import annotations

from typing import Literal

from langgraph.types import Send

from deeptutor.agent.states import (
    AgentLoopGraphState,
    DeepTutorState,
    LabeledLoopGraphState,
    StagePipelineGraphState,
    TurnIntent,
)


def route_from_supervisor(state: DeepTutorState) -> Literal["capability", "tutor_pipeline"]:
    """Route legacy/registered capabilities to `capability` or tutor turns to mounted `tutor_pipeline`."""
    if state.get("intent") == TurnIntent.CAPABILITY_DELEGATE.value:
        return "capability"
    return "tutor_pipeline"


def route_after_grounding(state: DeepTutorState) -> Literal["tools", "tutor"] | list[Send]:
    """Route after grounding: mutating tools first, else parallel `Send()` specialists, else tutor."""
    pending = state.get("pending_tool_calls") or []
    tool_round = int(state.get("tool_round", 0))
    max_rounds = int(state.get("max_tool_rounds", 3))
    if pending and tool_round < max_rounds:
        return "tools"

    specialists = [s for s in list(state.get("specialist_tasks") or []) if isinstance(s, dict)]
    if specialists:
        return [
            Send(
                "specialist_worker",
                {
                    "specialist": dict(spec),
                    "user_message": str(state.get("user_message") or ""),
                    "user_id": str(state.get("user_id") or ""),
                    "intent": str(state.get("intent") or "tutor_qa"),
                    "language": str(state.get("language") or "vi"),
                    "lesson_dossier": dict(state.get("lesson_dossier") or {}),
                    "simulation_snapshot": dict(state.get("simulation_snapshot") or {}),
                },
            )
            for spec in specialists
        ]
    return "tutor"


def route_after_tutor(state: DeepTutorState) -> Literal["tools", "quality_gate"]:
    """Run tools if requested and within budget; otherwise enter quality gate."""
    pending = state.get("pending_tool_calls") or []
    tool_round = int(state.get("tool_round", 0))
    max_rounds = int(state.get("max_tool_rounds", 3))
    if pending and tool_round < max_rounds:
        return "tools"
    return "quality_gate"


def route_after_quality_gate(state: DeepTutorState) -> Literal["tutor", "__end__"]:
    """Allow at most one bounded self-repair pass back to tutor before terminating."""
    if state.get("needs_repair"):
        return "tutor"
    return "__end__"


def route_after_loop_budget(
    state: AgentLoopGraphState,
) -> Literal["model_round", "forced_finish", "__end__"]:
    """Route AgentLoop Subgraph from budget gate."""
    nxt = state.get("next_step")
    if nxt == "forced_finish":
        return "forced_finish"
    if nxt == "end":
        return "__end__"
    return "model_round"


def route_after_loop_model(
    state: AgentLoopGraphState,
) -> Literal["tool_dispatch", "recovery", "finish_check", "forced_finish", "__end__"]:
    """Route AgentLoop Subgraph after an LLM inference round."""
    nxt = state.get("next_step")
    if nxt == "tool_dispatch":
        return "tool_dispatch"
    if nxt == "recovery":
        return "recovery"
    if nxt == "finish_check":
        return "finish_check"
    if nxt == "forced_finish":
        return "forced_finish"
    return "__end__"


def route_after_loop_recovery(
    state: AgentLoopGraphState,
) -> Literal["budget_gate", "forced_finish"]:
    """Route AgentLoop Subgraph after truncation/empty recovery."""
    if state.get("next_step") == "forced_finish":
        return "forced_finish"
    return "budget_gate"


def route_after_loop_finish_check(
    state: AgentLoopGraphState,
) -> Literal["budget_gate", "__end__"]:
    """Route AgentLoop Subgraph after finish check."""
    if state.get("next_step") == "budget_gate":
        return "budget_gate"
    return "__end__"


def route_after_loop_tool_dispatch(
    state: AgentLoopGraphState,
) -> Literal["budget_gate", "__end__"]:
    """Route AgentLoop Subgraph after tool dispatch & after_tools fold."""
    if state.get("next_step") == "budget_gate":
        return "budget_gate"
    return "__end__"


def route_after_stage_dispatch(
    state: StagePipelineGraphState,
) -> Literal["stage_dispatch", "__end__"]:
    """Route StagePipeline Subgraph to next stage or terminate."""
    if state.get("next_stage") == "__end__":
        return "__end__"
    return "stage_dispatch"


def route_after_labeled_step(
    state: LabeledLoopGraphState,
) -> Literal["step_iter", "force_finalize", "__end__"]:
    """Route LabeledLoop Subgraph after each labeled step."""
    nxt = state.get("next_step")
    if nxt == "step_iter":
        return "step_iter"
    if nxt == "force_finalize":
        return "force_finalize"
    return "__end__"
