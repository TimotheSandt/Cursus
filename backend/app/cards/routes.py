"""Routes des cartes de mémorisation : paquets, séances, révisions, cartes ajoutées."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.ai.base import Provider
from app.ai.routes import AccountAIDep
from app.auth.routes import UserDep
from app.cards import generate, rules, service
from app.cards.schemas import CardIn, CardOut, DeckOut, DecksOut, ReviewIn, ReviewOut, SessionOut
from app.courses import service as courses
from app.db import get_session, get_session_factory
from app.learning import service as learning
from app.models import Course, User

router = APIRouter(prefix="/api")

SessionDep = Annotated[Session, Depends(get_session)]
FactoryDep = Annotated[Callable[[], Session], Depends(get_session_factory)]


def cards_provider(ai: AccountAIDep) -> Provider:
    """IA des cartes : l'économique, sinon la principale."""
    if ai is None:
        raise HTTPException(
            status_code=503,
            detail="Aucun fournisseur d'IA configuré : ajoute-en un dans Réglages.",
        )
    return ai.light or ai.main


def _course_or_404(session: Session, user: User, course_id: int) -> Course:
    course = courses.get_course(session, user.id, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Cours introuvable")
    return course


def _check_follows(session: Session, user: User, course: Course) -> None:
    """Écrire des cartes demande de suivre le cours (comme l'interface, qui cache le paquet
    d'un cours public non suivi)."""
    if courses.role(session, course, user.id) == "visitor":
        raise HTTPException(
            status_code=403, detail="Ajoute d'abord ce cours à tes cours pour en faire des cartes."
        )


def _card_out(session: Session, user: User, card_id: int) -> CardOut:
    card = service.get_card(session, user.id, card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Carte introuvable")
    course = _course_or_404(session, user, card.course_id)
    state = service.states_of(session, user.id, [card.id]).get(card.id)
    return service.card_out(card, state, course, user.id, service.lesson_titles(course))


def deck(session: Session, user: User, course: Course) -> DeckOut:
    cards = service.deck_cards(session, user.id, course.id)
    states = service.states_of(session, user.id, [c.id for c in cards])
    titles = service.lesson_titles(course)
    now = learning.now()
    found = service.counts(cards, states)
    key = generate.job_key(course, user.id)
    return DeckOut(
        course_id=course.id,
        course_title=course.title,
        role=courses.role(session, course, user.id),
        cards=[service.card_out(c, states.get(c.id), course, user.id, titles) for c in cards],
        counts=found,
        due=service.due_count(cards, states, now),
        new_in_session=min(found.new, rules.NEW_PER_SESSION),
        upcoming=service.upcoming(session, user.id, list(states.values())),
        lessons_written=len(service.written_lessons(course)),
        lessons_without_cards=len(service.lessons_without_cards(session, course, user.id)),
        generating=key in generate.jobs.running,
        error=generate.jobs.errors.get(key),
    )


@router.get("/cards", response_model=DecksOut)
def list_decks(user: UserDep, session: SessionDep) -> DecksOut:
    """Paquets des cours du compte (les siens et ceux qu'il suit) qui ont des cartes."""
    decks = [service.summary(session, user.id, c) for c in courses.list_courses(session, user.id)]
    decks = [d for d in decks if d.total]
    return DecksOut(decks=decks, due=sum(d.due for d in decks))


@router.get("/courses/{course_id}/cards", response_model=DeckOut)
def get_deck(course_id: int, user: UserDep, session: SessionDep) -> DeckOut:
    return deck(session, user, _course_or_404(session, user, course_id))


@router.get("/courses/{course_id}/cards/session", response_model=SessionOut)
def get_session_cards(course_id: int, user: UserDep, session: SessionDep) -> SessionOut:
    course = _course_or_404(session, user, course_id)
    cards = service.deck_cards(session, user.id, course.id)
    states = service.states_of(session, user.id, [c.id for c in cards])
    titles = service.lesson_titles(course)
    chosen = service.session_cards(cards, states, learning.now())
    return SessionOut(
        cards=[service.card_out(c, states.get(c.id), course, user.id, titles) for c in chosen]
    )


@router.post("/courses/{course_id}/cards/generate", response_model=DeckOut, status_code=202)
def generate_cards(
    course_id: int,
    user: UserDep,
    session: SessionDep,
    factory: FactoryDep,
    background: BackgroundTasks,
    provider: Annotated[Provider, Depends(cards_provider)],
    level_id: int | None = None,
) -> DeckOut:
    """Cartes des leçons écrites qui n'en ont pas encore (d'un niveau, si `level_id`)."""
    course = _course_or_404(session, user, course_id)
    _check_follows(session, user, course)
    key = generate.job_key(course, user.id)
    if key in generate.jobs.running:
        raise HTTPException(status_code=409, detail="Les cartes sont déjà en cours d'écriture.")
    if not service.lessons_without_cards(session, course, user.id, level_id):
        raise HTTPException(
            status_code=409,
            detail="Toutes les leçons écrites ont déjà leurs cartes.",
        )
    generate.jobs.running.add(key)
    generate.jobs.errors.pop(key, None)
    background.add_task(generate.run, factory, provider, course.id, user.id, level_id, key)
    return deck(session, user, course)


@router.post("/courses/{course_id}/cards", response_model=CardOut, status_code=201)
def add_card(course_id: int, body: CardIn, user: UserDep, session: SessionDep) -> CardOut:
    """Carte ajoutée à la main : au cours pour l'auteur, personnelle pour un lecteur."""
    course = _course_or_404(session, user, course_id)
    _check_follows(session, user, course)
    card = service.add_card(session, course, user.id, body)
    return service.card_out(card, None, course, user.id, {})


@router.put("/cards/{card_id}", response_model=CardOut)
def edit_card(card_id: int, body: CardIn, user: UserDep, session: SessionDep) -> CardOut:
    card = service.get_card(session, user.id, card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Carte introuvable")
    course = _course_or_404(session, user, card.course_id)
    if not service.can_edit(card, course, user.id):
        raise HTTPException(status_code=403, detail="Seul l'auteur du cours peut la modifier.")
    card.front, card.back, card.hint = body.front, body.back, body.hint
    session.commit()
    return _card_out(session, user, card.id)


@router.delete("/cards/{card_id}", status_code=204)
def delete_card(card_id: int, user: UserDep, session: SessionDep) -> Response:
    card = service.get_card(session, user.id, card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Carte introuvable")
    course = _course_or_404(session, user, card.course_id)
    if not service.can_edit(card, course, user.id):
        raise HTTPException(status_code=403, detail="Seul l'auteur du cours peut la supprimer.")
    session.delete(card)
    session.commit()
    return Response(status_code=204)


@router.post("/cards/{card_id}/review", response_model=ReviewOut)
def review_card(card_id: int, body: ReviewIn, user: UserDep, session: SessionDep) -> ReviewOut:
    card = service.get_card(session, user.id, card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Carte introuvable")
    _, practice, xp = service.review(session, user.id, card, body.grade)
    return ReviewOut(card=_card_out(session, user, card.id), practice=practice, xp=xp)
