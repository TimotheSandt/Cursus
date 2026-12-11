import { describe, expect, it } from "vitest";
import { evalNumber } from "./expr";
import { simulate } from "./simulate";

describe("evalNumber", () => {
  it("évalue avec les paramètres et renvoie NaN sinon", () => {
    expect(evalNumber("a*2", { a: 3 })).toBe(6);
    expect(evalNumber("b*2", {})).toBeNaN();
    expect(evalNumber("sqrt(-1)", {})).toBeNaN();
    expect(evalNumber("(", {})).toBeNaN();
  });
});

describe("simulate", () => {
  it("résout une décroissance exponentielle", () => {
    const { t, series, error } = simulate(
      [{ name: "q", label: "q", initial: "q0", derivative: "-q/tau" }],
      { q0: 1, tau: 2 },
      4,
      400,
    );
    expect(error).toBeNull();
    expect(t.at(-1)).toBeCloseTo(4);
    expect(series.q.at(-1)).toBeCloseTo(Math.exp(-2), 6);
  });

  it("conserve l'énergie d'un oscillateur harmonique", () => {
    const { series } = simulate(
      [
        { name: "x", label: "x", initial: "1", derivative: "v" },
        { name: "v", label: "v", initial: "0", derivative: "-k*x" },
      ],
      { k: 4 },
      Math.PI, // une période complète pour k = 4
      2000,
    );
    expect(series.x.at(-1)).toBeCloseTo(1, 4);
    expect(series.v.at(-1)).toBeCloseTo(0, 4);
  });

  it("garde un pas fin sur une longue durée", () => {
    // Oscillateur rapide (période 1 s) sur 60 s : avec 1000 pas fixes, dt = 60 ms diverge.
    const { t, series } = simulate(
      [
        { name: "x", label: "x", initial: "1", derivative: "v" },
        { name: "v", label: "v", initial: "0", derivative: "-k*x" },
      ],
      { k: 4 * Math.PI ** 2 },
      60,
    );
    expect(t.length).toBe(12001);
    const energy = (i: number) => series.v[i] ** 2 + 4 * Math.PI ** 2 * series.x[i] ** 2;
    expect(energy(t.length - 1) / energy(0)).toBeCloseTo(1, 3);
  });

  it("s'arrête proprement sur une valeur non définie", () => {
    const result = simulate([{ name: "y", label: "y", initial: "1", derivative: "y^2" }], {}, 5, 500);
    expect(result.error).toMatch(/non définie/);
    expect(result.t.length).toBeGreaterThan(1);
  });

  it("signale une valeur initiale illisible", () => {
    expect(simulate([{ name: "y", label: "y", initial: "z", derivative: "0" }], {}, 1).error).toMatch(
      /initiale/,
    );
  });
});

describe("simulate, valeur initiale illisible", () => {
  it("renvoie une série vide et une erreur, sans planter", () => {
    const result = simulate([{ name: "y", label: "y", initial: "(", derivative: "1" }], {}, 2);
    expect(result.error).toMatch(/initiale/);
    expect(result.t).toEqual([]);
    expect(result.series.y).toEqual([]);
  });
});
