"""Logique métier des cours : génération et progression."""

from datetime import UTC, datetime

from sqlalchemy import ColumnElement, delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.ai.base import Provider, generate
from app.courses import prompts
from app.courses.blocks import ExamContent, LessonContent, TestContent
from app.courses.plan import CoursePlan
from app.courses.schemas import LEVEL_ORDER
from app.documents import service as documents
from app.models import (
    Course,
    CourseReader,
    Document,
    Lesson,
    LessonAdaptation,
    LessonProgress,
    Module,
)
from app.profile.memory import memory_prompt

PASS_RATIO = 0.7
EXAM_MODULE_TITLE = "Examen final"


def _with_memory(prompt: str, memory: str) -> str:
    """Ajoute la mémoire (préférences de l'auteur, remarques validées) à la consigne."""
    return f"{prompt}\n\n{memory}" if memory else prompt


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
        _with_memory(
            prompts.plan_prompt(course.topic, start, end, extracts),
            memory_prompt(session, course.user_id, course.topic),
        ),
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
                    summary="Toutes les notions du cours.",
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


def _readable(user_id: int) -> ColumnElement[bool]:
    """Cours visibles par un compte : les siens, ceux qu'il suit, et les cours publics."""
    followed = select(CourseReader.course_id).where(CourseReader.user_id == user_id)
    return or_(Course.user_id == user_id, Course.visibility == "public", Course.id.in_(followed))


def list_courses(session: Session, user_id: int) -> list[Course]:
    """« Mes cours » : ceux du compte et ceux qu'il suit."""
    followed = select(CourseReader.course_id).where(CourseReader.user_id == user_id)
    stmt = (
        select(Course)
        .where(or_(Course.user_id == user_id, Course.id.in_(followed)))
        .options(selectinload(Course.modules).selectinload(Module.lessons))
        .order_by(Course.created_at.desc())
    )
    return list(session.scalars(stmt))


def get_course(session: Session, user_id: int, course_id: int) -> Course | None:
    stmt = (
        select(Course)
        .where(Course.id == course_id, _readable(user_id))
        .options(selectinload(Course.modules).selectinload(Module.lessons))
    )
    return session.scalars(stmt).first()


def get_lesson(session: Session, user_id: int, lesson_id: int) -> Lesson | None:
    stmt = (
        select(Lesson).join(Module).join(Course).where(Lesson.id == lesson_id, _readable(user_id))
    )
    return session.scalars(stmt).first()


def role(session: Session, course: Course, user_id: int) -> str:
    """« owner » (auteur), « reader » (suit le cours) ou « visitor » (cours public non suivi)."""
    if course.user_id == user_id:
        return "owner"
    if session.get(CourseReader, (course.id, user_id)) is not None:
        return "reader"
    return "visitor"


def ordered_lessons(course: Course) -> list[Lesson]:
    return [lesson for module in course.modules for lesson in module.lessons]


Progress = dict[int, LessonProgress]


def progress_of(session: Session, user_id: int, course: Course) -> Progress:
    """Progression du compte sur les leçons du cours, par id de leçon."""
    ids = [le.id for le in ordered_lessons(course)]
    if not ids:
        return {}
    stmt = select(LessonProgress).where(
        LessonProgress.user_id == user_id, LessonProgress.lesson_id.in_(ids)
    )
    return {p.lesson_id: p for p in session.scalars(stmt)}


def is_locked(lesson: Lesson, progress: Progress) -> bool:
    """L'examen final s'ouvre quand toutes les autres leçons et tous les tests sont faits."""
    if lesson.kind != "exam":
        return False
    return any(
        le.id not in progress for le in ordered_lessons(lesson.module.course) if le.kind != "exam"
    )


def passed(lesson: Lesson, progress: Progress) -> bool | None:
    done = progress.get(lesson.id)
    if lesson.kind == "lesson" or done is None or not done.score_total:
        return None
    return done.score_correct >= PASS_RATIO * done.score_total


async def generate_lesson(session: Session, provider: Provider, lesson: Lesson) -> Lesson:
    module = lesson.module
    course = module.course
    doc_ids = [d.id for d in course.documents]
    level = module.level or course.level
    # Mémoire du compte qui fait écrire le cours (l'auteur) et remarques validées.
    memory = memory_prompt(session, course.user_id, course.topic, lesson.id)
    passages: list[documents.Passage] = []
    if lesson.kind == "exam":
        passages = documents.overview(session, doc_ids)
        content: LessonContent | TestContent = await generate(
            provider,
            prompts.TEST_SYSTEM,
            _with_memory(
                prompts.exam_prompt(
                    course.title,
                    course.level,
                    level_end(course),
                    [(m.title, m.objectives) for m in course.modules if m is not module],
                    documents.format_passages(passages),
                ),
                memory,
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
            _with_memory(
                prompts.test_prompt(
                    course.title,
                    level,
                    module.title,
                    module.objectives,
                    [le.title for le in module.lessons if le.kind == "lesson"],
                    documents.format_passages(passages),
                ),
                memory,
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
            _with_memory(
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
                memory,
            ),
            LessonContent,
        )
    lesson.blocks = [b.model_dump(mode="json") for b in content.blocks]
    lesson.sources = [p.source() for p in passages] or None
    lesson.generated_at = datetime.now(UTC)
    lesson.generation_error = None
    # Le contenu change : les anciens scores (de tous les lecteurs) ne valent plus.
    session.execute(delete(LessonProgress).where(LessonProgress.lesson_id == lesson.id))
    # Les versions adaptées partaient de l'ancien contenu : elles ne valent plus non plus.
    session.execute(delete(LessonAdaptation).where(LessonAdaptation.lesson_id == lesson.id))
    session.commit()
    return lesson


# Du plus faible au plus fort : un accès explicite n'est jamais remplacé par un plus faible
# (un lecteur venu du catalogue qui reçoit le lien le garde si le cours est dépublié).
_VIA_RANK = {"public": 0, "link": 1, "account": 2}


def add_reader(session: Session, course: Course, user_id: int, via: str) -> None:
    """Ajoute (ou renforce) l'accès d'un lecteur ; sûr face à deux requêtes simultanées."""
    if course.user_id == user_id:
        return
    for attempt in range(2):
        reader = session.get(CourseReader, (course.id, user_id))
        if reader is None:
            session.add(CourseReader(course_id=course.id, user_id=user_id, via=via))
        elif _VIA_RANK[via] > _VIA_RANK.get(reader.via, 0):
            reader.via = via
        try:
            session.commit()
            return
        except IntegrityError:
            # Une autre requête vient d'insérer la même ligne : on relit et on recommence.
            session.rollback()
            if attempt:
                raise


def record_progress(
    session: Session, user_id: int, lesson: Lesson, correct: int, total: int
) -> None:
    course = lesson.module.course
    if role(session, course, user_id) == "visitor":
        # Commencer un cours public, c'est le suivre : il apparaît dans « Mes cours ».
        add_reader(session, course, user_id, "public")
    for attempt in range(2):
        done = session.get(LessonProgress, (user_id, lesson.id))
        if done is None:
            done = LessonProgress(user_id=user_id, lesson_id=lesson.id)
            session.add(done)
        done.completed_at = datetime.now(UTC)
        done.score_correct = correct
        done.score_total = total
        try:
            session.commit()
            return
        except IntegrityError:
            session.rollback()
            if attempt:
                raise
