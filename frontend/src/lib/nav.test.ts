import { describe, expect, it } from "vitest";
import { ACCOUNT_NAV, assistantContext, inAccountMenu, isActive, pageWidth, PRIMARY_NAV } from "./nav";

describe("navigation", () => {
  it("garde 5 entrées principales, dont la culture G", () => {
    expect(PRIMARY_NAV.map((i) => i.href)).toEqual([
      "/",
      "/parcours",
      "/revisions",
      "/culture",
      "/catalogue",
    ]);
  });

  it("n'oublie aucune page : chaque page du menu d'avant reste accessible", () => {
    const all = [...PRIMARY_NAV, ...ACCOUNT_NAV].map((i) => i.href);
    for (const page of [
      "/",
      "/parcours",
      "/revisions",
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
    expect(isActive("/", "/parcours")).toBe(false);
  });

  it("marque une page et ses sous-pages, pas une page au nom voisin", () => {
    expect(isActive("/parcours", "/courses/3")).toBe(true);
    expect(isActive("/catalogue", "/catalogue/3")).toBe(true);
    // Les cartes de mémorisation sont rangées sous « Révisions ».
    expect(isActive("/revisions", "/cartes")).toBe(true);
    expect(isActive("/revisions", "/erreurs")).toBe(true);
    expect(isActive("/parcours", "/parcoursX")).toBe(false);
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
    expect(pageWidth("/revisions")).toBe("max-w-5xl");
    expect(pageWidth("/settings")).toBe("max-w-5xl");
    expect(pageWidth("/profil")).toBe("max-w-5xl");
  });
});

describe("assistantContext", () => {
  it("ouvre la discussion du cours dans un cours et ses niveaux", () => {
    expect(assistantContext("/courses/12")).toEqual({ courseId: 12 });
    expect(assistantContext("/courses/12/niveaux/3")).toEqual({ courseId: 12 });
  });

  it("ouvre l'assistant global ailleurs", () => {
    expect(assistantContext("/")).toBe("global");
    expect(assistantContext("/carte")).toBe("global");
  });

  it("n'affiche pas de bouton sur l'assistant, la connexion, un partage et les leçons", () => {
    for (const path of ["/assistant", "/login", "/lessons/4", "/partage/abc"]) {
      expect(assistantContext(path)).toBeNull();
    }
  });
});
