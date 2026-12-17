import { describe, expect, it } from "vitest";
import type { AIConnection, AppSettings } from "./api";
import { connectionName, draftFrom, rolesInput } from "./aiRoles";

const conn = (id: number, kind: string, label = ""): AIConnection => ({
  id,
  kind,
  label,
  model: "m",
  base_url: null,
  secret_hint: "1234",
  complete: true,
});

const settings: AppSettings = {
  kinds: [
    {
      name: "gemini",
      label: "Gemini",
      secret: "required",
      secret_label: "Clé",
      url_label: null,
      default_url: null,
      default_model: "g",
      help_url: null,
      hint: "",
    },
  ],
  connections: [conn(1, "gemini"), conn(2, "gemini"), conn(3, "gemini", "Pro")],
  roles: { main: { connection_id: 3, model: null }, light: { connection_id: 3, model: "lite" } },
  active: {},
  errors: {},
  light_max_level: "intermediaire",
  review_auto: false,
  can_store_keys: true,
};

describe("connectionName", () => {
  it("préfère le nom choisi, sinon numérote les connexions d'un même fournisseur", () => {
    expect(settings.connections.map((c) => connectionName(c, settings))).toEqual([
      "Gemini n°1",
      "Gemini n°2",
      "Pro",
    ]);
    const one = { ...settings, connections: [conn(1, "gemini")] };
    expect(connectionName(one.connections[0], one)).toBe("Gemini");
  });
});

describe("rôles", () => {
  it("aller-retour entre réglages et formulaire", () => {
    const draft = draftFrom(settings);
    expect(draft.main).toEqual({ connection: "3", model: "" });
    expect(draft.review).toEqual({ connection: "", model: "" });
    expect(rolesInput({ ...draft, review: { connection: "1", model: "  " } })).toEqual({
      main: { connection_id: 3, model: null },
      light: { connection_id: 3, model: "lite" },
      review: { connection_id: 1, model: null },
      light_max_level: "intermediaire",
      review_auto: false,
    });
  });
});
