"""Layer 3: Tech/IT, System Design & AI Agent Tutor Node.

Calls DeepTutor's configured LLM when credentials are available (or an injected
`llm_callable` in RunnableConfig), and provides a deterministic, curriculum-
grounded Vietnamese fallback so the learning companion works reliably even in
offline or keyless development environments.
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.runnables import RunnableConfig

from deeptutor.agent.events import AgentEventEmitter
from deeptutor.agent.prompts import assemble_tutor_messages
from deeptutor.agent.skills import SKILL_PACKS
from deeptutor.agent.states import TURN_RESET_SENTINEL, DeepTutorState, TerminalOutcome, TurnIntent
from deeptutor.agent.tools import (
    CallBudgetGuard,
    CallLimitExceededError,
    RetryPolicy,
    invoke_with_model_fallbacks,
)

logger = logging.getLogger(__name__)


def _format_simulation_summary(sim: dict[str, Any]) -> str:
    if not sim:
        return ""
    sim_type = sim.get("simulator")
    if sim_type == "napkin":
        return (
            f"Số liệu mẫu mặc định (10M DAU, 20 req/user/ngày): QPS trung bình `{sim['qps_avg']}`, "
            f"QPS đỉnh (×3) `{sim['qps_peak']}`, QPS ghi `{sim['qps_write']}`, "
            f"dung lượng/năm `{sim['storage_year_tb']} TB`. {sim['verdict']}"
        )
    if sim_type == "cache":
        return (
            f"Mô phỏng mặc định (90% hit, 10 000 QPS đọc): cache gánh `{sim['cache_qps']}` QPS, "
            f"DB nhận `{sim['db_qps']}` QPS, độ trễ trung bình `{sim['avg_latency_ms']} ms`, tải DB `{sim['db_load_pct']}%`."
        )
    if sim_type == "queue":
        return (
            f"Mô phỏng hàng đợi mặc định: sức xử lý `{sim['capacity_msg_s']} msg/s` so với tải vào `{sim['producer_msg_s']} msg/s`, "
            f"backlog đỉnh `{sim['max_backlog']}`, chờ tối đa `{sim['max_wait_s']} s`."
        )
    if sim_type == "limiter":
        return (
            f"Token bucket mẫu (`{sim['pattern']}`): cho qua `{sim['accepted']}` request, "
            f"trả 429 `{sim['rejected_429']}` request (tỷ lệ qua `{sim['pass_rate_pct']}%`)."
        )
    if sim_type == "replica":
        return (
            f"Replication `{sim['mode']}` (N={sim['n']}, W={sim['w']}, R={sim['r']}): "
            f"độ trễ ghi `{sim['write_latency_ms']} ms`, đọc luôn mới nhất: `{'Có' if sim['strong_reads'] else 'Không'}`, "
            f"chịu chết `{sim['tolerates_down_replicas']}` bản sao."
        )
    if sim_type == "rag":
        return (
            f"RAG mẫu (chunk `{sim['chunk_tokens']}` token, top-k=`{sim['top_k']}`): "
            f"`{sim['chunk_count']}` chunk cho sách 100 k token, `{sim['prompt_tokens']}` token nạp prompt."
        )
    if sim_type == "multi":
        return (
            f"Điều phối `{sim['pattern']}` (6 việc con): tổng thời gian `{sim['total_seconds']}s`, "
            f"ước lượng `{sim['estimated_tokens_k']} k` token."
        )
    return ""


def _build_grounded_fallback(
    *,
    user_message: str,
    intent: str,
    dossier: dict[str, Any],
    sim_snapshot: dict[str, Any],
    tool_results: list[dict[str, Any]],
) -> str:
    is_off_catalog = bool(dossier.get("off_catalog"))
    topic_label = (
        user_message.strip()[:96]
        if is_off_catalog and user_message.strip()
        else dossier.get("title", "System Design")
    )
    title = topic_label
    lead = (
        "Áp dụng tư duy Senior Dev: xác định rõ bài toán và ràng buộc trước khi chọn giải pháp, tách biệt nguyên nhân gốc rễ với triệu chứng, và đánh giá rõ trade-off."
        if is_off_catalog
        else dossier.get("lead", "")
    )
    takeaways = (
        [
            "Chốt rõ yêu cầu, tải thực tế và ranh giới thay đổi trước khi thiết kế hay refactor.",
            "So sánh tối thiểu 2 phương án kèm đánh đổi về độ phức tạp, hiệu năng, khả năng test và chi phí vận hành on-call.",
            "Liệt kê edge case, failure mode và cách kiểm chứng bằng test/observability trước khi deploy.",
        ]
        if is_off_catalog
        else (dossier.get("key_takeaways") or [])
    )
    quiz = {} if is_off_catalog else (dossier.get("quiz") or {})
    sim_line = "" if is_off_catalog else _format_simulation_summary(sim_snapshot)

    if intent == TurnIntent.OPEN_LESSON.value:
        lines = [
            f"Mình đã mở bài **{title}** cho bạn.",
            "",
            lead,
            "",
            "### Trọng tâm cần nắm",
            *[f"- {item}" for item in takeaways],
        ]
        if sim_line:
            lines.extend(["", f"Số liệu tham chiếu: {sim_line}"])
        lines.append("\nBạn hãy kéo thử các thanh trượt trên sơ đồ, sau đó hỏi mình bất kỳ trade-off nào.")
        return "\n".join(lines)

    if intent == TurnIntent.LECTURE_PLAN.value:
        return "\n".join(
            [
                f"Dưới đây là giáo án 45 phút cho bài **{title}** (kết luận trước: học viên phải tự tính được nút thắt và giải thích rõ trade-off).",
                "",
                "### Mục tiêu học",
                f"- Giải thích được cơ chế cốt lõi của {title} bằng con số cụ thể.",
                "- Chỉ ra được điểm gãy (bottleneck) khi tải tăng ×10 và chọn giải pháp tối thiểu phù hợp.",
                "- So sánh được ít nhất 2 phương án kiến trúc kèm đánh đổi về độ trễ, nhất quán và chi phí.",
                "",
                "### Dàn ý theo phút (45 phút)",
                "- **0–5 phút**: Đặt bài toán production thực tế và hỏi ước lượng nhanh trước khi vẽ hộp.",
                f"- **5–15 phút**: Trình bày nguyên lý cốt lõi: {lead}",
                "- **15–30 phút**: Demo trực tiếp trên `DiagramStage`, thay đổi tham số để xem đường cong tải và ngưỡng quá tải.",
                "- **30–40 phút**: Phân tích 3 lỗi kinh điển trong production và cách phòng thủ.",
                "- **40–45 phút**: Làm `QuizCard` chốt bài và giao bài tập thực hành.",
                "",
                "### Ví dụ minh họa thực tế",
                *[f"- {item}" for item in takeaways],
                *(["- " + sim_line] if sim_line else []),
                "",
                "### Hoạt động tương tác",
                f"- Yêu cầu người học kéo tham số trong mô phỏng của bài **{title}** tới điểm gãy rồi đề xuất thông số mới để hệ thống ổn định trở lại.",
                "",
                "### Câu hỏi kiểm tra và bài tập về nhà",
                f"- Câu hỏi nhanh: {quiz.get('question', 'Nêu nút thắt lớn nhất của thiết kế hiện tại.')}",
                "- Bài tập về nhà: Viết bản thiết kế 1 trang cho tải gấp 5 lần hiện tại, ghi rõ giả định, con số QPS/latency và 2 trade-off chấp nhận đánh đổi.",
            ]
        )

    if intent == TurnIntent.MOCK_INTERVIEW.value:
        return "\n".join(
            [
                f"Mình vào vai interviewer senior cho chủ đề **{title}**. Chúng ta đi từng câu một.",
                "",
                f"**Câu hỏi 1**: Giả sử dịch vụ của bạn đang chạy ở quy mô 5 triệu DAU, lưu lượng đỉnh gấp 3 lần trung bình và p99 yêu cầu dưới 150 ms. Với bài toán liên quan tới **{title}**, bạn sẽ ước lượng con số nào trước tiên và chọn thiết kế tối thiểu ra sao để tránh over-engineering?",
                "",
                "Bạn cứ trả lời ngắn gọn theo cấu trúc: giả định -> con số -> kiến trúc -> 1 đánh đổi lớn nhất. Mình sẽ chấm và hỏi đào sâu tiếp.",
            ]
        )

    if intent == TurnIntent.QUIZ_COACH.value:
        options = quiz.get("options") or []
        opts_md = "\n".join(f"{idx + 1}. {opt}" for idx, opt in enumerate(options))
        return "\n".join(
            [
                f"Cùng kiểm tra nhanh kiến thức bài **{title}**:",
                "",
                f"**Câu hỏi**: {quiz.get('question', '')}",
                opts_md,
                "",
                "Bạn chọn đáp án nào và giải thích ngắn phép tính của bạn? Mình sẽ đối chiếu ngay.",
            ]
        )

    if intent == TurnIntent.WAR_ROOM.value:
        return "\n".join(
            [
                f"### Production War-Room SEV-1 — {title}",
                "",
                "**Tình huống sự cố**: Hệ thống đang ghi nhận `p99` tăng vọt từ `45 ms` lên `3,800 ms`, tỷ lệ lỗi `5xx` đạt `18%`, và `DB connection pool` bão hòa ở `100%` trong khi tải đọc chỉ tăng `2.5x`.",
                "",
                "### Tín hiệu telemetry ưu tiên kiểm tra",
                "- Saturation: độ sâu hàng đợi connection pool, số goroutine/thread đang block chờ I/O, và `cache hit ratio`.",
                "- Latency breakdown: tách rõ thời gian chờ ở `load balancer`, ứng dụng, và câu truy vấn chậm trên database.",
                "- Blast radius: xác định endpoint nào đang chiếm hơn 70% kết nối để cô lập ngay.",
                "",
                "### Bước mitigation giảm thiểu thiệt hại (ưu tiên MTTR < 5 phút)",
                "- Bật `circuit breaker` và `load shedding` (trả `429`/`503` nhanh cho traffic không thiết yếu) thay vì để request xếp hàng gây `retry storm`.",
                "- Giảm `timeout` nội bộ, áp dụng `jitter` cho retry và kiểm tra kịch bản `rollback` bản deploy gần nhất.",
                "",
                "### Câu hỏi triage cho bạn",
                "- Trong 3 phút đầu của sự cố này, bạn sẽ chọn lệnh mitigation nào trước để cứu hệ thống, và bạn cần thêm metric nào trước khi kết luận nguyên nhân gốc rễ trong bản blameless postmortem?",
            ]
        )

    if intent == TurnIntent.CODE_REVIEW.value:
        return "\n".join(
            [
                f"### Staff Engineer Code Review & Refactor — {title}",
                "",
                "**Kết luận trước**: Đoạn thiết kế/code điển hình ở mức Junior thường gãy ở 3 điểm khi chạy đồng thời trong production: thiếu `idempotency key`, không giới hạn `timeout`/retry gây nghẽn tài nguyên, và truy vấn `N+1` trong vòng lặp.",
                "",
                "### Điểm lỗi ưu tiên sửa (Before -> After)",
                "- **Before (Fragile)**: gọi dịch vụ phụ thuộc không đặt `timeout`, retry ngay lập tức trong vòng lặp đồng bộ, ghi trạng thái không có khóa chống trùng lặp.",
                "- **After (Senior/Production)**: gắn `idempotency_key` ở ranh giới API, đặt `timeout` rõ ràng kèm `exponential backoff + jitter`, tách ghi bất đồng bộ qua hàng đợi có `dead-letter queue`, và viết unit/integration test mô phỏng lỗi timeout + duplicate request.",
                "",
                "### Kiểm chứng & Trade-off",
                "- Trade-off: tăng nhẹ độ phức tạp lưu khóa `idempotency` (TTL 24h) nhưng loại bỏ hoàn toàn rủi ro `double-charge` hoặc sai lệch dữ liệu khi client retry.",
                "- Bạn hãy dán đoạn code hoặc diff cụ thể của bạn vào đây để mình chỉ rõ từng dòng có nguy cơ race condition và viết lại bản refactor gọn nhất.",
            ]
        )

    if intent == TurnIntent.RFC_RESEARCH.value:
        return "\n".join(
            [
                f"### Engineering RFC / ADR — {title}",
                "",
                "### 1. Bối cảnh & Yêu cầu phi chức năng",
                "- Giả định tải mục tiêu: `10,000 QPS` đỉnh, `p99 < 120 ms`, SLA `99.95%`, chịu được mất 1 availability zone mà không mất dữ liệu đã xác nhận.",
                "",
                "### 2. Ma trận so sánh 3 phương án (Trade-offs)",
                "- **Phương án A (Đơn giản / Single-node + Read Replica)**: chi phí vận hành thấp, độ trễ thấp, nhưng bị giới hạn khi tải ghi vượt ngưỡng `15,000 write QPS`.",
                "- **Phương án B (Cache-Aside + Async Queue)**: giảm `85–90%` tải đọc DB và làm phẳng đỉnh tải ghi, đánh đổi bằng `eventual consistency` và bài toán xử lý `cache invalidation`.",
                "- **Phương án C (Multi-Region Active-Active)**: độ sẵn sàng cao nhất nhưng chi phí hạ tầng và độ phức tạp `conflict resolution` tăng gấp 3 lần.",
                "",
                "### 3. Failure Modes, Observability & Kế hoạch Rollout",
                "- Triển khai theo pha `canary 5% -> 25% -> 100%` gắn chặt với alert `p99`, `error_rate`, `queue_lag` và đường `rollback` tức thời trong < 2 phút.",
                "- Bạn muốn chốt trọng số cho tiêu chí nào cao nhất (Latency, Consistency, Ops Burden hay Cost) để mình khóa quyết định ADR?",
            ]
        )

    if intent == TurnIntent.VISUAL_ANATOMY.value:
        return "\n".join(
            [
                f"### Visual Anatomy Lab — {title}",
                "",
                "```mermaid",
                "flowchart LR",
                '  Client["Client Request (10k QPS)"] --> Edge["Edge / Rate Limiter"]',
                '  Edge --> Cache["L1/L2 Cache (Hit 90%)"]',
                '  Cache -->|"Miss 10%"| DB["Primary Storage (p99 18ms)"]',
                '  Edge -->|"Over Limit"| Drop["HTTP 429 Shed"]',
                "```",
                "",
                "### Giải phẫu luồng dữ liệu & Điểm nghẽn",
                f"- **Cơ chế cốt lõi**: {lead}",
                *[f"- {item}" for item in takeaways],
                *(["- **Số liệu tham chiếu**: " + sim_line] if sim_line else []),
                "",
                "### Câu hỏi quan sát trên sơ đồ",
                "- Nếu tỷ lệ cache hit tụt từ `90%` xuống `50%` trong 30 giây, nút nào trong sơ đồ trên sẽ bão hòa đầu tiên và độ trễ `p99` thay đổi theo quy luật nào?",
            ]
        )

    # Standard grounded Q&A fallback
    tool_notes = []
    for res in tool_results:
        if res.get("ok") and isinstance(res.get("data"), dict):
            tool_notes.append(str(res["data"]))

    lines = [
        f"**Kết luận ngắn ({title})**: {lead}",
        "",
        "### Điểm cốt lõi áp dụng cho câu hỏi của bạn",
        *[f"- {item}" for item in takeaways],
    ]
    if sim_line:
        lines.extend(["", "### Con số tham chiếu", f"- {sim_line}"])
    if tool_notes:
        lines.extend(["", "### Kết quả công cụ", *[f"- `{note}`" for note in tool_notes]])
    lines.extend(
        [
            "",
            f"*(Lưu ý: Hệ thống đang dùng chế độ gia sư có căn cứ nội bộ do chưa cấu hình API key LLM cho câu hỏi: `{user_message[:120]}`. Bạn có thể cấu hình LLM trong `/settings` để mở khóa hội thoại tự do đầy đủ.)*",
        ]
    )
    return "\n".join(lines)


async def _try_configured_llm(
    *,
    system_prompt: str,
    messages: list[dict[str, str]],
    llm_callable: Any | None,
    fallback_llm_callables: list[Any] | None = None,
    budget_guard: CallBudgetGuard | None = None,
) -> tuple[str | None, bool, dict[str, Any]]:
    """Invoke primary + fallback LLM callables with retry, refusal detection, and call limits."""
    candidates: list[Any] = []
    if callable(llm_callable):
        candidates.append(
            lambda fn=llm_callable: fn(system_prompt=system_prompt, messages=messages)
        )
    for fb in fallback_llm_callables or []:
        if callable(fb):
            candidates.append(
                lambda fn=fb: fn(system_prompt=system_prompt, messages=messages)
            )

    if candidates:
        try:
            text, meta = await invoke_with_model_fallbacks(
                candidates,
                retry_policy=RetryPolicy(max_retries=2, backoff_factor=2.0, initial_delay=0.01),
                budget_guard=budget_guard,
            )
            return (text, True, meta) if text else (None, False, meta)
        except CallLimitExceededError as exc:
            logger.warning("Model call budget exceeded: %s", exc)
            return None, False, {"errors": [str(exc)], "budget_exceeded": True}

    try:
        from deeptutor.services.llm.config import get_llm_config
        from deeptutor.services.llm.factory import complete_with_config

        cfg = get_llm_config()
        if not getattr(cfg, "api_key", None) and not getattr(cfg, "base_url", None):
            return None, False, {"attempts": 0}
        if not getattr(cfg, "model", None):
            return None, False, {"attempts": 0}

        if budget_guard is not None:
            budget_guard.consume_model_call()

        user_prompt = messages[-1]["content"] if messages else ""
        reply = await complete_with_config(
            config=cfg,
            prompt=user_prompt,
            system_prompt=system_prompt,
            messages=messages,
            max_retries=1,
            retry_delay=0.5,
        )
        text = str(reply or "").strip()
        return (text, True, {"attempts": 1}) if text else (None, False, {"attempts": 1})
    except Exception as exc:
        logger.warning("LLM unavailable for Senior Dev Tutor, falling back to grounded mode: %s", exc)
        return None, False, {"errors": [str(exc)]}


async def tutor_node(state: DeepTutorState, config: RunnableConfig) -> dict[str, Any]:
    """Generate the tutor reply (LLM-backed with fault-tolerant fallbacks, grounded fallback otherwise)."""
    configurable = (config or {}).get("configurable", {})
    emitter: AgentEventEmitter | None = configurable.get("emitter")
    llm_callable = configurable.get("llm_callable")
    fallback_llm_callables = configurable.get("fallback_llm_callables")
    budget_guard: CallBudgetGuard | None = configurable.get("budget_guard")
    max_context_tokens = int(configurable.get("max_context_tokens", 16_000))

    if emitter is not None:
        await emitter.stage("tutor", "Đang suy nghĩ…")

    dossier = dict(state.get("lesson_dossier") or {})
    intent = str(state.get("intent") or TurnIntent.TUTOR_QA.value)
    skill_name = str(state.get("selected_skill") or "")
    skill_pack = SKILL_PACKS.get(skill_name)
    skill_guidance = skill_pack.guidance if skill_pack else ""
    repair_feedback = str(state.get("repair_feedback") or "")

    # Map-Reduce fan-in: synthesize completed parallel `Send()` specialist branches
    specialist_findings = [
        item
        for item in list(state.get("specialist_findings") or [])
        if isinstance(item, dict) and item != TURN_RESET_SENTINEL
    ]
    subagents = list(state.get("subagents") or [])
    if specialist_findings:
        by_id = {str(f.get("id") or ""): f for f in specialist_findings if f.get("id")}
        merged_subagents: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for sa in subagents:
            sid = str(sa.get("id") or "")
            if sid in by_id:
                f = by_id[sid]
                seen_ids.add(sid)
                merged_subagents.append(
                    {
                        "id": sid,
                        "name": str(f.get("name") or sa.get("name") or "Specialist"),
                        "role": str(f.get("role") or sa.get("role") or ""),
                        "status": str(f.get("status") or "complete"),
                        "tool_calls_count": int(f.get("tool_calls_count", 1)),
                        "summary": str(f.get("summary") or sa.get("summary") or ""),
                    }
                )
            else:
                merged_subagents.append(dict(sa))
        for sid, f in by_id.items():
            if sid not in seen_ids:
                merged_subagents.append(
                    {
                        "id": sid,
                        "name": str(f.get("name") or "Specialist"),
                        "role": str(f.get("role") or ""),
                        "status": str(f.get("status") or "complete"),
                        "tool_calls_count": int(f.get("tool_calls_count", 1)),
                        "summary": str(f.get("summary") or ""),
                    }
                )
        subagents = merged_subagents
        if emitter is not None:
            await emitter.subagent_update(subagents)

        specialist_notes = "\n".join(
            f"- [{f.get('name', 'Specialist')}]: {f.get('summary', '')}"
            for f in specialist_findings[:4]
            if f.get("summary")
        )
        if specialist_notes:
            skill_guidance = (
                f"{skill_guidance}\n\nParallel specialist findings:\n{specialist_notes}".strip()
            )

    compaction_meta: dict[str, Any] = {}
    system_prompt, messages = assemble_tutor_messages(
        user_message=str(state.get("user_message") or ""),
        lesson_dossier=dossier,
        intent=intent,
        skill_guidance=skill_guidance,
        history=list(state.get("history") or []),
        completed_lessons=list(state.get("completed_lessons") or []),
        repair_feedback=repair_feedback,
        language=str(state.get("language") or "vi"),
        learner_memory_summary=str(state.get("learner_memory_summary") or ""),
        session_id=str(state.get("session_id") or "default"),
        max_context_tokens=max_context_tokens,
        compaction_out=compaction_meta,
    )
    if emitter is not None and compaction_meta.get("compacted"):
        await emitter.compaction_notice(compaction_meta)

    llm_text, used_llm, _call_meta = await _try_configured_llm(
        system_prompt=system_prompt,
        messages=messages,
        llm_callable=llm_callable,
        fallback_llm_callables=fallback_llm_callables,
        budget_guard=budget_guard,
    )

    if llm_text:
        draft = llm_text
        outcome = TerminalOutcome.COMPLETED.value
    else:
        draft = _build_grounded_fallback(
            user_message=str(state.get("user_message") or ""),
            intent=intent,
            dossier=dossier,
            sim_snapshot=dict(state.get("simulation_snapshot") or {}),
            tool_results=list(state.get("tool_results") or []),
        )
        outcome = TerminalOutcome.FALLBACK.value

    # Advance active todo plan into verification stage
    todos = list(state.get("todos") or [])
    if len(todos) >= 3:
        todos = [
            {**dict(t), "status": "completed" if idx < 2 else "in_progress", "active_form": t.get("content", "") if idx == 2 else ""}
            for idx, t in enumerate(todos)
        ]
        if emitter is not None:
            await emitter.todos_update(todos)

    return {
        "draft_answer": draft,
        "used_llm": used_llm,
        "model_calls": int(state.get("model_calls", 0)) + (1 if used_llm else 0),
        "context_compaction": compaction_meta,
        "todos": todos,
        "subagents": subagents,
        "needs_repair": False,
        "repair_feedback": "",
        "terminal_outcome": outcome,
        "node_trace": ["tutor"],
    }
