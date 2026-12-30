import { describe, expect, it } from "vitest";
import type { AppSettings } from "./api";
import { addLine, changeModel, listDraft, listInput, moveLine, toggleRole, type AILine } from "./aiList";

const line = (model: string, roles: AILine["roles"] = [], connection_id = 1): AILine => ({
  id: `${connection_id}:${model}`,
  connection_id,
  model,
  roles,
});
const settings = {
  connections: [
    { id: 1, model: "opus-5" },
    { id: 2, model: "argon" },
  ],
  fallbacks: [
    { connection_id: 1, model: "opus-5" },
    { connection_id: 1, model: "sonnet-5" },
    { connection_id: 2, model: "argon" },
  ],
  roles: { main: { connection_id: 1, model: null }, review: { connection_id: 1, model: "sonnet-5" } },
  uses: { coach: { connection_id: 1, model: "opus-5" } },
  fallback_enabled: true,
  fallback_up: false,
} as unknown as AppSettings;

describe("liste des IA", () => {
  it("montre les rôles enregistrés sur chaque IA, et les renvoie avec elle", () => {
    const draft = listDraft(settings);
    expect(draft.lines).toEqual([
      line("opus-5", ["main", "coach"]),
      line("sonnet-5", ["review"]),
      line("argon", [], 2),
    ]);
    expect(listInput({ ...draft, allowUp: true })).toEqual({
      entries: [
        { connection_id: 1, model: "opus-5", roles: ["main", "coach"] },
        { connection_id: 1, model: "sonnet-5", roles: ["review"] },
        { connection_id: 2, model: "argon", roles: [] },
      ],
      enabled: true,
      allow_up: true,
    });
  });

  it("changer le modèle garde les rôles et la place", () => {
    const lines = [line("opus-5", ["main", "coach"]), line("sonnet-5", ["review"])];
    const changed = changeModel(lines, "1:opus-5", "opus-6");
    expect(changed[0]).toEqual({ ...lines[0], model: "opus-6" });
    // Après l'enregistrement, la ligne reste la même à l'écran.
    const saved = { ...settings, fallbacks: [{ connection_id: 1, model: "opus-6" }] } as AppSettings;
    expect(listDraft(saved, changed).lines[0].id).toBe("1:opus-5");
    // Vers un modèle déjà dans la liste : une seule ligne, avec tous les rôles.
    const merged = changeModel(lines, "1:opus-5", "sonnet-5");
    expect(merged.map((l) => [l.model, l.roles])).toEqual([["sonnet-5", ["main", "coach", "review"]]]);
    expect(changeModel(lines, "1:opus-5", "")).toBe(lines);
  });

  it("un rôle ne va qu'à une IA, et se retire d'un second clic", () => {
    const given = toggleRole([line("a", ["main"]), line("b")], "1:b", "main");
    expect(given.map((l) => l.roles)).toEqual([[], ["main"]]);
    expect(toggleRole(given, "1:b", "main").map((l) => l.roles)).toEqual([[], []]);
  });

  it("déplace une ligne sans sortir de la liste", () => {
    expect(moveLine(["a", "b", "c"], 2, 0)).toEqual(["c", "a", "b"]);
    const lines = ["a", "b"];
    expect(moveLine(lines, 0, -1)).toBe(lines);
    expect(moveLine(lines, 1, 2)).toBe(lines);
  });

  it("ajoute un modèle en bas, sans doublon, avec un identifiant libre", () => {
    const lines = [line("a")];
    expect(addLine(lines, { connection_id: 1, model: "a" })).toBe(lines);
    expect(addLine(lines, { connection_id: 1, model: " " })).toBe(lines);
    const renamed = changeModel(lines, "1:a", "b");
    expect(addLine(renamed, { connection_id: 1, model: "a" }).map((l) => l.id)).toEqual(["1:a", "1:a+"]);
  });
});
