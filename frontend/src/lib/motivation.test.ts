import { describe, expect, it } from "vitest";
import {
  before,
  comboMessage,
  comboOf,
  confettiPieces,
  percentOf,
  performance,
  questSummary,
} from "./motivation";
import type { Quest } from "./api";

const quest = (done: boolean): Quest => ({
  code: "etapes",
  title: "Terminer 2 étapes",
  icon: "🧭",
  target: 2,
  progress: done ? 2 : 1,
  done,
  xp: 10,
});

describe("performance", () => {
  it("donne trois étoiles sans faute ou sans exercice", () => {
    expect(performance(4, 4)).toMatchObject({ title: "Parfait !", stars: 3 });
    expect(performance(0, 0)).toMatchObject({ title: "Étape terminée !", stars: 3 });
  });
  it("donne deux étoiles à partir de 70 %, une sinon, sans reproche", () => {
    expect(performance(7, 10)).toMatchObject({
      title: "Bien joué !",
      stars: 2,
      line: "7 sur 10 du premier coup.",
    });
    expect(performance(1, 4)).toMatchObject({ title: "C'est fait !", stars: 1 });
  });
});

describe("combo", () => {
  it("compte les bonnes réponses d'affilée à la fin, dans l'ordre des blocs", () => {
    expect(comboOf({})).toBe(0);
    expect(comboOf({ 5: { correct: true }, 1: { correct: false }, 3: { correct: true } })).toBe(2);
    expect(comboOf({ 1: { correct: true }, 3: { correct: false } })).toBe(0);
  });
  it("n'affiche rien avant deux", () => {
    expect(comboMessage(1)).toBeNull();
    expect(comboMessage(2)).toBe("2 d'affilée !");
    expect(comboMessage(3)).toContain("ça chauffe");
    expect(comboMessage(6)).toContain("6 d'affilée");
  });
});

describe("barres et quêtes", () => {
  it("part de la valeur d'avant le gain", () => {
    expect(before(30, 10)).toBe(20);
    expect(before(5, 10)).toBe(0);
    expect(percentOf(25, 50)).toBe(50);
    expect(percentOf(80, 50)).toBe(100);
    expect(percentOf(1, 0)).toBe(100);
  });
  it("ouvre le coffre quand toutes les quêtes sont finies", () => {
    expect(questSummary([quest(true), quest(false)])).toEqual({ done: 1, total: 2, all: false });
    expect(questSummary([quest(true), quest(true)]).all).toBe(true);
    expect(questSummary([]).all).toBe(false);
  });
  it("place les confettis sans hasard", () => {
    expect(confettiPieces(3)).toEqual(confettiPieces(3));
    expect(confettiPieces(30).every((p) => p.left >= 0 && p.left < 100)).toBe(true);
  });
});
