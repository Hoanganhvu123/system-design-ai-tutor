import { apiFetch } from "@/shared/api/client";
import type { SystemDesignLesson, TutorMode, TutorTurnResult, TutorUiAction } from "../model/types";

export interface StreamCallbacks {
  onStatus?: (message: string) => void;
  onTextDelta?: (delta: string) => void;
  onUiAction?: (action: TutorUiAction) => void;
  onDone?: (meta: {
    session_id?: string;
    lesson_id?: string;
    gate_verdict?: string;
    selected_skill?: string;
    node_trace?: string[];
  }) => void;
}

export interface TutorChatPayload {
  message: string;
  lesson_id: string;
  mode: TutorMode;
  session_id: string;
  history: Array<{ role: string; content: string }>;
  completed_lessons: string[];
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
    callbacks.onTextDelta?.(data.reply);
    callbacks.onDone?.({
      session_id: data.session_id,
      lesson_id: data.lesson_id,
      gate_verdict: data.gate_verdict,
      selected_skill: data.selected_skill,
      node_trace: data.node_trace,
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
    } else if (eventType === "data-ui-action") {
      callbacks.onUiAction?.(parsed as unknown as TutorUiAction);
    } else if (eventType === "data-text-delta") {
      const delta = typeof parsed.delta === "string" ? parsed.delta : "";
      if (delta) {
        accumulated += delta;
        callbacks.onTextDelta?.(delta);
      }
    } else if (eventType === "data-done") {
      callbacks.onDone?.({
        session_id: typeof parsed.session_id === "string" ? parsed.session_id : undefined,
        lesson_id: typeof parsed.lesson_id === "string" ? parsed.lesson_id : undefined,
        gate_verdict: typeof parsed.gate_verdict === "string" ? parsed.gate_verdict : undefined,
        selected_skill:
          typeof parsed.selected_skill === "string" ? parsed.selected_skill : undefined,
        node_trace: Array.isArray(parsed.node_trace)
          ? parsed.node_trace.map(String)
          : undefined,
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
