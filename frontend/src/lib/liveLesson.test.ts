import { describe, expect, it } from "vitest";
import type { Block } from "./blocks";
import { followUpdate, startReading } from "./liveLesson";

const text = (markdown: string): Block => ({ type: "text", markdown });
const [a, b, c, d] = ["a", "b", "c", "d"].map(text);
const ok = { correct: true, given: "x" };

describe("followUpdate", () => {
  it("remplace un bloc sans perdre la place ni les réponses", () => {
    const next = followUpdate({ ...startReading([a, b, c, d]), revealed: 3, answers: { 0: ok, 2: ok } }, [
      a,
      text("neuf"),
      c,
      d,
    ]);
    expect(next.revealed).toBe(3);
    expect(next.answers).toEqual({ 0: ok, 2: ok });
    expect(next.ids).toEqual([0, 4, 2, 3]);
    expect(next.fresh).toEqual([4]);
  });

  it("suit les blocs décalés par un ajout ou une suppression", () => {
    const start = { ...startReading([a, b, c, d]), revealed: 2, answers: { 1: ok } };
    const added = followUpdate(start, [text("intro"), a, b, c, d]);
    expect(added.revealed).toBe(3);
    expect(added.answers).toEqual({ 2: ok });
    const removed = followUpdate(added, [b, c, d]);
    expect(removed.revealed).toBe(1);
    expect(removed.answers).toEqual({ 0: ok });
    expect(removed.ids).toEqual([1, 2, 3]);
    expect(removed.fresh).toEqual([]);
  });

  it("redemande la réponse d'un exercice changé, même leçon finie", () => {
    const next = followUpdate({ ...startReading([a, b]), revealed: 2, answers: { 1: ok } }, [
      a,
      text("n"),
      c,
    ]);
    expect(next.revealed).toBe(3);
    expect(next.answers).toEqual({});
  });
});
