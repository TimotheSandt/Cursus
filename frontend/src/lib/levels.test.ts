import { describe, expect, it } from "vitest";
import type { CourseLevel, CourseModule, LessonSummary } from "./api";
import {
  courseBusy,
  currentLevel,
  levelNodeState,
  findLevel,
  KIND_LABELS,
  missingInLevel,
  splitBranches,
  splitModules,
  levelsInProgress,
  pathTree,
  routeLabel,
  validatedLabel,
} from "./levels";

const lesson: LessonSummary = {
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

function mod(id: number, kind: CourseModule["kind"], lessons: LessonSummary[] = []): CourseModule {
  return { id, kind, title: `m${id}`, level: null, objectives: [], lessons };
}

function level(id: number, extra: Partial<CourseLevel> = {}): CourseLevel {
  return {
    id,
    position: id,
    level: "debutant",
    title: `Niveau ${id}`,
    description: "",
    notions: [],
    mastery: [],
    status: "ready",
    error: null,
    generating: false,
    lessons_total: 4,
    lessons_generated: 4,
    lessons_completed: 0,
    validated: false,
    validated_by: null,
    recap_lesson_id: null,
    exam_lesson_id: null,
    next_lesson_id: null,
    modules: [],
    ...extra,
  };
}

describe("validatedLabel", () => {
  it("dit comment le niveau a été validé", () => {
    expect(validatedLabel({ validated: true, validated_by: "exam" })).toBe("✓ Validé (examen)");
    expect(validatedLabel({ validated: true, validated_by: "essentiel" })).toBe("✓ Essentiel revu");
    expect(validatedLabel({ validated: true, validated_by: "recap" })).toBe("✓ Validé (résumé express)");
    expect(validatedLabel({ validated: true, validated_by: null })).toBe("✓ Validé");
    expect(validatedLabel({ validated: false, validated_by: null })).toBeNull();
  });
});

describe("currentLevel", () => {
  const levels = [level(1, { validated: true, validated_by: "recap" }), level(2), level(3)];

  it("renvoie le premier niveau pas encore validé", () => {
    expect(currentLevel(levels)?.id).toBe(2);
    expect(currentLevel([level(1, { validated: true })])).toBeNull();
  });

  it("laisse de côté la partie « pour aller plus loin »", () => {
    const withFurther = [level(1, { validated: true }), level(2, { part: "plus_loin", status: "todo" })];
    expect(currentLevel(withFurther)).toBeNull();
  });
});

describe("findLevel", () => {
  const levels = [level(10), level(20), level(30)];

  it("donne le niveau et ses voisins", () => {
    const found = findLevel(levels, 20);
    expect(found?.index).toBe(1);
    expect(found?.previous?.id).toBe(10);
    expect(found?.next?.id).toBe(30);
  });

  it("n'a pas de voisin avant le premier ni après le dernier", () => {
    expect(findLevel(levels, 10)?.previous).toBeNull();
    expect(findLevel(levels, 30)?.next).toBeNull();
  });

  it("renvoie null pour un niveau inconnu", () => {
    expect(findLevel(levels, 99)).toBeNull();
  });
});

describe("parcours qui se sépare en chemins", () => {
  // Tronc, puis Images ou Texte ; Texte se sépare encore en Agents ou Code.
  const split = (done: number[], begun: number[] = []) =>
    [
      level(1),
      level(2, { path: ["Images"] }),
      level(3, { path: ["Images"] }),
      level(4, { path: ["Texte"] }),
      level(5, { path: ["Texte", "Agents"] }),
      level(6, { path: ["Texte", "Code"] }),
    ].map((l) => ({
      ...l,
      validated: done.includes(l.id),
      lessons_completed: begun.includes(l.id) ? 1 : 0,
    }));
  const ids = (levels: { id: number }[]) => levels.map((l) => l.id);

  it("range les niveaux en arbre", () => {
    const tree = pathTree(split([]));
    expect(ids(tree.levels)).toEqual([1]);
    expect(tree.children.map((c) => [routeLabel(c.path), ids(c.levels)])).toEqual([
      ["Images", [2, 3]],
      ["Texte", [4]],
    ]);
    expect(tree.children[1].children.map((c) => routeLabel(c.path))).toEqual([
      "Texte › Agents",
      "Texte › Code",
    ]);
    expect(pathTree([level(1), level(2)]).children).toEqual([]);
  });

  it("un chemin est fini avec une de ses suites", () => {
    const tree = pathTree(split([1, 4, 6]));
    expect(tree.children.map((c) => [c.started, c.done])).toEqual([
      [false, false],
      [true, true],
    ]);
    expect(pathTree(split([1, 4])).children[1].done).toBe(false);
  });

  it("suit le tronc commun, puis le chemin commencé, sans en choisir un d'office", () => {
    expect(currentLevel(split([]))?.id).toBe(1);
    expect(currentLevel(split([1]), [])).toBeNull();
    expect(currentLevel(split([1]), ["Texte"])?.id).toBe(4);
    expect(currentLevel(split([1, 4]), ["Texte"])).toBeNull();
    expect(currentLevel(split([1, 4]), ["Texte", "Code"])?.id).toBe(6);
  });

  it("garde une place sur chaque chemin commencé", () => {
    expect(ids(levelsInProgress(pathTree(split([]))))).toEqual([1]);
    expect(ids(levelsInProgress(pathTree(split([1]))))).toEqual([]);
    expect(ids(levelsInProgress(pathTree(split([1, 2, 4], [5]))))).toEqual([3, 5]);
  });

  it("les voisins d'un niveau restent sur sa route", () => {
    const text = findLevel(split([1]), 4);
    expect([text?.index, text?.total, text?.previous?.id, text?.next]).toEqual([1, 2, 1, null]);
    expect(findLevel(split([1]), 2)?.next?.id).toBe(3);
    expect(findLevel(split([1]), 6)?.previous?.id).toBe(4);
    // Avant une séparation : pas de « suivant », un chemin à choisir.
    expect([1, 3, 4, 6].map((id) => findLevel(split([1]), id)?.fork)).toEqual([true, false, true, false]);
  });
});

describe("missingInLevel", () => {
  it("compte les étapes pas encore écrites", () => {
    expect(missingInLevel({ lessons_total: 6, lessons_generated: 2 })).toBe(4);
    expect(missingInLevel({ lessons_total: 0, lessons_generated: 0 })).toBe(0);
  });
});

describe("courseBusy", () => {
  const ready = { status: "ready" as const, generating: false };

  it("est vrai tant que le plan du cours ou d'un niveau se prépare", () => {
    expect(courseBusy({ ...ready, status: "planning", levels: [] })).toBe(true);
    expect(courseBusy({ ...ready, levels: [level(1, { status: "planning" })] })).toBe(true);
  });

  it("est vrai pendant une génération du cours, d'un niveau ou d'une leçon", () => {
    expect(courseBusy({ ...ready, generating: true, levels: [] })).toBe(true);
    expect(courseBusy({ ...ready, levels: [level(1, { generating: true })] })).toBe(true);
    const writing = level(1, { modules: [mod(1, "module", [{ ...lesson, generating: true }])] });
    expect(courseBusy({ ...ready, levels: [writing] })).toBe(true);
  });

  it("est faux quand tout est au repos, même avec un niveau en échec", () => {
    const levels = [level(1, { modules: [mod(1, "module", [lesson])] }), level(2, { status: "failed" })];
    expect(courseBusy({ ...ready, levels })).toBe(false);
  });
});

describe("splitModules", () => {
  it("sépare résumé express, modules et examen", () => {
    const parts = splitModules({
      modules: [mod(1, "recap"), mod(2, "module"), mod(3, "module"), mod(4, "exam")],
    });
    expect(parts.recap?.id).toBe(1);
    expect(parts.modules.map((m) => m.id)).toEqual([2, 3]);
    expect(parts.exam?.id).toBe(4);
  });

  it("tolère un niveau sans résumé ni examen (plan pas encore écrit)", () => {
    expect(splitModules({ modules: [] })).toEqual({ recap: null, modules: [], exam: null });
  });
});

describe("KIND_LABELS", () => {
  it("nomme l'examen du niveau et le résumé express", () => {
    expect(KIND_LABELS.exam).toBe("🎓 Examen du niveau");
    expect(KIND_LABELS.recap).toBe("⚡ Résumé express");
    expect(KIND_LABELS.lesson).toBeNull();
  });
});

describe("levelNodeState", () => {
  it("validé, en cours, prêt, en préparation", () => {
    const current = level(2);
    expect(levelNodeState(level(1, { validated: true }), [current])).toBe("done");
    expect(levelNodeState(current, [current])).toBe("now");
    expect(levelNodeState(level(3), [current])).toBe("open");
    expect(levelNodeState(level(4, { status: "planning" }), [current])).toBe("lock");
    expect(levelNodeState(level(5, { status: "failed" }), [])).toBe("lock");
    expect(levelNodeState(level(6, { status: "todo", part: "plus_loin" }), [])).toBe("open");
  });
});

describe("splitBranches", () => {
  it("sépare le tronc commun des branches, dans l'ordre", () => {
    const a = { ...mod(1, "module"), branch: null };
    const b = { ...mod(2, "module"), branch: "Physique" };
    const c = { ...mod(3, "module"), branch: "Physique" };
    const d = { ...mod(4, "module"), branch: "Optimisation" };
    const { trunk, branches } = splitBranches([a, b, c, d]);
    expect(trunk.map((m) => m.id)).toEqual([1]);
    expect(branches.map((x) => [x.name, x.modules.map((m) => m.id)])).toEqual([
      ["Physique", [2, 3]],
      ["Optimisation", [4]],
    ]);
  });
});
