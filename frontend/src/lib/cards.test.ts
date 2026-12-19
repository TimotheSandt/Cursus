import { describe, expect, it } from "vitest";
import type { Flashcard } from "./api";
import { dayLabel, deckShares, delayLabel, nextQueue, sessionLabel } from "./cards";

function card(id: number): Flashcard {
  return {
    id,
    course_id: 1,
    lesson_id: null,
    lesson_title: null,
    front: `Q${id}`,
    back: `R${id}`,
    hint: "",
    notion: null,
    origin: "ai",
    mine: false,
    editable: true,
    status: "new",
    due_at: null,
    next: { again: { minutes: 1, days: 0 }, hard: { minutes: 0, days: 1 }, good: { minutes: 0, days: 4 } },
  };
}

describe("cartes de mémorisation", () => {
  it("dit quand une carte revient", () => {
    expect(delayLabel({ minutes: 1, days: 0 })).toBe("dans 1 min");
    expect(delayLabel({ minutes: 0, days: 1 })).toBe("demain");
    expect(delayLabel({ minutes: 0, days: 4 })).toBe("dans 4 jours");
    expect(delayLabel({ minutes: 0, days: 62 })).toBe("dans 2 mois");
    expect(delayLabel({ minutes: 0, days: 365 })).toBe("dans 1 an");
  });

  it("nomme les prochains jours", () => {
    expect(dayLabel("2026-12-20", "2026-12-19")).toBe("Demain");
    expect(dayLabel("2026-12-21", "2026-12-19")).toBe("Lundi");
    expect(dayLabel("2026-12-30", "2026-12-19")).toBe("30 déc.");
  });

  it("calcule les parts du paquet", () => {
    expect(deckShares({ new: 4, learning: 6, known: 14 })).toEqual({ known: 58, learning: 25 });
    expect(deckShares({ new: 0, learning: 0, known: 0 })).toEqual({ known: 0, learning: 0 });
  });

  it("remet une carte ratée un peu plus loin dans la séance", () => {
    const queue = [card(1), card(2), card(3), card(4), card(5)];
    expect(nextQueue(queue, queue[0], false).map((c) => c.id)).toEqual([2, 3, 4, 5]);
    expect(nextQueue(queue, queue[0], true).map((c) => c.id)).toEqual([2, 3, 4, 1, 5]);
    expect(nextQueue([card(1)], card(1), true).map((c) => c.id)).toEqual([1]);
  });

  it("annonce la séance", () => {
    expect(sessionLabel({ due: 0, new_in_session: 0 })).toBeNull();
    expect(sessionLabel({ due: 2, new_in_session: 3 })).toBe("Réviser 5 cartes (2 à revoir + 3 nouvelles)");
    expect(sessionLabel({ due: 1, new_in_session: 0 })).toBe("Réviser 1 carte (1 à revoir)");
  });
});
