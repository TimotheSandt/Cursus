import { describe, expect, it } from "vitest";
import { ACCOUNT_NAV, assistantContext, inAccountMenu, isActive, pageWidth, PRIMARY_NAV } from "./nav";
import { courseNavHref } from "./navCourse";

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
      "/amis",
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
    expect(isActive("/catalogue", "/catalogue/3")).toBe(true);
    // Les cartes de mémorisation sont rangées sous « Révisions ».
    expect(isActive("/revisions", "/cartes")).toBe(true);
    expect(isActive("/revisions", "/erreurs")).toBe(true);
    // Les salons de quiz sont rangés sous « Culture G ».
    expect(isActive("/culture", "/salons/AB3DEF")).toBe(true);
    expect(isActive("/parcours", "/parcoursX")).toBe(false);
    expect(isActive("/couts", "/coutsX")).toBe(false);
  });

  it("sur un cours, allume « Révisions » pour un cours/examen et « Parcours » pour un parcours", () => {
    const cours = { courseId: 3, href: courseNavHref("cours") };
    const parcours = { courseId: 3, href: courseNavHref("parcours") };
    expect(isActive("/revisions", "/courses/3", cours)).toBe(true);
    expect(isActive("/parcours", "/courses/3", cours)).toBe(false);
    expect(isActive("/revisions", "/courses/3/reviser", cours)).toBe(true);
    expect(isActive("/parcours", "/courses/3/niveaux/2", parcours)).toBe(true);
    expect(isActive("/revisions", "/courses/3", parcours)).toBe(false);
    // Forme pas encore chargée, ou celle d'un autre cours : rien d'allumé.
    expect(isActive("/parcours", "/courses/3")).toBe(false);
    expect(isActive("/revisions", "/courses/4", cours)).toBe(false);
    // Les cartes d'un cours vont avec « Révisions ».
    expect(isActive("/revisions", "/courses/4/cartes")).toBe(true);
  });

  it("repère les pages du menu du compte", () => {
    expect(inAccountMenu("/settings")).toBe(true);
    expect(inAccountMenu("/profil")).toBe(true);
    expect(inAccountMenu("/administration")).toBe(true);
    expect(inAccountMenu("/amis")).toBe(true);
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
    expect(pageWidth("/amis")).toBe("max-w-5xl");
    expect(pageWidth("/culture/redaction")).toBe("max-w-5xl");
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
    for (const path of ["/assistant", "/login", "/mot-de-passe", "/lessons/4", "/partage/abc"]) {
      expect(assistantContext(path)).toBeNull();
    }
  });
});
