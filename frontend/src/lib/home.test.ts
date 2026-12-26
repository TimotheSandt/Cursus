import { describe, expect, it } from "vitest";
import type { CourseSummary } from "./api";
import { homeCourses, homeStats, resumeCourse } from "./home";

function course(id: number, extra: Partial<CourseSummary> = {}): CourseSummary {
  return {
    id,
    role: "owner",
    visibility: "private",
    title: `Cours ${id}`,
    topic: "t",
    format: "parcours",
    level: "debutant",
    level_end: "expert",
    description: "",
    domain: null,
    discipline: null,
    created_at: "2026-12-18T00:00:00Z",
    status: "ready",
    error: null,
    full_generation: false,
    use_papers: false,
    brief: null,
    generating: false,
    lessons_total: 10,
    lessons_generated: 4,
    lessons_completed: 0,
    levels_total: 4,
    levels_validated: 0,
    next_lesson_id: 100 + id,
    // Sans chemins séparés, les étapes à suivre sont celles de tout le cours.
    steps_total: extra.lessons_total ?? 10,
    steps_completed: extra.lessons_completed ?? 0,
    ...extra,
  };
}

describe("resumeCourse", () => {
  it("préfère un cours commencé", () => {
    expect(resumeCourse([course(1), course(2, { lessons_completed: 3 })])?.id).toBe(2);
  });
  it("sinon le premier cours avec une étape à faire", () => {
    expect(resumeCourse([course(1, { next_lesson_id: null }), course(2)])?.id).toBe(2);
  });
  it("ignore les cours en préparation et sans étape", () => {
    expect(resumeCourse([course(1, { status: "planning" }), course(2, { next_lesson_id: null })])).toBeNull();
    expect(resumeCourse([])).toBeNull();
  });
});

describe("homeStats", () => {
  it("additionne la progression de tous les cours", () => {
    const stats = homeStats([
      course(1, { lessons_completed: 3, levels_validated: 1 }),
      course(2, { lessons_completed: 10, next_lesson_id: null, levels_validated: 4 }),
      course(3),
    ]);
    expect(stats).toEqual({
      courses: 3,
      inProgress: 1,
      lessonsCompleted: 13,
      lessonsTotal: 30,
      levelsValidated: 5,
      levelsTotal: 12,
    });
  });
});

describe("cours (en chapitres) sur l'accueil", () => {
  it("ne propose pas de reprendre un cours ni ne compte ses étapes", () => {
    const cours = course(9, { format: "cours", next_lesson_id: 3, lessons_total: 16, levels_total: 4 });
    expect(resumeCourse([cours])).toBeNull();
    expect(homeStats([cours])).toMatchObject({ courses: 1, lessonsTotal: 0, levelsTotal: 0 });
  });
});

describe("homeCourses", () => {
  it("garde les plus proches de la fin, puis les plus récents", () => {
    const list = [
      course(1, { created_at: "2026-12-01T00:00:00Z", lessons_completed: 9 }),
      course(2, { created_at: "2026-12-02T00:00:00Z", lessons_completed: 2 }),
      course(3, { created_at: "2026-12-03T00:00:00Z", lessons_completed: 10 }),
      course(4, { created_at: "2026-12-04T00:00:00Z" }),
      course(5, { created_at: "2026-12-05T00:00:00Z", format: "cours", lessons_completed: 0 }),
      course(6, { created_at: "2026-12-06T00:00:00Z" }),
    ];
    // 1 (90 %) et 2 (20 %) ; puis les plus récents : 6, 5. Le 3, fini, ne passe pas devant.
    expect(homeCourses(list).map((c) => c.id)).toEqual([1, 2, 6, 5]);
  });
  it("montre tout quand il y a peu de cours", () => {
    expect(homeCourses([course(1), course(2)]).map((c) => c.id)).toHaveLength(2);
  });
  it("laisse de côté le cours déjà montré dans « Reprendre »", () => {
    const list = [course(1), course(2), course(3)];
    expect(homeCourses(list, 4, 2).map((c) => c.id)).not.toContain(2);
    expect(homeCourses(list, 4, 2)).toHaveLength(2);
    // Un seul cours, déjà dans « Reprendre » : rien à lister (l'accueil le dit en une phrase).
    expect(homeCourses([course(1)], 4, 1)).toEqual([]);
  });
});
