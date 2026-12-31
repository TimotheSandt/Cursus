import { describe, expect, it } from "vitest";
import type { Authors, CourseAuthor } from "./api";
import {
  aheadLabel,
  authorLine,
  authorTag,
  byline,
  canWrite,
  nextLine,
  parseOptionalLimit,
  selfOnly,
} from "./coauthors";

const me: CourseAuthor = {
  id: 1,
  username: "tim",
  is_creator: true,
  accepted: true,
  lends: true,
  limit_usd: 3,
  spent_usd: 0.41,
  limit_reached: false,
  lessons: 2,
  ready: true,
};
const lea: CourseAuthor = { ...me, id: 2, username: "lea", is_creator: false, limit_usd: null, lessons: 1 };
const data: Authors = { authors: [me, lea], me: 1, turns: [1, 2, 1], next_author_id: 2, ahead: 3 };

describe("canWrite", () => {
  it("créateur et co-auteurs seulement", () => {
    expect((["owner", "author", "reader", "visitor"] as const).map(canWrite)).toEqual([
      true,
      true,
      false,
      false,
    ]);
  });
});

describe("byline", () => {
  it("cite les auteurs qui ont accepté", () => {
    expect(byline(data)).toBe("par toi et lea");
    expect(byline({ authors: [me, { ...lea, accepted: false }], me: 1 })).toBeNull();
    expect(byline({ authors: [me, lea, { ...lea, id: 3, username: "max" }], me: 2 })).toBe(
      "par tim, toi et max",
    );
  });
});

describe("parseOptionalLimit", () => {
  it("vide : pas de limite ; faux : undefined", () => {
    expect(parseOptionalLimit("  ")).toBeNull();
    expect(parseOptionalLimit("2,5")).toBe(2.5);
    expect(parseOptionalLimit("beaucoup")).toBeUndefined();
  });
});

describe("authorLine et authorTag", () => {
  it("compte les leçons d'un parcours, les tours d'un cours", () => {
    expect(authorLine(me, data.turns, "parcours")).toBe("2 leçons · 0,41\u00a0$ sur 3,00\u00a0$");
    expect(authorLine(lea, data.turns, "cours")).toBe("1 tour · 0,41\u00a0$ dépensés");
    expect(authorLine({ ...lea, lends: false }, [], "parcours")).toBe("1 leçon · ne prête pas son IA");
    expect(authorLine({ ...lea, accepted: false }, [], "parcours")).toBe("invitation envoyée");
  });
  it("montre la limite avant le tour", () => {
    expect(authorTag(lea, data)?.label).toBe("son tour");
    expect(authorTag(me, { ...data, next_author_id: 1 })?.label).toBe("ton tour");
    expect(authorTag(me, data)).toBeNull();
    expect(authorTag({ ...lea, limit_reached: true }, data)).toEqual({
      label: "limite atteinte",
      warn: true,
    });
  });
});

describe("nextLine et selfOnly", () => {
  it("dit quelle IA écrit ce que je lance", () => {
    expect(nextLine(data, "parcours")).toBe("La prochaine leçon que tu ouvres sera écrite par l'IA de lea.");
    expect(nextLine({ ...data, next_author_id: 1 }, "cours")).toContain("menée par ton IA");
    expect(nextLine({ ...data, next_author_id: null }, "parcours")).toContain("Aucune IA");
  });
  it("repère un abonnement, qui ne sert que son titulaire", () => {
    expect(selfOnly(data)).toEqual([]);
    expect(selfOnly({ ...data, authors: [me, { ...lea, ready: false }] })).toHaveLength(1);
    expect(selfOnly({ ...data, authors: [me, { ...lea, ready: false, limit_reached: true }] })).toEqual([]);
  });
});

describe("aheadLabel", () => {
  it("s'accorde", () => {
    expect([3, 1, 0].map(aheadLabel)).toEqual([
      "Écrire mes 3 prochaines leçons",
      "Écrire ma prochaine leçon",
      "Plus de leçon à écrire d'avance",
    ]);
  });
});
