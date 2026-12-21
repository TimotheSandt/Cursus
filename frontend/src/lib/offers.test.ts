import { describe, expect, it } from "vitest";
import type { Offer } from "./api";
import { offerSummary } from "./offers";

const base: Offer = {
  id: 1,
  via: "account",
  title: "Couleurs",
  description: "",
  author_email: null,
  chapters: 3,
  documents: 1,
  copy_id: null,
  added: [],
  removed: [],
  new_chapters: [],
  created_at: "2026-12-21T08:00:00Z",
};

describe("partage d'un cours par copie", () => {
  it("annonce une copie à soi au premier partage", () => {
    expect(offerSummary(base)).toMatch(/^3 chapitres et 1 document\. En acceptant, tu as ta propre copie/);
  });

  it("dit qu'une mise à jour garde ses propres changements", () => {
    expect(offerSummary({ ...base, copy_id: 9, added: ["c.md"] })).toMatch(/tes propres changements/);
    expect(offerSummary({ ...base, copy_id: 9, new_chapters: ["La lumière"] })).toMatch(/ces chapitres/);
    expect(offerSummary({ ...base, copy_id: 9 })).toMatch(/Rien n'a changé/);
  });
});
