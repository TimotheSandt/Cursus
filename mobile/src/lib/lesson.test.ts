import { describe, expect, it } from "vitest";
import type { Block } from "@shared/blocks";
import { blockTitle, hasWebOnlyExercise, passed, scoredIndexes, webOnlyCount } from "./lesson";

const quiz: Block = { type: "quiz", question: "?", choices: ["a", "b"], correct_index: 0, explanation: "" };
const game: Block = {
  type: "sandbox",
  title: "Jeu",
  html: "",
  height: 300,
  is_exercise: true,
  instructions: "",
};
const text: Block = { type: "text", markdown: "x" };
const plot: Block = {
  type: "function_plot",
  title: "Courbe",
  curves: [],
  x_min: 0,
  x_max: 1,
  params: [],
  caption: "",
};

describe("leçon dans l'app", () => {
  it("ne note que les exercices affichés par l'app", () => {
    expect(scoredIndexes([text, quiz, game, quiz])).toEqual([1, 3]);
  });
  it("repère un mini-jeu noté (score à enregistrer sur le site)", () => {
    expect(hasWebOnlyExercise([text, quiz, game])).toBe(true);
    expect(hasWebOnlyExercise([text, quiz, plot, { ...game, is_exercise: false }])).toBe(false);
    const open: Block = {
      type: "open_answer",
      prompt: "Pourquoi ?",
      expected: [],
      method: "",
      model_answer: "",
    };
    expect(hasWebOnlyExercise([text, open])).toBe(true);
  });
  it("affiche les vraies images dans l'app", () => {
    const image: Block = { type: "image", image: { query: "q", alt: "a" }, caption: "" };
    expect(webOnlyCount([image])).toBe(0);
  });
  it("compte les blocs à ouvrir sur le site", () => {
    expect(webOnlyCount([text, quiz, game, plot])).toBe(2);
  });
  it("réussite à 70 %", () => {
    expect(passed(7, 10)).toBe(true);
    expect(passed(2, 3)).toBe(false);
    expect(passed(0, 0)).toBe(false);
  });
  it("titre des blocs du site", () => {
    expect(blockTitle(plot)).toBe("Courbe");
    expect(blockTitle(text)).toBeNull();
  });
});
