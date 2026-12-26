"""Suggestion acceptée → mise à jour de la partie concernée de la leçon (PRF-08).

L'IA ne réécrit pas la leçon : elle renvoie les seuls blocs à changer (remplacer, ajouter,
supprimer). Les autres restent identiques, avec leurs images et leurs préparations. La leçon
reste lisible pendant ce temps ; l'état est gardé sur la suggestion (`apply_status`).
"""

import json
import logging
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, model_validator
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider, generate
from app.courses import prompts as course_prompts
from app.courses import service as courses
from app.courses.blocks import Block, ExamContent, LessonContent, RecapContent, TestContent
from app.images.resolve import resolve_images
from app.models import Lesson, LessonAdaptation, Suggestion
from app.papers import service as papers
from app.profile import prompts
from app.usage import meter
from app.workshop import service as workshops

logger = logging.getLogger("cursus.ai")

ACCEPTED = ("accepted", "partial")
CONTENT: dict[str, type[LessonContent] | type[TestContent]] = {
    "lesson": LessonContent,
    "test": TestContent,
    "exam": ExamContent,
    "recap": RecapContent,
}


class BlockChange(BaseModel):
    action: Literal["replace", "insert_after", "delete"]
    block: int = Field(
        description="Numéro du bloc visé dans la leçon fournie ; 0 avec insert_after : au début."
    )
    content: Block | None = Field(description="Nouveau bloc complet ; null pour delete.")

    @model_validator(mode="after")
    def _check(self) -> "BlockChange":
        if self.action != "delete" and self.content is None:
            raise ValueError(f"{self.action} : il faut le nouveau bloc (`content`)")
        return self


class LessonEdits(BaseModel):
    changes: list[BlockChange] = Field(description="Vide si la leçon n'a rien à changer.")
    summary: str = Field(
        min_length=1,
        max_length=600,
        description="Ce qui a changé et où (ou pourquoi rien ne change), en une phrase.",
    )


# Pour chaque bloc de la leçon modifiée : son ancien index, ou None s'il est nouveau.
Origins = list[int | None]


def edited(
    blocks: list[dict[str, Any]], changes: list[BlockChange]
) -> tuple[list[dict[str, Any]], Origins]:
    """Applique les changements (numéros : ceux de la leçon de départ). ValueError si un
    numéro n'existe pas ou si un bloc est changé deux fois."""
    replaced: dict[int, dict[str, Any] | None] = {}
    added: dict[int, list[dict[str, Any]]] = {}
    for change in changes:
        first = 0 if change.action == "insert_after" else 1
        if not first <= change.block <= len(blocks):
            raise ValueError(f"le bloc {change.block} n'existe pas (1 à {len(blocks)})")
        content = change.content.model_dump(mode="json") if change.content is not None else None
        if change.action == "insert_after":
            assert content is not None
            added.setdefault(change.block, []).append(content)
        elif change.block in replaced:
            raise ValueError(f"le bloc {change.block} est changé deux fois")
        else:
            replaced[change.block] = None if change.action == "delete" else content
    out: list[dict[str, Any]] = list(added.get(0, []))
    origins: Origins = [None] * len(out)
    for number, block in enumerate(blocks, 1):
        if number not in replaced:
            out.append(block)
            origins.append(number - 1)
        elif (new := replaced[number]) is not None:
            out.append(new)
            origins.append(None)
        for extra in added.get(number, []):
            out.append(extra)
            origins.append(None)
    return out, origins


def _is_valid(kind: str, blocks: list[dict[str, Any]]) -> bool:
    try:
        CONTENT[kind].model_validate({"blocks": blocks})
    except ValidationError:
        return False
    return True


def edits_model(kind: str, blocks: list[dict[str, Any]]) -> type[LessonEdits]:
    """Réponse attendue pour CETTE leçon : la leçon modifiée doit rester valide (l'erreur est
    renvoyée à l'IA). Une leçon écrite avant une règle plus récente n'est pas bloquée."""
    strict = _is_valid(kind, blocks)

    class Edits(LessonEdits):
        @model_validator(mode="after")
        def _check_lesson(self) -> "Edits":
            result, _ = edited(blocks, self.changes)
            if strict and self.changes:
                CONTENT[kind].model_validate({"blocks": result})
            return self

    return Edits


def target(session: Session, suggestion: Suggestion) -> Lesson | None:
    """Leçon que cette suggestion peut modifier : déjà écrite, d'un cours de son auteur, hors
    du catalogue public (contenu vérifié avant publication). None sinon."""
    lesson = session.get(Lesson, suggestion.lesson_id) if suggestion.lesson_id else None
    if lesson is None or lesson.blocks is None:
        return None
    course = lesson.module.course
    if course.user_id != suggestion.user_id or course.visibility == "public":
        return None
    return lesson


def can_apply(session: Session, suggestion: Suggestion) -> bool:
    return suggestion.status in ACCEPTED and target(session, suggestion) is not None


def _image_url(block: dict[str, Any]) -> str | None:
    url = (block.get("image") or {}).get("url")
    return url if isinstance(url, str) else None


async def _with_images(
    provider: Provider, before: list[dict[str, Any]], after: list[dict[str, Any]], origins: Origins
) -> list[dict[str, Any]]:
    """Cherche les vraies images des nouveaux blocs ; une image déjà dans la leçon est gardée."""
    known = {url for b in before if (url := _image_url(b))}
    out = list(after)
    for i, block in enumerate(after):
        if origins[i] is not None or not block.get("image") or _image_url(block) in known:
            continue
        # Avec le bloc d'avant : il donne le contexte de la recherche.
        previous = [b for b in after[:i] if b.get("type") == "text"][-1:]
        found = await resolve_images(provider, [*previous, block])
        if len(found) == len(previous):
            raise AIError("Aucune image libre trouvée pour cette modification.")
        out[i] = found[-1]
    return out


async def _edit(
    session: Session,
    provider: Provider,
    lesson: Lesson,
    blocks: list[dict[str, Any]],
    suggestion: Suggestion,
) -> tuple[list[dict[str, Any]], Origins, str]:
    course = lesson.module.course
    writing = lesson.kind in ("test", "exam")
    system = course_prompts.TEST_SYSTEM if writing else course_prompts.LESSON_SYSTEM
    with meter.context(purpose="suggestion", **meter.of(course, courses.lesson_level(lesson))):
        result = await generate(
            provider,
            f"{system}\n\n{prompts.EDIT_RULES}",
            prompts.edit_prompt(
                course.title,
                lesson.title,
                "\n".join(
                    f"[{i}] {json.dumps(b, ensure_ascii=False)}" for i, b in enumerate(blocks, 1)
                ),
                suggestion.text,
                suggestion.status == "partial",
                suggestion.reason or "",
            ),
            edits_model(lesson.kind, blocks),
        )
        after, origins = edited(blocks, result.changes)
        after = await _with_images(provider, blocks, after, origins)
    return after, origins, result.summary.strip()


def _renumber_review(lesson: Lesson, origins: Origins) -> None:
    """La relecture reste affichée : ses numéros de blocs suivent la leçon modifiée."""
    if lesson.review is None:
        return
    moved = {old + 1: new + 1 for new, old in enumerate(origins) if old is not None}
    issues = [
        {**issue, "block": moved.get(issue["block"]) if issue.get("block") else None}
        for issue in lesson.review.get("issues") or []
    ]
    lesson.review = {**lesson.review, "issues": issues}


async def apply(session: Session, provider: Provider, suggestion: Suggestion) -> None:
    """Met à jour la leçon d'après la suggestion acceptée, et la version adaptée de son auteur
    s'il en a une (c'est elle qu'il a sous les yeux). À appeler sous le verrou de la leçon."""
    lesson = target(session, suggestion)
    if lesson is None:
        raise AIError("Cette leçon ne peut plus être modifiée.")
    lesson_id, before = lesson.id, list(lesson.blocks or [])
    after, origins, summary = await _edit(session, provider, lesson, before, suggestion)

    adapted = session.get(LessonAdaptation, (suggestion.user_id, lesson_id))
    adapted_before = adapted.blocks if adapted is not None and adapted.error is None else None
    adapted_after, adapted_summary, missed = None, "", False
    if adapted_before is not None:
        try:
            adapted_after, _, adapted_summary = await _edit(
                session, provider, lesson, list(adapted_before), suggestion
            )
        except AIError as exc:
            # La leçon est prête : on la garde, et on dit que l'autre version n'a pas suivi.
            logger.warning("Version adaptée de la leçon %s non mise à jour : %s", lesson_id, exc)
            missed = True

    # L'IA a pris du temps : une autre tâche (atelier) a pu changer la leçon entre-temps.
    session.refresh(lesson)
    if lesson.blocks != before:
        raise AIError("La leçon a changé pendant la mise à jour : relance-la.")
    changed = after != before
    if changed:
        lesson.blocks = after
        _renumber_review(lesson, origins)
        course = lesson.module.course
        if lesson.kind == "lesson" and course.papers:
            papers.record_citations(session, lesson, course)
        workshops.follow_edit(session, provider, lesson, origins)
    if adapted is not None and adapted_after is not None and adapted_after != adapted_before:
        session.refresh(adapted)
        if adapted.blocks == adapted_before:
            adapted.blocks = adapted_after
            if not changed:
                changed, summary = True, adapted_summary
        else:
            missed = True  # réadaptée entre-temps
    if missed:
        summary += " Ta version adaptée n'a pas pu être mise à jour : réadapte la leçon."
    suggestion.apply_status = "applied" if changed else "unchanged"
    suggestion.apply_note = summary
    session.commit()
