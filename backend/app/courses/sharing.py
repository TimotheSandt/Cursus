"""Partage (lien, comptes), publication dans le catalogue public, cours similaires."""

import re
import secrets
import unicodedata
from datetime import UTC, datetime

from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.ai.base import Provider, generate
from app.courses import coauthors, copies, prompts
from app.courses.schemas import LEVEL_ORDER
from app.courses.service import (
    COURSE_LOAD,
    Progress,
    add_reader,
    author_steps_left,
    core_levels,
    is_chapters,
    level_lessons,
    ordered_lessons,
    outline_text,
    progress_of,
)
from app.models import Course, CourseAuthor, CourseLevel, CourseReader, User
from app.usage import meter


class PublishRefused(Exception):
    """Publication refusée ; le message dit pourquoi (montré à l'auteur)."""


# --- Lien et comptes --------------------------------------------------------------------------


def enable_link(session: Session, course: Course) -> str:
    """Crée (ou remplace) le lien de partage. L'ancien lien cesse de marcher."""
    course.share_token = secrets.token_urlsafe(24)
    session.commit()
    return course.share_token


def disable_link(session: Session, course: Course) -> None:
    """Coupe le lien ; ceux qui l'avaient suivi perdent l'accès."""
    course.share_token = None
    session.execute(
        delete(CourseReader).where(CourseReader.course_id == course.id, CourseReader.via == "link")
    )
    session.commit()
    copies.drop_link_offers(session, course)


def add_account(session: Session, course: Course, email: str) -> User:
    user = session.scalars(select(User).where(User.email == email.strip().lower())).first()
    if user is None:
        raise LookupError("Aucun compte avec cet e-mail : la personne doit d'abord s'inscrire.")
    if user.id == course.user_id:
        raise ValueError("C'est ton propre compte.")
    if is_chapters(course):
        copies.offer(session, course, user.id, "account")  # il aura sa copie s'il accepte
        return user
    add_reader(session, course, user.id, "account")  # explicite : survit à la coupure du lien
    return user


def remove_reader(session: Session, course: Course, user_id: int) -> None:
    """Retire l'accès du compte ; pour un cours partagé par copie, plus d'offre ni de repartage
    (sa copie reste à lui). Un co-auteur cesse aussi de l'être : son IA n'écrit plus."""
    author = session.get(CourseAuthor, (course.id, user_id))
    if author is not None and author.accepted_at is not None:
        coauthors.remove(session, course, user_id)
    copies.withdraw(session, course, user_id)
    session.execute(
        delete(CourseReader).where(
            CourseReader.course_id == course.id, CourseReader.user_id == user_id
        )
    )
    session.commit()


def readers(session: Session, course: Course) -> list[tuple[User, str]]:
    stmt = (
        select(User, CourseReader.via)
        .join(CourseReader, CourseReader.user_id == User.id)
        .where(CourseReader.course_id == course.id, CourseReader.via != "author")
        .order_by(CourseReader.created_at)
    )
    return [(user, via) for user, via in session.execute(stmt)]


def course_by_token(session: Session, token: str) -> Course | None:
    if not token:
        return None
    stmt = select(Course).where(Course.share_token == token).options(*COURSE_LOAD)
    return session.scalars(stmt).first()


def follow(session: Session, course: Course, user_id: int, via: str) -> None:
    """Ajoute le cours à « Mes cours » du compte (sans rien changer pour l'auteur)."""
    add_reader(session, course, user_id, via)


# --- Publication ------------------------------------------------------------------------------

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_PHONE = re.compile(r"(?:\+|\b0)\d(?:[\s.-]?\d{2}){4}\b")


class PublishCheck(BaseModel):
    """Avis de l'IA sur la publication d'un cours."""

    allowed: bool
    reason: str


def _texts(value: object) -> str:
    """Tous les textes d'une leçon (ce que les lecteurs verront), à plat."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return "\n".join(_texts(v) for v in value.values())
    if isinstance(value, list):
        return "\n".join(_texts(v) for v in value)
    return ""


async def publish(session: Session, provider: Provider, course: Course) -> None:
    """Publie le cours s'il est complet et porte sur un sujet général (sinon PublishRefused)."""
    if is_chapters(course):
        raise PublishRefused(
            "Un cours ne se publie pas dans le catalogue : partage-le par lien ou avec un "
            "compte, la personne en aura sa propre copie."
        )

    def complete(lv: CourseLevel) -> bool:
        return lv.status == "ready" and all(le.blocks is not None for le in level_lessons(lv))

    core = core_levels(course)
    if course.status != "ready" or not core or not all(complete(lv) for lv in core):
        raise PublishRefused(
            "Seul un cours généré en entier peut être public : génère d'abord tout le cours."
        )
    if course.documents:
        raise PublishRefused(
            "Ce cours est tiré de tes documents, qui peuvent être personnels ou protégés : "
            "partage-le par lien ou avec des comptes plutôt."
        )
    outline = outline_text(course)
    texts = [outline] + [_texts(le.blocks) for le in ordered_lessons(course)]
    if any(_EMAIL.search(t) or _PHONE.search(t) for t in texts):
        raise PublishRefused("Le cours contient une adresse e-mail ou un numéro de téléphone.")
    author = course.user_id
    left = author_steps_left(course, progress_of(session, author, course) if author else Progress())
    if left:
        raise PublishRefused(
            "Termine d'abord ton cours en entier (toutes les leçons, tous les tests et examens, "
            f"chaque branche) avant de le publier : il te reste {left} étape"
            f"{'s' if left > 1 else ''}."
        )
    with meter.context(purpose="publication", **meter.of(course)):
        verdict = await generate(
            provider, prompts.PUBLISH_SYSTEM, prompts.publish_prompt(outline), PublishCheck
        )
    if not verdict.allowed:
        raise PublishRefused(verdict.reason or "Sujet trop personnel pour être public.")
    # L'administrateur a pu intervenir pendant la vérification.
    session.refresh(course, ["removed_reason"])
    blocked = session.scalar(select(User.sharing_blocked).where(User.id == course.user_id))
    if blocked or course.removed_reason is not None:
        raise PublishRefused("L'administrateur a bloqué le partage de ce cours.")
    course.visibility = "public"
    course.published_at = datetime.now(UTC)
    session.commit()


def unpublish(session: Session, course: Course) -> None:
    """Retire le cours du catalogue ; ceux qui l'y avaient trouvé perdent l'accès."""
    course.visibility = "private"
    course.published_at = None
    session.execute(
        delete(CourseReader).where(
            CourseReader.course_id == course.id, CourseReader.via == "public"
        )
    )
    session.commit()


# --- Catalogue et cours similaires ------------------------------------------------------------

_STOPWORDS = set(
    "les des une un le la du de d l et en au aux pour sur avec dans par a the of and to in "
    "cours introduction bases base initiation notions apprendre comprendre".split()
)


def _words(text: str) -> set[str]:
    plain = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return {w for w in re.findall(r"[a-z0-9]+", plain) if len(w) > 1 and w not in _STOPWORDS}


def similarity(a: str, b: str) -> float:
    """Recouvrement des mots significatifs (0 à 1) ; 1 si l'un contient tous les mots de l'autre."""
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return 0.0
    if wa <= wb or wb <= wa:
        return 1.0
    return len(wa & wb) / len(wa | wb)


SIMILAR_THRESHOLD = 0.5


def catalog(session: Session, query: str = "", level: str | None = None) -> list[Course]:
    stmt = (
        select(Course)
        .where(Course.visibility == "public")
        .options(*COURSE_LOAD)
        .order_by(Course.published_at.desc())
    )
    if level:
        # Le cours couvre une plage de niveaux : il est listé pour chaque niveau de la plage.
        rank = LEVEL_ORDER.index(level)
        stmt = stmt.where(
            Course.level.in_(LEVEL_ORDER[: rank + 1]),
            func.coalesce(Course.level_end, Course.level).in_(LEVEL_ORDER[rank:]),
        )
    courses = list(session.scalars(stmt))
    if not query.strip():
        return courses
    words = _words(query)
    return [
        c
        for c in courses
        if similarity(query, f"{c.topic} {c.title}") > 0 or words & _words(c.description)
    ]


def similar(session: Session, topic: str, limit: int = 3) -> list[tuple[Course, float]]:
    """Cours publics sur le même sujet, les plus proches d'abord."""
    scored = [
        (c, max(similarity(topic, c.topic), similarity(topic, c.title))) for c in catalog(session)
    ]
    found = [(c, s) for c, s in scored if s >= SIMILAR_THRESHOLD]
    return sorted(found, key=lambda cs: -cs[1])[:limit]


def readers_count(session: Session, course: Course) -> int:
    stmt = select(func.count()).where(CourseReader.course_id == course.id)
    return int(session.scalar(stmt) or 0)
