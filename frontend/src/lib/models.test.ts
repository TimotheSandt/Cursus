import { describe, expect, it } from "vitest";
import { modelChoices } from "./models";

describe("modelChoices", () => {
  it("met ceux du fournisseur d'abord, sans doublon", () => {
    expect(modelChoices(["a", "b"], ["b", "c"])).toEqual(["b", "c", "a"]);
    expect(modelChoices(["a"], undefined)).toEqual(["a"]);
  });
});
