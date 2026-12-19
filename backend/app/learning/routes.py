"""Routes des mécaniques d'apprentissage : statistiques, réglages, carnet d'erreurs."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.routes import UserDep
from app.cards import service as cards
from app.courses import service as courses
from app.courses.classify import clean_discipline
from app.db import get_session
from app.learning import knowledge_map, service, timezones
from app.learning.schemas import (
    ClassificationIn,
    KnowledgeMap,
    LearnerSettingsIO,
    LearningStats,
    MistakeBook,
    MistakeReviewIn,
    MistakeReviewOut,
    TimezoneMatch,
)

router = APIRouter(prefix="/api")

SessionDep = Annotated[Session, Depends(get_session)]


@router.get("/learning", response_model=LearningStats)
def get_stats(user: UserDep, session: SessionDep) -> LearningStats:
    stats = service.learning_stats(session, user.id)
    return stats.model_copy(update={"cards_due": cards.due_total(session, user.id)})


@router.get("/learning/badges", response_model=LearningStats)
def get_badges(user: UserDep, session: SessionDep) -> LearningStats:
    """Comme /learning, avec les badges mérités recalculés et les notions maîtrisées."""
    stats = service.learning_stats(session, user.id, full=True)
    return stats.model_copy(update={"cards_due": cards.due_total(session, user.id)})


@router.get("/learning/settings", response_model=LearnerSettingsIO)
def get_learner_settings(user: UserDep, session: SessionDep) -> LearnerSettingsIO:
    found = service.settings_of(session, user.id)
    return LearnerSettingsIO(daily_goal=found.daily_goal, timezone=found.timezone)


@router.put("/learning/settings", response_model=LearnerSettingsIO)
def put_learner_settings(
    body: LearnerSettingsIO, user: UserDep, session: SessionDep
) -> LearnerSettingsIO:
    if not service.valid_timezone(body.timezone):
        raise HTTPException(status_code=422, detail="Fuseau horaire inconnu")
    service.save_settings(session, user.id, body.daily_goal, body.timezone)
    return body


@router.get("/learning/timezones", response_model=list[TimezoneMatch])
def search_timezones(user: UserDep, q: str = "") -> list[TimezoneMatch]:
    """Fuseau par ville : « Chicoutimi » donne America/Toronto, même heure que Montréal."""
    return [TimezoneMatch(**vars(m)) for m in timezones.search(q[:80])]


@router.get("/mistakes", response_model=MistakeBook)
def get_mistakes(user: UserDep, session: SessionDep, course_id: int | None = None) -> MistakeBook:
    return service.mistake_book(session, user.id, course_id)


@router.post("/mistakes/{mistake_id}/review", response_model=MistakeReviewOut)
def review_mistake(
    mistake_id: int, body: MistakeReviewIn, user: UserDep, session: SessionDep
) -> MistakeReviewOut:
    mistake = service.get_mistake(session, user.id, mistake_id)
    if mistake is None:
        raise HTTPException(status_code=404, detail="Erreur introuvable")
    practice, reward = service.review(session, user.id, mistake, body.correct, body.given)
    today = service.today_of(session, user.id)
    return MistakeReviewOut(
        mistake=service.mistake_out(mistake, today), practice=practice, reward=reward
    )


@router.get("/map", response_model=KnowledgeMap)
def get_map(user: UserDep, session: SessionDep) -> KnowledgeMap:
    return knowledge_map.knowledge_map(session, user.id)


@router.put("/courses/{course_id}/classification", response_model=ClassificationIn)
def classify_course(
    course_id: int, body: ClassificationIn, user: UserDep, session: SessionDep
) -> ClassificationIn:
    """L'auteur range son cours sur la carte du savoir (domaine et discipline)."""
    course = courses.get_course(session, user.id, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Cours introuvable")
    if course.user_id != user.id:
        raise HTTPException(status_code=403, detail="Seul l'auteur du cours peut faire ça.")
    discipline = clean_discipline(body.discipline)
    if discipline is None:
        raise HTTPException(status_code=422, detail="Discipline vide")
    course.domain = body.domain
    course.discipline = discipline
    session.commit()
    return ClassificationIn(domain=body.domain, discipline=discipline)
