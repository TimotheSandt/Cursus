import { describe, expect, it } from "vitest";
import type { WorkshopEstimate } from "./api";
import { estimateText, stepLabel } from "./workshop";

const base: WorkshopEstimate = {
  ai: "Claude",
  steps: 8,
  input_tokens: 44000,
  output_tokens: 5600,
  cost_usd: 0.17,
  included: false,
  minutes_min: 2,
  minutes_max: 6,
};

describe("estimateText", () => {
  it("donne durée, étapes, jetons et coût", () => {
    const t = estimateText(base);
    expect(t).toContain("2 à 6 min");
    expect(t).toContain("8 étapes");
    expect(t).toContain("0,17 $");
  });
  it("dit quand c'est inclus, gratuit ou inconnu", () => {
    expect(estimateText({ ...base, included: true })).toContain("inclus");
    expect(estimateText({ ...base, cost_usd: 0 })).toContain("gratuit");
    expect(estimateText({ ...base, cost_usd: null })).toContain("inconnu");
  });
});

describe("stepLabel", () => {
  it("décrit chaque action en français", () => {
    expect(stepLabel({ action: "info" })).toBe("Lecture des métadonnées");
    expect(stepLabel({ action: "zoom", args: { x: 0.5, y: 0.25, w: 0.2, h: 0.1 } })).toBe(
      "Zoom sur une zone (à 50 % du bord gauche, 25 % du haut, 20 % × 10 %)",
    );
    expect(stepLabel({ action: "enhance", args: { mode: "contraste" } })).toBe("Zone contraste renforcé");
    expect(stepLabel({ action: "finish" })).toBe("Corrigé réécrit");
  });
});
