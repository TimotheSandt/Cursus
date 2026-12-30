import { describe, expect, it } from "vitest";
import {
  tasteLabel,
  courseLink,
  courseTopics,
  firstUnanswered,
  isPreparation,
  levelChange,
  type Preparation,
  preparationText,
  type Quiz,
  type QuizResult,
  rankingText,
  rateText,
  replayRequest,
  requestKey,
  scoreComment,
  subjectNote,
  successRate,
  type TriviaQuestion,
} from "./culture";

const question = (id: number, choice: number | null): TriviaQuestion => ({
  id,
  theme: "histoire",
  difficulty: 1,
  kind: "vrai_faux",
  question: "?",
  choices: ["Vrai", "Faux"],
  order: [0, 1],
  choice,
  correct: null,
  correct_index: null,
  explanation: null,
  topic: null,
  stats: null,
  reported: false,
});

const quiz = (choices: (number | null)[]): Quiz => ({
  id: 1,
  kind: "theme",
  title: "Histoire",
  theme: "histoire",
  subject: "",
  level: 1,
  questions: choices.map((c, i) => question(i, c)),
  result: null,
});

const result = (before: number | null, after: number | null): QuizResult => ({
  correct: 5,
  total: 10,
  level_before: before,
  level_after: after,
  ranking: null,
  reward: null,
});

describe("culture générale", () => {
  it("reprend à la première question sans réponse", () => {
    expect(firstUnanswered(quiz([0, 1, null, null]))).toBe(2);
    expect(firstUnanswered(quiz([0, 1]))).toBe(2);
  });

  it("dit combien de joueurs ont trouvé", () => {
    expect(rateText(null)).toBe("Personne n'y a encore répondu.");
    expect(rateText({ count: 1, correct: 1, rate: 100 })).toBe("Tu es le premier à y répondre.");
    expect(rateText({ count: 8, correct: 5, rate: 63 })).toBe("63 % des joueurs ont trouvé (8 réponses).");
  });

  it("commente le score sans jamais punir", () => {
    expect(scoreComment(10, 10)).toContain("Sans faute");
    expect(scoreComment(2, 10)).toContain("explications");
  });

  it("repère un changement de niveau", () => {
    expect(levelChange(result(1, 2))).toBe("up");
    expect(levelChange(result(2, 1))).toBe("down");
    expect(levelChange(result(2, 2))).toBe("same");
    expect(levelChange(result(null, null))).toBeNull();
  });

  it("compare au défi du jour", () => {
    expect(rankingText({ players: 1, average: 6, beaten: null })).toContain("premier");
    expect(rankingText({ players: 3, average: 6.5, beaten: 50 })).toBe(
      "Mieux que 50 % des 2 autres joueurs · moyenne du jour 6,5/10",
    );
    expect(rankingText({ players: 2, average: 8, beaten: 100 })).toBe(
      "Mieux que 100 % des 1 autre joueur · moyenne du jour 8/10",
    );
  });

  it("ouvre la création d'un cours sur le sujet", () => {
    expect(courseLink("La Rome antique & ses routes")).toBe(
      "/nouveau?sujet=La%20Rome%20antique%20%26%20ses%20routes",
    );
  });

  it("calcule la réussite", () => {
    expect(successRate(0, 0)).toBeNull();
    expect(successRate(7, 10)).toBe(70);
  });
});

describe("rejouer", () => {
  it("relance le même thème ou sujet, jamais le défi du jour", () => {
    expect(replayRequest(quiz([0]))).toEqual({ kind: "theme", theme: "histoire" });
    expect(replayRequest({ ...quiz([0]), kind: "subject", theme: "nature", subject: "Les volcans" })).toEqual(
      {
        kind: "subject",
        subject: "Les volcans",
      },
    );
    expect(replayRequest({ ...quiz([0]), kind: "daily", theme: null })).toBeNull();
    expect(replayRequest({ ...quiz([0]), kind: "mix", theme: null })).toEqual({ kind: "mix" });
  });
});

describe("tasteLabel", () => {
  it("dit le goût pour un thème d'après ses notes", () => {
    expect(tasteLabel(null)).toBeNull();
    expect(tasteLabel(undefined)).toBeNull();
    expect(tasteLabel(100)).toBe("Tu aimes");
    expect(tasteLabel(0)).toBeNull();
    expect(tasteLabel(-50)).toBe("Peu pour toi");
  });
});

describe("courseTopics", () => {
  it("prend les sujets proposés, sinon le sujet seul, sinon rien", () => {
    expect(courseTopics({ topic: "A", topics: ["A", "B"] })).toEqual(["A", "B"]);
    expect(courseTopics({ topic: "A", topics: [] })).toEqual(["A"]);
    expect(courseTopics({ topic: "A" })).toEqual(["A"]);
    expect(courseTopics({ topic: null })).toEqual([]);
  });
});

describe("partie préparée en arrière-plan", () => {
  const preparation: Preparation = {
    preparation_id: "abc",
    status: "running",
    kind: "subject",
    theme: null,
    subject: "Les volcans",
    quiz_id: null,
    error: null,
  };

  it("se distingue d'une partie prête", () => {
    expect(isPreparation(preparation)).toBe(true);
    expect(isPreparation({ id: 1, questions: [] } as unknown as Quiz)).toBe(false);
  });

  it("dit ce qui se prépare et retrouve le bouton", () => {
    expect(preparationText(preparation)).toBe("Quiz « Les volcans » en préparation…");
    expect(preparationText({ ...preparation, kind: "theme", theme: "sport" })).toContain("Sport");
    expect(requestKey(preparation)).toBe("subject");
    expect(requestKey({ kind: "theme", theme: "arts" })).toBe("theme:arts");
  });
});

describe("subjectNote", () => {
  const subject = { subject: "Le jazz", theme: "musique" };
  it("dit si un sujet se joue tout de suite ou si l'IA doit écrire", () => {
    expect(subjectNote({ ...subject, questions: 12, unseen: 12 })).toBe("Prêt à jouer");
    expect(subjectNote({ ...subject, questions: 12, unseen: 2 })).toMatch(/^Déjà joué/);
    expect(subjectNote({ ...subject, questions: 0, unseen: 0 })).toBe("L'IA écrira les questions");
  });
});
