import { describe, expect, it } from "vitest";
import { addEntry, badgesOn, fallbackOrder, fallbacksDraft, fallbacksInput, moveEntry } from "./fallbacks";

const RANKING = ["opus", "sonnet", "argon", "gemini-3", "gpt-oss"];

describe("IA de secours", () => {
  it("descend dans la liste, puis remonte seulement si c'est autorisé", () => {
    expect(fallbackOrder(RANKING, 2, false)).toEqual(["gemini-3", "gpt-oss"]);
    expect(fallbackOrder(RANKING, 2, true)).toEqual(["gemini-3", "gpt-oss", "sonnet", "opus"]);
    expect(fallbackOrder(RANKING, -1, false)).toEqual(RANKING);
  });

  it("déplace une ligne sans sortir de la liste", () => {
    expect(moveEntry(RANKING, 2, -1)).toEqual(["opus", "argon", "sonnet", "gemini-3", "gpt-oss"]);
    expect(moveEntry(RANKING, 0, -1)).toBe(RANKING);
    expect(moveEntry(RANKING, 4, 1)).toBe(RANKING);
  });

  it("ajoute un modèle en bas, sans doublon ni modèle vide", () => {
    const entries = [{ connection_id: 1, model: "claude-opus-5-5" }];
    expect(addEntry(entries, { connection_id: 1, model: " claude-sonnet-5-5 " })).toEqual([
      ...entries,
      { connection_id: 1, model: "claude-sonnet-5-5" },
    ]);
    expect(addEntry(entries, { connection_id: 1, model: "claude-opus-5-5" })).toBe(entries);
    expect(addEntry(entries, { connection_id: 1, model: "  " })).toBe(entries);
  });

  it("aller-retour réglages → formulaire → envoi", () => {
    const draft = fallbacksDraft({
      fallbacks: [{ connection_id: 3, model: "m", label: "X · m", provider: "OpenAI" }],
      fallback_enabled: true,
      fallback_up: false,
    });
    expect(fallbacksInput({ ...draft, allowUp: true })).toEqual({
      entries: [{ connection_id: 3, model: "m" }],
      enabled: true,
      allow_up: true,
    });
  });
});

describe("badgesOn", () => {
  const settings = {
    connections: [{ id: 1, model: "opus" }],
    roles: { main: { connection_id: 1, model: null }, review: { connection_id: 1, model: "sonnet" } },
    uses: { coach: { connection_id: 1, model: "opus" }, assistant: { connection_id: 1, model: "sonnet" } },
  } as unknown as Parameters<typeof badgesOn>[0];

  it("montre les rôles et les assistants qui utilisent la ligne", () => {
    expect(badgesOn(settings, 1, "opus")).toEqual(["🧠 principale", "🎓 révision"]);
    expect(badgesOn(settings, 1, "sonnet")).toEqual(["🔎 revue", "💬 assistant"]);
    expect(badgesOn(settings, 2, "opus")).toEqual([]);
  });
});
