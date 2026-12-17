"""Layer 3: Native LangGraph `Send()` Map-Reduce Specialist Worker Node.

Each invocation runs in its own parallel Pregel task dispatched via
`langgraph.types.Send("specialist_worker", ...)` with independent
per-branch checkpointing, `RetryPolicy`, `CachePolicy`, and native
`get_stream_writer()` progress emission.
"""

from __future__ import annotations

import inspect
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime

from deeptutor.agent.curriculum import run_simulator
from deeptutor.agent.events import AgentEventEmitter, emit_langgraph_custom
from deeptutor.agent.states import SpecialistWorkerInput

_FOCUS_CHECKLISTS: dict[str, list[str]] = {
    "curriculum_design": [
        "Lead with concrete production bottleneck and numbers before diagramming components.",
        "Anchor 45-minute pacing with interactive slider/experiment and takeaway quiz.",
    ],
    "production_cases": [
        "Highlight top 2 production failure modes at 10x traffic spike and exact mitigations.",
        "State explicit trade-offs across p99 latency, consistency, and operational burden.",
    ],
    "sre_triage": [
        "Separate symptom (p99/5xx spike) from saturation root cause (pool, queue, lock).",
        "Prioritize MTTR < 5 min mitigation (load shedding, circuit breaker, rollback).",
    ],
    "blast_radius": [
        "Isolate noisy endpoints/tenants first to prevent cascading retry storms.",
        "Capture blameless postmortem action items with measurable SLO guardrails.",
    ],
    "concurrency_audit": [
        "Check idempotency keys, timeout budgets, jittered retries, and lock contention.",
        "Eliminate N+1 queries and unbounded in-memory fan-out on hot paths.",
    ],
    "refactor_tradeoffs": [
        "Show minimal Junior -> Senior diff with deterministic failure-mode tests.",
        "Avoid speculative abstractions; keep boundary validation explicit.",
    ],
    "options_matrix": [
        "Compare at least 3 concrete architectural options with weighted decision criteria.",
        "Quantify infra cost, operational complexity, and migration risk.",
    ],
    "rollout_safety": [
        "Define staged canary rollout (5% -> 25% -> 100%) with automated abort thresholds.",
        "Document rollback path and backward-compatible schema migration.",
    ],
    "dataflow_anatomy": [
        "Trace request/data path hop-by-hop with latency budget per boundary.",
        "Identify the exact first component to saturate under degraded cache hit or burst.",
    ],
    "visual_stepper": [
        "Structure clear Mermaid / interactive plate showing happy path vs failure path.",
        "Pair diagram with 1 diagnostic observation question for active recall.",
    ],
}


async def specialist_worker_node(
    state: SpecialistWorkerInput,
    config: RunnableConfig,
    runtime: Runtime | None = None,
) -> dict[str, Any]:
    """Execute one parallel `Send()` specialist branch and emit its finding."""
    configurable = (config or {}).get("configurable", {})
    emitter: AgentEventEmitter | None = configurable.get("emitter")
    specialist_callable = configurable.get("specialist_callable")
    store = runtime.store if runtime is not None else None

    spec = dict(state.get("specialist") or {})
    spec_id = str(spec.get("id") or "sa-specialist")
    name = str(spec.get("name") or "Specialist")
    role = str(spec.get("role") or "Domain Analyst")
    focus = str(spec.get("focus") or "production_cases")
    sim_type = str(spec.get("sim_type") or "")

    user_message = str(state.get("user_message") or "")
    user_id = str(state.get("user_id") or "").strip()
    intent = str(state.get("intent") or "tutor_qa")
    dossier = dict(state.get("lesson_dossier") or {})
    sim_snapshot = dict(state.get("simulation_snapshot") or {})

    # Optional hook for tests or custom specialist runners (supports RetryPolicy verification).
    custom_summary = ""
    if callable(specialist_callable):
        maybe = specialist_callable(spec=spec, state=state)
        if inspect.isawaitable(maybe):
            maybe = await maybe
        custom_summary = str(maybe or "").strip()

    tool_calls_count = 1
    metrics: dict[str, Any] = {}
    if sim_snapshot:
        metrics = {k: v for k, v in sim_snapshot.items() if k != "simulator"}
    elif sim_type:
        try:
            sim_out = run_simulator(sim_type)
            metrics = {k: v for k, v in sim_out.items() if k != "simulator"}
            tool_calls_count += 1
        except Exception:
            metrics = {}

    weak_focus: list[str] = []
    if store is not None and user_id:
        try:
            past_rubrics = await store.asearch((user_id, "rubric_history"), limit=5)
            seen: set[str] = set()
            for item in past_rubrics:
                val = getattr(item, "value", {}) or {}
                for crit in val.get("weak_criteria") or []:
                    c_str = str(crit).strip()
                    if c_str and c_str not in seen:
                        seen.add(c_str)
                        weak_focus.append(c_str)
            if weak_focus:
                tool_calls_count += 1
        except Exception:
            weak_focus = []

    checklist = list(_FOCUS_CHECKLISTS.get(focus, _FOCUS_CHECKLISTS["production_cases"]))
    topic_title = (
        user_message[:72]
        if dossier.get("off_catalog") and user_message
        else str(dossier.get("title") or user_message[:72] or "System Design")
    )
    summary = custom_summary or (
        f"{role} ({topic_title}): {checklist[0]}"
        + (f" Focus weak spots: {', '.join(weak_focus[:2])}." if weak_focus else "")
    )

    finding: dict[str, Any] = {
        "id": spec_id,
        "name": name,
        "role": role,
        "focus": focus,
        "intent": intent,
        "status": "complete",
        "tool_calls_count": tool_calls_count,
        "summary": summary,
        "checklist": checklist,
        "metrics": metrics,
        "weak_focus": weak_focus[:3],
    }

    if emitter is not None:
        await emitter.specialist_branch(finding)
    else:
        emit_langgraph_custom("data-specialist-branch", finding)

    return {
        "specialist_findings": [finding],
    }
