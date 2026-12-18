"""Relecture d'une leçon par l'IA de revue : problèmes, suggestions, idées d'exercices.

La revue est un avis : elle ne modifie pas la leçon. L'auteur peut la lire et demander une
réécriture qui en tient compte (voir service.generate_lesson, `feedback`).
"""

import json
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.base import Provider, generate
from app.ai.roles import label_of
from app.courses import prompts
from app.models import Lesson
from app.usage import meter

# Taille maximale des blocs envoyés au relecteur (une leçon fait d'habitude 5 à 15 ko).
MAX_LESSON_CHARS = 40_000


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


def as_feedback(review: dict[str, object]) -> str:
    """Revue enregistrée, résumée pour la consigne de réécriture."""
    parsed = LessonReview.model_validate(review)
    lines = [f"Avis : {parsed.summary}"]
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
