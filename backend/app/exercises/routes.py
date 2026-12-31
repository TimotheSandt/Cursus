"""Routes des exercices : liste d'un cours, dossier de fichiers, discussion avec l'assistant,
avancement, partage à part."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.options import RoleIn
from app.ai.routes import (
    AccountAIDep,
    FactoryDep,
    SettingsDep,
    ai_failure,
    check_use_choice,
    require_provider,
    use_provider,
)
from app.auth.routes import SharerDep, UserDep
from app.courses.routes import get_course_or_404
from app.db import get_session
from app.exercises import assistant, detect, service
from app.models import Course, Exercise, ExerciseFile, ExerciseMessage, User

router = APIRouter(prefix="/api")
SessionDep = Annotated[Session, Depends(get_session)]


def detect_provider(ai: AccountAIDep) -> Provider | None:
    """IA qui range un exercice dans son chapitre : l'économique, sinon la principale ;
    None sans IA (l'exercice reste alors sans chapitre, sans erreur)."""
    return (ai.light or ai.main) if ai is not None else None


DetectDep = Annotated[Provider | None, Depends(detect_provider)]


def _detect_later(
    background: BackgroundTasks,
    factory: Callable[[], Session],
    provider: Provider | None,
    exercise: Exercise,
    user: User,
) -> None:
    """Chapitre de l'exercice détecté en arrière-plan, pour son auteur seulement et tant
    qu'il ne l'a pas choisi à la main."""
    if provider is not None and exercise.user_id == user.id and exercise.module_auto:
        background.add_task(detect.detect_later, factory, provider, exercise.id)


Status = Literal["a_faire", "en_cours", "fait"]
FileRole = Literal["sujet", "travail"]


class ExerciseIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    statement: str = Field(default="", max_length=20_000)
    module_id: int | None = None
    follows_id: int | None = None


class ExercisePatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    statement: str | None = Field(default=None, max_length=20_000)
    module_id: int | None = None
    follows_id: int | None = None


class ExerciseSummary(BaseModel):
    id: int
    course_id: int
    title: str
    statement: str
    module_id: int | None
    # Chapitre détecté par l'IA (vrai) ou choisi à la main (faux).
    module_auto: bool
    follows_id: int | None
    # L'exercice est à ce compte (il peut le modifier) ; sinon il vient de l'auteur du cours.
    mine: bool
    status: Status
    file_count: int
    message_count: int
    created_at: datetime


class FileOut(BaseModel):
    id: int
    role: FileRole
    filename: str
    kind: str
    media_type: str
    size: int
    # Le fichier a un texte lisible (code, PDF…) ; sinon binaire (image, archive…).
    readable: bool
    mine: bool
    created_at: datetime


class MessageOut(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    content: str
    solution: bool
    tools: list[dict[str, object]]
    created_at: datetime


class PersonOut(BaseModel):
    id: int
    email: str


class ExerciseOut(ExerciseSummary):
    files: list[FileOut]
    messages: list[MessageOut]
    # Personnes à qui ce compte montre sa discussion et son travail sur l'exercice.
    shared_with: list[PersonOut]
    # Personnes qui montrent leur travail sur cet exercice à ce compte.
    shared_by: list[PersonOut]


class StatusIn(BaseModel):
    status: Status


class ChatIn(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    # Demande explicite (et confirmée) de la solution complète.
    solve: bool = False
    ai: RoleIn | None = None


class ChatOut(BaseModel):
    question: MessageOut
    answer: MessageOut
    # L'élève a demandé la solution dans son message : l'interface propose de la confirmer.
    offer_solution: bool
    status: Status


class ShareIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)


class SharedWorkOut(BaseModel):
    owner: PersonOut
    status: Status
    files: list[FileOut]
    messages: list[MessageOut]


def _summary(
    exercise: Exercise, user_id: int, files: int, talks: int, status: str
) -> ExerciseSummary:
    return ExerciseSummary(
        id=exercise.id,
        course_id=exercise.course_id,
        title=exercise.title,
        statement=exercise.statement,
        module_id=exercise.module_id,
        module_auto=exercise.module_auto,
        follows_id=exercise.follows_id,
        mine=exercise.user_id == user_id,
        status=status,
        file_count=files,
        message_count=talks,
        created_at=exercise.created_at,
    )


def _file_out(file: ExerciseFile, user_id: int) -> FileOut:
    return FileOut(
        id=file.id,
        role=file.role,
        filename=file.filename,
        kind=file.kind,
        media_type=file.media_type,
        size=file.size,
        readable=file.text is not None,
        mine=file.user_id == user_id,
        created_at=file.created_at,
    )


def _message_out(m: ExerciseMessage) -> MessageOut:
    return MessageOut(
        id=m.id,
        role=m.role,
        content=m.content,
        solution=m.solution,
        tools=m.tools or [],
        created_at=m.created_at,
    )


def _person(user: User) -> PersonOut:
    return PersonOut(id=user.id, email=user.email)


def _exercise_or_404(session: Session, user: User, exercise_id: int) -> tuple[Exercise, Course]:
    found = service.get_exercise(session, user.id, exercise_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Exercice introuvable")
    return found


def _detail(session: Session, exercise: Exercise, course: Course, user: User) -> ExerciseOut:
    files = service.files_of(session, exercise, user.id)
    talk = service.messages(session, exercise.id, user.id)
    summary = _summary(
        exercise, user.id, len(files), len(talk), service.status_of(session, exercise.id, user.id)
    )
    return ExerciseOut(
        **summary.model_dump(),
        files=[_file_out(f, user.id) for f in files],
        messages=[_message_out(m) for m in talk],
        shared_with=[_person(u) for u in service.shared_by_me(session, exercise.id, user.id)],
        shared_by=[_person(u) for u in service.shared_with_me(session, exercise, course, user.id)],
    )


@router.get("/courses/{course_id}/exercises", response_model=list[ExerciseSummary])
def list_exercises(course_id: int, user: UserDep, session: SessionDep) -> list[ExerciseSummary]:
    course = get_course_or_404(session, user, course_id)
    exercises = service.list_for_course(session, course, user.id)
    files, talks, statuses = service.counts(session, [e.id for e in exercises], user.id)
    return [
        _summary(e, user.id, files.get(e.id, 0), talks.get(e.id, 0), statuses.get(e.id, "a_faire"))
        for e in exercises
    ]


@router.post("/courses/{course_id}/exercises", response_model=ExerciseOut, status_code=201)
def create_exercise(
    course_id: int, body: ExerciseIn, user: UserDep, session: SessionDep
) -> ExerciseOut:
    """Tout compte qui a le cours peut y ajouter ses exercices ; ceux de l'auteur du cours
    sont partagés avec ses lecteurs, ceux d'un lecteur restent à lui."""
    course = get_course_or_404(session, user, course_id)
    try:
        exercise = service.create(
            session, course, user.id, body.title, body.statement, body.module_id, body.follows_id
        )
    except service.ExerciseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _detail(session, exercise, course, user)


@router.get("/exercises/{exercise_id}", response_model=ExerciseOut)
def get_exercise(exercise_id: int, user: UserDep, session: SessionDep) -> ExerciseOut:
    exercise, course = _exercise_or_404(session, user, exercise_id)
    return _detail(session, exercise, course, user)


@router.patch("/exercises/{exercise_id}", response_model=ExerciseOut)
def update_exercise(
    exercise_id: int,
    body: ExercisePatch,
    user: UserDep,
    session: SessionDep,
    background: BackgroundTasks,
    factory: FactoryDep,
    detector: DetectDep,
) -> ExerciseOut:
    exercise, course = _exercise_or_404(session, user, exercise_id)
    changes = body.model_dump(exclude_unset=True)
    before = (exercise.title, exercise.statement)
    try:
        service.update(session, exercise, course, user.id, changes)
    except PermissionError as exc:
        raise HTTPException(
            status_code=403, detail="Seul l'auteur de l'exercice le modifie."
        ) from exc
    except service.ExerciseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    # Texte changé, ou chapitre rendu à l'IA : elle (re)cherche le chapitre.
    back_to_ai = "module_id" in changes and exercise.module_id is None
    if (exercise.title, exercise.statement) != before or back_to_ai:
        _detect_later(background, factory, detector, exercise, user)
    return _detail(session, exercise, course, user)


@router.delete("/exercises/{exercise_id}", status_code=204)
def delete_exercise(exercise_id: int, user: UserDep, session: SessionDep) -> Response:
    exercise, _ = _exercise_or_404(session, user, exercise_id)
    if exercise.user_id != user.id:
        raise HTTPException(status_code=403, detail="Seul l'auteur de l'exercice le supprime.")
    session.delete(exercise)
    session.commit()
    return Response(status_code=204)


@router.post("/exercises/{exercise_id}/files", response_model=FileOut, status_code=201)
async def upload_file(
    exercise_id: int,
    file: UploadFile,
    user: UserDep,
    session: SessionDep,
    background: BackgroundTasks,
    factory: FactoryDep,
    detector: DetectDep,
    role: Annotated[FileRole, Form()] = "travail",
) -> FileOut:
    exercise, _ = _exercise_or_404(session, user, exercise_id)
    data = await file.read(service.MAX_FILE_BYTES + 1)
    try:
        added = service.add_file(session, exercise, user.id, role, file.filename or "", data)
    except service.ExerciseError as exc:
        status = 413 if len(data) > service.MAX_FILE_BYTES else 422
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    _detect_later(background, factory, detector, exercise, user)
    return _file_out(added, user.id)


def _readable_file(
    session: Session, user: User, exercise_id: int, file_id: int
) -> tuple[ExerciseFile, Exercise]:
    exercise, course = _exercise_or_404(session, user, exercise_id)
    file = session.get(ExerciseFile, file_id)
    if file is None or file.exercise_id != exercise.id:
        raise HTTPException(status_code=404, detail="Fichier introuvable")
    owners = {user.id} | {u.id for u in service.shared_with_me(session, exercise, course, user.id)}
    subject = file.role == "sujet" and file.user_id == exercise.user_id
    if not subject and not (file.role == "travail" and file.user_id in owners):
        raise HTTPException(status_code=404, detail="Fichier introuvable")
    return file, exercise


@router.get("/exercises/{exercise_id}/files/{file_id}")
def download_file(exercise_id: int, file_id: int, user: UserDep, session: SessionDep) -> Response:
    file, _ = _readable_file(session, user, exercise_id, file_id)
    # Toujours en pièce jointe, jamais affiché par le navigateur (un .html ou .svg déposé
    # ne s'exécute pas sur le domaine de l'application).
    return Response(
        content=file.data,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(file.filename)}",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/exercises/{exercise_id}/files/{file_id}/text")
def file_text(exercise_id: int, file_id: int, user: UserDep, session: SessionDep) -> dict[str, str]:
    """Texte lu dans le fichier, pour l'afficher dans la page (code, données…)."""
    file, _ = _readable_file(session, user, exercise_id, file_id)
    if file.text is None:
        raise HTTPException(status_code=422, detail="Fichier binaire : pas de texte à montrer.")
    return {"filename": file.filename, "kind": file.kind, "text": file.text}


@router.delete("/exercises/{exercise_id}/files/{file_id}", status_code=204)
def delete_file(exercise_id: int, file_id: int, user: UserDep, session: SessionDep) -> Response:
    exercise, _ = _exercise_or_404(session, user, exercise_id)
    file = session.get(ExerciseFile, file_id)
    if file is None or file.exercise_id != exercise.id or file.user_id != user.id:
        raise HTTPException(status_code=404, detail="Fichier introuvable")
    session.delete(file)
    session.commit()
    return Response(status_code=204)


@router.put("/exercises/{exercise_id}/status", response_model=ExerciseOut)
def set_status(exercise_id: int, body: StatusIn, user: UserDep, session: SessionDep) -> ExerciseOut:
    exercise, course = _exercise_or_404(session, user, exercise_id)
    service.set_status(session, exercise, user.id, body.status)
    return _detail(session, exercise, course, user)


@router.post("/exercises/{exercise_id}/chat", response_model=ChatOut)
async def chat(
    exercise_id: int,
    body: ChatIn,
    user: UserDep,
    session: SessionDep,
    settings: SettingsDep,
    factory: FactoryDep,
    main: Annotated[Provider, Depends(require_provider)],
    background: BackgroundTasks,
    detector: DetectDep,
) -> ChatOut:
    exercise, course = _exercise_or_404(session, user, exercise_id)
    choice = check_use_choice(body.ai, session, settings, user) if body.ai is not None else None
    provider = use_provider(main, ("assistant",), choice, session, settings, user, factory)
    history = service.messages(session, exercise.id, user.id)
    try:
        outcome = await assistant.reply(
            session, provider, exercise, course, user.id, history, body.content, body.solve
        )
    except AIError as exc:
        raise ai_failure(exc, provider, user, "assistant d'exercice") from exc
    question = ExerciseMessage(
        exercise_id=exercise.id,
        user_id=user.id,
        role="user",
        content=body.content,
        solution=body.solve,
        tools=[],
    )
    answer = ExerciseMessage(
        exercise_id=exercise.id,
        user_id=user.id,
        role="assistant",
        content=outcome.answer,
        solution=outcome.solution,
        tools=outcome.tools,
    )
    session.add_all([question, answer])
    service.touch(session, exercise, user.id, started=True)
    session.commit()
    if exercise.module_id is None:
        # Exercice créé avec son seul nom : la discussion dit souvent de quoi il parle.
        _detect_later(background, factory, detector, exercise, user)
    return ChatOut(
        question=_message_out(question),
        answer=_message_out(answer),
        offer_solution=outcome.offer_solution,
        status=service.status_of(session, exercise.id, user.id),
    )


@router.delete("/exercises/{exercise_id}/messages", status_code=204)
def clear_chat(exercise_id: int, user: UserDep, session: SessionDep) -> Response:
    exercise, _ = _exercise_or_404(session, user, exercise_id)
    service.clear_messages(session, exercise.id, user.id)
    return Response(status_code=204)


@router.post("/exercises/{exercise_id}/shares", response_model=ExerciseOut)
def share(exercise_id: int, body: ShareIn, user: SharerDep, session: SessionDep) -> ExerciseOut:
    """Montre sa discussion, son travail et son avancement sur cet exercice à une personne
    qui a déjà le cours (le partage du cours ne les montre jamais)."""
    exercise, course = _exercise_or_404(session, user, exercise_id)
    try:
        service.share(session, exercise, course, user.id, body.email)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except service.ExerciseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _detail(session, exercise, course, user)


@router.delete("/exercises/{exercise_id}/shares/{user_id}", response_model=ExerciseOut)
def unshare(exercise_id: int, user_id: int, user: UserDep, session: SessionDep) -> ExerciseOut:
    exercise, course = _exercise_or_404(session, user, exercise_id)
    service.unshare(session, exercise.id, user.id, user_id)
    return _detail(session, exercise, course, user)


@router.get("/exercises/{exercise_id}/shared/{owner_id}", response_model=SharedWorkOut)
def shared_work(
    exercise_id: int, owner_id: int, user: UserDep, session: SessionDep
) -> SharedWorkOut:
    """Travail qu'un autre compte m'a partagé sur cet exercice (lecture seule)."""
    exercise, course = _exercise_or_404(session, user, exercise_id)
    owner = next(
        (u for u in service.shared_with_me(session, exercise, course, user.id) if u.id == owner_id),
        None,
    )
    if owner is None:
        raise HTTPException(status_code=404, detail="Rien de partagé")
    return SharedWorkOut(
        owner=_person(owner),
        status=service.status_of(session, exercise.id, owner.id),
        files=[_file_out(f, user.id) for f in service.files_of(session, exercise, owner.id)],
        messages=[_message_out(m) for m in service.messages(session, exercise.id, owner.id)],
    )
