import { describe, expect, it } from "vitest";
import {
  byRank,
  formatSpent,
  medal,
  nextPoll,
  parseCode,
  parseCount,
  type Room,
  type RoomPlayer,
  roomTitle,
  roomToRejoin,
  type RoomSummary,
  winnerText,
  writingText,
} from "./rooms";

const player = (username: string, rank: number | null, score = 100, is_me = false): RoomPlayer => ({
  user_id: username.length,
  username,
  is_host: false,
  is_me,
  present: true,
  playing: rank !== null,
  answered: false,
  score,
  rank,
  last_points: null,
  last_choice: null,
  correct: null,
  ai: false,
  ai_turns: 0,
});

const room = (patch: Partial<Room>): Room => ({
  code: "AB3DEF",
  kind: "mix",
  theme: null,
  subject: "",
  difficulty: "croissante",
  question_count: 10,
  seconds: 20,
  reveal_seconds: 10,
  shared_ai: false,
  writer: null,
  my_ai: null,
  status: "running",
  error: null,
  is_host: true,
  host: "Ana",
  players: [],
  number: 1,
  total: 10,
  phase: "question",
  phase_ms: 20000,
  remaining_ms: 12000,
  question: null,
  quiz_id: null,
  xp: null,
  ...patch,
});

describe("salons de quiz", () => {
  it("nomme le salon d'après ses questions", () => {
    expect(roomTitle({ kind: "mix", theme: null, subject: "" })).toBe("Mélange");
    expect(roomTitle({ kind: "theme", theme: "arts", subject: "" })).toBe("Arts et littérature");
    expect(roomTitle({ kind: "subject", theme: null, subject: "Les volcans" })).toBe("Les volcans");
  });

  it("dit quelle IA écrit les questions", () => {
    const text = (patch: Partial<Room>) => writingText(room({ status: "preparing", ...patch }));
    expect(text({})).toContain("l'IA de Ana en écrit");
    expect(text({ shared_ai: true })).toContain("une IA du salon en écrit");
    expect(text({ shared_ai: true, writer: "Bob" })).toContain("L'IA de Bob écrit");
    expect(text({})).toContain("Ana commence la partie");
    expect([formatSpent(0), formatSpent(0.004), formatSpent(1.5)]).toEqual([
      "0,00 $",
      "moins de 0,01 $",
      "1,50 $",
    ]);
  });

  it("classe les joueurs, ceux qui attendent en dernier", () => {
    const list = [player("Zoé", null), player("Bob", 2), player("Ana", 1)];
    expect(byRank(list).map((p) => p.username)).toEqual(["Ana", "Bob", "Zoé"]);
    expect([medal(1), medal(4), medal(null)]).toEqual(["🥇", "4e", "…"]);
  });

  it("annonce le vainqueur, l'égalité ou personne", () => {
    expect(winnerText([player("Ana", 1, 100, true), player("Bob", 2)])).toBe("Tu gagnes la partie !");
    expect(winnerText([player("Bob", 1), player("Ana", 2, 0, true)])).toBe("Bob gagne la partie !");
    expect(winnerText([player("Bob", 1), player("Ana", 1, 100, true)])).toBe("Égalité entre Bob et toi !");
    expect(winnerText([player("Bob", 1, 0), player("Ana", 1, 0)])).toBe("Personne n'a marqué cette fois.");
  });

  it("relit l'état juste à la fin de la phase", () => {
    expect(nextPoll(room({}))).toBe(1000);
    expect(nextPoll(room({ remaining_ms: 100 }))).toBe(850);
    expect(nextPoll(room({ phase: "reveal", remaining_ms: 200 }))).toBe(250);
    expect(nextPoll(room({ status: "lobby", phase: null, remaining_ms: null }))).toBe(1500);
  });

  it("lit un code tapé ou un lien collé", () => {
    expect(parseCode(" ab3-def ")).toBe("AB3DEF");
    expect(parseCode("https://cursus.exemple.fr/salons/AB3DEF?x=1")).toBe("AB3DEF");
  });
});

describe("roomToRejoin", () => {
  const room = (code: string, status: Room["status"], active = true): RoomSummary => ({
    code,
    status,
    active,
    title: "Mélange",
    host: "Ana",
    players: 2,
  });
  it("prend la partie en cours, sinon le salon le plus récent", () => {
    expect(roomToRejoin([room("A", "lobby"), room("B", "running")], "/")?.code).toBe("B");
    expect(roomToRejoin([room("A", "lobby"), room("B", "finished")], "/courses/1")?.code).toBe("A");
  });
  it("ne propose rien sans salon actif, ni sur les pages des salons", () => {
    expect(roomToRejoin([room("A", "running", false)], "/")).toBeNull();
    expect(roomToRejoin([room("A", "running")], "/salons/A")).toBeNull();
    expect(roomToRejoin([room("A", "running")], "/salons")).toBeNull();
  });
});

describe("nombre de questions d'un salon", () => {
  it("accepte de 3 à 30, en nombre entier", () => {
    expect(parseCount("12")).toBe(12);
    for (const bad of ["", "2", "31", "7.5", "abc"]) expect(parseCount(bad)).toBeNull();
  });
});
