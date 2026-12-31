"""Salons de quiz : joueurs, invitations et déroulé d'une partie en direct.

La partie avance quand un joueur lit l'état du salon (`sync`) : chaque navigateur le relit
toutes les secondes. Le salon est verrouillé (SELECT … FOR UPDATE) pour changer de phase ou
enregistrer une réponse, donc deux requêtes simultanées ne sautent pas de question.
"""

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.ai import pool
from app.ai.base import AIError, Provider
from app.ai.routes import ai_failure
from app.ai.sharing import find_grant
from app.auth.service import SHARING_BLOCKED, username_key
from app.culture import lots, subjects
from app.culture import rules as culture_rules
from app.culture import service as culture
from app.culture.generate import Refused
from app.culture.themes import THEME_BY_CODE
from app.learning import service as learning
from app.models import (
    QuizRoom,
    QuizRoomInvite,
    QuizRoomPlayer,
    TriviaAnswer,
    TriviaQuestion,
    TriviaQuiz,
    User,
)
from app.rooms import rules, writing
from app.rooms.schemas import (
    InviteOut,
    MyAIOut,
    PlayerOut,
    RoomIn,
    RoomOut,
    RoomsOverview,
    RoomSummary,
)

logger = logging.getLogger(__name__)

# Un salon sans activité est effacé après ce délai ; ses invitations se taisent bien avant.
ROOM_LIFE = timedelta(hours=24)
INVITE_LIFE = timedelta(hours=2)
# Au-delà, la préparation des questions est arrêtée.
PREPARE_LIMIT = 20 * 60.0

# Préparations en cours, par salon (un seul processus d'API) : un salon « en préparation »
# absent d'ici a été coupé par un redémarrage.
preparing: dict[int, asyncio.Task[None] | None] = {}


class RoomError(Exception):
    """Action impossible : la raison est montrée au joueur."""

    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


def now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)  # SQLite perd le fuseau


def _seconds_since(value: datetime) -> float:
    return (now() - _aware(value)).total_seconds()


# --- Lectures ---------------------------------------------------------------------------


def _name(user: User) -> str:
    return user.username or "?"


def title(room: QuizRoom) -> str:
    if room.kind == "theme" and room.theme in THEME_BY_CODE:
        return THEME_BY_CODE[room.theme].label
    return room.subject if room.kind == "subject" else "Mélange"


def find(session: Session, code: str) -> QuizRoom:
    room = session.scalar(select(QuizRoom).where(QuizRoom.code == rules.clean_code(code)))
    if room is None:
        raise RoomError("Aucun salon avec ce code : il a peut-être été fermé.", 404)
    return room


def _members(session: Session, room: QuizRoom) -> list[tuple[QuizRoomPlayer, User]]:
    stmt = (
        select(QuizRoomPlayer, User)
        .join(User, User.id == QuizRoomPlayer.user_id)
        .where(QuizRoomPlayer.room_id == room.id)
        .order_by(QuizRoomPlayer.joined_at, QuizRoomPlayer.user_id)
        # Relus en base : une autre requête a pu changer les scores.
        .execution_options(populate_existing=True)
    )
    return [(p, u) for p, u in session.execute(stmt)]


def member_room(session: Session, user: User, code: str) -> QuizRoom:
    """Le salon, si le compte y est ; sinon 403 (la page propose de le rejoindre)."""
    room = find(session, code)
    if session.get(QuizRoomPlayer, (room.id, user.id)) is None:
        raise RoomError("Tu n'es pas encore dans ce salon.", 403)
    return room


def _host_room(session: Session, user: User, code: str) -> QuizRoom:
    """Le salon verrouillé, si le compte en est l'hôte."""
    room = member_room(session, user, code)
    session.refresh(room, with_for_update=True)
    if room.host_id != user.id:
        raise RoomError("Seul l'hôte du salon peut faire ça.", 403)
    return room


def _answers(
    session: Session, players: list[QuizRoomPlayer], question_id: int
) -> dict[int, TriviaAnswer]:
    """Réponses à la question affichée, par compte."""
    ids = [p.quiz_id for p in players if p.quiz_id is not None]
    stmt = select(TriviaAnswer).where(
        TriviaAnswer.quiz_id.in_(ids), TriviaAnswer.question_id == question_id
    )
    return {a.user_id: a for a in session.scalars(stmt)}


# --- Entrer, sortir, inviter -------------------------------------------------------------


def _need_username(user: User) -> None:
    if not user.username:
        raise RoomError("Choisis d'abord un pseudo : c'est lui que tes amis verront.")


def _apply(room: QuizRoom, body: RoomIn) -> None:
    subject = " ".join(body.subject.split()) if body.kind == "subject" else ""
    if body.kind == "theme" and body.theme not in THEME_BY_CODE:
        raise RoomError("Thème inconnu.", 422)
    if body.kind == "subject" and len(culture_rules.normalize(subject)) < 2:
        raise RoomError("Indique un sujet.", 422)
    room.kind = body.kind
    room.theme = body.theme if body.kind == "theme" else None
    room.subject = subject
    room.difficulty = body.difficulty
    room.question_count = body.question_count
    room.seconds = body.seconds
    room.reveal_seconds = body.reveal_seconds
    if room.shared_ai != body.shared_ai:
        room.shared_ai, room.writer_id = body.shared_ai, None


def create(session: Session, user: User, body: RoomIn, access: writing.AIAccess) -> QuizRoom:
    _need_username(user)
    old = list(session.scalars(select(QuizRoom.id).where(QuizRoom.updated_at < now() - ROOM_LIFE)))
    for room_id in old:
        pool.close(session, writing.context(room_id))
    session.execute(delete(QuizRoom).where(QuizRoom.id.in_(old)))
    while True:
        room = QuizRoom(code=rules.new_code(), host_id=user.id)
        _apply(room, body)
        try:
            with session.begin_nested():
                session.add(room)
        except IntegrityError:
            continue  # code déjà pris
        break
    session.add(QuizRoomPlayer(room_id=room.id, user_id=user.id))
    session.commit()
    if room.shared_ai:
        _allow(session, access, room, user, None)
    return room


def _allow(
    session: Session, access: writing.AIAccess, room: QuizRoom, user: User, limit: float | None
) -> str | None:
    """Note l'accord du joueur ; retiré aussitôt s'il n'a pas d'IA utilisable ici (renvoie
    pourquoi)."""
    context = writing.context(room.id)
    pool.allow(session, context, user.id, limit)
    why = writing.problem(session, access, room.id, user.id)
    if why is not None:
        pool.withdraw(session, context, user.id)
    return why


def contribute(
    session: Session,
    user: User,
    code: str,
    on: bool,
    limit: float | None,
    access: writing.AIAccess,
) -> QuizRoom:
    """« Mon IA participe » : toujours pour soi, retirable même pendant l'écriture."""
    room = member_room(session, user, code)
    if not on:
        pool.withdraw(session, writing.context(room.id), user.id)
        return room
    if not room.shared_ai:
        raise RoomError("Dans ce salon, c'est l'IA de l'hôte qui écrit les questions.")
    if user.sharing_blocked and find_grant(session, writing.context(room.id), user.id) is None:
        raise RoomError(SHARING_BLOCKED, 403)
    if why := _allow(session, access, room, user, limit):
        raise RoomError(why)
    return room


def _questions_wanted(room: QuizRoom) -> tuple[str, str | None, str, str, int]:
    """Réglages dont dépendent les questions."""
    return room.kind, room.theme, room.subject, room.difficulty, room.question_count


def configure(
    session: Session, user: User, code: str, body: RoomIn, access: writing.AIAccess
) -> QuizRoom:
    room = _host_room(session, user, code)
    if room.status not in ("lobby", "prepared", "finished"):
        raise RoomError("Attends la fin de la partie pour changer les réglages.")
    before = _questions_wanted(room)
    # L'hôte qui active l'option participe d'office (son clic) ; il peut se retirer.
    joins = body.shared_ai and not room.shared_ai
    _apply(room, body)
    if room.status == "prepared" and before != _questions_wanted(room):
        room.status = "lobby"  # les questions prêtes ne sont plus celles voulues
    room.error = None
    room.updated_at = now()
    session.commit()
    if (
        joins
        and not user.sharing_blocked
        and find_grant(session, writing.context(room.id), user.id) is None
    ):
        _allow(session, access, room, user, None)
    return room


def join(session: Session, user: User, code: str) -> QuizRoom:
    """Entre dans le salon (sans effet si on y est déjà). Pendant une partie, on attend la
    prochaine."""
    _need_username(user)
    room = find(session, code)
    session.refresh(room, with_for_update=True)
    if session.get(QuizRoomPlayer, (room.id, user.id)) is None:
        count = session.scalar(
            select(func.count())
            .select_from(QuizRoomPlayer)
            .where(QuizRoomPlayer.room_id == room.id)
        )
        if (count or 0) >= rules.MAX_PLAYERS:
            raise RoomError(f"Ce salon est plein ({rules.MAX_PLAYERS} joueurs).")
        session.add(QuizRoomPlayer(room_id=room.id, user_id=user.id))
        room.updated_at = now()
    _drop_invite(session, room.id, user.id)
    session.commit()
    return room


def leave(session: Session, user: User, code: str) -> None:
    """Sort du salon. L'hôte passe la main au plus ancien joueur (présent d'abord) ; le
    dernier parti ferme le salon."""
    room = member_room(session, user, code)
    session.refresh(room, with_for_update=True)
    session.execute(
        delete(QuizRoomPlayer).where(
            QuizRoomPlayer.room_id == room.id, QuizRoomPlayer.user_id == user.id
        )
    )
    others = [p for p, _ in _members(session, room)]
    context = writing.context(room.id)
    if not others:
        pool.close(session, context)
        session.delete(room)
    elif room.host_id == user.id:
        here = [p for p in others if _seconds_since(p.seen_at) < rules.PRESENT_SECONDS]
        room.host_id = (here or others)[0].user_id
    session.commit()
    pool.withdraw(session, context, user.id)  # son accord ne vaut que tant qu'il est là


def take_over(session: Session, user: User, code: str) -> QuizRoom:
    """Un joueur prend la place de l'hôte absent : sans lui, rien ne commence ni n'avance."""
    room = member_room(session, user, code)
    session.refresh(room, with_for_update=True)
    host = session.get(QuizRoomPlayer, (room.id, room.host_id), populate_existing=True)
    if room.host_id != user.id:
        if host is not None and _seconds_since(host.seen_at) < rules.PRESENT_SECONDS:
            raise RoomError("L'hôte est là : c'est lui qui mène la partie.")
        room.host_id = user.id
    session.commit()
    return room


def _drop_invite(session: Session, room_id: int, user_id: int) -> None:
    session.execute(
        delete(QuizRoomInvite).where(
            QuizRoomInvite.room_id == room_id, QuizRoomInvite.user_id == user_id
        )
    )


def invite(session: Session, user: User, code: str, username: str) -> None:
    room = member_room(session, user, code)
    guest = session.scalar(select(User).where(User.username_key == username_key(username)))
    if guest is None:
        raise RoomError("Personne n'a ce pseudo.", 404)
    if session.get(QuizRoomPlayer, (room.id, guest.id)) is not None:
        raise RoomError(f"{_name(guest)} est déjà dans le salon.")
    found = session.get(QuizRoomInvite, (room.id, guest.id))
    if found is None:
        session.add(QuizRoomInvite(room_id=room.id, user_id=guest.id, from_user_id=user.id))
    else:
        found.created_at = now()
    try:
        session.commit()
    except IntegrityError:
        session.rollback()  # invité au même moment par un autre joueur


def decline(session: Session, user: User, code: str) -> None:
    _drop_invite(session, find(session, code).id, user.id)
    session.commit()


def overview(session: Session, user: User) -> RoomsOverview:
    """Mes salons ouverts, mes invitations et ceux avec qui j'ai joué."""
    host = aliased(User)
    counts = (
        select(
            QuizRoomPlayer.room_id,
            func.count().label("n"),
            func.max(QuizRoomPlayer.seen_at).label("seen"),
        )
        .group_by(QuizRoomPlayer.room_id)
        .subquery()
    )
    mine = session.execute(
        select(QuizRoom, host, counts.c.n, counts.c.seen)
        .join(QuizRoomPlayer, QuizRoomPlayer.room_id == QuizRoom.id)
        .join(host, host.id == QuizRoom.host_id)
        .join(counts, counts.c.room_id == QuizRoom.id)
        .where(QuizRoomPlayer.user_id == user.id, QuizRoom.updated_at > now() - ROOM_LIFE)
        .order_by(QuizRoom.updated_at.desc())
    ).all()
    sender = aliased(User)
    invites = session.execute(
        select(QuizRoom, sender, counts.c.n)
        .join(QuizRoomInvite, QuizRoomInvite.room_id == QuizRoom.id)
        .join(sender, sender.id == QuizRoomInvite.from_user_id)
        .join(counts, counts.c.room_id == QuizRoom.id)
        .where(QuizRoomInvite.user_id == user.id, QuizRoomInvite.created_at > now() - INVITE_LIFE)
        .order_by(QuizRoomInvite.created_at.desc())
    ).all()
    return RoomsOverview(
        rooms=[
            RoomSummary(
                code=r.code,
                title=title(r),
                host=_name(h),
                players=n,
                status=r.status,
                active=_seconds_since(seen) < rules.ACTIVE_SECONDS,
            )
            for r, h, n, seen in mine
        ],
        invites=[
            InviteOut(code=r.code, title=title(r), sender=_name(s), players=n)
            for r, s, n in invites
        ],
        recent_players=recent_players(session, user.id),
    )


def recent_players(session: Session, user_id: int, limit: int = 12) -> list[str]:
    me, them = aliased(QuizRoomPlayer), aliased(QuizRoomPlayer)
    stmt = (
        select(User.username)
        .join(them, them.user_id == User.id)
        .join(me, me.room_id == them.room_id)
        .where(me.user_id == user_id, them.user_id != user_id, User.username.is_not(None))
        .group_by(User.id, User.username)
        .order_by(func.max(them.joined_at).desc())
        .limit(limit)
    )
    return [name for name in session.scalars(stmt) if name]


# --- Lancer une partie -------------------------------------------------------------------


def launch(
    session: Session,
    factory: Callable[[], Session],
    user: User,
    code: str,
    writer: Provider | None,
    reviewer: Provider | None,
    access: writing.AIAccess,
) -> QuizRoom:
    """Prépare les questions en arrière-plan (l'IA de l'hôte en écrit s'il en manque, ou celles
    des joueurs d'accord dans un salon participatif), puis lance le compte à rebours, ou
    attend que l'hôte commence si cela a pris du temps. À appeler depuis la boucle asyncio de
    l'API."""
    room = _host_room(session, user, code)
    if room.status not in ("lobby", "finished"):
        raise RoomError("La partie est déjà lancée.")
    launched_at = now()
    if len(_ready(session, room)) < rules.MIN_PLAYERS:
        raise RoomError("Il faut être au moins deux dans le salon pour jouer.")
    preparing[room.id] = None  # avant le commit : `sync` ne doit pas la croire coupée
    room.status, room.error, room.updated_at = "preparing", None, now()
    room.writer_id = None
    session.commit()
    preparing[room.id] = asyncio.create_task(
        _prepare(factory, room.id, user.id, writer, reviewer, access, launched_at)
    )
    return room


def write_share(
    session: Session,
    factory: Callable[[], Session],
    user: User,
    code: str,
    access: writing.AIAccess,
) -> QuizRoom:
    """« Écrire ma part » : le joueur lance lui-même un lot avec son IA avant la partie. Seule
    façon, pour qui n'est pas l'hôte, de participer avec un abonnement Claude."""
    room = member_room(session, user, code)
    session.refresh(room, with_for_update=True)
    if not room.shared_ai:
        raise RoomError("Dans ce salon, c'est l'IA de l'hôte qui écrit les questions.")
    if room.status not in ("lobby", "finished"):
        raise RoomError("Attends que le salon soit libre pour écrire ta part.")
    if find_grant(session, writing.context(room.id), user.id) is None:
        raise RoomError("Coche d'abord « Mon IA participe ».")
    if why := writing.problem(session, access, room.id, user.id):
        raise RoomError(why)
    players = [p.user_id for p, _ in _members(session, room)]
    missing = culture.missing_level(
        session, players, room.kind, room.theme, room.subject, writing.mix(room)
    )
    if missing is None:
        raise RoomError("Il y a déjà assez de questions nouvelles pour la prochaine partie.")
    before = room.status
    preparing[room.id] = None
    room.status, room.error, room.updated_at = "writing", None, now()
    room.writer_id = user.id
    session.commit()
    preparing[room.id] = asyncio.create_task(
        _write_share(factory, room.id, user.id, before, access)
    )
    return room


async def _write_share(
    factory: Callable[[], Session],
    room_id: int,
    user_id: int,
    before: str,
    access: writing.AIAccess,
) -> None:
    error: str | None = None
    try:
        with factory() as session:
            room = session.get(QuizRoom, room_id)
            if room is None:
                return
            others = {c.user_id for c in pool.contributors(session, writing.context(room_id))}
            async with asyncio.timeout(PREPARE_LIMIT):
                players = [p.user_id for p, _ in _members(session, room)]
                with lots.relayed():
                    error = await writing.write(
                        session, access, room, user_id, players, others - {user_id}
                    )
    except Refused as exc:
        error = f"Sujet refusé : {exc}"
    except TimeoutError:
        error = "L'IA met trop de temps à répondre : réessaie plus tard."
    except Exception:
        logger.exception("Écriture d'une part de salon (%s)", room_id)
        error = "Erreur interne pendant l'écriture des questions."
    finally:
        try:
            with factory() as session:
                room = session.get(QuizRoom, room_id, with_for_update=True)
                if room is not None and room.status == "writing":
                    _name_subject(session, room)
                    room.status, room.error, room.updated_at = before, error, now()
                    session.commit()
        finally:
            preparing.pop(room_id, None)


def _name_subject(session: Session, room: QuizRoom) -> None:
    """Sujet tel que l'IA l'a corrigé ou reconnu en préparant les questions (CUL-18)."""
    if room.kind == "subject":
        room.subject = subjects.known_name(session, room.subject)


def _ready(session: Session, room: QuizRoom) -> list[QuizRoomPlayer]:
    """Joueurs qui prendront part à la prochaine partie."""
    return [
        p
        for p, _ in _members(session, room)
        if _seconds_since(p.seen_at) < rules.JOINS_GAME_SECONDS
    ]


async def _prepare(
    factory: Callable[[], Session],
    room_id: int,
    host_id: int,
    writer: Provider | None,
    reviewer: Provider | None,
    access: writing.AIAccess,
    launched_at: datetime,
) -> None:
    error: str | None = None
    questions: dict[int, int] = {}
    try:
        with factory() as session:
            room = session.get(QuizRoom, room_id)
            host = session.get(User, host_id)
            if room is None or host is None:
                return
            players = [p.user_id for p in _ready(session, room)]
            try:
                async with asyncio.timeout(PREPARE_LIMIT):
                    # À plusieurs IA, pas de relance : le contributeur suivant prend la suite.
                    with lots.relayed(again=not room.shared_ai):
                        if room.shared_ai:
                            questions = await writing.questions(
                                session, access, room, host_id, players
                            )
                        else:
                            questions = await culture.group_questions(
                                session,
                                host_id,
                                players,
                                room.kind,
                                room.theme,
                                room.subject,
                                writer,
                                reviewer,
                                writing.mix(room),
                            )
            except AIError as exc:
                error = str(exc)
                if writer is not None:
                    failure: HTTPException = ai_failure(
                        exc, writer, host, "questions de culture générale"
                    )
                    error = str(failure.detail)
            except culture.CultureError as exc:
                error = str(exc)
            except Refused as exc:
                error = f"Sujet refusé : {exc}"
            except TimeoutError:
                error = "L'IA met trop de temps à répondre : réessaie plus tard."
    except Exception:
        logger.exception("Préparation d'une partie de salon (%s)", room_id)
        error = "Erreur interne pendant la préparation de la partie."
    try:
        with factory() as session:
            _prepared(session, room_id, questions, error, launched_at)
    finally:
        preparing.pop(room_id, None)


def _prepared(
    session: Session,
    room_id: int,
    questions: dict[int, int],
    error: str | None,
    launched_at: datetime,
) -> None:
    """Fin de la préparation : la partie part si l'hôte vient de cliquer, sinon elle l'attend."""
    room = session.get(QuizRoom, room_id, with_for_update=True)
    if room is None:
        return  # tout le monde est parti pendant la préparation
    room.updated_at = now()
    _name_subject(session, room)
    if error is not None:
        room.status, room.error = "lobby", error
        session.commit()
        return
    room.status, room.position = "prepared", 0
    room.question_ids, room.levels = list(questions), list(questions.values())
    enough = len(_ready(session, room)) >= rules.MIN_PLAYERS
    if enough and _seconds_since(launched_at) < rules.QUICK_START_SECONDS:
        _begin(session, room)
    session.commit()


def begin(session: Session, user: User, code: str) -> QuizRoom:
    """L'hôte commence la partie, ses questions étant prêtes."""
    room = _host_room(session, user, code)
    if room.status != "prepared":
        raise RoomError("Les questions ne sont pas prêtes.")
    if len(_ready(session, room)) < rules.MIN_PLAYERS:
        raise RoomError("Il faut être au moins deux dans le salon pour jouer.")
    _begin(session, room)
    session.commit()
    return room


def _begin(session: Session, room: QuizRoom) -> None:
    """Lance le compte à rebours pour les joueurs présents (salon verrouillé, sans commit)."""
    ids = room.question_ids
    playing = _ready(session, room)
    for p, _ in _members(session, room):
        p.quiz_id, p.score, p.last_points, p.xp = None, 0, 0, None
        p.pick, p.picked_at = None, None
    for p in playing:
        quiz = TriviaQuiz(
            user_id=p.user_id,
            kind="room",
            theme=room.theme,
            subject=room.subject,
            day=learning.today_of(session, p.user_id).isoformat(),
            question_ids=ids,
            levels=room.levels,
        )
        session.add(quiz)
        session.flush()
        p.quiz_id = quiz.id
    session.execute(
        update(TriviaQuestion)
        .where(TriviaQuestion.id.in_(ids))
        .values(served=TriviaQuestion.served + 1)
    )
    room.status, room.position = "running", 0
    _phase(room, "ready", rules.READY_SECONDS)


# --- Déroulé -----------------------------------------------------------------------------


def _phase(room: QuizRoom, phase: str, seconds: float | None) -> None:
    """Passe à une phase ; sans durée, elle attend l'hôte."""
    room.phase = phase
    room.phase_started_at = now()
    room.phase_ends_at = (
        None if seconds is None else room.phase_started_at + timedelta(seconds=seconds)
    )
    room.updated_at = room.phase_started_at


def _phase_over(session: Session, room: QuizRoom) -> bool:
    if room.status != "running" or room.phase_ends_at is None:
        return False
    over = _seconds_since(room.phase_ends_at)
    if room.phase != "question":
        return over >= 0
    if over >= rules.ANSWER_GRACE:
        return True
    # Tous les joueurs présents ont validé : inutile d'attendre la fin du temps.
    players = [p for p, _ in _members(session, room) if p.quiz_id is not None]
    here = [p for p in players if _seconds_since(p.seen_at) < rules.PRESENT_SECONDS]
    done = _answers(session, players, room.question_ids[room.position])
    return bool(here) and all(p.user_id in done for p in here)


def _advance(session: Session, room: QuizRoom) -> bool:
    """Passe à la phase suivante (salon verrouillé) ; renvoie si la partie vient de finir."""
    if room.phase == "question":
        _validate_rest(session, room)
        _phase(room, "reveal", room.reveal_seconds or None)
        return False
    if room.phase == "reveal":
        if room.position + 1 >= len(room.question_ids):
            room.status, room.updated_at = "finished", now()
            return True
        room.position += 1
    for p, _ in _members(session, room):
        p.last_points, p.pick, p.picked_at = 0, None, None
    _phase(room, "question", room.seconds)
    return False


def sync(session: Session, room: QuizRoom) -> None:
    """Fait avancer la partie si la phase est finie."""
    if room.status in ("preparing", "writing") and room.id not in preparing:
        session.refresh(room, with_for_update=True)
        if room.status in ("preparing", "writing"):
            room.status = "lobby"
            room.error = "La préparation a été interrompue : relance-la."
        session.commit()
        return
    if not _phase_over(session, room):
        return
    session.refresh(room, with_for_update=True)
    # Un autre joueur a pu la faire avancer entre-temps.
    ended = _phase_over(session, room) and _advance(session, room)
    session.commit()
    if ended:
        _finish(session, room)


def skip_reveal(session: Session, user: User, code: str, number: int) -> QuizRoom:
    """L'hôte passe à la suite sans attendre la fin de la correction."""
    room = _host_room(session, user, code)
    ended = False
    if room.status == "running" and room.phase == "reveal" and room.position + 1 == number:
        ended = _advance(session, room)
    session.commit()
    if ended:
        _finish(session, room)
    return room


def _validate(
    session: Session, room: QuizRoom, player: QuizRoomPlayer, quiz: TriviaQuiz, at: datetime
) -> None:
    """Corrige le choix du joueur, validé à `at` (salon verrouillé, sans commit)."""
    if player.pick is None or player.picked_at is None or room.phase_started_at is None:
        return
    question_id = room.question_ids[room.position]
    correct = culture.record_answer(session, player.user_id, quiz, question_id, player.pick)
    started = _aware(room.phase_started_at)
    player.last_points = rules.points(
        correct,
        (_aware(player.picked_at) - started).total_seconds(),
        (_aware(at) - started).total_seconds(),
        room.seconds,
    )
    player.score += player.last_points


def _validate_rest(session: Session, room: QuizRoom) -> None:
    """Fin de la question : un choix pas encore validé l'est d'office, à la fin du temps, ou
    maintenant si tous les présents ont validé avant."""
    members = [p for p, _ in _members(session, room) if p.quiz_id is not None]
    done = _answers(session, members, room.question_ids[room.position])
    for p in members:
        quiz = session.get(TriviaQuiz, p.quiz_id)
        if p.user_id in done or quiz is None or room.phase_ends_at is None:
            continue
        try:
            _validate(session, room, p, quiz, min(_aware(room.phase_ends_at), now()))
        except culture.CultureError as exc:  # question retirée entre-temps
            logger.warning("Réponse d'un salon non corrigée (%s) : %s", room.id, exc)


def answer(
    session: Session, user: User, code: str, question_id: int, choice: int, validate: bool
) -> QuizRoom:
    """Choisit une réponse, modifiable, ou la valide, définitivement. À la fin du temps, le
    choix en cours est validé d'office (`_advance`)."""
    room = member_room(session, user, code)
    session.refresh(room, with_for_update=True)
    player = session.get(QuizRoomPlayer, (room.id, user.id), populate_existing=True)
    quiz = session.get(TriviaQuiz, player.quiz_id) if player and player.quiz_id else None
    if player is None or quiz is None:
        raise RoomError("Tu joueras à la prochaine partie.")
    if (
        room.status != "running"
        or room.phase != "question"
        or room.question_ids[room.position] != question_id
        or room.phase_started_at is None
        or room.phase_ends_at is None
        or _seconds_since(room.phase_ends_at) > rules.ANSWER_GRACE
    ):
        raise RoomError("Trop tard : le temps est écoulé.")
    if user.id in _answers(session, [player], question_id):
        raise RoomError("Tu as déjà validé ta réponse.")
    player.seen_at = now()
    if player.pick != choice or player.picked_at is None:
        question = session.get(TriviaQuestion, question_id)
        if question is None or choice >= len(question.choices):
            raise RoomError("Choix inconnu.", 422)
        player.pick, player.picked_at = choice, now()
    if not validate:
        session.commit()
        return room
    try:
        _validate(session, room, player, quiz, now())
    except culture.CultureError as exc:
        raise RoomError(str(exc), exc.status) from exc
    session.commit()
    sync(session, room)
    return room


def _finish(session: Session, room: QuizRoom) -> None:
    """Fin de partie : XP de chacun (ceux d'une partie de culture G, plus un bonus au premier).
    Celui qui n'a répondu à rien ne gagne rien."""
    played: list[tuple[QuizRoomPlayer, TriviaQuiz]] = []
    for p, _ in _members(session, room):
        quiz = session.get(TriviaQuiz, p.quiz_id) if p.quiz_id else None
        if quiz is None:
            continue
        session.refresh(quiz)
        if session.scalar(select(TriviaAnswer.id).where(TriviaAnswer.quiz_id == quiz.id).limit(1)):
            quiz.finished_at = now()
            played.append((p, quiz))
    session.commit()
    best = max((p.score for p, _ in played), default=0)
    for p, quiz in played:
        gains = culture_rules.quiz_xp(quiz.correct, len(quiz.question_ids), daily=False)
        if len(played) > 1 and best and p.score == best:
            gains.append(("room_win", rules.XP_WIN))
        p.xp = learning.grant(session, p.user_id, gains).xp
        session.commit()


# --- État montré à un joueur -------------------------------------------------------------


def touch(session: Session, room: QuizRoom, user_id: int) -> None:
    """Note que le joueur est là (au plus une écriture toutes les 3 secondes)."""
    session.execute(
        update(QuizRoomPlayer)
        .where(
            QuizRoomPlayer.room_id == room.id,
            QuizRoomPlayer.user_id == user_id,
            QuizRoomPlayer.seen_at < now() - timedelta(seconds=3),
        )
        .values(seen_at=now())
        .execution_options(synchronize_session=False)
    )
    session.commit()


def state(session: Session, room: QuizRoom, user: User) -> RoomOut:
    members = _members(session, room)
    running, finished = room.status == "running", room.status == "finished"
    reveal = running and room.phase == "reveal"
    asking = running and room.phase == "question"
    question = (
        session.get(TriviaQuestion, room.question_ids[room.position]) if reveal or asking else None
    )
    players = [p for p, _ in members]
    answers = _answers(session, players, question.id) if question else {}
    quizzes = {}
    if finished:
        ids = [p.quiz_id for p in players if p.quiz_id]
        quizzes = {
            q.id: q for q in session.scalars(select(TriviaQuiz).where(TriviaQuiz.id.in_(ids)))
        }
    # Tant que la question est posée, un score qui monte dirait qui a juste.
    shown = {p.user_id: p.score - (p.last_points if asking else 0) for p in players}
    in_game = [p for p in players if p.quiz_id is not None and (running or finished)]
    places = dict(
        zip(
            (p.user_id for p in in_game),
            rules.ranks([shown[p.user_id] for p in in_game]),
            strict=True,
        )
    )
    # Qui prête son IA : utile hors partie seulement (l'état est relu chaque seconde).
    sharing: dict[int, pool.Contributor] = {}
    if room.shared_ai and not running:
        found = pool.contributors(session, writing.context(room.id))
        sharing = {c.user_id: c for c in found}
    mine_ai = sharing.get(user.id)
    out_players = []
    for p, u in members:
        mine = answers.get(p.user_id)
        quiz = quizzes.get(p.quiz_id) if p.quiz_id else None
        out_players.append(
            PlayerOut(
                user_id=u.id,
                username=_name(u),
                is_host=u.id == room.host_id,
                is_me=u.id == user.id,
                present=_seconds_since(p.seen_at) < rules.PRESENT_SECONDS,
                playing=p.user_id in places,
                answered=mine is not None,
                score=shown[p.user_id],
                rank=places.get(p.user_id),
                last_points=p.last_points if reveal and p.user_id in places else None,
                last_choice=mine.choice if reveal and mine else None,
                correct=quiz.correct if quiz else None,
                ai=u.id in sharing,
                ai_turns=sharing[u.id].turns if u.id in sharing else 0,
            )
        )
    me = next((p for p in players if p.user_id == user.id), None)
    my_quiz = quizzes.get(me.quiz_id) if me and me.quiz_id else None
    remaining = total = None
    if running and room.phase_ends_at and room.phase_started_at:
        remaining = max(0, round(-1000 * _seconds_since(room.phase_ends_at)))
        total = round(
            1000 * (_aware(room.phase_ends_at) - _aware(room.phase_started_at)).total_seconds()
        )
    out_question = None
    if question is not None:
        my_answer = answers.get(user.id)
        out_question = culture.question_out(
            question,
            culture.display_order(session, room.question_ids)[question.id],
            my_answer if reveal else None,
            culture.stats_of(session, question.id) if reveal else None,
            reported=False,
            revealed=reveal,
            level=culture.levels_of(room).get(question.id),
        )
        if my_answer is not None:
            out_question.choice = my_answer.choice
        elif asking and me is not None:
            out_question.choice = me.pick
    return RoomOut(
        code=room.code,
        kind=room.kind,
        theme=room.theme,
        subject=room.subject,
        difficulty=room.difficulty,
        question_count=room.question_count,
        seconds=room.seconds,
        reveal_seconds=room.reveal_seconds,
        shared_ai=room.shared_ai,
        writer=next((_name(u) for _, u in members if u.id == room.writer_id), None),
        my_ai=MyAIOut(limit_usd=mine_ai.limit_usd, spent_usd=mine_ai.spent_usd)
        if mine_ai
        else None,
        status=room.status,
        error=room.error,
        is_host=room.host_id == user.id,
        host=next((_name(u) for _, u in members if u.id == room.host_id), "?"),
        players=out_players,
        number=room.position + 1,
        total=len(room.question_ids),
        phase=room.phase if running else None,
        phase_ms=total,
        remaining_ms=remaining,
        question=out_question,
        quiz_id=my_quiz.id if my_quiz and my_quiz.finished_at else None,
        xp=me.xp if me and finished else None,
    )
