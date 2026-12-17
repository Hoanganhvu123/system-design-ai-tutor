"""Layer 4: Canonical DeepTutor LangGraph StateGraph topology.

Parent Topology (mounted compiled subgraphs, cycle-guarded, checkpoint/store/cache-backed):

    START -> supervisor
      ├── (capability_delegate) -> capability -> END
      └── (tutor workflow)      -> tutor_pipeline [mounted CompiledStateGraph] -> END

Mounted `tutor_pipeline` Subgraph (`TutorPipelineSubgraph`, native `Send()` + `RetryPolicy` + `CachePolicy`):

    START -> grounding [RetryPolicy, CachePolicy]
               ├── (pending tools)     -> tools [HITL interrupt] -> tutor
               ├── (specialist_tasks)  -> Send("specialist_worker", ...) [parallel Map-Reduce, RetryPolicy, CachePolicy] -> tutor
               └── (direct)            -> tutor [RetryPolicy]
                                            ├── (pending tools) -> tools -> tutor
                                            └── (draft ready)   -> quality_gate
                                                                     ├── (needs_repair, <=1) -> tutor
                                                                     └── (approved/repaired) -> END

Core AgentLoop Subgraph (compiled inside `AgentLoopSubgraph`):

    START -> budget_gate
               ├── (model_round)   -> model_round
               │                        ├── (tool_dispatch) -> tool_dispatch -> (budget_gate | END)
               │                        ├── (recovery)      -> recovery      -> (budget_gate | forced_finish)
               │                        ├── (finish_check)  -> finish_check  -> (budget_gate | END)
               │                        ├── (forced_finish) -> forced_finish -> END
               │                        └── (rejected)      -> END
               ├── (forced_finish) -> forced_finish -> END
               └── (rejected)      -> END
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import Any

import httpx
from langgraph.errors import NodeTimeoutError
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import CachePolicy, RetryPolicy

from deeptutor.agent.graph_routes import (
    route_after_grounding,
    route_after_labeled_step,
    route_after_loop_budget,
    route_after_loop_finish_check,
    route_after_loop_model,
    route_after_loop_recovery,
    route_after_loop_tool_dispatch,
    route_after_quality_gate,
    route_after_stage_dispatch,
    route_after_tutor,
    route_from_supervisor,
)
from deeptutor.agent.memory import (
    create_default_cache,
    create_default_checkpointer,
    create_default_store,
    describe_cache,
    describe_checkpointer,
    describe_store,
    get_memory_revision,
)
from deeptutor.agent.nodes import (
    capability_node,
    grounding_node,
    labeled_finalize_node,
    labeled_step_node,
    loop_budget_node,
    loop_finish_check_node,
    loop_forced_finish_node,
    loop_model_node,
    loop_recovery_node,
    loop_tool_dispatch_node,
    quality_gate_node,
    specialist_worker_node,
    stage_dispatch_node,
    supervisor_node,
    tool_node,
    tutor_node,
)
from deeptutor.agent.runtime import resolve_runtime_profile
from deeptutor.agent.states import (
    AgentLoopGraphState,
    DeepTutorState,
    LabeledLoopGraphState,
    StagePipelineGraphState,
    TutorPipelineInput,
)


def _is_transient_node_error(exc: BaseException) -> bool:
    """Retry only transient transport/timeout/SQLite-lock errors; never retry deterministic bugs."""
    if isinstance(
        exc,
        (
            TimeoutError,
            ConnectionError,
            NodeTimeoutError,
            sqlite3.OperationalError,
            httpx.TimeoutException,
            httpx.ConnectError,
        ),
    ):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        status = getattr(getattr(exc, "response", None), "status_code", 0)
        return int(status) >= 500 or int(status) == 429
    return bool(getattr(exc, "is_retryable", False))


def _stable_cache_digest(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _grounding_cache_key(state: Any) -> str:
    """Defensive cache key for `grounding` (handles empty dict during `get_graph()`)."""
    data = state if isinstance(state, dict) else {}
    user_id = str(data.get("user_id") or "").strip()
    return _stable_cache_digest(
        {
            "node": "grounding",
            "intent": str(data.get("intent") or ""),
            "target_lesson_id": str(data.get("target_lesson_id") or ""),
            "lesson_id": str(data.get("lesson_id") or ""),
            "user_message": str(data.get("user_message") or ""),
            "user_id": user_id,
            "memory_rev": get_memory_revision(user_id),
        }
    )


def _specialist_cache_key(state: Any) -> str:
    """Defensive cache key for `specialist_worker` `Send()` branches."""
    data = state if isinstance(state, dict) else {}
    spec = data.get("specialist") if isinstance(data.get("specialist"), dict) else {}
    dossier = data.get("lesson_dossier") if isinstance(data.get("lesson_dossier"), dict) else {}
    sim_snapshot = (
        data.get("simulation_snapshot")
        if isinstance(data.get("simulation_snapshot"), dict)
        else {}
    )
    user_id = str(data.get("user_id") or "").strip()
    return _stable_cache_digest(
        {
            "node": "specialist_worker",
            "spec_id": str(spec.get("id") or ""),
            "focus": str(spec.get("focus") or ""),
            "sim_type": str(spec.get("sim_type") or ""),
            "intent": str(data.get("intent") or ""),
            "language": str(data.get("language") or "vi"),
            "user_message": str(data.get("user_message") or ""),
            "lesson_id": str(dossier.get("lesson_id") or ""),
            "lesson_title": str(dossier.get("title") or ""),
            "off_catalog": bool(dossier.get("off_catalog", False)),
            "simulation_snapshot": sim_snapshot,
            "user_id": user_id,
            "memory_rev": get_memory_revision(user_id),
        }
    )


DEFAULT_NODE_RETRY_POLICY = RetryPolicy(
    max_attempts=3,
    initial_interval=0.05,
    backoff_factor=2.0,
    max_interval=2.0,
    jitter=True,
    retry_on=_is_transient_node_error,
)

GROUNDING_CACHE_POLICY = CachePolicy(ttl=120, key_func=_grounding_cache_key)
SPECIALIST_CACHE_POLICY = CachePolicy(ttl=120, key_func=_specialist_cache_key)


TUTOR_PIPELINE_TOPOLOGY: dict[str, Any] = {
    "engine": "langgraph.StateGraph",
    "mounted_as": "tutor_pipeline",
    "nodes": ["grounding", "specialist_worker", "tools", "tutor", "quality_gate"],
    "policies": {
        "grounding": {"retry": True, "cache_ttl_s": 120},
        "specialist_worker": {"retry": True, "cache_ttl_s": 120, "fanout": "langgraph.types.Send"},
        "tutor": {"retry": True, "cache_ttl_s": None},
    },
    "edges": [
        {"from": "START", "to": "grounding"},
        {"from": "grounding", "to": "tools", "condition": "pending_tools"},
        {"from": "grounding", "to": "specialist_worker", "condition": "Send() map-reduce"},
        {"from": "grounding", "to": "tutor", "condition": "direct"},
        {"from": "specialist_worker", "to": "tutor", "condition": "fan_in"},
        {"from": "tools", "to": "tutor"},
        {"from": "tutor", "to": "tools", "condition": "pending_tools"},
        {"from": "tutor", "to": "quality_gate", "condition": "draft_ready"},
        {"from": "quality_gate", "to": "tutor", "condition": "needs_repair (max 1)"},
        {"from": "quality_gate", "to": "END", "condition": "approved | repaired"},
    ],
}

AGENT_LOOP_TOPOLOGY: dict[str, Any] = {
    "engine": "langgraph.StateGraph",
    "nodes": [
        "budget_gate",
        "model_round",
        "recovery",
        "finish_check",
        "tool_dispatch",
        "forced_finish",
    ],
    "edges": [
        {"from": "START", "to": "budget_gate"},
        {"from": "budget_gate", "to": "model_round", "condition": "within_budget"},
        {"from": "budget_gate", "to": "forced_finish", "condition": "recovery_unavailable"},
        {"from": "budget_gate", "to": "END", "condition": "rejected"},
        {"from": "model_round", "to": "tool_dispatch", "condition": "has_tools"},
        {"from": "model_round", "to": "recovery", "condition": "truncated | empty"},
        {"from": "model_round", "to": "finish_check", "condition": "text_ready"},
        {"from": "model_round", "to": "forced_finish", "condition": "round_error"},
        {"from": "model_round", "to": "END", "condition": "recovery_rejected"},
        {"from": "recovery", "to": "budget_gate", "condition": "retry"},
        {"from": "recovery", "to": "forced_finish", "condition": "empty_budget_exhausted"},
        {"from": "finish_check", "to": "budget_gate", "condition": "redirect"},
        {"from": "finish_check", "to": "END", "condition": "finish | reject"},
        {"from": "tool_dispatch", "to": "budget_gate", "condition": "continue | resume"},
        {"from": "tool_dispatch", "to": "END", "condition": "override | terminate | pause_abort"},
        {"from": "forced_finish", "to": "END"},
    ],
}

ARCHITECTURE_TOPOLOGY: dict[str, Any] = {
    "engine": "langgraph.StateGraph",
    "layers": [
        {"layer": 0, "packages": ["states", "schemas"], "role": "Immutable LangGraph State & Pydantic Contracts"},
        {"layer": 1, "packages": ["curriculum"], "role": "13-Lesson Ground Truth, Deterministic Simulators & Pedagogical Gate"},
        {"layer": 2, "packages": ["tools", "events", "prompts", "memory", "skills"], "role": "Tool Barrier, StreamWriter/SSE Emitter, Prompt Caching, SQLite Checkpointer & BaseStore, Skill Packs"},
        {"layer": 3, "packages": ["nodes"], "role": "LangGraph Nodes: supervisor, grounding, specialist_worker (Send), tools, tutor, capability, quality_gate, loop_*"},
        {"layer": 4, "packages": ["runtime", "graph_routes", "graph", "agent_factory"], "role": "Compiled StateGraph, Mounted Subgraphs, Retry/Cache Policies, Time-Travel & Singleton Factory"},
    ],
    "nodes": ["supervisor", "capability", "tutor_pipeline"],
    "mounted_subgraphs": ["tutor_pipeline"],
    "native_features": [
        "astream_v2_updates_and_custom_stream_writer",
        "mounted_compiled_subgraphs_with_xray_mermaid",
        "node_retry_policy_and_cache_policy",
        "send_map_reduce_parallel_specialists",
        "cross_thread_base_store_and_time_travel",
    ],
    "edges": [
        {"from": "START", "to": "supervisor"},
        {"from": "supervisor", "to": "capability", "condition": "capability_delegate"},
        {"from": "supervisor", "to": "tutor_pipeline", "condition": "tutor_workflow (mounted subgraph)"},
        {"from": "capability", "to": "END"},
        {"from": "tutor_pipeline", "to": "END"},
    ],
    "tutor_pipeline_subgraph": TUTOR_PIPELINE_TOPOLOGY,
    "agent_loop_subgraph": AGENT_LOOP_TOPOLOGY,
    "stage_pipeline_subgraph": {
        "engine": "langgraph.StateGraph",
        "nodes": ["stage_dispatch"],
        "edges": [
            {"from": "START", "to": "stage_dispatch"},
            {"from": "stage_dispatch", "to": "stage_dispatch", "condition": "next_stage != __end__"},
            {"from": "stage_dispatch", "to": "END", "condition": "next_stage == __end__"},
        ],
    },
    "labeled_loop_subgraph": {
        "engine": "langgraph.StateGraph",
        "nodes": ["step_iter", "force_finalize"],
        "edges": [
            {"from": "START", "to": "step_iter"},
            {"from": "step_iter", "to": "step_iter", "condition": "continue"},
            {"from": "step_iter", "to": "force_finalize", "condition": "max_iterations"},
            {"from": "step_iter", "to": "END", "condition": "terminal | pause_abort"},
            {"from": "force_finalize", "to": "END"},
        ],
    },
}

STAGE_PIPELINE_TOPOLOGY: dict[str, Any] = ARCHITECTURE_TOPOLOGY["stage_pipeline_subgraph"]
LABELED_LOOP_TOPOLOGY: dict[str, Any] = ARCHITECTURE_TOPOLOGY["labeled_loop_subgraph"]


class TutorPipelineSubgraph:
    """Mounted LangGraph Subgraph driving grounding -> Send() specialists / tools -> tutor -> quality_gate."""

    def __init__(
        self,
        *,
        checkpointer: Any | None = None,
        store: Any | None = None,
        cache: Any | None = None,
    ) -> None:
        # Per LangGraph docs (`use-subgraphs.md`), default `checkpointer=None` allows
        # the mounted subgraph to inherit the parent's checkpointer & store natively.
        self.checkpointer = checkpointer
        self.store = store
        self.cache = cache if cache is not None else create_default_cache()
        self._compiled: CompiledStateGraph | None = None

    def build(self) -> CompiledStateGraph:
        if self._compiled is not None:
            return self._compiled

        workflow = StateGraph(DeepTutorState, input_schema=TutorPipelineInput)
        workflow.add_node(
            "grounding",
            grounding_node,
            retry_policy=DEFAULT_NODE_RETRY_POLICY,
            cache_policy=GROUNDING_CACHE_POLICY,
        )
        workflow.add_node(
            "specialist_worker",
            specialist_worker_node,
            retry_policy=DEFAULT_NODE_RETRY_POLICY,
            cache_policy=SPECIALIST_CACHE_POLICY,
        )
        workflow.add_node("tools", tool_node)
        workflow.add_node(
            "tutor",
            tutor_node,
            retry_policy=DEFAULT_NODE_RETRY_POLICY,
        )
        workflow.add_node("quality_gate", quality_gate_node)

        workflow.add_edge(START, "grounding")
        workflow.add_conditional_edges(
            "grounding",
            route_after_grounding,
            ["tools", "specialist_worker", "tutor"],
        )
        workflow.add_edge("specialist_worker", "tutor")
        workflow.add_edge("tools", "tutor")
        workflow.add_conditional_edges(
            "tutor",
            route_after_tutor,
            {
                "tools": "tools",
                "quality_gate": "quality_gate",
            },
        )
        workflow.add_conditional_edges(
            "quality_gate",
            route_after_quality_gate,
            {
                "tutor": "tutor",
                "__end__": END,
            },
        )

        self._compiled = workflow.compile(
            checkpointer=self.checkpointer,
            store=self.store,
            cache=self.cache,
        )
        return self._compiled


class DeepTutorGraph:
    """Unified LangGraph topology driving both DeepTutor capabilities and mounted TutorPipelineSubgraph."""

    def __init__(
        self,
        checkpointer: Any | None = None,
        *,
        store: Any | None = None,
        cache: Any | None = None,
    ) -> None:
        self.checkpointer = (
            checkpointer if checkpointer is not None else create_default_checkpointer()
        )
        self.store = store if store is not None else create_default_store()
        self.cache = cache if cache is not None else create_default_cache()
        self._tutor_pipeline_builder = TutorPipelineSubgraph(
            checkpointer=None,
            store=None,
            cache=self.cache,
        )
        self._compiled: CompiledStateGraph | None = None

    def get_tutor_pipeline(self) -> CompiledStateGraph:
        return self._tutor_pipeline_builder.build()

    def build(self) -> CompiledStateGraph:
        if self._compiled is not None:
            return self._compiled

        tutor_subgraph = self._tutor_pipeline_builder.build()

        workflow = StateGraph(DeepTutorState)
        workflow.add_node("supervisor", supervisor_node)
        workflow.add_node("capability", capability_node)
        workflow.add_node("tutor_pipeline", tutor_subgraph)

        workflow.add_edge(START, "supervisor")
        workflow.add_conditional_edges(
            "supervisor",
            route_from_supervisor,
            {
                "capability": "capability",
                "tutor_pipeline": "tutor_pipeline",
            },
        )
        workflow.add_edge("capability", END)
        workflow.add_edge("tutor_pipeline", END)

        self._compiled = workflow.compile(
            checkpointer=self.checkpointer,
            store=self.store,
            cache=self.cache,
        )
        return self._compiled

    def describe(self) -> dict[str, Any]:
        profile = resolve_runtime_profile("tutor")
        return {
            **ARCHITECTURE_TOPOLOGY,
            "checkpointer": describe_checkpointer(self.checkpointer),
            "store": describe_store(self.store),
            "cache": describe_cache(self.cache),
            "default_profile": {
                "max_tool_rounds": profile.max_tool_rounds,
                "max_repair_rounds": profile.max_repair_rounds,
                "recursion_limit": profile.recursion_limit,
            },
        }


class AgentLoopSubgraph:
    """LangGraph StateGraph executing the multi-round AgentLoop state machine."""

    def __init__(
        self,
        checkpointer: Any | None = None,
        *,
        store: Any | None = None,
        cache: Any | None = None,
    ) -> None:
        self.checkpointer = (
            checkpointer if checkpointer is not None else create_default_checkpointer()
        )
        self.store = store
        self.cache = cache
        self._compiled: CompiledStateGraph | None = None

    def build(self) -> CompiledStateGraph:
        if self._compiled is not None:
            return self._compiled

        workflow = StateGraph(AgentLoopGraphState)
        workflow.add_node("budget_gate", loop_budget_node)
        workflow.add_node("model_round", loop_model_node)
        workflow.add_node("recovery", loop_recovery_node)
        workflow.add_node("finish_check", loop_finish_check_node)
        workflow.add_node("tool_dispatch", loop_tool_dispatch_node)
        workflow.add_node("forced_finish", loop_forced_finish_node)

        workflow.add_edge(START, "budget_gate")
        workflow.add_conditional_edges(
            "budget_gate",
            route_after_loop_budget,
            {
                "model_round": "model_round",
                "forced_finish": "forced_finish",
                "__end__": END,
            },
        )
        workflow.add_conditional_edges(
            "model_round",
            route_after_loop_model,
            {
                "tool_dispatch": "tool_dispatch",
                "recovery": "recovery",
                "finish_check": "finish_check",
                "forced_finish": "forced_finish",
                "__end__": END,
            },
        )
        workflow.add_conditional_edges(
            "recovery",
            route_after_loop_recovery,
            {
                "budget_gate": "budget_gate",
                "forced_finish": "forced_finish",
            },
        )
        workflow.add_conditional_edges(
            "finish_check",
            route_after_loop_finish_check,
            {
                "budget_gate": "budget_gate",
                "__end__": END,
            },
        )
        workflow.add_conditional_edges(
            "tool_dispatch",
            route_after_loop_tool_dispatch,
            {
                "budget_gate": "budget_gate",
                "__end__": END,
            },
        )
        workflow.add_edge("forced_finish", END)

        self._compiled = workflow.compile(
            checkpointer=self.checkpointer,
            store=self.store,
            cache=self.cache,
        )
        return self._compiled


class StagePipelineSubgraph:
    """LangGraph StateGraph executing multi-stage sequential/cyclic pipelines."""

    def __init__(
        self,
        checkpointer: Any | None = None,
        *,
        store: Any | None = None,
        cache: Any | None = None,
    ) -> None:
        self.checkpointer = (
            checkpointer if checkpointer is not None else create_default_checkpointer()
        )
        self.store = store
        self.cache = cache
        self._compiled: CompiledStateGraph | None = None

    def build(self) -> CompiledStateGraph:
        if self._compiled is not None:
            return self._compiled

        workflow = StateGraph(StagePipelineGraphState)
        workflow.add_node("stage_dispatch", stage_dispatch_node)
        workflow.add_edge(START, "stage_dispatch")
        workflow.add_conditional_edges(
            "stage_dispatch",
            route_after_stage_dispatch,
            {
                "stage_dispatch": "stage_dispatch",
                "__end__": END,
            },
        )
        self._compiled = workflow.compile(
            checkpointer=self.checkpointer,
            store=self.store,
            cache=self.cache,
        )
        return self._compiled


class LabeledLoopSubgraph:
    """LangGraph StateGraph executing label-driven agentic loops (research/question)."""

    def __init__(
        self,
        checkpointer: Any | None = None,
        *,
        store: Any | None = None,
        cache: Any | None = None,
    ) -> None:
        self.checkpointer = (
            checkpointer if checkpointer is not None else create_default_checkpointer()
        )
        self.store = store
        self.cache = cache
        self._compiled: CompiledStateGraph | None = None

    def build(self) -> CompiledStateGraph:
        if self._compiled is not None:
            return self._compiled

        workflow = StateGraph(LabeledLoopGraphState)
        workflow.add_node("step_iter", labeled_step_node)
        workflow.add_node("force_finalize", labeled_finalize_node)
        workflow.add_edge(START, "step_iter")
        workflow.add_conditional_edges(
            "step_iter",
            route_after_labeled_step,
            {
                "step_iter": "step_iter",
                "force_finalize": "force_finalize",
                "__end__": END,
            },
        )
        workflow.add_edge("force_finalize", END)
        self._compiled = workflow.compile(
            checkpointer=self.checkpointer,
            store=self.store,
            cache=self.cache,
        )
        return self._compiled


def build_deeptutor_graph(
    checkpointer: Any | None = None,
    *,
    store: Any | None = None,
    cache: Any | None = None,
) -> CompiledStateGraph:
    """Compile and return a fresh DeepTutor LangGraph CompiledStateGraph."""
    return DeepTutorGraph(checkpointer=checkpointer, store=store, cache=cache).build()


def build_tutor_pipeline_subgraph(
    checkpointer: Any | None = None,
    *,
    store: Any | None = None,
    cache: Any | None = None,
) -> CompiledStateGraph:
    """Compile and return a fresh TutorPipeline LangGraph CompiledStateGraph."""
    return TutorPipelineSubgraph(checkpointer=checkpointer, store=store, cache=cache).build()


def build_agent_loop_subgraph(
    checkpointer: Any | None = None,
    *,
    store: Any | None = None,
    cache: Any | None = None,
) -> CompiledStateGraph:
    """Compile and return a fresh AgentLoop LangGraph CompiledStateGraph."""
    return AgentLoopSubgraph(checkpointer=checkpointer, store=store, cache=cache).build()


def build_stage_pipeline_subgraph(
    checkpointer: Any | None = None,
    *,
    store: Any | None = None,
    cache: Any | None = None,
) -> CompiledStateGraph:
    """Compile and return a fresh StagePipeline LangGraph CompiledStateGraph."""
    return StagePipelineSubgraph(checkpointer=checkpointer, store=store, cache=cache).build()


def build_labeled_loop_subgraph(
    checkpointer: Any | None = None,
    *,
    store: Any | None = None,
    cache: Any | None = None,
) -> CompiledStateGraph:
    """Compile and return a fresh LabeledLoop LangGraph CompiledStateGraph."""
    return LabeledLoopSubgraph(checkpointer=checkpointer, store=store, cache=cache).build()
