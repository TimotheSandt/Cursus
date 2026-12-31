"""Amis (demande, puis accord) et classements entre amis.

Un compte ne voit que les chiffres de ses amis acceptés, les siens, et ceux des comptes qui ont
accepté d'apparaître dans le classement de tout le site.
"""

from datetime import timedelta

from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.service import username_key
from app.culture.service import knew_daily
from app.friends import rules
from app.friends.schemas import (
    FriendOut,
    FriendsOut,
    LeaderboardOut,
    LeaderboardRow,
    PersonOut,
)
from app.learning import service as learning
from app.models import Friendship, TriviaQuiz, User, XPEvent
from app.rooms.service import recent_players

# Comptes d'un classement : des identifiants, ou une sous-requête (tout le site) pour ne pas
# envoyer un paramètre par compte.
Members = set[int] | Select[int]


class FriendError(Exception):
    """Action impossible : la raison est montrée à l'élève."""

    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


def _name(user: User) -> str:
    return user.username or "?"


def _links(session: Session, user_id: int) -> list[Friendship]:
    stmt = select(Friendship).where(
        or_(Friendship.low_id == user_id, Friendship.high_id == user_id)
    )
    return list(session.scalars(stmt.order_by(Friendship.created_at.desc())))


def _other(link: Friendship, user_id: int) -> int:
    return link.high_id if link.low_id == user_id else link.low_id


def _locked(session: Session, a: int, b: int) -> Friendship | None:
    return session.get(Friendship, rules.pair(a, b), with_for_update=True, populate_existing=True)


def friend_ids(session: Session, user_id: int) -> set[int]:
    """Amis acceptés du compte."""
    return {_other(f, user_id) for f in _links(session, user_id) if f.status == "accepted"}


def _friend_count(session: Session, user_id: int) -> int:
    stmt = select(func.count()).where(
        or_(Friendship.low_id == user_id, Friendship.high_id == user_id),
        Friendship.status == "accepted",
    )
    return session.scalar(stmt) or 0


# --- Demander, répondre, retirer -----------------------------------------------------------


def request(session: Session, user: User, username: str) -> None:
    """Demande d'ami. Si l'autre a déjà demandé, l'amitié est acceptée tout de suite."""
    if not user.username:
        raise FriendError("Choisis d'abord un pseudo : c'est lui que tes amis verront.")
    target = session.scalar(select(User).where(User.username_key == username_key(username)))
    if target is None:
        raise FriendError("Personne n'a ce pseudo.", 404)
    if target.id == user.id:
        raise FriendError("C'est ton propre pseudo.")
    # Un échec : l'autre a demandé au même moment. On relit sa demande, et on l'accepte.
    if not _ask(session, user, target) and not _ask(session, user, target):
        raise FriendError("La demande n'est pas partie, réessaie.")


def _ask(session: Session, user: User, target: User) -> bool:
    """False si une autre requête vient de créer le lien : à relire."""
    link = _locked(session, user.id, target.id)
    if link is not None and link.status == "accepted":
        raise FriendError(f"{_name(target)} est déjà dans tes amis.")
    if link is not None and link.status == "pending":
        if link.requester_id != user.id:
            _accept(session, user.id, link)
        session.commit()
        return True
    if link is not None and link.requester_id == user.id:
        wait = timedelta(days=rules.DECLINED_DAYS)
        if learning.now() - learning.aware(link.updated_at) < wait:
            raise FriendError(
                f"{_name(target)} n'a pas accepté ta dernière demande. "
                "Tu peux lui dire de t'ajouter avec ton pseudo."
            )
    mine = _links(session, user.id)
    if sum(f.status == "accepted" for f in mine) >= rules.MAX_FRIENDS:
        raise FriendError(f"Tu as déjà {rules.MAX_FRIENDS} amis, le maximum.")
    if sum(f.status == "pending" and f.requester_id == user.id for f in mine) >= rules.MAX_PENDING:
        raise FriendError("Trop de demandes sans réponse : annules-en quelques-unes d'abord.")
    if link is None:
        low, high = rules.pair(user.id, target.id)
        link = Friendship(low_id=low, high_id=high)
        session.add(link)
    link.requester_id = user.id
    link.status = "pending"
    link.created_at = link.updated_at = learning.now()
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        return False
    return True


def _accept(session: Session, user_id: int, link: Friendship) -> None:
    for member in (user_id, link.requester_id):
        if _friend_count(session, member) >= rules.MAX_FRIENDS:
            raise FriendError(f"L'un de vous a déjà {rules.MAX_FRIENDS} amis, le maximum.")
    link.status = "accepted"
    link.updated_at = learning.now()


def answer(session: Session, user: User, other_id: int, accept: bool) -> None:
    """Répond à une demande reçue."""
    link = _locked(session, user.id, other_id)
    if link is None or link.status != "pending" or link.requester_id == user.id:
        raise FriendError("Cette demande n'existe plus.", 404)
    if accept:
        _accept(session, user.id, link)
    else:
        link.status = "declined"
        link.updated_at = learning.now()
    session.commit()


def remove(session: Session, user: User, other_id: int) -> None:
    """Retire un ami, ou annule une demande envoyée. L'autre n'est pas prévenu."""
    link = _locked(session, user.id, other_id)
    mine = link is not None and link.status == "pending" and link.requester_id == user.id
    if link is None or not (mine or link.status == "accepted"):
        raise FriendError("Cette personne n'est pas dans tes amis.", 404)
    session.delete(link)
    session.commit()


# --- Lectures -------------------------------------------------------------------------------


def _people(session: Session, ids: set[int]) -> dict[int, User]:
    return {u.id: u for u in session.scalars(select(User).where(User.id.in_(ids)))}


def overview(session: Session, user: User) -> FriendsOut:
    links = _links(session, user.id)
    people = _people(session, {_other(f, user.id) for f in links})
    standings = learning.standings(
        session, [_other(f, user.id) for f in links if f.status == "accepted"]
    )
    friends: list[FriendOut] = []
    received: list[PersonOut] = []
    sent: list[PersonOut] = []
    for link in links:
        other = people[_other(link, user.id)]
        person = PersonOut(user_id=other.id, username=_name(other))
        if link.status == "accepted":
            s = standings[other.id]
            friends.append(
                FriendOut(
                    user_id=other.id,
                    username=_name(other),
                    level=s.level,
                    title=s.title,
                    streak=s.streak,
                )
            )
        elif link.status == "pending":
            (sent if link.requester_id == user.id else received).append(person)
    friends.sort(key=lambda f: username_key(f.username))
    # Un pseudo dont la demande a été refusée n'est pas proposé non plus.
    known = {_name(u) for u in people.values()}
    return FriendsOut(
        friends=friends,
        received=received,
        sent=sent,
        suggestions=[name for name in recent_players(session, user.id) if name not in known],
    )


def _xp(
    session: Session, ids: Members, board: rules.Board, first_day: str | None
) -> dict[int, int]:
    stmt = select(XPEvent.user_id, func.sum(XPEvent.amount)).where(XPEvent.user_id.in_(ids))
    if board in rules.REASONS:
        stmt = stmt.where(XPEvent.reason.in_(rules.REASONS[board]))
    if first_day is not None:
        stmt = stmt.where(XPEvent.day >= first_day)
    rows = session.execute(stmt.group_by(XPEvent.user_id))
    return {user_id: int(total or 0) for user_id, total in rows}


def _daily(session: Session, ids: Members, day: str) -> dict[int, int]:
    """Bonnes réponses au défi du jour, une fois la partie finie."""
    stmt = select(TriviaQuiz.user_id, TriviaQuiz.correct).where(
        TriviaQuiz.user_id.in_(ids),
        TriviaQuiz.kind == "daily",
        TriviaQuiz.day == day,
        TriviaQuiz.finished_at.is_not(None),
    )
    # Qui a préparé le défi en connaissait les réponses (CUL-25).
    knew = knew_daily(session, day)
    return {user_id: correct for user_id, correct in session.execute(stmt) if user_id not in knew}


def join_site(session: Session, user: User, joined: bool) -> None:
    """Accepte d'apparaître dans le classement de tout le site, ou s'en retire."""
    if joined and not user.username:
        raise FriendError("Choisis d'abord un pseudo : c'est lui que les autres verront.")
    user.public_ranking = joined
    session.commit()


def _site_members() -> Select[int]:
    return select(User.id).where(
        User.public_ranking.is_(True), User.username.is_not(None), User.suspended.is_(False)
    )


def leaderboard(
    session: Session,
    user: User,
    board: rules.Board,
    period: rules.Period,
    scope: rules.Scope = "friends",
) -> LeaderboardOut:
    """Classement du compte et de ses amis, ou de tous ceux du site qui l'ont accepté. La
    semaine et le mois commencent selon le jour local de celui qui regarde."""
    site = scope == "site"
    ids: Members = _site_members() if site else {user.id, *friend_ids(session, user.id)}
    today = learning.today_of(session, user.id)
    if board == "daily":
        found = _daily(session, ids, today.isoformat())
    else:
        first = rules.since(period, today)
        found = _xp(session, ids, board, first.isoformat() if first else None)
    # À égalité : ordre alphabétique, pour ne pas changer d'une lecture à l'autre.
    ordered = session.scalars(select(User.id).where(User.id.in_(ids)).order_by(User.username_key))
    ranked = rules.places({i: found.get(i, 0) for i in ordered})
    if site:
        ranked = rules.shortened(ranked, user.id, rules.SITE_ROWS)
    shown = {p.user_id for p in ranked}
    people = _people(session, shown)
    standings = learning.standings(session, list(shown))
    return LeaderboardOut(
        board=board,
        period=period,
        scope=scope,
        joined=user.public_ranking,
        rows=[
            LeaderboardRow(
                user_id=p.user_id,
                username=_name(people[p.user_id]),
                is_me=p.user_id == user.id,
                value=p.value,
                rank=p.rank,
                level=standings[p.user_id].level,
                streak=standings[p.user_id].streak,
            )
            for p in ranked
        ],
    )
