import { describe, expect, it } from "vitest";
import type { LessonSummary } from "./api";
import { moduleProgress, nextStepLabel, stepGlyph, stepNodeState, stepStatus } from "./steps";

const base: LessonSummary = {
  id: 1,
  kind: "lesson",
  title: "t",
  summary: "s",
  generated: true,
  generating: false,
  generation_error: null,
  completed: false,
  locked: false,
  lock_reason: null,
  score_correct: null,
  score_total: null,
  passed: null,
  updated: false,
  notions: [],
};

describe("stepStatus", () => {
  it("signale une étape faite puis bien modifiée, à refaire", () => {
    expect(stepStatus({ ...base, completed: true, updated: true }).icon).toBe("🆕");
    expect(stepStatus({ ...base, updated: true }).icon).toBe("⚪"); // pas encore faite : rien à signaler
  });

  it("montre une leçon en cours d'écriture avant tout le reste", () => {
    expect(stepStatus({ ...base, generating: true, completed: true }).icon).toBe("⏳");
    const stopped = { ...base, generated: false, generation_error: "Écriture arrêtée", stopped: true };
    expect(stepStatus(stopped).note).toContain("arrêtée");
    expect(stepStatus(stopped).note).not.toContain("échec");
    expect(stepStatus(stopped, "reader").note).toBe("pas encore écrite par l'auteur");
  });

  it("dit pourquoi une étape est encore fermée", () => {
    const reason = "Fais d'abord la leçon d'avant (ou le test de la section pour la valider).";
    expect(stepStatus({ ...base, locked: true, lock_reason: reason })).toEqual({ icon: "🔒", note: reason });
    expect(stepStatus({ ...base, kind: "exam", locked: true }).icon).toBe("🔒");
  });

  it("donne une icône propre au résumé express, fait comme une leçon (sans réussite)", () => {
    expect(stepStatus({ ...base, kind: "recap" })).toEqual({ icon: "⚡", note: null });
    expect(
      stepStatus({ ...base, kind: "recap", completed: true, passed: null, score_correct: 2, score_total: 4 }),
    ).toEqual({ icon: "✅", note: null });
  });

  it("donne le score d'un test, réussi ou à retenter", () => {
    const done = { ...base, kind: "test" as const, completed: true, score_correct: 4, score_total: 5 };
    expect(stepStatus({ ...done, passed: true })).toEqual({ icon: "✅", note: "réussi (4/5)" });
    expect(stepStatus({ ...done, passed: false, score_correct: 3 }).note).toBe(
      "à retenter (3/5, 70 % requis)",
    );
  });

  it("signale une écriture ratée ou pas encore faite", () => {
    expect(stepStatus({ ...base, generated: false, generation_error: "quota" }).icon).toBe("⚠️");
    expect(stepStatus({ ...base, kind: "test", generated: false })).toEqual({
      icon: "📝",
      note: "pas encore écrite",
    });
  });

  it("dit au lecteur que l'auteur n'a pas encore écrit l'étape", () => {
    expect(stepStatus({ ...base, generated: false, generation_error: "quota" }, "reader")).toEqual({
      icon: "⚪",
      note: "pas encore écrite par l'auteur",
    });
  });
});

describe("stepNodeState et stepGlyph", () => {
  it("leçon faite, en cours, ouverte", () => {
    expect(stepNodeState({ ...base, completed: true }, 9)).toBe("done");
    expect(stepNodeState({ ...base, id: 9 }, 9)).toBe("now");
    expect(stepNodeState(base, 9)).toBe("open");
  });
  it("examen fermé ou étape pas écrite : fermée", () => {
    expect(stepNodeState({ ...base, kind: "exam", locked: true }, null)).toBe("lock");
    expect(stepNodeState({ ...base, generated: false }, null)).toBe("lock");
    expect(stepNodeState({ ...base, generated: false, generating: true }, null)).toBe("open");
  });
  it("test raté : pas fait, à retenter", () => {
    const failed = { ...base, kind: "test" as const, completed: true, passed: false };
    expect(stepNodeState(failed, null)).toBe("open");
    expect(stepGlyph(failed, "open", 3)).toBe("↻");
    expect(stepNodeState({ ...failed, passed: true }, null)).toBe("done");
  });
  it("signes", () => {
    expect(stepGlyph(base, "done", 2)).toBe("✓");
    expect(stepGlyph(base, "now", 2)).toBe("▶");
    expect(stepGlyph(base, "open", 2)).toBe("2");
    expect(stepGlyph({ ...base, kind: "test" }, "lock", 2)).toBe("T");
    expect(stepGlyph({ ...base, kind: "exam" }, "lock", 2)).toBe("E");
  });
});

describe("moduleProgress", () => {
  const steps: LessonSummary[] = [
    { ...base, id: 1, completed: true },
    { ...base, id: 2 },
    { ...base, id: 3, kind: "test", completed: true, passed: false },
    { ...base, id: 4, kind: "test", completed: true, passed: true },
  ];

  it("place la leçon ouverte et compte les étapes faites (test raté : pas fait)", () => {
    expect(moduleProgress(steps, 2)).toEqual({
      states: ["done", "current", "todo", "done"],
      position: 2,
      done: 2,
    });
  });

  it("garde la leçon ouverte comme étape en cours même si elle est déjà faite", () => {
    const progress = moduleProgress(steps, 1);
    expect(progress.states[0]).toBe("current");
    expect(progress.done).toBe(2);
  });

  it("ne place rien si la leçon n'est pas dans la liste", () => {
    expect(moduleProgress([], 9)).toEqual({ states: [], position: 0, done: 0 });
  });
});

describe("nextStepLabel", () => {
  const steps: LessonSummary[] = [
    { ...base, id: 1 },
    { ...base, id: 2 },
  ];

  it("nomme l'étape suivante du module, puis le module suivant après sa dernière étape", () => {
    expect(nextStepLabel({ kind: "lesson", next_lesson_id: 2, module_steps: steps })).toBe("Étape suivante");
    expect(nextStepLabel({ kind: "test", next_lesson_id: 7, module_steps: steps })).toBe("Module suivant");
  });

  it("mène au niveau suivant après un résumé express ou l'examen, à rien en fin de cours", () => {
    expect(nextStepLabel({ kind: "recap", next_lesson_id: 7, module_steps: [] })).toBe("Niveau suivant");
    expect(nextStepLabel({ kind: "exam", next_lesson_id: 7, module_steps: steps })).toBe("Niveau suivant");
    expect(nextStepLabel({ kind: "lesson", next_lesson_id: null, module_steps: steps })).toBeNull();
  });
});
