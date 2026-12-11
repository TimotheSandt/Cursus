"""Logique métier des cours : génération et progression."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.base import Provider, generate
from app.courses import prompts
from app.courses.blocks import LessonContent
from app.courses.plan import CoursePlan
from app.models import AppSetting, Course, Lesson, Module

PROVIDER_KEY = "ai_provider"


def current_provider_name(session: Session, default: str) -> str:
    setting = session.get(AppSetting, PROVIDER_KEY)
    return setting.value if setting else default


def set_provider_name(session: Session, name: str) -> None:
    setting = session.get(AppSetting, PROVIDER_KEY)
    if setting:
        setting.value = name
    else:
        session.add(AppSetting(key=PROVIDER_KEY, value=name))
    session.commit()


async def create_course(session: Session, provider: Provider, topic: str, level: str) -> Course:
    plan = await generate(
        provider, prompts.PLAN_SYSTEM, prompts.plan_prompt(topic, level), CoursePlan
    )
    course = Course(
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
    return get_course(session, course.id) or course


def list_courses(session: Session) -> list[Course]:
    stmt = (
        select(Course)
        .options(selectinload(Course.modules).selectinload(Module.lessons))
        .order_by(Course.created_at.desc())
    )
    return list(session.scalars(stmt))


def get_course(session: Session, course_id: int) -> Course | None:
    stmt = (
        select(Course)
        .where(Course.id == course_id)
        .options(selectinload(Course.modules).selectinload(Module.lessons))
    )
    return session.scalars(stmt).first()


def ordered_lessons(course: Course) -> list[Lesson]:
    return [lesson for module in course.modules for lesson in module.lessons]


async def generate_lesson(session: Session, provider: Provider, lesson: Lesson) -> Lesson:
    module = lesson.module
    course = module.course
    lessons = ordered_lessons(course)
    previous = [lesson_.title for lesson_ in lessons[: lessons.index(lesson)]]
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
        ),
        LessonContent,
    )
    lesson.blocks = [b.model_dump(mode="json") for b in content.blocks]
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
