import { describe, expect, it } from "vitest";
import { commonsUrl } from "./RealImage";

describe("commonsUrl", () => {
  it("n'accepte que les miniatures de Wikimedia Commons", () => {
    const base = { query: "tram", alt: "Une rue" };
    expect(commonsUrl({ ...base, url: "https://upload.wikimedia.org/a/b.jpg" })).toBe(
      "https://upload.wikimedia.org/a/b.jpg",
    );
    expect(commonsUrl({ ...base, url: "https://evil.example/b.jpg" })).toBeNull();
    expect(commonsUrl({ ...base, url: null })).toBeNull();
  });
});
