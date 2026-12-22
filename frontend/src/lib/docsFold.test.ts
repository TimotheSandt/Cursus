import { describe, expect, it } from "vitest";
import { DOCS_SHOWN, docsOpenAtFirst, rememberDocsOpen } from "./docsFold";

function memory() {
  const m = new Map<string, string>();
  return {
    m,
    getItem: (k: string) => m.get(k) ?? null,
    setItem: (k: string, v: string) => void m.set(k, v),
  };
}

describe("repli des documents du cours", () => {
  it("sans choix gardé : ouverte s'il y a peu de documents, repliée sinon", () => {
    const s = memory();
    expect(docsOpenAtFirst(DOCS_SHOWN, s)).toBe(true);
    expect(docsOpenAtFirst(DOCS_SHOWN + 1, s)).toBe(false);
  });

  it("le toggle du montage (même état) n'enregistre rien", () => {
    const s = memory();
    rememberDocsOpen(true, true, s);
    expect(s.m.size).toBe(0);
    expect(docsOpenAtFirst(10, s)).toBe(false);
  });

  it("un vrai clic est gardé pour les autres cours", () => {
    const s = memory();
    rememberDocsOpen(true, false, s);
    expect(docsOpenAtFirst(10, s)).toBe(true);
    rememberDocsOpen(false, true, s);
    expect(docsOpenAtFirst(1, s)).toBe(false);
  });

  it("un stockage bloqué ne casse rien", () => {
    const broken = {
      getItem: () => {
        throw new Error("bloqué");
      },
      setItem: () => {
        throw new Error("bloqué");
      },
    };
    expect(docsOpenAtFirst(1, broken)).toBe(true);
    expect(() => rememberDocsOpen(false, true, broken)).not.toThrow();
  });
});
