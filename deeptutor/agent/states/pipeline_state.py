"""Layer 0: Checkpoint-safe LangGraph state schemas for Stage Pipelines & Labeled Loops."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TypedDict


class StagePipelineGraphState(TypedDict, total=False):
    """Serializable state carried across multi-stage LangGraph pipeline runs."""

    pipeline_name: str
    stage_order: list[str]
    current_stage: str
    completed_stages: list[str]
    stage_timings: dict[str, float]
    step_count: int
    max_steps: int
    next_stage: str
    node_trace: list[str]


class LabeledLoopGraphState(TypedDict, total=False):
    """Serializable state carried across label-driven agentic loop iterations."""

    iteration: int
    max_iterations: int
    iterations_run: int
    final_label: str
    final_text: str
    completed: bool
    next_step: str
    node_trace: list[str]


def fresh_stage_pipeline_state(
    pipeline_name: str,
    stage_order: Sequence[str],
    *,
    start_stage: str | None = None,
    max_steps: int = 32,
) -> StagePipelineGraphState:
    """Build turn-isolated initial state for one StagePipelineSubgraph run."""
    ordered = [str(stage) for stage in stage_order if str(stage)]
    if not ordered:
        raise ValueError("stage_order must contain at least one stage")
    initial_stage = str(start_stage) if start_stage else ordered[0]
    if initial_stage not in ordered:
        raise ValueError(f"Unknown start_stage '{initial_stage}' for pipeline '{pipeline_name}'")
    return StagePipelineGraphState(
        pipeline_name=str(pipeline_name),
        stage_order=ordered,
        current_stage=initial_stage,
        completed_stages=[],
        stage_timings={},
        step_count=0,
        max_steps=max(1, int(max_steps)),
        next_stage=initial_stage,
        node_trace=[],
    )


def fresh_labeled_loop_state(max_iterations: int) -> LabeledLoopGraphState:
    """Build turn-isolated initial state for one LabeledLoopSubgraph run."""
    return LabeledLoopGraphState(
        iteration=0,
        max_iterations=max(1, int(max_iterations)),
        iterations_run=0,
        final_label="",
        final_text="",
        completed=False,
        next_step="step_iter",
        node_trace=[],
    )
