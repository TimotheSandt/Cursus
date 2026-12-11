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

  it("injecte la CSP au début d'un <head> existant", () => {
    const doc = buildSandboxDocument('<html><head lang="fr"><title>x</title></head><body></body></html>');
    expect(doc.indexOf("Content-Security-Policy")).toBeLessThan(doc.indexOf("<title>"));
  });
});
