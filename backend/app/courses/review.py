"""Relecture par l'IA de revue : problèmes, suggestions, idées d'exercices.

La revue lit une leçon seule, ou tout un ensemble d'un coup (section, niveau ou cours entier,
voir `Scope`) pour juger aussi la progression d'une leçon à l'autre ; l'avis est toujours
rangé leçon par leçon. La revue est un avis : elle ne modifie pas la leçon. L'IA qui a écrit
peut en tenir compte (voir service.generate_lesson, `feedback`).
"""

import json
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.base import Provider, generate
from app.ai.roles import label_of
from app.courses import prompts, service
from app.models import Course, CourseLevel, Lesson
from app.usage import meter

# Taille maximale des blocs envoyés au relecteur (une leçon fait d'habitude 5 à 15 ko).
MAX_LESSON_CHARS = 40_000
# Taille maximale d'une relecture d'ensemble (environ 75 000 jetons) : au-delà, les leçons à
# juger sont réparties en plusieurs appels, et les autres ne sont données qu'en résumé.
MAX_SCOPE_CHARS = 300_000
# Leçons jugées par appel : la réponse (un avis par leçon) doit tenir dans la sortie du modèle.
MAX_TARGETS_PER_CALL = 8


class ReviewIssue(BaseModel):
    severity: Literal["grave", "moyen", "mineur"]
    # Numéro du bloc concerné (à partir de 1), ou null pour la leçon entière.
    block: int | None
    problem: str = Field(min_length=1, max_length=800)
    fix: str = Field(max_length=800)


class ExerciseIdea(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=800)
    # Type de bloc à utiliser (quiz, simulation, sandbox…).
    block_type: str = Field(max_length=40)


class LessonReview(BaseModel):
    verdict: Literal["bon", "a_ameliorer", "a_reecrire"]
    summary: str = Field(min_length=1, max_length=1000)
    issues: list[ReviewIssue] = Field(max_length=15)
    # Pour rendre la leçon plus claire et plus agréable.
    suggestions: list[str] = Field(max_length=10)
    exercise_ideas: list[ExerciseIdea] = Field(max_length=5)


class ScopedReview(LessonReview):
    # Numéro de la leçon dans l'ensemble (L1, L2…).
    lesson: int


class ScopeReview(BaseModel):
    """Relecture d'un ensemble : avis général, puis un avis par leçon à relire."""

    overview: str = Field(min_length=1, max_length=1500)
    lessons: list[ScopedReview] = Field(max_length=MAX_TARGETS_PER_CALL)


def numbered_blocks(blocks: list[dict[str, object]]) -> str:
    text = "\n".join(
        f"[{i}] {json.dumps(block, ensure_ascii=False)}" for i, block in enumerate(blocks, 1)
    )
    return text[:MAX_LESSON_CHARS]


async def review_lesson(session: Session, provider: Provider, lesson: Lesson) -> None:
    """Fait relire la leçon (déjà générée) et enregistre la revue."""
    if lesson.blocks is None:
        raise ValueError("leçon pas encore générée")
    module = lesson.module
    course = module.course
    with meter.context(purpose="review", **meter.of(course, module.course_level)):
        review = await generate(
            provider,
            prompts.REVIEW_SYSTEM,
            prompts.review_prompt(
                course.title,
                module.level or course.level,
                module.title,
                lesson.kind,
                lesson.title,
                numbered_blocks(lesson.blocks),
            ),
            LessonReview,
        )
    count = len(lesson.blocks)
    for issue in review.issues:
        if issue.block is not None and not 1 <= issue.block <= count:
            issue.block = None  # numéro inventé : rattaché à la leçon entière
    lesson.review = review.model_dump(mode="json")
    lesson.reviewed_by = label_of(provider)
    lesson.review_error = None
    session.commit()


@dataclass(frozen=True)
class Scope:
    """Ensemble relu d'un coup : une section (module), un niveau ou le cours entier."""

    kind: Literal["section", "niveau", "cours"]
    id: int
    # Pour la consigne : « la section « Les bases » ».
    label: str
    course: Course
    level: CourseLevel | None
    # Tout le contenu de l'ensemble, dans l'ordre du cours.
    lessons: list[Lesson]

    @property
    def key(self) -> tuple[str, int]:
        return (self.kind, self.id)


def _written(lessons: list[Lesson]) -> bool:
    return bool(lessons) and all(le.blocks is not None for le in lessons)


def scope_of(kind: str, lesson: Lesson) -> Scope | None:
    """Ensemble de la leçon que la revue lit d'un coup (`kind` : section, niveau ou cours),
    s'il est entièrement écrit ; None sinon (la revue attend la fin de l'écriture). Un
    chapitre « pour aller plus loin », hors du cours, est relu comme un niveau."""
    module = lesson.module
    course = module.course
    level = service.lesson_level(lesson)
    if kind == "section":
        lessons = list(module.lessons)
        label = f"la section « {module.title} » (niveau « {level.title} »)"
        return (
            Scope("section", module.id, label, course, level, lessons)
            if _written(lessons)
            else None
        )
    if kind == "cours" and not service.is_further(level):
        levels = service.core_levels(course)
        lessons = [le for lv in levels for le in service.level_lessons(lv)]
        if any(lv.status != "ready" for lv in levels) or not _written(lessons):
            return None
        return Scope(
            "cours", course.id, f"le cours entier « {course.title} »", course, None, lessons
        )
    lessons = service.level_lessons(level)
    if level.status != "ready" or not _written(lessons):
        return None
    return Scope("niveau", level.id, f"le niveau « {level.title} »", course, level, lessons)


def pending(scope: Scope) -> list[Lesson]:
    """Leçons de l'ensemble pas encore relues depuis leur dernière écriture."""
    return [le for le in scope.lessons if le.review is None]


KIND_NAMES = {
    "lesson": "Leçon",
    "test": "Test de section",
    "exam": "Examen du niveau",
    "recap": "Résumé express",
}


def _head(number: int, lesson: Lesson) -> str:
    module = lesson.module
    level = module.course_level
    where = f"section « {module.title} »" + (f", niveau « {level.title} »" if level else "")
    return f"=== L{number} · {KIND_NAMES.get(lesson.kind, 'Leçon')} « {lesson.title} » ({where})"


def batches(scope: Scope, targets: list[Lesson]) -> list[list[Lesson]]:
    """Leçons à juger, réparties en appels (au plus MAX_TARGETS_PER_CALL leçons, et la moitié
    de MAX_SCOPE_CHARS de blocs, pour laisser de la place au contexte)."""
    out: list[list[Lesson]] = []
    size = 0
    for lesson in (le for le in scope.lessons if le in targets):
        length = len(numbered_blocks(lesson.blocks or []))
        if not out or len(out[-1]) >= MAX_TARGETS_PER_CALL or size + length > MAX_SCOPE_CHARS // 2:
            out.append([])
            size = 0
        out[-1].append(lesson)
        size += length
    return out


def scope_content(scope: Scope, batch: list[Lesson]) -> str:
    """Tout l'ensemble : les leçons à juger en entier, les autres en entier tant que la place
    le permet, sinon leur titre et leur résumé."""
    texts = {le.id: numbered_blocks(le.blocks or []) for le in scope.lessons}
    budget = MAX_SCOPE_CHARS - sum(len(texts[le.id]) for le in batch)
    parts = []
    for number, lesson in enumerate(scope.lessons, 1):
        head = _head(number, lesson)
        if lesson in batch:
            parts.append(f"{head} — À RELIRE\n{texts[lesson.id]}")
        elif lesson.blocks is not None and len(texts[lesson.id]) <= budget:
            budget -= len(texts[lesson.id])
            parts.append(f"{head} — contexte\n{texts[lesson.id]}")
        else:
            parts.append(f"{head} — contexte, résumé seulement : {lesson.summary}")
    return "\n\n".join(parts)


async def review_batch(
    session: Session, provider: Provider, scope: Scope, batch: list[Lesson]
) -> list[Lesson]:
    """Fait relire ces leçons avec tout l'ensemble sous les yeux et enregistre l'avis de
    chacune ; renvoie les leçons relues (une leçon oubliée par le relecteur le dit)."""
    with meter.context(purpose="review_scope", **meter.of(scope.course, scope.level)):
        result = await generate(
            provider,
            prompts.SCOPE_REVIEW_SYSTEM,
            prompts.scope_review_prompt(
                scope.course.title, scope.label, scope_content(scope, batch)
            ),
            ScopeReview,
        )
    by_number = {n: le for n, le in enumerate(scope.lessons, 1)}
    reviewed: list[Lesson] = []
    for item in result.lessons:
        lesson = by_number.get(item.lesson)
        if lesson is None or lesson not in batch or lesson in reviewed:
            continue  # numéro inventé, leçon de contexte ou avis en double : ignoré
        count = len(lesson.blocks or [])
        for issue in item.issues:
            if issue.block is not None and not 1 <= issue.block <= count:
                issue.block = None
        lesson.review = {
            **item.model_dump(mode="json", exclude={"lesson"}),
            "overview": result.overview,
            "scope": scope.kind,
        }
        lesson.reviewed_by = label_of(provider)
        lesson.review_error = None
        reviewed.append(lesson)
    for lesson in batch:
        if lesson not in reviewed:
            lesson.review_error = "Le relecteur n'a pas rendu d'avis sur cette leçon."
    session.commit()
    return reviewed


def as_feedback(review: dict[str, object]) -> str:
    """Revue enregistrée, résumée pour la consigne de réécriture."""
    parsed = LessonReview.model_validate(review)
    lines = []
    overview = review.get("overview")
    if isinstance(overview, str) and overview:
        lines.append(f"Avis sur l'ensemble relu : {overview}")
    lines.append(f"Avis : {parsed.summary}")
    lines += [
        f"- [{i.severity}]{f' bloc {i.block}' if i.block else ''} : {i.problem}"
        + (f" → {i.fix}" if i.fix else "")
        for i in parsed.issues
    ]
    lines += [f"- Suggestion : {s}" for s in parsed.suggestions]
    lines += [
        f"- Idée d'exercice ({e.block_type}) : {e.title}. {e.description}"
        for e in parsed.exercise_ideas
    ]
    return "\n".join(lines)


def feedback_for(lesson: Lesson) -> str | None:
    """Rapport de la dernière relecture et version relue, pour la réécriture par l'IA qui a
    écrit la leçon (None : pas de relecture)."""
    if lesson.review is None or lesson.blocks is None:
        return None
    return f"{as_feedback(lesson.review)}\n\nVersion relue :\n{numbered_blocks(lesson.blocks)}"
