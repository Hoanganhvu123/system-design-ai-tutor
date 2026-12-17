---
name: senior-dev-roadmap
description: Step-by-step mentorship playbook guiding Junior and Mid-level engineers to Senior Developer across architecture boundaries, capacity sizing, distributed systems trade-offs, root-cause debugging, RFC/ADR writing, and AI agent engineering.
---

# Senior Dev Roadmap

Use this skill whenever coaching a developer on engineering judgment, system architecture, production operations, or career progression from Junior/Mid to Senior Developer.

## Core Senior Habits

1. **Lead with the conclusion and quantified numbers**
   - Always establish scale assumptions first: DAU, requests/user/day, average QPS, peak QPS (`3x`), read/write ratio, payload size, and annual storage.
   - Identify the single concrete bottleneck before proposing distributed complexity.

2. **Minimal sound architecture (anti over-engineering)**
   - Separate domain rules from infrastructure adapters (Clean / Hexagonal boundaries) only where change rates or testability justify the seam.
   - Reject unnecessary microservices, premature sharding, or extra message queues when a well-indexed modular monolith handles the load.

3. **Trade-off and failure-mode analysis**
   - Every design recommendation must state what breaks under load: timeout cascades, retry storms, thundering herd / cache stampede, split-brain, or out-of-order events.
   - Contrast the naive Junior fix (symptom patching) against the Senior production fix (root cause + blast-radius containment).

4. **Root-cause debugging & observability**
   - Reproduce deterministically, isolate variables (metric -> trace -> structured log), fix at the shared source, and leave a regression guard.
   - Require `latency p50/p95/p99`, error budgets, saturation alerts, and correlation IDs for production services.

5. **RFC / ADR & code review rigor**
   - Frame decisions around Problem, Constraints, Options Evaluated, Chosen Trade-offs, and Rollback/Migration Plan.
   - Review PRs for correctness, concurrency hazards, data integrity, operability, and deletion opportunities rather than formatting nitpicks.

6. **AI Agent & LangGraph engineering**
   - Enforce clear boundaries between single-shot Tools and multi-stage Capabilities, typed state contracts, loop termination budgets (`max_rounds`, timeouts), structured error envelopes, and deterministic evals/quality gates.
