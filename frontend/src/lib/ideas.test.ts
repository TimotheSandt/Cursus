import { describe, expect, it } from "vitest";
import { ideasQuery, type SavedIdea } from "./api";
import {
  cultureReason,
  findSaved,
  newCourseHref,
  placeFromParams,
  placeLabel,
  topicKey,
  withIdea,
} from "./ideas";

const idea = (id: number, topic: string): SavedIdea => ({ id, topic, reason: "", source: "manuel" });

describe("idées gardées", () => {
  it("compare les sujets sans la casse ni les espaces", () => {
    expect(topicKey("  Les   Fractales ")).toBe("les fractales");
    expect(topicKey("Électricité")).toBe(topicKey("électricité"));
  });

  it("retrouve l'idée gardée d'un sujet", () => {
    const ideas = [idea(1, "Les fractales"), idea(2, "Le jazz modal")];
    expect(findSaved(ideas, "le JAZZ modal")?.id).toBe(2);
    expect(findSaved(ideas, "La mer")).toBeUndefined();
    expect(findSaved(ideas, "   ")).toBeUndefined();
    expect(findSaved(null, "Les fractales")).toBeUndefined();
  });

  it("ajoute en tête sans doublon", () => {
    const ideas = [idea(1, "A a"), idea(2, "B b")];
    expect(withIdea(ideas, idea(2, "B b")).map((i) => i.id)).toEqual([2, 1]);
    expect(withIdea(null, idea(3, "C c")).map((i) => i.id)).toEqual([3]);
  });

  it("garde la question de Culture G comme raison, coupée à 300 signes", () => {
    expect(cultureReason("Qui a peint Guernica ?")).toBe("Question de Culture G : Qui a peint Guernica ?");
    expect(cultureReason("x".repeat(400))).toHaveLength(300);
  });
});

describe("idées d'un domaine de la carte (CRS-13)", () => {
  it("passe le domaine et la discipline à la page de création", () => {
    expect(newCourseHref("sciences", "Physique & chimie")).toBe(
      "/nouveau?domaine=sciences&discipline=Physique+%26+chimie",
    );
    expect(newCourseHref("arts")).toBe("/nouveau?domaine=arts");
    // Cours d'avant la carte : pas de domaine à proposer.
    expect(newCourseHref("non_classe", "X")).toBe("/nouveau");
  });

  it("relit le domaine de l'adresse, et seulement un domaine connu", () => {
    const params = (q: string) => new URLSearchParams(q);
    expect(placeFromParams(params("domaine=sciences&discipline=Physique"))).toEqual({
      domain: "sciences",
      discipline: "Physique",
    });
    expect(placeFromParams(params("domaine=langues&discipline=%20"))).toEqual({
      domain: "langues",
      discipline: null,
    });
    expect(placeFromParams(params("domaine=cuisine"))).toBeNull();
    expect(placeFromParams(params("sujet=x"))).toBeNull();
  });

  it("nomme la liste d'idées", () => {
    expect(placeLabel({ domain: "sciences", discipline: "Physique" })).toBe("Sciences › Physique");
    expect(placeLabel({ domain: "sciences_humaines" })).toBe("Sciences humaines");
  });

  it("demande les idées du domaine au serveur", () => {
    expect(ideasQuery(false, null)).toBe("");
    expect(ideasQuery(true, null)).toBe("?refresh=true");
    expect(ideasQuery(true, { domain: "arts", discipline: "Musique" })).toBe(
      "?refresh=true&domain=arts&discipline=Musique",
    );
  });
});
