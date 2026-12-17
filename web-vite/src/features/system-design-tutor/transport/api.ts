import { apiFetch } from "@/shared/api/client";
import type {
  AgentRubricSummary,
  AgentSubagentSnapshot,
  AgentTodoItem,
} from "@/components/chat/home/AgentPlanPanel";
import type {
  HitlDecisionPayload,
  PendingInterruptPayload,
} from "@/components/chat/home/HitlApprovalCard";
import type {
  ForkStateDraft,
  ThreadCheckpointEntry,
} from "@/components/chat/home/TimeTravelPanel";
import type { SystemDesignLesson, TutorMode, TutorTurnResult, TutorUiAction } from "../model/types";

export interface NodeUpdateEvent {
  node: string;
  ns: string[];
  keys: string[];
  cached?: boolean;
}

export interface StreamCallbacks {
  onStatus?: (message: string) => void;
  onNodeUpdate?: (update: NodeUpdateEvent) => void;
  onTextDelta?: (delta: string) => void;
  onUiAction?: (action: TutorUiAction) => void;
  onTodos?: (todos: AgentTodoItem[]) => void;
  onSubagents?: (subagents: AgentSubagentSnapshot[]) => void;
  onSpecialistBranch?: (finding: AgentSubagentSnapshot) => void;
  onRubric?: (rubric: AgentRubricSummary) => void;
  onInterrupt?: (interrupt: PendingInterruptPayload) => void;
  onDone?: (meta: {
    session_id?: string;
    checkpoint_id?: string;
    lesson_id?: string;
    gate_verdict?: string;
    selected_skill?: string;
    node_trace?: string[];
    todos?: AgentTodoItem[];
    subagents?: AgentSubagentSnapshot[];
    rubric_evaluation?: AgentRubricSummary;
    pending_interrupt?: PendingInterruptPayload | null;
  }) => void;
}

export interface TutorChatPayload {
  message: string;
  lesson_id: string;
  mode: TutorMode;
  session_id: string;
  user_id?: string;
  history: Array<{ role: string; content: string }>;
  completed_lessons: string[];
  interrupt_on?: Record<string, unknown>;
}

export async function streamTutorTurn(
  payload: TutorChatPayload,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<string> {
  const response = await apiFetch("/api/system-design-tutor/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
    skipAuthRedirect: true,
  });

  if (!response.body || response.status === 404 || response.status === 405 || response.status === 501) {
    // Fallback to JSON endpoint only when streaming is unavailable
    const jsonRes = await apiFetch("/api/system-design-tutor/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal,
      skipAuthRedirect: true,
    });
    if (!jsonRes.ok) {
      throw new Error(`HTTP ${jsonRes.status}`);
    }
    const data = (await jsonRes.json()) as TutorTurnResult;
    for (const action of data.ui_actions ?? []) {
      callbacks.onUiAction?.(action);
    }
    if (Array.isArray(data.todos) && data.todos.length > 0) {
      callbacks.onTodos?.(data.todos);
    }
    if (Array.isArray(data.subagents) && data.subagents.length > 0) {
      callbacks.onSubagents?.(data.subagents);
    }
    if (data.rubric_evaluation) {
      callbacks.onRubric?.(data.rubric_evaluation);
    }
    if (data.pending_interrupt) {
      callbacks.onInterrupt?.(data.pending_interrupt);
    }
    if (data.reply) {
      callbacks.onTextDelta?.(data.reply);
    }
    callbacks.onDone?.({
      session_id: data.session_id,
      lesson_id: data.lesson_id,
      gate_verdict: data.gate_verdict,
      selected_skill: data.selected_skill,
      node_trace: data.node_trace,
      todos: data.todos,
      subagents: data.subagents,
      rubric_evaluation: data.rubric_evaluation,
      pending_interrupt: data.pending_interrupt ?? null,
    });
    return data.reply;
  }

  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let accumulated = "";

  const processFrame = (frame: string) => {
    const lines = frame.split(/\r?\n/);
    let eventType = "";
    let dataLine = "";
    for (const line of lines) {
      if (line.startsWith("event:")) eventType = line.slice(6).trim();
      else if (line.startsWith("data:")) dataLine += line.slice(5).trim();
    }
    if (!dataLine) return;
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(dataLine) as Record<string, unknown>;
    } catch {
      return;
    }

    if (eventType === "data-thought-start" || eventType === "data-thought-delta") {
      const msg = typeof parsed.message === "string" ? parsed.message : "";
      if (msg) callbacks.onStatus?.(msg);
    } else if (eventType === "data-node-update") {
      const node = typeof parsed.node === "string" ? parsed.node : "";
      if (node) {
        callbacks.onNodeUpdate?.({
          node,
          ns: Array.isArray(parsed.ns) ? parsed.ns.map(String) : [],
          keys: Array.isArray(parsed.keys) ? parsed.keys.map(String) : [],
          cached: Boolean(parsed.cached),
        });
      }
    } else if (eventType === "data-ui-action") {
      callbacks.onUiAction?.(parsed as unknown as TutorUiAction);
    } else if (eventType === "data-todos-update") {
      if (Array.isArray(parsed.todos)) {
        callbacks.onTodos?.(parsed.todos as AgentTodoItem[]);
      }
    } else if (eventType === "data-subagent-update") {
      if (Array.isArray(parsed.subagents)) {
        callbacks.onSubagents?.(parsed.subagents as AgentSubagentSnapshot[]);
      }
    } else if (eventType === "data-specialist-branch") {
      if (typeof parsed.id === "string" && parsed.id) {
        callbacks.onSpecialistBranch?.({
          id: parsed.id,
          name: typeof parsed.name === "string" ? parsed.name : "Specialist",
          role: typeof parsed.role === "string" ? parsed.role : "",
          status:
            parsed.status === "running" || parsed.status === "complete" || parsed.status === "error"
              ? parsed.status
              : "complete",
          tool_calls_count:
            typeof parsed.tool_calls_count === "number" ? parsed.tool_calls_count : 1,
          summary: typeof parsed.summary === "string" ? parsed.summary : "",
        });
      }
    } else if (eventType === "data-rubric-eval") {
      callbacks.onRubric?.(parsed as unknown as AgentRubricSummary);
    } else if (eventType === "data-interrupt") {
      callbacks.onInterrupt?.(parsed as unknown as PendingInterruptPayload);
    } else if (eventType === "data-text-delta") {
      const delta = typeof parsed.delta === "string" ? parsed.delta : "";
      if (delta) {
        accumulated += delta;
        callbacks.onTextDelta?.(delta);
      }
    } else if (eventType === "data-done") {
      callbacks.onDone?.({
        session_id: typeof parsed.session_id === "string" ? parsed.session_id : undefined,
        checkpoint_id:
          typeof parsed.checkpoint_id === "string" ? parsed.checkpoint_id : undefined,
        lesson_id: typeof parsed.lesson_id === "string" ? parsed.lesson_id : undefined,
        gate_verdict: typeof parsed.gate_verdict === "string" ? parsed.gate_verdict : undefined,
        selected_skill:
          typeof parsed.selected_skill === "string" ? parsed.selected_skill : undefined,
        node_trace: Array.isArray(parsed.node_trace)
          ? parsed.node_trace.map(String)
          : undefined,
        todos: Array.isArray(parsed.todos) ? (parsed.todos as AgentTodoItem[]) : undefined,
        subagents: Array.isArray(parsed.subagents)
          ? (parsed.subagents as AgentSubagentSnapshot[])
          : undefined,
        rubric_evaluation:
          parsed.rubric_evaluation && typeof parsed.rubric_evaluation === "object"
            ? (parsed.rubric_evaluation as AgentRubricSummary)
            : undefined,
        pending_interrupt:
          parsed.pending_interrupt && typeof parsed.pending_interrupt === "object"
            ? (parsed.pending_interrupt as PendingInterruptPayload)
            : null,
      });
    } else if (eventType === "data-error") {
      throw new Error(typeof parsed.error === "string" ? parsed.error : "Tutor stream error");
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const frames = buffer.split(/\r?\n\r?\n/);
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      if (frame.trim()) processFrame(frame);
    }
  }

  buffer += decoder.decode();
  if (buffer.trim()) {
    for (const frame of buffer.split(/\r?\n\r?\n/)) {
      if (frame.trim()) processFrame(frame);
    }
  }

  return accumulated;
}

export async function fetchCurriculumLessons(
  signal?: AbortSignal,
): Promise<SystemDesignLesson[] | null> {
  try {
    const res = await apiFetch("/api/system-design-tutor/lessons", {
      method: "GET",
      signal,
      skipAuthRedirect: true,
    });
    if (!res.ok) return null;
    const data = (await res.json()) as { lessons?: SystemDesignLesson[] };
    return Array.isArray(data.lessons) && data.lessons.length > 0 ? data.lessons : null;
  } catch {
    return null;
  }
}

export async function gradeLessonQuizRemote(
  lessonId: string,
  selectedIndex: number,
): Promise<{ is_correct: boolean; correct_index: number; explanation: string } | null> {
  try {
    const res = await apiFetch(`/api/system-design-tutor/lessons/${encodeURIComponent(lessonId)}/quiz`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ selected_index: selectedIndex }),
      skipAuthRedirect: true,
    });
    if (!res.ok) return null;
    return (await res.json()) as {
      is_correct: boolean;
      correct_index: number;
      explanation: string;
    };
  } catch {
    return null;
  }
}

export async function resumeTutorThread(
  threadId: string,
  decisions: HitlDecisionPayload[],
  options: { lessonId: string; mode: TutorMode; language?: string },
): Promise<TutorTurnResult> {
  const res = await apiFetch(
    `/api/system-design-tutor/threads/${encodeURIComponent(threadId)}/resume`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        decisions,
        lesson_id: options.lessonId,
        mode: options.mode,
        language: options.language ?? "vi",
      }),
      skipAuthRedirect: true,
    },
  );
  if (!res.ok) {
    throw new Error(`Resume failed with HTTP ${res.status}`);
  }
  return (await res.json()) as TutorTurnResult;
}

export interface ThreadStateResponse {
  thread_id: string;
  latest: ThreadCheckpointEntry;
  history_count: number;
  history: ThreadCheckpointEntry[];
}

export interface TimeTravelResult {
  thread_id: string;
  action: "replay" | "fork";
  source_checkpoint_id: string;
  fork_checkpoint_id?: string | null;
  new_checkpoint_id?: string | null;
  resumed: boolean;
  turn?: TutorTurnResult | null;
  history_count: number;
}

export async function fetchThreadCheckpoints(
  threadId: string,
  limit = 20,
): Promise<ThreadStateResponse | null> {
  const res = await apiFetch(
    `/api/system-design-tutor/threads/${encodeURIComponent(threadId)}/state?limit=${limit}`,
    {
      method: "GET",
      skipAuthRedirect: true,
    },
  );
  if (res.status === 404) {
    return null;
  }
  if (!res.ok) {
    throw new Error(`Checkpoint lookup failed with HTTP ${res.status}`);
  }
  return (await res.json()) as ThreadStateResponse;
}

export async function replayThreadCheckpoint(
  threadId: string,
  checkpointId: string,
  options: { lessonId: string; mode: TutorMode; language?: string },
): Promise<TimeTravelResult> {
  const res = await apiFetch(
    `/api/system-design-tutor/threads/${encodeURIComponent(threadId)}/replay`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        checkpoint_id: checkpointId,
        lesson_id: options.lessonId,
        mode: options.mode,
        language: options.language ?? "vi",
      }),
      skipAuthRedirect: true,
    },
  );
  if (!res.ok) {
    throw new Error(`Replay failed with HTTP ${res.status}`);
  }
  return (await res.json()) as TimeTravelResult;
}

export async function forkThreadCheckpoint(
  threadId: string,
  checkpointId: string,
  values: ForkStateDraft,
  options: { lessonId: string; mode: TutorMode; language?: string; resume?: boolean },
): Promise<TimeTravelResult> {
  const res = await apiFetch(
    `/api/system-design-tutor/threads/${encodeURIComponent(threadId)}/fork`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        checkpoint_id: checkpointId,
        values,
        resume: options.resume ?? true,
        lesson_id: options.lessonId,
        mode: options.mode,
        language: options.language ?? "vi",
      }),
      skipAuthRedirect: true,
    },
  );
  if (!res.ok) {
    throw new Error(`Fork failed with HTTP ${res.status}`);
  }
  return (await res.json()) as TimeTravelResult;
}
