import { describe, expect, it } from "vitest";
import { modelChoices } from "./models";

describe("modelChoices", () => {
  it("suit la liste du fournisseur, sinon les modèles connus", () => {
    expect(modelChoices(["a", "b"], ["b", "c", "c"])).toEqual(["b", "c"]);
    expect(modelChoices(["a"], [])).toEqual(["a"]);
    expect(modelChoices(["a"], undefined)).toEqual(["a"]);
  });
});
