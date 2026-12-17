"""Layer 2: Deterministic Tech/IT & System Design Tutor tools."""

from __future__ import annotations

import time
from typing import Any

from deeptutor.agent.curriculum import (
    LESSONS,
    find_lesson_by_query,
    get_lesson,
    grade_quiz,
    run_simulator,
)
from deeptutor.agent.memory import LearnerMemoryStore, offload_large_tool_result
from deeptutor.agent.tools.envelope import error_envelope, ok_envelope
from deeptutor.agent.tools.guardrails import ToolErrorPolicy

_DEFAULT_TOOL_ERROR_POLICY = ToolErrorPolicy(propagate_unexpected=False)

TUTOR_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "open_lesson",
            "description": "Mở một bài học cụ thể trong lộ trình System Design & AI Agent cho người học.",
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {
                        "type": "string",
                        "enum": [lesson.id for lesson in LESSONS],
                        "description": "Mã bài học cần mở.",
                    }
                },
                "required": ["id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "lookup_lesson",
            "description": "Tra cứu nội dung, điểm cốt lõi và quiz của một bài học theo id hoặc từ khóa.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Mã bài hoặc từ khóa kỹ thuật."}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_quiz",
            "description": "Chấm câu trả lời trắc nghiệm cuối bài một cách chính xác.",
            "parameters": {
                "type": "object",
                "properties": {
                    "lesson_id": {"type": "string"},
                    "selected_index": {"type": "integer", "minimum": 0},
                },
                "required": ["lesson_id", "selected_index"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "simulate_system",
            "description": "Chạy mô phỏng toán học chính xác cho napkin math, cache, queue, limiter, replica, rag, hoặc multi-agent.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sim_type": {
                        "type": "string",
                        "enum": ["napkin", "cache", "queue", "limiter", "replica", "rag", "multi"],
                    },
                    "params": {"type": "object"},
                },
                "required": ["sim_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_todos",
            "description": "Cập nhật danh sách công việc (todos) của agent theo thời gian thực để người học theo dõi tiến độ.",
            "parameters": {
                "type": "object",
                "properties": {
                    "todos": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "id": {"type": "string"},
                                "content": {"type": "string"},
                                "status": {"type": "string", "enum": ["pending", "in_progress", "completed"]},
                                "active_form": {"type": "string"},
                            },
                            "required": ["content", "status"],
                        },
                    }
                },
                "required": ["todos"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "memory_write",
            "description": "Lưu sở thích học tập hoặc mục tiêu kỹ thuật bền vững cho người học qua nhiều phiên.",
            "parameters": {
                "type": "object",
                "properties": {
                    "user_id": {"type": "string"},
                    "key": {"type": "string"},
                    "value": {"type": "string"},
                },
                "required": ["key", "value"],
            },
        },
    },
]


async def execute_tutor_tool(
    name: str,
    arguments: dict[str, Any],
    *,
    session_id: str = "default",
    user_id: str = "",
    memory_store: LearnerMemoryStore | None = None,
    offload_threshold_tokens: int = 2000,
) -> dict[str, Any]:
    """Execute one canonical tutor tool and always return a guarded ToolEnvelope."""
    started = time.perf_counter()
    try:
        if name == "open_lesson":
            lesson_id = str(arguments.get("id") or arguments.get("lesson_id") or "").strip()
            lesson = get_lesson(lesson_id)
            if lesson is None:
                return error_envelope(
                    f"Không tìm thấy bài học '{lesson_id}'.",
                    tool=name,
                    action="open",
                    started_at=started,
                )
            return ok_envelope(
                {
                    "ui_action": {"type": "open_lesson", "lesson_id": lesson.id, "title": lesson.title},
                    "opened": lesson.id,
                    "title": lesson.title,
                    "lead": lesson.lead,
                },
                tool=name,
                action="open",
                started_at=started,
            )

        if name == "lookup_lesson":
            query = str(arguments.get("query") or "").strip()
            lesson = get_lesson(query) or find_lesson_by_query(query)
            if lesson is None:
                return error_envelope(
                    f"Không tìm thấy bài học phù hợp với '{query}'.",
                    tool=name,
                    action="lookup",
                    started_at=started,
                )
            data, offload_meta = offload_large_tool_result(
                name,
                {
                    "id": lesson.id,
                    "title": lesson.title,
                    "module": lesson.module,
                    "lead": lesson.lead,
                    "key_takeaways": lesson.key_takeaways,
                },
                session_id=session_id,
                threshold_tokens=offload_threshold_tokens,
            )
            return ok_envelope(
                data,
                tool=name,
                action="lookup",
                started_at=started,
                offloaded=offload_meta["offloaded"],
            )

        if name == "check_quiz":
            lesson_id = str(arguments.get("lesson_id") or "")
            selected_index = int(arguments.get("selected_index", -1))
            graded = grade_quiz(lesson_id, selected_index)
            return ok_envelope(
                graded.model_dump(),
                tool=name,
                action="grade",
                started_at=started,
            )

        if name == "simulate_system":
            sim_type = str(arguments.get("sim_type") or "")
            params = arguments.get("params")
            result = run_simulator(sim_type, params if isinstance(params, dict) else {})
            data, offload_meta = offload_large_tool_result(
                name,
                result,
                session_id=session_id,
                threshold_tokens=offload_threshold_tokens,
            )
            return ok_envelope(
                data,
                tool=name,
                action=sim_type,
                started_at=started,
                offloaded=offload_meta["offloaded"],
            )

        if name == "write_todos":
            raw_todos = arguments.get("todos")
            if not isinstance(raw_todos, list):
                raise ValueError("`todos` must be a list of todo items.")
            normalized: list[dict[str, Any]] = []
            for idx, item in enumerate(raw_todos, start=1):
                if not isinstance(item, dict):
                    continue
                content = str(item.get("content") or "").strip()
                if not content:
                    continue
                status = str(item.get("status") or "pending").strip().lower()
                if status not in {"pending", "in_progress", "completed"}:
                    status = "pending"
                normalized.append(
                    {
                        "id": str(item.get("id") or f"todo-{idx}"),
                        "content": content,
                        "status": status,
                        "active_form": str(item.get("active_form") or ""),
                    }
                )
            return ok_envelope(
                {"todos": normalized, "count": len(normalized)},
                tool=name,
                action="write_todos",
                started_at=started,
            )

        if name == "memory_write":
            target_user = str(arguments.get("user_id") or user_id or "default").strip()
            key = str(arguments.get("key") or "").strip()
            value = str(arguments.get("value") or "").strip()
            store = memory_store or LearnerMemoryStore()
            ledger = store.upsert_preference(target_user, key, value)
            return ok_envelope(
                {
                    "user_id": ledger["user_id"],
                    "key": key,
                    "value": value,
                    "preferences": ledger["preferences"],
                },
                tool=name,
                action="memory_write",
                started_at=started,
            )

        return error_envelope(
            f"Tool không tồn tại: {name}",
            tool=name,
            action="unknown",
            started_at=started,
        )
    except Exception as exc:
        return _DEFAULT_TOOL_ERROR_POLICY.handle(
            exc,
            tool_name=name,
            action="error",
            started_at=started,
        )
