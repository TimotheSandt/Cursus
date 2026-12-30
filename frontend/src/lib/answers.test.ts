import { describe, expect, it } from "vitest";
import {
  checkFillBlank,
  checkNumeric,
  checkOrdering,
  normalizeText,
  parseNumber,
  quizOrders,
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

describe("quizOrders", () => {
  const quiz = (n: number, correct_index: number, choices = ["a", "b", "c", "d"]) => ({
    question: `Question ${n} ?`,
    choices,
    correct_index,
  });

  it("garde chaque choix une fois, et le même ordre à chaque affichage", () => {
    const quizzes = Array.from({ length: 10 }, (_, n) => quiz(n, n % 4));
    const orders = quizOrders(quizzes);
    for (const order of orders) expect([...order].sort()).toEqual([0, 1, 2, 3]);
    expect(quizOrders(quizzes)).toEqual(orders);
    // Un QCM changé à la fin de la leçon ne déplace pas les choix des précédents.
    expect(quizOrders([...quizzes.slice(0, 9), quiz(99, 0)]).slice(0, 9)).toEqual(orders.slice(0, 9));
  });

  it.each([0, 1, 2, 3])("répartit les bonnes réponses, écrites par l'IA en %i", (correct) => {
    const total = [0, 0, 0, 0];
    for (let test = 0; test < 1000; test++) {
      const quizzes = Array.from({ length: 10 }, (_, n) => quiz(100 * test + n, correct));
      const places = [0, 0, 0, 0];
      for (const order of quizOrders(quizzes)) places[order.indexOf(correct)]++;
      expect(Math.max(...places) - Math.min(...places)).toBeLessThanOrEqual(2);
      places.forEach((n, i) => (total[i] += n));
    }
    // 25 % chacune, à 2 points près.
    for (const n of total) expect(Math.abs(n / 10000 - 0.25)).toBeLessThan(0.02);
  });

  it("ne laisse pas un QCM seul favoriser une place", () => {
    const total = [0, 0, 0, 0];
    for (let n = 0; n < 10000; n++) total[quizOrders([quiz(n, 1)])[0].indexOf(1)]++;
    for (const n of total) expect(Math.abs(n / 10000 - 0.25)).toBeLessThan(0.02);
  });

  it("mélange aussi les nombres : triés, la bonne réponse serait souvent au milieu", () => {
    const places = new Set(
      Array.from({ length: 40 }, (_, n) =>
        quizOrders([quiz(n, 1, ["1914", "1918", "1939", "1945"])])[0].indexOf(1),
      ),
    );
    expect(places.size).toBe(4);
  });

  it("garde Vrai puis Faux", () => {
    expect(quizOrders([quiz(1, 0, ["Vrai", "Faux"])])).toEqual([[0, 1]]);
    expect(quizOrders([quiz(1, 0, ["Faux", "Vrai"])])).toEqual([[1, 0]]);
  });
});
