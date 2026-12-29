import { describe, expect, it } from "vitest";
import { type Board, type LeaderboardRow, standingText, topRows, valueLabel } from "./friends";

const row = (username: string, value: number, rank: number | null, is_me = false): LeaderboardRow => ({
  user_id: username.length,
  username,
  value,
  rank,
  is_me,
  level: 1,
  streak: 0,
});
const text = (rows: LeaderboardRow[], board: Board = "global") =>
  standingText({ board, period: "week", rows });

describe("classement entre amis", () => {
  it("dit ma place et l'écart avec celui de devant", () => {
    expect(text([row("Ana", 1500, 1), row("moi", 300, 2, true)])).toBe("Encore 1 200 XP pour rattraper Ana.");
    // Ex æquo avec Bob : c'est Ana qu'il faut rattraper.
    expect(text([row("Ana", 9, 1), row("Bob", 5, 2), row("moi", 5, 2, true)])).toContain("Ana");
    expect(text([row("moi", 5, 1, true), row("Bob", 1, 2)])).toBe("Tu es en tête !");
    expect(text([row("Bob", 5, 1), row("moi", 5, 1, true)])).toBe("Tu es premier ex æquo.");
    expect(text([row("Bob", 5, 1), row("moi", 0, null, true)])).toContain("Rien gagné");
  });

  it("compte des bonnes réponses pour le défi du jour", () => {
    expect(text([row("Ana", 8, 1), row("moi", 7, 2, true)], "daily")).toBe(
      "Encore 1 bonne réponse pour rattraper Ana.",
    );
    expect(valueLabel("daily", { value: 8, rank: 1 })).toBe("8 / 10");
    expect(valueLabel("daily", { value: 0, rank: null })).toBe("—");
    expect(valueLabel("global", { value: 1200, rank: 1 })).toBe("1 200 XP");
  });

  it("garde ma ligne sur l'accueil même loin derrière", () => {
    const rows = [row("a", 9, 1), row("b", 8, 2), row("c", 7, 3), row("d", 6, 4), row("moi", 5, 5, true)];
    expect(topRows(rows).map((r) => r.username)).toEqual(["a", "b", "c", "moi"]);
    expect(topRows([rows[4], rows[0]])).toHaveLength(2);
  });
});
