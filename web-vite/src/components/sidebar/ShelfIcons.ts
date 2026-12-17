import { createLucideIcon } from "lucide-react";

/**
 * Five unified architectural shelf marks on a 24px grid with rounded joins
 * and a `.dt-shelf-fill` secondary plane that tints warm terracotta when active.
 */
const fill = "dt-shelf-fill";

export const HomeShelfIcon = createLucideIcon("home-shelf", [
  [
    "path",
    {
      d: "M4 10.6a2 2 0 0 1 .76-1.56l6-4.8a2 2 0 0 1 2.48 0l6 4.8a2 2 0 0 1 .76 1.56V18a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z",
      className: fill,
      key: "house",
    },
  ],
  ["path", { d: "M9.8 20v-4.3a2.2 2.2 0 0 1 4.4 0V20", key: "arch-door" }],
]);

export const LearningShelfIcon = createLucideIcon("learning-shelf", [
  [
    "path",
    {
      d: "M12 7.2C10.2 5.7 7.8 5.1 4.9 5.3a.95.95 0 0 0-.9.95v11.35c0 .55.46.98 1 .95 2.6-.15 4.95.5 7 2",
      className: fill,
      key: "left",
    },
  ],
  [
    "path",
    {
      d: "M12 7.2c1.8-1.5 4.2-2.1 7.1-1.9a.95.95 0 0 1 .9.95v11.35c0 .55-.46.98-1 .95-2.6-.15-4.95.5-7 2",
      className: fill,
      key: "right",
    },
  ],
  ["path", { d: "M12 7.2v13.35", key: "spine" }],
]);

export const ResourcesShelfIcon = createLucideIcon("resources-shelf", [
  [
    "path",
    {
      d: "M3.75 7.25a2 2 0 0 1 2-2h3.15a2 2 0 0 1 1.54.72l1.02 1.23a2 2 0 0 0 1.54.72h5.25a2 2 0 0 1 2 2v7.83a2 2 0 0 1-2 2H5.75a2 2 0 0 1-2-2z",
      className: fill,
      key: "folder",
    },
  ],
  ["path", { d: "M3.75 10.6h16.5", key: "lip" }],
]);

export const PartnersShelfIcon = createLucideIcon("partners-shelf", [
  [
    "path",
    {
      d: "M12 4.25c4.5 0 8.15 3.18 8.15 7.1s-3.65 7.1-8.15 7.1c-.96 0-1.9-.15-2.76-.42L5.15 19.6l1.15-3.32A6.62 6.62 0 0 1 3.85 11.35c0-3.92 3.65-7.1 8.15-7.1z",
      className: fill,
      key: "bubble",
    },
  ],
  ["path", { d: "M9 12.15h6", key: "line" }],
]);

export const PersonalizationShelfIcon = createLucideIcon("personalization-shelf", [
  ["circle", { cx: "10", cy: "8.25", r: "3.4", className: fill, key: "head" }],
  ["path", { d: "M3.85 19.65c.55-3.3 3.1-5.5 6.15-5.5 1.18 0 2.3.32 3.22.9", key: "shoulders" }],
  [
    "path",
    {
      d: "M17.75 12.8c.28 1.62 1.32 2.66 2.95 2.95-1.63.28-2.67 1.32-2.95 2.95-.28-1.63-1.32-2.67-2.95-2.95 1.63-.29 2.67-1.33 2.95-2.95z",
      className: fill,
      key: "spark",
    },
  ],
]);
