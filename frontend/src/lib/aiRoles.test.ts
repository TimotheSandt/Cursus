import { describe, expect, it } from "vitest";
import type { AIConnection, AppSettings } from "./api";
import {
  EMPTY_COURSE_AI,
  connectionName,
  courseAIOptions,
  draftFrom,
  orderedRange,
  rolesInput,
} from "./aiRoles";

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
      models: [],
    },
  ],
  connections: [conn(1, "gemini"), conn(2, "gemini"), conn(3, "gemini", "Pro")],
  roles: { main: { connection_id: 3, model: null }, light: { connection_id: 3, model: "lite" } },
  active: {},
  errors: {},
  light_min_level: "debutant",
  light_max_level: "intermediaire",
  light_auto: true,
  review_auto: false,
  review_iterations: 2,
  review_scope: "niveau",
  generation_unit: "lecon",
  fallbacks: [],
  fallback_custom: false,
  fallback_enabled: true,
  fallback_up: false,
  uses: {},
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
      light_min_level: "debutant",
      light_max_level: "intermediaire",
      light_auto: true,
      review_auto: false,
      review_iterations: 2,
      review_scope: "niveau",
      generation_unit: "lecon",
    });
    expect(rolesInput({ ...draft, reviewScope: "cours", generationUnit: "niveau" })).toMatchObject({
      review_scope: "cours",
      generation_unit: "niveau",
    });
  });
});

describe("paramètres avancés d'un cours", () => {
  it("n'envoie que ce qui change", () => {
    expect(courseAIOptions(EMPTY_COURSE_AI)).toBeNull();
    expect(
      courseAIOptions({
        ...EMPTY_COURSE_AI,
        main: { connection: "3", model: " pro " },
        light: { connection: "off", model: "" },
        review: { connection: "off", model: "" },
        lightMaxLevel: "avance",
        lightAuto: "non",
        reviewIterations: "0",
        reviewScope: "section",
        generationUnit: "niveau",
      }),
    ).toEqual({
      main: { connection_id: 3, model: "pro" },
      use_light: false,
      use_review: false,
      light_max_level: "avance",
      light_auto: false,
      review_iterations: 0,
      review_scope: "section",
      generation_unit: "niveau",
    });
  });

  it("garde une plage dans l'ordre", () => {
    expect(orderedRange("avance", "debutant")).toEqual(["avance", "avance"]);
    expect(orderedRange("debutant", "avance")).toEqual(["debutant", "avance"]);
  });
});
