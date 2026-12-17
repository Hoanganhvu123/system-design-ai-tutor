"""Layer 4: Singleton LangGraph Agent Factory (streaming, subgraphs, store, cache & time-travel)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
import threading
from typing import Any
import uuid

from langgraph.errors import InvalidUpdateError
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from deeptutor.agent.events import AgentEventEmitter
from deeptutor.agent.graph import (
    ARCHITECTURE_TOPOLOGY,
    AgentLoopSubgraph,
    DeepTutorGraph,
    LabeledLoopSubgraph,
    StagePipelineSubgraph,
)
from deeptutor.agent.memory import (
    create_default_cache,
    create_default_checkpointer,
    create_default_store,
    resolve_cache_db_path,
    resolve_checkpoint_db_path,
    resolve_store_db_path,
    thread_config,
)
from deeptutor.agent.runtime import resolve_runtime_profile
from deeptutor.agent.states import (
    TURN_RESET_SENTINEL,
    DeepTutorState,
    LabeledLoopGraphState,
    StagePipelineGraphState,
    TerminalOutcome,
    extract_loop_counters,
    fresh_labeled_loop_state,
    fresh_loop_state,
    fresh_stage_pipeline_state,
    fresh_turn_state,
)
from deeptutor.agent.tools import CallBudgetGuard


def _close_resource(resource: Any) -> None:
    close_fn = getattr(resource, "close", None)
    if callable(close_fn):
        close_fn()


_SAFE_CHECKPOINT_FIELDS = (
    "node_trace",
    "completed_stages",
    "current_stage",
    "next_stage",
    "target_lesson_id",
    "tutor_mode",
    "intent",
    "gate_verdict",
    "terminal_outcome",
    "rounds",
    "tool_steps",
    "iterations_run",
    "completed",
)

_FORKABLE_STATE_KEYS = frozenset(
    {
        "user_message",
        "tutor_mode",
        "target_lesson_id",
        "lesson_id",
        "intent",
        "language",
        "completed_lessons",
        "history",
    }
)

_VALID_AS_NODES = frozenset({"__start__", "supervisor", "tutor_pipeline", "capability"})


def _clean_sentinel_list(raw: Any) -> list[Any]:
    return [x for x in list(raw or []) if x != TURN_RESET_SENTINEL]


def _summarize_checkpoint_tuple(
    row: Any,
    *,
    snapshot: Any | None = None,
) -> dict[str, Any]:
    """Extract safe JSON-serializable state and lineage metadata from a CheckpointTuple."""
    cfg = dict((row.config or {}).get("configurable") or {})
    parent_cfg = dict(((row.parent_config or {}).get("configurable")) or {})
    meta = dict(row.metadata or {})
    checkpoint = dict(row.checkpoint or {})
    channels = dict(checkpoint.get("channel_values") or {})

    safe_state: dict[str, Any] = {}
    for k in _SAFE_CHECKPOINT_FIELDS:
        if k in channels:
            val = channels[k]
            safe_state[k] = _clean_sentinel_list(val) if k == "node_trace" else val

    next_nodes = list(getattr(snapshot, "next", ()) or ()) if snapshot is not None else []
    created_at = getattr(snapshot, "created_at", None) or checkpoint.get("ts")

    user_msg = str(channels.get("user_message") or "")
    final_ans = str(channels.get("final_answer") or "")
    specialist_count = len(_clean_sentinel_list(channels.get("specialist_findings")))

    summary: dict[str, Any] = {
        "thread_id": str(cfg.get("thread_id") or ""),
        "checkpoint_id": str(cfg.get("checkpoint_id") or checkpoint.get("id") or ""),
        "parent_checkpoint_id": str(parent_cfg.get("checkpoint_id") or "") or None,
        "step": meta.get("step"),
        "source": meta.get("source"),
        "created_at": str(created_at) if created_at else None,
        "next": next_nodes,
        "replayable": bool(next_nodes),
        "can_fork": True,
        "channel_keys": sorted(str(k) for k in channels),
        "state": safe_state,
        "values_preview": {
            "user_message": user_msg[:140],
            "final_answer_preview": final_ans[:180],
            "specialist_count": specialist_count,
        },
    }
    return summary


class DeepTutorAgentFactory:
    """Thread-safe singleton owning compiled LangGraph graphs, SQLite checkpointer, BaseStore & Cache."""

    _instance: DeepTutorAgentFactory | None = None
    _lock = threading.Lock()

    def __init__(
        self,
        checkpointer: Any | None = None,
        checkpoint_db_path: str | Path | None = None,
        *,
        store: Any | None = None,
        store_db_path: str | Path | None = None,
        cache: Any | None = None,
    ) -> None:
        self._custom_checkpointer = checkpointer is not None
        self._custom_store = store is not None
        self._custom_cache = cache is not None
        self._resolved_db_path = (
            None if self._custom_checkpointer else resolve_checkpoint_db_path(checkpoint_db_path)
        )
        self._resolved_store_db_path = (
            None if self._custom_store else resolve_store_db_path(store_db_path)
        )
        self._resolved_cache_db_path = (
            None if self._custom_cache else resolve_cache_db_path()
        )
        self._checkpointer = (
            checkpointer
            if checkpointer is not None
            else create_default_checkpointer(checkpoint_db_path)
        )
        self._store = store if store is not None else create_default_store(store_db_path)
        self._cache = cache if cache is not None else create_default_cache()

        self._graph_builder = DeepTutorGraph(
            checkpointer=self._checkpointer,
            store=self._store,
            cache=self._cache,
        )
        self._loop_subgraph_builder = AgentLoopSubgraph(
            checkpointer=self._checkpointer,
            store=self._store,
            cache=self._cache,
        )
        self._stage_pipeline_builder = StagePipelineSubgraph(
            checkpointer=self._checkpointer,
            store=self._store,
            cache=self._cache,
        )
        self._labeled_loop_builder = LabeledLoopSubgraph(
            checkpointer=self._checkpointer,
            store=self._store,
            cache=self._cache,
        )
        self._compiled: CompiledStateGraph | None = None
        self._compiled_loop: CompiledStateGraph | None = None
        self._compiled_stage_pipeline: CompiledStateGraph | None = None
        self._compiled_labeled_loop: CompiledStateGraph | None = None

    @classmethod
    def get_instance(cls) -> DeepTutorAgentFactory:
        with cls._lock:
            if cls._instance is not None:
                needs_reset = False
                if not cls._instance._custom_checkpointer:
                    if resolve_checkpoint_db_path() != cls._instance._resolved_db_path:
                        needs_reset = True
                if not cls._instance._custom_store:
                    if resolve_store_db_path() != cls._instance._resolved_store_db_path:
                        needs_reset = True
                if not cls._instance._custom_cache:
                    if resolve_cache_db_path() != cls._instance._resolved_cache_db_path:
                        needs_reset = True
                if needs_reset:
                    _close_resource(cls._instance._checkpointer)
                    _close_resource(cls._instance._store)
                    _close_resource(cls._instance._cache)
                    cls._instance = None
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """Reset singleton state and close open SQLite handles for clean test isolation."""
        with cls._lock:
            if cls._instance is not None:
                _close_resource(cls._instance._checkpointer)
                _close_resource(cls._instance._store)
                _close_resource(cls._instance._cache)
            cls._instance = None

    @property
    def checkpointer(self) -> Any:
        return self._checkpointer

    @property
    def store(self) -> Any:
        return self._store

    @property
    def cache(self) -> Any:
        return self._cache

    def get_graph(self) -> CompiledStateGraph:
        if self._compiled is None:
            self._compiled = self._graph_builder.build()
        return self._compiled

    def get_tutor_pipeline_graph(self) -> CompiledStateGraph:
        return self._graph_builder.get_tutor_pipeline()

    def get_agent_loop_graph(self) -> CompiledStateGraph:
        if self._compiled_loop is None:
            self._compiled_loop = self._loop_subgraph_builder.build()
        return self._compiled_loop

    def get_stage_pipeline_graph(self) -> CompiledStateGraph:
        if self._compiled_stage_pipeline is None:
            self._compiled_stage_pipeline = self._stage_pipeline_builder.build()
        return self._compiled_stage_pipeline

    def get_labeled_loop_graph(self) -> CompiledStateGraph:
        if self._compiled_labeled_loop is None:
            self._compiled_labeled_loop = self._labeled_loop_builder.build()
        return self._compiled_labeled_loop

    def describe_topology(self) -> dict[str, Any]:
        base = self._graph_builder.describe()
        main_graph = self.get_graph()
        return {
            **base,
            "mermaid": {
                "main": main_graph.get_graph().draw_mermaid(),
                "agent_loop": self.get_agent_loop_graph().get_graph().draw_mermaid(),
                "stage_pipeline": self.get_stage_pipeline_graph().get_graph().draw_mermaid(),
                "labeled_loop": self.get_labeled_loop_graph().get_graph().draw_mermaid(),
            },
            "mermaid_xray": main_graph.get_graph(xray=True).draw_mermaid(),
            "mermaid_subgraphs": {
                "tutor_pipeline": self.get_tutor_pipeline_graph().get_graph().draw_mermaid(),
            },
        }

    @staticmethod
    def _is_main_graph_thread(thread_id: str) -> bool:
        return not str(thread_id or "").startswith(("loop:", "stage:", "labeled:"))

    async def aget_thread_state(self, thread_id: str) -> dict[str, Any] | None:
        """Inspect the latest persisted LangGraph checkpoint for a thread."""
        cfg = thread_config(thread_id)
        row = await self._checkpointer.aget_tuple(cfg)
        if row is None:
            return None
        snapshot = None
        if self._is_main_graph_thread(thread_id):
            try:
                snapshot = await self.get_graph().aget_state(cfg)
            except Exception:
                snapshot = None
        return _summarize_checkpoint_tuple(row, snapshot=snapshot)

    async def alist_thread_history(
        self, thread_id: str, *, limit: int = 20
    ) -> list[dict[str, Any]]:
        """List persisted LangGraph checkpoints (most recent first) for time-travel audit."""
        clamped = max(1, min(int(limit), 100))
        is_main = self._is_main_graph_thread(thread_id)
        cfg = (
            thread_config(thread_id, configurable_extras={"checkpoint_ns": ""})
            if is_main
            else thread_config(thread_id)
        )
        rows = [
            row
            async for row in self._checkpointer.alist(
                cfg,
                limit=clamped,
            )
        ]
        snapshots_by_id: dict[str, Any] = {}
        if rows and is_main:
            try:
                async for snap in self.get_graph().aget_state_history(cfg, limit=clamped):
                    cid = str(((snap.config or {}).get("configurable") or {}).get("checkpoint_id") or "")
                    if cid:
                        snapshots_by_id[cid] = snap
            except Exception:
                snapshots_by_id = {}

        result: list[dict[str, Any]] = []
        for row in rows:
            cid = str(
                ((row.config or {}).get("configurable") or {}).get("checkpoint_id")
                or (row.checkpoint or {}).get("id")
                or ""
            )
            result.append(_summarize_checkpoint_tuple(row, snapshot=snapshots_by_id.get(cid)))
        return result

    @staticmethod
    def _normalize_graph_result(
        raw: dict[str, Any],
        *,
        checkpoint_id: str | None = None,
    ) -> DeepTutorState:
        """Surface LangGraph __interrupt__ payload and cleaned reducer lists cleanly."""
        result = dict(raw)
        for key in ("node_trace", "ui_actions", "tool_results", "gate_findings", "specialist_findings"):
            if key in result and isinstance(result[key], list):
                result[key] = _clean_sentinel_list(result[key])
        interrupts = result.get("__interrupt__")
        if interrupts:
            first = interrupts[0]
            val = getattr(first, "value", first)
            result["pending_interrupt"] = val if isinstance(val, dict) else {"value": val}
            result["terminal_outcome"] = TerminalOutcome.AWAITING_APPROVAL.value
        else:
            result.setdefault("pending_interrupt", None)
        if checkpoint_id:
            result["checkpoint_id"] = checkpoint_id
        return result  # type: ignore[return-value]

    async def _latest_checkpoint_id(self, session_id: str) -> str | None:
        try:
            snap = await self.get_graph().aget_state(thread_config(session_id))
            if snap is not None:
                cid = str(((snap.config or {}).get("configurable") or {}).get("checkpoint_id") or "")
                return cid or None
        except Exception:
            return None
        return None

    async def invoke_tutor_turn(
        self,
        *,
        user_message: str,
        session_id: str,
        lesson_id: str = "napkin",
        mode: str = "tutor",
        language: str = "vi",
        user_id: str = "",
        history: list[dict[str, str]] | None = None,
        completed_lessons: list[str] | None = None,
        emitter: Any | None = None,
        llm_callable: Any | None = None,
        fallback_llm_callables: list[Any] | None = None,
        specialist_callable: Any | None = None,
        interrupt_on: dict[str, Any] | None = None,
        memory_store: Any | None = None,
        max_context_tokens: int = 16_000,
    ) -> DeepTutorState:
        """Execute one System Design & AI Agent Tutor turn through LangGraph."""
        profile = resolve_runtime_profile(mode)
        initial_state = fresh_turn_state(
            user_message=user_message,
            session_id=session_id,
            user_id=user_id,
            language=language,
            requested_capability="system_design_tutor",
            tutor_mode=mode,
            lesson_id=lesson_id,
            history=history,
            completed_lessons=completed_lessons,
            max_tool_rounds=profile.max_tool_rounds,
            max_repair_rounds=profile.max_repair_rounds,
        )
        budget_guard = CallBudgetGuard(
            model_run_limit=max(4, profile.max_repair_rounds + 5),
            tool_run_limit=max(12, profile.max_tool_rounds * 8),
        )
        config = thread_config(
            session_id,
            configurable_extras={
                "emitter": emitter,
                "llm_callable": llm_callable,
                "fallback_llm_callables": fallback_llm_callables,
                "specialist_callable": specialist_callable,
                "interrupt_on": interrupt_on or {},
                "budget_guard": budget_guard,
                "memory_store": memory_store,
                "max_context_tokens": max_context_tokens,
            },
            recursion_limit=profile.recursion_limit,
        )
        raw = await self.get_graph().ainvoke(initial_state, config=config)
        cid = await self._latest_checkpoint_id(session_id)
        return self._normalize_graph_result(raw, checkpoint_id=cid)

    async def stream_tutor_turn(
        self,
        *,
        user_message: str,
        session_id: str,
        lesson_id: str = "napkin",
        mode: str = "tutor",
        language: str = "vi",
        user_id: str = "",
        history: list[dict[str, str]] | None = None,
        completed_lessons: list[str] | None = None,
        stream_bus: Any | None = None,
        llm_callable: Any | None = None,
        fallback_llm_callables: list[Any] | None = None,
        specialist_callable: Any | None = None,
        interrupt_on: dict[str, Any] | None = None,
        memory_store: Any | None = None,
        max_context_tokens: int = 16_000,
    ) -> AsyncIterator[dict[str, Any]]:
        """Stream one LangGraph turn natively via `astream(stream_mode=['updates', 'custom'], subgraphs=True, version='v2')`."""
        profile = resolve_runtime_profile(mode)
        initial_state = fresh_turn_state(
            user_message=user_message,
            session_id=session_id,
            user_id=user_id,
            language=language,
            requested_capability="system_design_tutor",
            tutor_mode=mode,
            lesson_id=lesson_id,
            history=history,
            completed_lessons=completed_lessons,
            max_tool_rounds=profile.max_tool_rounds,
            max_repair_rounds=profile.max_repair_rounds,
        )
        budget_guard = CallBudgetGuard(
            model_run_limit=max(4, profile.max_repair_rounds + 5),
            tool_run_limit=max(12, profile.max_tool_rounds * 8),
        )
        emitter = AgentEventEmitter(
            stream_bus=stream_bus,
            source="system_design_tutor",
            use_stream_writer=True,
        )
        config = thread_config(
            session_id,
            configurable_extras={
                "emitter": emitter,
                "llm_callable": llm_callable,
                "fallback_llm_callables": fallback_llm_callables,
                "specialist_callable": specialist_callable,
                "interrupt_on": interrupt_on or {},
                "budget_guard": budget_guard,
                "memory_store": memory_store,
                "max_context_tokens": max_context_tokens,
            },
            recursion_limit=profile.recursion_limit,
        )

        graph = self.get_graph()
        interrupts_seen: list[Any] = []
        emitted_events: set[str] = set()

        async for part in graph.astream(
            initial_state,
            config=config,
            stream_mode=["updates", "custom"],
            subgraphs=True,
            version="v2",
        ):
            ptype = part.get("type")
            ns = [str(seg) for seg in (part.get("ns") or ())]
            payload = part.get("data")

            if ptype == "custom":
                if isinstance(payload, dict) and "event" in payload and "data" in payload:
                    ev_name = str(payload["event"])
                    emitted_events.add(ev_name)
                    ev_data = payload["data"]
                    if isinstance(ev_data, dict):
                        yield {"event": ev_name, "data": ev_data, "ns": ns}
                    else:
                        yield {"event": ev_name, "data": {"value": ev_data}, "ns": ns}
                else:
                    yield {"event": "data-custom", "data": {"payload": payload}, "ns": ns}
            elif ptype == "updates" and isinstance(payload, dict):
                is_cached = bool(
                    isinstance(payload.get("__metadata__"), dict)
                    and payload["__metadata__"].get("cached")
                )
                for node_name, node_update in payload.items():
                    if node_name == "__metadata__":
                        continue
                    if node_name == "__interrupt__":
                        if isinstance(node_update, (list, tuple)):
                            interrupts_seen.extend(node_update)
                        else:
                            interrupts_seen.append(node_update)
                        continue
                    keys = sorted(node_update.keys()) if isinstance(node_update, dict) else []
                    yield {
                        "event": "data-node-update",
                        "data": {
                            "node": str(node_name),
                            "ns": ns,
                            "keys": keys,
                            "cached": is_cached,
                        },
                        "ns": ns,
                    }
                    # When a cached node (`CachePolicy`) hits cache, its body is skipped;
                    # surface cached todos/subagents/specialist findings so SSE consumers stay 100% consistent.
                    if is_cached and isinstance(node_update, dict):
                        if node_update.get("todos") and "data-todos-update" not in emitted_events:
                            emitted_events.add("data-todos-update")
                            yield {
                                "event": "data-todos-update",
                                "data": {"todos": list(node_update["todos"])},
                                "ns": ns,
                            }
                        if node_update.get("subagents") and "data-subagent-update" not in emitted_events:
                            emitted_events.add("data-subagent-update")
                            yield {
                                "event": "data-subagent-update",
                                "data": {"subagents": list(node_update["subagents"])},
                                "ns": ns,
                            }
                        for finding in list(node_update.get("specialist_findings") or []):
                            if isinstance(finding, dict):
                                yield {
                                    "event": "data-specialist-branch",
                                    "data": dict(finding),
                                    "ns": ns,
                                }

        snap = await graph.aget_state(thread_config(session_id))
        final_values: dict[str, Any] = dict(getattr(snap, "values", {}) or {})
        cid = str(((getattr(snap, "config", None) or {}).get("configurable") or {}).get("checkpoint_id") or "") or None
        if interrupts_seen:
            final_values["__interrupt__"] = interrupts_seen
        normalized = self._normalize_graph_result(final_values, checkpoint_id=cid)

        yield {
            "event": "data-done",
            "data": {
                "session_id": session_id,
                "checkpoint_id": normalized.get("checkpoint_id"),
                "lesson_id": str(normalized.get("target_lesson_id") or lesson_id),
                "intent": str(normalized.get("intent") or "tutor_qa"),
                "selected_skill": str(normalized.get("selected_skill") or ""),
                "ui_actions": list(normalized.get("ui_actions") or []),
                "gate_verdict": str(normalized.get("gate_verdict") or "approved"),
                "gate_findings": list(normalized.get("gate_findings") or []),
                "rubric_evaluation": dict(normalized.get("rubric_evaluation") or {}),
                "todos": list(normalized.get("todos") or []),
                "subagents": list(normalized.get("subagents") or []),
                "specialist_findings": list(normalized.get("specialist_findings") or []),
                "context_compaction": dict(normalized.get("context_compaction") or {}),
                "pending_interrupt": normalized.get("pending_interrupt"),
                "node_trace": list(normalized.get("node_trace") or []),
                "used_llm": bool(normalized.get("used_llm", False)),
                "terminal_outcome": str(normalized.get("terminal_outcome") or "completed"),
            },
            "ns": [],
        }

    async def resume_tutor_turn(
        self,
        *,
        session_id: str,
        decisions: list[dict[str, Any]],
        mode: str = "tutor",
        emitter: Any | None = None,
        llm_callable: Any | None = None,
        fallback_llm_callables: list[Any] | None = None,
        interrupt_on: dict[str, Any] | None = None,
        memory_store: Any | None = None,
    ) -> DeepTutorState:
        """Resume a paused LangGraph HITL thread using Command(resume=...)."""
        graph = self.get_graph()
        base_cfg = thread_config(session_id)
        snapshot = await graph.aget_state(base_cfg)
        if snapshot is None or not snapshot.values:
            raise LookupError(f"Thread '{session_id}' has no persisted LangGraph state.")

        pending_interrupts: list[dict[str, Any]] = []
        for task in getattr(snapshot, "tasks", ()) or ():
            for intr in getattr(task, "interrupts", ()) or ():
                val = getattr(intr, "value", intr)
                if isinstance(val, dict):
                    pending_interrupts.append(val)

        if not pending_interrupts:
            raise ValueError(
                f"Thread '{session_id}' is not paused at a pending HITL interrupt."
            )

        effective_interrupt_on: dict[str, Any] = {}
        for payload in pending_interrupts:
            for rc in payload.get("review_configs") or []:
                if isinstance(rc, dict) and rc.get("action_name"):
                    effective_interrupt_on[str(rc["action_name"])] = {
                        "allowed_decisions": list(
                            rc.get("allowed_decisions")
                            or ("approve", "edit", "reject", "respond")
                        )
                    }
        if interrupt_on:
            for key, rule in interrupt_on.items():
                if key not in effective_interrupt_on:
                    effective_interrupt_on[key] = rule
                elif isinstance(rule, dict) and callable(rule.get("when")):
                    effective_interrupt_on[key] = {
                        **effective_interrupt_on[key],
                        "when": rule["when"],
                    }

        profile = resolve_runtime_profile(mode)
        budget_guard = CallBudgetGuard(
            model_run_limit=max(4, profile.max_repair_rounds + 5),
            tool_run_limit=max(12, profile.max_tool_rounds * 8),
        )
        config = thread_config(
            session_id,
            configurable_extras={
                "emitter": emitter,
                "llm_callable": llm_callable,
                "fallback_llm_callables": fallback_llm_callables,
                "interrupt_on": effective_interrupt_on,
                "_resuming_interrupt": True,
                "budget_guard": budget_guard,
                "memory_store": memory_store,
            },
            recursion_limit=profile.recursion_limit,
        )
        raw = await graph.ainvoke(
            Command(resume={"decisions": list(decisions)}),
            config=config,
        )
        cid = await self._latest_checkpoint_id(session_id)
        return self._normalize_graph_result(raw, checkpoint_id=cid)

    async def replay_tutor_checkpoint(
        self,
        *,
        session_id: str,
        checkpoint_id: str,
        mode: str = "tutor",
        emitter: Any | None = None,
        llm_callable: Any | None = None,
        fallback_llm_callables: list[Any] | None = None,
        specialist_callable: Any | None = None,
        memory_store: Any | None = None,
    ) -> dict[str, Any]:
        """Native LangGraph Time-Travel Replay from a prior `checkpoint_id`."""
        graph = self.get_graph()
        lookup_cfg = thread_config(
            session_id,
            configurable_extras={"checkpoint_id": checkpoint_id},
        )
        snapshot = await graph.aget_state(lookup_cfg)
        if snapshot is None or not snapshot.values:
            raise LookupError(
                f"Checkpoint '{checkpoint_id}' not found on thread '{session_id}'."
            )
        if not getattr(snapshot, "next", ()):
            raise ValueError(
                f"Checkpoint '{checkpoint_id}' is terminal (no next nodes). "
                "Select an earlier checkpoint to replay, or use fork to branch with edits."
            )

        profile = resolve_runtime_profile(mode)
        budget_guard = CallBudgetGuard(
            model_run_limit=max(4, profile.max_repair_rounds + 5),
            tool_run_limit=max(12, profile.max_tool_rounds * 8),
        )
        replay_cfg = thread_config(
            session_id,
            configurable_extras={
                "checkpoint_id": checkpoint_id,
                "emitter": emitter,
                "llm_callable": llm_callable,
                "fallback_llm_callables": fallback_llm_callables,
                "specialist_callable": specialist_callable,
                "budget_guard": budget_guard,
                "memory_store": memory_store,
            },
            recursion_limit=profile.recursion_limit,
        )
        raw = await graph.ainvoke(None, config=replay_cfg)
        new_cid = await self._latest_checkpoint_id(session_id)
        return {
            "source_checkpoint_id": checkpoint_id,
            "new_checkpoint_id": new_cid,
            "state": self._normalize_graph_result(raw, checkpoint_id=new_cid),
        }

    async def fork_tutor_checkpoint(
        self,
        *,
        session_id: str,
        checkpoint_id: str,
        values: dict[str, Any] | None = None,
        as_node: str | None = None,
        resume: bool = True,
        mode: str = "tutor",
        emitter: Any | None = None,
        llm_callable: Any | None = None,
        fallback_llm_callables: list[Any] | None = None,
        specialist_callable: Any | None = None,
        memory_store: Any | None = None,
    ) -> dict[str, Any]:
        """Native LangGraph Time-Travel Fork via `aupdate_state` + optional `ainvoke(None, fork_cfg)`."""
        raw_values = dict(values or {})
        unknown_keys = sorted(set(raw_values.keys()) - _FORKABLE_STATE_KEYS)
        if unknown_keys:
            raise ValueError(
                f"Unsupported fork state keys: {', '.join(unknown_keys)}. "
                f"Allowed keys: {', '.join(sorted(_FORKABLE_STATE_KEYS))}."
            )

        if as_node is not None and as_node not in _VALID_AS_NODES:
            raise ValueError(
                f"Invalid as_node '{as_node}'. Allowed: {', '.join(sorted(_VALID_AS_NODES))}."
            )

        graph = self.get_graph()
        lookup_cfg = thread_config(
            session_id,
            configurable_extras={"checkpoint_id": checkpoint_id},
        )
        snapshot = await graph.aget_state(lookup_cfg)
        next_nodes = tuple(getattr(snapshot, "next", ()) or ()) if snapshot is not None else ()
        if snapshot is None or (not snapshot.values and not next_nodes):
            raise LookupError(
                f"Checkpoint '{checkpoint_id}' not found on thread '{session_id}'."
            )

        is_terminal = not bool(next_nodes)
        is_input_boundary = next_nodes == ("__start__",)
        has_interrupt = any(
            bool(getattr(task, "interrupts", ()))
            for task in (getattr(snapshot, "tasks", ()) or ())
        )
        effective_as_node = as_node
        update_patch: dict[str, Any] = dict(raw_values)

        # Keep lesson_id and target_lesson_id synchronized so supervisor_node respects forked lessons.
        if "target_lesson_id" in update_patch and "lesson_id" not in update_patch:
            update_patch["lesson_id"] = update_patch["target_lesson_id"]
        elif "lesson_id" in update_patch and "target_lesson_id" not in update_patch:
            update_patch["target_lesson_id"] = update_patch["lesson_id"]

        needs_supervisor = any(
            k in update_patch for k in ("user_message", "tutor_mode", "language")
        )

        if effective_as_node is None:
            if is_input_boundary or needs_supervisor or has_interrupt:
                effective_as_node = "__start__"
            elif is_terminal:
                effective_as_node = "supervisor"

        if is_input_boundary:
            # Step -1 (`next == ('__start__',)`) has no materialized state channels yet;
            # seed clean defaults from latest thread snapshot (if any) + fresh_turn_state.
            latest_snap = await graph.aget_state(thread_config(session_id))
            latest_vals = dict(getattr(latest_snap, "values", {}) or {})
            base_mode = str(
                update_patch.get("tutor_mode") or latest_vals.get("tutor_mode") or mode or "tutor"
            )
            base_profile = resolve_runtime_profile(base_mode)
            seeded = dict(
                fresh_turn_state(
                    user_message=str(
                        update_patch.get("user_message") or latest_vals.get("user_message") or ""
                    ),
                    session_id=session_id,
                    user_id=str(latest_vals.get("user_id") or ""),
                    language=str(
                        update_patch.get("language") or latest_vals.get("language") or "vi"
                    ),
                    requested_capability="system_design_tutor",
                    tutor_mode=base_mode,
                    lesson_id=str(
                        update_patch.get("lesson_id")
                        or latest_vals.get("lesson_id")
                        or "napkin"
                    ),
                    history=list(update_patch.get("history") or latest_vals.get("history") or []),
                    completed_lessons=list(
                        update_patch.get("completed_lessons")
                        or latest_vals.get("completed_lessons")
                        or []
                    ),
                    max_tool_rounds=base_profile.max_tool_rounds,
                    max_repair_rounds=base_profile.max_repair_rounds,
                )
            )
            seeded.update(update_patch)
            update_patch = seeded

        if is_terminal or has_interrupt or effective_as_node in {"__start__", "supervisor"}:
            # Reset per-turn append channels and stale tool/plan artifacts on the forked branch.
            update_patch.setdefault(
                "node_trace",
                [TURN_RESET_SENTINEL, "supervisor"]
                if effective_as_node == "supervisor"
                else [TURN_RESET_SENTINEL],
            )
            update_patch.setdefault("tool_results", [TURN_RESET_SENTINEL])
            update_patch.setdefault("ui_actions", [TURN_RESET_SENTINEL])
            update_patch.setdefault("gate_findings", [TURN_RESET_SENTINEL])
            update_patch.setdefault("specialist_findings", [TURN_RESET_SENTINEL])
            update_patch.setdefault("pending_tool_calls", [])
            update_patch.setdefault("todos", [])
            update_patch.setdefault("subagents", [])
            update_patch.setdefault("specialist_tasks", [])
            update_patch.setdefault("draft_answer", "")
            update_patch.setdefault("final_answer", "")
            update_patch.setdefault("tool_round", 0)
            update_patch.setdefault("repair_round", 0)
            update_patch.setdefault("needs_repair", False)
            update_patch.setdefault("repair_feedback", "")
            update_patch.setdefault("pending_interrupt", None)
            update_patch.setdefault("error", None)

        try:
            fork_config = await graph.aupdate_state(
                snapshot.config,
                values=update_patch,
                as_node=effective_as_node,
            )
        except InvalidUpdateError as exc:
            raise ValueError(str(exc)) from exc
        fork_cid = str(
            ((fork_config or {}).get("configurable") or {}).get("checkpoint_id") or ""
        ) or None

        if not resume:
            fork_snap = await graph.aget_state(fork_config)
            return {
                "source_checkpoint_id": checkpoint_id,
                "fork_checkpoint_id": fork_cid,
                "new_checkpoint_id": fork_cid,
                "resumed": False,
                "state": self._normalize_graph_result(
                    dict(getattr(fork_snap, "values", {}) or {}),
                    checkpoint_id=fork_cid,
                ),
            }

        effective_mode = str(update_patch.get("tutor_mode") or mode or "tutor")
        profile = resolve_runtime_profile(effective_mode)
        budget_guard = CallBudgetGuard(
            model_run_limit=max(4, profile.max_repair_rounds + 5),
            tool_run_limit=max(12, profile.max_tool_rounds * 8),
        )
        fork_run_cfg = thread_config(
            session_id,
            configurable_extras={
                "checkpoint_id": fork_cid,
                "emitter": emitter,
                "llm_callable": llm_callable,
                "fallback_llm_callables": fallback_llm_callables,
                "specialist_callable": specialist_callable,
                "budget_guard": budget_guard,
                "memory_store": memory_store,
            },
            recursion_limit=profile.recursion_limit,
        )
        raw = await graph.ainvoke(None, config=fork_run_cfg)
        new_cid = await self._latest_checkpoint_id(session_id)
        return {
            "source_checkpoint_id": checkpoint_id,
            "fork_checkpoint_id": fork_cid,
            "new_checkpoint_id": new_cid,
            "resumed": True,
            "state": self._normalize_graph_result(raw, checkpoint_id=new_cid),
        }

    async def invoke_capability_turn(
        self,
        *,
        capability: Any,
        capability_name: str,
        unified_context: Any,
        stream_bus: Any,
    ) -> DeepTutorState:
        """Execute any registered DeepTutor TurnCapability through the LangGraph StateGraph."""
        profile = resolve_runtime_profile("capability")
        meta = getattr(unified_context, "metadata", None) or {}
        session_id = str(getattr(unified_context, "session_id", "") or "default")
        turn_id = str(meta.get("turn_id") or "")
        initial_state = fresh_turn_state(
            user_message=str(getattr(unified_context, "user_message", "") or ""),
            session_id=session_id,
            turn_id=turn_id,
            language=str(getattr(unified_context, "language", "en") or "en"),
            requested_capability=capability_name,
            tutor_mode="tutor",
            max_tool_rounds=profile.max_tool_rounds,
            max_repair_rounds=profile.max_repair_rounds,
        )
        config = thread_config(
            f"{session_id}:{turn_id or capability_name}",
            configurable_extras={
                "capability": capability,
                "unified_context": unified_context,
                "stream_bus": stream_bus,
            },
            recursion_limit=profile.recursion_limit,
        )
        return await self.get_graph().ainvoke(initial_state, config=config)

    async def invoke_agent_loop(
        self,
        *,
        host: Any,
        config: dict[str, int],
        session_id: str = "default",
        turn_id: str = "",
    ) -> dict[str, int]:
        """Execute the multi-round AgentLoop scheduler through the LangGraph Subgraph."""
        initial_state = fresh_loop_state(config)
        exploration = int(config.get("explorationBudget", 10))
        settlement = int(config.get("settlementBudget", 4))
        empty_budget = int(config.get("emptyRecoveryBudget", 3))
        recursion_limit = max(60, (exploration + settlement + empty_budget + 10) * 6)
        tid = f"loop:{session_id or 'default'}:{turn_id or uuid.uuid4().hex[:12]}"
        run_cfg = thread_config(
            tid,
            configurable_extras={"loop_host": host},
            recursion_limit=recursion_limit,
        )
        final_state = await self.get_agent_loop_graph().ainvoke(initial_state, config=run_cfg)
        return extract_loop_counters(final_state)

    async def invoke_stage_pipeline(
        self,
        *,
        pipeline_name: str,
        stage_order: list[str],
        handlers: dict[str, Any],
        session_id: str = "default",
        turn_id: str = "",
        start_stage: str | None = None,
        max_steps: int = 32,
    ) -> StagePipelineGraphState:
        """Execute a multi-stage sequential/cyclic pipeline through StagePipelineSubgraph."""
        initial_state = fresh_stage_pipeline_state(
            pipeline_name,
            stage_order,
            start_stage=start_stage,
            max_steps=max_steps,
        )
        recursion_limit = max(32, max(1, int(max_steps)) * 3 + 8)
        tid = f"stage:{pipeline_name}:{session_id or 'default'}:{turn_id or uuid.uuid4().hex[:12]}"
        run_cfg = thread_config(
            tid,
            configurable_extras={"stage_handlers": handlers},
            recursion_limit=recursion_limit,
        )
        return await self.get_stage_pipeline_graph().ainvoke(initial_state, config=run_cfg)

    async def invoke_labeled_loop(
        self,
        *,
        runner: Any,
        max_iterations: int,
        session_id: str = "default",
        turn_id: str = "",
        source: str = "agentic",
        stage: str = "",
    ) -> LabeledLoopGraphState:
        """Execute a label-driven agentic loop through LabeledLoopSubgraph."""
        initial_state = fresh_labeled_loop_state(max_iterations)
        recursion_limit = max(40, max(1, int(max_iterations)) * 3 + 12)
        tid = f"labeled:{source}:{stage or 'loop'}:{session_id or 'default'}:{turn_id or uuid.uuid4().hex[:12]}"
        run_cfg = thread_config(
            tid,
            configurable_extras={"labeled_runner": runner},
            recursion_limit=recursion_limit,
        )
        return await self.get_labeled_loop_graph().ainvoke(initial_state, config=run_cfg)


def get_agent_factory() -> DeepTutorAgentFactory:
    return DeepTutorAgentFactory.get_instance()


def get_deeptutor_graph() -> CompiledStateGraph:
    return DeepTutorAgentFactory.get_instance().get_graph()


def get_agent_loop_graph() -> CompiledStateGraph:
    return DeepTutorAgentFactory.get_instance().get_agent_loop_graph()


__all__ = [
    "ARCHITECTURE_TOPOLOGY",
    "DeepTutorAgentFactory",
    "get_agent_factory",
    "get_agent_loop_graph",
    "get_deeptutor_graph",
]
