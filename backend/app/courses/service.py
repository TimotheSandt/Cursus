"""Logique métier des cours : génération et progression."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.base import Provider, generate
from app.courses import prompts
from app.courses.blocks import ExamContent, LessonContent, TestContent
from app.courses.plan import CoursePlan
from app.courses.schemas import LEVEL_ORDER
from app.documents import service as documents
from app.models import Course, Document, Lesson, Module

PASS_RATIO = 0.7
EXAM_MODULE_TITLE = "Examen final"


def level_end(course: Course) -> str:
    return course.level_end or course.level


def new_course(
    session: Session,
    provider_name: str,
    user_id: int,
    topic: str,
    level: str,
    level_end_: str,
    document_ids: list[int],
    full_generation: bool,
) -> Course:
    """Crée le cours sans plan (état « planning ») : le plan est généré en arrière-plan."""
    course = Course(
        user_id=user_id,
        documents=_documents(session, user_id, document_ids),
        topic=topic,
        level=level,
        level_end=level_end_,
        title=topic,
        description="",
        provider=provider_name,
        status="planning",
        full_generation=full_generation,
    )
    session.add(course)
    session.commit()
    return course


def _clamp_level(level: str, start: str, end: str) -> str:
    low, high = LEVEL_ORDER.index(start), LEVEL_ORDER.index(end)
    return LEVEL_ORDER[min(max(LEVEL_ORDER.index(level), low), high)]


async def plan_course(session: Session, provider: Provider, course: Course) -> None:
    """Génère le plan : modules et leçons, un test par module, un examen final."""
    start, end = course.level, level_end(course)
    extracts = documents.format_passages(
        documents.overview(session, [d.id for d in course.documents])
    )
    plan = await generate(
        provider,
        prompts.PLAN_SYSTEM,
        prompts.plan_prompt(course.topic, start, end, extracts),
        CoursePlan,
    )
    modules = [
        Module(
            position=i,
            title=m.title,
            objectives=m.objectives,
            level=_clamp_level(m.level, start, end),
            lessons=[
                *(
                    Lesson(position=j, kind="lesson", title=lp.title, summary=lp.summary)
                    for j, lp in enumerate(m.lessons)
                ),
                Lesson(
                    position=len(m.lessons),
                    kind="test",
                    title=f"Test : {m.title}",
                    summary="Vérifie que les objectifs du module sont acquis.",
                ),
            ],
        )
        for i, m in enumerate(plan.modules)
    ]
    modules.append(
        Module(
            position=len(modules),
            title=EXAM_MODULE_TITLE,
            objectives=["Mobiliser toutes les notions du cours"],
            level=end,
            lessons=[
                Lesson(
                    position=0,
                    kind="exam",
                    title=EXAM_MODULE_TITLE,
                    summary="Toutes les notions du cours, ouvert une fois le reste terminé.",
                )
            ],
        )
    )
    course.title = plan.title
    course.description = plan.description
    course.modules = modules
    course.status = "ready"
    course.error = None
    session.commit()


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


def is_locked(lesson: Lesson) -> bool:
    """L'examen final s'ouvre quand toutes les autres leçons et tous les tests sont faits."""
    if lesson.kind != "exam":
        return False
    return any(
        le.completed_at is None for le in ordered_lessons(lesson.module.course) if le.kind != "exam"
    )


def passed(lesson: Lesson) -> bool | None:
    if lesson.kind == "lesson" or not lesson.score_total or lesson.score_correct is None:
        return None
    return lesson.score_correct >= PASS_RATIO * lesson.score_total


async def generate_lesson(session: Session, provider: Provider, lesson: Lesson) -> Lesson:
    module = lesson.module
    course = module.course
    doc_ids = [d.id for d in course.documents]
    level = module.level or course.level
    passages: list[documents.Passage] = []
    if lesson.kind == "exam":
        passages = documents.overview(session, doc_ids)
        content: LessonContent | TestContent = await generate(
            provider,
            prompts.TEST_SYSTEM,
            prompts.exam_prompt(
                course.title,
                course.level,
                level_end(course),
                [(m.title, m.objectives) for m in course.modules if m is not module],
                documents.format_passages(passages),
            ),
            ExamContent,
        )
    elif lesson.kind == "test":
        passages = documents.search(
            session, doc_ids, f"{module.title} {' '.join(module.objectives)}"
        )
        content = await generate(
            provider,
            prompts.TEST_SYSTEM,
            prompts.test_prompt(
                course.title,
                level,
                module.title,
                module.objectives,
                [le.title for le in module.lessons if le.kind == "lesson"],
                documents.format_passages(passages),
            ),
            TestContent,
        )
    else:
        lessons = ordered_lessons(course)
        previous = [le.title for le in lessons[: lessons.index(lesson)] if le.kind == "lesson"]
        passages = documents.search(
            session,
            doc_ids,
            f"{lesson.title} {lesson.summary} {module.title} {' '.join(module.objectives)}",
        )
        content = await generate(
            provider,
            prompts.LESSON_SYSTEM,
            prompts.lesson_prompt(
                course.title,
                level,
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
    lesson.generation_error = None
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
