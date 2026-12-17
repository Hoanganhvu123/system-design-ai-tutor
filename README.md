<div align="center">

<h1>System Design AI Tutor — Senior Dev Mentor Studio</h1>

<p><strong>A pure LangGraph 1.2 Native 5-Layer Agent &amp; Interactive Studio engineered to guide developers from Mid-level to Senior Engineer mastery.</strong></p>

[![LangGraph](https://img.shields.io/badge/LangGraph-1.2_Native_DAG-1f2937?style=flat-square)](deeptutor/agent/graph.py)
[![React + Vite](https://img.shields.io/badge/Frontend-React_19_+_Vite_SPA-0f766e?style=flat-square)](web-vite/package.json)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI_+_SSE-b45309?style=flat-square)](deeptutor/api/routers/system_design_tutor.py)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue?style=flat-square)](LICENSE)

[Showcase](#-visual-showcase) · [Architecture](#-architecture-5-layer-langgraph-dag) · [Features](#-key-features) · [Installation](#-installation--setup) · [Usage & Build](#-running--building) · [Testing](#-verification--testing)

</div>

---

## Visual Showcase

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>System Design Studio, Interactive Simulators &amp; LangGraph Time-Travel</strong>
      <br/><br/>
      <img src="public/system-design-time-travel.png" alt="System Design Studio with Napkin Math Simulator, Time-Travel Checkpoints, and 100-pt Senior Rubric" width="100%"/>
      <p><em>13-lesson interactive curriculum, deterministic Napkin Math / QPS / Caching / Sharding simulators, LangGraph Time-Travel Replay &amp; Fork, and live Agent Plan + 100-point Senior Engineering Rubric.</em></p>
    </td>
    <td width="50%" valign="top">
      <strong>Editorial Chat Studio (Light Mode · Lora Typography · Senior Modes)</strong>
      <br/><br/>
      <img src="public/chat-light-lora.png" alt="Editorial Chat Studio with 6 Senior Dev Learning Modes and Mermaid Flowcharts" width="100%"/>
      <p><em>Warm editorial paper canvas with Lora headings, unified workspace sidebar, 6 Senior Dev learning modes, Studio interactive widgets, and auto-repaired Mermaid diagrams.</em></p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Anatomy Isometric Lab (4-Tone Interactive Hardware &amp; LLM Rigs)</strong>
      <br/><br/>
      <img src="public/anatomy-llm-transformer.png" alt="Anatomy Isometric Lab showing 4-tone isometric LLM Core & Transformer rig" width="100%"/>
      <p><em>Interactive 4-tone isometric SVG apparatus rigs for <strong>LLM Core &amp; Transformer Inference</strong> (BPE + RoPE, Prefill QKV, Decode + KV Cache, SwiGLU FFN, 128K KV Pressure), <strong>Network Edge Switchboard</strong>, and <strong>CPU &amp; Memory Rig</strong>.</em></p>
    </td>
    <td width="50%" valign="top">
      <strong>Claude Desktop Unified Sidebar · Dark Mode</strong>
      <br/><br/>
      <img src="public/chat-dark-mode.png" alt="Unified Sidebar and Dark Mode Chat Workspace" width="100%"/>
      <p><em>Matte charcoal workspace with grouped conversation history, workspace/library/folder shelves, and seamless light/dark mode toggle.</em></p>
    </td>
  </tr>
  <tr>
    <td colspan="2" valign="top">
      <strong>PDF Studio · Luka-Loop (<code>kiencang/skill-luka-loop</code> v1.0.40) — Layout-Preserving EN→VI PDF Translation &amp; Figure Extraction</strong>
      <br/><br/>
      <img src="public/pdf-studio-luka-loop.png" alt="PDF Studio Luka-Loop Side-by-Side Original English PDF vs Layout-Preserving Vietnamese HTML with Auto-QA" width="100%"/>
      <p><em>PyMuPDF raster + vector figure extraction, layout-preserving Vietnamese HTML generation via LLM, side-by-side original vs. translation preview, and built-in Luka-Loop Auto-QA verification.</em></p>
    </td>
  </tr>
</table>

---

## Architecture (5-Layer LangGraph DAG)

The backend agent runtime in [`deeptutor/agent/`](deeptutor/agent/__init__.py) enforces a strict **unidirectional 5-layer DAG** verified statically by AST boundary checks ([`tests/architecture/test_langgraph_layers.py`](tests/architecture/test_langgraph_layers.py)):

```mermaid
flowchart TB
    START((START)) --> SUP[Layer 3: supervisor_node]
    SUP -->|chat / research / solve / visualize / mastery| CAP[Layer 4: AgentLoopSubgraph / StagePipelineSubgraph]
    SUP -->|system_design_tutor| TP[Mounted TutorPipelineSubgraph]

    subgraph TP [TutorPipelineSubgraph]
        direction TB
        GRD["grounding_node<br/>CachePolicy + RetryPolicy"] -->|"Send() fan-out"| SP["specialist_worker<br/>Parallel Domain Critique"]
        GRD --> TOOL["tool_node<br/>Read-Pool + HITL interrupt()"]
        SP --> TUT["tutor_node<br/>Senior Dev Mentor Synthesis"]
        TOOL --> TUT
        TUT --> GATE["quality_gate_node<br/>100-pt Senior Rubric + Bounded Repair"]
        GATE -->|repair needed| TUT
    end

    CAP --> END((END))
    GATE -->|approved| END
```

### Layer Breakdown

| Layer | Package | Responsibilities |
| :--- | :--- | :--- |
| **Layer 0** | `states/`, `schemas/` | Typed LangGraph state schemas (`TutorState`, `TurnState` with `TURN_RESET_SENTINEL` per-turn isolation, `LoopState`, `PipelineState`), Pydantic contracts (`GateFinding`, `ToolEnvelope`, `RubricEvaluation`). |
| **Layer 1** | `curriculum/` | Pure deterministic 13-lesson System Design catalog, math simulators (Napkin Math, Caching, Sharding, Queue Backlog, Rate Limiter, RAG), pedagogical gate, and **100-pt Senior Engineering Rubric**. |
| **Layer 2** | `tools/`, `events/`, `prompts/`, `memory/`, `skills/` | Parallel read-pool / write-barrier tool executor, model refusal + fallback guardrails, `get_stream_writer()` custom SSE emitter, static/dynamic cache-split prompt assembly, `SqliteSaver` checkpointer + `SqliteLangGraphStore` (`BaseStore`), context compaction, and learner mastery memory. |
| **Layer 3** | `nodes/` | `supervisor_node`, `grounding_node`, `specialist_node`, `tool_node` (with native `interrupt()` / `Command(resume=...)` HITL), `tutor_node`, `quality_gate_node`, `capability_node`, `loop_nodes`, `pipeline_nodes`. |
| **Layer 4** | `graph.py`, `graph_routes.py`, `agent_factory.py`, `runtime/` | Unified `DeepTutorGraph` with mounted `TutorPipelineSubgraph`, `AgentLoopSubgraph`, `RetryPolicy`, `CachePolicy` (`CloseableSqliteCache`), Time-Travel Replay & Fork (`get_state_history`, `update_state`), and FastAPI/CLI entrypoints. |

---

## Key Features

### 1. Senior Dev Mentor & 13-Lesson System Design Studio (`/system-design`)
- **3-Column Split Studio**: Curriculum outline (`0/13` progress) · Interactive Concept Simulators · LangGraph AI Mentor Chat.
- **Native LangGraph Execution**: Supports **Mentor**, **Lesson (45-min Lecture Plan)**, **Interview (Mock Senior Rubric)**, **War-Room (Production Incident Drill)**, **Code Review**, **RFC / ADR**, and **Anatomy** intents.
- **Time-Travel Checkpoints & Branch Forking**: Inspect persisted SQLite checkpoints per thread, replay from any historical node, or fork into an alternate prompt/simulation branch.
- **Human-in-the-Loop (HITL) Approval**: Mutating workspace tools pause via LangGraph `interrupt()` and resume safely via `Command(resume=...)` (`approve` / `edit` / `reject`).

### 2. Six Senior Dev Learning Modes & Interactive Widgets (`/chat`)
- **6 Built-in Studio Modes**: `Lesson` (45-min structured lecture), `Interview` (system design mock with rubrics), `War-Room` (incident root-cause drill), `Code Review` (Junior vs. Senior refactor), `RFC / ADR` (architecture decision template), and `Anatomy Lab`.
- **7 Interactive Visual Widgets**: Embedded UI blocks for system comparisons, step-by-step execution traces, trade-off matrices, interactive checklists, and architecture flowcharts rendered with `mermaid-guard` client-side syntax sanitization.
- **Full DeepTutor Capabilities Preserved**: `chat`, `deep_solve`, `deep_research`, `deep_question`, `visualize`, `mastery_path`, `immersive_reading`, `video_lesson`, `math_animator`, Knowledge Bases (LlamaIndex / LightRAG / GraphRAG / PageIndex), Calendar, Task Board, and Notebook (Co-Writer).

### 3. Anatomy Isometric Lab (`/anatomy`)
- Interactive **4-tone isometric SVG mechanical rigs** inspired by [`wheresryan22/anatomy`](https://github.com/wheresryan22/anatomy):
  1. **LLM Core & Transformer Inference** (`llm-transformer-rig.html`): Tokenize + RoPE, Prefill QKV matmul, Decode + KV Cache hit, SwiGLU FFN + Residual, and 128K Context KV Pressure.
  2. **Network Edge Switchboard** (`network-switchboard.html`): L4/L7 Load Balancing, Anycast DNS, TLS termination, and Circuit Breakers.
  3. **CPU & Memory Rig** (`cpu-memory-rig.html`): L1/L2/L3 cache hierarchy, RAM bandwidth, NUMA locality, and NVMe I/O queues.

### 4. PDF Studio · Luka-Loop (`/pdf-studio`)
- Integrates [`kiencang/skill-luka-loop`](https://github.com/kiencang/skill-luka-loop) (`v1.0.40`) for publication-grade English → Vietnamese PDF translation:
  - **PyMuPDF Figure & Vector Extractor** (`extract_pdf_assets.py`): extracts raster illustrations, vector diagrams, page previews, and bounding-box metadata.
  - **Layout-Preserving HTML Compiler & Auto-QA** (`pack_html.py`): embeds verified Base64 images, enforces 18px Inter publication typography, preserves academic tables and MathJax equations, and verifies zero broken anchors.
  - **Side-by-Side Workspace**: compare original PDF pages next to the live Vietnamese translation, inspect extracted figures, download standalone `.html`, or print cleanly to PDF.

---

## Installation & Setup

### Prerequisites
- **Python**: `3.11+` (tested on `3.12`)
- **Node.js**: `22 LTS+` (`npm`)
- **Git**

### 1. Clone the Repository

```bash
git clone https://github.com/Hoanganhvu123/system-design-ai-tutor.git
cd system-design-ai-tutor
```

### 2. Install Backend Dependencies (Python)

```bash
python -m venv .venv
# Linux / macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -r requirements/full.txt
python -m pip install -e . --no-deps
```

Optional extras (`dev`, `partners`, `math-animator`, `matrix`):

```bash
python scripts/install_extras.py dev
```

### 3. Install Frontend Dependencies (`web-vite/`)

```bash
cd web-vite
npm ci --legacy-peer-deps
cd ..
```

### 4. Configure an LLM Provider

Runtime configuration lives in `data/user/settings/` (ignored by git so your keys and local history stay private):

- **Option A — Web Settings UI**: Start the app and open **Settings → Providers** to add OpenAI, Anthropic, Google Gemini, DeepSeek, or any OpenAI-compatible local gateway (`http://127.0.0.1:3010/v1`, Ollama, vLLM, LM Studio).
- **Option B — CLI Provider Auth**:
  - `deeptutor provider login openai-codex` — Provider auth (`openai-codex` OAuth login; `github-copilot` GitHub device login; `codebuddy` validates CodeBuddy SDK auth and starts login when needed)
- **Option C — Local Settings File**: Copy or initialize `data/user/settings/model_catalog.json` via:

```bash
deeptutor init
```

> Never commit `data/`, `.env`, or `preferences/` to Git — all three are excluded by [`.gitignore`](.gitignore).

---

## Running & Building

### Development Mode (Backend + Vite HMR Frontend)

Open two terminals at the repository root:

**Terminal 1 — FastAPI + LangGraph Backend (Port `8001`)**
```bash
python -m deeptutor_cli.main serve --port 8001
```

**Terminal 2 — Vite React Studio UI (Port `5173`)**
```bash
cd web-vite
npm run dev -- --port 5173
```

Open **[http://localhost:5173/system-design](http://localhost:5173/system-design)**, **[http://localhost:5173/chat](http://localhost:5173/chat)**, or **[http://localhost:5173/anatomy](http://localhost:5173/anatomy)** in your browser.

---

### Production Build (`web-vite` Static Bundle + Backend Server)

Build the optimized Vite production bundle:

```bash
cd web-vite
npm run typecheck
npm run build
cd ..
```

Start the production backend (or combined launcher):

```bash
deeptutor serve --port 8001
```

For full CLI commands & capability execution:

```bash
deeptutor run chat "Explain Raft consensus leader election with split-brain mitigation"
deeptutor run deep_solve "Design a 50k QPS flash-sale rate limiter"
deeptutor run deep_research "Compare LSM-tree vs B-tree compaction trade-offs" --config mode=deep --config depth=medium
deeptutor module list
```

### Container Deployment

See [docs-for-dev/CONTAINERIZATION.md](docs-for-dev/CONTAINERIZATION.md) and [docs-for-dev/CONTAINERIZATION.md#temporary-local-codex-oauth-bridge](docs-for-dev/CONTAINERIZATION.md#temporary-local-codex-oauth-bridge) for Docker / Podman Compose setup and persistent `./data:/app/data` volume mounting.

---

## Verification & Testing

Run the full quality and architecture verification suite:

```bash
# 1. Static 5-layer DAG & cycle check (must report OK)
python scripts/check_architecture.py

# 2. FastAPI Router Index parity check
python -m deeptutor.api.router_index

# 3. Backend LangGraph, DeepAgents, and Contract Tests
pytest tests/architecture/test_langgraph_layers.py \
       tests/agents/test_langgraph_tutor.py \
       tests/agents/test_deepagents_pillars.py \
       tests/agents/test_langgraph_loop_subgraph.py \
       tests/agents/test_langgraph_pipelines.py \
       tests/agents/test_langgraph_native_primitives.py \
       tests/api/test_docs_surface_export.py

# 4. Python Lint (Ruff)
ruff check deeptutor/agent deeptutor/api/routers/system_design_tutor.py deeptutor/capabilities/system_design_tutor tests/agents tests/architecture/test_langgraph_layers.py

# 5. Frontend TypeScript, Unit Tests & Production Build
cd web-vite
npm run typecheck
npm run test:unit
npm run build
```

---

## Repository Structure

```text
├── deeptutor/
│   ├── agent/                  # Pure 5-Layer LangGraph 1.2 Native Agent DAG
│   │   ├── states/             # Layer 0: TurnState, TutorState, LoopState, PipelineState
│   │   ├── schemas/            # Layer 0: Pydantic contracts (ToolEnvelope, Rubric, GateFinding)
│   │   ├── curriculum/         # Layer 1: 13 lessons, simulators, 100-pt rubric, quality dossier
│   │   ├── tools/              # Layer 2: Read-pool/write-barrier tools, HITL, guardrails
│   │   ├── events/             # Layer 2: get_stream_writer() SSE emitter
│   │   ├── prompts/            # Layer 2: Cache-split prompt assembly
│   │   ├── memory/             # Layer 2: SqliteSaver, SqliteLangGraphStore, compaction
│   │   ├── skills/             # Layer 2: Senior engineering skill router
│   │   ├── nodes/              # Layer 3: Supervisor, Grounding, Specialist, Tool, Tutor, Gate
│   │   ├── graph.py            # Layer 4: Compiled DeepTutorGraph + Subgraphs
│   │   └── agent_factory.py    # Layer 4: Time-Travel, HITL resume, SSE stream adapter
│   ├── capabilities/           # Capability manifests & system_design_tutor plugin
│   └── api/routers/            # FastAPI REST & SSE endpoints
├── web-vite/                   # Modern React 19 + Vite SPA (Editorial Lora Light & Dark UI)
│   ├── public/anatomy/         # Compiled interactive isometric SVG rigs
│   └── src/
│       ├── app/(workspace)/    # Routes: /chat, /system-design, /anatomy, /calendar, /kanban
│       ├── components/         # Unified sidebar, widgets, Mermaid guard, AgentPlanPanel, TimeTravelPanel
│       └── features/           # Feature stores & transport adapters
├── public/                     # README visual showcase screenshots
├── tests/                      # Unit, integration, architecture DAG, and contract tests
└── docs-for-dev/               # Developer, setup, module, and containerization guides
```

---

## License

Released under the [Apache 2.0 License](LICENSE).
