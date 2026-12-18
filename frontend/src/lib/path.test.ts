import { describe, expect, it } from "vitest";
import { isWalked, layoutPath, wavySegment, waveOffset } from "./path";

describe("layoutPath", () => {
  it("place un nœud par étape, en zigzag autour du centre", () => {
    const { points } = layoutPath(["done", "done", "now", "lock", "lock"], { center: 100, amplitude: 50 });
    expect(points.map((p) => p.x)).toEqual([100, 150, 100, 50, 100]);
    expect(points.map((p) => p.y)).toEqual([40, 136, 232, 328, 424]);
  });

  it("trace le chemin parcouru en plein et la suite en pointillés", () => {
    const { segments } = layoutPath(["done", "done", "now", "lock", "open"]);
    expect(segments.map((s) => s.walked)).toEqual([true, true, false, false]);
  });

  it("fait onduler aussi les segments pas encore parcourus", () => {
    const { segments } = layoutPath(["done", "lock", "lock", "lock"]);
    for (const s of segments.filter((s) => !s.walked)) {
      // Une courbe de Bézier, jamais une ligne droite.
      expect(s.d).toMatch(/^M[\d.]+ [\d.]+C/);
      const nums = s.d.match(/-?[\d.]+/g)!.map(Number);
      const [x0, , c1x, , c2x, , x1] = nums;
      expect(new Set([x0, c1x, c2x, x1]).size).toBeGreaterThan(1);
    }
  });

  it("ajoute l'espace demandé avant un nœud", () => {
    const { points, height } = layoutPath(["done", "lock"], { gaps: [0, 50], step: 100, margin: 20 });
    expect(points[1].y).toBe(170);
    expect(height).toBe(190);
  });

  it("gère un chemin vide ou d'un seul nœud", () => {
    expect(layoutPath([]).segments).toEqual([]);
    const one = layoutPath(["now"]);
    expect(one.points).toHaveLength(1);
    expect(one.segments).toEqual([]);
  });
});

describe("helpers", () => {
  it("vague régulière", () => {
    expect([0, 1, 2, 3, 4].map(waveOffset)).toEqual([0, 1, 0, -1, 0]);
  });
  it("segment parcouru seulement vers un nœud fait ou en cours", () => {
    expect(isWalked("done")).toBe(true);
    expect(isWalked("now")).toBe(true);
    expect(isWalked("open")).toBe(false);
    expect(isWalked("lock")).toBe(false);
  });
  it("gonfle une courbe entre deux nœuds alignés", () => {
    expect(wavySegment({ x: 10, y: 0 }, { x: 10, y: 100 })).toBe("M10 0C38 50 -18 50 10 100");
  });
});
