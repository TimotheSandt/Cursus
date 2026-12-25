import { describe, expect, it } from "vitest";
import type { SourceCheck } from "./api";
import { checkedSources, sourcesPlan } from "./regenerate";

const check = (id: number, state: SourceCheck["state"]): SourceCheck => ({
  document_id: id,
  filename: `page ${id}`,
  url: `https://exemple.fr/${id}`,
  state,
});
const checks = [check(1, "same"), check(2, "changed"), check(3, "very_different"), check(4, "unreachable")];
const plan = (extra: Partial<Parameters<typeof sourcesPlan>[0]> = {}) =>
  sourcesPlan({ current: [1, 2, 3, 4, 5], checks, reread: [], added: [], removed: [], ...extra });

describe("sources d'un cours régénéré", () => {
  it("relit d'office les pages qui ont changé, pas les introuvables", () => {
    expect(checkedSources(checks)).toEqual([2, 3]);
  });

  it("ne change rien si on ne touche à rien", () => {
    expect(plan()).toEqual({ documents: [1, 2, 3, 4, 5], reread: [], changed: false });
  });

  it("une page retirée n'est pas relue", () => {
    const p = plan({ reread: [2, 3], removed: [3] });
    expect(p.reread.map((s) => s.document_id)).toEqual([2]);
    expect([p.documents, p.changed]).toEqual([[1, 2, 4, 5], true]);
  });

  it("ajouter ou remplacer un document suffit comme raison", () => {
    expect(plan({ added: [9] }).changed).toBe(true);
    expect(plan({ added: [9], removed: [1] }).documents).toEqual([2, 3, 4, 5, 9]);
  });
});
