"""Layer 3: LangGraph nodes for Multi-Stage Pipelines and Labeled Agentic Loops."""

from __future__ import annotations

import time
from typing import Any

from langchain_core.runnables import RunnableConfig

from deeptutor.agent.states import LabeledLoopGraphState, StagePipelineGraphState


async def stage_dispatch_node(
    state: StagePipelineGraphState,
    config: RunnableConfig,
) -> StagePipelineGraphState:
    """Execute one stage handler and compute the next stage transition."""
    configurable = (config or {}).get("configurable") or {}
    handlers = configurable.get("stage_handlers")
    if handlers is None:
        raise RuntimeError("Missing stage_handlers in LangGraph configurable")

    stage = str(state["current_stage"])
    if stage not in handlers:
        raise KeyError(f"Unknown pipeline stage: {stage}")

    started = time.perf_counter()
    override_next = await handlers[stage]()
    elapsed = round(time.perf_counter() - started, 3)

    timings = dict(state.get("stage_timings") or {})
    timings[stage] = round(float(timings.get(stage, 0.0)) + elapsed, 3)
    completed = [*list(state.get("completed_stages") or []), stage]
    trace = [*list(state.get("node_trace") or []), stage]
    step_count = int(state.get("step_count", 0)) + 1

    stage_order = list(state.get("stage_order") or [])
    if override_next == "__end__":
        next_stage = "__end__"
    elif isinstance(override_next, str) and override_next:
        if override_next not in handlers:
            raise KeyError(f"Unknown target stage returned by '{stage}': {override_next}")
        next_stage = override_next
    else:
        try:
            idx = stage_order.index(stage)
        except ValueError:
            next_stage = "__end__"
        else:
            next_stage = stage_order[idx + 1] if idx + 1 < len(stage_order) else "__end__"

    max_steps = int(state.get("max_steps", 32))
    if next_stage != "__end__" and step_count >= max_steps:
        raise RuntimeError(
            f"Stage pipeline '{state.get('pipeline_name')}' exceeded max_steps={max_steps}"
        )

    return {
        "current_stage": next_stage if next_stage != "__end__" else stage,
        "completed_stages": completed,
        "stage_timings": timings,
        "step_count": step_count,
        "next_stage": next_stage,
        "node_trace": trace,
    }


async def labeled_step_node(
    state: LabeledLoopGraphState,
    config: RunnableConfig,
) -> LabeledLoopGraphState:
    """Execute one iteration of a label-driven agentic loop."""
    configurable = (config or {}).get("configurable") or {}
    runner = configurable.get("labeled_runner")
    if runner is None:
        raise RuntimeError("Missing labeled_runner in LangGraph configurable")

    iteration = int(state.get("iteration", 0))
    max_iter = int(state.get("max_iterations", 1))
    trace = [*list(state.get("node_trace") or []), f"step_{iteration}"]

    step_outcome: dict[str, Any] = await runner.step(iteration)
    iterations_run = int(state.get("iterations_run", 0)) + 1
    if step_outcome.get("done"):
        return {
            "iteration": iteration + 1,
            "iterations_run": iterations_run,
            "final_label": str(step_outcome.get("final_label") or ""),
            "final_text": str(step_outcome.get("final_text") or ""),
            "completed": bool(step_outcome.get("completed", False)),
            "next_step": "end",
            "node_trace": trace,
        }

    next_step = "force_finalize" if (iteration + 1) >= max_iter else "step_iter"
    return {
        "iteration": iteration + 1,
        "iterations_run": iterations_run,
        "next_step": next_step,
        "node_trace": trace,
    }


async def labeled_finalize_node(
    state: LabeledLoopGraphState,
    config: RunnableConfig,
) -> LabeledLoopGraphState:
    """Run host force_finalize when max_iterations is exhausted without a terminal label."""
    configurable = (config or {}).get("configurable") or {}
    runner = configurable.get("labeled_runner")
    if runner is None:
        raise RuntimeError("Missing labeled_runner in LangGraph configurable")

    fin: dict[str, Any] = await runner.finalize()
    return {
        "iterations_run": int(state.get("iterations_run", 0)) + int(fin.get("extra_iterations", 0)),
        "final_text": str(fin.get("final_text") or ""),
        "completed": bool(fin.get("completed", False)),
        "next_step": "end",
        "node_trace": [*list(state.get("node_trace") or []), "force_finalize"],
    }
