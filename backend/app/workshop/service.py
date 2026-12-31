"""Atelier : propositions de préparation approfondie, estimation, lancement, résultat."""

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider, sees_images
from app.ai.roles import LabeledProvider, label_of
from app.courses.blocks import OpenAnswerBlock
from app.images.commons import Commons, CommonsError
from app.models import Lesson, UserSettings, Workshop
from app.usage import meter
from app.usage.service import AIChoice, estimate_calls
from app.workshop.agent import MAX_STEPS, WorkshopError, prepare
from app.workshop.sandbox import SandboxError

logger = logging.getLogger("cursus.ai")

# Jetons par étape : deux images (≈ 1 600 chacune) et le journal, puis une courte réponse.
TOKENS_PER_STEP = (5_500.0, 700.0)
# Durée d'une étape : appel à l'IA avec images, puis outil.
SECONDS_PER_STEP = (15, 40)
INTERRUPTED = "Préparation interrompue (redémarrage du serveur) : relance-la."


class Running:
    """Ateliers en cours dans ce processus (un worker, comme les générations)."""

    def __init__(self) -> None:
        self.ids: set[int] = set()

    def clear(self) -> None:
        self.ids.clear()


running = Running()


def _choice(provider: Provider) -> AIChoice:
    usage = provider.usage if isinstance(provider, LabeledProvider) else None
    if usage is None:
        return AIChoice(label_of(provider), provider.name, provider.name)
    return AIChoice(label_of(provider), usage.kind, usage.model)


def estimate(session: Session, user_id: int, provider: Provider) -> dict[str, Any]:
    """Pire cas : toutes les étapes. Montré avant l'accord."""
    found = estimate_calls(session, user_id, _choice(provider), MAX_STEPS, TOKENS_PER_STEP)
    line = found.lines[0]
    return {
        "ai": line.label,
        "steps": MAX_STEPS,
        "input_tokens": found.input_tokens,
        "output_tokens": found.output_tokens,
        "cost_usd": None if line.cost_usd is None else round(line.cost_usd, 4),
        "included": line.included,
        "minutes_min": max(1, MAX_STEPS * SECONDS_PER_STEP[0] // 60),
        "minutes_max": max(2, -(-MAX_STEPS * SECONDS_PER_STEP[1] // 60)),
    }


def settings_auto(session: Session, user_id: int | None) -> bool:
    if user_id is None:
        return False
    found = session.get(UserSettings, user_id)
    return bool(found and found.workshop_auto)


def candidates(blocks: list[dict[str, Any]]) -> list[tuple[int, str]]:
    """Questions ouvertes sur une vraie image que l'IA juge à préparer en profondeur."""
    out: list[tuple[int, str]] = []
    for index, block in enumerate(blocks):
        if block.get("type") != "open_answer":
            continue
        image = block.get("image") or {}
        reason = (block.get("deep_work") or "").strip()
        if image.get("url") and reason:
            out.append((index, reason[:500]))
    return out


def propose(session: Session, provider: Provider, lesson: Lesson) -> list[Workshop]:
    """Après l'écriture d'une leçon : une proposition par question qui le mérite. Les
    anciennes propositions portaient sur l'ancien contenu."""
    session.execute(delete(Workshop).where(Workshop.lesson_id == lesson.id))
    return _add_proposals(session, provider, lesson, candidates(lesson.blocks or []))


def _add_proposals(
    session: Session, provider: Provider, lesson: Lesson, found: list[tuple[int, str]]
) -> list[Workshop]:
    user_id = lesson.module.course.user_id
    if not found or user_id is None or not sees_images(provider):
        return []
    cost = estimate(session, user_id, provider)
    made = [
        Workshop(
            lesson_id=lesson.id,
            user_id=user_id,
            block_index=index,
            reason=reason,
            estimate=cost,
            steps=[],
        )
        for index, reason in found
    ]
    session.add_all(made)
    return made


def follow_edit(
    session: Session, provider: Provider, lesson: Lesson, origins: list[int | None]
) -> None:
    """Après une modification de quelques blocs : les préparations suivent leur question, celles
    d'une question changée ou supprimée sont retirées, une nouvelle question est proposée.
    `origins` : ancien index de chaque bloc, None s'il est nouveau."""
    moved = {old: new for new, old in enumerate(origins) if old is not None}
    kept = []
    for workshop in of_lesson(session, lesson.id):
        if workshop.block_index in moved:
            kept.append((workshop, moved[workshop.block_index]))
        else:
            session.delete(workshop)
    # En deux temps : (leçon, index) est unique, un décalage passerait par un doublon.
    for workshop, index in kept:
        workshop.block_index = -1 - index
    session.flush()
    for workshop, index in kept:
        workshop.block_index = index
    new = [c for c in candidates(lesson.blocks or []) if origins[c[0]] is None]
    _add_proposals(session, provider, lesson, new)


def of_lesson(session: Session, lesson_id: int) -> list[Workshop]:
    return list(
        session.scalars(
            select(Workshop).where(Workshop.lesson_id == lesson_id).order_by(Workshop.block_index)
        )
    )


def shown_status(workshop: Workshop) -> tuple[str, str | None]:
    """État affiché : un atelier « running » qui ne tourne plus a été interrompu."""
    if workshop.status == "running" and workshop.id not in running.ids:
        return "failed", INTERRUPTED
    return workshop.status, workshop.error


async def run(session: Session, provider: Provider, workshop: Workshop) -> None:
    """Prépare l'exercice ; met la leçon à jour si la question n'a pas changé entre-temps."""
    workshop_id, lesson_id, index = workshop.id, workshop.lesson_id, workshop.block_index
    running.ids.add(workshop_id)
    workshop.status, workshop.error, workshop.steps = "running", None, []
    session.commit()
    status, error, steps = "failed", None, []
    try:
        lesson = session.get(Lesson, lesson_id)
        if lesson is None or lesson.blocks is None:
            raise WorkshopError("La leçon n'existe plus.")
        if not sees_images(provider):
            raise WorkshopError("Ton IA principale ne lit pas les images.")
        stored = lesson.blocks[index]
        block = OpenAnswerBlock.model_validate(stored)
        if block.image is None or not block.image.url:
            raise WorkshopError("La question n'a plus d'image.")
        original = await Commons.download(block.image.url)
        course = lesson.module.course
        with meter.context(purpose="workshop", course_id=course.id):
            outcome = await prepare(provider, block, original)
        # La préparation a duré : relire la leçon en base (une autre tâche a pu la réécrire).
        session.expire_all()
        lesson = session.get(Lesson, lesson_id)
        current = (lesson.blocks or [])[index:][:1] if lesson else []
        if lesson is None or current != [stored]:
            raise WorkshopError("La leçon a été réécrite pendant la préparation.")
        blocks = list(lesson.blocks or [])
        blocks[index] = outcome.block.model_dump(mode="json")
        lesson.blocks = blocks
        status, steps = "done", [*outcome.steps, {"action": "finish", "doubts": outcome.doubts}]
    except asyncio.CancelledError:
        # Génération arrêtée par l'auteur : la préparation redevient une proposition.
        session.rollback()
        workshop.status = "proposed"
        session.commit()
        raise
    except (AIError, CommonsError, SandboxError, WorkshopError, ValueError, IndexError) as exc:
        logger.warning("Atelier %s : %s", workshop_id, exc)
        error = str(exc)
    except Exception:
        logger.exception("Atelier %s", workshop_id)
        session.rollback()  # l'erreur a pu venir de la base : session à remettre en état
        error = "Erreur interne (voir les journaux)."
    finally:
        running.ids.discard(workshop_id)
    # Une réécriture de la leçon supprime ses anciennes propositions : rien à noter alors.
    if session.scalar(select(Workshop.id).where(Workshop.id == workshop_id)) is None:
        session.rollback()
        return
    workshop.status, workshop.error = status, error
    if status == "done":
        workshop.steps = steps
    workshop.finished_at = datetime.now(UTC)
    session.commit()
