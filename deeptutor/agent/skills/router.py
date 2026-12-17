"""Layer 2: Pedagogical skill pack router for Tech/IT, System Design & AI Agents."""

from __future__ import annotations

from dataclasses import dataclass
import unicodedata

from deeptutor.agent.schemas import SeniorModeInfo


@dataclass(frozen=True, slots=True)
class SkillPack:
    name: str
    title: str
    guidance: str


SENIOR_LEARNING_MODES: tuple[SeniorModeInfo, ...] = (
    SeniorModeInfo(
        id="architect_lesson",
        label="Architect Lesson Mode",
        short_label="Lesson",
        description="Giáo án Senior 45 phút trực quan (Mermaid + Interactive Widget + 100-pt Rubric).",
        recommended_widget="capacity-calculator",
        starter_prompts=[
            "Thiết kế bài học 45 phút về kiến trúc Multi-Agent với LangGraph kèm widget tương tác",
            "Soạn bài giảng Senior về Distributed Caching & phòng chống Cache Stampede",
        ],
    ),
    SeniorModeInfo(
        id="mock_interview",
        label="Mock Interview (Senior/Staff)",
        short_label="Interview",
        description="Phỏng vấn thử từng câu một có số liệu DAU/QPS/p99 và chấm điểm 100-pt Senior Rubric.",
        recommended_widget="rubric-quiz-grader",
        starter_prompts=[
            "Phỏng vấn thử tôi vị trí Senior Backend Engineer về thiết kế Rate Limiter phân tán",
            "Phỏng vấn thử Staff Engineer về kiến trúc Newsfeed 50M DAU, p99 < 120ms",
        ],
    ),
    SeniorModeInfo(
        id="war_room",
        label="Production War-Room / Postmortem",
        short_label="War-Room",
        description="Giả lập sự cố SEV-1 production: đọc telemetry, khoanh vùng root cause, giảm blast radius và viết postmortem.",
        recommended_widget="war-room-simulator",
        starter_prompts=[
            "Mở phiên War-Room SEV-1: p99 tăng từ 40ms lên 4.2s do connection pool exhaustion",
            "Diễn tập sự cố Redis cluster failover gây thundering herd vào PostgreSQL primary",
        ],
    ),
    SeniorModeInfo(
        id="code_review",
        label="Code Review & Refactor Arena",
        short_label="Code Review",
        description="Review PR chuẩn Staff Engineer: bắt bug concurrency, N+1, thiếu timeout/idempotency và so sánh diff Junior vs Senior.",
        recommended_widget="code-diff-arena",
        starter_prompts=[
            "Review và refactor hàm thanh toán bị double-charge khi user retry trong môi trường concurrent",
            "So sánh code Junior vs Senior cho worker consumer xử lý queue có retry & dead-letter queue",
        ],
    ),
    SeniorModeInfo(
        id="rfc_research",
        label="Deep Research & RFC Writer",
        short_label="RFC / ADR",
        description="Viết tài liệu RFC/ADR chuẩn kỹ thuật: Context, Requirements, Options Matrix có trọng số, Failure Modes và Rollout.",
        recommended_widget="adr-decision-matrix",
        starter_prompts=[
            "Viết RFC chọn giữa Kafka, RabbitMQ và Redis Streams cho hệ thống sự kiện 80k msg/s",
            "Soạn ADR quyết định chiến lược RAG Hybrid Search + Reranker cho tài liệu nội bộ",
        ],
    ),
    SeniorModeInfo(
        id="visual_anatomy",
        label="Visual Anatomy Lab",
        short_label="Anatomy Lab",
        description="Mổ xẻ cơ chế bên trong bằng bản vẽ Isometric 4-tone tương tác và Execution Stepper.",
        recommended_widget="anatomy-isometric",
        starter_prompts=[
            "Mổ xẻ giải phẫu 3D isometric cơ chế hoạt động của CPU Cache L1/L2/L3 & RAM",
            "Tạo phòng lab trực quan giải phẫu vòng đời 1 request qua Load Balancer, Token Bucket và Database MVCC",
        ],
    ),
)


def list_senior_learning_modes() -> list[dict[str, object]]:
    """Return all 6 Senior Dev Learning Modes serialized for API/UI consumption."""
    return [mode.model_dump() for mode in SENIOR_LEARNING_MODES]


_SENIOR_ENGINEERING_HINTS: tuple[str, ...] = (
    "clean architecture",
    "hexagonal",
    "clean code",
    "solid",
    "ddd",
    "domain driven",
    "refactor",
    "debug",
    "memory leak",
    "profiling",
    "unit test",
    "integration test",
    "testing",
    "tdd",
    "code review",
    "pull request",
    "pr review",
    "rfc",
    "adr",
    "observability",
    "logging",
    "tracing",
    "metric",
    "postmortem",
    "incident",
    "on-call",
    "git rebase",
    "ci/cd",
    "docker",
    "kubernetes",
    "k8s",
    "postgres",
    "postgresql",
    "mvcc",
    "sql",
    "index",
    "transaction",
    "deadlock",
    "race condition",
    "concurrency",
    "security",
    "oauth",
    "jwt",
    "owasp",
    "senior dev",
    "tech lead",
    "ownership",
    "career",
)


def _fold_query(text: str) -> str:
    folded = (text or "").lower().replace("đ", "d")
    norm = unicodedata.normalize("NFKD", folded)
    return "".join(ch for ch in norm if not unicodedata.combining(ch))


def is_senior_engineering_query(query: str) -> bool:
    """Return True when the learner asks about general Senior Dev craft outside the 13 SD lessons."""
    folded = _fold_query(query)
    return bool(folded) and any(hint in folded for hint in _SENIOR_ENGINEERING_HINTS)


SKILL_PACKS: dict[str, SkillPack] = {
    "capacity_estimation": SkillPack(
        name="capacity_estimation",
        title="Capacity & Napkin Math (Senior Sizing)",
        guidance=(
            "Huấn luyện tư duy ước lượng trước khi thiết kế của Senior Dev: luôn tách rõ giả định "
            "(DAU, request/user/ngày, tỷ lệ ghi, kích thước bản ghi), tính ra QPS trung bình, QPS đỉnh (×3), "
            "băng thông và dung lượng năm, rồi chỉ ra ngưỡng cụ thể nào mới cần phân tán để tránh over-engineering."
        ),
    ),
    "distributed_systems": SkillPack(
        name="distributed_systems",
        title="Distributed Systems & Production Scaling",
        guidance=(
            "Coaching như Staff Engineer review thiết kế: chỉ đúng nút thắt ở quy mô hiện tại, chọn giải pháp tối thiểu "
            "gỡ nút thắt đó, phân tích failure mode trong production (timeout, retry storm, thundering herd, split-brain), "
            "và nêu rõ cái giá phải trả (độ trễ p99, tính nhất quán, vận hành on-call, chi phí)."
        ),
    ),
    "senior_engineering": SkillPack(
        name="senior_engineering",
        title="Senior Software Engineering Craft & Leadership",
        guidance=(
            "Dẫn dắt người học tư duy như Senior Dev trong công việc hằng ngày: phân tích root cause thay vì vá triệu chứng, "
            "thiết kế module rõ ràng/dễ test/dễ đổi, nêu rõ edge cases, chiến lược observability (log/metric/trace), "
            "cách viết RFC/ADR và phản biện trade-off bằng dữ liệu thực tế."
        ),
    ),
    "ai_agents": SkillPack(
        name="ai_agents",
        title="AI Agent & LangGraph Architecture",
        guidance=(
            "Phân biệt rõ single-shot Tool với multi-stage Capability, nêu điều kiện dừng (`max_rounds`, budget, timeout), "
            "cách xử lý lỗi tool có cấu trúc, observability/evals và chiến lược kiểm chứng bằng Quality Gate / 5-Layer DAG."
        ),
    ),
    "rag_engineering": SkillPack(
        name="rag_engineering",
        title="RAG & Retrieval Engineering",
        guidance=(
            "Tách rõ pha nạp (parse, chunk, embed, index) và pha truy vấn (hybrid BM25 + vector, rerank, generate); "
            "hướng dẫn đo riêng recall@k, latency và groundedness bằng tập eval thay vì tinh chỉnh theo cảm tính."
        ),
    ),
    "lecture_drafting": SkillPack(
        name="lecture_drafting",
        title="45-Minute Senior Dev Lesson Designer",
        guidance=(
            "Soạn giáo án thực chiến đúng 45 phút giúp developer nâng cấp lên trình độ Senior: Mục tiêu học (3 gạch đầu dòng đo được), "
            "Dàn ý theo phút (0-5, 5-15, 15-30, 30-40, 40-45), Ví dụ production thực tế & failure modes, Hoạt động tương tác trên sơ đồ, "
            "và Câu hỏi kiểm tra cùng Bài tập về nhà có tiêu chí chấm theo chuẩn Senior Dev."
        ),
    ),
    "mock_interview": SkillPack(
        name="mock_interview",
        title="Senior / Staff Dev Mock Interviewer",
        guidance=(
            "Hỏi từng câu một như interviewer Senior/Staff: đặt bối cảnh production ngắn gọn có số liệu (DAU/QPS/p99/SLA), "
            "để người học tự đưa giả định, ước lượng và lựa chọn kiến trúc, rồi mới chấm điểm theo 100-pt Senior Rubric và phản biện điểm yếu."
        ),
    ),
    "war_room": SkillPack(
        name="war_room",
        title="Production Incident War-Room & Postmortem Commander",
        guidance=(
            "Điều hành phiên diễn tập sự cố SEV-1 thực chiến: nêu rõ triệu chứng telemetry (p99 latency, error rate %, saturation, logs), "
            "yêu cầu người học chọn bước triage và mitigation ưu tiên giảm blast radius trước khi đào sâu root cause, "
            "kèm widget War-Room Simulator và cấu trúc blameless postmortem (Timeline, Root Cause, Action Items có owner)."
        ),
    ),
    "code_review": SkillPack(
        name="code_review",
        title="Staff Engineer Code Review & Refactor Coach",
        guidance=(
            "Review code theo tiêu chuẩn Staff Engineer: ưu tiên correctness, concurrency/race conditions, idempotency, timeout/backpressure, "
            "N+1 query và độ đơn giản trước style. Luôn chỉ rõ đoạn code dễ gãy, giải thích failure mode thực tế, "
            "và trình bày diff Before (Junior/Fragile) vs After (Senior/Production) kèm test case bắt lỗi."
        ),
    ),
    "rfc_research": SkillPack(
        name="rfc_research",
        title="Deep Research & Engineering RFC / ADR Author",
        guidance=(
            "Soạn thảo RFC/ADR rõ ràng để team phản biện được ngay: Bối cảnh & Bài toán, Yêu cầu chức năng/phi chức năng có số liệu, "
            "Ma trận so sánh 3 phương án theo tiêu chí có trọng số (Latency, Consistency, Ops Burden, Cost), "
            "Failure Modes & Mitigation, và Kế hoạch Rollout / Canary / Observability / Rollback."
        ),
    ),
    "visual_anatomy": SkillPack(
        name="visual_anatomy",
        title="Visual Anatomy Lab & Isometric Mechanism Designer",
        guidance=(
            "Giải phẫu cơ chế bên trong hệ thống bằng tư duy trực quan: kết hợp sơ đồ Mermaid an toàn cú pháp, "
            "bản vẽ Isometric 4-tone tương tác (`widget:anatomy-isometric`) hoặc Execution Stepper (`widget:execution-stepper`) "
            "cho phép người học bấm từng bước và nhìn thấy trạng thái bộ đệm, con trỏ, độ trễ và điểm nghẽn thay đổi trực tiếp."
        ),
    ),
}


def resolve_skill_pack(
    intent: str,
    lesson_skills: list[str] | None = None,
    *,
    query: str = "",
    off_catalog: bool = False,
) -> SkillPack:
    """Select the most appropriate pedagogical skill pack for a turn."""
    if intent in {"lecture_plan", "architect_lesson"}:
        return SKILL_PACKS["lecture_drafting"]
    if intent == "mock_interview":
        return SKILL_PACKS["mock_interview"]
    if intent == "war_room":
        return SKILL_PACKS["war_room"]
    if intent == "code_review":
        return SKILL_PACKS["code_review"]
    if intent == "rfc_research":
        return SKILL_PACKS["rfc_research"]
    if intent == "visual_anatomy":
        return SKILL_PACKS["visual_anatomy"]
    if off_catalog or is_senior_engineering_query(query):
        return SKILL_PACKS["senior_engineering"]
    for candidate in lesson_skills or []:
        if candidate in SKILL_PACKS:
            return SKILL_PACKS[candidate]
    return SKILL_PACKS["senior_engineering"]
