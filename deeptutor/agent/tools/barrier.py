"""Layer 2: Read-pool / write-barrier async tool executor.

Read-only tools run concurrently via asyncio.gather while mutating / UI-state
tools execute serially to guarantee deterministic ordering and prevent races.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from deeptutor.agent.tools.envelope import error_envelope

MUTATING_TOOL_NAMES: frozenset[str] = frozenset(
    {
        "open_lesson",
        "learning_update",
        "mastery_record",
        "memory_write",
        "write_todos",
        "apply_refactor",
        "run_war_room_mitigation",
    }
)


def is_mutating_tool(tool_name: str) -> bool:
    return tool_name in MUTATING_TOOL_NAMES


async def execute_tool_batch(
    calls: list[dict[str, Any]],
    executor: Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Run read-only tool calls in parallel batches and mutating calls serially.

    Preserves the exact input order in the returned list.
    """
    if not calls:
        return []

    indexed_results: dict[int, dict[str, Any]] = {}
    read_batch: list[tuple[int, dict[str, Any]]] = []

    async def _flush_reads() -> None:
        if not read_batch:
            return
        tasks = [
            executor(str(item.get("name", "")), dict(item.get("arguments") or {}))
            for _, item in read_batch
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for (idx, item), res in zip(read_batch, results, strict=True):
            if isinstance(res, BaseException):
                indexed_results[idx] = error_envelope(
                    str(res),
                    tool=str(item.get("name", "")),
                    action="error",
                )
            else:
                indexed_results[idx] = res
        read_batch.clear()

    for idx, call in enumerate(calls):
        name = str(call.get("name", ""))
        if is_mutating_tool(name):
            await _flush_reads()
            indexed_results[idx] = await executor(name, dict(call.get("arguments") or {}))
        else:
            read_batch.append((idx, call))

    await _flush_reads()
    return [indexed_results[i] for i in range(len(calls))]
