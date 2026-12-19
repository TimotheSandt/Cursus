import { describe, expect, it } from "vitest";
import { ACCOUNT_NAV, inAccountMenu, isActive, pageWidth, PRIMARY_NAV } from "./nav";

describe("navigation", () => {
  it("garde au plus 4 entrées principales", () => {
    expect(PRIMARY_NAV.map((i) => i.href)).toEqual(["/", "/carte", "/erreurs", "/catalogue"]);
  });

  it("n'oublie aucune page : chaque page du menu d'avant reste accessible", () => {
    const all = [...PRIMARY_NAV, ...ACCOUNT_NAV].map((i) => i.href);
    for (const page of [
      "/",
      "/carte",
      "/erreurs",
      "/catalogue",
      "/documents",
      "/assistant",
      "/couts",
      "/settings",
      "/profil",
    ]) {
      expect(all).toContain(page);
    }
    expect(new Set(all).size).toBe(all.length);
  });

  it("marque l'accueil seulement sur /", () => {
    expect(isActive("/", "/")).toBe(true);
    expect(isActive("/", "/carte")).toBe(false);
  });

  it("marque une page et ses sous-pages, pas une page au nom voisin", () => {
    expect(isActive("/carte", "/carte")).toBe(true);
    expect(isActive("/catalogue", "/catalogue/3")).toBe(true);
    expect(isActive("/couts", "/coutsX")).toBe(false);
  });

  it("repère les pages du menu du compte", () => {
    expect(inAccountMenu("/settings")).toBe(true);
    expect(inAccountMenu("/profil")).toBe(true);
    expect(inAccountMenu("/carte")).toBe(false);
  });

  it("choisit la largeur du contenu", () => {
    expect(pageWidth("/")).toBe("max-w-6xl");
    expect(pageWidth("/courses/1")).toBe("max-w-6xl");
    expect(pageWidth("/carte")).toBe("max-w-6xl");
    expect(pageWidth("/erreurs")).toBe("max-w-5xl");
    expect(pageWidth("/settings")).toBe("max-w-3xl");
  });
});
