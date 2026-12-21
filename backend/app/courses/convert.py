"""Conversion des anciens cours (EXA-07) : chapitres → petits chapitres de grands chapitres.

Avant, un cours suivait un parcours : chaque chapitre avait ses leçons écrites, ses tests et
son examen. Désormais un cours se révise avec l'assistant : quelques grands chapitres (5 au
plus), chacun fait de petits chapitres dont les « leçons » sont les points à revoir.

La conversion garde tout ce qui compte : chaque ancien chapitre devient un petit chapitre
(ses leçons y passent, avec leurs identifiants, donc les plans et points vus des séances de
l'assistant restent justes), l'IA de l'assistant du propriétaire les regroupe en grands
chapitres (repli sans IA : regroupement dans l'ordre), les séances de l'assistant suivent leur
chapitre avec tout leur historique. Les tests, examens et résumés express sont retirés.

Lancée par `deploy/install.sh` (et donc `update.sh`) une fois le site démarré :
    python -m app.courses.convert
Sans effet sur un cours déjà converti.
"""

import asyncio
import logging
import math
from collections.abc import Callable, Sequence
from typing import ClassVar

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider, generate
from app.courses.plan import FURTHER
from app.models import CoachSession, Course, CourseLevel, Module, User
from app.usage import meter

logger = logging.getLogger(__name__)

MAX_GROUPS = 5

SYSTEM = (
    "Tu réorganises un cours de révision. Tu regroupes ses chapitres, dans leur ordre, en "
    "grands chapitres cohérents. Tu réponds uniquement avec l'objet JSON demandé."
)


class ChapterGroup(BaseModel):
    title: str = Field(min_length=1, max_length=200, description="Titre du grand chapitre.")
    description: str = Field(default="", max_length=600, description="Une ou deux phrases.")
    chapters: list[int] = Field(
        min_length=1, description="Numéros des chapitres regroupés, dans l'ordre."
    )


class Grouping(BaseModel):
    """Grands chapitres proposés. COUNT : nombre de chapitres à répartir (variante par cours)."""

    COUNT: ClassVar[int] = 0
    groups: list[ChapterGroup] = Field(min_length=1, max_length=MAX_GROUPS)

    @model_validator(mode="after")
    def _covers_each_chapter_once_in_order(self) -> "Grouping":
        if self.COUNT:
            order = [n for g in self.groups for n in g.chapters]
            if order != list(range(1, self.COUNT + 1)):
                raise ValueError(
                    f"chaque chapitre de 1 à {self.COUNT} apparaît une fois, dans l'ordre, "
                    "et les grands chapitres se suivent"
                )
        return self

    @classmethod
    def for_chapters(cls, count: int) -> type["Grouping"]:
        return type("Grouping", (cls,), {"COUNT": count, "__module__": __name__})


def needs_conversion(course: Course) -> bool:
    """Ancien cours : un test, un examen ou un résumé express reste dans son plan."""
    if course.format != "cours":
        return False
    return any(
        m.kind != "module" or any(le.kind != "lesson" for le in m.lessons) for m in course.modules
    )


def fallback_grouping(levels: Sequence[CourseLevel]) -> Grouping:
    """Sans IA : chapitres regroupés dans l'ordre, en au plus 5 grands chapitres égaux."""
    count = len(levels)
    groups = min(MAX_GROUPS, max(1, math.ceil(count / 3)))
    size = math.ceil(count / groups)
    out: list[ChapterGroup] = []
    for start in range(0, count, size):
        chunk = levels[start : start + size]
        title = chunk[0].title if len(chunk) == 1 else f"{chunk[0].title} → {chunk[-1].title}"
        out.append(
            ChapterGroup(
                title=title[:200],
                chapters=list(range(start + 1, start + len(chunk) + 1)),
            )
        )
    return Grouping(groups=out)


def grouping_prompt(course: Course, levels: Sequence[CourseLevel]) -> str:
    lines = []
    for i, lv in enumerate(levels, 1):
        notions = f" (notions : {', '.join(lv.notions[:8])})" if lv.notions else ""
        lines.append(f"{i}. {lv.title} : {lv.description}{notions}")
    target = min(MAX_GROUPS, max(1, math.ceil(len(levels) / 2)))
    return (
        f"Cours : {course.title} (sujet : {course.topic}).\n"
        "Chapitres actuels, dans l'ordre :\n<chapitres>\n"
        + "\n".join(lines).replace("<", "‹").replace(">", "›")
        + "\n</chapitres>\n"
        f"Regroupe-les en grands chapitres logiques (au plus {MAX_GROUPS}, idéalement "
        f"{target} ou moins). Chaque chapitre va dans un seul grand chapitre, l'ordre des "
        "chapitres est gardé et les grands chapitres se suivent. Donne à chaque grand chapitre "
        "un titre court et une phrase de description."
    )


async def group_chapters(provider: Provider, course: Course, levels: list[CourseLevel]) -> Grouping:
    """Regroupement par l'IA ; repli dans l'ordre si elle échoue ou s'il n'y a qu'un chapitre."""
    if len(levels) <= 1:
        return fallback_grouping(levels)
    try:
        with meter.context(purpose="plan", **meter.of(course)):
            return await generate(
                provider,
                SYSTEM,
                grouping_prompt(course, levels),
                Grouping.for_chapters(len(levels)),
            )
    except AIError as exc:
        logger.warning("Regroupement du cours %s par l'IA impossible : %s", course.id, exc)
        return fallback_grouping(levels)


def _small_chapter(course: Course, big: CourseLevel, old: CourseLevel, position: int) -> Module:
    """Un ancien chapitre devient un petit chapitre : ses leçons (points à réviser) y passent."""
    lessons = [
        le
        for m in sorted(old.modules, key=lambda m: m.position)
        if m.kind == "module"
        for le in sorted(m.lessons, key=lambda le: le.position)
        if le.kind == "lesson"
    ]
    objectives = [o for m in old.modules if m.kind == "module" for o in m.objectives][:8]
    module = Module(
        course=course,
        course_level=big,
        position=position,
        kind="module",
        title=old.title[:300],
        objectives=objectives or list(old.notions[:8]),
        level=big.level,
        detail=False,
    )
    for j, lesson in enumerate(lessons):
        lesson.position = j
        lesson.module = module
    return module


def convert_course(session: Session, course: Course, core: Grouping) -> None:
    """Réorganise le cours (déjà regroupé) et recâble les séances de l'assistant."""
    levels = sorted(course.levels, key=lambda lv: lv.position)
    main = [lv for lv in levels if lv.part != FURTHER]
    further = [lv for lv in levels if lv.part == FURTHER]
    bigs: list[tuple[CourseLevel, list[CourseLevel]]] = []
    for g in core.groups:
        members = [main[n - 1] for n in g.chapters]
        notions = list(dict.fromkeys(n for lv in members for n in lv.notions))[:20]
        big = CourseLevel(
            course=course,
            level=course.level,
            title=g.title,
            description=g.description,
            notions=notions,
            part=members[0].part or "coeur",
            status="ready",
            position=len(levels) + len(bigs),  # au-delà des anciens, le temps de les retirer
        )
        bigs.append((big, members))
    if further:
        big = CourseLevel(
            course=course,
            level=course.level,
            title="Pour aller plus loin",
            description="Sujets autour du cours, à réviser si tu veux aller plus loin.",
            notions=list(dict.fromkeys(n for lv in further for n in lv.notions))[:20],
            part=FURTHER,
            status="ready",
            position=len(levels) + len(bigs),
        )
        bigs.append((big, further))
    session.add_all(big for big, _ in bigs)
    session.flush()
    for big, members in bigs:
        for j, old in enumerate(members):
            module = _small_chapter(course, big, old, j)
            session.add(module)
            session.flush()
            session.execute(
                update(CoachSession)
                .where(CoachSession.level_id == old.id)
                .values(level_id=big.id, module_id=module.id)
            )
    session.flush()
    # Tout ce qui reste sous les anciens chapitres (tests, examens, résumés) part avec eux.
    new_modules = {id(m) for big, _ in bigs for m in big.modules}
    for m in list(course.modules):
        if id(m) not in new_modules:
            session.delete(m)
    for old in levels:
        session.delete(old)
    session.flush()
    for i, (big, _) in enumerate(bigs):
        big.position = i
    course.level_auto = True
    course.full_generation = False
    course.kept_modules = None
    session.commit()


ProviderFor = Callable[[Session, User], Provider | None]


async def convert_all(
    factory: Callable[[], Session],
    provider_for: ProviderFor,
    say: Callable[[str], None] = print,
) -> int:
    """Convertit tous les anciens cours ; renvoie leur nombre."""
    with factory() as session:
        ids = session.scalars(select(Course.id).where(Course.format == "cours")).all()
    done = 0
    for course_id in ids:
        with factory() as session:
            course = session.get(Course, course_id)
            if course is None or not needs_conversion(course):
                continue
            levels = [
                lv for lv in sorted(course.levels, key=lambda lv: lv.position) if lv.part != FURTHER
            ]
            if not levels:
                say(f"Cours {course.id} « {course.title} » laissé tel quel : aucun chapitre.")
                continue
            # Un cours qui échoue n'empêche pas de convertir les suivants (il est repris à la
            # prochaine mise à jour).
            try:
                user = session.get(User, course.user_id) if course.user_id is not None else None
                provider = provider_for(session, user) if user is not None else None
                if provider is None:
                    grouping = fallback_grouping(levels)
                    how = "regroupés dans l'ordre (pas d'IA)"
                else:
                    grouping = await group_chapters(provider, course, levels)
                    how = "regroupés par l'IA"
                convert_course(session, course, grouping)
            except Exception as exc:
                session.rollback()
                logger.exception("Conversion du cours %s impossible", course_id)
                say(f"Cours {course_id} non converti ({exc}) : repris à la prochaine mise à jour.")
                continue
            say(
                f"Cours {course.id} « {course.title} » converti : {len(levels)} chapitres "
                f"{how} en {len(grouping.groups)} grands chapitres."
            )
            done += 1
    return done


def _owner_ai(session: Session, user: User) -> Provider | None:
    """IA de l'assistant du propriétaire (réglage, sinon IA principale) ; None si aucune."""
    from app.ai.routes import _ai_set, use_provider
    from app.config import get_settings
    from app.db import get_sessionmaker

    settings = get_settings()
    try:
        ai = _ai_set(session, settings, user, get_sessionmaker())
    except AIError:
        return None
    if ai is None:
        return None
    return use_provider(ai.main, ("coach",), None, session, settings, user, get_sessionmaker())


def main() -> None:
    from app.db import get_sessionmaker

    logging.basicConfig(level=logging.WARNING)
    count = asyncio.run(convert_all(get_sessionmaker(), _owner_ai))
    print(f"Conversion des cours : {count} cours converti(s).")


if __name__ == "__main__":
    main()
