"""Tests for StagePipelineSubgraph, LabeledLoopSubgraph, and Tutor Runtime Health."""

from __future__ import annotations

import asyncio
import inspect
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx
import pytest

from deeptutor.agent import DeepTutorAgentFactory, get_agent_factory
from deeptutor.api.routers.system_design_tutor import router as sd_router
from deeptutor.runtime.agentic.loop import LabelProtocol, run_agentic_loop
from deeptutor.runtime.stream_bus import StreamBus


@pytest.fixture(autouse=True)
def _isolated_checkpoint_db(monkeypatch: pytest.MonkeyPatch, tmp_path) -> Any:
    monkeypatch.setenv("DEEPTUTOR_LANGGRAPH_CHECKPOINT_DB", str(tmp_path / "pipelines.sqlite3"))
    DeepTutorAgentFactory.reset_instance()
    yield
    DeepTutorAgentFactory.reset_instance()


class TestStagePipelineSubgraph:
    @pytest.mark.asyncio
    async def test_linear_early_exit_cyclic_retry_and_sqlite_checkpoint(self) -> None:
        factory = get_agent_factory()
        seen: list[str] = []

        async def _s1() -> str | None:
            seen.append("s1")
            return None

        async def _s2() -> str | None:
            seen.append("s2")
            return "__end__"

        async def _s3() -> str | None:
            seen.append("s3")
            return None

        res1 = await factory.invoke_stage_pipeline(
            pipeline_name="demo",
            stage_order=["s1", "s2", "s3"],
            handlers={"s1": _s1, "s2": _s2, "s3": _s3},
            session_id="stage-early",
            turn_id="t1",
        )
        assert seen == ["s1", "s2"]
        assert res1["completed_stages"] == ["s1", "s2"]
        assert res1["next_stage"] == "__end__"

        # Verify SQLite persistence of stage checkpoints
        snap = await factory.checkpointer.aget_tuple(
            {"configurable": {"thread_id": "stage:demo:stage-early:t1"}}
        )
        assert snap is not None
        assert snap.checkpoint["channel_values"]["completed_stages"] == ["s1", "s2"]

        # Cyclic video-lesson style transition: code -> check -> code -> check -> output
        cyclic_seen: list[str] = []
        attempts = {"n": 0}

        async def _code() -> str | None:
            attempts["n"] += 1
            cyclic_seen.append(f"code#{attempts['n']}")
            return "check"

        async def _check() -> str | None:
            cyclic_seen.append(f"check#{attempts['n']}")
            return "output" if attempts["n"] >= 2 else "code"

        async def _output() -> str | None:
            cyclic_seen.append("output")
            return "__end__"

        res2 = await factory.invoke_stage_pipeline(
            pipeline_name="cyclic",
            stage_order=["code", "check", "output"],
            handlers={"code": _code, "check": _check, "output": _output},
            session_id="stage-cyclic",
            turn_id="t2",
            max_steps=10,
        )
        assert cyclic_seen == ["code#1", "check#1", "code#2", "check#2", "output"]
        assert res2["step_count"] == 5

    @pytest.mark.asyncio
    async def test_max_steps_guard_triggers_on_infinite_cycle(self) -> None:
        factory = get_agent_factory()

        async def _loop_forever() -> str | None:
            return "a"

        with pytest.raises(RuntimeError, match="exceeded max_steps=3"):
            await factory.invoke_stage_pipeline(
                pipeline_name="runaway",
                stage_order=["a", "b"],
                handlers={"a": _loop_forever, "b": _loop_forever},
                session_id="stage-guard",
                turn_id="t3",
                max_steps=3,
            )


class _DummyHost:
    def __init__(self, *, intermediate_feedback: str = "") -> None:
        self.events: list[str] = []
        self._feedback = intermediate_feedback

    async def guard_context_window(self, messages: list[dict[str, Any]]) -> None:
        return None

    def build_iteration_trace_meta(self, iteration: int) -> tuple[dict[str, Any], dict[str, Any]]:
        return ({"iter": iteration}, {"final_iter": iteration})

    async def dispatch_tools(
        self, *, iteration: int, tool_calls: list[dict[str, Any]]
    ) -> Any:
        self.events.append(f"dispatch:{iteration}:{len(tool_calls)}")
        return SimpleNamespace(
            sources=[{"title": "Doc"}],
            tool_messages=[{"role": "tool", "tool_call_id": "c1", "content": "ok"}],
            model_messages=[],
            pause=False,
            terminate=False,
            terminate_payload=None,
        )

    async def resolve_pause(self, dispatch: Any) -> bool:
        return True

    async def emit_terminator(self, payload: dict[str, Any] | None) -> None:
        self.events.append("terminate")

    async def emit_final(self, text: str, final_meta: dict[str, Any]) -> None:
        self.events.append(f"final:{text}")

    async def validate_terminal(self, label: str, text: str) -> str | None:
        return None

    def protocol_retry_notice(self) -> str:
        return "Retry with valid label"

    def protocol_repair_message(self, violation: str) -> str:
        return f"Repair: {violation}"

    async def force_finalize(
        self, *, messages: list[dict[str, Any]], start_iteration: int
    ) -> tuple[str, bool, int]:
        self.events.append(f"force:{start_iteration}")
        return ("forced output", True, 1)

    async def on_intermediate(self, label: str, text: str) -> str | None:
        self.events.append(f"intermediate:{label}:{text}")
        return self._feedback or None


class TestLabeledLoopSubgraph:
    @pytest.mark.asyncio
    async def test_run_agentic_loop_executes_via_langgraph_and_persists_checkpoint(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        steps = iter(
            [
                SimpleNamespace(
                    label="UNKNOWN",
                    text="no label",
                    tool_calls=[],
                    reasoning_content="",
                    thinking_blocks=[],
                    finish_reason="stop",
                ),
                SimpleNamespace(
                    label="THINK",
                    text="Checking source",
                    tool_calls=[],
                    reasoning_content="",
                    thinking_blocks=[],
                    finish_reason="stop",
                ),
                SimpleNamespace(
                    label="TOOL",
                    text="calling rag",
                    tool_calls=[{"id": "c1", "name": "rag", "arguments": "{}"}],
                    reasoning_content="",
                    thinking_blocks=[],
                    finish_reason="stop",
                ),
                SimpleNamespace(
                    label="FINISH",
                    text="Done report",
                    tool_calls=[],
                    reasoning_content="",
                    thinking_blocks=[],
                    finish_reason="stop",
                ),
            ]
        )

        monkeypatch.setattr(
            "deeptutor.runtime.agentic.loop.run_labeled_step",
            AsyncMock(side_effect=lambda **_kw: next(steps)),
        )

        protocol = LabelProtocol(
            allowed=("THINK", "TOOL", "FINISH"),
            terminal=frozenset({"FINISH"}),
            intermediate=frozenset({"THINK"}),
            final=frozenset({"FINISH"}),
            tool_label="TOOL",
        )
        host = _DummyHost(intermediate_feedback="Queued next item")
        stream = StreamBus()
        outcome = await run_agentic_loop(
            initial_messages=[{"role": "user", "content": "Research topic"}],
            protocol=protocol,
            client=object(),
            model="gemini-web",
            completion_kwargs={},
            binding="vllm",
            tool_schemas=[],
            stream=stream,
            source="deep_research",
            stage="researching",
            max_iterations=6,
            host=host,
        )

        assert outcome.completed is True
        assert outcome.final_label == "FINISH"
        assert outcome.final_text == "Done report"
        assert outcome.iterations == 4
        assert outcome.sources == [{"title": "Doc"}]
        assert host.events == [
            "intermediate:THINK:Checking source",
            "dispatch:2:1",
            "final:Done report",
        ]

        # Confirm LabeledLoopSubgraph wrote checkpoints to SQLite
        factory = get_agent_factory()
        rows = [row async for row in factory.checkpointer.alist(None)]
        assert any(
            row.config["configurable"]["thread_id"].startswith("labeled:deep_research:researching:")
            for row in rows
        )

    @pytest.mark.asyncio
    async def test_run_agentic_loop_force_finalizes_at_max_iterations(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            "deeptutor.runtime.agentic.loop.run_labeled_step",
            AsyncMock(
                return_value=SimpleNamespace(
                    label="THINK",
                    text="still thinking",
                    tool_calls=[],
                    reasoning_content="",
                    thinking_blocks=[],
                    finish_reason="stop",
                )
            ),
        )
        protocol = LabelProtocol(
            allowed=("THINK", "FINISH"),
            terminal=frozenset({"FINISH"}),
            intermediate=frozenset({"THINK"}),
            final=frozenset({"FINISH"}),
            tool_label=None,
        )
        host = _DummyHost()
        outcome = await run_agentic_loop(
            initial_messages=[{"role": "user", "content": "Loop"}],
            protocol=protocol,
            client=object(),
            model="gemini-web",
            completion_kwargs={},
            binding="vllm",
            tool_schemas=None,
            stream=StreamBus(),
            source="deep_question",
            stage="exploring",
            max_iterations=2,
            host=host,
        )
        assert outcome.completed is True
        assert outcome.final_text == "forced output"
        assert outcome.iterations == 3
        assert "force:2" in host.events


class TestTutorRuntimeHealthEndpoint:
    def test_health_endpoint_reports_ok_and_degraded_states(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        app = FastAPI()
        app.include_router(sd_router, prefix="/api/system-design-tutor")
        client = TestClient(app)

        monkeypatch.setattr(
            "deeptutor.api.routers.system_design_tutor.get_llm_config",
            lambda: SimpleNamespace(
                model="gemini-web",
                base_url="http://127.0.0.1:3010/v1",
                api_key="bridge-key",
            ),
        )

        # Case 1: Bridge reachable (HTTP 200)
        class _OkClient:
            def __init__(self, **_kw: Any) -> None:
                pass

            async def __aenter__(self) -> _OkClient:
                return self

            async def __aexit__(self, *_args: Any) -> None:
                return None

            async def get(self, url: str, headers: dict[str, str] | None = None) -> httpx.Response:
                return httpx.Response(200, request=httpx.Request("GET", url))

        monkeypatch.setattr("deeptutor.api.routers.system_design_tutor.httpx.AsyncClient", _OkClient)
        ok_resp = client.get("/api/system-design-tutor/health")
        assert ok_resp.status_code == 200
        ok_data = ok_resp.json()
        assert ok_data["status"] == "ok"
        assert ok_data["llm"]["reachable"] is True
        assert ok_data["checkpointer"]["persistent"] is True
        assert ok_data["graphs"] == ["main", "agent_loop", "stage_pipeline", "labeled_loop"]

        # Case 2: Bridge unreachable -> degraded with actionable hint
        class _DownClient(_OkClient):
            async def get(self, url: str, headers: dict[str, str] | None = None) -> httpx.Response:
                raise httpx.ConnectError("Connection refused", request=httpx.Request("GET", url))

        monkeypatch.setattr("deeptutor.api.routers.system_design_tutor.httpx.AsyncClient", _DownClient)
        bad_resp = client.get("/api/system-design-tutor/health")
        assert bad_resp.status_code == 200
        bad_data = bad_resp.json()
        assert bad_data["status"] == "degraded"
        assert bad_data["llm"]["reachable"] is False
        assert "gemini-web-bridge" in (bad_data["llm"]["hint"] or "")

    @pytest.mark.asyncio
    async def test_concurrent_sqlite_checkpointing_25_parallel_pipelines(self) -> None:
        factory = get_agent_factory()

        async def _one(idx: int) -> None:
            async def _s1() -> str | None:
                return None

            async def _s2() -> str | None:
                return "__end__"

            res = await factory.invoke_stage_pipeline(
                pipeline_name="stress",
                stage_order=["s1", "s2"],
                handlers={"s1": _s1, "s2": _s2},
                session_id=f"stress-{idx}",
                turn_id=f"turn-{idx}",
            )
            assert res["completed_stages"] == ["s1", "s2"]

        await asyncio.gather(*(_one(i) for i in range(25)))
        rows = [row async for row in factory.checkpointer.alist(None)]
        assert len(rows) >= 100

    def test_architecture_includes_compiled_mermaid_and_thread_state_endpoint(self) -> None:
        app = FastAPI()
        app.include_router(sd_router, prefix="/api/system-design-tutor")
        client = TestClient(app)

        arch = client.get("/api/system-design-tutor/architecture").json()
        mermaid = arch.get("mermaid") or {}
        assert set(mermaid) == {"main", "agent_loop", "stage_pipeline", "labeled_loop"}
        for diagram in mermaid.values():
            assert "graph TD" in diagram

        # Missing thread -> 404
        missing = client.get("/api/system-design-tutor/threads/nonexistent-thread/state")
        assert missing.status_code == 404

        # Run a real tutor turn, then inspect its persisted SQLite checkpoint state
        turn_resp = client.post(
            "/api/system-design-tutor/chat",
            json={
                "session_id": "inspect-thread-42",
                "lesson_id": "napkin",
                "mode": "tutor",
                "language": "vi",
                "message": "Giải thích napkin math",
            },
        )
        assert turn_resp.status_code == 200

        state_resp = client.get("/api/system-design-tutor/threads/inspect-thread-42/state")
        assert state_resp.status_code == 200
        payload = state_resp.json()
        assert payload["thread_id"] == "inspect-thread-42"
        assert payload["history_count"] >= 1
        assert payload["latest"]["state"]["target_lesson_id"] == "napkin"
        assert payload["latest"]["state"]["gate_verdict"] in {"approved", "repaired"}

    def test_all_12_builtin_capabilities_registered_and_stage_wired(self) -> None:
        from deeptutor.agents.visualize.capability import VisualizeCapability
        from deeptutor.capabilities.audio_overview.capability import AudioOverviewCapability
        from deeptutor.runtime.bootstrap.builtin_capabilities import BUILTIN_CAPABILITY_CLASSES

        assert len(BUILTIN_CAPABILITY_CLASSES) == 12
        assert "invoke_stage_pipeline" in inspect.getsource(AudioOverviewCapability.run)
        assert "invoke_stage_pipeline" in inspect.getsource(VisualizeCapability._run_manim_path)
