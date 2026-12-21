import { describe, expect, it } from "vitest";
import type { AppSettings } from "./api";
import { aiLabel, defaultAILabel, pickFromKey, pickKey, usesDraft, usesInput } from "./assistantAI";

const fallbacks = [
  { connection_id: 1, model: "o-max", label: "clé perso · o-max", provider: "OpenAI" },
  { connection_id: 2, model: "gemini-3", label: "Google Gemini · gemini-3", provider: "Google Gemini" },
];
const settings = {
  connections: [
    { id: 1, label: "clé perso" },
    { id: 2, label: "" },
  ],
  fallbacks,
  uses: { coach: { connection_id: 2, model: "gemini-3" }, assistant: { connection_id: 1, model: "o-old" } },
  active: { main: "clé perso · o-max" },
} as unknown as AppSettings;

describe("IA des assistants", () => {
  it("affiche le modèle, le fournisseur et le nom de la connexion s'il apporte quelque chose", () => {
    expect(aiLabel(fallbacks[0], settings)).toBe("o-max · OpenAI (clé perso)");
    expect(aiLabel(fallbacks[1], settings)).toBe("gemini-3 · Google Gemini");
  });

  it("passe d'une IA de la liste à sa clé et retour", () => {
    expect(pickKey(fallbacks[1])).toBe("2:gemini-3");
    expect(pickFromKey(fallbacks, "2:gemini-3")).toEqual({ connection_id: 2, model: "gemini-3" });
    expect(pickFromKey(fallbacks, "9:x")).toBeNull();
    expect(pickKey(null)).toBe("");
  });

  it("oublie un choix qui n'est plus dans la liste des IA de secours", () => {
    const draft = usesDraft(settings);
    expect(draft).toEqual({ assistant: "", coach: "2:gemini-3", coach_exam: "" });
    expect(usesInput(fallbacks, draft)).toEqual({
      assistant: null,
      coach: { connection_id: 2, model: "gemini-3" },
      coach_exam: null,
    });
  });

  it("dit quelle IA sert par défaut : examen → révision → principale", () => {
    expect(defaultAILabel(settings, "coach_exam")).toBe("gemini-3 · Google Gemini");
    expect(defaultAILabel(settings, "assistant")).toBe("IA principale (clé perso · o-max)");
  });
});
