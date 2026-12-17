"""Deep functional tests for the LangGraph 5-Layer DAG & System Design Tutor."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from deeptutor.agent import DeepTutorAgentFactory, get_agent_factory
from deeptutor.agent.curriculum import (
    LESSONS,
    audit_tutor_response,
    find_lesson_by_query,
    grade_quiz,
    run_simulator,
)
from deeptutor.agent.tools import execute_tool_batch
from deeptutor.api.routers.system_design_tutor import router as sd_router
from deeptutor.capabilities.system_design_tutor import SystemDesignTutorCapability
from deeptutor.core.context import UnifiedContext
from deeptutor.core.stream import StreamEventType
from deeptutor.runtime.orchestrator import ChatOrchestrator


@pytest.fixture(autouse=True)
def _reset_factory(monkeypatch):
    from deeptutor.services.llm import config as llm_config_module
    from deeptutor.services.llm.config import LLMConfig

    # Prevent offline unit tests from making real outbound HTTPS calls against
    # conftest.py's fake OpenAI config (`sk-test`). Tests that exercise the live
    # LLM path patch `get_llm_config` explicitly inside the test body.
    monkeypatch.setattr(
        llm_config_module,
        "get_llm_config",
        lambda: LLMConfig(model="", api_key="", base_url=""),
    )
    DeepTutorAgentFactory.reset_instance()
    yield
    DeepTutorAgentFactory.reset_instance()


# ---------------------------------------------------------------------------
# Layer 1: Curriculum & Deterministic Simulators
# ---------------------------------------------------------------------------


class TestCurriculumAndSimulators:
    def test_thirteen_lessons_with_unique_ids_and_valid_quizzes(self) -> None:
        assert len(LESSONS) == 13
        ids = [lesson.id for lesson in LESSONS]
        assert len(set(ids)) == 13
        for lesson in LESSONS:
            assert 0 <= lesson.quiz.answer_index < len(lesson.quiz.options)
            assert lesson.chips

    def test_grade_quiz_correct_wrong_and_boundary_errors(self) -> None:
        ok = grade_quiz("napkin", 1)
        assert ok.is_correct is True
        assert ok.correct_index == 1

        wrong = grade_quiz("napkin", 0)
        assert wrong.is_correct is False

        with pytest.raises(ValueError, match="Unknown lesson_id"):
            grade_quiz("nonexistent", 0)

        with pytest.raises(ValueError, match="out of range"):
            grade_quiz("napkin", 99)

    @pytest.mark.parametrize("sim_type", ["napkin", "cache", "queue", "limiter", "replica", "rag", "multi"])
    def test_all_deterministic_simulators_run(self, sim_type: str) -> None:
        out = run_simulator(sim_type)
        assert out["simulator"] == sim_type

    def test_napkin_math_exact_values(self) -> None:
        res = run_simulator("napkin", {"dau": 10_000_000, "req_per_user": 20, "write_ratio_pct": 10})
        assert 2300 <= res["qps_avg"] <= 2320
        assert res["qps_peak"] == round(res["qps_avg"] * 3, 2) or abs(res["qps_peak"] - res["qps_avg"] * 3) < 0.05

    def test_unknown_simulator_raises(self) -> None:
        with pytest.raises(ValueError, match="Unknown simulator"):
            run_simulator("quantum_magic")

    def test_vietnamese_d_bar_and_word_boundary_query_matching(self) -> None:
        assert find_lesson_by_query("Mở bài độ trễ").id == "latency"
        assert find_lesson_by_query("Mở bài hàng đợi").id == "queue"
        assert find_lesson_by_query("điều phối agent").id == "multi"
        # Short ids ('rag', 'lb') must not false-match inside 'storage' or 'fallback'.
        assert find_lesson_by_query("Ước lượng storage QPS").id == "napkin"
        assert find_lesson_by_query("fallback strategy") is None
        assert find_lesson_by_query("Mở bài lb").id == "lb"
        assert find_lesson_by_query("Mở bài rag").id == "rag"


# ---------------------------------------------------------------------------
# Layer 2: Read-Pool / Write-Barrier Tool Executor
# ---------------------------------------------------------------------------


class TestToolBarrier:
    @pytest.mark.asyncio
    async def test_reads_run_concurrently_and_mutating_tools_serialize_in_order(self) -> None:
        timeline: list[str] = []

        async def _executor(name: str, args: dict) -> dict:
            timeline.append(f"start:{name}:{args['id']}")
            await asyncio.sleep(0.02 if name == "lookup_lesson" else 0.005)
            timeline.append(f"end:{name}:{args['id']}")
            return {"ok": True, "name": name, "id": args["id"]}

        calls = [
            {"name": "lookup_lesson", "arguments": {"id": "r1"}},
            {"name": "lookup_lesson", "arguments": {"id": "r2"}},
            {"name": "open_lesson", "arguments": {"id": "w1"}},
            {"name": "lookup_lesson", "arguments": {"id": "r3"}},
        ]
        results = await execute_tool_batch(calls, _executor)
        assert [r["id"] for r in results] == ["r1", "r2", "w1", "r3"]
        # Both reads started before either finished; mutating write started only after both reads ended.
        assert timeline.index("start:lookup_lesson:r2") < timeline.index("end:lookup_lesson:r1")
        assert timeline.index("end:lookup_lesson:r1") < timeline.index("start:open_lesson:w1")
        assert timeline.index("end:open_lesson:w1") < timeline.index("start:lookup_lesson:r3")


# ---------------------------------------------------------------------------
# Layer 3 + Layer 4: LangGraph StateGraph Execution & Bounded Repair
# ---------------------------------------------------------------------------


class TestLangGraphTutorExecution:
    @pytest.mark.asyncio
    async def test_grounded_fallback_lecture_plan_and_mock_interview(self) -> None:
        factory = get_agent_factory()

        lecture = await factory.invoke_tutor_turn(
            user_message="Soạn bài giảng 45 phút cho bài này",
            session_id="sess-lecture",
            lesson_id="cache",
            mode="lecture_plan",
        )
        assert lecture["intent"] == "lecture_plan"
        assert "Mục tiêu học" in lecture["final_answer"]
        assert "Dàn ý theo phút" in lecture["final_answer"]
        assert lecture["node_trace"] == ["supervisor", "grounding", "tutor", "quality_gate"]
        assert lecture["gate_verdict"] == "approved"

        interview = await factory.invoke_tutor_turn(
            user_message="Phỏng vấn thử tôi về bài này",
            session_id="sess-interview",
            lesson_id="lb",
            mode="mock_interview",
        )
        assert interview["intent"] == "mock_interview"
        assert "?" in interview["final_answer"]
        assert interview["gate_verdict"] == "approved"

    @pytest.mark.asyncio
    async def test_open_lesson_tool_emits_ui_action(self) -> None:
        factory = get_agent_factory()
        result = await factory.invoke_tutor_turn(
            user_message="Mở bài caching giúp mình",
            session_id="sess-nav",
            lesson_id="napkin",
        )
        assert result["intent"] == "open_lesson"
        assert result["target_lesson_id"] == "cache"
        assert "tools" in result["node_trace"]
        assert any(
            action.get("type") == "open_lesson" and action.get("lesson_id") == "cache"
            for action in result["ui_actions"]
        )

    @pytest.mark.asyncio
    async def test_quality_gate_strips_emoji_and_bounds_llm_repair_to_one_round(self) -> None:
        calls = 0

        async def _flaky_llm(*, system_prompt: str, messages: list[dict[str, str]]) -> str:
            nonlocal calls
            calls += 1
            if calls == 1:
                # Missing lecture-plan headings AND contains forbidden emoji
                return "Chào bạn 🚀 Đây là tóm tắt ngắn về Redis."
            return (
                "### Mục tiêu học\n- Hiểu cache hit ratio.\n"
                "### Dàn ý theo phút\n- 0-45p.\n"
                "### Bài tập về nhà\n- Tính QPS khi hit 99%."
            )

        factory = get_agent_factory()
        result = await factory.invoke_tutor_turn(
            user_message="Soạn bài giảng 45 phút",
            session_id="sess-repair",
            lesson_id="cache",
            mode="lecture_plan",
            llm_callable=_flaky_llm,
        )
        assert calls == 2
        assert "🚀" not in result["final_answer"]
        assert result["node_trace"] == [
            "supervisor",
            "grounding",
            "tutor",
            "quality_gate",
            "tutor",
            "quality_gate",
        ]
        assert result["gate_verdict"] == "approved"

    @pytest.mark.asyncio
    async def test_quality_gate_never_infinite_loops_when_llm_keeps_failing(self) -> None:
        calls = 0

        async def _always_incomplete(*, system_prompt: str, messages: list[dict[str, str]]) -> str:
            nonlocal calls
            calls += 1
            return "Chỉ có một câu ngắn không có tiêu đề."

        factory = get_agent_factory()
        result = await factory.invoke_tutor_turn(
            user_message="Soạn bài giảng 45 phút",
            session_id="sess-bounded",
            lesson_id="rag",
            mode="lecture_plan",
            llm_callable=_always_incomplete,
        )
        # Initial call + max 1 repair pass = exactly 2 calls.
        assert calls == 2
        assert result["final_answer"]
        assert result["gate_verdict"] == "failed"

    @pytest.mark.asyncio
    async def test_multi_turn_same_session_does_not_bleed_ui_actions_or_trace(self) -> None:
        factory = get_agent_factory()

        turn1 = await factory.invoke_tutor_turn(
            user_message="Mở bài độ trễ",
            session_id="sess-multi-turn",
            lesson_id="napkin",
        )
        assert turn1["intent"] == "open_lesson"
        assert turn1["target_lesson_id"] == "latency"
        assert len(turn1["ui_actions"]) == 1
        assert turn1["ui_actions"][0]["lesson_id"] == "latency"
        assert turn1["node_trace"] == ["supervisor", "grounding", "tools", "tutor", "quality_gate"]

        turn2 = await factory.invoke_tutor_turn(
            user_message="RAG hoạt động thế nào?",
            session_id="sess-multi-turn",
            lesson_id="rag",
        )
        assert turn2["intent"] == "tutor_qa"
        assert turn2["target_lesson_id"] == "rag"
        assert turn2["ui_actions"] == []
        assert turn2["tool_results"] == []
        assert turn2["node_trace"] == ["supervisor", "grounding", "tutor", "quality_gate"]

    @pytest.mark.asyncio
    async def test_lecture_plan_targeting_explicit_topic(self) -> None:
        factory = get_agent_factory()
        result = await factory.invoke_tutor_turn(
            user_message="Soạn bài giảng 45 phút về caching",
            session_id="sess-topic-lecture",
            lesson_id="napkin",
            mode="lecture_plan",
        )
        assert result["intent"] == "lecture_plan"
        assert result["target_lesson_id"] == "cache"
        assert "Caching" in result["final_answer"]

    @pytest.mark.asyncio
    async def test_tool_barrier_isolates_read_exceptions(self) -> None:
        async def _flaky_executor(name: str, args: dict) -> dict:
            if args.get("boom"):
                raise RuntimeError("boom")
            return {"ok": True, "id": args["id"]}

        out = await execute_tool_batch(
            [
                {"name": "lookup_lesson", "arguments": {"id": "ok1"}},
                {"name": "lookup_lesson", "arguments": {"id": "bad", "boom": True}},
                {"name": "lookup_lesson", "arguments": {"id": "ok2"}},
            ],
            _flaky_executor,
        )
        assert out[0]["ok"] is True
        assert out[1]["ok"] is False
        assert "boom" in str(out[1]["error"])
        assert out[2]["ok"] is True

    def test_audit_tutor_response_strips_emoji_and_flags_empty(self) -> None:
        cleaned, verdict, findings = audit_tutor_response("Kết luận 🔥: dùng cache-aside.")
        assert "🔥" not in cleaned
        assert verdict == "repaired"
        assert any(f.code == "forbidden_emoji_stripped" for f in findings)

        _, empty_verdict, empty_findings = audit_tutor_response("   ")
        assert empty_verdict == "failed"
        assert any(f.code == "empty_response" for f in empty_findings)


# ---------------------------------------------------------------------------
# End-to-end: ChatOrchestrator -> LangGraph -> SystemDesignTutorCapability
# ---------------------------------------------------------------------------


class TestOrchestratorCapabilityIntegration:
    @pytest.mark.asyncio
    async def test_system_design_tutor_capability_runs_via_orchestrator(self) -> None:
        mock_bus = MagicMock()
        mock_bus.publish = AsyncMock()
        cap_reg = MagicMock()
        cap = SystemDesignTutorCapability()
        cap_reg.get = lambda name: cap if name == "system_design_tutor" else None
        cap_reg.list_capabilities = lambda: ["system_design_tutor"]

        tool_reg = MagicMock()
        tool_reg.list_tools = MagicMock(return_value=[])
        orch = ChatOrchestrator.__new__(ChatOrchestrator)
        orch._cap_registry = cap_reg
        orch._tool_registry = tool_reg

        ctx = UnifiedContext(
            user_message="Giải thích RAG pipeline và hybrid search",
            active_capability="system_design_tutor",
            config_overrides={"lesson_id": "rag", "mode": "tutor"},
            language="vi",
        )
        with patch("deeptutor.runtime.orchestrator.get_event_bus", return_value=mock_bus):
            events = [ev async for ev in orch.handle(ctx)]

        types = [e.type for e in events]
        assert StreamEventType.SESSION in types
        assert StreamEventType.CONTENT in types
        assert StreamEventType.RESULT in types
        assert StreamEventType.DONE in types
        assert ctx.capability_output.agent_output


# ---------------------------------------------------------------------------
# FastAPI Router (JSON + SSE Streaming)
# ---------------------------------------------------------------------------


class TestSystemDesignTutorApi:
    @pytest.fixture()
    def client(self) -> TestClient:
        app = FastAPI()
        app.include_router(sd_router, prefix="/api/system-design-tutor")
        return TestClient(app)

    def test_lessons_and_quiz_endpoints(self, client: TestClient) -> None:
        res = client.get("/api/system-design-tutor/lessons")
        assert res.status_code == 200
        body = res.json()
        assert body["total"] == 13
        assert len(body["modules"]) == 4

        one = client.get("/api/system-design-tutor/lessons/layers")
        assert one.status_code == 200
        assert one.json()["id"] == "layers"

        missing = client.get("/api/system-design-tutor/lessons/does-not-exist")
        assert missing.status_code == 404

        quiz_ok = client.post("/api/system-design-tutor/lessons/cache/quiz", json={"selected_index": 1})
        assert quiz_ok.status_code == 200
        assert quiz_ok.json()["is_correct"] is True

        quiz_bad_idx = client.post("/api/system-design-tutor/lessons/cache/quiz", json={"selected_index": 99})
        assert quiz_bad_idx.status_code == 422

    def test_simulate_chat_sse_and_architecture_endpoints(self, client: TestClient) -> None:
        sim = client.post(
            "/api/system-design-tutor/simulate/cache",
            json={"params": {"hit_ratio_pct": 95, "read_qps": 10000}},
        )
        assert sim.status_code == 200
        assert sim.json()["db_qps"] == 500.0

        bad_sim = client.post("/api/system-design-tutor/simulate/nope", json={"params": {}})
        assert bad_sim.status_code == 422

        chat = client.post(
            "/api/system-design-tutor/chat",
            json={"message": "Giải thích consistent hashing", "lesson_id": "shard", "mode": "tutor"},
        )
        assert chat.status_code == 200
        chat_body = chat.json()
        assert chat_body["lesson_id"] == "shard"
        assert chat_body["reply"]
        assert "supervisor" in chat_body["node_trace"]

        sse = client.post(
            "/api/system-design-tutor/chat/stream",
            json={"message": "Mở bài rag", "lesson_id": "napkin", "mode": "tutor"},
        )
        assert sse.status_code == 200
        assert "text/event-stream" in sse.headers["content-type"]
        text = sse.text
        assert "event: data-thought-start" in text
        assert "event: data-ui-action" in text
        assert "event: data-gate-verdict" in text
        assert "event: data-text-delta" in text
        assert "event: data-done" in text

        arch = client.get("/api/system-design-tutor/architecture")
        assert arch.status_code == 200
        assert arch.json()["engine"] == "langgraph.StateGraph"
        assert len(arch.json()["layers"]) == 5


class TestSeniorDevMentorPromptsAndLiveConfigPath:
    def test_senior_dev_mentor_prompt_assembly_and_skills(self) -> None:
        from deeptutor.agent.prompts import STATIC_TUTOR_SYSTEM_PROMPT, assemble_tutor_messages
        from deeptutor.agent.skills import SKILL_PACKS

        assert "Senior" in STATIC_TUTOR_SYSTEM_PROMPT
        assert "KHÔNG dùng emoji" in STATIC_TUTOR_SYSTEM_PROMPT
        assert "senior_engineering" in SKILL_PACKS

        sys_prompt, messages = assemble_tutor_messages(
            user_message="Làm sao tư duy như Senior Dev khi review PR?",
            lesson_dossier={"lesson_id": "cache", "title": "Caching", "module": "Scale", "lead": "Cache-aside."},
            intent="tutor_qa",
            skill_guidance=SKILL_PACKS["senior_engineering"].guidance,
        )
        assert "Senior" in sys_prompt
        assert messages[0]["role"] == "system"
        assert messages[-1]["role"] == "user"

    @pytest.mark.asyncio
    async def test_natural_vietnamese_lesson_generation_phrases_route_to_lecture_plan(self) -> None:
        factory = get_agent_factory()
        for phrase in (
            "Soạn bài học về Redis caching cho mình",
            "Tạo bài học về rate limiter",
        ):
            res = await factory.invoke_tutor_turn(
                user_message=phrase,
                session_id="sess-lesson-phrase",
                lesson_id="napkin",
                mode="tutor",
            )
            assert res["intent"] == "lecture_plan", phrase
            assert "Mục tiêu học" in res["final_answer"]

    @pytest.mark.asyncio
    async def test_configured_llm_path_uses_complete_with_config_and_sets_used_llm_true(self) -> None:
        from deeptutor.services.llm.config import LLMConfig

        fake_cfg = LLMConfig(
            model="gemini-web",
            api_key="gemini-web-bridge",
            base_url="http://127.0.0.1:3010/v1",
            effective_url="http://127.0.0.1:3010/v1",
            binding="vllm",
            provider_name="vllm",
            api_format="openai_chat_completions",
            wire_api="chat_completions",
        )
        mock_complete = AsyncMock(
            return_value=(
                "**Kết luận**: Dùng singleflight kết hợp jitter TTL để chặn cache stampede.\n"
                "- Giả định 50k QPS đỉnh -> chỉ 1 request/key đi xuống DB."
            )
        )
        factory = get_agent_factory()
        with (
            patch("deeptutor.services.llm.config.get_llm_config", return_value=fake_cfg),
            patch("deeptutor.services.llm.factory.complete_with_config", mock_complete),
        ):
            res = await factory.invoke_tutor_turn(
                user_message="Chống cache stampede ở 50k QPS thế nào?",
                session_id="sess-bridge-path",
                lesson_id="cache",
                mode="tutor",
            )
        assert res["used_llm"] is True
        assert res["terminal_outcome"] == "completed"
        assert res["gate_verdict"] == "approved"
        assert "singleflight" in res["final_answer"]
        mock_complete.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_off_catalog_lesson_does_not_hijack_with_napkin_math(self) -> None:
        captured: dict[str, str] = {}

        async def _capture_llm(*, system_prompt: str, messages: list[dict[str, str]]) -> str:
            captured["system_prompt"] = system_prompt
            return (
                "### Mục tiêu học\n- Hiểu ranh giới domain trong Clean Architecture.\n"
                "### Dàn ý theo phút\n- 0-45p.\n"
                "### Bài tập về nhà\n- Tách port & adapter cho module thanh toán."
            )

        factory = get_agent_factory()
        res = await factory.invoke_tutor_turn(
            user_message="Soạn bài học 45 phút về Clean Architecture & Hexagonal Architecture",
            session_id="sess-off-catalog-llm",
            lesson_id="",
            llm_callable=_capture_llm,
        )
        assert res["intent"] == "lecture_plan"
        assert res["target_lesson_id"] == ""
        assert res["lesson_dossier"]["off_catalog"] is True
        assert res["simulation_snapshot"] == {}
        assert "Bài đang mở: [napkin]" not in captured["system_prompt"]
        assert "ngoài 13 bài nền tảng" in captured["system_prompt"]

        # Offline fallback should also stay on Clean Architecture rather than printing Napkin math.
        fallback = await factory.invoke_tutor_turn(
            user_message="Soạn bài học 45 phút về Clean Architecture & Hexagonal Architecture",
            session_id="sess-off-catalog-fallback",
            lesson_id="",
        )
        assert fallback["used_llm"] is False
        assert "Clean Architecture" in fallback["final_answer"]
        assert "Napkin math" not in fallback["final_answer"]

    @pytest.mark.asyncio
    async def test_senior_engineering_skill_pack_is_selected_at_runtime(self) -> None:
        factory = get_agent_factory()
        res = await factory.invoke_tutor_turn(
            user_message="Làm sao debug memory leak trong Node.js production và viết postmortem chuẩn Senior Dev?",
            session_id="sess-senior-skill",
            lesson_id="napkin",
        )
        assert res["intent"] == "tutor_qa"
        assert res["selected_skill"] == "senior_engineering"
        assert res["lesson_dossier"]["off_catalog"] is True
        assert res["simulation_snapshot"] == {}

    @pytest.mark.asyncio
    async def test_tutor_qa_switches_grounding_to_mentioned_catalog_lesson(self) -> None:
        factory = get_agent_factory()
        res = await factory.invoke_tutor_turn(
            user_message="Hệ thống flash sale 50k QPS bị cache stampede làm sập DB, Senior Dev xử lý thế nào?",
            session_id="sess-qa-switch",
            lesson_id="napkin",
        )
        assert res["intent"] == "tutor_qa"
        assert res["target_lesson_id"] == "cache"
        assert res["lesson_dossier"]["lesson_id"] == "cache"
        assert res["simulation_snapshot"].get("simulator") == "cache"

    @pytest.mark.asyncio
    async def test_english_lecture_plan_passes_quality_gate_and_language_override(self) -> None:
        captured: dict[str, str] = {}

        async def _english_llm(*, system_prompt: str, messages: list[dict[str, str]]) -> str:
            captured["system_prompt"] = system_prompt
            return (
                "### Learning Objectives\n- Size cache hit ratio under 50k QPS.\n"
                "### 45-Minute Outline\n- 0-15m fundamentals, 15-35m failure modes, 35-45m review.\n"
                "### Homework & Exercises\n- Design a singleflight cache-aside layer."
            )

        factory = get_agent_factory()
        res = await factory.invoke_tutor_turn(
            user_message="Generate a 45-minute lesson plan on distributed caching",
            session_id="sess-en-lecture",
            lesson_id="cache",
            language="en",
            llm_callable=_english_llm,
        )
        assert res["intent"] == "lecture_plan"
        assert res["gate_verdict"] == "approved"
        assert res["node_trace"] == ["supervisor", "grounding", "tutor", "quality_gate"]
        assert "Language override" in captured["system_prompt"]
