import { describe, expect, it } from "vitest";
import type { CourseSummary, Mistake, MistakeBook } from "./api";
import { dueMistakes, dueMistakesIn, dueText, firstTab, revisionRows } from "./revisions";

const course = (id: number, title: string) => ({ id, title }) as CourseSummary;
const mistake = (id: number, course_id: number) => ({ id, course_id }) as Mistake;
const book = {
  due: [mistake(1, 2), mistake(2, 2), mistake(3, 1)],
  later: [mistake(4, 3)],
  fixed: [],
  fixed_total: 0,
  by_notion: [],
} as MistakeBook;

describe("revisions", () => {
  it("liste chaque cours, le plus à revoir d'abord", () => {
    const rows = revisionRows(
      [course(1, "Bases"), course(3, "Ondes"), course(2, "Circuits"), course(4, "Art")],
      book,
    );
    expect(rows.map((r) => [r.course.id, r.due, r.later])).toEqual([
      [2, 2, 0],
      [1, 1, 0],
      [3, 0, 1],
      [4, 0, 0],
    ]);
  });

  it("donne les erreurs du jour d'un cours ou de tous", () => {
    expect(dueMistakes(book).map((m) => m.id)).toEqual([1, 2, 3]);
    expect(dueMistakes(book, 2).map((m) => m.id)).toEqual([1, 2]);
  });

  it("garde seulement les erreurs des cours donnés", () => {
    expect(dueMistakesIn(book, [course(1, "Bases"), course(3, "Ondes")]).map((m) => m.id)).toEqual([3]);
    expect(dueMistakesIn(book, [])).toEqual([]);
  });

  it("ouvre « Plus tard » seulement pour un cours qui n'a rien à revoir aujourd'hui", () => {
    expect(firstTab(book, 3)).toBe("later");
    expect(firstTab(book, 2)).toBe("due");
    expect(firstTab(book, 4)).toBe("due");
    expect(firstTab(book, 0)).toBe("due");
  });

  it("dit combien il reste à réviser", () => {
    expect(dueText(0)).toBe("Rien à réviser aujourd'hui");
    expect(dueText(3)).toBe("3 à réviser");
  });
});
