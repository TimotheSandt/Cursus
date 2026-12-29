"""Routes du profil : mémoire du compte, suggestions, confiance, leçons adaptées."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.base import Provider
from app.ai.roles import AISet
from app.ai.routes import course_ai, require_ai, require_provider
from app.auth.routes import UserDep
from app.config import Settings, get_settings
from app.courses import service as courses
from app.db import get_session, get_session_factory
from app.models import Lesson, LessonAdaptation, MemoryNote, Suggestion, User
from app.profile import apply, memory, service
from app.profile.jobs import jobs, run_adaptation, run_apply, run_review
from app.profile.schemas import AdaptationOut

router = APIRouter(prefix="/api")

SessionDep = Annotated[Session, Depends(get_session)]
ProviderDep = Annotated[Provider, Depends(require_provider)]
AIDep = Annotated[AISet, Depends(require_ai)]


def _reviewer(ai: AISet) -> Provider:
    """IA qui relit les suggestions : l'IA de revue du compte, sinon son IA principale."""
    return ai.review or ai.main


SettingsDep = Annotated[Settings, Depends(get_settings)]
FactoryDep = Annotated[Callable[[], Session], Depends(get_session_factory)]

INTERRUPTED = "Interrompu (redémarrage du serveur) : relance."


# --- Schémas -----------------------------------------------------------------------------------


class NoteIn(BaseModel):
    kind: Literal["preference", "skill", "difficulty"]
    text: str = Field(min_length=2, max_length=600)
    domain: str | None = Field(default=None, max_length=100)


class NoteOut(BaseModel):
    id: int
    kind: str
    domain: str | None
    text: str
    source: str
    created_at: datetime


class SuggestionIn(BaseModel):
    kind: Literal["content", "pedagogy"]
    text: str = Field(min_length=5, max_length=2000)
    lesson_id: int | None = None
    course_id: int | None = None


class SuggestionOut(BaseModel):
    id: int
    kind: str
    text: str
    course_id: int | None
    lesson_id: int | None
    domain: str | None
    # pending : relecture en cours ; failed : relecture ratée ou interrompue (voir reason).
    status: str
    reason: str | None
    created_at: datetime
    # Mise à jour de la leçon : running, applied, unchanged (rien à changer), failed, ou None.
    apply_status: str | None = None
    # Ce qui a changé dans la leçon, ou l'erreur.
    apply_note: str | None = None
    # Acceptée, sur une leçon que ce compte peut modifier (sinon : retenue seulement).
    can_apply: bool = False


class TrustOut(BaseModel):
    domain: str | None
    score: float
    reviewed: int
    accepted: int


class TestOut(BaseModel):
    title: str
    percent: int
    passed: bool


class CourseStatsOut(BaseModel):
    course_id: int
    title: str
    topic: str
    level: str
    level_end: str
    role: str
    lessons_done: int
    lessons_total: int
    tests: list[TestOut]


class ProfileOut(BaseModel):
    notes: list[NoteOut]
    courses: list[CourseStatsOut]
    trust: list[TrustOut]
    trust_overall: TrustOut
    suggestions: list[SuggestionOut]


class AdaptIn(BaseModel):
    request: str = Field(default="", max_length=1000)


# --- Conversions -------------------------------------------------------------------------------


def note_out(note: MemoryNote) -> NoteOut:
    return NoteOut(
        id=note.id,
        kind=note.kind,
        domain=note.domain,
        text=note.text,
        source=note.source,
        created_at=note.created_at,
    )


def suggestion_out(session: Session, s: Suggestion) -> SuggestionOut:
    status, reason = s.status, s.reason
    if status == "pending" and s.id not in jobs.reviews:
        status, reason = "failed", INTERRUPTED
    apply_status, apply_note = s.apply_status, s.apply_note
    if apply_status == "running" and s.id not in jobs.reviews:
        apply_status, apply_note = "failed", INTERRUPTED
    return SuggestionOut(
        id=s.id,
        kind=s.kind,
        text=s.text,
        course_id=s.course_id,
        lesson_id=s.lesson_id,
        domain=s.domain,
        status=status,
        reason=reason,
        created_at=s.created_at,
        apply_status=apply_status,
        apply_note=apply_note,
        can_apply=apply.can_apply(session, s),
    )


def _trust_out(t: service.Trust) -> TrustOut:
    return TrustOut(
        domain=t.domain, score=round(t.score, 3), reviewed=t.reviewed, accepted=t.accepted
    )


def adaptation_out(user_id: int, found: LessonAdaptation | None) -> AdaptationOut | None:
    """État de la version adaptée d'une leçon pour ce compte (None s'il n'en a pas demandé)."""
    if found is None:
        return None
    running = (user_id, found.lesson_id) in jobs.adaptations
    if running:
        status: Literal["running", "ready", "failed"] = "running"
    elif found.blocks is not None and found.error is None:
        status = "ready"
    else:
        status = "failed"
    error = found.error or (INTERRUPTED if status == "failed" else None)
    return AdaptationOut(
        status=status,
        request=found.request,
        error=error,
        blocks=found.blocks if not running else None,
        generated_at=found.generated_at,
    )


# --- Profil et mémoire -------------------------------------------------------------------------


@router.get("/profile", response_model=ProfileOut)
def get_profile(user: UserDep, session: SessionDep) -> ProfileOut:
    stats = service.course_stats(session, user.id)
    return ProfileOut(
        notes=[note_out(n) for n in memory.notes(session, user.id)],
        courses=[
            CourseStatsOut(
                course_id=s.course_id,
                title=s.title,
                topic=s.topic,
                level=s.level,
                level_end=s.level_end,
                role=s.role,
                lessons_done=s.lessons_done,
                lessons_total=s.lessons_total,
                tests=[TestOut(title=t.title, percent=t.percent, passed=t.passed) for t in s.tests],
            )
            for s in stats
        ],
        trust=[_trust_out(t) for t in service.trust_by_domain(session, user.id)],
        trust_overall=_trust_out(service.trust(session, user.id)),
        suggestions=[suggestion_out(session, s) for s in service.suggestions_of(session, user.id)],
    )


@router.post("/profile/notes", response_model=NoteOut, status_code=201)
def add_note(body: NoteIn, user: UserDep, session: SessionDep) -> NoteOut:
    return note_out(service.add_note(session, user.id, body.kind, body.text, "user", body.domain))


@router.delete("/profile/notes/{note_id}", status_code=204)
def delete_note(note_id: int, user: UserDep, session: SessionDep) -> Response:
    note = session.get(MemoryNote, note_id)
    if note is None or note.user_id != user.id:
        raise HTTPException(status_code=404, detail="Note introuvable")
    session.delete(note)
    session.commit()
    return Response(status_code=204)


def _admin(user: UserDep) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Réservé à l'administrateur.")
    return user


AdminDep = Annotated[User, Depends(_admin)]


@router.get("/memory/global", response_model=list[NoteOut])
def global_memory(_: AdminDep, session: SessionDep) -> list[NoteOut]:
    """Mémoire commune à tous les comptes (vue de l'administrateur, qui peut la nettoyer)."""
    return [note_out(n) for n in memory.notes(session, None)]


@router.delete("/memory/global/{note_id}", status_code=204)
def delete_global_note(note_id: int, _: AdminDep, session: SessionDep) -> Response:
    note = session.get(MemoryNote, note_id)
    if note is None or note.user_id is not None:
        raise HTTPException(status_code=404, detail="Note introuvable")
    session.delete(note)
    session.commit()
    return Response(status_code=204)


# --- Suggestions -------------------------------------------------------------------------------


def _checked_suggestion(body: SuggestionIn, user: UserDep, session: SessionDep) -> SuggestionIn:
    """Vérifie l'accès au cours ou à la leçon AVANT de chercher l'IA du compte."""
    if body.lesson_id is not None and courses.get_lesson(session, user.id, body.lesson_id) is None:
        raise HTTPException(status_code=404, detail="Leçon introuvable")
    if body.course_id is not None and courses.get_course(session, user.id, body.course_id) is None:
        raise HTTPException(status_code=404, detail="Cours introuvable")
    return body


def _writer(
    session: Session,
    suggestion: Suggestion,
    ai: AISet,
    settings: Settings,
    user: User,
    factory: Callable[[], Session],
) -> AISet | None:
    """IA qui appliquera la suggestion à sa leçon (celles du cours) ; None si ce compte ne peut
    pas modifier la leçon : la suggestion est alors seulement retenue."""
    lesson = apply.target(session, suggestion)
    if lesson is None:
        return None
    return course_ai(ai, lesson.module.course.ai_options, session, settings, user, factory)


def suggestion_updating(session: Session, user_id: int, lesson_id: int) -> bool:
    """Une suggestion acceptée de ce compte est en train de modifier cette leçon."""
    return bool(jobs.reviews) and any(
        s.apply_status == "running" and s.id in jobs.reviews
        for s in service.suggestions_of(session, user_id, lesson_id)
    )


@router.post("/suggestions", response_model=SuggestionOut, status_code=202)
def create_suggestion(
    body: Annotated[SuggestionIn, Depends(_checked_suggestion)],
    user: UserDep,
    session: SessionDep,
    ai: AIDep,
    settings: SettingsDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> SuggestionOut:
    """Enregistre la suggestion et la fait relire par l'IA en arrière-plan."""
    lesson = courses.get_lesson(session, user.id, body.lesson_id) if body.lesson_id else None
    course = (
        lesson.module.course
        if lesson
        else courses.get_course(session, user.id, body.course_id)
        if body.course_id
        else None
    )
    suggestion = service.new_suggestion(session, user.id, body.kind, body.text, lesson, course)
    writer = _writer(session, suggestion, ai, settings, user, factory)
    jobs.reviews.add(suggestion.id)
    background.add_task(run_review, factory, _reviewer(ai), suggestion.id, user.id, writer)
    return suggestion_out(session, suggestion)


@router.get("/suggestions", response_model=list[SuggestionOut])
def list_suggestions(
    user: UserDep, session: SessionDep, lesson_id: int | None = None
) -> list[SuggestionOut]:
    return [suggestion_out(session, s) for s in service.suggestions_of(session, user.id, lesson_id)]


def _own_suggestion(suggestion_id: int, user: UserDep, session: SessionDep) -> Suggestion:
    found = session.get(Suggestion, suggestion_id)
    if found is None or found.user_id != user.id:
        raise HTTPException(status_code=404, detail="Suggestion introuvable")
    return found


@router.post("/suggestions/{suggestion_id}/review", response_model=SuggestionOut, status_code=202)
def retry_review(
    suggestion: Annotated[Suggestion, Depends(_own_suggestion)],
    user: UserDep,
    session: SessionDep,
    ai: AIDep,
    settings: SettingsDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> SuggestionOut:
    """Relance une relecture ratée ou interrompue."""
    if suggestion.id in jobs.reviews:
        raise HTTPException(status_code=409, detail="La relecture est déjà en cours.")
    if suggestion.status not in ("pending", "failed"):
        raise HTTPException(status_code=409, detail="Cette suggestion a déjà été relue.")
    writer = _writer(session, suggestion, ai, settings, user, factory)
    if not jobs.claim(suggestion.id):
        raise HTTPException(status_code=409, detail="La relecture est déjà en cours.")
    try:
        suggestion.status, suggestion.reason = "pending", None
        session.commit()
    except Exception:
        jobs.reviews.discard(suggestion.id)
        raise
    background.add_task(run_review, factory, _reviewer(ai), suggestion.id, user.id, writer)
    return suggestion_out(session, suggestion)


def _applicable(
    suggestion: Annotated[Suggestion, Depends(_own_suggestion)], session: SessionDep
) -> Suggestion:
    """Suggestion acceptée sur une leçon modifiable (vérifié avant de chercher l'IA)."""
    if suggestion.id in jobs.reviews:
        raise HTTPException(status_code=409, detail="La mise à jour est déjà en cours.")
    if not apply.can_apply(session, suggestion):
        raise HTTPException(
            status_code=409, detail="Cette suggestion ne peut pas modifier de leçon."
        )
    if suggestion.apply_status in ("applied", "unchanged"):
        raise HTTPException(status_code=409, detail="Cette suggestion a déjà été appliquée.")
    return suggestion


@router.post("/suggestions/{suggestion_id}/apply", response_model=SuggestionOut, status_code=202)
def apply_suggestion(
    suggestion: Annotated[Suggestion, Depends(_applicable)],
    user: UserDep,
    session: SessionDep,
    ai: AIDep,
    settings: SettingsDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> SuggestionOut:
    """Met à jour la leçon d'après une suggestion déjà acceptée (acceptée avant que ce soit
    automatique, ou mise à jour échouée), en arrière-plan."""
    writer = _writer(session, suggestion, ai, settings, user, factory)
    if writer is None:
        raise HTTPException(
            status_code=409, detail="Cette suggestion ne peut pas modifier de leçon."
        )
    if not jobs.claim(suggestion.id):
        raise HTTPException(status_code=409, detail="La mise à jour est déjà en cours.")
    try:
        suggestion.apply_status, suggestion.apply_note = "running", None
        session.commit()
    except Exception:
        jobs.reviews.discard(suggestion.id)
        raise
    background.add_task(run_apply, factory, writer, suggestion.id, user.id)
    return suggestion_out(session, suggestion)


@router.delete("/suggestions/{suggestion_id}", status_code=204)
def delete_suggestion(
    suggestion: Annotated[Suggestion, Depends(_own_suggestion)], session: SessionDep
) -> Response:
    """Retire la suggestion de l'historique (les notes déjà retenues restent)."""
    if suggestion.id in jobs.reviews:
        raise HTTPException(status_code=409, detail="La relecture est en cours.")
    session.delete(suggestion)
    session.commit()
    return Response(status_code=204)


# --- Leçon adaptée -----------------------------------------------------------------------------


def _adaptable(lesson_id: int, user: UserDep, session: SessionDep) -> Lesson:
    """Leçon que le compte peut lire, déjà écrite (vérifié avant de chercher son IA)."""
    lesson = courses.get_lesson(session, user.id, lesson_id)
    if lesson is None:
        raise HTTPException(status_code=404, detail="Leçon introuvable")
    if lesson.kind != "lesson":
        raise HTTPException(
            status_code=422, detail="Seules les leçons s'adaptent (pas les tests ni l'examen)."
        )
    if lesson.blocks is None:
        raise HTTPException(status_code=409, detail="La leçon n'a pas encore été écrite.")
    return lesson


@router.post("/lessons/{lesson_id}/adapt", response_model=AdaptationOut, status_code=202)
def adapt_lesson(
    body: AdaptIn,
    lesson: Annotated[Lesson, Depends(_adaptable)],
    user: UserDep,
    session: SessionDep,
    provider: ProviderDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> AdaptationOut:
    """Réécrit la leçon pour ce compte (ses préférences, son niveau, sa demande), avec son IA.
    La leçon d'origine ne change pas, ni pour lui ni pour les autres lecteurs."""
    key = (user.id, lesson.id)
    if key in jobs.adaptations:
        raise HTTPException(status_code=409, detail="L'adaptation est déjà en cours.")
    found = service.start_adaptation(session, user.id, lesson, body.request)
    jobs.adaptations.add(key)
    background.add_task(run_adaptation, factory, provider, user.id, lesson.id)
    out = adaptation_out(user.id, found)
    assert out is not None
    return out


@router.delete("/lessons/{lesson_id}/adapt", status_code=204)
def delete_adaptation(lesson_id: int, user: UserDep, session: SessionDep) -> Response:
    """Revient à la leçon d'origine."""
    if courses.get_lesson(session, user.id, lesson_id) is None:
        raise HTTPException(status_code=404, detail="Leçon introuvable")
    if (user.id, lesson_id) in jobs.adaptations:
        raise HTTPException(status_code=409, detail="L'adaptation est en cours.")
    found = service.adaptation_of(session, user.id, lesson_id)
    if found is not None:
        session.delete(found)
        session.commit()
    return Response(status_code=204)
