"""Deep functional & edge-case tests for Pillars 2 & 3 (Senior Modes + 5 DeepAgents Patterns)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from deeptutor.agent import DeepTutorAgentFactory, get_agent_factory
from deeptutor.agent.curriculum import evaluate_tutor_rubric
from deeptutor.agent.memory import (
    LearnerMemoryStore,
    compact_conversation_history,
    create_memory_checkpointer,
    offload_large_tool_result,
)
from deeptutor.agent.tools import (
    CallBudgetGuard,
    CallLimitExceededError,
    RetryPolicy,
    ToolErrorPolicy,
    execute_tutor_tool,
    invoke_with_model_fallbacks,
    is_model_refusal,
    is_mutating_tool,
    run_with_retry,
)
from deeptutor.api.routers.system_design_tutor import router as sd_router


@pytest.fixture(autouse=True)
def _isolate_factory_and_memory(monkeypatch, tmp_path: Path):
    from deeptutor.services.llm import config as llm_config_module
    from deeptutor.services.llm.config import LLMConfig

    monkeypatch.setattr(
        llm_config_module,
        "get_llm_config",
        lambda: LLMConfig(model="", api_key="", base_url=""),
    )
    monkeypatch.setenv("DEEPTUTOR_LEARNER_MEMORY_DIR", str(tmp_path / "learner_memory"))
    monkeypatch.setenv("DEEPTUTOR_CHECKPOINT_DB", str(tmp_path / "checkpoints.sqlite"))
    DeepTutorAgentFactory.reset_instance()
    yield
    DeepTutorAgentFactory.reset_instance()


# ---------------------------------------------------------------------------
# Pillar 2: 6 Senior Dev Learning Modes
# ---------------------------------------------------------------------------


class TestSeniorLearningModes:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("mode", "expected_intent", "expected_skill"),
        [
            ("architect_lesson", "lecture_plan", "lecture_drafting"),
            ("mock_interview", "mock_interview", "mock_interview"),
            ("war_room", "war_room", "war_room"),
            ("code_review", "code_review", "code_review"),
            ("rfc_research", "rfc_research", "rfc_research"),
            ("visual_anatomy", "visual_anatomy", "visual_anatomy"),
        ],
    )
    async def test_all_six_senior_modes_route_and_emit_plan_and_rubric(
        self,
        mode: str,
        expected_intent: str,
        expected_skill: str,
    ) -> None:
        factory = get_agent_factory()
        res = await factory.invoke_tutor_turn(
            user_message=f"Huấn luyện chuyên sâu chế độ {mode} cho bài cache",
            session_id=f"sess-mode-{mode}",
            lesson_id="cache",
            mode=mode,
        )
        assert res["intent"] == expected_intent
        assert res["selected_skill"] == expected_skill
        assert res["final_answer"]
        assert res["gate_verdict"] == "approved"
        assert res["rubric_evaluation"]["score_100"] >= 70
        assert res["rubric_evaluation"]["band"] in {"Mid", "Senior", "Staff"}
        assert len(res["todos"]) == 3
        assert all(t["status"] == "completed" for t in res["todos"])

    def test_modes_rest_endpoint_returns_six_modes(self) -> None:
        app = FastAPI()
        app.include_router(sd_router, prefix="/api/system-design-tutor")
        client = TestClient(app)

        resp = client.get("/api/system-design-tutor/modes")
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 6
        ids = [m["id"] for m in body["modes"]]
        assert ids == [
            "architect_lesson",
            "mock_interview",
            "war_room",
            "code_review",
            "rfc_research",
            "visual_anatomy",
        ]


# ---------------------------------------------------------------------------
# Pillar 3.1: Context Engineering & Compaction
# ---------------------------------------------------------------------------


class TestContextEngineeringCompaction:
    def test_offload_large_tool_result_preserves_small_and_offloads_large(self, tmp_path: Path) -> None:
        small_payload = {"qps": 1200}
        kept, meta_small = offload_large_tool_result(
            "simulate_system",
            small_payload,
            session_id="s1",
            threshold_tokens=500,
            store_dir=tmp_path,
        )
        assert meta_small["offloaded"] is False
        assert kept == small_payload

        big_text = "\n".join(f"line {i}: p99 latency telemetry trace payload" for i in range(400))
        pointer, meta_big = offload_large_tool_result(
            "simulate_system",
            big_text,
            session_id="s1",
            threshold_tokens=200,
            store_dir=tmp_path,
            preview_lines=10,
        )
        assert meta_big["offloaded"] is True
        assert meta_big["saved_tokens"] > 0
        assert pointer["offloaded"] is True
        assert len(pointer["preview"].splitlines()) == 10
        assert Path(pointer["artifact_ref"]).exists()

    def test_compact_conversation_history_triggers_at_85_percent_budget(self, tmp_path: Path) -> None:
        long_history = [
            {
                "role": "user" if i % 2 == 0 else "assistant",
                "content": f"Turn {i}: " + ("cache stampede analysis with 50k QPS and p99 120ms " * 12),
            }
            for i in range(20)
        ]
        recent, summary, meta = compact_conversation_history(
            long_history,
            max_context_tokens=800,
            compaction_ratio=0.85,
            keep_recent=4,
            session_id="sess-compact",
            store_dir=tmp_path,
        )
        assert meta["compacted"] is True
        assert len(recent) == 4
        assert meta["compacted_messages"] == 16
        assert meta["saved_tokens"] > 0
        assert "[Compacted Session Summary" in summary
        assert meta["transcript_ref"] and Path(meta["transcript_ref"]).exists()

    @pytest.mark.asyncio
    async def test_langgraph_turn_records_compaction_telemetry(self) -> None:
        factory = get_agent_factory()
        long_history = [
            {
                "role": "user" if i % 2 == 0 else "assistant",
                "content": f"Message {i}: " + ("system design capacity napkin math 10M DAU " * 15),
            }
            for i in range(16)
        ]
        res = await factory.invoke_tutor_turn(
            user_message="Tóm tắt nút thắt lớn nhất từ thảo luận nãy giờ",
            session_id="sess-compact-e2e",
            lesson_id="cache",
            history=long_history,
            max_context_tokens=600,
        )
        assert res["context_compaction"]["compacted"] is True
        assert res["context_compaction"]["saved_tokens"] > 0


# ---------------------------------------------------------------------------
# Pillar 3.2: Todo-List & Subagent Streaming
# ---------------------------------------------------------------------------


class TestTodosAndSubagentStreaming:
    @pytest.mark.asyncio
    async def test_write_todos_tool_is_mutating_and_normalizes_items(self) -> None:
        assert is_mutating_tool("write_todos") is True
        env = await execute_tutor_tool(
            "write_todos",
            {
                "todos": [
                    {"content": "Step 1: Measure QPS", "status": "completed"},
                    {"content": "Step 2: Add circuit breaker", "status": "in_progress"},
                    {"content": "Step 3: Invalid status fallback", "status": "bogus"},
                ]
            },
        )
        assert env["ok"] is True
        todos = env["data"]["todos"]
        assert len(todos) == 3
        assert todos[0]["status"] == "completed"
        assert todos[1]["status"] == "in_progress"
        assert todos[2]["status"] == "pending"

    def test_sse_stream_emits_todos_subagents_and_rubric_events(self) -> None:
        app = FastAPI()
        app.include_router(sd_router, prefix="/api/system-design-tutor")
        client = TestClient(app)

        with client.stream(
            "POST",
            "/api/system-design-tutor/chat/stream",
            json={
                "message": "Mở phiên War-Room SEV-1: p99 tăng lên 4s do connection pool exhaustion",
                "lesson_id": "cache",
                "mode": "war_room",
                "session_id": "sess-sse-deepagents",
            },
        ) as resp:
            assert resp.status_code == 200
            raw_stream = "".join(resp.iter_text())

        assert "event: data-todos-update" in raw_stream
        assert "event: data-subagent-update" in raw_stream
        assert "event: data-rubric-eval" in raw_stream
        assert "event: data-done" in raw_stream


# ---------------------------------------------------------------------------
# Pillar 3.3: Human-in-the-Loop LangGraph interrupt() / Command(resume=...)
# ---------------------------------------------------------------------------


class TestHumanInTheLoopInterrupt:
    @pytest.mark.asyncio
    async def test_hitl_interrupt_approve_edit_and_reject_paths(self) -> None:
        factory = DeepTutorAgentFactory(checkpointer=create_memory_checkpointer())

        # 1) APPROVE path
        paused = await factory.invoke_tutor_turn(
            user_message="Mở bài caching giúp mình",
            session_id="hitl-approve",
            lesson_id="napkin",
            interrupt_on={"open_lesson": True},
        )
        assert paused["terminal_outcome"] == "awaiting_approval"
        assert paused["pending_interrupt"] is not None
        assert paused["pending_interrupt"]["action_requests"][0]["name"] == "open_lesson"
        assert paused["pending_interrupt"]["action_requests"][0]["args"]["id"] == "cache"

        resumed = await factory.resume_tutor_turn(
            session_id="hitl-approve",
            decisions=[{"type": "approve"}],
            interrupt_on={"open_lesson": True},
        )
        assert resumed["pending_interrupt"] is None
        assert any(a.get("lesson_id") == "cache" for a in resumed["ui_actions"])
        assert "quality_gate" in resumed["node_trace"]

        # 2) EDIT path — reviewer redirects open_lesson from 'cache' to 'queue'
        paused_edit = await factory.invoke_tutor_turn(
            user_message="Mở bài caching giúp mình",
            session_id="hitl-edit",
            lesson_id="napkin",
            interrupt_on={"open_lesson": {"allowed_decisions": ["approve", "edit", "reject"]}},
        )
        assert paused_edit["terminal_outcome"] == "awaiting_approval"
        resumed_edit = await factory.resume_tutor_turn(
            session_id="hitl-edit",
            decisions=[
                {
                    "type": "edit",
                    "edited_action": {"name": "open_lesson", "args": {"id": "queue"}},
                }
            ],
            interrupt_on={"open_lesson": True},
        )
        assert any(a.get("lesson_id") == "queue" for a in resumed_edit["ui_actions"])

        # 3) REJECT path — tool is skipped and rejection message returned cleanly
        paused_reject = await factory.invoke_tutor_turn(
            user_message="Mở bài caching giúp mình",
            session_id="hitl-reject",
            lesson_id="napkin",
            interrupt_on={"open_lesson": True},
        )
        assert paused_reject["terminal_outcome"] == "awaiting_approval"
        resumed_reject = await factory.resume_tutor_turn(
            session_id="hitl-reject",
            decisions=[{"type": "reject", "message": "Stay on current lesson."}],
            interrupt_on={"open_lesson": True},
        )
        assert resumed_reject["ui_actions"] == []
        assert any(
            not r.get("ok") and "Stay on current lesson" in str(r.get("error"))
            for r in resumed_reject["tool_results"]
        )

        # 4) Conditional `when` predicate returning False does NOT interrupt
        no_pause = await factory.invoke_tutor_turn(
            user_message="Mở bài caching giúp mình",
            session_id="hitl-cond-skip",
            lesson_id="napkin",
            interrupt_on={
                "open_lesson": {
                    "allowed_decisions": ["approve", "reject"],
                    "when": lambda req: req["args"].get("id") == "replica",
                }
            },
        )
        assert no_pause["pending_interrupt"] is None
        assert any(a.get("lesson_id") == "cache" for a in no_pause["ui_actions"])

    def test_hitl_resume_rest_endpoint(self) -> None:
        app = FastAPI()
        app.include_router(sd_router, prefix="/api/system-design-tutor")
        client = TestClient(app)

        r1 = client.post(
            "/api/system-design-tutor/chat",
            json={
                "message": "Mở bài caching giúp mình",
                "lesson_id": "napkin",
                "session_id": "hitl-rest-1",
                "interrupt_on": {"open_lesson": True},
            },
        )
        assert r1.status_code == 200
        body1 = r1.json()
        assert body1["terminal_outcome"] == "awaiting_approval"
        assert body1["pending_interrupt"]["action_requests"][0]["name"] == "open_lesson"

        r2 = client.post(
            "/api/system-design-tutor/threads/hitl-rest-1/resume",
            json={
                "decisions": [{"type": "approve"}],
                "lesson_id": "napkin",
                "mode": "tutor",
            },
        )
        assert r2.status_code == 200
        body2 = r2.json()
        assert body2["pending_interrupt"] is None
        assert any(a.get("lesson_id") == "cache" for a in body2["ui_actions"])

        # Resuming an already-completed thread must return 409 Conflict
        r_again = client.post(
            "/api/system-design-tutor/threads/hitl-rest-1/resume",
            json={"decisions": [{"type": "approve"}], "lesson_id": "napkin", "mode": "tutor"},
        )
        assert r_again.status_code == 409

        # Resuming a nonexistent thread must return 404 Not Found
        r_missing = client.post(
            "/api/system-design-tutor/threads/does-not-exist/resume",
            json={"decisions": [{"type": "approve"}], "lesson_id": "napkin", "mode": "tutor"},
        )
        assert r_missing.status_code == 404

    def test_hitl_resume_rest_enforces_reject_edit_and_allowed_decisions_across_restart(self) -> None:
        app = FastAPI()
        app.include_router(sd_router, prefix="/api/system-design-tutor")
        client = TestClient(app)

        # 1) REJECT via REST after singleton reset (simulating process restart against SQLite)
        p_rej = client.post(
            "/api/system-design-tutor/chat",
            json={
                "message": "Mở bài caching giúp mình",
                "lesson_id": "napkin",
                "session_id": "hitl-rest-reject",
                "interrupt_on": {"open_lesson": True},
            },
        )
        assert p_rej.status_code == 200
        assert p_rej.json()["terminal_outcome"] == "awaiting_approval"

        DeepTutorAgentFactory.reset_instance()

        r_rej = client.post(
            "/api/system-design-tutor/threads/hitl-rest-reject/resume",
            json={
                "decisions": [{"type": "reject", "message": "Do not switch lesson."}],
                "lesson_id": "napkin",
                "mode": "tutor",
            },
        )
        assert r_rej.status_code == 200
        assert r_rej.json()["ui_actions"] == []

        # 2) EDIT via REST after singleton reset must execute edited args ('queue', not 'cache')
        p_edit = client.post(
            "/api/system-design-tutor/chat",
            json={
                "message": "Mở bài caching giúp mình",
                "lesson_id": "napkin",
                "session_id": "hitl-rest-edit",
                "interrupt_on": {"open_lesson": True},
            },
        )
        assert p_edit.status_code == 200
        assert p_edit.json()["terminal_outcome"] == "awaiting_approval"

        DeepTutorAgentFactory.reset_instance()

        r_edit = client.post(
            "/api/system-design-tutor/threads/hitl-rest-edit/resume",
            json={
                "decisions": [
                    {
                        "type": "edit",
                        "edited_action": {"name": "open_lesson", "args": {"id": "queue"}},
                    }
                ],
                "lesson_id": "napkin",
                "mode": "tutor",
            },
        )
        assert r_edit.status_code == 200
        assert any(a.get("lesson_id") == "queue" for a in r_edit.json()["ui_actions"])
        assert not any(a.get("lesson_id") == "cache" for a in r_edit.json()["ui_actions"])

        # 3) Disallowed decision ('edit' when only approve/reject allowed) must be blocked
        p_restrict = client.post(
            "/api/system-design-tutor/chat",
            json={
                "message": "Mở bài caching giúp mình",
                "lesson_id": "napkin",
                "session_id": "hitl-rest-restrict",
                "interrupt_on": {"open_lesson": {"allowed_decisions": ["approve", "reject"]}},
            },
        )
        assert p_restrict.status_code == 200
        r_restrict = client.post(
            "/api/system-design-tutor/threads/hitl-rest-restrict/resume",
            json={
                "decisions": [
                    {
                        "type": "edit",
                        "edited_action": {"name": "open_lesson", "args": {"id": "queue"}},
                    }
                ],
                "lesson_id": "napkin",
                "mode": "tutor",
            },
        )
        assert r_restrict.status_code == 200
        assert r_restrict.json()["ui_actions"] == []


# ---------------------------------------------------------------------------
# Pillar 3.4: Fault Tolerance & Tool Guardrails
# ---------------------------------------------------------------------------


class TestFaultToleranceGuardrails:
    @pytest.mark.asyncio
    async def test_retry_policy_retries_transient_but_not_value_error(self) -> None:
        flaky_attempts = 0

        async def _flaky() -> str:
            nonlocal flaky_attempts
            flaky_attempts += 1
            if flaky_attempts < 3:
                raise TimeoutError("transient timeout")
            return "recovered"

        val, used = await run_with_retry(
            _flaky,
            policy=RetryPolicy(max_retries=3, initial_delay=0.0),
        )
        assert val == "recovered"
        assert used == 3

        bad_attempts = 0

        async def _deterministic_fail() -> str:
            nonlocal bad_attempts
            bad_attempts += 1
            raise ValueError("bad input")

        with pytest.raises(ValueError, match="bad input"):
            await run_with_retry(
                _deterministic_fail,
                policy=RetryPolicy(max_retries=3, initial_delay=0.0),
            )
        assert bad_attempts == 1

    @pytest.mark.asyncio
    async def test_model_fallback_recovers_from_outage_and_refusal(self) -> None:
        assert is_model_refusal("I cannot fulfill this request.") is True
        assert is_model_refusal("Use cache-aside with singleflight to protect PostgreSQL.") is False

        async def _primary_refuses() -> str:
            return "I cannot fulfill this request."

        async def _secondary_outage() -> str:
            raise ConnectionError("provider 503")

        async def _tertiary_ok() -> str:
            return "Kết luận: dùng Redis cache-aside với TTL jitter 15%."

        text, meta = await invoke_with_model_fallbacks(
            [_primary_refuses, _secondary_outage, _tertiary_ok],
            retry_policy=RetryPolicy(max_retries=0, initial_delay=0.0),
            budget_guard=CallBudgetGuard(model_run_limit=5),
        )
        assert text and "cache-aside" in text
        assert meta["used_fallback"] is True
        assert meta["provider_index"] == 2
        assert len(meta["errors"]) == 2

    def test_call_budget_guard_and_tool_error_policy(self) -> None:
        guard = CallBudgetGuard(model_run_limit=1, tool_run_limit=2)
        assert guard.consume_model_call() == 1
        with pytest.raises(CallLimitExceededError):
            guard.consume_model_call()

        assert guard.consume_tool_call(2) == 2
        with pytest.raises(CallLimitExceededError):
            guard.consume_tool_call(1)

        policy = ToolErrorPolicy(propagate_unexpected=True)
        recoverable = policy.handle(ValueError("missing id"), tool_name="check_quiz")
        assert recoverable["ok"] is False
        assert recoverable["metadata"]["recoverable"] is True

        with pytest.raises(RuntimeError, match="boom"):
            policy.handle(RuntimeError("boom"), tool_name="check_quiz")


# ---------------------------------------------------------------------------
# Pillar 3.5: 100-Point Senior Rubric & Persistent Learner Memory
# ---------------------------------------------------------------------------


class TestRubricAndLearnerMemory:
    def test_rubric_evaluator_handles_empty_and_complete_senior_answers(self) -> None:
        empty = evaluate_tutor_rubric("", intent="war_room")
        assert empty.verdict == "failed"
        assert empty.score_100 == 0
        assert empty.band == "Junior"

        strong = evaluate_tutor_rubric(
            (
                "### Production War-Room SEV-1\n"
                "- Telemetry: p99 3200 ms, 5xx 15%, DB pool 100%.\n"
                "- Mitigation: enable circuit breaker and load shedding (429) to reduce blast radius.\n"
                "- Trade-off: drop low-priority traffic temporarily to protect checkout latency.\n"
                "- Verification: watch SLO dashboard and run postmortem action items."
            ),
            intent="war_room",
            lesson_title="Caching",
        )
        assert strong.verdict == "satisfied"
        assert strong.score_100 >= 85
        assert strong.band in {"Senior", "Staff"}

    @pytest.mark.asyncio
    async def test_user_scoped_learner_memory_persists_and_isolates_users(
        self, tmp_path: Path
    ) -> None:
        store = LearnerMemoryStore(base_dir=tmp_path / "mem")
        store.upsert_preference("alice", "stack", "Go + PostgreSQL")
        store.upsert_preference("bob", "stack", "Python + LangGraph")

        assert "Go + PostgreSQL" in store.load_prompt_summary("alice")
        assert "Python + LangGraph" not in store.load_prompt_summary("alice")
        assert "Python + LangGraph" in store.load_prompt_summary("bob")

        captured: dict[str, Any] = {}

        async def _capture_llm(*, system_prompt: str, messages: list[dict[str, str]]) -> str:
            captured["system_prompt"] = system_prompt
            return (
                "### Mục tiêu học\n- Ước lượng 10k QPS và trade-off latency.\n"
                "### Dàn ý theo phút\n- 0-45p phân tích failure mode timeout & retry.\n"
                "### Bài tập về nhà\n- Viết unit test + alert SLO."
            )

        factory = get_agent_factory()
        await factory.invoke_tutor_turn(
            user_message="Soạn bài học 45 phút về caching",
            session_id="mem-sess-alice",
            lesson_id="cache",
            mode="architect_lesson",
            user_id="alice",
            llm_callable=_capture_llm,
            memory_store=store,
        )
        assert "Go + PostgreSQL" in captured["system_prompt"]
        snapshot = store.get_snapshot("alice")
        assert len(snapshot["ledger"]["rubric_history"]) == 1
        assert snapshot["ledger"]["rubric_history"][0]["score_100"] >= 75

    def test_memory_rest_endpoints_get_and_put(self) -> None:
        app = FastAPI()
        app.include_router(sd_router, prefix="/api/system-design-tutor")
        client = TestClient(app)

        put_resp = client.put(
            "/api/system-design-tutor/memory/dev-01",
            json={"key": "target_role", "value": "Staff Distributed Systems Engineer"},
        )
        assert put_resp.status_code == 200
        assert put_resp.json()["ledger"]["preferences"]["target_role"] == "Staff Distributed Systems Engineer"

        get_resp = client.get("/api/system-design-tutor/memory/dev-01")
        assert get_resp.status_code == 200
        assert "Staff Distributed Systems Engineer" in get_resp.json()["profile_markdown"]
