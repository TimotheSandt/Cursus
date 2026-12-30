import { describe, expect, it } from "vitest";
import { exactPlayer, playerChoices } from "./playerChoices";

const friends = ["Zoé", "lea", "Marc-lea"];

describe("playerChoices", () => {
  it("propose tous les amis quand rien n'est tapé", () => {
    expect(playerChoices("", friends, null).map((c) => c.name)).toEqual(friends);
  });
  it("met les amis avant les autres comptes, sans doublon", () => {
    expect(playerChoices("LÉ", friends, ["lea", "leo"])).toEqual([
      { name: "lea", friend: true },
      { name: "Marc-lea", friend: true },
      { name: "leo", friend: false },
    ]);
  });
  it("retire les pseudos déjà choisis", () => {
    expect(playerChoices("", friends, null, ["zoe"]).map((c) => c.name)).toEqual(["lea", "Marc-lea"]);
  });
});

describe("exactPlayer", () => {
  it("reconnaît un pseudo malgré les accents, et dit quand il n'existe pas", () => {
    expect(exactPlayer("zoe", friends, null)).toBe("Zoé");
    expect(exactPlayer("leo", friends, null)).toBeUndefined();
    expect(exactPlayer("leo", friends, ["LEO"])).toBe("LEO");
    expect(exactPlayer("leoo", friends, [])).toBeNull();
  });
});
