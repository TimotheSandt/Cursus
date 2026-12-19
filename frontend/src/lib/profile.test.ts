import { describe, expect, it } from "vitest";
import type { Lesson, MemoryNote } from "./api";
import { displayedLesson, groupNotes, trustLabel } from "./profile";

const note = (id: number, kind: MemoryNote["kind"]): MemoryNote => ({
  id,
  kind,
  domain: null,
  text: `note ${id}`,
  source: "user",
  created_at: "2026-12-17T00:00:00Z",
});

describe("trustLabel", () => {
  it("dit quand la confiance n'est pas encore évaluée", () => {
    expect(trustLabel({ domain: null, score: 0.5, reviewed: 0, accepted: 0 })).toBe("pas encore évaluée");
  });
  it("donne le pourcentage et les suggestions acceptées", () => {
    expect(trustLabel({ domain: "x", score: 0.714, reviewed: 5, accepted: 4 })).toBe("71 % (4/5 acceptées)");
    expect(trustLabel({ domain: "x", score: 0.667, reviewed: 1, accepted: 1 })).toBe("67 % (1/1 acceptée)");
  });
});

describe("groupNotes", () => {
  it("groupe par type dans l'ordre du profil et saute les groupes vides", () => {
    const groups = groupNotes([note(1, "skill"), note(2, "preference"), note(3, "skill")]);
    expect(groups.map(([kind, items]) => [kind, items.map((n) => n.id)])).toEqual([
      ["preference", [2]],
      ["skill", [1, 3]],
    ]);
  });
});

describe("displayedLesson", () => {
  const base = { id: 1, blocks: [{ type: "text", markdown: "original" }] } as unknown as Lesson;
  const adapted = [{ type: "text", markdown: "adaptée" }];

  it("montre la version adaptée seulement si elle est prête et choisie", () => {
    const ready = { ...base, adaptation: { status: "ready", blocks: adapted } } as unknown as Lesson;
    expect(displayedLesson(ready, true).blocks).toEqual(adapted);
    expect(displayedLesson(ready, false).blocks).toEqual(base.blocks);
    const running = { ...base, adaptation: { status: "running", blocks: null } } as unknown as Lesson;
    expect(displayedLesson(running, true).blocks).toEqual(base.blocks);
    expect(displayedLesson({ ...base, adaptation: null }, true).blocks).toEqual(base.blocks);
  });
});
