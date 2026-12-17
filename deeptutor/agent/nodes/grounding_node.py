"""Layer 3: Curriculum Grounding Node — hydrates Layer 1 LessonDossier & skill pack."""

from __future__ import annotations

from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime

from deeptutor.agent.curriculum import hydrate_lesson_dossier, run_simulator
from deeptutor.agent.events import AgentEventEmitter
from deeptutor.agent.memory import LearnerMemoryStore, format_store_memories_for_prompt
from deeptutor.agent.skills import is_senior_engineering_query, resolve_skill_pack
from deeptutor.agent.states import DeepTutorState

_DEMO_TO_SIM = {
    "napkin": "napkin",
    "cache": "cache",
    "queue": "queue",
    "limiter": "limiter",
    "replica": "replica",
    "rag": "rag",
    "multi": "multi",
}

_MODE_PLAN_TEMPLATES: dict[str, list[tuple[str, str]]] = {
    "lecture_plan": [
        ("t1", "Nạp ngữ cảnh bài giảng & số liệu mô phỏng chuẩn"),
        ("t2", "Thiết kế dàn ý 45 phút, sơ đồ trực quan & ví dụ production"),
        ("t3", "Kiểm định chất lượng & chấm 100-pt Senior Rubric"),
    ],
    "mock_interview": [
        ("t1", "Xây dựng đề bài production có số liệu DAU/QPS/p99"),
        ("t2", "Đặt câu hỏi phỏng vấn Senior/Staff trọng tâm"),
        ("t3", "Xác thực tiêu chí phỏng vấn qua Quality Gate"),
    ],
    "war_room": [
        ("t1", "Nạp ngữ cảnh sự cố SEV-1 & tín hiệu telemetry"),
        ("t2", "Lập kịch bản triage, mitigation giảm blast radius & postmortem"),
        ("t3", "Chấm độ chặt chẽ kịch bản sự cố theo Senior Rubric"),
    ],
    "code_review": [
        ("t1", "Khoanh vùng lỗi concurrency, N+1, timeout & edge cases"),
        ("t2", "Soạn diff Junior vs Senior và phương án refactor tối giản"),
        ("t3", "Kiểm định review checklist & độ an toàn qua Quality Gate"),
    ],
    "rfc_research": [
        ("t1", "Chốt bối cảnh, yêu cầu phi chức năng & giả định tải"),
        ("t2", "So sánh phương án theo ma trận trọng số & kế hoạch rollout"),
        ("t3", "Đánh giá tính đầy đủ RFC/ADR theo 100-pt Rubric"),
    ],
    "visual_anatomy": [
        ("t1", "Phân rã thành phần cơ chế & đường đi dữ liệu"),
        ("t2", "Thiết kế bản vẽ Isometric 4-tone / Execution Stepper tương tác"),
        ("t3", "Kiểm định tính trực quan & độ chính xác kỹ thuật"),
    ],
}

_MODE_SUBAGENTS: dict[str, list[dict[str, Any]]] = {
    "lecture_plan": [
        {
            "id": "sa-architect",
            "name": "Lesson Architect",
            "role": "Curriculum & Widget Designer",
            "focus": "curriculum_design",
            "status": "running",
            "tool_calls_count": 1,
            "summary": "Structuring 45-minute Senior lesson plan.",
        },
        {
            "id": "sa-cases",
            "name": "Production Case Analyst",
            "role": "Failure Modes & Numbers",
            "focus": "production_cases",
            "status": "running",
            "tool_calls_count": 1,
            "summary": "Extracting 10x traffic bottlenecks and trade-offs.",
        },
    ],
    "war_room": [
        {
            "id": "sa-sre",
            "name": "Incident Commander",
            "role": "SRE Triage & Telemetry",
            "focus": "sre_triage",
            "status": "running",
            "tool_calls_count": 1,
            "summary": "Synthesizing SEV-1 symptoms and telemetry signals.",
        },
        {
            "id": "sa-blast",
            "name": "Reliability Architect",
            "role": "Blast Radius & Mitigation",
            "focus": "blast_radius",
            "status": "running",
            "tool_calls_count": 1,
            "summary": "Planning MTTR < 5m load shedding and postmortem guardrails.",
        },
    ],
    "code_review": [
        {
            "id": "sa-reviewer",
            "name": "Staff Reviewer",
            "role": "Static & Concurrency Audit",
            "focus": "concurrency_audit",
            "status": "running",
            "tool_calls_count": 1,
            "summary": "Inspecting concurrency, timeout, and idempotency risks.",
        },
        {
            "id": "sa-refactor",
            "name": "Refactor Coach",
            "role": "Minimal Diff & Verification",
            "focus": "refactor_tradeoffs",
            "status": "running",
            "tool_calls_count": 1,
            "summary": "Designing minimal Junior -> Senior diff and failure tests.",
        },
    ],
    "rfc_research": [
        {
            "id": "sa-rfc",
            "name": "RFC Analyst",
            "role": "ADR & Trade-off Matrix",
            "focus": "options_matrix",
            "status": "running",
            "tool_calls_count": 1,
            "summary": "Drafting weighted 3-option comparison matrix.",
        },
        {
            "id": "sa-rollout",
            "name": "Release Architect",
            "role": "Canary & Rollback Strategy",
            "focus": "rollout_safety",
            "status": "running",
            "tool_calls_count": 1,
            "summary": "Defining staged canary rollout and abort alerts.",
        },
    ],
    "visual_anatomy": [
        {
            "id": "sa-anatomy",
            "name": "Visual Lab Engineer",
            "role": "Dataflow & Bottleneck Tracer",
            "focus": "dataflow_anatomy",
            "status": "running",
            "tool_calls_count": 1,
            "summary": "Mapping hop-by-hop latency and saturation boundaries.",
        },
        {
            "id": "sa-stepper",
            "name": "Plate Designer",
            "role": "Interactive Diagram Architect",
            "focus": "visual_stepper",
            "status": "running",
            "tool_calls_count": 1,
            "summary": "Composing interactive Mermaid / execution stepper plates.",
        },
    ],
}


def _build_initial_todos(intent: str) -> list[dict[str, Any]]:
    template = _MODE_PLAN_TEMPLATES.get(intent)
    if not template:
        return []
    return [
        {
            "id": tid,
            "content": label,
            "status": "completed" if idx == 0 else ("in_progress" if idx == 1 else "pending"),
            "active_form": label if idx == 1 else "",
        }
        for idx, (tid, label) in enumerate(template)
    ]


async def grounding_node(
    state: DeepTutorState,
    config: RunnableConfig,
    runtime: Runtime | None = None,
) -> dict[str, Any]:
    """Hydrate active lesson ground truth, cross-thread BaseStore memory, todos, and specialist specs."""
    configurable = (config or {}).get("configurable", {})
    emitter: AgentEventEmitter | None = configurable.get("emitter")
    memory_store: LearnerMemoryStore | None = configurable.get("memory_store")
    store = runtime.store if runtime is not None else None

    lesson_id = str(state.get("target_lesson_id") or state.get("lesson_id") or "")
    query = str(state.get("user_message") or "")
    intent = str(state.get("intent") or "tutor_qa")
    user_id = str(state.get("user_id") or "").strip()

    if emitter is not None:
        await emitter.stage("grounding", "Đang nạp ngữ cảnh bài giảng và số liệu nền")

    dossier = hydrate_lesson_dossier(lesson_id, query=query)
    query_matched_id = str(dossier.get("query_matched_lesson_id") or "")
    is_off_catalog = bool(dossier.get("off_catalog")) or (
        not query_matched_id
        and intent != "open_lesson"
        and is_senior_engineering_query(query)
    )
    if is_off_catalog:
        dossier = {**dossier, "off_catalog": True}

    skill = resolve_skill_pack(
        intent,
        dossier.get("skills", []),
        query=query,
        off_catalog=is_off_catalog,
    )

    sim_snapshot: dict[str, Any] = {}
    if not is_off_catalog:
        demo_key = str(dossier.get("demo") or "")
        sim_name = _DEMO_TO_SIM.get(demo_key)
        if sim_name:
            sim_snapshot = run_simulator(sim_name)

    learner_memory_summary = ""
    if user_id:
        fs_store = memory_store or LearnerMemoryStore()
        fs_summary = fs_store.load_prompt_summary(user_id)
        lg_summary = ""
        if store is not None:
            try:
                prefs = await store.asearch((user_id, "preferences"), limit=20)
                rubrics = await store.asearch((user_id, "rubric_history"), limit=10)
                if not prefs and fs_summary:
                    # One-way hydrate existing filesystem preferences into LangGraph BaseStore
                    snap = fs_store.get_snapshot(user_id)
                    for k, v in (snap.get("ledger", {}).get("preferences") or {}).items():
                        await store.aput((user_id, "preferences"), str(k), {"key": str(k), "value": str(v)})
                    prefs = await store.asearch((user_id, "preferences"), limit=20)
                lg_summary = format_store_memories_for_prompt(
                    user_id,
                    preferences=prefs,
                    rubric_items=rubrics,
                )
            except Exception:
                lg_summary = ""
        learner_memory_summary = lg_summary or fs_summary

    todos = _build_initial_todos(intent)
    specialist_specs = [
        {**dict(sa), "sim_type": "" if is_off_catalog else _DEMO_TO_SIM.get(str(dossier.get("demo") or ""), "")}
        for sa in _MODE_SUBAGENTS.get(intent, [])
    ]
    subagents = [
        {
            "id": sa["id"],
            "name": sa["name"],
            "role": sa["role"],
            "status": sa["status"],
            "tool_calls_count": sa["tool_calls_count"],
            "summary": sa["summary"],
        }
        for sa in specialist_specs
    ]

    if emitter is not None:
        if todos:
            await emitter.todos_update(todos)
        if subagents:
            await emitter.subagent_update(subagents)

    resolved_lesson_id = (
        "" if (is_off_catalog and not lesson_id) else str(dossier.get("lesson_id") or lesson_id)
    )

    return {
        "target_lesson_id": resolved_lesson_id,
        "lesson_dossier": dossier,
        "selected_skill": skill.name,
        "simulation_snapshot": sim_snapshot,
        "learner_memory_summary": learner_memory_summary,
        "todos": todos,
        "subagents": subagents,
        "specialist_tasks": specialist_specs,
        "node_trace": ["grounding"],
    }
