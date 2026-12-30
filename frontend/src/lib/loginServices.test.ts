import { describe, expect, it } from "vitest";
import { serviceFailure } from "./loginServices";

const read = (query: string) => serviceFailure(new URLSearchParams(query));

describe("retour d'un service de connexion", () => {
  it("explique pourquoi la connexion n'a pas abouti", () => {
    expect(read("service=google&erreur=annule")).toBe("Connexion avec Google annulée.");
    expect(read("service=github&erreur=ferme")).toContain("inscriptions sont fermées");
    expect(read("service=discord&erreur=autre-chose")).toContain("Discord n'a pas marché");
  });

  it("ne dit rien sans erreur, ni pour un service inventé", () => {
    expect(read("")).toBeNull();
    expect(read("service=google")).toBeNull();
    expect(read("service=toString&erreur=annule")).toBeNull();
  });
});
