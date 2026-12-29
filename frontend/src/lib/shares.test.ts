import { describe, expect, it } from "vitest";
import type { AIShare } from "./api";
import { limitText, parseLimit, shareStatus, spentLine, usedPercent } from "./shares";

const share: AIShare = {
  id: 1,
  connection_id: 2,
  username: "lea",
  connection: "Gemini",
  limit_usd: 5,
  spent_usd: 1.2,
  accepted: true,
  paused: false,
  created_at: "2026-12-29T00:00:00Z",
};

describe("parseLimit", () => {
  it("accepte virgule et point, refuse le reste", () => {
    expect(parseLimit("5")).toBe(5);
    expect(parseLimit(" 2,50 ")).toBe(2.5);
    expect(parseLimit("0.1")).toBe(0.1);
    for (const bad of ["", "0", "0,05", "1001", "-3", "cinq", "1e2", "5 $"]) {
      expect(parseLimit(bad)).toBeNull();
    }
    expect(parseLimit(limitText(2.5))).toBe(2.5);
  });
});

describe("shareStatus", () => {
  it("dit ce qui bloque", () => {
    expect(shareStatus(share)).toEqual({ label: "actif", ok: true });
    expect(shareStatus({ ...share, accepted: false }).label).toBe("en attente");
    expect(shareStatus({ ...share, paused: true }).label).toBe("en pause");
    expect(shareStatus({ ...share, spent_usd: 5 })).toEqual({ label: "limite atteinte", ok: false });
  });
});

describe("dépense du mois", () => {
  it("s'écrit en clair et ne dépasse pas 100 %", () => {
    expect(spentLine(share)).toBe("1,20 $ dépensés sur 5,00 $ ce mois-ci");
    expect(usedPercent(share)).toBe(24);
    expect(usedPercent({ limit_usd: 5, spent_usd: 6 })).toBe(100);
  });
});
