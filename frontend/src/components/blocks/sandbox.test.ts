import { describe, expect, it } from "vitest";
import { buildSandboxDocument } from "./SandboxView";

describe("buildSandboxDocument", () => {
  it("enveloppe un fragment et ajoute la CSP", () => {
    const doc = buildSandboxDocument("<p>salut</p>");
    expect(doc).toMatch(/^<!doctype html>/);
    expect(doc).toContain("Content-Security-Policy");
    expect(doc).toContain("connect-src 'none'");
    expect(doc).toContain("<body><p>salut</p></body>");
  });

  it.each([
    ["un document complet", '<html><head lang="fr"><title>x</title></head><body></body></html>'],
    ["une balise <header>", "<header>Titre</header><script>fetch('/x')</script>"],
    ["un <head> dans un commentaire", "<!-- <head> --><script>fetch('/x')</script>"],
    ["un script avant le <head>", "<script>fetch('/x')</script><html><head></head></html>"],
  ])("place la CSP avant tout contenu généré (%s)", (_, html) => {
    const doc = buildSandboxDocument(html);
    const csp = doc.indexOf("Content-Security-Policy");
    expect(doc.startsWith('<!doctype html><html><head><meta http-equiv="Content-Security-Policy"')).toBe(
      true,
    );
    expect(csp).toBeLessThan(doc.indexOf(html));
  });
});
