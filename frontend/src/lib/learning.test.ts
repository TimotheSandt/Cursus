import { describe, expect, it } from "vitest";
import type { Badge } from "./api";
import { isExercise, type OpenAnswerBlock } from "./blocks";
import {
  factorLabel,
  answerResults,
  dueLabel,
  earnedBadges,
  expectedAnswer,
  exercisePrompt,
  formatXp,
  goalPercent,
} from "./learning";

describe("learning", () => {
  it("résume la bonne réponse de chaque type d'exercice", () => {
    expect(
      expectedAnswer({
        type: "quiz",
        question: "Q ?",
        choices: ["a", "b"],
        correct_index: 1,
        explanation: "",
      }),
    ).toBe("b");
    expect(
      expectedAnswer({
        type: "numeric",
        prompt: "v ?",
        answer: 6,
        tolerance: 0,
        unit: "m/s",
        explanation: "",
      }),
    ).toBe("6 m/s");
    expect(
      expectedAnswer({ type: "fill_blank", prompt: "x ___", answers: ["ohm", "Ω"], explanation: "" }),
    ).toBe("ohm");
    expect(expectedAnswer({ type: "ordering", prompt: "o", items: ["1", "2"], explanation: "" })).toBe(
      "1 → 2",
    );
    expect(expectedAnswer({ type: "text", markdown: "x" })).toBeNull();
    expect(
      exercisePrompt({ type: "quiz", question: "Q ?", choices: [], correct_index: 0, explanation: "" }),
    ).toBe("Q ?");
  });

  it("décrit une question ouverte par sa consigne et ses éléments attendus", () => {
    const block: OpenAnswerBlock = {
      type: "open_answer",
      prompt: "Que révèle la photo ?",
      expected: ["Le café", "Le tram"],
      method: "Recouper.",
      model_answer: "Le café et le tram.",
    };
    expect(exercisePrompt(block)).toBe("Que révèle la photo ?");
    expect(expectedAnswer(block)).toBe("Le café ; Le tram");
    expect(isExercise(block)).toBe(true);
  });

  it("prépare les réponses pour l'API, dans l'ordre des blocs", () => {
    expect(answerResults({ 4: { correct: true, given: "b" }, 2: { correct: false, given: "a" } })).toEqual([
      { index: 2, correct: false, given: "a" },
      { index: 4, correct: true, given: "b" },
    ]);
  });

  it("calcule l'objectif du jour et quand une erreur revient", () => {
    expect(goalPercent({ day: "2026-12-01", xp: 30, goal: 50, reached: false })).toBe(60);
    expect(goalPercent({ day: "2026-12-01", xp: 80, goal: 50, reached: true })).toBe(100);
    expect(dueLabel("2026-12-01", "2026-12-01")).toBe("aujourd'hui");
    expect(dueLabel("2026-12-02", "2026-12-01")).toBe("demain");
    expect(dueLabel("2027-01-01", "2026-12-30")).toBe("dans 2 jours");
    expect(formatXp(1240)).toBe("1 240");
  });

  it("trie les badges obtenus du plus récent au plus ancien", () => {
    const badge = (code: string, earned_at: string | null): Badge => ({
      code,
      title: code,
      description: "",
      icon: "",
      earned_at,
    });
    expect(
      earnedBadges([badge("a", "2026-12-01"), badge("b", null), badge("c", "2026-12-03")]).map((b) => b.code),
    ).toEqual(["c", "a"]);
  });

  it("décrit le multiplicateur d'XP seulement s'il change le barème", () => {
    expect(factorLabel({ value: 1.25, level: "avance", difficulty: "difficile" })).toBe(
      "×1,25 · Avancé, module difficile",
    );
    expect(factorLabel({ value: 0.25, level: "debutant", difficulty: "moyen" })).toBe(
      "×0,25 · Débutant, module moyen",
    );
    expect(factorLabel({ value: 1, level: "avance", difficulty: "moyen" })).toBeNull();
    expect(factorLabel(null)).toBeNull();
  });
});
