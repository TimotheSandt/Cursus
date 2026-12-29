import { describe, expect, it } from "vitest";
import {
  basisLabel,
  EMPTY_TOTALS,
  fillDays,
  formatCo2,
  formatEnergy,
  formatTokens,
  formatUsd,
  spent,
  totalsLine,
} from "./costs";

describe("formatUsd", () => {
  it("écrit les petits et les grands montants", () => {
    expect(formatUsd(0)).toBe("0 $");
    expect(formatUsd(0.004)).toBe("< 0,01 $");
    expect(formatUsd(0.0421)).toBe("0,042 $");
    expect(formatUsd(0.5)).toBe("0,50 $");
    expect(formatUsd(12.3)).toBe("12,30 $");
    expect(formatUsd(1234.5)).toBe("1 234,50 $");
  });
});

describe("formatTokens", () => {
  it("abrège en milliers et millions", () => {
    expect(formatTokens(850)).toBe("850");
    expect(formatTokens(12_345)).toBe("12,3 k");
    expect(formatTokens(1_500_000)).toBe("1,5 M");
  });
});

describe("totalsLine", () => {
  it("résume dépense, abonnement, appels, jetons et appels sans tarif", () => {
    const t = {
      calls: 3,
      input_tokens: 12_000,
      output_tokens: 900,
      cost_usd: 1.2,
      included_usd: 0.5,
      offered_usd: 0.3,
      unpriced_calls: 1,
      energy_wh: 2.4,
      co2_g: 1.1,
    };
    expect(totalsLine(t)).toBe(
      "1,20 $ · + 0,50 $ inclus dans l'abonnement · + 0,30 $ offerts par un ami · 3 appels · 12 k jetons lus, 900 écrits · 1 sans tarif · ≈ 1,1 g CO₂e (estimation)",
    );
    expect(spent(t)).toBeCloseTo(2);
    expect(totalsLine({ ...EMPTY_TOTALS, calls: 1 })).toBe(
      "0 $ · 1 appel · 0 jetons lus, 0 écrits · ≈ 0 g CO₂e (estimation)",
    );
  });
});

describe("formatCo2 et formatEnergy", () => {
  it("écrit grammes, kilogrammes, Wh et kWh", () => {
    expect(formatCo2(0)).toBe("0 g CO₂e");
    expect(formatCo2(0.04)).toBe("< 0,1 g CO₂e");
    expect(formatCo2(3.42)).toBe("3,4 g CO₂e");
    expect(formatCo2(120.4)).toBe("120 g CO₂e");
    expect(formatCo2(1250)).toBe("1,25 kg CO₂e");
    expect(formatEnergy(0.84)).toBe("0,8 Wh");
    expect(formatEnergy(1200)).toBe("1,2 kWh");
  });
});

describe("basisLabel", () => {
  it("dit d'où vient l'estimation", () => {
    expect(basisLabel("defaults")).toContain("ordre de grandeur");
    expect(basisLabel("history")).toContain("précédentes");
  });
});

describe("fillDays", () => {
  it("complète les jours sans appel jusqu'à aujourd'hui", () => {
    const days = fillDays([{ day: "2026-12-15", totals: 2 }], 3, "2026-12-17", 0);
    expect(days).toEqual([
      { day: "2026-12-15", totals: 2 },
      { day: "2026-12-16", totals: 0 },
      { day: "2026-12-17", totals: 0 },
    ]);
  });
});
