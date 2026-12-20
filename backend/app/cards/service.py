"""Cartes de mémorisation : paquet d'un cours, séances, révisions, cartes ajoutées.

Un compte voit les cartes du cours (`user_id` vide) et les siennes. L'auteur écrit les cartes
du cours (générées ou ajoutées) ; un lecteur, des cartes personnelles. Chacun a sa propre
programmation (table `flashcard_states`).
"""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cards import rules
from app.cards.schemas import CardIn, CardOut, DayCount, DeckCounts, DeckSummary, Delay
from app.courses import service as courses
from app.learning import service as learning
from app.models import Course, Flashcard, FlashcardState, Lesson

# Une carte « à revoir dans 1 min » reste révisable pendant la séance même si on y revient
# un peu avant l'heure (sinon elle passerait en simple entraînement).
SESSION_TOLERANCE = timedelta(minutes=20)
# Leçons dont on tire des cartes : les leçons et les résumés express (pas les tests).
CARD_KINDS = ("lesson", "recap")


def is_author(course: Course, user_id: int) -> bool:
    return course.user_id == user_id


def owner_of_new_cards(course: Course, user_id: int) -> int | None:
    """Les cartes ajoutées par l'auteur vont au cours ; celles d'un lecteur lui restent."""
    return None if is_author(course, user_id) else user_id


def visible(user_id: int) -> ColumnElement[bool]:
    return or_(Flashcard.user_id.is_(None), Flashcard.user_id == user_id)


def deck_cards(session: Session, user_id: int, course_id: int) -> list[Flashcard]:
    stmt = (
        select(Flashcard)
        .where(Flashcard.course_id == course_id, visible(user_id))
        .order_by(Flashcard.created_at, Flashcard.id)
    )
    return list(session.scalars(stmt))


def states_of(session: Session, user_id: int, ids: list[int]) -> dict[int, FlashcardState]:
    if not ids:
        return {}
    stmt = select(FlashcardState).where(
        FlashcardState.user_id == user_id, FlashcardState.card_id.in_(ids)
    )
    return {s.card_id: s for s in session.scalars(stmt)}


def get_card(session: Session, user_id: int, card_id: int) -> Flashcard | None:
    """Carte visible par ce compte, dans un cours qu'il peut lire."""
    card = session.get(Flashcard, card_id)
    if card is None or (card.user_id is not None and card.user_id != user_id):
        return None
    if courses.get_course(session, user_id, card.course_id) is None:
        return None
    return card


def can_edit(card: Flashcard, course: Course, user_id: int) -> bool:
    return card.user_id == user_id or (card.user_id is None and is_author(course, user_id))


def memory_of(state: FlashcardState | None) -> rules.CardMemory | None:
    if state is None:
        return None
    return rules.CardMemory(state.interval, state.ease, state.reps, state.lapses, seen=True)


def _utc(moment: datetime) -> datetime:
    """SQLite rend des dates sans fuseau : elles sont en UTC."""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def is_due(state: FlashcardState | None, now: datetime) -> bool:
    return state is None or _utc(state.due_at) <= now


def card_out(
    card: Flashcard,
    state: FlashcardState | None,
    course: Course,
    user_id: int,
    lesson_titles: dict[int, str],
) -> CardOut:
    previews = rules.previews(memory_of(state))
    return CardOut(
        id=card.id,
        course_id=card.course_id,
        lesson_id=card.lesson_id,
        lesson_title=lesson_titles.get(card.lesson_id) if card.lesson_id else None,
        front=card.front,
        back=card.back,
        hint=card.hint,
        notion=card.notion,
        origin="user" if card.origin == "user" else "ai",
        mine=card.user_id is not None,
        editable=can_edit(card, course, user_id),
        status=rules.status_of(memory_of(state)),
        due_at=_utc(state.due_at) if state is not None else None,
        next={g: Delay(minutes=s.minutes, days=s.days) for g, s in previews.items()},
    )


def lesson_titles(course: Course) -> dict[int, str]:
    return {le.id: le.title for le in courses.ordered_lessons(course)}


def written_lessons(course: Course) -> list[Lesson]:
    return [
        le
        for le in courses.ordered_lessons(course)
        if le.kind in CARD_KINDS and le.blocks is not None
    ]


def lessons_without_cards(
    session: Session, course: Course, user_id: int, level_id: int | None = None
) -> list[Lesson]:
    """Leçons écrites qui n'ont encore aucune carte visible par ce compte."""
    covered = {c.lesson_id for c in deck_cards(session, user_id, course.id) if c.lesson_id}
    return [
        le
        for le in written_lessons(course)
        if le.id not in covered and (level_id is None or le.module.level_id == level_id)
    ]


def counts(cards: list[Flashcard], states: dict[int, FlashcardState]) -> DeckCounts:
    found = {"new": 0, "learning": 0, "known": 0}
    for card in cards:
        found[rules.status_of(memory_of(states.get(card.id)))] += 1
    return DeckCounts(**found)


def due_count(cards: list[Flashcard], states: dict[int, FlashcardState], now: datetime) -> int:
    """Cartes déjà vues à revoir maintenant (les nouvelles sont comptées à part)."""
    return sum(1 for c in cards if c.id in states and _utc(states[c.id].due_at) <= now)


def upcoming(
    session: Session, user_id: int, states: list[FlashcardState], days: int = 7
) -> list[DayCount]:
    """Révisions des prochains jours (jour local), sans aujourd'hui."""
    zone = learning.zone_of(session, user_id)
    today = learning.today_of(session, user_id)
    found: dict[str, int] = {}
    for state in states:
        day = _utc(state.due_at).astimezone(zone).date()
        if today < day <= today + timedelta(days=days):
            found[day.isoformat()] = found.get(day.isoformat(), 0) + 1
    return [DayCount(day=d, count=n) for d, n in sorted(found.items())]


def session_cards(
    cards: list[Flashcard], states: dict[int, FlashcardState], now: datetime
) -> list[Flashcard]:
    """Séance : cartes déjà vues à revoir (les plus en retard d'abord), puis des nouvelles."""
    due = sorted(
        (c for c in cards if c.id in states and _utc(states[c.id].due_at) <= now),
        key=lambda c: _utc(states[c.id].due_at),
    )
    new = [c for c in cards if c.id not in states][: rules.NEW_PER_SESSION]
    return due + new


def summary(session: Session, user_id: int, course: Course) -> DeckSummary:
    cards = deck_cards(session, user_id, course.id)
    states = states_of(session, user_id, [c.id for c in cards])
    found = counts(cards, states)
    return DeckSummary(
        course_id=course.id,
        course_title=course.title,
        total=len(cards),
        due=due_count(cards, states, learning.now()),
        new=found.new,
        known=found.known,
    )


def _day_start(session: Session, user_id: int, day: date) -> datetime:
    """Début du jour local `day` (minuit dans le fuseau de l'apprenant)."""
    zone = learning.zone_of(session, user_id)
    return datetime(day.year, day.month, day.day, tzinfo=zone)


def review(
    session: Session, user_id: int, card: Flashcard, grade: rules.Grade
) -> tuple[FlashcardState | None, bool, int]:
    """Réponse à une carte : nouvelle programmation et XP (une fois par carte et par jour).

    Une carte pas encore due (revue en avance) est un simple entraînement, sans effet."""
    now = learning.now()
    state = session.get(FlashcardState, (user_id, card.id))
    if state is not None and _utc(state.due_at) > now + SESSION_TOLERANCE:
        return state, True, 0
    today = learning.today_of(session, user_id)
    zone = learning.zone_of(session, user_id)
    already_today = state is not None and _utc(state.reviewed_at).astimezone(zone).date() == today
    scheduled = rules.schedule(memory_of(state) or rules.CardMemory(), grade)
    if scheduled.minutes:
        due = now + timedelta(minutes=scheduled.minutes)
    else:
        # Toujours en UTC en base (SQLite oublie le fuseau) : comparable en SQL.
        due = _day_start(session, user_id, today + timedelta(days=scheduled.days)).astimezone(UTC)
    if state is None:
        state = FlashcardState(user_id=user_id, card_id=card.id, due_at=now, reviewed_at=now)
        try:
            # Point de reprise : deux réponses presque simultanées à une carte nouvelle (double
            # clic, deux onglets) ; la seconde ne crée pas l'état une deuxième fois.
            with session.begin_nested():
                session.add(state)
        except IntegrityError:
            return session.get(FlashcardState, (user_id, card.id)), True, 0
    memory = scheduled.memory
    state.interval, state.ease = memory.interval, memory.ease
    state.reps, state.lapses = memory.reps, memory.lapses
    state.due_at, state.reviewed_at = due, now
    xp = 0 if already_today else rules.XP_CARD
    if xp:
        learning.add_xp(session, user_id, today, [("card_review", xp)], card.lesson_id)
        learning.award_quests(session, user_id, today)
    session.commit()
    return state, False, xp


def add_card(session: Session, course: Course, user_id: int, body: CardIn) -> Flashcard:
    card = Flashcard(
        course_id=course.id,
        user_id=owner_of_new_cards(course, user_id),
        front=body.front,
        back=body.back,
        hint=body.hint,
        origin="user",
    )
    session.add(card)
    session.commit()
    return card


def due_total(session: Session, user_id: int) -> int:
    """Cartes déjà vues à revoir maintenant, tous cours lisibles confondus (barre du haut).

    Compté en SQL : appelé à chaque page."""
    stmt = (
        select(func.count())
        .select_from(FlashcardState)
        .join(Flashcard, Flashcard.id == FlashcardState.card_id)
        .join(Course, Course.id == Flashcard.course_id)
        .where(
            FlashcardState.user_id == user_id,
            FlashcardState.due_at <= learning.now(),
            visible(user_id),
            courses.readable(user_id),
        )
    )
    return session.scalar(stmt) or 0
