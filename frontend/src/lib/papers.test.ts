import { describe, expect, it } from "vitest";
import type { Paper } from "./api";
import { paperByline, papersByDefault } from "./papers";

const paper: Paper = {
  id: 1,
  source: "semantic_scholar",
  title: "T",
  authors: ["A. Lovelace", "A. Turing", "E. Noether", "K. Gödel"],
  year: 2021,
  abstract: "",
  url: "https://doi.org/10.1/x",
  pdf_url: null,
  venue: "Nature",
  citations: 3,
  is_review: false,
};

describe("papers", () => {
  it("proposes papers by default from the advanced level", () => {
    expect(papersByDefault("intermediaire")).toBe(false);
    expect(papersByDefault("avance")).toBe(true);
    expect(papersByDefault("expert")).toBe(true);
  });

  it("formats the byline", () => {
    expect(paperByline(paper)).toBe("A. Lovelace, A. Turing, E. Noether et al. · 2021 · Nature");
    expect(paperByline({ ...paper, authors: ["X"], year: null, venue: null })).toBe("X");
  });
});
