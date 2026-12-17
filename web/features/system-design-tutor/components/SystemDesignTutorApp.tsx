"use client";

import React from "react";
import "../styles/tokens.css";
import "../styles/bundle.css";
import { SYSTEM_DESIGN_LESSONS } from "../model/lessons";
import { fetchCurriculumLessons, gradeLessonQuizRemote } from "../transport/api";
import {
  DiagramStage,
  LessonHeader,
  LessonNav,
  LessonPager,
  ProgressBar,
  QuizCard,
} from "./primitives";
import { LessonSimulation } from "./Simulations";
import { TutorChatPanel } from "./TutorChatPanel";

const STORAGE_KEY = "deeptutor-sd-done";

export function SystemDesignTutorApp() {
  const [lessons, setLessons] = React.useState(SYSTEM_DESIGN_LESSONS);
  const [activeId, setActiveId] = React.useState<string>(SYSTEM_DESIGN_LESSONS[0].id);
  const [doneIds, setDoneIds] = React.useState<Set<string>>(() => new Set());
  const [theme, setTheme] = React.useState<"light" | "dark" | null>(null);
  const [hostDark, setHostDark] = React.useState(false);
  const [drawerOpen, setDrawerOpen] = React.useState(false);
  const [navHidden, setNavHidden] = React.useState(false);
  const [wideChatHidden, setWideChatHidden] = React.useState(false);
  const [isCompactViewport, setIsCompactViewport] = React.useState(false);

  const workspaceRef = React.useRef<HTMLDivElement>(null);
  const mainRef = React.useRef<HTMLElement>(null);

  React.useEffect(() => {
    const el = workspaceRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const syncSize = () => setIsCompactViewport(el.clientWidth < 1200);
    syncSize();
    const ro = new ResizeObserver(syncSize);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  React.useEffect(() => {
    const syncHostTheme = () => {
      setHostDark(document.documentElement.classList.contains("dark"));
    };
    syncHostTheme();
    const observer = new MutationObserver(syncHostTheme);
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class"],
    });
    return () => observer.disconnect();
  }, []);

  React.useEffect(() => {
    const controller = new AbortController();
    void fetchCurriculumLessons(controller.signal).then((remote) => {
      if (remote && remote.length > 0) {
        setLessons(remote);
      }
    });
    return () => controller.abort();
  }, []);

  React.useEffect(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed)) {
          setDoneIds(new Set(parsed.map(String)));
        }
      }
    } catch {
      // Ignore storage errors in restricted environments
    }

    const hashId = window.location.hash.replace(/^#/, "");
    if (hashId && lessons.some((l) => l.id === hashId)) {
      setActiveId(hashId);
    }
  }, [lessons]);

  const effectiveTheme: "light" | "dark" = theme ?? (hostDark ? "dark" : "light");

  const selectLesson = React.useCallback(
    (lessonId: string) => {
      if (!lessons.some((l) => l.id === lessonId)) return;
      setActiveId(lessonId);
      if (typeof window !== "undefined" && window.location.hash !== `#${lessonId}`) {
        window.history.replaceState(null, "", `#${lessonId}`);
      }
      if (mainRef.current) {
        mainRef.current.scrollTop = 0;
      }
    },
    [lessons],
  );

  const markSolved = React.useCallback((lessonId: string) => {
    setDoneIds((prev) => {
      if (prev.has(lessonId)) return prev;
      const next = new Set(prev);
      next.add(lessonId);
      try {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(Array.from(next)));
      } catch {
        // Ignore storage write failures
      }
      return next;
    });
  }, []);

  const currentIdx = Math.max(
    0,
    lessons.findIndex((l) => l.id === activeId),
  );
  const currentLesson = lessons[currentIdx] ?? lessons[0];
  const prevLesson = currentIdx > 0 ? lessons[currentIdx - 1] : null;
  const nextLesson = currentIdx < lessons.length - 1 ? lessons[currentIdx + 1] : null;

  const handleToggleTutor = React.useCallback(() => {
    if (isCompactViewport) {
      setDrawerOpen((prev) => !prev);
    } else {
      setWideChatHidden((prev) => !prev);
    }
  }, [isCompactViewport]);

  const handleCloseTutor = React.useCallback(() => {
    if (isCompactViewport) {
      setDrawerOpen(false);
    } else {
      setWideChatHidden(true);
    }
  }, [isCompactViewport]);

  const workspaceClass = [
    "sd-workspace",
    navHidden ? "sd-workspace--nav-hidden" : "",
    !isCompactViewport && wideChatHidden ? "sd-workspace--chat-hidden" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div ref={workspaceRef} className="sd-shell">
      <div className={workspaceClass} data-theme={theme ?? undefined}>
      <aside className="sd-side">
        <div className="sd-brand">
          <div className="sd-brand__left">
            <svg width="30" height="30" viewBox="0 0 34 34" aria-hidden="true">
              <rect width="34" height="34" rx="10" fill="var(--sd-accent)" />
              <circle cx="11" cy="12" r="3.4" fill="var(--sd-on-accent)" />
              <circle cx="23" cy="12" r="3.4" fill="var(--sd-on-accent)" opacity="0.7" />
              <circle cx="17" cy="23" r="3.4" fill="var(--sd-on-accent)" />
              <path
                d="M11 12L17 23L23 12"
                stroke="var(--sd-on-accent)"
                strokeWidth="1.6"
                fill="none"
              />
            </svg>
            <div>
              <b>System Design</b>
              <small>Lộ trình lên Senior</small>
            </div>
          </div>
        </div>

        <ProgressBar done={doneIds.size} total={lessons.length} />

        <LessonNav
          lessons={lessons}
          activeId={currentLesson.id}
          doneIds={doneIds}
          onSelect={selectLesson}
        />

        <footer className="sd-side__footer">
          Gia sư chạy trên LangGraph 5-Layer DAG. Kiểm tra lại số liệu quan trọng trước khi đưa lên production.
        </footer>
      </aside>

      <main className="sd-main" ref={mainRef}>
        <div className="sd-topbar">
          <div className="sd-topbar__left">
            <button
              type="button"
              className="sd-topbar__btn"
              onClick={() => setNavHidden((prev) => !prev)}
            >
              Mục lục
            </button>
            <span className="sd-topbar__crumb">
              Bài {currentLesson.order}/{lessons.length} · {currentLesson.module}
            </span>
          </div>
          <div className="sd-topbar__right">
            <button
              type="button"
              className="sd-topbar__btn"
              onClick={() => setTheme(effectiveTheme === "light" ? "dark" : "light")}
            >
              {effectiveTheme === "light" ? "Tối" : "Sáng"}
            </button>
            <button
              type="button"
              className="sd-topbar__btn sd-topbar__btn--accent"
              onClick={handleToggleTutor}
            >
              Gia sư AI
            </button>
          </div>
        </div>

        <div className="sd-wrap">
          <LessonHeader lesson={currentLesson} />

          <DiagramStage title={currentLesson.demo_title}>
            <LessonSimulation demo={currentLesson.demo} />
          </DiagramStage>

          <article
            className="sd-prose"
            dangerouslySetInnerHTML={{ __html: currentLesson.body_html }}
          />

          <QuizCard
            lessonId={currentLesson.id}
            quiz={currentLesson.quiz}
            onSolved={markSolved}
            onVerifyRemote={gradeLessonQuizRemote}
          />

          <LessonPager
            prevLesson={prevLesson}
            nextLesson={nextLesson}
            onSelect={selectLesson}
          />
        </div>
      </main>

      {isCompactViewport && drawerOpen && (
        <button
          type="button"
          className="sd-backdrop"
          aria-label="Đóng gia sư"
          onClick={() => setDrawerOpen(false)}
        />
      )}

      <TutorChatPanel
        lesson={currentLesson}
        doneIds={doneIds}
        open={drawerOpen}
        onClose={handleCloseTutor}
        onOpenLesson={selectLesson}
      />

      {isCompactViewport && !drawerOpen && (
        <button
          type="button"
          className="sd-fab"
          onClick={() => setDrawerOpen(true)}
        >
          Hỏi gia sư
        </button>
      )}
      </div>
    </div>
  );
}
