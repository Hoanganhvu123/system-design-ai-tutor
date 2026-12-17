"""Layer 3: Quality Gate Node — deterministic pedagogical audit & bounded self-repair.

Modeled after the Claim Gate + Rubric Grader pattern:
- Zero early leak: answer is audited before release to the learner.
- Strips forbidden emoji per DeepTutor System Design spec.
- Triggers at most `max_repair_rounds` (default 1) LLM repair when required
  sections are missing (e.g., lecture plan missing headings or mock interview
  missing a question), preventing infinite loops.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
import uuid

from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime

from deeptutor.agent.curriculum import audit_tutor_response, evaluate_tutor_rubric
from deeptutor.agent.events import AgentEventEmitter
from deeptutor.agent.memory import LearnerMemoryStore
from deeptutor.agent.states import DeepTutorState, TerminalOutcome


async def quality_gate_node(
    state: DeepTutorState,
    config: RunnableConfig,
    runtime: Runtime | None = None,
) -> dict[str, Any]:
    """Audit draft tutor reply, grade 100-pt Senior Rubric, and bound self-repair."""
    configurable = (config or {}).get("configurable", {})
    emitter: AgentEventEmitter | None = configurable.get("emitter")
    memory_store: LearnerMemoryStore | None = configurable.get("memory_store")
    store = runtime.store if runtime is not None else None

    draft = str(state.get("draft_answer") or "")
    intent = str(state.get("intent") or "tutor_qa")
    dossier = dict(state.get("lesson_dossier") or {})
    lesson_title = str(dossier.get("title") or "")
    repair_round = int(state.get("repair_round", 0))
    max_repair_rounds = int(state.get("max_repair_rounds", 1))
    used_llm = bool(state.get("used_llm", False))

    sanitized, verdict, findings = audit_tutor_response(
        draft,
        intent=intent,
        lesson_title=lesson_title,
    )
    serialized_findings = [f.model_dump() for f in findings]

    rubric = evaluate_tutor_rubric(
        sanitized,
        intent=intent,
        lesson_title=lesson_title,
        iteration=repair_round,
        max_iterations=max_repair_rounds,
    )
    serialized_rubric = rubric.model_dump()

    unfixed_warnings = [f for f in findings if not f.auto_fixed and f.severity in {"warning", "error"}]
    can_repair = used_llm and repair_round < max_repair_rounds and bool(unfixed_warnings)

    if can_repair:
        feedback = "; ".join(f.message for f in unfixed_warnings)
        return {
            "draft_answer": sanitized,
            "gate_verdict": "repaired",
            "gate_findings": serialized_findings,
            "rubric_evaluation": serialized_rubric,
            "needs_repair": True,
            "repair_feedback": feedback,
            "repair_round": repair_round + 1,
            "node_trace": ["quality_gate"],
        }

    if not sanitized:
        sanitized = (
            f"Mình chưa tạo được câu trả lời đầy đủ cho bài **{lesson_title or 'System Design'}**. "
            "Bạn thử nêu cụ thể hơn câu hỏi hoặc số liệu ước lượng nhé."
        )
        verdict = "repaired"

    # Mark all active todos & subagents as completed on release
    completed_todos = [
        {**dict(t), "status": "completed", "active_form": ""}
        for t in list(state.get("todos") or [])
    ]
    completed_subagents = [
        {**dict(sa), "status": "complete"}
        for sa in list(state.get("subagents") or [])
    ]

    # Persist rubric evaluation into user-scoped Learner Memory + LangGraph BaseStore
    user_id = str(state.get("user_id") or "").strip()
    if user_id and serialized_rubric:
        weak_criteria = [
            c["name"] for c in serialized_rubric.get("criteria", []) if not c.get("passed", True)
        ]
        mode_label = str(state.get("tutor_mode") or intent)
        topic_label = lesson_title or str(state.get("user_message") or "")[:80]
        score_100 = int(serialized_rubric.get("score_100", 0))
        band_label = str(serialized_rubric.get("band", "Senior"))
        completed_list = list(state.get("completed_lessons") or [])
        try:
            fs_store = memory_store or LearnerMemoryStore()
            fs_store.record_rubric_result(
                user_id,
                mode=mode_label,
                topic=topic_label,
                score_100=score_100,
                band=band_label,
                weak_criteria=weak_criteria,
                completed_lessons=completed_list,
            )
        except Exception:
            pass
        if store is not None:
            try:
                entry_id = f"rubric-{uuid.uuid4().hex[:12]}"
                await store.aput(
                    (user_id, "rubric_history"),
                    entry_id,
                    {
                        "timestamp": datetime.now(UTC).isoformat(),
                        "mode": mode_label,
                        "topic": topic_label[:120],
                        "score_100": score_100,
                        "band": band_label,
                        "weak_criteria": weak_criteria,
                        "completed_lessons": completed_list,
                    },
                )
            except Exception:
                pass

    if emitter is not None:
        if completed_todos:
            await emitter.todos_update(completed_todos)
        if completed_subagents:
            await emitter.subagent_update(completed_subagents)
        await emitter.rubric_eval(serialized_rubric)
        await emitter.gate_verdict(verdict, serialized_findings)
        await emitter.text_delta(sanitized)

    outcome = (
        TerminalOutcome.REPAIRED.value
        if verdict == "repaired"
        else str(state.get("terminal_outcome") or TerminalOutcome.COMPLETED.value)
    )
    return {
        "final_answer": sanitized,
        "gate_verdict": verdict,
        "gate_findings": serialized_findings,
        "rubric_evaluation": serialized_rubric,
        "todos": completed_todos,
        "subagents": completed_subagents,
        "needs_repair": False,
        "repair_feedback": "",
        "terminal_outcome": outcome,
        "node_trace": ["quality_gate"],
    }
