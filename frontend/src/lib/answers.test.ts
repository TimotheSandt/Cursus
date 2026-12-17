import { describe, expect, it } from "vitest";
import {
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
