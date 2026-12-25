"""Carte du savoir (M03) : les cours du compte rangés par domaine et discipline."""

from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.courses import service as courses
from app.courses.classify import DOMAINS
from app.learning import rules
from app.learning.schemas import KnowledgeMap, MapCourse, MapDiscipline, MapDomain, NotionState
from app.learning.service import course_mastery
from app.models import Course, CourseReader

UNSORTED = "non_classe"
UNSORTED_LABEL = "Non classés"
NO_DISCIPLINE = "Sans discipline"


def _key(discipline: str | None) -> str:
    return (discipline or NO_DISCIPLINE).casefold()


def _map_course(session: Session, user_id: int, course: Course) -> MapCourse:
    progress = courses.progress_of(session, user_id, course)
    # Parcours qui se sépare : le tronc commun et les chemins commencés seulement.
    followed = {lv.id for lv in courses.followed_levels(course, progress)}
    if courses.is_chapters(course) or not courses.paths_of(course):
        followed = {lv.id for lv in course.levels}
    lessons = [le for le in courses.path_lessons(course) if courses.lesson_level(le).id in followed]
    # Chemin à choisir : le bouton mène à la page du cours, pas au premier chemin.
    following = (
        None
        if courses.path_choice(course, progress)
        else courses.course_next_lesson(course, progress)
    )
    seen: dict[str, NotionState] = {}
    for states in course_mastery(session, user_id, course, progress).values():
        for s in states:
            # Même notion dans plusieurs niveaux : on garde le meilleur état.
            best = seen.get(s.notion)
            order = rules.MASTERY_ORDER
            if best is None or order.index(s.mastery) > order.index(best.mastery):
                seen[s.notion] = s
    return MapCourse(
        id=course.id,
        title=course.title or course.topic,
        role=courses.role(session, course, user_id),
        level=course.level,
        level_end=courses.level_end(course),
        lessons_completed=sum(1 for le in lessons if le.id in progress),
        lessons_total=len(lessons),
        next_lesson_id=following.id if following else None,
        notions=list(seen.values()),
    )


def _public_counts(session: Session, user_id: int) -> Counter[tuple[str, str]]:
    """Cours publics d'autres comptes, pas encore suivis, par (domaine, discipline)."""
    followed = select(CourseReader.course_id).where(CourseReader.user_id == user_id)
    rows = session.execute(
        select(Course.domain, Course.discipline).where(
            Course.visibility == "public",
            Course.user_id != user_id,
            Course.id.not_in(followed),
            Course.domain.in_(list(DOMAINS)),
        )
    )
    return Counter((domain or "", _key(discipline)) for domain, discipline in rows)


def knowledge_map(session: Session, user_id: int) -> KnowledgeMap:
    mine = courses.list_courses(session, user_id)
    publics = _public_counts(session, user_id)
    grouped: dict[str, dict[str, list[Course]]] = {}
    names: dict[tuple[str, str], str] = {}
    for course in mine:
        domain = course.domain if course.domain in DOMAINS else UNSORTED
        key = _key(course.discipline)
        names.setdefault((domain, key), course.discipline or NO_DISCIPLINE)
        grouped.setdefault(domain, {}).setdefault(key, []).append(course)
    for domain, key in publics:
        grouped.setdefault(domain, {}).setdefault(key, [])
    labels = {**DOMAINS, UNSORTED: UNSORTED_LABEL}
    domains: list[MapDomain] = []
    for domain, label in labels.items():
        disciplines = grouped.get(domain, {})
        if domain == UNSORTED and not disciplines:
            continue
        items = [
            MapDiscipline(
                name=names.get((domain, key)) or _public_name(session, domain, key),
                courses=[_map_course(session, user_id, c) for c in found],
                public_courses=publics.get((domain, key), 0),
            )
            for key, found in disciplines.items()
        ]
        items.sort(key=lambda d: (-len(d.courses), d.name.casefold()))
        domains.append(
            MapDomain(
                key=domain,
                label=label,
                courses=sum(len(d.courses) for d in items),
                disciplines=items,
            )
        )
    return KnowledgeMap(domains=domains)


def _public_name(session: Session, domain: str, key: str) -> str:
    """Nom d'une discipline que seuls des cours publics occupent (tel qu'écrit par l'un d'eux)."""
    for (discipline,) in session.execute(
        select(Course.discipline).where(Course.visibility == "public", Course.domain == domain)
    ):
        if _key(discipline) == key:
            return discipline or NO_DISCIPLINE
    return NO_DISCIPLINE
