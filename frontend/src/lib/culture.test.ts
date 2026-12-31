import { describe, expect, it } from "vitest";
import {
  bankCost,
  bankCounts,
  needsConfirmation,
  playable,
  bankTarget,
  tasteLabel,
  courseLink,
  courseTopics,
  difficultyChoices,
  explanationParts,
  firstUnanswered,
  interestingThemes,
  isPreparation,
  levelChange,
  type Preparation,
  preparationText,
  type Quiz,
  type QuizResult,
  rankingText,
  rateText,
  rightAnswerText,
  replayRequest,
  requestKey,
  requestTitle,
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
  difficulty: "",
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
    expect(replayRequest({ ...quiz([0]), difficulty: "difficile" })).toEqual({
      kind: "theme",
      theme: "histoire",
      difficulty: "difficile",
    });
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

describe("banque de questions (CUL-15)", () => {
  it("dit où vont les questions", () => {
    expect(bankTarget({ kind: "general", theme: null, subject: "" })).toBe("tous les thèmes");
    expect(bankTarget({ kind: "theme", theme: "histoire", subject: "" })).toBe("« Histoire »");
    expect(bankTarget({ kind: "subject", theme: null, subject: "Les volcans" })).toBe("« Les volcans »");
  });

  it("distingue les questions reprises des nouvelles", () => {
    expect(bankCounts({ reused: 5, added: 1 })).toBe("5 questions reprises, 1 question nouvelle");
    expect(bankCounts({ reused: 0, added: 0 })).toBe("aucune question ajoutée");
  });

  it("montre le coût, l'abonnement ou un prix inconnu", () => {
    expect(bankCost({ count: 12, cost_usd: 0.25, included_usd: 0 })).toMatch(/^environ /);
    expect(bankCost({ count: 12, cost_usd: 0, included_usd: 0.2 })).toBe("compris dans ton abonnement");
    expect(bankCost({ count: 12, cost_usd: 0, included_usd: 0 })).toBe("gratuit");
    expect(bankCost({ count: 12, cost_usd: null, included_usd: null })).toBe("prix du modèle inconnu");
  });
});

describe("nombre libre de questions (CUL-20)", () => {
  it("demande confirmation quand c'est cher ou de prix inconnu", () => {
    expect(needsConfirmation({ count: 48, cost_usd: 0.3, included_usd: 0 })).toBe(false);
    expect(needsConfirmation({ count: 500, cost_usd: 3, included_usd: 0 })).toBe(true);
    expect(needsConfirmation({ count: 2000, cost_usd: 0, included_usd: 9 })).toBe(true);
    expect(needsConfirmation({ count: 12, cost_usd: null, included_usd: null })).toBe(false);
    expect(needsConfirmation({ count: 60, cost_usd: null, included_usd: null })).toBe(true);
  });
  it("sans IA, un sujet se joue avec assez de questions jamais vues", () => {
    const s = { subject: "Les volcans", theme: "nature", questions: 12, unseen: 2 };
    expect(playable(s, true)).toBe(true);
    expect(playable(s, false)).toBe(false);
  });
});

describe("rightAnswerText", () => {
  it("dit en toutes lettres si l'affirmation est vraie ou fausse", () => {
    const vf = { kind: "vrai_faux" as const, choices: ["Vrai", "Faux"] };
    expect(rightAnswerText({ ...vf, correct_index: 1 })).toBe("l'affirmation est fausse");
    expect(rightAnswerText({ ...vf, correct_index: 0 })).toBe("l'affirmation est vraie");
    expect(rightAnswerText({ ...vf, correct_index: null })).toBeNull();
  });

  it("donne le choix juste d'un QCM", () => {
    const q = { kind: "qcm" as const, choices: ["Vénus", "Mercure"], correct_index: 1 };
    expect(rightAnswerText(q)).toBe("c'était « Mercure »");
  });
});

describe("explanationParts", () => {
  it("isole le passage qui montre la réponse", () => {
    expect(explanationParts("Non : des ultrasons. Et un détail.", "des ultrasons")).toEqual({
      before: "Non : ",
      key: "des ultrasons",
      after: ". Et un détail.",
    });
  });

  it("laisse tout en texte normal sans passage, ou s'il n'est pas dans l'explication", () => {
    const plain = { before: "Un fait.", key: "", after: "" };
    expect(explanationParts("Un fait.", null)).toEqual(plain);
    expect(explanationParts("Un fait.", "autre")).toEqual(plain);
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

describe("difficulté au lancement (CUL-24)", () => {
  it("propose « à mon niveau » en premier, pour un thème seulement", () => {
    expect(difficultyChoices("theme").map((d) => d.value)).toEqual([
      "niveau",
      "croissante",
      "facile",
      "moyen",
      "difficile",
    ]);
    expect(difficultyChoices("subject")[0].value).toBe("croissante");
    expect(difficultyChoices("room").some((d) => d.value === "niveau")).toBe(false);
  });

  it("nomme la partie demandée", () => {
    expect(requestTitle({ kind: "theme", theme: "histoire" })).toBe("Histoire");
    expect(requestTitle({ kind: "subject", subject: "Les volcans" })).toBe("Les volcans");
    expect(requestTitle({ kind: "mix" })).toBe("Mélange");
  });
});

describe("questions intéressantes (CUL-28)", () => {
  it("range les thèmes du plus fourni au moins fourni", () => {
    expect(interestingThemes({ sport: 1, arts: 3, histoire: 1 })).toEqual([
      { code: "arts", count: 3 },
      { code: "histoire", count: 1 },
      { code: "sport", count: 1 },
    ]);
  });
  it("ne propose pas de filtre pour un seul thème", () => {
    expect(interestingThemes({ arts: 3 })).toEqual([]);
    expect(interestingThemes({})).toEqual([]);
  });
});
