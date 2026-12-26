import { describe, expect, it } from "vitest";
import type { SceneSurface } from "./blocks";
import { frameSurfaces, surfaceMesh, usesTime, visibleLabels } from "./scene";

const BOWL: SceneSurface = {
  expr: "a*(x^2+z^2)",
  x_min: -2,
  x_max: 2,
  z_min: -2,
  z_max: 2,
  color_low: "#22c55e",
  color_high: "#ef4444",
  opacity: 1,
};

describe("surfaceMesh", () => {
  it("suit la fonction : creux au centre, haut aux coins", () => {
    const mesh = surfaceMesh(BOWL, { a: 0.5 }, 4);
    expect(mesh.positions).toHaveLength(25 * 3);
    expect([...mesh.positions.slice(12 * 3, 12 * 3 + 3)]).toEqual([0, 0, 0]);
    expect([...mesh.positions.slice(0, 3)]).toEqual([-2, 4, -2]);
    expect(mesh.levels[12]).toBe(0);
    expect(mesh.levels[0]).toBe(1);
    expect(mesh.triangles).toHaveLength(4 * 4 * 2 * 3);
  });

  it("laisse un trou où la hauteur n'existe pas, et rien si l'expression est illisible", () => {
    const half = surfaceMesh({ ...BOWL, expr: "sqrt(x)" }, {}, 4);
    expect(half.triangles).toHaveLength(2 * 4 * 2 * 3);
    expect([...half.positions].every(Number.isFinite)).toBe(true);
    expect(surfaceMesh({ ...BOWL, expr: "x +* 2" }, {}, 4).triangles).toEqual([]);
  });
});

it("frameSurfaces recule et vise le milieu de la surface ; sans surface, ne change rien", () => {
  const framed = frameSurfaces([BOWL], { a: 0.5 }, [1, 1, 1]);
  expect(framed.target).toEqual([0, 2, 0]);
  const [x, y, z] = framed.position;
  expect(Math.hypot(x, y - 2, z)).toBeCloseTo(Math.hypot(2, 2, 2) / Math.sin((25 * Math.PI) / 180));
  expect(y).toBeGreaterThan(5);
  expect(frameSurfaces([], {}, [4, 5, 6])).toEqual({ position: [4, 5, 6], target: [0, 0, 0] });
});

it("usesTime ne confond pas t avec tan ou sqrt", () => {
  expect(usesTime("sin(t)*x")).toBe(true);
  expect(usesTime("tan(x)+sqrt(z)")).toBe(false);
});

it("visibleLabels cache celle de derrière quand deux étiquettes se touchent", () => {
  const box = { width: 60, height: 20, y: 100 };
  expect(
    visibleLabels([
      { ...box, x: 100, depth: 5 },
      { ...box, x: 120, depth: 2 },
      null,
      { ...box, x: 300, depth: 9 },
    ]),
  ).toEqual([false, true, false, true]);
});
