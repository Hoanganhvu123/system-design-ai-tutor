"""DeepTutor LangGraph 5-Layer DAG Agent Package.

Root entrypoints only (strictly enforced by architectural AST tests):
- `agent_factory.py` (singleton factory + checkpointer lifecycle)
- `graph.py` (StateGraph compiler & topology descriptor)
- `graph_routes.py` (unidirectional conditional edges)
"""

from __future__ import annotations

from deeptutor.agent.agent_factory import (
    ARCHITECTURE_TOPOLOGY,
    DeepTutorAgentFactory,
    get_agent_factory,
    get_agent_loop_graph,
    get_deeptutor_graph,
)
from deeptutor.agent.graph import (
    AgentLoopSubgraph,
    DeepTutorGraph,
    LabeledLoopSubgraph,
    StagePipelineSubgraph,
    TutorPipelineSubgraph,
    build_agent_loop_subgraph,
    build_deeptutor_graph,
    build_labeled_loop_subgraph,
    build_stage_pipeline_subgraph,
    build_tutor_pipeline_subgraph,
)

__all__ = [
    "ARCHITECTURE_TOPOLOGY",
    "AgentLoopSubgraph",
    "DeepTutorAgentFactory",
    "DeepTutorGraph",
    "LabeledLoopSubgraph",
    "StagePipelineSubgraph",
    "TutorPipelineSubgraph",
    "build_agent_loop_subgraph",
    "build_deeptutor_graph",
    "build_labeled_loop_subgraph",
    "build_stage_pipeline_subgraph",
    "build_tutor_pipeline_subgraph",
    "get_agent_factory",
    "get_agent_loop_graph",
    "get_deeptutor_graph",
]
