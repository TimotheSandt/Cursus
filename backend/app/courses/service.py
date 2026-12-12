"""Logique métier des cours : génération et progression."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.base import Provider, generate
from app.courses import prompts
from app.courses.blocks import LessonContent
from app.courses.plan import CoursePlan
from app.documents import service as documents
from app.models import Course, Document, Lesson, Module


async def create_course(
    session: Session,
    provider: Provider,
    user_id: int,
    topic: str,
    level: str,
    document_ids: list[int] | None = None,
) -> Course:
    docs = _documents(session, user_id, document_ids or [])
    extracts = documents.format_passages(documents.overview(session, [d.id for d in docs]))
    plan = await generate(
        provider, prompts.PLAN_SYSTEM, prompts.plan_prompt(topic, level, extracts), CoursePlan
    )
    course = Course(
        user_id=user_id,
        documents=docs,
        topic=topic,
        level=level,
        title=plan.title,
        description=plan.description,
        provider=provider.name,
        modules=[
            Module(
                position=i,
                title=m.title,
                objectives=m.objectives,
                lessons=[
                    Lesson(position=j, title=lp.title, summary=lp.summary)
                    for j, lp in enumerate(m.lessons)
                ],
            )
            for i, m in enumerate(plan.modules)
        ],
    )
    session.add(course)
    session.commit()
    return get_course(session, user_id, course.id) or course


def _documents(session: Session, user_id: int, ids: list[int]) -> list[Document]:
    stmt = select(Document).where(Document.id.in_(ids), Document.user_id == user_id)
    found = list(session.scalars(stmt)) if ids else []
    missing = set(ids) - {d.id for d in found}
    if missing:
        raise LookupError(f"Documents introuvables : {sorted(missing)}")
    return found


def list_courses(session: Session, user_id: int) -> list[Course]:
    stmt = (
        select(Course)
        .where(Course.user_id == user_id)
        .options(selectinload(Course.modules).selectinload(Module.lessons))
        .order_by(Course.created_at.desc())
    )
    return list(session.scalars(stmt))


def get_course(session: Session, user_id: int, course_id: int) -> Course | None:
    stmt = (
        select(Course)
        .where(Course.id == course_id, Course.user_id == user_id)
        .options(selectinload(Course.modules).selectinload(Module.lessons))
    )
    return session.scalars(stmt).first()


def get_lesson(session: Session, user_id: int, lesson_id: int) -> Lesson | None:
    stmt = (
        select(Lesson)
        .join(Module)
        .join(Course)
        .where(Lesson.id == lesson_id, Course.user_id == user_id)
    )
    return session.scalars(stmt).first()


def ordered_lessons(course: Course) -> list[Lesson]:
    return [lesson for module in course.modules for lesson in module.lessons]


async def generate_lesson(session: Session, provider: Provider, lesson: Lesson) -> Lesson:
    module = lesson.module
    course = module.course
    lessons = ordered_lessons(course)
    previous = [lesson_.title for lesson_ in lessons[: lessons.index(lesson)]]
    passages = documents.search(
        session,
        [d.id for d in course.documents],
        f"{lesson.title} {lesson.summary} {module.title} {' '.join(module.objectives)}",
    )
    content = await generate(
        provider,
        prompts.LESSON_SYSTEM,
        prompts.lesson_prompt(
            course.title,
            course.level,
            module.title,
            module.objectives,
            lesson.title,
            lesson.summary,
            previous,
            documents.format_passages(passages),
        ),
        LessonContent,
    )
    lesson.blocks = [b.model_dump(mode="json") for b in content.blocks]
    lesson.sources = [p.source() for p in passages] or None
    lesson.generated_at = datetime.now(UTC)
    # Le contenu change : l'ancien score ne correspond plus aux nouveaux exercices.
    lesson.completed_at = None
    lesson.score_correct = None
    lesson.score_total = None
    session.commit()
    return lesson


def record_progress(session: Session, lesson: Lesson, correct: int, total: int) -> Lesson:
    lesson.completed_at = datetime.now(UTC)
    lesson.score_correct = correct
    lesson.score_total = total
    session.commit()
    return lesson
