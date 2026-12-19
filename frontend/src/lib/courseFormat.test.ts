import { describe, expect, it } from "vitest";
import { countUnits, IDEA_LABELS, unitWords } from "./courseFormat";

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
