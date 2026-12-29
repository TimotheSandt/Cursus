"""Exercices, dossiers de fichiers, avancement, discussions et partage à part.

Qui voit quoi :
- un exercice de l'auteur du cours est vu par ceux qui ont reçu le cours (lien ou compte) :
  son énoncé et les fichiers du sujet, jamais la discussion, le travail ni l'avancement de
  l'auteur ;
- un exercice ajouté par un lecteur n'est vu que par lui ;
- chacun a sa discussion avec l'assistant, ses fichiers de travail et son avancement ;
- partager un exercice « à part » montre sa discussion, son travail et son avancement à une
  personne qui a déjà accès au cours.
"""

import mimetypes
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.courses.service import get_course
from app.documents.extract import ExtractionError, decode_text, extension, extract_pages
from app.models import (
    Course,
    CourseReader,
    Exercise,
    ExerciseFile,
    ExerciseMessage,
    ExerciseShare,
    ExerciseWork,
    Module,
    User,
)

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_FILES = 40  # par compte et par exercice
MAX_TEXT = 400_000  # caractères de texte gardés par fichier
STATUSES = ("a_faire", "en_cours", "fait")
ROLES = ("sujet", "travail")
# Lecteurs qui ont reçu le cours (pas ceux qui l'ont trouvé dans le catalogue public).
SHARED_VIA = ("account", "link", "author")


class ExerciseError(ValueError):
    """Demande refusée ; le message est montré à l'élève."""


def _now() -> datetime:
    return datetime.now(UTC)


def is_member(session: Session, course: Course, user_id: int) -> bool:
    """Le compte a-t-il reçu ce cours (auteur, ou lecteur par lien ou par compte) ?"""
    if course.user_id == user_id:
        return True
    reader = session.get(CourseReader, (course.id, user_id))
    return reader is not None and reader.via in SHARED_VIA


def visible(session: Session, exercise: Exercise, course: Course, user_id: int) -> bool:
    if exercise.user_id == user_id:
        return True
    return exercise.user_id == course.user_id and is_member(session, course, user_id)


def get_exercise(
    session: Session, user_id: int, exercise_id: int
) -> tuple[Exercise, Course] | None:
    exercise = session.get(Exercise, exercise_id)
    if exercise is None:
        return None
    course = get_course(session, user_id, exercise.course_id)
    if course is None or not visible(session, exercise, course, user_id):
        return None
    return exercise, course


def list_for_course(session: Session, course: Course, user_id: int) -> list[Exercise]:
    """Exercices du cours visibles par ce compte, dans l'ordre de création."""
    authors = [user_id]
    if (
        course.user_id is not None
        and course.user_id != user_id
        and is_member(session, course, user_id)
    ):
        authors.append(course.user_id)
    stmt = (
        select(Exercise)
        .where(Exercise.course_id == course.id, Exercise.user_id.in_(authors))
        .order_by(Exercise.created_at, Exercise.id)
    )
    return list(session.scalars(stmt))


def _check_links(
    session: Session,
    course: Course,
    user_id: int,
    module_id: int | None,
    follows_id: int | None,
    exercise_id: int | None = None,
) -> None:
    if module_id is not None:
        module = session.get(Module, module_id)
        if module is None or module.course_id != course.id:
            raise ExerciseError("Ce chapitre n'est pas dans le cours.")
    if follows_id is not None:
        if follows_id == exercise_id:
            raise ExerciseError("Un exercice ne peut pas être la suite de lui-même.")
        found = get_exercise(session, user_id, follows_id)
        if found is None or found[0].course_id != course.id:
            raise ExerciseError("L'exercice précédent n'est pas dans ce cours.")
        # Pas de boucle : on remonte la chaîne des « suite de ».
        seen = {follows_id}
        current = found[0]
        while current.follows_id is not None:
            if current.follows_id == exercise_id or current.follows_id in seen:
                raise ExerciseError("Ces exercices se suivraient en boucle.")
            seen.add(current.follows_id)
            parent = session.get(Exercise, current.follows_id)
            if parent is None:
                break
            current = parent


def create(
    session: Session,
    course: Course,
    user_id: int,
    title: str,
    statement: str,
    module_id: int | None,
    follows_id: int | None,
) -> Exercise:
    _check_links(session, course, user_id, module_id, follows_id)
    exercise = Exercise(
        course_id=course.id,
        user_id=user_id,
        title=title.strip(),
        statement=statement.strip(),
        module_id=module_id,
        module_auto=module_id is None,
        follows_id=follows_id,
    )
    session.add(exercise)
    session.commit()
    return exercise


def update(
    session: Session,
    exercise: Exercise,
    course: Course,
    user_id: int,
    changes: dict[str, object],
) -> Exercise:
    if exercise.user_id != user_id:
        raise PermissionError
    module_id = changes.get("module_id", exercise.module_id)
    follows_id = changes.get("follows_id", exercise.follows_id)
    assert module_id is None or isinstance(module_id, int)
    assert follows_id is None or isinstance(follows_id, int)
    _check_links(session, course, user_id, module_id, follows_id, exercise.id)
    # Une clé envoyée à null : titre inchangé, énoncé vidé (jamais le texte « None »).
    if isinstance(title := changes.get("title"), str) and title.strip():
        exercise.title = title.strip()
    if "statement" in changes:
        statement = changes["statement"]
        exercise.statement = statement.strip() if isinstance(statement, str) else ""
    if "module_id" in changes:
        # Choisi (ou retiré) à la main : l'IA ne le change plus. Sans chapitre, elle reprend.
        exercise.module_auto = module_id is None
    exercise.module_id = module_id
    exercise.follows_id = follows_id
    session.commit()
    return exercise


# --- Fichiers ---------------------------------------------------------------------------------


def file_text(filename: str, data: bytes) -> str | None:
    """Texte lisible du fichier (PDF, DOCX, carnet, code, données…), ou None (binaire)."""
    kind = extension(filename)
    if kind in ("pdf", "docx", "ipynb"):
        try:
            pages = extract_pages(filename, data)
        except ExtractionError:
            return None
        return "\n\n".join(f"[page {p.number}]\n{p.text}" if p.number else p.text for p in pages)[
            :MAX_TEXT
        ]
    text = decode_text(data)
    # PostgreSQL refuse le caractère NUL dans un texte (il peut venir après les 8 premiers Ko).
    return text.replace("\x00", "")[:MAX_TEXT] if text is not None else None


def media_type(filename: str, text: str | None) -> str:
    guessed, _ = mimetypes.guess_type(filename)
    if guessed:
        return guessed
    return "text/plain" if text is not None else "application/octet-stream"


def add_file(
    session: Session, exercise: Exercise, user_id: int, role: str, filename: str, data: bytes
) -> ExerciseFile:
    if role not in ROLES:
        raise ExerciseError("Rôle de fichier inconnu.")
    if role == "sujet" and exercise.user_id != user_id:
        raise ExerciseError("Seul l'auteur de l'exercice ajoute des fichiers au sujet.")
    if not data:
        raise ExerciseError("Fichier vide.")
    if len(data) > MAX_FILE_BYTES:
        raise ExerciseError("Fichier trop volumineux (20 Mo au plus).")
    count = session.scalar(
        select(func.count()).where(
            ExerciseFile.exercise_id == exercise.id, ExerciseFile.user_id == user_id
        )
    )
    if (count or 0) >= MAX_FILES:
        raise ExerciseError(f"{MAX_FILES} fichiers au plus par exercice.")
    name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()[:300] or "fichier"
    text = file_text(name, data)
    file = ExerciseFile(
        exercise_id=exercise.id,
        user_id=user_id,
        role=role,
        filename=name,
        kind=(extension(name) or "?")[:20],
        media_type=media_type(name, text)[:100],
        size=len(data),
        data=data,
        text=text,
    )
    session.add(file)
    touch(session, exercise, user_id, started=True)
    session.commit()
    return file


def files_of(session: Session, exercise: Exercise, owner_id: int) -> list[ExerciseFile]:
    """Dossier de l'exercice tel que le voit `owner_id` : le sujet (de l'auteur) puis son
    propre travail."""
    stmt = (
        select(ExerciseFile)
        .where(
            ExerciseFile.exercise_id == exercise.id,
            or_(
                (ExerciseFile.role == "sujet") & (ExerciseFile.user_id == exercise.user_id),
                (ExerciseFile.role == "travail") & (ExerciseFile.user_id == owner_id),
            ),
        )
        .order_by(ExerciseFile.role, ExerciseFile.created_at, ExerciseFile.id)
    )
    return list(session.scalars(stmt))


def subject_files(session: Session, exercise: Exercise) -> list[ExerciseFile]:
    stmt = (
        select(ExerciseFile)
        .where(
            ExerciseFile.exercise_id == exercise.id,
            ExerciseFile.role == "sujet",
            ExerciseFile.user_id == exercise.user_id,
        )
        .order_by(ExerciseFile.created_at, ExerciseFile.id)
    )
    return list(session.scalars(stmt))


# --- Avancement et discussion -----------------------------------------------------------------


def status_of(session: Session, exercise_id: int, user_id: int) -> str:
    work = session.get(ExerciseWork, (exercise_id, user_id))
    return work.status if work else "a_faire"


def set_status(session: Session, exercise: Exercise, user_id: int, status: str) -> None:
    if status not in STATUSES:
        raise ExerciseError("Avancement inconnu.")
    work = session.get(ExerciseWork, (exercise.id, user_id))
    if work is None:
        session.add(ExerciseWork(exercise_id=exercise.id, user_id=user_id, status=status))
    else:
        work.status = status
        work.updated_at = _now()
    session.commit()


def touch(session: Session, exercise: Exercise, user_id: int, started: bool) -> None:
    """Un exercice « à faire » passe « en cours » dès qu'on y travaille (sans commit)."""
    work = session.get(ExerciseWork, (exercise.id, user_id))
    if work is None:
        if started:
            session.add(ExerciseWork(exercise_id=exercise.id, user_id=user_id, status="en_cours"))
    elif work.status == "a_faire" and started:
        work.status = "en_cours"
        work.updated_at = _now()


def messages(session: Session, exercise_id: int, user_id: int) -> list[ExerciseMessage]:
    stmt = (
        select(ExerciseMessage)
        .where(ExerciseMessage.exercise_id == exercise_id, ExerciseMessage.user_id == user_id)
        .order_by(ExerciseMessage.id)
    )
    return list(session.scalars(stmt))


def clear_messages(session: Session, exercise_id: int, user_id: int) -> None:
    session.execute(
        delete(ExerciseMessage).where(
            ExerciseMessage.exercise_id == exercise_id, ExerciseMessage.user_id == user_id
        )
    )
    session.commit()


def _pairs(rows: Iterable[Any]) -> dict[Any, Any]:
    return {row[0]: row[1] for row in rows}


def counts(
    session: Session, exercise_ids: list[int], user_id: int
) -> tuple[dict[int, int], dict[int, int], dict[int, str]]:
    """Pour chaque exercice : fichiers visibles, messages et avancement de ce compte."""
    if not exercise_ids:
        return {}, {}, {}
    files = _pairs(
        session.execute(
            select(ExerciseFile.exercise_id, func.count())
            .join(Exercise, Exercise.id == ExerciseFile.exercise_id)
            .where(
                ExerciseFile.exercise_id.in_(exercise_ids),
                or_(
                    (ExerciseFile.role == "sujet") & (ExerciseFile.user_id == Exercise.user_id),
                    (ExerciseFile.role == "travail") & (ExerciseFile.user_id == user_id),
                ),
            )
            .group_by(ExerciseFile.exercise_id)
        )
    )
    talks = _pairs(
        session.execute(
            select(ExerciseMessage.exercise_id, func.count())
            .where(
                ExerciseMessage.exercise_id.in_(exercise_ids), ExerciseMessage.user_id == user_id
            )
            .group_by(ExerciseMessage.exercise_id)
        )
    )
    statuses = _pairs(
        session.execute(
            select(ExerciseWork.exercise_id, ExerciseWork.status).where(
                ExerciseWork.exercise_id.in_(exercise_ids), ExerciseWork.user_id == user_id
            )
        )
    )
    return files, talks, statuses


# --- Partage à part ---------------------------------------------------------------------------


def share(session: Session, exercise: Exercise, course: Course, owner_id: int, email: str) -> User:
    """`owner_id` montre sa discussion, son travail et son avancement sur cet exercice à un
    compte qui a déjà reçu le cours."""
    target = session.scalars(select(User).where(User.email == email.strip().lower())).first()
    if target is None:
        raise LookupError("Aucun compte avec cet e-mail.")
    if target.id == owner_id:
        raise ExerciseError("C'est ton propre compte.")
    if not is_member(session, course, target.id) or not visible(
        session, exercise, course, target.id
    ):
        raise ExerciseError(
            "Partage d'abord le cours avec cette personne : un exercice ne se partage qu'avec "
            "quelqu'un qui a déjà le cours."
        )
    if session.get(ExerciseShare, (exercise.id, owner_id, target.id)) is None:
        session.add(ExerciseShare(exercise_id=exercise.id, owner_id=owner_id, user_id=target.id))
        session.commit()
    return target


def unshare(session: Session, exercise_id: int, owner_id: int, user_id: int) -> None:
    session.execute(
        delete(ExerciseShare).where(
            ExerciseShare.exercise_id == exercise_id,
            ExerciseShare.owner_id == owner_id,
            ExerciseShare.user_id == user_id,
        )
    )
    session.commit()


def shared_by_me(session: Session, exercise_id: int, owner_id: int) -> list[User]:
    stmt = (
        select(User)
        .join(ExerciseShare, ExerciseShare.user_id == User.id)
        .where(ExerciseShare.exercise_id == exercise_id, ExerciseShare.owner_id == owner_id)
        .order_by(ExerciseShare.created_at)
    )
    return list(session.scalars(stmt))


def shared_with_me(
    session: Session, exercise: Exercise, course: Course, user_id: int
) -> list[User]:
    """Comptes qui m'ont partagé leur travail sur cet exercice et ont toujours le cours."""
    stmt = (
        select(User)
        .join(ExerciseShare, ExerciseShare.owner_id == User.id)
        .where(ExerciseShare.exercise_id == exercise.id, ExerciseShare.user_id == user_id)
        .order_by(ExerciseShare.created_at)
    )
    return [
        u
        for u in session.scalars(stmt)
        if is_member(session, course, u.id) and visible(session, exercise, course, u.id)
    ]
