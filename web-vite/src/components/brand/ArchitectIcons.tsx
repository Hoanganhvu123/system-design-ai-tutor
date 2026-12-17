import { createLucideIcon, type LucideIcon } from "lucide-react";

/**
 * Minimalist monochrome geometric brand emblem (`#0d0d0d` / `currentColor`).
 * Zero chromatic backgrounds or ornamental badges — matching ChatGPT utility chrome.
 */
export function ArchitectMark({
  size = 22,
  variant: _variant = "badge",
  className = "",
}: {
  size?: number;
  variant?: "badge" | "hero" | "mono";
  className?: string;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className={`shrink-0 select-none text-[var(--foreground)] ${className}`}
    >
      <path
        d="M12 2.75 20 7.35v9.3L12 21.25 4 16.65v-9.3L12 2.75Z"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinejoin="round"
      />
      <path
        d="M12 2.75V12m0 0 8-4.65M12 12 4 7.35"
        stroke="currentColor"
        strokeWidth="1.45"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path d="M9.5 14.9 12 13.4l2.5 1.5v2.8L12 19.2l-2.5-1.5v-2.8Z" fill="currentColor" />
    </svg>
  );
}

/** Crisp system-UI wordmark paired with ArchitectMark. */
export function ArchitectWordmark({ className = "" }: { className?: string }) {
  return (
    <span
      className={`text-[15px] font-semibold tracking-[-0.015em] text-[var(--foreground)] select-none ${className}`}
    >
      DeepTutor
    </span>
  );
}

const navFill = "dt-nav-fill";

/** Layered dialogue aperture icon. */
export const StudioChatIcon: LucideIcon = createLucideIcon("studio-chat", [
  [
    "path",
    {
      d: "M4.5 6.8A2.8 2.8 0 0 1 7.3 4h9.4a2.8 2.8 0 0 1 2.8 2.8v6.9a2.8 2.8 0 0 1-2.8 2.8H11l-4.2 3.3c-.65.5-1.6.04-1.6-.78v-2.55A2.8 2.8 0 0 1 4.5 13.7z",
      className: navFill,
      key: "bubble",
    },
  ],
  ["path", { d: "M9 9.2h6", key: "line-a" }],
  ["path", { d: "M9 12.3h3.6", key: "line-b" }],
]);

/** 3-node architectural system topology mesh icon. */
export const StudioSystemDesignIcon: LucideIcon = createLucideIcon("studio-system-design", [
  [
    "rect",
    {
      x: "9",
      y: "3.5",
      width: "6",
      height: "4.5",
      rx: "1.3",
      className: navFill,
      key: "top-node",
    },
  ],
  [
    "rect",
    {
      x: "3.5",
      y: "15.5",
      width: "6",
      height: "5",
      rx: "1.3",
      className: navFill,
      key: "left-node",
    },
  ],
  [
    "rect",
    {
      x: "14.5",
      y: "15.5",
      width: "6",
      height: "5",
      rx: "1.3",
      className: navFill,
      key: "right-node",
    },
  ],
  ["path", { d: "M12 8v4m0 0-5.5 3.5m5.5-3.5 5.5 3.5", key: "bus" }],
]);

/** Isometric cutaway cube with inner core icon. */
export const StudioAnatomyIcon: LucideIcon = createLucideIcon("studio-anatomy", [
  [
    "path",
    {
      d: "M12 3.2 19.6 7.6v8.8L12 20.8 4.4 16.4V7.6z",
      className: navFill,
      key: "shell",
    },
  ],
  ["path", { d: "M12 12v8.8M12 12l7.6-4.4M12 12 4.4 7.6", key: "axes" }],
  ["circle", { cx: "12", cy: "12", r: "1.6", key: "core" }],
]);

/** Minimal architectural schedule grid folio icon. */
export const StudioCalendarIcon: LucideIcon = createLucideIcon("studio-calendar", [
  [
    "rect",
    {
      x: "3.75",
      y: "5.25",
      width: "16.5",
      height: "15",
      rx: "2.2",
      className: navFill,
      key: "frame",
    },
  ],
  ["path", { d: "M8 3.5v3.2M16 3.5v3.2M3.75 9.8h16.5", key: "header" }],
  ["path", { d: "M8.25 13.8h2.5M13.25 13.8h2.5M8.25 17h4.5", key: "slots" }],
]);

/** 3-column structured Kanban board icon. */
export const StudioKanbanIcon: LucideIcon = createLucideIcon("studio-kanban", [
  [
    "rect",
    {
      x: "3.75",
      y: "4.25",
      width: "16.5",
      height: "15.5",
      rx: "2.2",
      className: navFill,
      key: "board",
    },
  ],
  ["path", { d: "M9.25 4.25v15.5M14.75 4.25v15.5", key: "cols" }],
  ["path", { d: "M6 8.5h1.5M11.25 8.5h1.5M16.5 8.5H18M6 12h1.5M11.25 12h1.5", key: "cards" }],
]);

/** Bound editorial notebook with nib line icon. */
export const StudioNotebookIcon: LucideIcon = createLucideIcon("studio-notebook", [
  [
    "path",
    {
      d: "M6.25 3.75h11a2 2 0 0 1 2 2v12.5a2 2 0 0 1-2 2h-11a1.5 1.5 0 0 1-1.5-1.5v-13.5a1.5 1.5 0 0 1 1.5-1.5z",
      className: navFill,
      key: "cover",
    },
  ],
  ["path", { d: "M8.75 3.75v16.5", key: "spine" }],
  ["path", { d: "M11.75 8.5h4.5M11.75 12h3.5", key: "notes" }],
]);

/** Clean Claude-style compose/spark pen icon. */
export const StudioComposeIcon: LucideIcon = createLucideIcon("studio-compose", [
  ["path", { d: "M12 5v14M5 12h14", key: "plus" }],
]);
