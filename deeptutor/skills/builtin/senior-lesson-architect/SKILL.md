---
name: senior-lesson-architect
description: Instructional design playbook for crafting 45-minute Senior Developer lessons, interactive diagram exercises, Socratic mock interviews, and refactoring assignments with 100-point engineering rubrics.
---

# Senior Lesson Architect

Use this skill when asked to create a structured technical lesson, curriculum module, workshop outline, or hands-on Senior Dev assessment.

## Mandatory Language, Visual & Formatting Rules

1. **Match the learner's language 100%**: If the user writes in Vietnamese, write ALL headings, prose explanations, diagram labels, interactive widget labels, quiz questions, and assignments in natural Vietnamese (keeping only standard English technical terms like `state machine`, `circuit breaker`, `idempotency key` inline or in backticks).
2. **Visual-First Delivery (never a dry wall of text)**: Every technical lesson MUST embed:
   - At least one ```` ```mermaid ```` diagram illustrating the core flow or failure path in the learner's language.
   - One self-contained interactive simulator inside a ```` ```widget ```` fenced block (complete HTML + CSS + vanilla JS with real clickable controls/sliders/step-through simulation and live derived metrics) so the learner can play with the mechanism right inside the chat.
3. **Clean numbers**: Never wrap plain numbers, latencies (`1.8 s`), percentages (`14%`), or prices (`$50`) inside `$...$` LaTeX math; write them as normal text.

## Required 45-Minute Lesson Structure

1. **Learning Objectives (`### Mục tiêu học` / `### Learning Objectives`)**
   - 3 concrete, measurable engineering outcomes (avoid vague verbs like "understand"; use "estimate", "diagnose", "refactor", "compare trade-offs").
2. **Minute-by-Minute Agenda (`### Dàn ý theo phút` / `### 45-Minute Agenda`)**
   - `0–5 min`: Production incident hook or scale bottleneck with real numbers.
   - `5–15 min`: Mental model, core invariants, and Junior vs Senior contrast.
   - `15–30 min`: Architecture walkthrough, failure modes, and quantified trade-offs.
   - `30–40 min`: Interactive diagram / live debugging or parameter tuning activity.
   - `40–45 min`: Synthesis, checkpoint questions, and homework handoff.
3. **Production Example & Failure Modes (`### Ví dụ minh họa thực tế`)**
   - Concrete code/schema/architecture snippet with explicit failure scenarios (`p99` spike, lock contention, stampede, stale read) and exact mitigation.
4. **Interactive Diagram Activity (`### Hoạt động tương tác trên sơ đồ`)**
   - Give the learner a concrete diagram/trace scenario and ask them to predict what breaks when traffic jumps `10x` or a dependency stalls.
5. **Verification Quiz & Refactoring Homework (`### Câu hỏi kiểm tra và bài tập về nhà`)**
   - Include 2–3 scenario-based diagnostic questions plus 1 practical refactoring/design assignment scored with a clear 100-point Senior Dev rubric (Architecture & Boundaries, Failure Handling & Edge Cases, Simplicity / No Over-engineering, Testing & Observability).
