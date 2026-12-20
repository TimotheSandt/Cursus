import { describe, expect, it } from "vitest";
import type { SavedIdea } from "./api";
import { cultureReason, findSaved, topicKey, withIdea } from "./ideas";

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
