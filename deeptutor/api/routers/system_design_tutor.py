"""FastAPI REST & SSE Router for the LangGraph System Design & AI Agent Tutor.

Provides:
- Curriculum catalog & lesson lookup (13 interactive Tech/IT & Agent lessons)
- Deterministic quiz grading & system-design simulators
- LangGraph tutor chat (JSON & canonical multi-stage SSE streaming)
- Live 5-layer DAG & LangGraph topology inspection
"""

from __future__ import annotations

import time
from typing import Any
import uuid

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
import httpx
from pydantic import BaseModel, ConfigDict, Field

from deeptutor.agent import get_agent_factory
from deeptutor.agent.curriculum import (
    get_lesson,
    grade_quiz,
    list_lessons,
    list_modules,
    run_simulator,
)
from deeptutor.agent.events import format_sse_frame
from deeptutor.agent.memory import (
    LearnerMemoryStore,
    describe_cache,
    describe_checkpointer,
    describe_store,
)
from deeptutor.agent.schemas import (
    HitlResumeRequest,
    TimeTravelForkRequest,
    TimeTravelReplayRequest,
    TimeTravelResponse,
    TutorTurnRequest,
    TutorTurnResponse,
)
from deeptutor.agent.skills import list_senior_learning_modes
from deeptutor.services.llm.config import get_llm_config

router = APIRouter()


class LearnerPreferenceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1, max_length=80)
    value: str = Field(min_length=1, max_length=500)


class QuizSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selected_index: int = Field(ge=0)


class SimulationRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    params: dict[str, Any] = Field(default_factory=dict)


@router.get("/lessons")
async def get_curriculum_lessons() -> dict[str, Any]:
    """Return all 13 System Design & AI Agent lessons and grouped modules."""
    lessons = [item.model_dump() for item in list_lessons()]
    return {
        "total": len(lessons),
        "modules": list_modules(),
        "lessons": lessons,
    }


@router.get("/lessons/{lesson_id}")
async def get_curriculum_lesson(lesson_id: str) -> dict[str, Any]:
    """Return a single lesson by id."""
    lesson = get_lesson(lesson_id)
    if lesson is None:
        raise HTTPException(status_code=404, detail=f"Lesson '{lesson_id}' not found.")
    return lesson.model_dump()


@router.post("/lessons/{lesson_id}/quiz")
async def submit_lesson_quiz(lesson_id: str, body: QuizSubmission) -> dict[str, Any]:
    """Deterministically grade a lesson quick-check quiz."""
    try:
        result = grade_quiz(lesson_id, body.selected_index)
    except ValueError as exc:
        status = 404 if "Unknown lesson_id" in str(exc) else 422
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    return result.model_dump()


@router.post("/simulate/{sim_type}")
async def run_system_simulation(sim_type: str, body: SimulationRequest | None = None) -> dict[str, Any]:
    """Run one deterministic system-design simulator."""
    params = dict(body.params) if body is not None else {}
    try:
        return run_simulator(sim_type, params)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/modes")
async def get_senior_learning_modes() -> dict[str, Any]:
    """Return all 6 1-click Senior Dev Learning Modes metadata."""
    modes = list_senior_learning_modes()
    return {"total": len(modes), "modes": modes}


def _to_tutor_response(
    *,
    session_id: str,
    fallback_lesson_id: str,
    result: dict[str, Any],
) -> TutorTurnResponse:
    return TutorTurnResponse(
        session_id=session_id,
        lesson_id=str(result.get("target_lesson_id") or fallback_lesson_id),
        reply=str(result.get("final_answer") or ""),
        intent=str(result.get("intent") or "tutor_qa"),
        selected_skill=str(result.get("selected_skill") or ""),
        ui_actions=list(result.get("ui_actions") or []),
        gate_verdict=str(result.get("gate_verdict") or "approved"),
        gate_findings=list(result.get("gate_findings") or []),
        rubric_evaluation=dict(result.get("rubric_evaluation") or {}),
        todos=list(result.get("todos") or []),
        subagents=list(result.get("subagents") or []),
        specialist_findings=list(result.get("specialist_findings") or []),
        context_compaction=dict(result.get("context_compaction") or {}),
        pending_interrupt=result.get("pending_interrupt"),
        node_trace=list(result.get("node_trace") or []),
        used_llm=bool(result.get("used_llm", False)),
        terminal_outcome=str(result.get("terminal_outcome") or "completed"),
        checkpoint_id=result.get("checkpoint_id"),
    )


@router.post("/chat", response_model=TutorTurnResponse)
async def tutor_chat_turn(body: TutorTurnRequest) -> TutorTurnResponse:
    """Execute one LangGraph System Design & AI Agent Tutor turn."""
    session_id = body.session_id or str(uuid.uuid4())
    result = await get_agent_factory().invoke_tutor_turn(
        user_message=body.message,
        session_id=session_id,
        lesson_id=body.lesson_id,
        mode=body.mode,
        language=body.language,
        user_id=body.user_id,
        history=body.history,
        completed_lessons=body.completed_lessons,
        interrupt_on=body.interrupt_on,
    )
    return _to_tutor_response(
        session_id=session_id,
        fallback_lesson_id=body.lesson_id,
        result=result,
    )


@router.post("/chat/stream")
async def tutor_chat_stream(body: TutorTurnRequest) -> StreamingResponse:
    """Stream one LangGraph tutor turn natively via `astream(stream_mode=['updates', 'custom'], subgraphs=True, version='v2')`."""
    session_id = body.session_id or str(uuid.uuid4())

    async def _event_stream():
        try:
            async for item in get_agent_factory().stream_tutor_turn(
                user_message=body.message,
                session_id=session_id,
                lesson_id=body.lesson_id,
                mode=body.mode,
                language=body.language,
                user_id=body.user_id,
                history=body.history,
                completed_lessons=body.completed_lessons,
                interrupt_on=body.interrupt_on,
            ):
                yield format_sse_frame(item["event"], item["data"])
        except Exception as exc:
            yield format_sse_frame("data-error", {"error": str(exc)})

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/architecture")
async def get_langgraph_architecture() -> dict[str, Any]:
    """Expose the live 5-layer DAG and LangGraph StateGraph topology."""
    return get_agent_factory().describe_topology()


@router.get("/health")
async def get_tutor_runtime_health() -> dict[str, Any]:
    """Check active LLM/Gemini Bridge reachability, SQLite checkpointer, and compiled graphs."""
    factory = get_agent_factory()
    cfg = get_llm_config()
    base_url = str(getattr(cfg, "base_url", "") or "").rstrip("/")
    model = str(getattr(cfg, "model", "") or "")
    api_key = str(getattr(cfg, "api_key", "") or "")

    reachable = False
    http_status: int | None = None
    latency_ms: float | None = None
    error: str | None = None
    hint: str | None = None

    if not base_url:
        error = "No LLM base_url configured in data/user/settings/model_catalog.json."
        hint = "Configure a local Gemini Web Bridge or OpenAI-compatible provider in Settings."
    else:
        probe_url = f"{base_url}/models"
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(probe_url, headers=headers)
            latency_ms = round((time.perf_counter() - started) * 1000, 1)
            http_status = resp.status_code
            reachable = 200 <= resp.status_code < 400
            if not reachable:
                error = f"Probe returned HTTP {resp.status_code}"
        except Exception as exc:
            latency_ms = round((time.perf_counter() - started) * 1000, 1)
            error = f"{type(exc).__name__}: {exc}"

        if not reachable:
            if "127.0.0.1:3010" in base_url or "localhost:3010" in base_url:
                hint = (
                    "Start local gemini-web-bridge on port 3010 and keep an authenticated "
                    "gemini.google.com tab open, or switch provider in model_catalog.json."
                )
            else:
                hint = "Verify the configured LLM endpoint URL, API key, or local bridge session."

    return {
        "status": "ok" if reachable else "degraded",
        "llm": {
            "model": model,
            "base_url": base_url,
            "reachable": reachable,
            "http_status": http_status,
            "latency_ms": latency_ms,
            "error": error,
            "hint": hint,
        },
        "checkpointer": describe_checkpointer(factory.checkpointer),
        "store": describe_store(factory.store),
        "cache": describe_cache(factory.cache),
        "graphs": ["main", "agent_loop", "stage_pipeline", "labeled_loop"],
        "mounted_subgraphs": ["tutor_pipeline"],
    }


@router.get("/threads/{thread_id:path}/state")
async def get_thread_checkpoint_state(thread_id: str, limit: int = 20) -> dict[str, Any]:
    """Inspect latest persisted SQLite checkpoint state and history for any LangGraph thread."""
    factory = get_agent_factory()
    latest = await factory.aget_thread_state(thread_id)
    if latest is None:
        raise HTTPException(
            status_code=404,
            detail=f"Thread '{thread_id}' has no persisted LangGraph checkpoints.",
        )
    history = await factory.alist_thread_history(thread_id, limit=limit)
    return {
        "thread_id": thread_id,
        "latest": latest,
        "history_count": len(history),
        "history": history,
    }


@router.post("/threads/{thread_id:path}/resume", response_model=TutorTurnResponse)
async def resume_paused_tutor_thread(thread_id: str, body: HitlResumeRequest) -> TutorTurnResponse:
    """Resume a LangGraph thread paused at an HITL interrupt via Command(resume=...)."""
    try:
        result = await get_agent_factory().resume_tutor_turn(
            session_id=thread_id,
            decisions=[d.model_dump(exclude_none=True) for d in body.decisions],
            mode=body.mode,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _to_tutor_response(
        session_id=thread_id,
        fallback_lesson_id=body.lesson_id,
        result=result,
    )


@router.post("/threads/{thread_id:path}/replay", response_model=TimeTravelResponse)
async def replay_tutor_thread_checkpoint(
    thread_id: str, body: TimeTravelReplayRequest
) -> TimeTravelResponse:
    """Native LangGraph Time-Travel Replay from a prior checkpoint_id."""
    factory = get_agent_factory()
    try:
        out = await factory.replay_tutor_checkpoint(
            session_id=thread_id,
            checkpoint_id=body.checkpoint_id,
            mode=body.mode,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    history = await factory.alist_thread_history(thread_id, limit=50)
    turn = _to_tutor_response(
        session_id=thread_id,
        fallback_lesson_id=body.lesson_id,
        result=out["state"],
    )
    return TimeTravelResponse(
        thread_id=thread_id,
        action="replay",
        source_checkpoint_id=out["source_checkpoint_id"],
        new_checkpoint_id=out["new_checkpoint_id"],
        resumed=True,
        turn=turn,
        history_count=len(history),
    )


@router.post("/threads/{thread_id:path}/fork", response_model=TimeTravelResponse)
async def fork_tutor_thread_checkpoint(
    thread_id: str, body: TimeTravelForkRequest
) -> TimeTravelResponse:
    """Native LangGraph Time-Travel Fork via `aupdate_state` and optional execution resume."""
    factory = get_agent_factory()
    try:
        out = await factory.fork_tutor_checkpoint(
            session_id=thread_id,
            checkpoint_id=body.checkpoint_id,
            values=body.values,
            as_node=body.as_node,
            resume=body.resume,
            mode=body.mode,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    history = await factory.alist_thread_history(thread_id, limit=50)
    turn = (
        _to_tutor_response(
            session_id=thread_id,
            fallback_lesson_id=body.lesson_id,
            result=out["state"],
        )
        if out.get("state")
        else None
    )
    return TimeTravelResponse(
        thread_id=thread_id,
        action="fork",
        source_checkpoint_id=out["source_checkpoint_id"],
        fork_checkpoint_id=out["fork_checkpoint_id"],
        new_checkpoint_id=out["new_checkpoint_id"],
        resumed=bool(out.get("resumed", True)),
        turn=turn,
        history_count=len(history),
    )


@router.get("/memory/{user_id}")
async def get_learner_memory(user_id: str) -> dict[str, Any]:
    """Read user-scoped persistent Senior Dev learner profile, rubric ledger & LangGraph BaseStore items."""
    snapshot = LearnerMemoryStore().get_snapshot(user_id)
    store_items: list[dict[str, Any]] = []
    try:
        lg_store = get_agent_factory().store
        items = await lg_store.asearch((user_id,), limit=50)
        store_items = [
            {
                "namespace": list(item.namespace),
                "key": item.key,
                "value": item.value,
                "updated_at": item.updated_at.isoformat() if item.updated_at else None,
            }
            for item in items
        ]
    except Exception:
        store_items = []
    return {**snapshot, "store_items": store_items}


@router.put("/memory/{user_id}")
async def update_learner_memory_preference(
    user_id: str, body: LearnerPreferenceUpdate
) -> dict[str, Any]:
    """Persist a user-scoped semantic learning preference in both LearnerMemoryStore and LangGraph BaseStore."""
    store = LearnerMemoryStore()
    try:
        store.upsert_preference(user_id, body.key, body.value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        lg_store = get_agent_factory().store
        await lg_store.aput(
            (user_id, "preferences"),
            body.key.strip()[:80],
            {"key": body.key.strip()[:80], "value": body.value.strip()[:500]},
        )
    except Exception:
        pass
    return await get_learner_memory(user_id)
