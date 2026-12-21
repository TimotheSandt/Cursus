import { describe, expect, it } from "vitest";
import { inlineParts, paginate, pdfName } from "./sheet";

describe("fiche de révision en PDF", () => {
  it("sépare le texte, le gras et les formules", () => {
    expect(inlineParts("La **tension** : $U = RI$ en V")).toEqual([
      { kind: "text", value: "La " },
      { kind: "bold", value: "tension" },
      { kind: "text", value: " : " },
      { kind: "math", value: "U = RI" },
      { kind: "text", value: " en V" },
    ]);
    expect(inlineParts("Coût : 5 $")).toEqual([{ kind: "text", value: "Coût : 5 $" }]);
  });

  it("ne coupe pas une partie entre deux pages", () => {
    const units = [
      { top: 0, bottom: 300 },
      { top: 314, bottom: 700 },
      { top: 714, bottom: 1100 },
      { top: 1114, bottom: 1200 },
    ];
    expect(paginate(units, 1000)).toEqual([
      [0, 700],
      [714, 1200],
    ]);
  });

  it("coupe net une case plus haute qu'une page", () => {
    expect(paginate([{ top: 0, bottom: 2500 }], 1000)).toEqual([
      [0, 1000],
      [1000, 2000],
      [2000, 2500],
    ]);
  });

  it("nomme le fichier sans caractère interdit", () => {
    expect(pdfName('Fiche de révision – Circuits: "Ohm"')).toBe("Fiche de révision – Circuits Ohm.pdf");
  });
});
