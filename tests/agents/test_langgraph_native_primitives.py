"""Comprehensive tests for all 5 native LangGraph 1.2 primitives in DeepTutor.

Covers:
1. Native `astream(stream_mode=['updates', 'custom'], subgraphs=True, version='v2')`
   + `get_stream_writer()` custom events & subgraph namespace propagation (incl. HITL).
2. Mounted compiled subgraph (`workflow.add_node('tutor_pipeline', ...)`) with
   `draw_mermaid(xray=True)` full graph introspection and zero reducer duplication.
3. Native `RetryPolicy` (recovers transient `ConnectionError`, never retries `ValueError`)
   & `CachePolicy` (`__metadata__.cached == True` hits + automatic invalidation on memory write).
4. Native `Send()` Map-Reduce parallel fan-out executing multiple specialist branches
   concurrently with `specialist_findings` reducer merge.
5. Persistent `SqliteLangGraphStore(BaseStore)` conformance against `InMemoryStore`
   + cross-thread persistence + native LangGraph Time-Travel (`aget_state_history`,
   Replay from earlier `checkpoint_id`, Fork via `aupdate_state` + resume, and REST API).
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from langgraph.cache.memory import InMemoryCache
from langgraph.graph import END, START, StateGraph
from langgraph.store.memory import InMemoryStore
import pytest

from deeptutor.agent import DeepTutorAgentFactory, get_agent_factory
from deeptutor.agent.graph import DEFAULT_NODE_RETRY_POLICY
from deeptutor.agent.memory import (
    SqliteLangGraphStore,
    create_memory_checkpointer,
    create_memory_store,
    create_sqlite_store,
)
from deeptutor.api.routers.system_design_tutor import router as sd_router


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    from deeptutor.services.llm import config as llm_config_module
    from deeptutor.services.llm.config import LLMConfig

    monkeypatch.setattr(
        llm_config_module,
        "get_llm_config",
        lambda: LLMConfig(model="", api_key="", base_url=""),
    )
    monkeypatch.setenv("DEEPTUTOR_LANGGRAPH_CHECKPOINT_DB", str(tmp_path / "checkpoints.sqlite3"))
    monkeypatch.setenv("DEEPTUTOR_LANGGRAPH_STORE_DB", str(tmp_path / "store.sqlite3"))
    monkeypatch.setenv("DEEPTUTOR_LEARNER_MEMORY_DIR", str(tmp_path / "learner_memory"))
    DeepTutorAgentFactory.reset_instance()
    yield
    DeepTutorAgentFactory.reset_instance()


# ---------------------------------------------------------------------------
# 1. Native LangGraph Streaming (`astream` v2 + `get_stream_writer()`)
# ---------------------------------------------------------------------------


class TestNativeLangGraphStreaming:
    @pytest.mark.asyncio
    async def test_stream_tutor_turn_emits_updates_subgraph_ns_and_custom_events(self) -> None:
        factory = get_agent_factory()
        events = [
            ev
            async for ev in factory.stream_tutor_turn(
                user_message="Mở phiên War-Room SEV-1: DB connection pool exhaustion",
                session_id="native-stream-1",
                lesson_id="cache",
                mode="war_room",
            )
        ]

        names = [e["event"] for e in events]
        assert "data-thought-start" in names
        assert "data-node-update" in names
        assert "data-specialist-branch" in names
        assert "data-todos-update" in names
        assert "data-subagent-update" in names
        assert "data-rubric-eval" in names
        assert "data-gate-verdict" in names
        assert "data-text-delta" in names
        assert names[-1] == "data-done"

        # Verify subgraph namespaces (`tutor_pipeline:...`) propagated via subgraphs=True
        node_updates = [e["data"] for e in events if e["event"] == "data-node-update"]
        assert any(u["node"] == "supervisor" and u["ns"] == [] for u in node_updates)
        assert any(
            u["node"] == "grounding" and any(seg.startswith("tutor_pipeline:") for seg in u["ns"])
            for u in node_updates
        )
        assert any(
            u["node"] == "specialist_worker"
            and any(seg.startswith("tutor_pipeline:") for seg in u["ns"])
            for u in node_updates
        )
        done_payload = events[-1]["data"]
        assert done_payload["checkpoint_id"]
        assert len(done_payload["specialist_findings"]) == 2
        assert done_payload["node_trace"] == ["supervisor", "grounding", "tutor", "quality_gate"]

    @pytest.mark.asyncio
    async def test_stream_tutor_turn_surfaces_hitl_interrupt_cleanly(self) -> None:
        factory = DeepTutorAgentFactory(
            checkpointer=create_memory_checkpointer(),
            store=create_memory_store(),
        )
        events = [
            ev
            async for ev in factory.stream_tutor_turn(
                user_message="Mở bài caching giúp mình",
                session_id="native-stream-hitl",
                lesson_id="napkin",
                interrupt_on={"open_lesson": True},
            )
        ]
        names = [e["event"] for e in events]
        assert "data-interrupt" in names
        assert names[-1] == "data-done"
        done_payload = events[-1]["data"]
        assert done_payload["terminal_outcome"] == "awaiting_approval"
        assert done_payload["pending_interrupt"]["action_requests"][0]["name"] == "open_lesson"


# ---------------------------------------------------------------------------
# 2. Mounted Subgraphs + `draw_mermaid(xray=True)`
# ---------------------------------------------------------------------------


class TestMountedSubgraphsAndXray:
    def test_main_graph_mounts_tutor_pipeline_subgraph_and_renders_xray_mermaid(self) -> None:
        factory = get_agent_factory()
        topo = factory.describe_topology()

        assert topo["mounted_subgraphs"] == ["tutor_pipeline"]
        assert "tutor_pipeline" in topo["nodes"]
        assert "subgraph tutor_pipeline" in topo["mermaid_xray"]
        assert "grounding" in topo["mermaid_xray"]
        assert "specialist_worker" in topo["mermaid_xray"]
        assert "quality_gate" in topo["mermaid_xray"]
        assert "tutor_pipeline" in topo["mermaid_subgraphs"]
        # Backwards compatibility: top-level `mermaid` keys preserved
        assert set(topo["mermaid"]) == {"main", "agent_loop", "stage_pipeline", "labeled_loop"}


# ---------------------------------------------------------------------------
# 3. Native Node `RetryPolicy` & `CachePolicy`
# ---------------------------------------------------------------------------


class TestNativeRetryAndCachePolicies:
    @pytest.mark.asyncio
    async def test_retry_policy_recovers_transient_error_and_does_not_retry_value_error(self) -> None:
        attempts = {"transient": 0, "deterministic": 0}

        async def _flaky_specialist(*, spec: dict[str, Any], state: dict[str, Any]) -> str:
            if spec.get("id") == "sa-sre":
                attempts["transient"] += 1
                if attempts["transient"] < 2:
                    raise ConnectionError("transient telemetry timeout")
            return f"Recovered {spec.get('id')}"

        factory = DeepTutorAgentFactory(
            checkpointer=create_memory_checkpointer(),
            store=create_memory_store(),
            cache=InMemoryCache(),
        )
        res = await factory.invoke_tutor_turn(
            user_message="Sự cố SEV-1 database saturation",
            session_id="retry-ok-1",
            lesson_id="cache",
            mode="war_room",
            specialist_callable=_flaky_specialist,
        )
        assert attempts["transient"] == 2
        assert any("Recovered sa-sre" in f["summary"] for f in res["specialist_findings"])

        # Verify ValueError is NOT retried by DEFAULT_NODE_RETRY_POLICY
        async def _bad_node(_state: dict[str, Any]) -> dict[str, Any]:
            attempts["deterministic"] += 1
            raise ValueError("deterministic invalid schema")

        mini = (
            StateGraph(dict)
            .add_node("bad", _bad_node, retry_policy=DEFAULT_NODE_RETRY_POLICY)
            .add_edge(START, "bad")
            .add_edge("bad", END)
            .compile()
        )
        with pytest.raises(ValueError, match="deterministic invalid schema"):
            await mini.ainvoke({})
        assert attempts["deterministic"] == 1

    @pytest.mark.asyncio
    async def test_cache_policy_hits_on_identical_input_and_invalidates_on_memory_update(self) -> None:
        factory = DeepTutorAgentFactory(
            checkpointer=create_memory_checkpointer(),
            store=create_memory_store(),
            cache=InMemoryCache(),
        )

        # 1) First anonymous run populates cache for `grounding` and `specialist_worker`
        first_events = [
            ev
            async for ev in factory.stream_tutor_turn(
                user_message="Phân tích SEV-1 cache stampede 50k QPS",
                session_id="cache-hit-1",
                lesson_id="cache",
                mode="war_room",
            )
        ]
        first_updates = [e["data"] for e in first_events if e["event"] == "data-node-update"]
        assert any(u["node"] == "grounding" and u["cached"] is False for u in first_updates)
        assert any(u["node"] == "specialist_worker" and u["cached"] is False for u in first_updates)

        # 2) Second identical run hits CachePolicy (`cached == True`) while still emitting todos/subagents/specialist branches!
        second_events = [
            ev
            async for ev in factory.stream_tutor_turn(
                user_message="Phân tích SEV-1 cache stampede 50k QPS",
                session_id="cache-hit-2",
                lesson_id="cache",
                mode="war_room",
            )
        ]
        second_updates = [e["data"] for e in second_events if e["event"] == "data-node-update"]
        assert any(u["node"] == "grounding" and u["cached"] is True for u in second_updates)
        assert any(u["node"] == "specialist_worker" and u["cached"] is True for u in second_updates)
        assert any(e["event"] == "data-todos-update" for e in second_events)
        assert any(e["event"] == "data-subagent-update" for e in second_events)
        assert sum(1 for e in second_events if e["event"] == "data-specialist-branch") == 2

        # 3) InMemoryStore (`RevisionTrackingMemoryStore`) invalidates cache even when quality_gate didn't run (HITL pause)!
        await factory.store.aput(
            ("bob", "preferences"),
            "primary_stack",
            {"key": "primary_stack", "value": "Java + MySQL"},
        )
        await factory.invoke_tutor_turn(
            user_message="Mở bài caching giúp mình",
            session_id="cache-bob-1",
            lesson_id="napkin",
            user_id="bob",
            interrupt_on={"open_lesson": True},
        )
        await factory.store.aput(
            ("bob", "preferences"),
            "primary_stack",
            {"key": "primary_stack", "value": "Rust + ClickHouse"},
        )
        bob_events = [
            ev
            async for ev in factory.stream_tutor_turn(
                user_message="Mở bài caching giúp mình",
                session_id="cache-bob-2",
                lesson_id="napkin",
                user_id="bob",
            )
        ]
        bob_updates = [e["data"] for e in bob_events if e["event"] == "data-node-update"]
        assert any(u["node"] == "grounding" and u["cached"] is False for u in bob_updates)
        bob_state = await factory.get_graph().aget_state({"configurable": {"thread_id": "cache-bob-2"}})
        assert "Rust + ClickHouse" in bob_state.values["learner_memory_summary"]

    @pytest.mark.asyncio
    async def test_sqlite_cache_persistence_metadata_and_clean_teardown(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from deeptutor.agent.memory import describe_cache

        cache_db = tmp_path / "node_cache.sqlite3"
        monkeypatch.setenv("DEEPTUTOR_LANGGRAPH_CACHE_DB", str(cache_db))
        DeepTutorAgentFactory.reset_instance()

        factory = get_agent_factory()
        meta = describe_cache(factory.cache)
        assert meta["backend"] == "CloseableSqliteCache"
        assert meta["persistent"] is True
        assert meta["db_path"] == str(cache_db)

        await factory.invoke_tutor_turn(
            user_message="Phân tích SEV-1 Redis cluster split-brain",
            session_id="sql-cache-1",
            lesson_id="cache",
            mode="war_room",
        )
        events = [
            ev
            async for ev in factory.stream_tutor_turn(
                user_message="Phân tích SEV-1 Redis cluster split-brain",
                session_id="sql-cache-2",
                lesson_id="cache",
                mode="war_room",
            )
        ]
        cached_nodes = [
            e["data"]["node"]
            for e in events
            if e["event"] == "data-node-update" and e["data"].get("cached")
        ]
        assert "grounding" in cached_nodes
        assert cached_nodes.count("specialist_worker") == 2
        assert sum(1 for e in events if e["event"] == "data-specialist-branch") == 2

        # Clean teardown closes SQLite cache handle (no Windows WinError 32 file lock)
        DeepTutorAgentFactory.reset_instance()
        cache_db.unlink()
        assert not cache_db.exists()


# ---------------------------------------------------------------------------
# 4. Native `Send()` Map-Reduce Parallel Fan-out
# ---------------------------------------------------------------------------


class TestNativeSendMapReduce:
    @pytest.mark.asyncio
    async def test_senior_modes_fan_out_parallel_specialist_branches_via_send(self) -> None:
        active = 0
        peak_concurrency = 0

        async def _concurrent_specialist(*, spec: dict[str, Any], state: dict[str, Any]) -> str:
            nonlocal active, peak_concurrency
            active += 1
            peak_concurrency = max(peak_concurrency, active)
            await asyncio.sleep(0.03)
            active -= 1
            return f"Branch {spec['id']} analyzed {state.get('intent')}"

        factory = DeepTutorAgentFactory(
            checkpointer=create_memory_checkpointer(),
            store=create_memory_store(),
            cache=InMemoryCache(),
        )
        res = await factory.invoke_tutor_turn(
            user_message="Viết RFC so sánh 3 phương án rate limiter cho 100k QPS",
            session_id="send-parallel-1",
            lesson_id="limiter",
            mode="rfc_research",
            specialist_callable=_concurrent_specialist,
        )

        # Both `Send("specialist_worker", ...)` branches ran truly in parallel!
        assert peak_concurrency == 2
        findings = res["specialist_findings"]
        assert len(findings) == 2
        assert {f["id"] for f in findings} == {"sa-rfc", "sa-rollout"}
        assert {s["id"] for s in res["subagents"]} == {"sa-rfc", "sa-rollout"}
        assert all(s["status"] == "complete" for s in res["subagents"])


# ---------------------------------------------------------------------------
# 5. Native Persistent `BaseStore` + Time-Travel (History, Replay & Fork)
# ---------------------------------------------------------------------------


class TestSqliteBaseStoreConformance:
    @pytest.mark.asyncio
    async def test_sqlite_store_matches_in_memory_store_contract(self, tmp_path: Path) -> None:
        sql_store = create_sqlite_store(tmp_path / "conform.sqlite3")
        ref_store = InMemoryStore()
        try:
            for s in (sql_store, ref_store):
                await s.aput(("u1", "preferences"), "lang", {"key": "lang", "value": "Go", "tier": "senior"})
                await s.aput(("u1", "preferences"), "db", {"key": "db", "value": "Postgres", "tier": "senior"})
                await s.aput(("u1", "rubric_history"), "r1", {"topic": "Caching", "score_100": 92})
                await s.aput(("u2", "preferences"), "lang", {"key": "lang", "value": "Rust", "tier": "staff"})

                got = await s.aget(("u1", "preferences"), "lang")
                assert got is not None
                assert got.value["value"] == "Go"
                assert got.namespace == ("u1", "preferences")

                # Prefix search + filter
                u1_all = await s.asearch(("u1",), limit=20)
                assert len(u1_all) == 3

                filtered = await s.asearch(("u1", "preferences"), filter={"value": "Postgres"}, limit=10)
                assert len(filtered) == 1
                assert filtered[0].key == "db"

                # List namespaces with prefix & max_depth
                nss = await s.alist_namespaces(prefix=("u1",), max_depth=2)
                assert set(nss) == {("u1", "preferences"), ("u1", "rubric_history")}

                # Delete via adelete
                await s.adelete(("u1", "preferences"), "db")
                assert await s.aget(("u1", "preferences"), "db") is None

                # Comparison operators ($gt, $gte, $lt, $lte) & nested dict filter match InMemoryStore
                await s.aput(("u1", "metrics"), "m1", {"score": 10, "meta": {"env": "prod"}})
                await s.aput(("u1", "metrics"), "m2", {"score": 50, "meta": {"env": "staging"}})
                gt_hits = await s.asearch(("u1", "metrics"), filter={"score": {"$gt": 20}}, limit=10)
                assert [h.key for h in gt_hits] == ["m2"]
                lte_hits = await s.asearch(("u1", "metrics"), filter={"score": {"$lte": 10}}, limit=10)
                assert [h.key for h in lte_hits] == ["m1"]
                nested_hits = await s.asearch(
                    ("u1", "metrics"), filter={"meta": {"env": "prod"}}, limit=10
                )
                assert [h.key for h in nested_hits] == ["m1"]

            # Lexical query search on SqliteLangGraphStore (including 1-char non-matching query)
            q_hits = await sql_store.asearch(("u1",), query="Caching", limit=5)
            assert q_hits
            assert q_hits[0].key == "r1"
            assert (q_hits[0].score or 0) > 0
            miss_hits = await sql_store.asearch(("u1", "metrics"), query="z", limit=5)
            assert all((h.score or 0.0) == 0.0 for h in miss_hits)
            with pytest.raises(ValueError, match="Unsupported filter operator"):
                await sql_store.asearch(("u1", "metrics"), filter={"score": {"$bogus": 1}})
        finally:
            sql_store.close()

    @pytest.mark.asyncio
    async def test_cross_thread_memory_persists_across_threads_and_factory_restart(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        store_db = tmp_path / "cross_thread_store.sqlite3"
        monkeypatch.setenv("DEEPTUTOR_LANGGRAPH_STORE_DB", str(store_db))
        DeepTutorAgentFactory.reset_instance()

        factory = get_agent_factory()
        assert isinstance(factory.store, SqliteLangGraphStore)
        await factory.store.aput(
            ("dev-42", "preferences"),
            "target_role",
            {"key": "target_role", "value": "Staff Backend Engineer"},
        )

        # Thread 1 runs and persists rubric into BaseStore
        res1 = await factory.invoke_tutor_turn(
            user_message="Đánh giá thiết kế caching 50k QPS",
            session_id="thread-cross-1",
            lesson_id="cache",
            mode="rfc_research",
            user_id="dev-42",
        )
        assert "Staff Backend Engineer" in res1["learner_memory_summary"]

        # Simulate factory restart -> brand new thread_id still reads dev-42 memories from SQLite BaseStore!
        DeepTutorAgentFactory.reset_instance()
        factory2 = get_agent_factory()
        res2 = await factory2.invoke_tutor_turn(
            user_message="Phân tích rate limiter",
            session_id="thread-cross-2",
            lesson_id="limiter",
            mode="tutor",
            user_id="dev-42",
        )
        assert "Staff Backend Engineer" in res2["learner_memory_summary"]
        rubric_items = await factory2.store.asearch(("dev-42", "rubric_history"), limit=10)
        assert len(rubric_items) >= 2


class TestNativeTimeTravelReplayAndFork:
    @pytest.mark.asyncio
    async def test_time_travel_history_replay_and_fork_preserve_original_lineage(self) -> None:
        factory = get_agent_factory()
        tid = "time-travel-sess-1"

        turn = await factory.invoke_tutor_turn(
            user_message="Giải thích caching và cache stampede",
            session_id=tid,
            lesson_id="cache",
            mode="tutor",
        )
        assert turn["target_lesson_id"] == "cache"
        assert turn["checkpoint_id"]

        history = await factory.alist_thread_history(tid, limit=20)
        assert len(history) >= 3
        # Latest checkpoint is terminal; intermediate checkpoint has next == ['tutor_pipeline']
        assert history[0]["replayable"] is False
        before_pipeline = next(h for h in history if h["next"] == ["tutor_pipeline"])
        assert before_pipeline["replayable"] is True

        # 1) Replay from before tutor_pipeline
        replayed = await factory.replay_tutor_checkpoint(
            session_id=tid,
            checkpoint_id=before_pipeline["checkpoint_id"],
        )
        assert replayed["source_checkpoint_id"] == before_pipeline["checkpoint_id"]
        assert replayed["new_checkpoint_id"]
        assert replayed["new_checkpoint_id"] != turn["checkpoint_id"]
        assert replayed["state"]["target_lesson_id"] == "cache"

        # 2) Replay from terminal checkpoint raises ValueError
        with pytest.raises(ValueError, match="terminal"):
            await factory.replay_tutor_checkpoint(
                session_id=tid,
                checkpoint_id=history[0]["checkpoint_id"],
            )

        # 3) Fork from before tutor_pipeline with modified lesson_id & user_message
        forked = await factory.fork_tutor_checkpoint(
            session_id=tid,
            checkpoint_id=before_pipeline["checkpoint_id"],
            values={
                "target_lesson_id": "queue",
                "user_message": "Giải thích message queue backpressure",
            },
            resume=True,
        )
        assert forked["fork_checkpoint_id"]
        assert forked["state"]["target_lesson_id"] == "queue"
        assert "queue" in forked["state"]["lesson_dossier"].get("lesson_id", "")

        # 4) Fork from terminal checkpoint automatically rewinds cleanly via __start__
        forked_end = await factory.fork_tutor_checkpoint(
            session_id=tid,
            checkpoint_id=history[0]["checkpoint_id"],
            values={
                "user_message": "Mở phiên War-Room SEV-1 về replication lag",
                "tutor_mode": "war_room",
            },
            resume=True,
        )
        assert forked_end["state"]["intent"] == "war_room"
        assert forked_end["state"]["node_trace"] == ["supervisor", "grounding", "tutor", "quality_gate"]

        # History grew monotonically (original checkpoints preserved!)
        after_history = await factory.alist_thread_history(tid, limit=50)
        assert len(after_history) > len(history)

    @pytest.mark.asyncio
    async def test_fork_edge_cases_intermediate_mode_change_lesson_sync_hitl_and_step_minus_one(
        self,
    ) -> None:
        factory = get_agent_factory()

        # Case A: Forking intermediate checkpoint (next=['tutor_pipeline']) with changed tutor_mode re-runs supervisor
        tid_mid = "tt-edge-mid"
        await factory.invoke_tutor_turn(
            user_message="Giải thích caching cơ bản",
            session_id=tid_mid,
            lesson_id="cache",
            mode="tutor",
        )
        hist_mid = await factory.alist_thread_history(tid_mid, limit=20)
        before_pipe = next(h for h in hist_mid if h["next"] == ["tutor_pipeline"])
        fork_mid = await factory.fork_tutor_checkpoint(
            session_id=tid_mid,
            checkpoint_id=before_pipe["checkpoint_id"],
            values={"tutor_mode": "war_room", "user_message": "Mở phiên War-Room SEV-1"},
            resume=True,
        )
        assert fork_mid["state"]["intent"] == "war_room"
        assert len(fork_mid["state"]["specialist_findings"]) == 2

        # Case B: Forking terminal checkpoint with UI payload (user_message + tutor_mode + target_lesson_id)
        # synchronizes lesson_id so supervisor_node does NOT revert target_lesson_id back to old lesson!
        fork_lesson = await factory.fork_tutor_checkpoint(
            session_id=tid_mid,
            checkpoint_id=hist_mid[0]["checkpoint_id"],
            values={
                "user_message": "Giải thích vấn đề này",
                "tutor_mode": "tutor",
                "target_lesson_id": "queue",
            },
            resume=True,
        )
        assert fork_lesson["state"]["target_lesson_id"] == "queue"

        # Case C: Forking step -1 (next=['__start__']) does NOT crash with InvalidUpdateError
        step_neg1 = next(h for h in hist_mid if h["next"] == ["__start__"])
        fork_neg1 = await factory.fork_tutor_checkpoint(
            session_id=tid_mid,
            checkpoint_id=step_neg1["checkpoint_id"],
            values={"user_message": "Phân tích hàng đợi message queue", "tutor_mode": "rfc_research"},
            resume=True,
        )
        assert fork_neg1["state"]["intent"] == "rfc_research"
        assert fork_neg1["state"]["node_trace"] == [
            "supervisor",
            "grounding",
            "tutor",
            "quality_gate",
        ]

        # Case D: Forking a paused HITL interrupt checkpoint re-runs supervisor & clears stale pending_tool_calls
        tid_hitl = "tt-edge-hitl"
        paused = await factory.invoke_tutor_turn(
            user_message="Mở bài caching giúp mình",
            session_id=tid_hitl,
            lesson_id="napkin",
            interrupt_on={"open_lesson": True},
        )
        assert paused["terminal_outcome"] == "awaiting_approval"
        hist_hitl = await factory.alist_thread_history(tid_hitl, limit=20)
        fork_hitl = await factory.fork_tutor_checkpoint(
            session_id=tid_hitl,
            checkpoint_id=hist_hitl[0]["checkpoint_id"],
            values={
                "user_message": "Giải thích token bucket",
                "tutor_mode": "tutor",
                "target_lesson_id": "limiter",
            },
            resume=True,
        )
        assert fork_hitl["state"]["intent"] == "tutor_qa"
        assert fork_hitl["state"]["target_lesson_id"] == "limiter"
        assert fork_hitl["state"]["ui_actions"] == []

    def test_time_travel_and_store_rest_endpoints(self) -> None:
        app = FastAPI()
        app.include_router(sd_router, prefix="/api/system-design-tutor")
        client = TestClient(app)

        # Put learner preference -> synced to both LearnerMemoryStore and LangGraph BaseStore
        mem_put = client.put(
            "/api/system-design-tutor/memory/senior-user-1",
            json={"key": "focus", "value": "Distributed Transactions"},
        )
        assert mem_put.status_code == 200
        assert any(it["key"] == "focus" for it in mem_put.json()["store_items"])

        # Create thread
        chat = client.post(
            "/api/system-design-tutor/chat",
            json={
                "message": "Giải thích consistent hashing",
                "lesson_id": "shard",
                "session_id": "tt-rest-1",
                "user_id": "senior-user-1",
            },
        )
        assert chat.status_code == 200
        assert chat.json()["checkpoint_id"]

        # Inspect checkpoint history
        state_res = client.get("/api/system-design-tutor/threads/tt-rest-1/state")
        assert state_res.status_code == 200
        hist = state_res.json()["history"]
        replayable = next(h for h in hist if h["replayable"])
        terminal = hist[0]

        # Replay replayable checkpoint -> 200
        rep = client.post(
            "/api/system-design-tutor/threads/tt-rest-1/replay",
            json={"checkpoint_id": replayable["checkpoint_id"], "lesson_id": "shard"},
        )
        assert rep.status_code == 200
        assert rep.json()["action"] == "replay"
        assert rep.json()["turn"]["reply"]

        # Replay terminal checkpoint -> 409
        bad_rep = client.post(
            "/api/system-design-tutor/threads/tt-rest-1/replay",
            json={"checkpoint_id": terminal["checkpoint_id"], "lesson_id": "shard"},
        )
        assert bad_rep.status_code == 409

        # Replay nonexistent checkpoint -> 404
        missing_rep = client.post(
            "/api/system-design-tutor/threads/tt-rest-1/replay",
            json={"checkpoint_id": "does-not-exist", "lesson_id": "shard"},
        )
        assert missing_rep.status_code == 404

        # Fork with edited message & mode -> 200
        fork = client.post(
            "/api/system-design-tutor/threads/tt-rest-1/fork",
            json={
                "checkpoint_id": terminal["checkpoint_id"],
                "values": {
                    "user_message": "Soạn bài giảng 45 phút về caching",
                    "tutor_mode": "architect_lesson",
                },
                "resume": True,
            },
        )
        assert fork.status_code == 200
        fork_body = fork.json()
        assert fork_body["action"] == "fork"
        assert fork_body["fork_checkpoint_id"]
        assert fork_body["turn"]["intent"] == "lecture_plan"

        # Fork with disallowed key -> 422
        bad_fork = client.post(
            "/api/system-design-tutor/threads/tt-rest-1/fork",
            json={
                "checkpoint_id": terminal["checkpoint_id"],
                "values": {"error": "injected"},
            },
        )
        assert bad_fork.status_code == 422

        # Health reports store, cache & mounted_subgraphs
        health = client.get("/api/system-design-tutor/health")
        assert health.status_code == 200
        h_body = health.json()
        assert h_body["store"]["backend"] == "SqliteLangGraphStore"
        assert h_body["cache"]["backend"] == "InMemoryCache"
        assert h_body["mounted_subgraphs"] == ["tutor_pipeline"]
