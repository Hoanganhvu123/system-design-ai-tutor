"""System Design & AI Agent Tutor Capability (LangGraph-backed Level 2 Capability)."""

from __future__ import annotations

from typing import Any

from deeptutor.agent import get_agent_factory
from deeptutor.agent.events import AgentEventEmitter
from deeptutor.agents._shared.capability_result import emit_capability_result
from deeptutor.core.capability_protocol import TurnCapability
from deeptutor.core.context import UnifiedContext
from deeptutor.runtime.bootstrap.builtin_capabilities import builtin_capability_manifest
from deeptutor.runtime.stream_bus import StreamBus


class SystemDesignTutorCapability(TurnCapability):
    """Interactive Tech/IT, System Design & AI Agent Architecture tutor driven by LangGraph."""

    manifest = builtin_capability_manifest("system_design_tutor")

    async def run(self, context: UnifiedContext, stream: StreamBus) -> None:
        config = dict(context.config_overrides or {})
        lesson_id = str(config.get("lesson_id") or "")
        mode = str(config.get("mode") or "tutor")
        completed_lessons = list(config.get("completed_lessons") or [])

        history: list[dict[str, str]] = []
        for item in context.conversation_history or []:
            if isinstance(item, dict) and item.get("role") in {"user", "assistant"}:
                history.append(
                    {"role": str(item["role"]), "content": str(item.get("content") or "")}
                )

        emitter = AgentEventEmitter(stream_bus=stream, source=self.name)
        result = await get_agent_factory().invoke_tutor_turn(
            user_message=context.user_message,
            session_id=context.session_id or "default",
            lesson_id=lesson_id,
            mode=mode,
            language=context.language or "vi",
            history=history,
            completed_lessons=completed_lessons,
            emitter=emitter,
        )

        final_answer = str(result.get("final_answer") or "")
        metadata: dict[str, Any] = {
            "lesson_id": result.get("target_lesson_id") or lesson_id,
            "intent": result.get("intent", "tutor_qa"),
            "selected_skill": result.get("selected_skill", ""),
            "gate_verdict": result.get("gate_verdict", "approved"),
            "gate_findings": list(result.get("gate_findings") or []),
            "ui_actions": list(result.get("ui_actions") or []),
            "node_trace": list(result.get("node_trace") or []),
            "used_llm": bool(result.get("used_llm", False)),
            "terminal_outcome": result.get("terminal_outcome", "completed"),
        }

        context.capability_output.agent_output = final_answer
        context.capability_output.event_metadata = metadata

        await emit_capability_result(
            stream,
            {
                "response": final_answer,
                "metadata": metadata,
            },
            source=self.name,
        )
