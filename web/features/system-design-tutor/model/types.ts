export type TutorMode = "tutor" | "lecture_plan" | "mock_interview" | "quiz_coach";

export type DemoType =
  | "napkin"
  | "latency"
  | "journey"
  | "queue"
  | "limiter"
  | "replica"
  | "lb"
  | "cache"
  | "hash"
  | "loop"
  | "layers"
  | "rag"
  | "multi";

export interface LessonQuiz {
  question: string;
  options: string[];
  answer_index: number;
  explanation: string;
}

export interface SystemDesignLesson {
  id: string;
  order: number;
  module: string;
  title: string;
  eyebrow: string;
  lead: string;
  demo: DemoType;
  demo_title: string;
  body_html: string;
  quiz: LessonQuiz;
  chips: string[];
}

export interface TutorUiAction {
  type: string;
  lesson_id?: string;
  title?: string;
}

export interface TutorMessage {
  id: string;
  role: "user" | "assistant" | "error";
  content: string;
  nodeTrace?: string[];
  gateVerdict?: string;
  selectedSkill?: string;
}

export interface TutorTurnResult {
  session_id: string;
  lesson_id: string;
  reply: string;
  intent: string;
  selected_skill: string;
  ui_actions: TutorUiAction[];
  gate_verdict: string;
  node_trace: string[];
  used_llm: boolean;
  terminal_outcome: string;
}
