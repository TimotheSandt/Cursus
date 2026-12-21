import { describe, expect, it } from "vitest";
import type { CoachSession, CoachTurn } from "./api";
import type { Block } from "./blocks";
import {
  exerciseIndexes,
  exercisePrompt,
  formatSeconds,
  isBetter,
  raceTime,
  resultsAfter,
  scoreText,
  sheetTitle,
  userTurnText,
  waitingTurn,
} from "./coach";

const quiz: Block = {
  type: "quiz",
  question: "Unité de la tension ?",
  choices: ["Volt", "Ohm"],
  correct_index: 0,
  explanation: "",
};
const text: Block = { type: "text", markdown: "Rappel" };

function turn(role: "assistant" | "user", extra: Partial<CoachTurn> = {}): CoachTurn {
  return {
    id: 1,
    role,
    content: "",
    blocks: [],
    lesson_ids: [],
    suggestions: [],
    results: [],
    created_at: "",
    ...extra,
  };
}

describe("révision avec l'assistant", () => {
  it("repère les exercices d'un tour", () => {
    expect(exerciseIndexes([text, quiz, text, quiz])).toEqual([1, 3]);
    expect(exercisePrompt(quiz)).toBe("Unité de la tension ?");
    expect(exercisePrompt(text)).toBe("");
  });

  it("sait si l'assistant attend une réponse", () => {
    const session = {
      turns: [turn("assistant"), turn("user"), turn("assistant", { id: 3 })],
    } as CoachSession;
    expect(waitingTurn(session)?.id).toBe(3);
    expect(waitingTurn({ turns: [turn("assistant"), turn("user")] } as CoachSession)).toBeNull();
  });

  it("retrouve les résultats d'un tour dans le tour suivant", () => {
    const results = [{ index: 0, correct: true, given: "Volt" }];
    const turns = [turn("assistant"), turn("user", { results }), turn("assistant")];
    expect(resultsAfter(turns, 0)).toEqual(results);
    expect(resultsAfter(turns, 2)).toEqual([]);
  });

  it("résume score et tours de l'élève", () => {
    expect(scoreText(0, 0)).toBe("Aucun exercice fait");
    expect(scoreText(3, 4)).toBe("3/4 justes (75 %)");
    const results = [
      { index: 0, correct: true, given: "" },
      { index: 1, correct: false, given: "" },
    ];
    expect(userTurnText(turn("user", { results, content: "Plus vite" }))).toBe("✔ 1/2 juste · Plus vite");
    expect(userTurnText(turn("user"))).toBe("Continuer");
  });
});

describe("course contre la montre et fiche", () => {
  it("compte une pénalité par erreur", () => {
    expect(raceTime(30.04, 0)).toBe(30);
    expect(raceTime(30, 2)).toBe(40);
  });

  it("affiche les durées", () => {
    expect(formatSeconds(42.5)).toBe("42,5 s");
    expect(formatSeconds(65)).toBe("1 min 05 s");
  });

  it("garde le meilleur résultat", () => {
    const best = { correct: 6, total: 8, seconds: 40 };
    expect(isBetter({ correct: 6, total: 8, seconds: 40 }, null)).toBe(true);
    expect(isBetter({ correct: 7, total: 8, seconds: 90 }, best)).toBe(true);
    expect(isBetter({ correct: 6, total: 8, seconds: 41 }, best)).toBe(false);
    expect(isBetter({ correct: 6, total: 8, seconds: 39 }, best)).toBe(true);
    // 8/8 vaut mieux que 9/12.
    expect(isBetter({ correct: 8, total: 8, seconds: 60 }, { correct: 9, total: 12, seconds: 30 })).toBe(
      true,
    );
  });

  it("nomme la fiche", () => {
    expect(sheetTitle("Électricité", "Tout le cours")).toBe("Fiche de révision – Électricité");
    expect(sheetTitle("Électricité", "Chapitre 2")).toBe("Fiche de révision – Électricité – Chapitre 2");
  });
});
