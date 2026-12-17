"use client";

import React from "react";
import { Mermaid } from "@/components/Mermaid";
import {
  detectWidgetArchetype,
  StudioJsonWidgetRenderer,
  StudioWidgetFrame,
} from "@/components/widgets/StudioWidgetRenderer";
import { prepareIframeHtml, type WidgetColorScheme } from "@/lib/iframe-html";
import type { LessonQuiz, SystemDesignLesson } from "../model/types";

function InlineTutorHtmlWidget({
  raw,
  langTag,
}: {
  raw: string;
  langTag: string;
}) {
  const archetype = React.useMemo(
    () => detectWidgetArchetype(langTag, raw),
    [langTag, raw],
  );
  const scheme: WidgetColorScheme =
    typeof document !== "undefined" &&
    document.documentElement.classList.contains("dark")
      ? "dark"
      : "light";
  const srcDoc = React.useMemo(
    () => prepareIframeHtml(raw, scheme),
    [raw, scheme],
  );

  return (
    <StudioWidgetFrame archetype={archetype}>
      <iframe
        title={archetype.label}
        sandbox="allow-scripts"
        srcDoc={srcDoc}
        className="w-full rounded-lg border-0 bg-transparent"
        style={{ minHeight: 360 }}
      />
    </StudioWidgetFrame>
  );
}

export function ProgressBar({ done, total }: { done: number; total: number }) {
  const pct = total > 0 ? Math.round((done / total) * 100) : 0;
  return (
    <div className="sd-progress">
      <span>
        {done} / {total} bài đã xong
      </span>
      <div className="sd-progress__track">
        <i className="sd-progress__fill" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function LessonNav({
  lessons,
  activeId,
  doneIds,
  onSelect,
}: {
  lessons: SystemDesignLesson[];
  activeId: string;
  doneIds: ReadonlySet<string>;
  onSelect: (lessonId: string) => void;
}) {
  const modules = Array.from(new Set(lessons.map((l) => l.module)));
  return (
    <nav className="sd-nav" aria-label="Danh sách bài học">
      {modules.map((mod) => (
        <div key={mod} className="sd-nav__mod">
          <h4>{mod}</h4>
          {lessons
            .filter((l) => l.module === mod)
            .map((lesson) => {
              const isDone = doneIds.has(lesson.id);
              return (
                <button
                  key={lesson.id}
                  type="button"
                  className={`sd-nav__item${isDone ? " sd-nav__item--done" : ""}`}
                  aria-current={lesson.id === activeId ? "true" : undefined}
                  onClick={() => onSelect(lesson.id)}
                >
                  <span className="sd-nav__dot">{isDone ? "✓" : lesson.order}</span>
                  <span>{lesson.title}</span>
                </button>
              );
            })}
        </div>
      ))}
    </nav>
  );
}

export function LessonHeader({ lesson }: { lesson: SystemDesignLesson }) {
  return (
    <header>
      <div className="sd-eyebrow">{lesson.eyebrow}</div>
      <h1 className="sd-title">{lesson.title}</h1>
      <p className="sd-lead">{lesson.lead}</p>
    </header>
  );
}

export function DiagramStage({
  title,
  tag = "Tương tác",
  children,
}: {
  title: string;
  tag?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="sd-stage" aria-label={title}>
      <div className="sd-stage__hd">
        <b>{title}</b>
        <span>{tag}</span>
      </div>
      <div className="sd-stage__bd">{children}</div>
    </section>
  );
}

export function KpiTile({
  label,
  value,
  tone = "default",
}: {
  label: string;
  value: string;
  tone?: "default" | "hot" | "bad";
}) {
  const cls =
    tone === "bad"
      ? "sd-kpi sd-kpi--bad"
      : tone === "hot"
        ? "sd-kpi sd-kpi--hot"
        : "sd-kpi";
  return (
    <div className={cls}>
      <span>{label}</span>
      <b>{value}</b>
    </div>
  );
}

export function BarRow({
  label,
  pct,
  valueText,
  variant = "primary",
  offsetPct = 0,
  secondPct = 0,
}: {
  label: string;
  pct: number;
  valueText: string;
  variant?: "primary" | "secondary";
  offsetPct?: number;
  secondPct?: number;
}) {
  return (
    <div className="sd-row">
      <span>{label}</span>
      <div className="sd-row__track">
        <i
          className={`sd-row__fill${variant === "secondary" ? " sd-row__fill--2" : ""}`}
          style={{
            marginLeft: offsetPct > 0 ? `${offsetPct}%` : undefined,
            width: `${Math.max(0, Math.min(100, pct))}%`,
          }}
        />
        {secondPct > 0 && (
          <i
            className="sd-row__fill sd-row__fill--bad"
            style={{ width: `${Math.max(0, Math.min(100, secondPct))}%` }}
          />
        )}
      </div>
      <span className="sd-row__v">{valueText}</span>
    </div>
  );
}

export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
}: {
  options: Array<{ value: T; label: string }>;
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <span className="sd-seg" role="group">
      {options.map((opt) => (
        <button
          key={opt.value}
          type="button"
          aria-pressed={opt.value === value}
          onClick={() => onChange(opt.value)}
        >
          {opt.label}
        </button>
      ))}
    </span>
  );
}

export function SliderField({
  label,
  displayValue,
  value,
  min,
  max,
  step = 1,
  disabled = false,
  onChange,
}: {
  label: string;
  displayValue: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  disabled?: boolean;
  onChange: (val: number) => void;
}) {
  return (
    <label className="sd-slider">
      <span className="sd-slider__row">
        <span>{label}</span>
        <output>{displayValue}</output>
      </span>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(Number(e.target.value))}
      />
    </label>
  );
}

export function QuizCard({
  lessonId,
  quiz,
  onSolved,
  onVerifyRemote,
}: {
  lessonId: string;
  quiz: LessonQuiz;
  onSolved: (lessonId: string) => void;
  onVerifyRemote?: (
    lessonId: string,
    selectedIndex: number,
  ) => Promise<{ is_correct: boolean; correct_index: number; explanation: string } | null>;
}) {
  const [selected, setSelected] = React.useState<number | null>(null);
  const [feedback, setFeedback] = React.useState<string>("");
  const activeLessonRef = React.useRef(lessonId);

  React.useEffect(() => {
    activeLessonRef.current = lessonId;
    setSelected(null);
    setFeedback("");
  }, [lessonId]);

  const handleChoose = async (idx: number) => {
    if (selected !== null) return;
    setSelected(idx);
    const currentId = lessonId;
    const remote = onVerifyRemote ? await onVerifyRemote(currentId, idx) : null;
    if (activeLessonRef.current !== currentId) return;
    const isCorrect = remote ? remote.is_correct : idx === quiz.answer_index;
    const explanation = remote ? remote.explanation : quiz.explanation;
    setFeedback(`${isCorrect ? "Đúng. " : "Chưa đúng. "}${explanation}`);
    if (isCorrect) {
      onSolved(currentId);
    }
  };

  return (
    <section className="sd-quiz" aria-label="Kiểm tra nhanh">
      <div className="sd-eyebrow">Kiểm tra nhanh</div>
      <h3>{quiz.question}</h3>
      <div>
        {quiz.options.map((option, idx) => {
          let cls = "sd-opt";
          if (selected !== null) {
            if (idx === quiz.answer_index) cls += " sd-opt--ok";
            else if (idx === selected) cls += " sd-opt--no";
          }
          return (
            <button
              key={option}
              type="button"
              className={cls}
              disabled={selected !== null}
              onClick={() => void handleChoose(idx)}
            >
              {option}
            </button>
          );
        })}
      </div>
      {feedback && <div className="sd-why">{feedback}</div>}
    </section>
  );
}

export function LessonPager({
  prevLesson,
  nextLesson,
  onSelect,
}: {
  prevLesson: SystemDesignLesson | null;
  nextLesson: SystemDesignLesson | null;
  onSelect: (lessonId: string) => void;
}) {
  return (
    <div className="sd-pager">
      {prevLesson ? (
        <button type="button" className="sd-btn" onClick={() => onSelect(prevLesson.id)}>
          ← {prevLesson.title}
        </button>
      ) : (
        <span />
      )}
      {nextLesson && (
        <button
          type="button"
          className="sd-btn sd-btn--primary"
          onClick={() => onSelect(nextLesson.id)}
        >
          {nextLesson.title} →
        </button>
      )}
    </div>
  );
}

export function ThinkingLine({ label = "Đang suy nghĩ…" }: { label?: string }) {
  return (
    <div className="sd-thinking" role="status" aria-live="polite">
      <i aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

/** Lightweight, XSS-safe Markdown renderer tailored for the tutor editorial voice. */
export function AnswerMarkdown({ text }: { text: string }) {
  const lines = text.split("\n");
  const blocks: React.ReactNode[] = [];
  let listItems: string[] = [];
  let listOrdered = false;
  let codeLines: string[] | null = null;
  let codeLang = "";

  const renderInline = (line: string): React.ReactNode[] => {
    const tokens = line.split(/(`[^`]+`|\*\*[^*]+\*\*)/g);
    return tokens.map((part, idx) => {
      if (part.startsWith("`") && part.endsWith("`")) {
        return <code key={idx}>{part.slice(1, -1)}</code>;
      }
      if (part.startsWith("**") && part.endsWith("**")) {
        return <strong key={idx}>{part.slice(2, -2)}</strong>;
      }
      return <React.Fragment key={idx}>{part}</React.Fragment>;
    });
  };

  const flushList = (key: string) => {
    if (!listItems.length) return;
    const Tag = listOrdered ? "ol" : "ul";
    blocks.push(
      <Tag key={key}>
        {listItems.map((item, idx) => (
          <li key={idx}>{renderInline(item)}</li>
        ))}
      </Tag>,
    );
    listItems = [];
  };

  const renderCodeBlock = (key: string, lang: string, body: string) => {
    const lower = lang.trim().toLowerCase();
    if (lower === "mermaid") {
      return <Mermaid key={key} chart={body} />;
    }
    if (
      lower === "widget-json" ||
      lower === "rubric" ||
      lower === "matrix" ||
      lower === "flashcards" ||
      lower === "code-diff"
    ) {
      const fb =
        lower === "widget-json"
          ? undefined
          : (lower as "rubric" | "matrix" | "flashcards" | "code-diff");
      return <StudioJsonWidgetRenderer key={key} raw={body} fallbackType={fb} />;
    }
    if (
      lower === "widget" ||
      lower.startsWith("widget:") ||
      lower === "html-widget" ||
      lower === "interactive"
    ) {
      return <InlineTutorHtmlWidget key={key} raw={body} langTag={lower} />;
    }
    if (lower === "svg" && /<svg[\s>]/i.test(body)) {
      return (
        <InlineTutorHtmlWidget
          key={key}
          raw={`<div style="display:flex;justify-content:center;padding:8px;">${body}</div>`}
          langTag="widget:anatomy"
        />
      );
    }
    return (
      <pre key={key} className="sd-trace">
        {body}
      </pre>
    );
  };

  for (let idx = 0; idx < lines.length; idx++) {
    const line = lines[idx];
    if (line.startsWith("```")) {
      if (codeLines !== null) {
        blocks.push(renderCodeBlock(`code-${idx}`, codeLang, codeLines.join("\n")));
        codeLines = null;
        codeLang = "";
      } else {
        flushList(`list-before-code-${idx}`);
        codeLang = line.slice(3).trim();
        codeLines = [];
      }
      continue;
    }
    if (codeLines !== null) {
      codeLines.push(line);
      continue;
    }
    const ulMatch = line.match(/^\s*[-*]\s+(.*)/);
    if (ulMatch) {
      if (listItems.length && listOrdered) flushList(`ol-${idx}`);
      listOrdered = false;
      listItems.push(ulMatch[1]);
      continue;
    }
    const olMatch = line.match(/^\s*\d+[.)]\s+(.*)/);
    if (olMatch) {
      if (listItems.length && !listOrdered) flushList(`ul-${idx}`);
      listOrdered = true;
      listItems.push(olMatch[1]);
      continue;
    }
    flushList(`list-${idx}`);
    const headingMatch = line.match(/^#{1,6}\s+(.*)/);
    if (headingMatch) {
      blocks.push(<h4 key={`h-${idx}`}>{renderInline(headingMatch[1])}</h4>);
    } else if (line.trim()) {
      blocks.push(<p key={`p-${idx}`}>{renderInline(line)}</p>);
    }
  }
  flushList("list-end");
  if (codeLines !== null) {
    blocks.push(
      <pre key="code-end" className="sd-trace">
        {codeLines.join("\n")}
      </pre>,
    );
  }

  return <div className="sd-answer">{blocks}</div>;
}
