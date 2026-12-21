import { describe, expect, it } from "vitest";
import { countUnits, FORMAT_LABELS, IDEA_LABELS, isChapters, partHeading, unitWords } from "./courseFormat";

describe("unitWords", () => {
  it("parle de niveaux pour un parcours et de chapitres pour un cours", () => {
    expect(unitWords("parcours").one).toBe("niveau");
    expect(unitWords("cours").this).toBe("ce chapitre");
  });

  it("traite un cours sans format comme un parcours", () => {
    expect(unitWords(undefined).many).toBe("niveaux");
  });
});

describe("countUnits", () => {
  it("accorde au pluriel", () => {
    expect(countUnits("cours", 1)).toBe("1 chapitre");
    expect(countUnits("cours", 4)).toBe("4 chapitres");
    expect(countUnits("parcours", 2)).toBe("2 niveaux");
  });
});

describe("IDEA_LABELS", () => {
  it("n'étiquette pas la liste de départ", () => {
    expect(IDEA_LABELS.depart).toBeNull();
    expect(IDEA_LABELS.loin).toBe("pour changer");
  });
});

describe("partHeading", () => {
  const levels = [
    { part: "bases" as const },
    { part: "bases" as const },
    { part: "coeur" as const },
    { part: "plus_loin" as const },
  ];

  it("titre le premier chapitre de chaque partie seulement", () => {
    expect(levels.map((_, i) => partHeading(levels, i))).toEqual([
      "Bases",
      undefined,
      "Cœur du cours",
      "Pour aller plus loin",
    ]);
  });

  it("ne titre rien pour un parcours", () => {
    expect(partHeading([{ part: null }], 0)).toBeUndefined();
  });
});

describe("formes d'un cours", () => {
  it("n'a que Parcours et Cours (la révision d'examen est un cours)", () => {
    expect(Object.keys(FORMAT_LABELS)).toEqual(["parcours", "cours"]);
    expect(isChapters("cours")).toBe(true);
    expect(isChapters("parcours")).toBe(false);
    expect(unitWords("cours").many).toBe("chapitres");
  });
});
