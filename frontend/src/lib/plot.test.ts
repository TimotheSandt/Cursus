import { describe, expect, it } from "vitest";
import { autoRange, compileCurve, niceTicks, sampleCurve } from "./plot";

describe("compileCurve", () => {
  it("compile une expression valide et signale une invalide", () => {
    expect("evaluate" in compileCurve("a*sin(x)", "f")).toBe(true);
    expect("error" in compileCurve("a*(", "g")).toBe(true);
  });
});

describe("sampleCurve", () => {
  it("utilise les paramètres", () => {
    const c = compileCurve("a*x", "f");
    if (!("evaluate" in c)) throw new Error("compilation");
    const [segment] = sampleCurve(c.evaluate, { a: 2 }, 0, 10, 10);
    expect(segment).toHaveLength(11);
    expect(segment[10]).toEqual({ x: 10, y: 20 });
  });
  it("coupe la courbe là où elle n'est pas définie", () => {
    const c = compileCurve("1/x", "f");
    if (!("evaluate" in c)) throw new Error("compilation");
    const segments = sampleCurve(c.evaluate, {}, -1, 1, 2); // x = -1, 0, 1
    expect(segments).toHaveLength(2);
  });
  it("ignore les résultats complexes", () => {
    const c = compileCurve("sqrt(x)", "f");
    if (!("evaluate" in c)) throw new Error("compilation");
    const segments = sampleCurve(c.evaluate, {}, -4, 4, 8);
    expect(segments.flat().every((p) => p.x >= 0)).toBe(true);
  });
});

describe("autoRange et niceTicks", () => {
  it("ajoute une marge et gère une courbe plate", () => {
    expect(
      autoRange([
        [
          { x: 0, y: 0 },
          { x: 1, y: 10 },
        ],
      ]),
    ).toEqual([-1, 11]);
    expect(autoRange([[{ x: 0, y: 5 }]])).toEqual([3.8, 6.2]);
    expect(autoRange([])).toEqual([-1, 1]);
  });
  it("produit des graduations rondes", () => {
    expect(niceTicks(0, 10)).toEqual([0, 2, 4, 6, 8, 10]);
    expect(niceTicks(-1, 1)).toEqual([-1, -0.5, 0, 0.5, 1]);
    expect(niceTicks(5, 5)).toEqual([]);
  });
});
