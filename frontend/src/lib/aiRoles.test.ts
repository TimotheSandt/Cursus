import { describe, expect, it } from "vitest";
import type { AIConnection, AppSettings } from "./api";
import {
  EMPTY_COURSE_AI,
  aiFormKey,
  connectionName,
  courseAIOptions,
  draftFrom,
  orderedRange,
  providerIcon,
  roleStatus,
  rolesInput,
  rolesUsing,
} from "./aiRoles";

const conn = (id: number, kind: string, label = ""): AIConnection => ({
  id,
  kind,
  label,
  model: "m",
  base_url: null,
  secret_hint: "1234",
  complete: true,
  models: [],
  shared_by: null,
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
      shareable: true,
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

describe("roleStatus / rolesUsing / providerIcon", () => {
  it("donne l'erreur avant l'IA utilisée, sinon désactivé", () => {
    expect(roleStatus({ active: { main: "Gemini · g" }, errors: { main: "clé refusée" } }, "main")).toEqual({
      tone: "error",
      text: "Inutilisable : clé refusée",
    });
    expect(roleStatus({ active: { main: "Gemini · g" }, errors: {} }, "main")).toEqual({
      tone: "ok",
      text: "Gemini · g",
    });
    expect(roleStatus({ active: {}, errors: {} }, "main").text).toBe("Aucune IA prête");
    expect(roleStatus({ active: {}, errors: {} }, "review")).toEqual({ tone: "off", text: "Désactivée" });
  });

  it("liste les rôles d'une connexion", () => {
    const roles = { main: { connection_id: 2, model: null }, review: { connection_id: 2, model: "x" } };
    expect(rolesUsing({ roles }, 2)).toEqual(["main", "review"]);
    expect(rolesUsing({ roles }, 1)).toEqual([]);
  });

  it("choisit un pictogramme par fournisseur", () => {
    expect(providerIcon("claude_subscription")).toBe("✳️");
    expect(providerIcon("anthropic")).toBe("✳️");
    expect(providerIcon("ollama")).toBe("🦙");
    expect(providerIcon("inconnu")).toBe("🔌");
  });
});

describe("aiFormKey", () => {
  const base = {
    connections: [conn(1, "gemini"), { ...conn(2, "ollama"), complete: false }],
    fallbacks: [{ connection_id: 1, model: "m", label: "Gemini · m", provider: "Gemini" }],
  };
  it("ne change pas quand seuls les choix enregistrés changent", () => {
    expect(aiFormKey(base)).toBe("1,2?|1:m");
    expect(aiFormKey({ ...base })).toBe(aiFormKey(base));
  });
  it("change quand une connexion ou la liste de secours change", () => {
    expect(aiFormKey({ ...base, connections: [conn(1, "gemini")] })).not.toBe(aiFormKey(base));
    expect(aiFormKey({ ...base, fallbacks: [] })).not.toBe(aiFormKey(base));
  });
});
