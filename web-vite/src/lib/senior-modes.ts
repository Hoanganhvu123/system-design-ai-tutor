/**
 * Canonical 6 Senior Dev Learning Modes (1-click chat personas / workflows).
 * Mirrors backend `SENIOR_LEARNING_MODES` in `deeptutor/agent/skills/router.py`.
 */

export type SeniorLearningModeId =
  | "architect_lesson"
  | "mock_interview"
  | "war_room"
  | "code_review"
  | "rfc_research"
  | "visual_anatomy";

export interface SeniorLearningModeDef {
  id: SeniorLearningModeId;
  label: string;
  shortLabel: string;
  description: string;
  recommendedWidget: string;
  /** Compact coaching directive prepended cleanly when sending from /chat. */
  promptPrefix: string;
  starterPrompts: string[];
}

export const SENIOR_LEARNING_MODES: readonly SeniorLearningModeDef[] = [
  {
    id: "architect_lesson",
    label: "Architect Lesson",
    shortLabel: "Lesson",
    description:
      "Bài giảng Senior 45 phút trực quan: Mermaid + Widget tương tác + Bài tập chấm theo 100-pt Rubric.",
    recommendedWidget: "widget:calculator",
    promptPrefix:
      "[Senior Mode: Architect Lesson — Thiết kế bài học 45 phút có sơ đồ ```mermaid an toàn cú pháp, 1 widget tương tác ```widget:calculator hoặc ```widget:stepper, ví dụ production & bài tập có 100-pt Senior Rubric.]",
    starterPrompts: [
      "Thiết kế bài học 45 phút về kiến trúc Multi-Agent với LangGraph kèm widget tương tác",
      "Soạn bài giảng Senior về Distributed Caching & phòng chống Cache Stampede",
    ],
  },
  {
    id: "mock_interview",
    label: "Mock Interview",
    shortLabel: "Interview",
    description:
      "Phỏng vấn thử Senior/Staff: hỏi từng câu có số liệu DAU/QPS/p99, chờ trả lời rồi chấm 100-pt Rubric.",
    recommendedWidget: "widget-json (rubric)",
    promptPrefix:
      "[Senior Mode: Mock Interview (Senior/Staff) — Đóng vai Staff Interviewer, đặt MỘT câu hỏi tình huống production có số liệu DAU/QPS/p99/SLA, chờ người học trả lời rồi chấm bằng ```widget-json type:rubric 100 điểm và hỏi đào sâu.]",
    starterPrompts: [
      "Phỏng vấn thử tôi vị trí Senior Backend Engineer về thiết kế Distributed Rate Limiter",
      "Phỏng vấn thử Staff Engineer về kiến trúc Newsfeed 50M DAU, p99 < 120ms",
    ],
  },
  {
    id: "war_room",
    label: "War-Room SEV-1",
    shortLabel: "War-Room",
    description:
      "Diễn tập sự cố production: telemetry p99/5xx, giảm blast radius, tìm root cause và viết Postmortem.",
    recommendedWidget: "widget:war-room",
    promptPrefix:
      "[Senior Mode: Production War-Room / Postmortem — Mở tình huống sự cố SEV-1 kèm số liệu telemetry (p99, 5xx %, saturation), nhúng 1 ```widget:war-room có nút mitigation thực chiến, hỏi người học chọn bước triage ưu tiên MTTR trước khi phân tích root cause và blameless postmortem.]",
    starterPrompts: [
      "Mở phiên War-Room SEV-1: p99 tăng từ 40ms lên 4.2s do connection pool exhaustion",
      "Diễn tập sự cố Redis failover gây thundering herd vào PostgreSQL primary",
    ],
  },
  {
    id: "code_review",
    label: "Code Review",
    shortLabel: "Code Review",
    description:
      "Review PR chuẩn Staff: bắt lỗi race condition, N+1, thiếu timeout/idempotency & diff Before/After.",
    recommendedWidget: "widget-json (code-diff)",
    promptPrefix:
      "[Senior Mode: Code Review & Refactor Arena — Review chuẩn Staff Engineer: ưu tiên correctness, concurrency, idempotency, timeout/backpressure, N+1 và simplicity; nhúng ```widget-json type:code-diff so sánh Junior (Before) vs Senior (After) kèm hotspots & test case.]",
    starterPrompts: [
      "Review & refactor hàm thanh toán bị double-charge khi user retry trong môi trường concurrent",
      "So sánh code Junior vs Senior cho consumer xử lý queue có retry & dead-letter queue",
    ],
  },
  {
    id: "rfc_research",
    label: "RFC & Research",
    shortLabel: "RFC / ADR",
    description:
      "Soạn thảo RFC/ADR thực chiến: Context, Requirements, Options Matrix có trọng số, Rollout & Rollback.",
    recommendedWidget: "widget-json (matrix)",
    promptPrefix:
      "[Senior Mode: Deep Research & RFC Writer — Viết RFC/ADR chuẩn kỹ thuật gồm Context, NFR có số liệu, nhúng ```widget-json type:matrix so sánh 3 phương án theo trọng số, Failure Modes và kế hoạch Canary Rollout / Observability / Rollback.]",
    starterPrompts: [
      "Viết RFC chọn giữa Kafka, RabbitMQ và Redis Streams cho hệ thống 80k msg/s",
      "Soạn ADR chọn chiến lược RAG Hybrid Search + Reranker cho tài liệu kỹ thuật",
    ],
  },
  {
    id: "visual_anatomy",
    label: "Visual Anatomy Lab",
    shortLabel: "Anatomy Lab",
    description:
      "Mổ xẻ cơ chế bên trong bằng bản vẽ 3D Isometric 4-tone tương tác (`window.DTIso`).",
    recommendedWidget: "widget:anatomy",
    promptPrefix:
      '[Senior Mode: Visual Anatomy Lab — KHÔNG gọi bất kỳ read_skill nào; trả lời trực tiếp trong 1 lượt đúng 100% chủ đề người dùng hỏi bằng tiếng Việt. Bắt buộc nhúng 1 sơ đồ ```mermaid an toàn cú pháp và 1 khối 3D ```widget:anatomy gọi engine Industrial CAD có sẵn: `const rig = window.DTIso.createRig(svg, {fig:"Fig 01", title:"..."}).plate({x,y,w,d,label}).box({x,y,z,w,d,h,tone,label,sublabel,detail,highlight}).cylinder({x,y,z,r,h,tone,label,sublabel,detail,highlight}).pipe([[x1,y1,z1],[x2,y2,z2]], {tone,animate:true,speed}).gauge({value,max,unit,label,warnAt,errAt}).render()` (dùng `tone:"neutral"` cho các khối không active để giữ thẩm mỹ CAD tối giản, chỉ bật `highlight:true` + `tone:"accent"|"ok"|"warn"|"err"` cho khối thuộc luồng đang chạy; thêm `detail` ngắn gọn để user nhấp vào từng khối 3D xem thuyết minh ở Telemetry Dock dưới SVG; đặt 3–4 nút kịch bản trên 1 hàng gọn + slider thông số nếu phù hợp).]',
    starterPrompts: [
      "Mổ xẻ giải phẫu 3D isometric cơ chế hoạt động của CPU Cache L1/L2/L3 & RAM",
      "Tạo phòng lab trực quan giải phẫu vòng đời 1 request qua Load Balancer, Token Bucket và MVCC",
    ],
  },
];

export function getSeniorLearningMode(
  id: SeniorLearningModeId | null | undefined,
): SeniorLearningModeDef | null {
  if (!id) return null;
  return SENIOR_LEARNING_MODES.find((m) => m.id === id) ?? null;
}

export function applySeniorModeToPrompt(
  rawText: string,
  modeId: SeniorLearningModeId | null | undefined,
): string {
  const trimmed = rawText.trim();
  const mode = getSeniorLearningMode(modeId);
  if (!mode || !trimmed) return rawText;
  if (trimmed.startsWith("[Senior Mode:")) return rawText;
  return `${mode.promptPrefix}\n\n${trimmed}`;
}

export interface ParsedSeniorModePrompt {
  modeLabel: string | null;
  body: string;
}

/**
 * Extract the hidden `[Senior Mode: <Label> — ...]` directive from a stored
 * user chat message so the UI can render a compact badge + clean prompt text.
 */
export function parseSeniorModePrefix(content: string): ParsedSeniorModePrompt {
  const match = content.match(/^\[Senior Mode:\s*([^\]—–\n]+?)(?:\s+[—–]\s+[^\]]*)?\]\s*\n\n([\s\S]*)$/);
  if (!match) {
    return { modeLabel: null, body: content };
  }
  return {
    modeLabel: match[1].trim(),
    body: match[2],
  };
}
