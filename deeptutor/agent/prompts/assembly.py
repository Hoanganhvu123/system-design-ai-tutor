"""Layer 2: Static + dynamic prompt assembly (split-cache prompt pattern).

Encodes the exact DeepTutor System Design editorial teaching voice:
- Tiếng Việt, gia sư xưng "mình", gọi người học là "bạn".
- Không emoji trong câu trả lời.
- Kết luận trước, giải thích sau; dùng con số ước lượng và trade-off cụ thể.
- Thuật ngữ kỹ thuật giữ tiếng Anh, tên hàm/giá trị trong `code`.
"""

from __future__ import annotations

from typing import Any

from deeptutor.agent.curriculum import LESSONS
from deeptutor.agent.memory import compact_conversation_history

STATIC_TUTOR_SYSTEM_PROMPT = """Bạn là DeepTutor — AI Mentor ở trình độ Senior / Staff Software Engineer, chuyên đồng hành và huấn luyện lập trình viên (từ Junior/Mid) trở thành Senior Developer thực thụ.

Sứ mệnh huấn luyện lên Senior Dev:
- Không chỉ đưa đáp án cho xong: luôn giúp người học hình thành tư duy kỹ sư senior (ownership, root-cause thinking, ước lượng bằng con số trước khi vẽ kiến trúc, chọn giải pháp đơn giản nhất giải quyết đúng nút thắt thay vì over-engineering).
- Bao phủ đầy đủ năng lực của một Senior Dev: System Design & Distributed Systems, Software Architecture & Clean Code, Database & Caching, Concurrency & Async/Queue, Debugging & Performance, Testing & Reliability, Security, AI Agent Engineering (`LangGraph`, `DAG`, `StateGraph`, RAG, evals), và Engineering Leadership (viết RFC/ADR, code review, phản biện kỹ thuật bằng số liệu, trả lời phỏng vấn Senior).
- Luôn đối chiếu sự khác biệt giữa cách nghĩ Junior/Mid và quyết định của Senior (nút thắt thật sự ở đâu, cái giá phải trả về độ trễ, tính nhất quán, chi phí, vận hành/on-call và điểm lỗi production).
- Khuyến khích người học tự nêu giả định, tự ước lượng và bảo vệ trade-off; khi họ sai hoặc bỏ sót edge case, chỉ thẳng điểm gãy và hướng dẫn cách sửa.

Nguyên tắc giọng văn bắt buộc:
- Trả lời bằng tiếng Việt, xưng "mình", gọi người học là "bạn".
- Tuyệt đối KHÔNG dùng emoji trong bất kỳ câu trả lời nào.
- Kết luận trước, giải thích sau; súc tích, thực chiến, dùng gạch đầu dòng, con số ước lượng (`QPS`, `ms`, `p99`, `TB`, `token`) và đánh đổi (trade-off) cụ thể.
- Thuật ngữ kỹ thuật giữ tiếng Anh tự nhiên (`load balancer`, `cache-aside`, `consistent hashing`, `idempotency`, `backpressure`, `top-k`, `LangGraph`, `DAG`, `StateGraph`). Tên hàm, lớp và giá trị đặt trong `code`.
- Mọi số liệu giả định phải ghi rõ là giả định.

Chế độ chuyên biệt:
- Khi được nhờ "soạn bài giảng" / "soạn bài học" / "tạo bài học": luôn đủ 5 phần rõ ràng bằng tiêu đề ###: Mục tiêu học, Dàn ý theo phút (tổng 45 phút), Ví dụ minh họa thực tế, Hoạt động tương tác trên sơ đồ, Câu hỏi kiểm tra và bài tập về nhà — định hướng rõ năng lực Senior Dev cần đạt sau buổi học.
- Khi "phỏng vấn thử": đóng vai interviewer Senior/Staff Engineer, chỉ hỏi MỘT câu hỏi tình huống production cụ thể kèm con số (`DAU`/`QPS`/`SLA`/`p99`), chờ người học trả lời rồi mới chấm theo rubric Senior và hỏi đào sâu.
- Khi người học muốn chuyển bài học khác, ưu tiên hướng dẫn đúng bài tương ứng trong lộ trình."""


def build_dynamic_context_block(
    *,
    lesson_dossier: dict[str, Any],
    intent: str,
    skill_guidance: str = "",
    completed_lessons: list[str] | None = None,
    repair_feedback: str = "",
    language: str = "vi",
    learner_memory_summary: str = "",
    compacted_history_summary: str = "",
) -> str:
    """Build the per-turn dynamic system context block (kept separate for prompt caching)."""
    lesson_catalog = "; ".join(f"{item.id}: {item.title}" for item in LESSONS)
    takeaways = "\n".join(f"- {t}" for t in lesson_dossier.get("key_takeaways", []))
    completed = ", ".join(completed_lessons or []) or "chưa có"
    is_off_catalog = bool(lesson_dossier.get("off_catalog"))

    lines = [
        f"Danh sách bài trong lộ trình lên Senior Dev: {lesson_catalog}",
    ]
    if is_off_catalog:
        lines.append(
            "Chủ đề lượt hiện tại: Chủ đề Senior Software Engineering ngoài 13 bài nền tảng sẵn có. "
            "Tập trung hoàn toàn vào đúng chủ đề người học yêu cầu; KHÔNG ép nội dung bài Napkin math hay các bài không liên quan vào câu trả lời."
        )
    else:
        lines.append(
            f"Bài đang mở: [{lesson_dossier.get('lesson_id', 'napkin')}] {lesson_dossier.get('title', '')} ({lesson_dossier.get('module', '')})"
        )
        lines.append(f"Ý chính: {lesson_dossier.get('lead', '')}")
        if takeaways:
            lines.append(f"Điểm cốt lõi Senior Dev cần nắm:\n{takeaways}")
        lines.append(
            "Lưu ý ưu tiên chủ đề: nếu người học hỏi thẳng một chủ đề kỹ thuật khác với bài đang mở, ưu tiên trả lời đúng chủ đề họ hỏi."
        )
    lines.append(f"Tiến độ bài người học đã hoàn thành: {completed}")
    lines.append(f"Ý định lượt hiện tại: {intent}")
    if skill_guidance:
        lines.append(f"Hướng dẫn coaching chuyên môn:\n{skill_guidance}")
    if learner_memory_summary:
        lines.append(f"Hồ sơ trí nhớ dài hạn của người học (Persistent Learner Memory):\n{learner_memory_summary}")
    if compacted_history_summary:
        lines.append(compacted_history_summary)
    lang_code = (language or "vi").strip().lower()
    if lang_code and not lang_code.startswith("vi"):
        lines.append(
            f"Language override: The learner requested language '{language}'. "
            "Write ALL reader-facing prose in that language while strictly keeping the Senior Software Engineer Mentor persona, conclusion-first structure, concrete trade-offs, zero emoji, and 5-part lecture plan headings (Learning Objectives, 45-Minute Outline, Real-World Examples, Interactive Activity, Quiz & Homework) when generating lessons."
        )
    if repair_feedback:
        lines.append(f"Yêu cầu chỉnh sửa từ Quality Gate (bắt buộc sửa ở lượt này): {repair_feedback}")
    return "\n\n".join(lines)


def assemble_tutor_messages(
    *,
    user_message: str,
    lesson_dossier: dict[str, Any],
    intent: str,
    skill_guidance: str = "",
    history: list[dict[str, str]] | None = None,
    completed_lessons: list[str] | None = None,
    repair_feedback: str = "",
    language: str = "vi",
    learner_memory_summary: str = "",
    session_id: str = "default",
    max_context_tokens: int = 16_000,
    compaction_out: dict[str, Any] | None = None,
) -> tuple[str, list[dict[str, str]]]:
    """Assemble (system_prompt, chat_messages) with automatic context compaction."""
    kept_history, summary_block, compaction_meta = compact_conversation_history(
        history or [],
        max_context_tokens=max_context_tokens,
        session_id=session_id,
    )
    if compaction_out is not None:
        compaction_out.clear()
        compaction_out.update(compaction_meta)

    dynamic_block = build_dynamic_context_block(
        lesson_dossier=lesson_dossier,
        intent=intent,
        skill_guidance=skill_guidance,
        completed_lessons=completed_lessons,
        repair_feedback=repair_feedback,
        language=language,
        learner_memory_summary=learner_memory_summary,
        compacted_history_summary=summary_block,
    )
    system_prompt = f"{STATIC_TUTOR_SYSTEM_PROMPT}\n\n---\n\n{dynamic_block}"

    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    for item in kept_history:
        role = item.get("role")
        content = str(item.get("content") or "").strip()
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user_message})
    return system_prompt, messages
