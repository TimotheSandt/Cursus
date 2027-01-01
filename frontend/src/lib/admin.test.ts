import { describe, expect, it } from "vitest";
import {
  accountName,
  type AdminAccount,
  type AdminSubject,
  comparedText,
  filterAccounts,
  passwordLink,
  seenText,
  subjectRows,
} from "./admin";

const account = (username: string | null, email: string) => ({ username, email }) as AdminAccount;

describe("espace admin", () => {
  it("donne l'avancement des doubles sur toute la banque", () => {
    expect(comparedText({ in_service: 522, uncompared: 125 })).toBe("397 questions sur 522 déjà comparées");
    expect(comparedText({ in_service: 5, uncompared: 4 })).toBe("1 question sur 5 déjà comparée");
  });

  it("nomme un compte par son pseudo, sinon son e-mail", () => {
    expect(accountName(account("Léa", "lea@exemple.fr"))).toBe("Léa");
    expect(accountName(account(null, "lea@exemple.fr"))).toBe("lea@exemple.fr");
  });

  it("cherche dans le pseudo et l'e-mail, sans accents ni majuscules", () => {
    const all = [account("Léa", "a@exemple.fr"), account(null, "max@exemple.fr")];
    expect(filterAccounts(all, " lea ")).toEqual([all[0]]);
    expect(filterAccounts(all, "MAX")).toEqual([all[1]]);
    expect(filterAccounts(all, "")).toHaveLength(2);
  });

  it("dit quand un compte est venu, en jours du calendrier", () => {
    const now = new Date(2026, 11, 29, 1, 0);
    const at = (...d: [number, number, number, number]) => new Date(...d).toISOString();
    expect(seenText(at(2026, 11, 29, 0), now)).toBe("vu aujourd'hui");
    expect(seenText(at(2026, 11, 28, 23), now)).toBe("vu hier");
    expect(seenText(at(2026, 11, 26, 12), now)).toBe("vu il y a 3 jours");
    expect(seenText(at(2026, 8, 1, 12), now)).toBe("vu il y a 3 mois");
    expect(seenText(null, now)).toBe("pas vu récemment");
  });

  it("met le jeton après # (jamais envoyé au serveur avec la page)", () => {
    const url = new URL(passwordLink("abc", "https://exemple.fr"));
    expect([url.pathname, url.hash, url.search]).toEqual(["/mot-de-passe", "#abc", ""]);
  });
});

describe("arbre des sujets (ADM-09)", () => {
  const subject = (key: string, parent_key: string | null, theme = "ecrans", other: string[] = []) =>
    ({
      key,
      name: key,
      theme,
      parent_key,
      other_names: other.map((name) => ({ key: name, name })),
    }) as AdminSubject;
  const all = [
    subject("Alien", null),
    subject("Un nouvel espoir", "Star Wars", "ecrans", ["Épisode IV"]),
    subject("Star Wars", null),
    subject("Le jazz", null, "musique"),
  ];
  const names = (query: string) =>
    subjectRows(all, "ecrans", query).map((r) => `${r.depth} ${r.subject.name}`);

  it("met chaque sujet sous celui qui le contient", () => {
    expect(names("")).toEqual(["0 Alien", "0 Star Wars", "1 Un nouvel espoir"]);
  });
  it("cherche aussi les autres noms, et montre ce qui est au-dessus", () => {
    expect(names("episode")).toEqual(["0 Star Wars", "1 Un nouvel espoir"]);
    expect(names("jazz")).toEqual([]);
  });
});
