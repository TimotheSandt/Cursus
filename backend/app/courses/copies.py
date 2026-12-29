"""Partage d'un cours en chapitres par copie (SHR-04).

Un cours ne se publie pas : son auteur le partage par lien ou avec un compte, et le receveur
qui accepte reçoit sa propre copie, qu'il peut compléter avec ses documents. Quand l'auteur
ajoute ou retire des documents puis repartage, le receveur qui accepte voit sa copie mise à
jour : seuls les documents ajoutés sont copiés et seuls ceux retirés sont enlevés, sans toucher
à ses propres changements. Chaque partage, le premier comme les suivants, doit être accepté.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Table, delete, select
from sqlalchemy.orm import Session

from app.courses.service import COURSE_LOAD, is_chapters
from app.db import Base
from app.models import (
    Chunk,
    Course,
    CourseOffer,
    CoursePaper,
    Document,
    Lesson,
    LessonPaper,
    User,
    course_documents,
)

PENDING, ACCEPTED, DECLINED = "pending", "accepted", "declined"


def _clone[T: Base](obj: T, **values: Any) -> T:
    """Copie des colonnes d'une ligne, sauf l'id et ce que `values` remplace."""
    table = obj.__table__
    assert isinstance(table, Table)
    data = {
        c.key: getattr(obj, c.key) for c in table.columns if c.key != "id" and not c.primary_key
    }
    data.update(values)
    return type(obj)(**data)


# --- Partager ---------------------------------------------------------------------------------


def offer(session: Session, course: Course, user_id: int, via: str) -> CourseOffer | None:
    """Propose le cours (tel qu'il est maintenant) au compte ; remplace son offre en attente.

    None pour l'auteur lui-même (il a déjà le cours)."""
    if course.user_id == user_id:
        return None
    session.execute(
        delete(CourseOffer).where(
            CourseOffer.course_id == course.id,
            CourseOffer.user_id == user_id,
            CourseOffer.status == PENDING,
        )
    )
    new = CourseOffer(
        course_id=course.id,
        user_id=user_id,
        via=via,
        document_ids=sorted(d.id for d in course.documents),
    )
    session.add(new)
    session.commit()
    return new


def receivers(session: Session, course: Course) -> list[tuple[User, CourseOffer]]:
    """Comptes à qui le cours a été partagé, avec leur dernière offre (la plus récente)."""
    stmt = (
        select(User, CourseOffer)
        .join(CourseOffer, CourseOffer.user_id == User.id)
        .where(CourseOffer.course_id == course.id)
        .order_by(CourseOffer.created_at, CourseOffer.id)
    )
    latest: dict[int, tuple[User, CourseOffer]] = {}
    for user, item in session.execute(stmt):
        latest[user.id] = (user, item)
    return list(latest.values())


def reshare(session: Session, course: Course) -> int:
    """Repartage le cours à tous ceux qui l'ont déjà accepté une fois ; renvoie leur nombre."""
    accepted = session.scalars(
        select(CourseOffer).where(
            CourseOffer.course_id == course.id, CourseOffer.status == ACCEPTED
        )
    ).all()
    vias: dict[int, str] = {o.user_id: o.via for o in accepted}
    for user_id, via in vias.items():
        offer(session, course, user_id, via)
    return len(vias)


def withdraw(session: Session, course: Course, user_id: int) -> None:
    """Oublie le compte : plus d'offre ni de repartage. Sa copie, à lui, reste la sienne."""
    session.execute(
        delete(CourseOffer).where(
            CourseOffer.course_id == course.id, CourseOffer.user_id == user_id
        )
    )
    session.commit()


def drop_link_offers(session: Session, course: Course) -> None:
    """Lien coupé : les offres venues du lien et pas encore acceptées tombent."""
    session.execute(
        delete(CourseOffer).where(
            CourseOffer.course_id == course.id,
            CourseOffer.via == "link",
            CourseOffer.status == PENDING,
        )
    )
    session.commit()


# --- Recevoir ---------------------------------------------------------------------------------


@dataclass
class OfferView:
    """Une offre telle que le receveur la voit : nouveau cours ou mise à jour de sa copie."""

    offer: CourseOffer
    course: Course
    author: User | None
    copy: Course | None
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    chapters: list[str] = field(default_factory=list)


def copy_of(session: Session, course_id: int, user_id: int) -> Course | None:
    stmt = (
        select(Course)
        .where(Course.copied_from_id == course_id, Course.user_id == user_id)
        .order_by(Course.id)
    )
    return session.scalars(stmt).first()


def _names(session: Session, ids: set[int]) -> list[str]:
    if not ids:
        return []
    return sorted(session.scalars(select(Document.filename).where(Document.id.in_(ids))))


def view(session: Session, item: CourseOffer) -> OfferView:
    course = session.get(Course, item.course_id)
    assert course is not None  # l'offre tombe avec le cours (CASCADE)
    copy = copy_of(session, course.id, item.user_id)
    result = OfferView(
        offer=item,
        course=course,
        author=session.get(User, course.user_id) if course.user_id else None,
        copy=copy,
    )
    if copy is not None:
        before, now = set(copy.received_docs or []), set(item.document_ids)
        result.added = _names(session, now - before)
        result.removed = _names(session, before - now)
        result.chapters = new_chapters(course, copy)
    return result


def pending(session: Session, user_id: int) -> list[OfferView]:
    stmt = (
        select(CourseOffer)
        .where(CourseOffer.user_id == user_id, CourseOffer.status == PENDING)
        .order_by(CourseOffer.created_at.desc())
    )
    return [view(session, o) for o in session.scalars(stmt)]


def get_offer(session: Session, user_id: int, offer_id: int) -> CourseOffer | None:
    """L'offre en attente de ce compte (None si elle n'est pas à lui ou déjà répondue)."""
    # Verrou : un double clic sur « Accepter » ne fait pas deux copies (la seconde requête
    # attend, puis voit l'offre déjà acceptée).
    item = session.get(CourseOffer, offer_id, with_for_update=True)
    if item is None or item.user_id != user_id or item.status != PENDING:
        return None
    return item


def decline(session: Session, item: CourseOffer) -> None:
    item.status = DECLINED
    item.answered_at = datetime.now(UTC)
    session.commit()


def accept(session: Session, item: CourseOffer) -> Course:
    """Accepte : copie le cours (première fois), ou met à jour la copie : documents ajoutés ou
    retirés, chapitres ajoutés par l'auteur."""
    source = session.scalars(
        select(Course).where(Course.id == item.course_id).options(*COURSE_LOAD)
    ).one()
    copy = copy_of(session, source.id, item.user_id)
    wanted = [d for d in source.documents if d.id in set(item.document_ids)]
    if copy is None:
        copy = _copy_course(session, source, item.user_id, wanted)
    else:
        _sync_documents(session, copy, wanted, set(item.document_ids))
        docs = {d.copied_from_id: d for d in copy.documents if d.copied_from_id is not None}
        with session.no_autoflush:
            _copy_tree(session, source, copy, docs)
    item.status = ACCEPTED
    item.answered_at = datetime.now(UTC)
    session.commit()
    return copy


def _copy_document(session: Session, doc: Document, user_id: int) -> Document:
    new = _clone(doc, user_id=user_id, copied_from_id=doc.id, created_at=datetime.now(UTC))
    new.chunks = [Chunk(position=c.position, page=c.page, text=c.text) for c in doc.chunks]
    session.add(new)
    return new


def _sync_documents(session: Session, copy: Course, wanted: list[Document], now: set[int]) -> None:
    """Ajoute à la copie les documents d'origine nouveaux et retire ceux que l'auteur a retirés,
    depuis le dernier partage accepté ; les documents du receveur ne bougent pas."""
    before = set(copy.received_docs or [])
    for doc in wanted:
        if doc.id not in before:
            copy.documents.append(_copy_document(session, doc, copy.user_id or 0))
    gone = before - now
    for doc in [d for d in copy.documents if d.copied_from_id in gone]:
        copy.documents.remove(doc)
        session.flush()
        still_used = session.execute(
            select(course_documents.c.course_id).where(course_documents.c.document_id == doc.id)
        ).first()
        if still_used is None:
            session.delete(doc)  # copie reçue avec le cours, utilisée nulle part ailleurs
    # Seulement ce que le receveur a vraiment reçu : un document retiré par l'auteur entre le
    # partage et l'accord n'est pas compté (s'il revient, il sera copié).
    copy.received_docs = sorted((before & now) | {d.id for d in wanted})


def _copy_course(session: Session, source: Course, user_id: int, docs: list[Document]) -> Course:
    if not is_chapters(source):
        raise ValueError("Seul un cours (en chapitres) se partage par copie.")
    new_docs = {d.id: _copy_document(session, d, user_id) for d in docs}
    session.flush()  # ids des copies, pour les extraits cités par les leçons
    copy = _clone(
        source,
        user_id=user_id,
        created_at=datetime.now(UTC),
        visibility="private",
        published_at=None,
        share_token=None,
        sources_ranking=None,
        kept_modules=None,
        error=None,
        copied_from_id=source.id,
        received_docs=sorted(new_docs),  # documents vraiment copiés
    )
    copy.documents = list(new_docs.values())
    copy.papers = [CoursePaper(paper_id=p.paper_id, position=p.position) for p in source.papers]
    session.add(copy)
    with session.no_autoflush:  # tout est relié avant d'écrire
        _copy_tree(session, source, copy, new_docs)
    session.flush()
    return copy


def _copy_tree(session: Session, source: Course, copy: Course, docs: dict[int, Document]) -> None:
    """Copie dans `copy` les grands et petits chapitres de `source` qu'elle n'a pas encore
    (tous à la première copie ; au repartage, seulement les nouveaux, mis à la fin de leur
    grand chapitre ou du cours). Rien n'est retiré ni renommé chez le receveur."""
    levels = {lv.copied_from_id: lv for lv in copy.levels if lv.copied_from_id is not None}
    have = {m.copied_from_id for m in copy.modules if m.copied_from_id is not None}
    next_position = max((lv.position for lv in copy.levels), default=-1) + 1
    resharing = bool(copy.levels)
    for level in source.levels:
        if level.id in levels:
            continue
        new_level = _clone(level, course_id=None, copied_from_id=level.id)
        if resharing:  # à la fin du cours
            new_level.position = next_position
            next_position += 1
        new_level.course = copy
        levels[level.id] = new_level
        session.add(new_level)
    for module in source.modules:
        if module.id in have:
            continue
        target = levels.get(module.level_id) if module.level_id else None
        position = module.position
        if target is not None and target.id is not None:  # grand chapitre déjà dans la copie
            position = len(target.modules)
        new_module = _clone(
            module, course_id=None, level_id=None, copied_from_id=module.id, position=position
        )
        new_module.course = copy
        new_module.course_level = target
        new_module.lessons = [_copy_lesson(lesson, docs) for lesson in module.lessons]
        session.add(new_module)


def new_chapters(source: Course, copy: Course) -> list[str]:
    """Chapitres de l'auteur que la copie n'a pas encore : « Grand » ou « Grand › Petit »."""
    levels = {lv.copied_from_id for lv in copy.levels}
    have = {m.copied_from_id for m in copy.modules}
    found: list[str] = []
    for level in source.levels:
        if level.id not in levels:
            found.append(level.title)
            continue
        found += [
            f"{level.title} › {m.title}"
            for m in level.modules
            if m.kind == "module" and m.id not in have
        ]
    return found


def _copy_lesson(lesson: Lesson, docs: dict[int, Document]) -> Lesson:
    sources = None
    if lesson.sources is not None:
        # Les extraits cités renvoient aux copies des documents (None si non reçu).
        sources = [
            {**s, "document_id": _doc_id(docs, s.get("document_id"))} for s in lesson.sources
        ]
    new = _clone(lesson, module_id=None, sources=sources, written_by_id=None)
    new.papers = [
        LessonPaper(paper_id=p.paper_id, position=p.position, reason=p.reason, cited=p.cited)
        for p in lesson.papers
    ]
    return new


def _doc_id(docs: dict[int, Document], old: object) -> int | None:
    doc = docs.get(old) if isinstance(old, int) else None
    return doc.id if doc is not None and doc.id is not None else None
