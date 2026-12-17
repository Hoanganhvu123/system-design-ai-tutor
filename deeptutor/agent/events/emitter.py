"""Layer 2: Canonical EventEmitter bridging LangGraph nodes to StreamWriter, StreamBus & SSE.

Supports LangGraph's native `get_stream_writer()` (`stream_mode="custom"`)
alongside DeepTutor's StreamBus and optional SSE queue for backwards compatibility.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from langgraph.config import get_stream_writer


def emit_langgraph_custom(event_type: str, data: dict[str, Any]) -> bool:
    """Emit a canonical custom event through LangGraph's native `get_stream_writer()`.

    Returns True when a LangGraph stream writer is active for the current run,
    and False safely when executed outside a LangGraph streaming runtime.
    """
    try:
        writer = get_stream_writer()
    except RuntimeError:
        return False
    if writer is None:
        return False
    writer({"event": event_type, "data": data})
    return True


class AgentEventEmitter:
    """Multi-sink event emitter: LangGraph native StreamWriter, StreamBus, and/or SSE queue."""

    def __init__(
        self,
        *,
        stream_bus: Any | None = None,
        sse_queue: asyncio.Queue[dict[str, Any] | None] | None = None,
        source: str = "system_design_tutor",
        use_stream_writer: bool = False,
    ) -> None:
        self.stream_bus = stream_bus
        self.sse_queue = sse_queue
        self.source = source
        self.use_stream_writer = bool(use_stream_writer)

    async def _push_sse(self, event_type: str, data: dict[str, Any]) -> None:
        if self.use_stream_writer:
            emit_langgraph_custom(event_type, data)
        if self.sse_queue is not None:
            await self.sse_queue.put({"event": event_type, "data": data})

    async def stage(self, name: str, message: str = "") -> None:
        await self._push_sse("data-thought-start", {"stage": name, "message": message})
        if self.stream_bus is not None:
            await self.stream_bus.progress(message or name, source=self.source, stage=name)

    async def status(self, message: str) -> None:
        await self._push_sse("data-thought-delta", {"message": message})
        if self.stream_bus is not None:
            await self.stream_bus.progress(message, source=self.source)

    async def tool_start(self, tool_name: str, arguments: dict[str, Any]) -> None:
        await self._push_sse("data-tool-start", {"tool": tool_name, "arguments": arguments})
        if self.stream_bus is not None:
            await self.stream_bus.tool_call(tool_name, arguments, source=self.source)

    async def tool_result(self, tool_name: str, envelope: dict[str, Any]) -> None:
        await self._push_sse("data-tool-result", {"tool": tool_name, "envelope": envelope})
        if self.stream_bus is not None:
            await self.stream_bus.tool_result(
                tool_name,
                json.dumps(envelope, ensure_ascii=False),
                source=self.source,
                metadata={"ok": envelope.get("ok", False)},
            )

    async def text_delta(self, text: str) -> None:
        await self._push_sse("data-text-delta", {"delta": text})
        if self.stream_bus is not None:
            await self.stream_bus.content(text, source=self.source)

    async def ui_action(self, action: dict[str, Any]) -> None:
        await self._push_sse("data-ui-action", action)

    async def gate_verdict(self, verdict: str, findings: list[dict[str, Any]]) -> None:
        await self._push_sse(
            "data-gate-verdict",
            {"verdict": verdict, "findings": findings},
        )

    async def todos_update(self, todos: list[dict[str, Any]]) -> None:
        await self._push_sse("data-todos-update", {"todos": todos})
        if self.stream_bus is not None:
            await self.stream_bus.progress(
                f"Updated plan ({sum(1 for t in todos if t.get('status') == 'completed')}/{len(todos)})",
                source=self.source,
                metadata={"trace_kind": "todos_update", "todos": todos},
            )

    async def subagent_update(self, subagents: list[dict[str, Any]]) -> None:
        await self._push_sse("data-subagent-update", {"subagents": subagents})
        if self.stream_bus is not None:
            await self.stream_bus.progress(
                "Subagent status updated",
                source=self.source,
                metadata={"trace_kind": "subagent_update", "subagents": subagents},
            )

    async def specialist_branch(self, finding: dict[str, Any]) -> None:
        await self._push_sse("data-specialist-branch", finding)
        if self.stream_bus is not None:
            await self.stream_bus.progress(
                f"Specialist {finding.get('name', 'branch')} completed",
                source=self.source,
                metadata={"trace_kind": "specialist_branch", "finding": finding},
            )

    async def rubric_eval(self, evaluation: dict[str, Any]) -> None:
        await self._push_sse("data-rubric-eval", evaluation)
        if self.stream_bus is not None:
            await self.stream_bus.progress(
                f"Rubric {evaluation.get('score_100', 0)}/100 ({evaluation.get('band', 'Senior')})",
                source=self.source,
                metadata={"trace_kind": "rubric_eval", "rubric_evaluation": evaluation},
            )

    async def interrupt_request(self, payload: dict[str, Any]) -> None:
        await self._push_sse("data-interrupt", payload)

    async def compaction_notice(self, telemetry: dict[str, Any]) -> None:
        await self._push_sse("data-compaction", telemetry)

    async def done(self, payload: dict[str, Any]) -> None:
        await self._push_sse("data-done", payload)
        if self.sse_queue is not None:
            await self.sse_queue.put(None)


def format_sse_frame(event_type: str, data: dict[str, Any]) -> str:
    """Serialize one canonical SSE frame."""
    return f"event: {event_type}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
