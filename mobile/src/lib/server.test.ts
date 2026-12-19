import { describe, expect, it } from "vitest";
import { normalizeServer, webLessonUrl } from "./server";

describe("normalizeServer", () => {
  it("ajoute https:// quand il manque", () => {
    expect(normalizeServer(" cursus.exemple.fr ")).toBe("https://cursus.exemple.fr");
  });
  it("garde http et le port (serveur de développement)", () => {
    expect(normalizeServer("http://192.168.1.20:8000/")).toBe("http://192.168.1.20:8000");
  });
  it("retire /api et la barre finale", () => {
    expect(normalizeServer("https://cursus.exemple.fr/api/")).toBe("https://cursus.exemple.fr");
    expect(normalizeServer("https://exemple.fr/cursus/")).toBe("https://exemple.fr/cursus");
  });
  it("refuse le vide et les autres protocoles", () => {
    expect(normalizeServer("   ")).toBeNull();
    expect(normalizeServer("ftp://exemple.fr")).toBeNull();
    expect(normalizeServer("javascript://alert(1)")).toBeNull();
  });
});

describe("webLessonUrl", () => {
  it("pointe vers la page de la leçon du site", () => {
    expect(webLessonUrl("https://cursus.exemple.fr", 12)).toBe("https://cursus.exemple.fr/lessons/12");
  });
});
