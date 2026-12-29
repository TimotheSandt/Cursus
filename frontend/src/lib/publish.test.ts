import { describe, expect, it } from "vitest";
import { canRegenerate, publishBlocker } from "./publish";

const ready = { status: "ready", lessons_generated: 10, lessons_total: 10, author_steps_left: 0 } as const;

describe("publishBlocker", () => {
  it("demande d'abord un cours généré en entier", () => {
    expect(publishBlocker({ ...ready, lessons_generated: 3 })).toMatch(/Génère/);
    expect(publishBlocker({ ...ready, status: "planning" })).toMatch(/Génère/);
  });

  it("demande ensuite que l'auteur ait fait tout le cours", () => {
    expect(publishBlocker({ ...ready, author_steps_left: 1 })).toMatch(/il te reste 1 étape \(/);
    expect(publishBlocker({ ...ready, author_steps_left: 4 })).toMatch(/4 étapes/);
  });

  it("laisse publier un cours complet et fait", () => {
    expect(publishBlocker(ready)).toBeNull();
  });
});

describe("canRegenerate", () => {
  const course = { role: "owner", visibility: "private", status: "ready", generating: false } as const;
  it("seulement l'auteur, avant de publier, sans génération en cours", () => {
    expect(canRegenerate(course)).toBe(true);
    expect(canRegenerate({ ...course, visibility: "public" })).toBe(false);
    expect(canRegenerate({ ...course, role: "author" })).toBe(true);
    expect(canRegenerate({ ...course, role: "reader" })).toBe(false);
    expect(canRegenerate({ ...course, generating: true })).toBe(false);
    expect(canRegenerate({ ...course, status: "planning" })).toBe(false);
  });
});
