"""Tests for durable SqliteSaver persistence and AgentLoop LangGraph Subgraph parity."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import pytest

from deeptutor.agent import DeepTutorAgentFactory, get_agent_factory
from deeptutor.agent.memory import create_memory_checkpointer, thread_config
from deeptutor.agents.loop.python_scheduler import run_loop
from deeptutor.core.capability_protocol import CapabilityPrerequisiteError
from deeptutor.services.llm import LLMProviderTransportError


@pytest.fixture(autouse=True)
def _reset_factory(monkeypatch: pytest.MonkeyPatch, tmp_path) -> Any:
    from deeptutor.services.llm import config as llm_config_module
    from deeptutor.services.llm.config import LLMConfig

    monkeypatch.setattr(
        llm_config_module,
        "get_llm_config",
        lambda: LLMConfig(model="", api_key="", base_url=""),
    )
    monkeypatch.setenv("DEEPTUTOR_LANGGRAPH_CHECKPOINT_DB", str(tmp_path / "cp.sqlite3"))
    DeepTutorAgentFactory.reset_instance()
    yield
    DeepTutorAgentFactory.reset_instance()


class _ScriptedHost:
    """Deterministic AgentLoopHost stand-in recording every operation & state snapshot."""

    def __init__(self, handlers: dict[str, Callable[[dict[str, Any], dict[str, int]], Any]]) -> None:
        self._handlers = handlers
        self.calls: list[tuple[str, dict[str, Any], dict[str, int]]] = []

    async def invoke(self, operation: str, args: dict[str, Any], state: dict[str, int]) -> Any:
        snapshot = dict(state)
        self.calls.append((operation, dict(args), snapshot))
        handler = self._handlers.get(operation)
        if handler is None:
            return None
        res = handler(args, snapshot)
        if isinstance(res, BaseException):
            raise res
        return res


async def _run_both(
    handlers_factory: Callable[[], dict[str, Callable[[dict[str, Any], dict[str, int]], Any]]],
    config: dict[str, int],
) -> tuple[dict[str, int], list[tuple[str, dict[str, Any], dict[str, int]]]]:
    host_py = _ScriptedHost(handlers_factory())
    host_lg = _ScriptedHost(handlers_factory())

    py_state = await run_loop(host_py, config)
    factory = DeepTutorAgentFactory(checkpointer=create_memory_checkpointer())
    lg_state = await factory.invoke_agent_loop(
        host=host_lg,
        config=config,
        session_id="parity-session",
        turn_id="turn-1",
    )

    assert lg_state == py_state
    assert host_lg.calls == host_py.calls
    return lg_state, host_lg.calls


class TestSqliteCheckpointerPersistence:
    def test_topology_reports_persistent_sqlite_checkpointer_and_subgraph(self, tmp_path) -> None:
        db_file = tmp_path / "persisted.sqlite3"
        factory = DeepTutorAgentFactory(checkpoint_db_path=db_file)
        try:
            topo = factory.describe_topology()
            assert topo["checkpointer"]["backend"] == "AsyncCompatibleSqliteSaver"
            assert topo["checkpointer"]["persistent"] is True
            assert str(db_file) in topo["checkpointer"]["db_path"]
            assert topo["agent_loop_subgraph"]["engine"] == "langgraph.StateGraph"
            assert set(topo["agent_loop_subgraph"]["nodes"]) == {
                "budget_gate",
                "model_round",
                "recovery",
                "finish_check",
                "tool_dispatch",
                "forced_finish",
            }
        finally:
            DeepTutorAgentFactory.reset_instance()
            factory.checkpointer.close()

    def test_checkpoints_survive_factory_restart_across_event_loops(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path
    ) -> None:
        db_file = tmp_path / "restart.sqlite3"
        monkeypatch.setenv("DEEPTUTOR_LANGGRAPH_CHECKPOINT_DB", str(db_file))

        async def _first_turn() -> dict[str, Any]:
            factory = get_agent_factory()
            return await factory.invoke_tutor_turn(
                user_message="Mở bài napkin math",
                session_id="persist-thread-1",
                lesson_id="napkin",
                mode="tutor",
                language="vi",
            )

        out1 = asyncio.run(_first_turn())
        assert out1["target_lesson_id"] == "napkin"
        assert db_file.is_file()

        # Simulate process restart on a brand-new factory + fresh event loop.
        DeepTutorAgentFactory.reset_instance()

        async def _inspect_checkpoint() -> Any:
            factory = get_agent_factory()
            return await factory.checkpointer.aget_tuple(thread_config("persist-thread-1"))

        restored = asyncio.run(_inspect_checkpoint())
        assert restored is not None
        channel_values = restored.checkpoint["channel_values"]
        assert channel_values["target_lesson_id"] == "napkin"
        assert channel_values["gate_verdict"] in {"approved", "repaired"}


class TestAgentLoopSubgraphParity:
    @pytest.mark.asyncio
    async def test_direct_one_round_finish(self) -> None:
        def _handlers() -> dict[str, Any]:
            return {
                "call_round": lambda _a, _s: {
                    "hasTools": False,
                    "truncated": False,
                    "reasoningBudgetExhausted": False,
                    "hasText": True,
                },
                "check_finish": lambda _a, _s: {"redirect": False, "override": False},
            }

        state, calls = await _run_both(
            _handlers,
            {"explorationBudget": 4, "settlementBudget": 2, "emptyRecoveryBudget": 2},
        )
        assert state["rounds"] == 1
        assert [op for op, _, _ in calls] == ["call_round", "check_finish", "finish"]

    @pytest.mark.asyncio
    async def test_multi_tool_loop_then_finish(self) -> None:
        def _handlers() -> dict[str, Any]:
            turn = {"n": 0}

            def _call(_a: Any, _s: Any) -> dict[str, Any]:
                turn["n"] += 1
                has_tools = turn["n"] <= 2
                return {
                    "hasTools": has_tools,
                    "truncated": False,
                    "reasoningBudgetExhausted": False,
                    "hasText": not has_tools,
                }

            return {
                "call_round": _call,
                "dispatch_tools": lambda _a, _s: {"pause": False},
                "after_tools": lambda _a, _s: {"override": False, "terminate": False},
                "check_finish": lambda _a, _s: {"redirect": False, "override": False},
            }

        state, calls = await _run_both(
            _handlers,
            {"explorationBudget": 5, "settlementBudget": 2, "emptyRecoveryBudget": 2},
        )
        assert state["rounds"] == 3
        assert state["tool_steps"] == 2
        assert [op for op, _, _ in calls] == [
            "call_round",
            "dispatch_tools",
            "after_tools",
            "call_round",
            "dispatch_tools",
            "after_tools",
            "call_round",
            "check_finish",
            "finish",
        ]

    @pytest.mark.asyncio
    async def test_truncated_and_reasoning_budget_escalation(self) -> None:
        def _handlers() -> dict[str, Any]:
            turn = {"n": 0}

            def _call(_a: Any, _s: Any) -> dict[str, Any]:
                turn["n"] += 1
                if turn["n"] <= 2:
                    return {
                        "hasTools": False,
                        "truncated": True,
                        "reasoningBudgetExhausted": True,
                        "hasText": False,
                    }
                return {
                    "hasTools": False,
                    "truncated": False,
                    "reasoningBudgetExhausted": False,
                    "hasText": True,
                }

            return {
                "call_round": _call,
                "check_finish": lambda _a, _s: {"redirect": False, "override": False},
            }

        state, calls = await _run_both(
            _handlers,
            {"explorationBudget": 5, "settlementBudget": 2, "emptyRecoveryBudget": 2},
        )
        assert state["reasoning_budget_recoveries"] == 2
        assert "raise_reasoning_budget" in [op for op, _, _ in calls]

    @pytest.mark.asyncio
    async def test_empty_recovery_until_forced_finish(self) -> None:
        def _handlers() -> dict[str, Any]:
            return {
                "call_round": lambda _a, _s: {
                    "hasTools": False,
                    "truncated": False,
                    "reasoningBudgetExhausted": False,
                    "hasText": False,
                },
                "forced_finish": lambda _a, _s: {"extraRounds": 1},
            }

        state, calls = await _run_both(
            _handlers,
            {"explorationBudget": 5, "settlementBudget": 2, "emptyRecoveryBudget": 2},
        )
        assert state["rounds"] == 3
        assert calls[-1][0] == "forced_finish"
        assert calls[-1][1] == {"reason": "budget", "error": ""}

    @pytest.mark.asyncio
    async def test_finish_redirect_once_then_reject_on_second(self) -> None:
        def _handlers() -> dict[str, Any]:
            return {
                "call_round": lambda _a, _s: {
                    "hasTools": False,
                    "truncated": False,
                    "reasoningBudgetExhausted": False,
                    "hasText": True,
                },
                "check_finish": lambda _a, _s: {"redirect": True, "override": False},
            }

        _, calls = await _run_both(
            _handlers,
            {"explorationBudget": 5, "settlementBudget": 2, "emptyRecoveryBudget": 2},
        )
        assert [op for op, _, _ in calls] == [
            "call_round",
            "check_finish",
            "redirect_finish",
            "call_round",
            "check_finish",
            "reject_finish",
        ]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("available", "rejected"),
        [(True, False), (False, False), (False, True)],
    )
    async def test_settlement_and_recovery_branches(
        self, available: bool, rejected: bool
    ) -> None:
        def _handlers() -> dict[str, Any]:
            turn = {"n": 0}

            def _call(_a: Any, _s: Any) -> dict[str, Any]:
                turn["n"] += 1
                if available and turn["n"] == 3:
                    return {
                        "hasTools": False,
                        "truncated": False,
                        "reasoningBudgetExhausted": False,
                        "hasText": True,
                    }
                return {
                    "hasTools": True,
                    "truncated": False,
                    "reasoningBudgetExhausted": False,
                    "hasText": False,
                }

            return {
                "call_round": _call,
                "dispatch_tools": lambda _a, _s: {"pause": False},
                "after_tools": lambda _a, _s: {"override": False, "terminate": False},
                "prepare_recovery": lambda _a, _s: {
                    "available": available,
                    "rejected": rejected,
                },
                "check_finish": lambda _a, _s: {"redirect": False, "override": False},
                "forced_finish": lambda _a, _s: {"extraRounds": 1},
            }

        _, calls = await _run_both(
            _handlers,
            {"explorationBudget": 1, "settlementBudget": 1, "emptyRecoveryBudget": 2},
        )
        ops = [op for op, _, _ in calls]
        assert "begin_settlement" in ops
        assert "prepare_recovery" in ops

    @pytest.mark.asyncio
    @pytest.mark.parametrize("resume", [True, False])
    async def test_pause_and_resume_or_abort(self, resume: bool) -> None:
        def _handlers() -> dict[str, Any]:
            turn = {"n": 0}

            def _call(_a: Any, _s: Any) -> dict[str, Any]:
                turn["n"] += 1
                if turn["n"] == 1:
                    return {
                        "hasTools": True,
                        "truncated": False,
                        "reasoningBudgetExhausted": False,
                        "hasText": False,
                    }
                return {
                    "hasTools": False,
                    "truncated": False,
                    "reasoningBudgetExhausted": False,
                    "hasText": True,
                }

            return {
                "call_round": _call,
                "dispatch_tools": lambda _a, _s: {"pause": True},
                "resolve_pause": lambda _a, _s: resume,
                "check_finish": lambda _a, _s: {"redirect": False, "override": False},
            }

        _, calls = await _run_both(
            _handlers,
            {"explorationBudget": 4, "settlementBudget": 2, "emptyRecoveryBudget": 2},
        )
        if resume:
            assert calls[-1][0] == "finish"
        else:
            assert calls[-1][0] == "resolve_pause"

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("override", "terminate", "expected_last"),
        [(True, False, "finish"), (False, True, "terminate")],
    )
    async def test_after_tools_override_and_terminate(
        self, override: bool, terminate: bool, expected_last: str
    ) -> None:
        def _handlers() -> dict[str, Any]:
            return {
                "call_round": lambda _a, _s: {
                    "hasTools": True,
                    "truncated": False,
                    "reasoningBudgetExhausted": False,
                    "hasText": False,
                },
                "dispatch_tools": lambda _a, _s: {"pause": False},
                "after_tools": lambda _a, _s: {"override": override, "terminate": terminate},
            }

        _, calls = await _run_both(
            _handlers,
            {"explorationBudget": 4, "settlementBudget": 2, "emptyRecoveryBudget": 2},
        )
        assert calls[-1][0] == expected_last

    @pytest.mark.asyncio
    async def test_non_fatal_round_error_recovers_while_round0_or_prereq_raises(self) -> None:
        # Round >= 1 non-fatal error -> forced_finish(reason="error")
        def _non_fatal_handlers() -> dict[str, Any]:
            turn = {"n": 0}

            def _call(_a: Any, _s: Any) -> Any:
                turn["n"] += 1
                if turn["n"] == 1:
                    return {
                        "hasTools": True,
                        "truncated": False,
                        "reasoningBudgetExhausted": False,
                        "hasText": False,
                    }
                return RuntimeError("transient upstream blip")

            return {
                "call_round": _call,
                "dispatch_tools": lambda _a, _s: {"pause": False},
                "after_tools": lambda _a, _s: {"override": False, "terminate": False},
                "forced_finish": lambda _a, _s: {"extraRounds": 1},
            }

        _, calls = await _run_both(
            _non_fatal_handlers,
            {"explorationBudget": 4, "settlementBudget": 2, "emptyRecoveryBudget": 2},
        )
        assert calls[-1][0] == "forced_finish"
        assert calls[-1][1] == {"reason": "error", "error": "transient upstream blip"}

        # Round 0 or CapabilityPrerequisiteError or partial_response -> raises verbatim
        for exc in (
            CapabilityPrerequisiteError("missing prereq"),
            RuntimeError("round 0 failed"),
            LLMProviderTransportError("partial", partial_response="half"),
        ):
            host = _ScriptedHost({"call_round": lambda _a, _s, e=exc: e})
            factory = DeepTutorAgentFactory(checkpointer=create_memory_checkpointer())
            with pytest.raises(type(exc)):
                await factory.invoke_agent_loop(
                    host=host,
                    config={"explorationBudget": 3, "settlementBudget": 1, "emptyRecoveryBudget": 2},
                )
