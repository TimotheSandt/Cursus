import { describe, expect, it } from "vitest";
import { AI_APPS, accessRequest, appOf, claudeMessage, rewriteMessage, shortName } from "./claudeApp";

const course = { id: 12, title: "", topic: "l'électricité", status: "waiting" };

describe("messages à coller dans l'app", () => {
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
});

describe("app connectée", () => {
  it("retrouve ses étapes", () => {
    const seen = ["App Claude", "Claude Code", "Codex", "ChatGPT", "Antigravity", "Gemini CLI", "Mistral"];
    expect(seen.map(appOf)).toEqual(["claude", "claude", "codex", "codex", "gemini", "gemini", "mistral"]);
    expect(appOf("Cursor")).toBe("autre");
    expect(appOf(undefined)).toBe(AI_APPS[0].id);
  });

  it("la nomme simplement", () => {
    expect(shortName("App Claude")).toBe("Claude");
    expect(shortName("Gemini CLI")).toBe("Gemini CLI");
  });
});
