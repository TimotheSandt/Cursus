"""Suggestions, confiance par domaine, mémoire, bilan de progression, leçons adaptées.

Confiance : chaque suggestion de contenu relue rapporte 1 point (acceptée), 0,5 (en partie)
ou 0 (refusée). La confiance d'un compte dans un domaine vaut (points + 1) / (relues + 2) :
0,5 pour un inconnu, proche de 1 après beaucoup de suggestions justes. Les suggestions sur
la pédagogie n'entrent pas dans ce calcul (la confiance y compte peu).
"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.base import Provider, generate
from app.chat.service import blocks_text
from app.courses import service as courses
from app.courses.blocks import LessonContent
from app.models import (
    Course,
    Lesson,
    LessonAdaptation,
    LessonProgress,
    MemoryNote,
    Suggestion,
)
from app.profile import prompts
from app.profile.memory import notes, words
from app.usage import meter

POINTS = {"accepted": 1.0, "partial": 0.5, "rejected": 0.0}
# Une correction de contenu n'entre dans la mémoire globale que venant d'un compte fiable
# dans ce domaine : assez de suggestions relues, et une confiance suffisante.
GLOBAL_MIN_REVIEWED = 3
GLOBAL_MIN_TRUST = 0.7
PERSONAL_KINDS = ("preference", "skill", "difficulty")


# --- Confiance ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Trust:
    domain: str | None
    score: float
    reviewed: int
    accepted: int


def _trust(rows: list[Suggestion], domain: str | None) -> Trust:
    points = sum(POINTS[s.status] for s in rows)
    accepted = sum(1 for s in rows if s.status == "accepted")
    return Trust(domain, (points + 1) / (len(rows) + 2), len(rows), accepted)


def _reviewed_content(session: Session, user_id: int) -> list[Suggestion]:
    stmt = select(Suggestion).where(
        Suggestion.user_id == user_id,
        Suggestion.kind == "content",
        Suggestion.status.in_(tuple(POINTS)),
    )
    return list(session.scalars(stmt))


def trust(session: Session, user_id: int, domain: str | None = None) -> Trust:
    """Confiance dans un domaine (toutes ses suggestions de contenu si `domain` est None)."""
    rows = _reviewed_content(session, user_id)
    if domain is not None:
        rows = [s for s in rows if (s.domain or "").lower() == domain.lower()]
    return _trust(rows, domain)


def trust_by_domain(session: Session, user_id: int) -> list[Trust]:
    rows = _reviewed_content(session, user_id)
    by_domain: dict[str, list[Suggestion]] = {}
    for s in rows:
        by_domain.setdefault((s.domain or "?").lower(), []).append(s)
    found = [_trust(items, items[0].domain) for items in by_domain.values()]
    return sorted(found, key=lambda t: (-t.reviewed, t.domain or ""))


def known_domains(session: Session, user_id: int) -> list[str]:
    """Domaines déjà employés (par ce compte ou dans la mémoire globale), pour les réutiliser."""
    stmt = select(Suggestion.domain).where(
        Suggestion.user_id == user_id, Suggestion.domain.is_not(None)
    )
    names = {d for d in session.scalars(stmt) if d}
    names |= {n.domain for n in notes(session, None) if n.domain}
    return sorted(names)[:60]


# --- Mémoire -----------------------------------------------------------------------------------


def add_note(
    session: Session,
    user_id: int | None,
    kind: str,
    text: str,
    source: str,
    domain: str | None = None,
    suggestion_id: int | None = None,
) -> MemoryNote:
    note = MemoryNote(
        user_id=user_id,
        kind=kind,
        text=text.strip(),
        domain=(domain or "").strip() or None,
        source=source,
        suggestion_id=suggestion_id,
    )
    session.add(note)
    session.commit()
    return note


def remember_unique(
    session: Session, user_id: int, kind: str, text: str, domain: str | None, source: str
) -> MemoryNote | None:
    """Ajoute une note personnelle sauf si une note du même type dit déjà la même chose."""
    new = words(text)
    for note in notes(session, user_id, (kind,)):
        old = words(note.text)
        if new and old and len(new & old) / len(new | old) >= 0.8:
            return None
    return add_note(session, user_id, kind, text, source, domain)


# --- Suggestions -------------------------------------------------------------------------------


class SuggestionReview(BaseModel):
    verdict: Literal["accepted", "partial", "rejected"]
    domain: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=1000)
    note: str = Field(max_length=600)
    general: bool


def new_suggestion(
    session: Session,
    user_id: int,
    kind: str,
    text: str,
    lesson: Lesson | None,
    course: Course | None,
) -> Suggestion:
    suggestion = Suggestion(
        user_id=user_id,
        kind=kind,
        text=text.strip(),
        lesson_id=lesson.id if lesson else None,
        course_id=course.id if course else None,
        status="pending",
    )
    session.add(suggestion)
    session.commit()
    return suggestion


def _context(session: Session, suggestion: Suggestion) -> str:
    lesson = session.get(Lesson, suggestion.lesson_id) if suggestion.lesson_id else None
    course = session.get(Course, suggestion.course_id) if suggestion.course_id else None
    if lesson is not None:
        course = lesson.module.course
        return (
            f"Cours : {course.title} (sujet : {course.topic})\n"
            f"Leçon concernée : {lesson.title}\n{blocks_text(lesson.blocks)}"
        )
    if course is not None:
        return f"Cours concerné : {course.title} (sujet : {course.topic})\n{course.description}"
    return "Suggestion générale, sans cours précis."


async def review(
    session: Session, provider: Provider, suggestion: Suggestion, will_apply: bool = False
) -> Suggestion:
    """Fait relire la suggestion par l'IA, enregistre le verdict et met à jour la mémoire.
    `will_apply` : acceptée, elle sera aussitôt appliquée à la leçon (l'état passe à « en
    cours » avec le verdict, pour que l'interface continue de suivre)."""
    user_id = suggestion.user_id
    overall = trust(session, user_id)
    course = session.get(Course, suggestion.course_id) if suggestion.course_id else None
    # Domaine probable avant la relecture : celui d'une suggestion précédente sur ce cours.
    guess = None
    if course is not None:
        stmt = select(Suggestion.domain).where(
            Suggestion.user_id == user_id,
            Suggestion.course_id == course.id,
            Suggestion.domain.is_not(None),
        )
        guess = session.scalars(stmt).first()
    before = trust(session, user_id, guess) if guess else None
    with meter.context(purpose="suggestion", **(meter.of(course) if course else {})):
        result = await generate(
            provider,
            prompts.REVIEW_SYSTEM,
            prompts.review_prompt(
                suggestion.kind,
                suggestion.text,
                _context(session, suggestion),
                known_domains(session, user_id),
                before.score if before and before.reviewed else None,
                overall.score,
                overall.reviewed,
            ),
            SuggestionReview,
        )
    domain_trust = trust(session, user_id, result.domain)  # avant ce verdict
    suggestion.status = result.verdict
    suggestion.domain = result.domain.strip()
    suggestion.reason = result.reason.strip()
    suggestion.reviewed_at = datetime.now(UTC)
    if will_apply and result.verdict != "rejected":
        suggestion.apply_status, suggestion.apply_note = "running", None
    session.commit()

    note = result.note.strip()
    if result.verdict == "rejected" or not note:
        return suggestion
    if suggestion.kind == "pedagogy":
        # Goût personnel : retenu pour ce compte. Bonne pratique générale : pour tous.
        add_note(session, user_id, "preference", note, "suggestion", None, suggestion.id)
        if result.general:
            add_note(session, None, "pedagogy", note, "suggestion", None, suggestion.id)
    else:
        add_note(session, user_id, "content", note, "suggestion", result.domain, suggestion.id)
        trusted = (
            domain_trust.reviewed >= GLOBAL_MIN_REVIEWED and domain_trust.score >= GLOBAL_MIN_TRUST
        )
        if result.general and result.verdict == "accepted" and trusted:
            add_note(session, None, "content", note, "suggestion", result.domain, suggestion.id)
    return suggestion


def suggestions_of(
    session: Session, user_id: int, lesson_id: int | None = None, limit: int = 50
) -> list[Suggestion]:
    stmt = select(Suggestion).where(Suggestion.user_id == user_id)
    if lesson_id is not None:
        stmt = stmt.where(Suggestion.lesson_id == lesson_id)
    stmt = stmt.order_by(Suggestion.created_at.desc(), Suggestion.id.desc()).limit(limit)
    return list(session.scalars(stmt))


# --- Bilan de progression ----------------------------------------------------------------------


@dataclass(frozen=True)
class TestResult:
    title: str
    percent: int
    passed: bool


@dataclass(frozen=True)
class CourseStats:
    course_id: int
    title: str
    topic: str
    level: str
    level_end: str
    role: str
    lessons_done: int
    lessons_total: int
    tests: list[TestResult]


def course_stats(session: Session, user_id: int) -> list[CourseStats]:
    """Progression du compte sur chacun de ses cours (les siens et ceux qu'il suit)."""
    found: list[CourseStats] = []
    # Toute la progression du compte en une requête (pas une par cours).
    stmt = select(LessonProgress).where(LessonProgress.user_id == user_id)
    progress = {p.lesson_id: p for p in session.scalars(stmt)}
    for course in courses.list_courses(session, user_id):
        lessons = courses.ordered_lessons(course)
        tests = [
            TestResult(
                le.title,
                round(100 * progress[le.id].score_correct / progress[le.id].score_total),
                bool(courses.passed(le, progress)),
            )
            for le in lessons
            if le.kind != "lesson" and le.id in progress and progress[le.id].score_total
        ]
        found.append(
            CourseStats(
                course.id,
                course.title,
                course.topic,
                course.level,
                courses.level_end(course),
                courses.role(session, course, user_id),
                sum(1 for le in lessons if le.kind == "lesson" and le.id in progress),
                sum(1 for le in lessons if le.kind == "lesson"),
                tests,
            )
        )
    return found


def stats_text(stats: list[CourseStats]) -> str:
    if not stats:
        return "(aucun cours pour l'instant)"
    lines = []
    for s in stats:
        tests = "; ".join(
            f"{t.title} : {t.percent} % ({'réussi' if t.passed else 'raté'})" for t in s.tests
        )
        lines.append(
            f"- {s.title} (sujet : {s.topic}, niveaux {s.level} → {s.level_end}) : "
            f"{s.lessons_done}/{s.lessons_total} leçons faites"
            + (f" ; tests : {tests}" if tests else "")
        )
    return "\n".join(lines)


def profile_text(session: Session, user_id: int, with_stats: bool = True) -> str:
    """Tout ce que l'IA sait d'un compte : préférences, compétences, difficultés, progression,
    confiance par domaine. Sert à l'assistant et à l'adaptation des leçons."""
    own = notes(session, user_id)
    parts = []
    for kind, title in (
        ("preference", "Comment l'élève aime apprendre"),
        ("skill", "Ce qu'il sait déjà"),
        ("difficulty", "Ce qui lui résiste"),
    ):
        items = [f"[{n.domain}] {n.text}" if n.domain else n.text for n in own if n.kind == kind][
            :20
        ]
        if items:
            parts.append(f"{title} :\n" + "\n".join(f"- {t}" for t in items))
    if with_stats:
        parts.append(f"Progression dans ses cours :\n{stats_text(course_stats(session, user_id))}")
    trusts = trust_by_domain(session, user_id)
    if trusts:
        parts.append(
            "Fiabilité de ses remarques sur le contenu :\n"
            + "\n".join(
                f"- {t.domain} : {t.score:.2f} ({t.accepted} acceptée(s) sur {t.reviewed})"
                for t in trusts
            )
        )
    return "\n\n".join(parts)


# --- Leçons adaptées ---------------------------------------------------------------------------


def adaptation_of(session: Session, user_id: int, lesson_id: int) -> LessonAdaptation | None:
    return session.get(LessonAdaptation, (user_id, lesson_id))


def start_adaptation(
    session: Session, user_id: int, lesson: Lesson, request: str
) -> LessonAdaptation:
    found = adaptation_of(session, user_id, lesson.id)
    if found is None:
        found = LessonAdaptation(user_id=user_id, lesson_id=lesson.id)
        session.add(found)
    found.request = request.strip()
    found.error = None
    session.commit()
    return found


async def adapt(
    session: Session, provider: Provider, adaptation: LessonAdaptation
) -> LessonAdaptation:
    lesson = session.get(Lesson, adaptation.lesson_id)
    if lesson is None or lesson.blocks is None:
        raise LookupError("Leçon introuvable ou pas encore écrite")
    course = lesson.module.course
    with meter.context(purpose="adaptation", **meter.of(course, lesson.module.course_level)):
        content = await generate(
            provider,
            prompts.ADAPT_SYSTEM,
            prompts.adapt_prompt(
                course.title,
                lesson.title,
                json.dumps(lesson.blocks, ensure_ascii=False),
                profile_text(session, adaptation.user_id),
                adaptation.request,
            ),
            LessonContent,
        )
    adaptation.blocks = [b.model_dump(mode="json") for b in content.blocks]
    adaptation.generated_at = datetime.now(UTC)
    adaptation.error = None
    session.commit()
    return adaptation
