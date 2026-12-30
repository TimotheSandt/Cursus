import { describe, expect, it } from "vitest";
import {
  filterModels,
  findModel,
  modelChoices,
  modelId,
  modelLabel,
  orderedModels,
  priceText,
  readableAI,
} from "./models";

const CHOICES = ["claude-opus-5-5", "claude-sonnet-5", "gemini-3.6-flash", "gpt-6.2-sol"];

describe("modelChoices", () => {
  it("montre la liste du fournisseur quand elle a été lue, sans doublons", () => {
    expect(modelChoices(["gemini-4-argon"], ["gemini-4-carbon", "gemini-4-carbon"])).toEqual([
      "gemini-4-carbon",
    ]);
  });
  it("garde les modèles connus sans liste du fournisseur", () => {
    expect(modelChoices(["a", "b"], undefined)).toEqual(["a", "b"]);
    expect(modelChoices(["a", "b"], [])).toEqual(["a", "b"]);
  });
});

describe("noms lisibles", () => {
  it("remplace les tirets à l'affichage", () => {
    expect(modelLabel("claude-opus-5-5")).toBe("Claude Opus 5.5");
    expect(modelLabel("gemini-4-argon")).toBe("Gemini 4 Argon");
    expect(modelLabel("claude-haiku-4-5-20251001")).toBe("Claude Haiku 4.5 20251001");
    expect(modelLabel("openai/gpt-oss-120b")).toBe("Openai/GPT OSS 120b");
    expect(modelLabel("gpt-4-1106-preview")).toBe("GPT 4 1106 Preview");
    expect(modelLabel("-")).toBe("-");
  });
  it("ne touche pas au nom de la connexion", () => {
    expect(readableAI("clé-perso · gemini-3.6-flash")).toBe("clé-perso · Gemini 3.6 Flash");
    expect(readableAI("aucune")).toBe("aucune");
  });
});

describe("recherche d'un modèle", () => {
  it("trouve avec ou sans tirets", () => {
    expect(filterModels(CHOICES, "Opus 5.5")).toEqual(["claude-opus-5-5"]);
    expect(filterModels(CHOICES, "sonnet-5")).toEqual(["claude-sonnet-5"]);
    expect(filterModels(CHOICES, " ")).toEqual(CHOICES);
  });
  it("met le nom exact en premier", () => {
    const opus = ["claude-opus-4-6-20260205", "claude-opus-5-6-fast", "claude-opus-5-6"];
    expect(filterModels(opus, "claude opus 5 6")).toEqual([opus[2], opus[1], opus[0]]);
  });
  it("rend toujours l'identifiant exact", () => {
    expect(findModel(CHOICES, "claude sonnet 5")).toBe("claude-sonnet-5");
    expect(findModel(CHOICES, "sonnet")).toBeNull();
    expect(modelId(CHOICES, "Gemini 3.6 Flash")).toBe("gemini-3.6-flash");
    expect(modelId(CHOICES, " mon modele ")).toBe("mon-modele");
  });
});

describe("liste et prix d'une connexion", () => {
  it("met les modèles conseillés d'abord", () => {
    const fetched = { models: ["a", "b", "c"], error: null, prices: {} };
    expect(orderedModels(["c", "z"], fetched)).toEqual(["c", "a", "b"]);
    expect(orderedModels(["c", "z"], undefined)).toEqual(["c", "z"]);
  });
  it("donne le prix, ou dit qu'il manque", () => {
    expect(priceText({ input_per_mtok: 1.5, output_per_mtok: 9 })).toBe("1,50 $ lus · 9,00 $ écrits");
    expect(priceText({ input_per_mtok: 0, output_per_mtok: 0 })).toBe("gratuit");
    expect(priceText(undefined)).toBe("prix inconnu");
  });
});
