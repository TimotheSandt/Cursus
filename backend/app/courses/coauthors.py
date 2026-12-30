"""Cours à plusieurs auteurs (COA-*) : co-auteurs invités par le créateur du cours, et IA de
chacun à tour de rôle.

Chaque auteur choisit de prêter son IA au cours, avec une limite (AIGrant, voir ai/pool.py).
Dès qu'un auteur la prête, les plans et les leçons s'écrivent à tour de rôle : l'IA qui a le
moins écrit prend la suite, quel que soit l'auteur qui a ouvert la leçon. La relecture et les
corrections automatiques restent à l'IA qui a écrit. Une séance de révision est menée d'un bout
à l'autre par la même IA, et compte pour un tour.
"""

from collections.abc import Callable, Collection
from dataclasses import dataclass, fields, replace
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai import pool
from app.ai.registry import AIContext
from app.ai.roles import AISet
from app.ai.sharing import find_grant
from app.auth.service import SHARING_BLOCKED, username_key
from app.config import Settings
from app.courses import service
from app.models import AIGrant, AITurn, Course, CourseAuthor, CourseReader, Lesson, User

Factory = Callable[[], Session]

MAX_COAUTHORS = 5
# Leçons écrites d'avance en une fois, au plus.
MAX_AHEAD = 5
NOBODY = (
    "Aucune IA des auteurs ne peut écrire pour l'instant (limite atteinte, ou abonnement qui ne "
    "sert que ce que son titulaire lance). Un auteur peut relever sa limite, écrire ses "
    "prochaines leçons d'avance ou ajouter une clé API."
)


class AuthorError(ValueError):
    """Demande refusée ; le message est montré au compte."""

    def __init__(self, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.status = status


def context(course_id: int) -> AIContext:
    return AIContext("course", course_id)


# --- Tours des IA -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Turns:
    """Choix de l'IA qui écrit, pour une demande de `launcher_id`."""

    settings: Settings
    factory: Factory
    course_id: int
    launcher_id: int
    # « Écrire mes prochaines leçons » : seulement l'IA de celui qui demande.
    only_mine: bool = False

    def reserve(self, session: Session, tried: Collection[int]) -> pool.Turn | None:
        exclude = set(tried)
        if self.only_mine:
            exclude |= {
                user_id
                for user_id in session.scalars(
                    select(AIGrant.user_id).where(
                        AIGrant.context_kind == "course", AIGrant.context_id == self.course_id
                    )
                )
                if user_id != self.launcher_id
            }
        return pool.reserve(
            session,
            self.settings,
            self.factory,
            context(self.course_id),
            self.launcher_id,
            exclude,
        )

    def ai_of(self, session: Session, user_id: int) -> AISet | None:
        return pool.contributor_ai(
            session,
            self.settings,
            self.factory,
            context(self.course_id),
            user_id,
            self.launcher_id,
        )


@dataclass(frozen=True, kw_only=True)
class SharedAISet(AISet):
    """IA de celui qui lance une génération dans un cours à plusieurs : chaque plan et chaque
    leçon prend en fait l'IA dont c'est le tour (`turns`)."""

    turns: Turns


def with_turns(ai: AISet, turns: Turns) -> SharedAISet:
    values = {f.name: getattr(ai, f.name) for f in fields(AISet)}
    return SharedAISet(**values, turns=turns)


def turns_of(ai: AISet) -> Turns | None:
    return ai.turns if isinstance(ai, SharedAISet) else None


def shares_ai(session: Session, course_id: int) -> bool:
    """Un auteur au moins prête son IA à ce cours."""
    stmt = select(AIGrant.id).where(
        AIGrant.context_kind == "course", AIGrant.context_id == course_id
    )
    return session.scalars(stmt.limit(1)).first() is not None


def writer_ai(session: Session, ai: AISet, lesson: Lesson) -> AISet:
    """IA de l'auteur qui a écrit la leçon, pour la relire et la corriger ; `ai` si elle n'est
    plus prêtée. Sans IA de revue à lui, celle de `ai` relit."""
    turns = turns_of(ai)
    if turns is None or lesson.written_by_id is None:
        return ai
    own = turns.ai_of(session, lesson.written_by_id)
    if own is None:
        return ai
    return with_turns(replace(own, review=own.review or ai.review), turns)


# --- Auteurs ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class AuthorView:
    user: User
    is_creator: bool
    accepted: bool
    # Leçons écrites par son IA.
    lessons: int
    contributor: pool.Contributor | None
    # Son IA peut écrire la prochaine leçon, lancée par le compte qui regarde.
    ready: bool


@dataclass(frozen=True)
class AuthorsView:
    authors: list[AuthorView]
    # Tours dans l'ordre (ids des comptes), les plus récents à la fin.
    turns: list[int]
    next_user_id: int | None
    # Leçons que le compte peut faire écrire d'avance.
    ahead: int


def _accepted(session: Session, course: Course) -> list[CourseAuthor]:
    stmt = select(CourseAuthor).where(
        CourseAuthor.course_id == course.id, CourseAuthor.accepted_at.is_not(None)
    )
    return list(session.scalars(stmt))


def is_coauthored(session: Session, course: Course) -> bool:
    return bool(_accepted(session, course))


def has_authors(session: Session, course: Course) -> bool:
    """Au moins un co-auteur, invité ou déjà là."""
    stmt = select(CourseAuthor.user_id).where(CourseAuthor.course_id == course.id).limit(1)
    return session.scalar(stmt) is not None


def invite(
    session: Session,
    settings: Settings,
    factory: Factory,
    course: Course,
    creator: User,
    username: str,
    limit_usd: float | None,
) -> None:
    """Invite un compte par son pseudo. À la première invitation, le créateur prête aussi son
    IA (s'il en a une à lui) avec cette limite ; le plan qu'il a fait écrire compte pour un
    tour."""
    if not creator.username:
        raise AuthorError("Choisis d'abord ton pseudo : ton pote doit savoir qui l'invite.", 409)
    if course.visibility == "public":
        raise AuthorError("Ce cours est dans le catalogue public : retire-le d'abord.", 409)
    if service.is_claude(course):
        raise AuthorError(
            "Ce cours s'écrit depuis ton app Claude, seulement pour toi : repasse aux IA de "
            "Réglages pour l'écrire à plusieurs.",
            409,
        )
    if course.removed_reason is not None:
        raise AuthorError(
            f"L'administrateur a retiré ce cours du partage : {course.removed_reason}", 409
        )
    guest = session.scalar(select(User).where(User.username_key == username_key(username)))
    if guest is None:
        raise AuthorError("Aucun compte n'a ce pseudo.", 404)
    if guest.id == creator.id:
        raise AuthorError("C'est ton propre pseudo.")
    rows = list(session.scalars(select(CourseAuthor).where(CourseAuthor.course_id == course.id)))
    if any(r.user_id == guest.id for r in rows):
        raise AuthorError(f"{guest.username} est déjà invité.", 409)
    if len(rows) >= MAX_COAUTHORS:
        raise AuthorError(f"{MAX_COAUTHORS} co-auteurs au plus.")
    session.add(CourseAuthor(course_id=course.id, user_id=guest.id))
    try:
        session.commit()
    except IntegrityError as exc:  # deux clics au même moment
        session.rollback()
        raise AuthorError(f"{username} est déjà invité.", 409) from exc
    if not rows and find_grant(session, context(course.id), creator.id) is None:
        try:
            lend(session, settings, factory, course.id, creator.id, limit_usd)
        except AuthorError:
            return  # pas d'IA à lui : il reste auteur, sans en prêter
        if not session.scalar(
            select(func.count(AITurn.id)).where(
                AITurn.context_kind == "course", AITurn.context_id == course.id
            )
        ):
            session.add(AITurn(context_kind="course", context_id=course.id, user_id=creator.id))
            session.commit()


def lend(
    session: Session,
    settings: Settings,
    factory: Factory,
    course_id: int,
    user_id: int,
    limit_usd: float | None,
) -> None:
    """Prête son IA au cours, ou change sa limite."""
    ctx = context(course_id)
    grant = find_grant(session, ctx, user_id)
    user = session.get(User, user_id)
    if grant is None and user is not None and user.sharing_blocked:
        raise AuthorError(SHARING_BLOCKED, 403)
    pool.allow(session, ctx, user_id, limit_usd)
    if grant is None and (
        pool.contributor_ai(session, settings, factory, ctx, user_id, user_id) is None
    ):
        pool.withdraw(session, ctx, user_id)
        raise AuthorError(
            "Configure d'abord une IA à toi dans Réglages (une IA qu'un ami te partage ne se "
            "prête pas), ou continue sans prêter la tienne.",
            409,
        )


def stop_lending(session: Session, course_id: int, user_id: int) -> None:
    pool.withdraw(session, context(course_id), user_id)


def invitations(session: Session, user_id: int) -> list[tuple[Course, User]]:
    stmt = (
        select(Course, User)
        .join(CourseAuthor, CourseAuthor.course_id == Course.id)
        .join(User, User.id == Course.user_id)
        .where(CourseAuthor.user_id == user_id, CourseAuthor.accepted_at.is_(None))
        .order_by(CourseAuthor.created_at.desc())
    )
    return [(course, creator) for course, creator in session.execute(stmt)]


def _invitation(session: Session, course_id: int, user_id: int) -> CourseAuthor:
    row = session.get(CourseAuthor, (course_id, user_id), with_for_update=True)
    if row is None or row.accepted_at is not None:
        raise AuthorError("Invitation introuvable ou déjà répondue.", 404)
    return row


def accept(
    session: Session,
    settings: Settings,
    factory: Factory,
    course_id: int,
    user_id: int,
    lends: bool,
    limit_usd: float | None,
) -> Course:
    """Devient co-auteur ; `lends` : son IA écrit sa part, avec cette limite."""
    _invitation(session, course_id, user_id)
    if lends:  # refusé avant de devenir auteur s'il n'a pas d'IA à prêter
        lend(session, settings, factory, course_id, user_id, limit_usd)
    row = session.get(CourseAuthor, (course_id, user_id), with_for_update=True)
    course = session.get(Course, course_id)
    if row is None or course is None:  # invitation retirée au même moment
        stop_lending(session, course_id, user_id)
        raise AuthorError("Invitation introuvable ou déjà répondue.", 404)
    row.accepted_at = datetime.now(UTC)
    session.commit()
    service.add_reader(session, course, user_id, "author")
    return course


def decline(session: Session, course_id: int, user_id: int) -> None:
    session.delete(_invitation(session, course_id, user_id))
    session.commit()


def remove(session: Session, course: Course, user_id: int) -> None:
    """Retire un co-auteur (ou une invitation), ou le laisse partir : son IA ne sert plus. S'il
    était auteur, il garde la lecture du cours et sa progression."""
    row = session.get(CourseAuthor, (course.id, user_id))
    if row is None:
        raise AuthorError("Co-auteur introuvable.", 404)
    session.delete(row)
    reader = session.get(CourseReader, (course.id, user_id))
    if reader is not None and reader.via == "author":
        reader.via = "account"
    session.commit()
    stop_lending(session, course.id, user_id)


def next_lessons(course: Course, progress: service.Progress, limit: int) -> list[Lesson]:
    """Prochaines leçons et tests pas encore écrits sur la route du compte. Jamais l'examen (il
    attend d'être ouvert), ni le résumé express (facultatif)."""
    if service.is_chapters(course):
        return []
    found: list[Lesson] = []
    for level in service.followed_levels(course, progress):
        if level.status != "ready":
            continue
        paths = service.branches(level)
        keep = service.chosen_branch(level, progress) or next(iter(paths), None)
        skipped = {le.id for name, part in paths.items() if name != keep for le in part}
        found += [
            le
            for le in service.level_lessons(level)
            if le.kind in ("lesson", "test") and le.blocks is None and le.id not in skipped
        ]
    return found[:limit]


def view(
    session: Session, settings: Settings, factory: Factory, course: Course, viewer: User
) -> AuthorsView:
    ctx = context(course.id)
    contributors = {c.user_id: c for c in pool.contributors(session, ctx)}
    ready = [
        user_id
        for user_id in contributors  # déjà dans l'ordre des tours
        if pool.contributor_ai(session, settings, factory, ctx, user_id, viewer.id) is not None
    ]
    written: dict[int, int] = {}
    for lesson in service.ordered_lessons(course):
        if lesson.blocks is not None and lesson.written_by_id is not None:
            written[lesson.written_by_id] = written.get(lesson.written_by_id, 0) + 1
    rows = session.execute(
        select(User, CourseAuthor)
        .join(CourseAuthor, CourseAuthor.user_id == User.id)
        .where(CourseAuthor.course_id == course.id)
        .order_by(CourseAuthor.created_at)
    )
    people = [(user, False, row.accepted_at is not None) for user, row in rows]
    creator = session.get(User, course.user_id) if course.user_id else None
    if creator is not None:
        people.insert(0, (creator, True, True))
    turns = session.scalars(
        select(AITurn.user_id)
        .where(AITurn.context_kind == ctx.kind, AITurn.context_id == ctx.id)
        .order_by(AITurn.id)
    )
    can_prepare = viewer.id in ready
    return AuthorsView(
        authors=[
            AuthorView(
                user=user,
                is_creator=creator_,
                accepted=accepted,
                lessons=written.get(user.id, 0),
                contributor=contributors.get(user.id),
                ready=user.id in ready,
            )
            for user, creator_, accepted in people
        ],
        turns=list(turns),
        next_user_id=ready[0] if ready else None,
        ahead=len(next_lessons(course, service.progress_of(session, viewer.id, course), MAX_AHEAD))
        if can_prepare
        else 0,
    )
