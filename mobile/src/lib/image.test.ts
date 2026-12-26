import { describe, expect, it } from "vitest";
import { aspectRatio, commonsUrl, credit } from "./image";

const base = { query: "tram", alt: "Une rue" };

describe("vraies images", () => {
  it("n'accepte que les miniatures de Wikimedia Commons", () => {
    expect(commonsUrl({ ...base, url: "https://upload.wikimedia.org/a/b.jpg" })).toBe(
      "https://upload.wikimedia.org/a/b.jpg",
    );
    expect(commonsUrl({ ...base, url: "https://evil.example/b.jpg" })).toBeNull();
    expect(commonsUrl({ ...base, url: null })).toBeNull();
  });
  it("garde les proportions données, 4/3 sinon", () => {
    expect(aspectRatio({ ...base, width: 800, height: 400 })).toBe(2);
    expect(aspectRatio(base)).toBeCloseTo(4 / 3);
  });
  it("crédite l'auteur et la licence", () => {
    expect(credit({ ...base, author: "Ada", license: "CC BY-SA 4.0" })).toBe("Ada · CC BY-SA 4.0");
    expect(credit(base)).toBe("Auteur inconnu · Licence libre");
  });
});
