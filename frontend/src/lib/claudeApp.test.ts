import { describe, expect, it } from "vitest";
import { accessRequest, accessTarget, claudeMessage, rewriteMessage } from "./claudeApp";

const course = { id: 12, title: "", topic: "l'électricité", status: "waiting" };

describe("messages à coller dans Claude", () => {
  it("nomme le cours et fait choisir le nombre de leçons", () => {
    const first = claudeMessage(course);
    expect(first).toContain("« l'électricité » (n° 12)");
    expect(first).toContain("combien de leçons");
    expect(first).toContain("ce que j'en attends");
    const next = claudeMessage({ ...course, title: "Circuits", status: "ready" });
    expect(next).toContain("« Circuits »");
    expect(next).toContain("la suite");
  });

  it("vise une leçon précise", () => {
    expect(rewriteMessage({ id: 7, title: "Le courant", course_id: 12 })).toContain("lecon_id 7");
  });
});

describe("demande d'accès", () => {
  const query = new URLSearchParams({
    response_type: "code",
    client_id: "claude",
    redirect_uri: "https://claude.ai/api/mcp/auth_callback",
    code_challenge: "abc",
    code_challenge_method: "S256",
    state: "xyz",
    inconnu: "ignoré",
  });

  it("transmet la demande telle quelle", () => {
    expect(accessRequest(query)).toEqual({
      response_type: "code",
      client_id: "claude",
      redirect_uri: "https://claude.ai/api/mcp/auth_callback",
      code_challenge: "abc",
      code_challenge_method: "S256",
      state: "xyz",
    });
  });

  it("refuse un lien incomplet", () => {
    const broken = new URLSearchParams(query);
    broken.delete("code_challenge");
    expect(accessRequest(broken)).toBeNull();
  });

  it("dit où part l'accès", () => {
    expect(accessTarget("https://claude.ai/api/mcp/auth_callback")).toBe("claude");
    expect(accessTarget("http://localhost:5432/callback")).toBe("computer");
    expect(accessTarget("https://claude.ai.evil.example/x")).toBe("unknown");
    expect(accessTarget("http://localhost@evil.example/callback")).toBe("unknown");
    expect(accessTarget("n'importe quoi")).toBe("unknown");
  });
});
