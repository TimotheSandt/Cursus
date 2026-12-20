import { describe, expect, it } from "vitest";
import {
  choiceOrder,
  checkFillBlank,
  checkNumeric,
  checkOrdering,
  normalizeText,
  parseNumber,
  shuffleDeterministic,
} from "./answers";

describe("normalizeText", () => {
  it("ignore casse, accents, ponctuation et espaces", () => {
    expect(normalizeText("  Électron ! ")).toBe("electron");
    expect(normalizeText("loi d'Ohm")).toBe("loi d ohm");
  });
});

describe("checkFillBlank", () => {
  it("accepte une des réponses prévues", () => {
    expect(checkFillBlank("electrons", ["Électrons", "les électrons"])).toBe(true);
    expect(checkFillBlank("Les électrons.", ["Électrons", "les électrons"])).toBe(true);
  });
  it("refuse une réponse vide ou fausse", () => {
    expect(checkFillBlank("", ["a"])).toBe(false);
    expect(checkFillBlank("protons", ["électrons"])).toBe(false);
  });
});

describe("parseNumber / checkNumeric", () => {
  it("accepte la virgule décimale et les espaces", () => {
    expect(parseNumber("3,5")).toBe(3.5);
    expect(parseNumber("1 000")).toBe(1000);
    expect(parseNumber("abc")).toBeNull();
    expect(parseNumber("")).toBeNull();
  });
  it("respecte la tolérance", () => {
    expect(checkNumeric("9,8", 9.81, 0.05)).toBe(true);
    expect(checkNumeric("9.7", 9.81, 0.05)).toBe(false);
    expect(checkNumeric("0.3", 0.1 + 0.2, 0)).toBe(true);
    expect(checkNumeric("x", 1, 10)).toBe(false);
  });
});

describe("checkOrdering", () => {
  it("compare l'ordre exact", () => {
    expect(checkOrdering(["a", "b"], ["a", "b"])).toBe(true);
    expect(checkOrdering(["b", "a"], ["a", "b"])).toBe(false);
  });
});

describe("shuffleDeterministic", () => {
  const items = ["un", "deux", "trois", "quatre"];
  it("est stable pour une même graine et garde les éléments", () => {
    const a = shuffleDeterministic(items, "graine");
    expect(shuffleDeterministic(items, "graine")).toEqual(a);
    expect([...a].sort()).toEqual([...items].sort());
  });
  it("ne renvoie jamais l'ordre d'origine", () => {
    for (const seed of ["a", "b", "c", "d", "e", "f", "g"]) {
      expect(shuffleDeterministic(items, seed)).not.toEqual(items);
      expect(shuffleDeterministic(["x", "y"], seed)).toEqual(["y", "x"]);
    }
  });
});

describe("choiceOrder", () => {
  it("mélange les choix de façon stable et garde chaque choix une fois", () => {
    const choices = ["Rembrandt", "Vermeer", "Van Gogh", "Rubens"];
    const order = choiceOrder(choices, "Qui a peint ?");
    expect([...order].sort()).toEqual([0, 1, 2, 3]);
    expect(order).not.toEqual([0, 1, 2, 3]);
    expect(choiceOrder(choices, "Qui a peint ?")).toEqual(order);
  });

  it("la bonne réponse ne reste pas toujours à la même place", () => {
    const places = new Set(
      Array.from({ length: 40 }, (_, n) => choiceOrder(["a", "b", "c", "d"], `question ${n}`).indexOf(1)),
    );
    expect(places.size).toBe(4);
  });

  it("range les nombres et les dates dans l'ordre", () => {
    expect(choiceOrder(["88", "76", "92", "85"], "x")).toEqual([1, 3, 0, 2]);
    expect(choiceOrder(["42,195 km", "40 km", "45 km", "41,5 km"], "x")).toEqual([1, 3, 0, 2]);
    expect(choiceOrder(["1 200", "950", "1 050"], "x")).toEqual([1, 2, 0]);
    expect(choiceOrder(["12 kilomètres", "3 kilomètres", "7 kilomètres"], "x")).toEqual([1, 2, 0]);
  });

  it("mélange quand ce ne sont pas des nombres comparables", () => {
    const mixed = ["3 étapes", "3D", "2 jours", "2 mois"];
    expect(choiceOrder(mixed, "x")).toEqual(shuffleDeterministic([0, 1, 2, 3], "x"));
    const units = ["12 km", "5 %", "3 pommes", "8 m"];
    expect(choiceOrder(units, "y")).toEqual(shuffleDeterministic([0, 1, 2, 3], "y"));
  });

  it("garde Vrai puis Faux", () => {
    expect(choiceOrder(["Vrai", "Faux"], "x")).toEqual([0, 1]);
    expect(choiceOrder(["Faux", "Vrai"], "x")).toEqual([1, 0]);
  });
});
