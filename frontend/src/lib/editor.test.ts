import { describe, expect, it } from "vitest";
import {
  deadlineText,
  type EditorQuestion,
  emptyDraft,
  isTheme,
  matchingThemes,
  moved,
  progressText,
  toFill,
  withKind,
} from "./editor";

const q = (id: number, difficulty: number) => ({ id, difficulty, hidden: false }) as EditorQuestion;

describe("rédaction de la Culture G", () => {
  it("déplace une question d'un cran, sans sortir de la liste", () => {
    expect(moved([1, 2, 3], 2, -1)).toEqual([1, 3, 2]);
    expect(moved([1, 2, 3], 0, -1)).toEqual([1, 2, 3]);
    expect(moved([1, 2, 3], 2, 1)).toEqual([1, 2, 3]);
  });

  it("trouve les thèmes sans accents ni majuscules, et n'en refait pas une catégorie", () => {
    expect(matchingThemes("geo")).toEqual(["geographie"]);
    expect(matchingThemes("Séries cinema")).toEqual(["ecrans"]);
    expect(matchingThemes("")).toHaveLength(10);
    expect(matchingThemes("volcans")).toEqual([]);
    expect(isTheme(" géographie ")).toBe(true);
    expect(isTheme("géo")).toBe(false);
  });

  it("dit ce qui sera tiré tout seul", () => {
    expect(progressText(0)).toContain("Rien de préparé");
    expect(progressText(7)).toBe("7 questions choisies. Les 3 autres seront tirées dans la banque.");
    expect(progressText(9)).toContain("La dernière sera tirée");
    expect(progressText(10)).toBe("Les 10 questions sont choisies.");
  });

  it("prévient quand des joueurs peuvent déjà commencer", () => {
    const at = "2026-12-30T23:00:00Z";
    expect(deadlineText(at, new Date("2026-12-31T01:00:00Z"))).toContain("déjà l'ouvrir");
    expect(deadlineText(at, new Date("2026-12-30T12:00:00Z"))).toContain("au plus tôt");
  });

  it("remplit les places libres en gardant 3 faciles, 4 moyennes, 3 difficiles", () => {
    const proposed = [1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3].map((d, i) => q(i + 1, d));
    expect(toFill([], proposed)).toEqual([1, 2, 3, 5, 6, 7, 8, 9, 10, 11]);
    // 3 faciles déjà là, et l'une des proposées aussi : pas reprise.
    const current = [proposed[0], q(20, 1), q(21, 1)];
    expect(toFill(current, proposed)).toEqual([5, 6, 7, 8, 9, 10, 11]);
    expect(toFill([], proposed.slice(0, 4))).toEqual([1, 2, 3, 4]);
  });

  it("remplace les choix en passant à un vrai ou faux", () => {
    const draft = { ...emptyDraft(), question: "Le poulpe a trois cœurs.", correct_index: 3 };
    expect(withKind(draft, "vrai_faux")).toMatchObject({
      question: draft.question,
      choices: ["Vrai", "Faux"],
      correct_index: 0,
    });
    expect(withKind(draft, "qcm")).toBe(draft);
  });
});
