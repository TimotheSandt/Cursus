import { describe, expect, it } from "vitest";
import type { CourseLevel, CourseModule, LessonSummary } from "./api";
import { keepableParts, lostSteps } from "./reorient";

const lesson = (id: number, completed: boolean) => ({ id, completed }) as LessonSummary;
const mod = (id: number, kind: CourseModule["kind"], lessons: LessonSummary[]) =>
  ({ id, kind, title: `M${id}`, lessons }) as CourseModule;
const level = (title: string, modules: CourseModule[]) => ({ title, modules }) as CourseLevel;

const course = {
  levels: [
    level("Débuter", [
      mod(1, "recap", [lesson(1, true)]),
      mod(2, "module", [lesson(2, true), lesson(3, false)]),
    ]),
    level("Approfondir", [mod(3, "module", [lesson(4, true)]), mod(4, "exam", [lesson(5, false)])]),
    level("Vide", [mod(5, "exam", [])]),
  ],
};

describe("keepableParts", () => {
  it("ne propose que les modules de leçons, par niveau", () => {
    expect(keepableParts(course).map((g) => [g.level, g.modules.map((m) => m.id)])).toEqual([
      ["Débuter", [2]],
      ["Approfondir", [3]],
    ]);
  });
});

describe("lostSteps", () => {
  it("compte les étapes faites hors des parties gardées", () => {
    expect(lostSteps(course, new Set())).toBe(3);
    expect(lostSteps(course, new Set([2]))).toBe(2);
    expect(lostSteps(course, new Set([2, 3]))).toBe(1); // le résumé express n'est jamais gardé
  });
});
