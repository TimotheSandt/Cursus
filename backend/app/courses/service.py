"""Logique métier des cours : génération et progression."""

import logging
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ColumnElement, delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.ai.base import AIError, Provider, generate
from app.ai.roles import label_of
from app.courses import context, framing, prompts, regenerate
from app.courses.blocks import (
    ExamContent,
    LessonContent,
    RecapContent,
    TestContent,
    rank_defects,
)
from app.courses.classify import clean_discipline
from app.courses.plan import (
    FURTHER,
    ChaptersOutline,
    CourseOutline,
    KeepChoice,
    LevelOutline,
    LevelPlan,
    ModulePlan,
    NewChapter,
    RevisionPlan,
    route_label,
)
from app.courses.schemas import LEVEL_ORDER
from app.documents import service as documents
from app.images.resolve import resolve_images
from app.learning.rules import match_notions
from app.mcq import rank_prompt
from app.models import (
    Course,
    CourseLevel,
    CourseReader,
    CourseUnlock,
    Document,
    Flashcard,
    FlashcardState,
    Lesson,
    LessonAdaptation,
    LessonProgress,
    LessonView,
    Mistake,
    Module,
)
from app.papers import service as papers
from app.papers.client import PaperSearchError
from app.profile.memory import memory_prompt
from app.usage import meter
from app.workshop import service as workshops

logger = logging.getLogger(__name__)

PASS_RATIO = 0.7
EXAM_TITLE = "Examen du niveau"
CHAPTER_EXAM_TITLE = "Examen du chapitre"
RECAP_TITLE = "Résumé express"


def _with_memory(prompt: str, memory: str) -> str:
    """Ajoute la mémoire (préférences de l'auteur, remarques validées) à la consigne."""
    return f"{prompt}\n\n{memory}" if memory else prompt


def level_end(course: Course) -> str:
    return course.level_end or course.level


def level_bounds(format_: str, level: str, end: str | None) -> tuple[str, str]:
    """Niveaux de départ et d'arrivée d'un nouveau plan. Un parcours commence toujours par les
    bases et finit au niveau expert, quoi que demande le client (demande de Timothe,
    2026-12-25) : l'élève s'arrête quand il veut, ou passe un niveau par son résumé express."""
    if format_ == "parcours":
        return LEVEL_ORDER[0], LEVEL_ORDER[-1]
    return level, end or level


def new_course(
    session: Session,
    provider_name: str,
    user_id: int,
    topic: str,
    level: str,
    level_end_: str,
    document_ids: list[int],
    full_generation: bool,
    use_papers: bool = False,
    brief: str | None = None,
    ai_options: dict[str, Any] | None = None,
    format_: str = "parcours",
    level_auto: bool = False,
) -> Course:
    """Crée le cours sans plan (état « planning ») : le plan est généré en arrière-plan.
    `level_auto` : cours en chapitres dont l'IA choisit le niveau."""
    course = Course(
        user_id=user_id,
        format=format_,
        level_auto=level_auto and format_ == "cours",
        documents=owned_documents(session, user_id, document_ids),
        topic=topic,
        level=level,
        level_end=level_end_,
        title=topic,
        description="",
        provider=provider_name,
        status="planning",
        full_generation=full_generation,
        use_papers=use_papers,
        brief=(brief or "").strip() or None,
        ai_options=ai_options or None,
    )
    session.add(course)
    session.commit()
    return course


class ReorientRefused(Exception):
    """Réorientation impossible ; le message dit pourquoi (montré à l'auteur)."""


def reorient(
    session: Session,
    course: Course,
    brief: str,
    level: str,
    level_end_: str,
    generate_all: bool,
    level_auto: bool | None = None,
    keep: regenerate.Keep = "parts",
    modernize: bool = False,
    docs: list[Document] | None = None,
) -> None:
    """Prépare un nouveau plan (CAD-03, CAD-06) : nouvelles attentes (`brief` vide : celles d'avant
    restent), nouveautés de Cursus (`modernize`) ou nouvelles sources (`docs`).

    Le plan, les leçons et la progression de tous sur ce cours sont remplacés au prochain
    plan (lancé par la route, en arrière-plan). Avec `keep` = « parts », l'IA choisit des modules
    à garder, replacés tels quels (contenu et progression) dans le nouveau plan. Interdit sur un
    cours public : la réorientation se fait avant de publier."""
    if course.visibility == "public":
        raise ReorientRefused(
            "Ce cours est dans le catalogue : régénère-le avant de le publier (ou retire-le "
            "d'abord du catalogue)."
        )
    # Choix des parties à garder : fait par l'IA au début du nouveau plan (None : à faire).
    course.kept_modules = None if keep == "parts" else {}
    # Les parties faites dans une version encore plus ancienne restent connues.
    course.regeneration = {
        **(course.regeneration or {}),
        "keep": keep,
        "modernize": modernize,
    }
    course.brief = brief.strip() or course.brief
    if docs is not None:
        course.documents = docs
    course.level = level
    # Cours en chapitres : l'IA choisit toujours le niveau au nouveau plan.
    course.level_auto = is_chapters(course)
    # Un cours en chapitres n'a qu'un niveau.
    course.level_end = level if is_chapters(course) else level_end_
    course.full_generation = generate_all and not is_chapters(course)
    course.status = "planning"
    course.error = None
    # Le classement visait des leçons qui vont disparaître.
    course.sources_ranking = None
    session.commit()


def kept_modules(course: Course, position: int | None = None) -> list[Module]:
    """Modules gardés à la réorientation, pas encore replacés (`position` : seulement ceux
    destinés à ce niveau), dans leur ancien ordre."""
    wanted = course.kept_modules or {}
    found = [
        m
        for m in course.modules
        if str(m.id) in wanted and (position is None or wanted[str(m.id)] == position)
    ]
    return sorted(
        found, key=lambda m: (m.course_level.position if m.course_level else -1, m.position)
    )


async def _choose_kept(session: Session, provider: Provider, course: Course) -> None:
    """Réorientation : l'IA choisit les modules déjà écrits qui servent encore la nouvelle
    direction (rien à choisir pour un cours neuf)."""
    candidates = sorted(
        (
            m
            for m in course.modules
            if m.kind == "module" and any(le.blocks is not None for le in m.lessons)
        ),
        key=lambda m: (m.course_level.position if m.course_level else 0, m.position),
    )
    if not candidates:
        return
    parts = [
        (n, m.title, m.level or "", [le.title for le in m.lessons])
        for n, m in enumerate(candidates, 1)
    ]
    levels = level_range_text(course)
    modern = bool((course.regeneration or {}).get("modernize"))
    blocks = {n: regenerate.block_names(m) for n, m in enumerate(candidates, 1)} if modern else None
    keep = prompts.keep_prompt(
        course.topic, levels, parts, blocks, regenerate.BLOCK_NAMES.values() if modern else ()
    )
    with meter.context(purpose="plan", **meter.of(course)):
        choice = await generate(
            provider,
            prompts.PLAN_SYSTEM,
            prompts.with_brief(keep, course.brief),
            KeepChoice,
        )
    chosen = [candidates[n - 1] for n in dict.fromkeys(choice.keep) if 1 <= n <= len(candidates)]
    # Enregistré tout de suite, même vide ({} : rien à garder) : si le plan échoue ensuite,
    # « Relancer » reprend ce choix sans rappeler l'IA (et sans qu'il change).
    course.kept_modules = {str(m.id): None for m in chosen}
    session.commit()


def level_range_text(course: Course) -> str:
    end = level_end(course)
    return course.level if end == course.level else f"{course.level} à {end}"


def _kept_outline(modules: list[Module]) -> list[tuple[str, str, list[str]]]:
    return [(m.title, m.level or "", [le.title for le in m.lessons]) for m in modules]


def _closest_level(module: Module, levels: list[LevelOutline]) -> int:
    """Niveau du nouveau plan où replacer un module gardé : le plus proche de son niveau de
    base ; à égalité (chemins séparés), celui dont il travaille le plus de notions, sinon le
    premier."""
    rank = LEVEL_ORDER.index(module.level) if module.level in LEVEL_ORDER else 0
    texts = [module.title, *(le.title for le in module.lessons)]
    texts += [n for le in module.lessons for n in le.notions or []]
    return min(
        range(len(levels)),
        key=lambda i: (
            abs(LEVEL_ORDER.index(levels[i].level) - rank),
            -len(match_notions(texts, levels[i].notions)) if levels[i].path else 0,
        ),
    )


async def plan_course(session: Session, provider: Provider, course: Course) -> None:
    """Découpe le cours en niveaux (étapes), chacun « planning » jusqu'à son plan détaillé.

    Réorientation : l'IA choisit d'abord les modules à garder, détachés de l'ancien plan
    (avec leurs leçons et la progression), puis rattachés au plan détaillé du nouveau niveau
    qui leur correspond."""
    start, end = course.level, level_end(course)
    if course.kept_modules is None:
        await _choose_kept(session, provider, course)
    kept = kept_modules(course)
    extracts = documents.format_passages(
        documents.overview(session, [d.id for d in course.documents])
    )
    if course.use_papers:
        try:
            await papers.attach_to_course(session, provider, course)
        except (PaperSearchError, AIError) as exc:
            # Étape facultative : sans papiers, le cours se fait quand même. Une IA en panne
            # (quota, clé) fera de toute façon échouer le plan juste après, avec son message.
            logger.warning("Papiers du cours %s : %s", course.id, exc)
    if is_chapters(course):
        await _plan_chapters(session, provider, course, extracts, kept)
        return
    with meter.context(purpose="plan", **meter.of(course)):
        outline = await generate(
            provider,
            prompts.PLAN_SYSTEM,
            _with_memory(
                prompts.with_brief(
                    prompts.outline_prompt(
                        course.topic, start, end, extracts, papers.format_for_prompt(course)
                    )
                    + _regeneration_part(course)
                    + prompts.kept_part(_kept_outline(kept)),
                    course.brief,
                ),
                memory_prompt(session, course.user_id, course.topic),
            ),
            CourseOutline.for_range(start, end),
        )
    _remember_done_parts(session, course, kept)
    _drop_old_plan(session, course, kept)
    course.levels = [
        CourseLevel(
            position=i,
            level=lv.level,
            title=lv.title,
            description=lv.description,
            notions=lv.notions,
            path=lv.path,
            status="planning",
        )
        for i, lv in enumerate(outline.levels)
    ]
    course.kept_modules = {str(m.id): _closest_level(m, outline.levels) for m in kept} or None
    course.title = outline.title
    course.description = outline.description
    course.domain = outline.domain
    course.discipline = clean_discipline(outline.discipline)
    course.status = "ready"
    course.error = None
    session.commit()


def _regeneration_part(course: Course) -> str:
    """Pour l'IA : ce qu'on reprend de l'ancien cours en le régénérant (vide : cours neuf)."""
    choice = course.regeneration or {}
    if not choice:
        return ""
    text = prompts.MODERNIZE_PART if choice.get("modernize") else ""
    # Un nouveau plan relancé après un échec voit toujours l'ancien cours, encore en place.
    if choice.get("keep") != "none" and course.modules:
        text = prompts.ideas_part(outline_text(course)) + text
    return text


def _remember_done_parts(session: Session, course: Course, kept: list[Module]) -> None:
    """Avant de remplacer le plan d'un parcours régénéré : qui avait fait quoi, pour signaler les
    niveaux du nouveau qui s'en rapprochent."""
    if course.regeneration is None or not course.modules:
        return
    ids = [le.id for le in ordered_lessons(course)]
    users = session.scalars(
        select(LessonProgress.user_id).where(LessonProgress.lesson_id.in_(ids)).distinct()
    )
    kept_ids = {m.id for m in kept}
    modules = [
        m for lv in course.levels for m in lv.modules if m.kind == "module" and m.id not in kept_ids
    ]
    done: dict[int, set[int]] = {m.id: set() for m in modules}
    before = (course.regeneration.get("done") or {}).keys()
    for user_id in {*users, *(int(u) for u in before)}:
        progress = progress_of(session, user_id, course)
        seen = regenerate.seen_parts(course, user_id)
        for m in modules:
            level = m.course_level
            if (
                module_cleared(m, progress)
                or (level is not None and validated_by(level, progress) is not None)
                or regenerate.was_seen(m, seen)
            ):
                done[m.id].add(user_id)
    course.regeneration = {
        **course.regeneration,
        **regenerate.old_parts((m, done[m.id]) for m in modules),
    }


def already_seen(level: CourseLevel, progress: "Progress", seen: set[int]) -> bool:
    """Niveau d'un parcours régénéré presque identique à ce que ce compte avait déjà fait : le
    résumé express puis l'examen suffisent. Simple indication, rien n'est validé d'office."""
    modules = [m for m in level.modules if m.kind == "module"]
    if is_chapters(level.course) or not any(regenerate.was_seen(m, seen) for m in modules):
        return False
    if validated_by(level, progress) is not None:
        return False
    known = [m for m in modules if regenerate.was_seen(m, seen) or module_cleared(m, progress)]
    return len(known) >= regenerate.SEEN_RATIO * len(modules)


def _drop_old_plan(session: Session, course: Course, kept: list[Module]) -> None:
    """Ancien plan (relance après échec, réorientation) : ses leçons disparaissent, et la
    progression de chacun sur elles aussi (explicite : toutes les bases n'appliquent pas
    ON DELETE CASCADE), ainsi que les cartes de mémorisation tirées de ces leçons (les cartes
    ajoutées à la main restent). Les modules gardés (`kept`) sont seulement détachés de leur
    niveau, avec leurs leçons, leur progression et leurs cartes, en attente de leur place dans
    le nouveau plan."""
    kept_ids = {m.id for m in kept}
    old_ids = [le.id for m in course.modules if m.id not in kept_ids for le in m.lessons]
    if old_ids:
        old_cards = select(Flashcard.id).where(Flashcard.lesson_id.in_(old_ids))
        session.execute(delete(FlashcardState).where(FlashcardState.card_id.in_(old_cards)))
        for table in (LessonProgress, LessonView, LessonAdaptation, Mistake, Flashcard):
            session.execute(delete(table).where(table.lesson_id.in_(old_ids)))
    for module in list(course.modules):
        if module.id in kept_ids:
            # Ordre global de l'ancien cours figé avant le détachement (niveau, puis rang).
            old_level = module.course_level.position if module.course_level else 0
            module.position = old_level * 1000 + module.position
            module.course_level = None
        else:
            session.delete(module)
    session.flush()


def is_chapters(course: Course) -> bool:
    """Cours en chapitres (un seul niveau, pour travailler un cours ou réviser un examen), et
    non parcours en niveaux. Chaque chapitre a l'essentiel, puis des détails facultatifs."""
    return course.format == "cours"


def is_claude(course: Course) -> bool:
    """Cours dont l'écriture est confiée à l'app Claude de son auteur (voir app/claude_app)."""
    return bool((course.ai_options or {}).get("claude_app"))


def essentials(level: CourseLevel) -> list[Module]:
    """Cours en chapitres : modules de l'essentiel du chapitre (ceux qui font avancer)."""
    return [m for m in level.modules if m.kind == "module" and not m.detail]


# Chapitre « pour aller plus loin » pas encore préparé : son plan se fait à la demande.
TODO = "todo"


def is_further(level: CourseLevel) -> bool:
    """Chapitre de la partie « pour aller plus loin » (facultative, hors du cours)."""
    return level.part == FURTHER


def core_levels(course: Course) -> list[CourseLevel]:
    """Niveaux (ou chapitres) du cours lui-même, sans la partie « pour aller plus loin » : ce
    qui compte pour finir le cours, et ce que « Tout générer » écrit."""
    return [lv for lv in course.levels if not is_further(lv)]


# --- Parcours qui se sépare en plusieurs chemins (NIV-07) ---------------------------------


# Route d'un chemin : les noms pris à chaque séparation ; () : le tronc commun.
Path = tuple[str, ...]


def path_of(level: CourseLevel) -> Path:
    return tuple(level.path or ())


def leads_to(path: Path, other: Path) -> bool:
    """On passe par `path` pour suivre `other` (ou c'est le même chemin)."""
    return other[: len(path)] == path


def paths_of(course: Course) -> dict[Path, list[CourseLevel]]:
    """Niveaux propres à chaque chemin, dans l'ordre (vide : le parcours ne se sépare pas). Un
    chemin qui se sépare à son tour y est, avec ses niveaux d'avant la séparation."""
    out: dict[Path, list[CourseLevel]] = {}
    for lv in core_levels(course):
        if lv.path:
            out.setdefault(path_of(lv), []).append(lv)
    return out


def next_paths(paths: Mapping[Path, Any], path: Path) -> list[Path]:
    """Chemins entre lesquels choisir au bout de `path`."""
    return [p for p in paths if p[:-1] == path]


def full_routes(course: Course) -> list[Path]:
    """Routes complètes du parcours : un bout de chemin chacune."""
    paths = paths_of(course)
    return [p for p in paths if not next_paths(paths, p)]


def levels_to(course: Course, path: Path) -> list[CourseLevel]:
    """Niveaux d'une route, du début du tronc commun au bout de `path`."""
    return [lv for lv in core_levels(course) if leads_to(path_of(lv), path)]


def route_levels(level: CourseLevel) -> list[CourseLevel]:
    """Niveaux liés à un niveau : ceux par où on y arrive, et tous ceux où il mène (les autres
    chemins n'y sont pas : l'élève ne les a peut-être pas suivis)."""
    here = path_of(level)
    return [
        lv
        for lv in level.course.levels
        if leads_to(path_of(lv), here) or leads_to(here, path_of(lv))
    ]


def _path_text(level: CourseLevel) -> str:
    """Pour l'IA : place du niveau dans un parcours qui se sépare (vide sinon)."""
    paths = paths_of(level.course)
    here = path_of(level)
    others = [
        route_label(p)
        for i in range(len(here))
        for p in next_paths(paths, here[:i])
        if p != here[: i + 1]
    ]
    return prompts.path_part(here, others, [p[-1] for p in next_paths(paths, here)])


async def _plan_chapters(
    session: Session, provider: Provider, course: Course, extracts: str, kept: list[Module]
) -> None:
    """Découpe un cours en chapitres, tous au niveau du cours (choisi par l'IA si l'élève ne
    l'a pas donné ; à partir de deux documents, chacun garde ses propres chapitres), plus la
    partie « pour aller plus loin ». Un module gardé à la réorientation retrouve le chapitre
    de même rang (le dernier du cours s'il y en a moins)."""
    names = [d.filename for d in course.documents]
    schema = ChaptersOutline.for_documents(names) if len(names) >= 2 else ChaptersOutline
    if course.level_auto:
        schema = schema.with_level()
    with meter.context(purpose="plan", **meter.of(course)):
        outline = await generate(
            provider,
            prompts.PLAN_SYSTEM,
            _with_memory(
                prompts.with_brief(
                    prompts.chapters_outline_prompt(
                        course.topic,
                        None if course.level_auto else course.level,
                        extracts,
                        papers.format_for_prompt(course),
                        names,
                    )
                    + _regeneration_part(course)
                    + prompts.kept_part(_kept_outline(kept)),
                    course.brief,
                ),
                memory_prompt(session, course.user_id, course.topic),
            ),
            schema,
        )
    old_rank = {m.id: m.course_level.position if m.course_level else 0 for m in kept}
    _drop_old_plan(session, course, kept)
    last = len(outline.chapters) - 1
    course.kept_modules = {str(m.id): min(old_rank[m.id], last) for m in kept} or None
    if course.level_auto and outline.level is not None:
        course.level = course.level_end = outline.level
    core = [
        CourseLevel(
            level=course.level,
            title=ch.title,
            description=ch.description,
            notions=ch.notions,
            part=ch.part,
            status="planning",
        )
        for ch in outline.chapters
    ]
    further = [
        CourseLevel(
            level=course.level,
            title=ch.title,
            description=ch.description,
            notions=ch.notions,
            part=FURTHER,
            status=TODO,
        )
        for ch in outline.further
    ]
    course.levels = core + further
    for i, level in enumerate(course.levels):
        level.position = i
    course.title = outline.title
    course.description = outline.description
    course.domain = outline.domain
    course.discipline = clean_discipline(outline.discipline)
    course.status = "ready"
    course.error = None
    session.commit()


async def new_chapter(
    session: Session, provider: Provider, course: Course, subject: str, further: bool = False
) -> CourseLevel:
    """Ajoute un chapitre à un cours en chapitres : à la fin du cours, ou à la fin de la
    partie « pour aller plus loin » (son plan reste à faire)."""
    with meter.context(purpose="plan", **meter.of(course)):
        chapter = await generate(
            provider,
            prompts.PLAN_SYSTEM,
            _with_memory(
                prompts.with_brief(
                    prompts.new_chapter_prompt(
                        course.topic,
                        course.title,
                        course.level,
                        [(lv.title, lv.notions) for lv in course.levels],
                        subject,
                        further,
                    ),
                    course.brief,
                ),
                memory_prompt(session, course.user_id, course.topic),
            ),
            NewChapter,
        )
    level = CourseLevel(
        level=course.level,
        title=chapter.title,
        description=chapter.description,
        notions=chapter.notions,
        part=FURTHER if further else chapter.part,
        status="planning",
    )
    levels = list(course.levels)
    # Un chapitre du cours se place avant la partie « pour aller plus loin ».
    index = len(levels) if further else len(core_levels(course))
    levels.insert(index, level)
    course.levels = levels
    for i, lv in enumerate(levels):
        lv.position = i
    session.commit()
    return level


def _unit(course: Course) -> str:
    return "Chapitre" if is_chapters(course) else "Étape"


def _map_for_plan(course: Course, level: CourseLevel) -> str:
    """Modules et leçons déjà prévus dans les autres niveaux : le plan ne les refait pas.
    Sur un chemin, les autres chemins n'y sont pas : l'élève ne les a peut-être pas suivis."""
    levels = route_levels(level)
    others = [lv for lv in levels if lv.id != level.id]
    if not any(m.kind == "module" for lv in others for m in lv.modules):
        return ""  # Rien de planifié ailleurs : les notions des autres étapes suffisent.
    text = context.course_map(levels, _unit(course), level, include_here=False)
    return context.map_part(text, planning=True)


def _steps(levels: list[CourseLevel]) -> list[tuple[str, str, list[str]]]:
    return [(lv.level, lv.title, lv.notions) for lv in levels]


async def plan_level(session: Session, provider: Provider, level: CourseLevel) -> None:
    """Plan détaillé d'un niveau : résumé express, modules (leçons + test), examen du niveau.

    Les modules gardés à la réorientation destinés à ce niveau viennent juste après le résumé
    express, tels quels ; l'IA planifie le reste autour."""
    course = level.course
    kept = kept_modules(course, course.levels.index(level))
    extracts = documents.format_passages(
        documents.search(
            session, [d.id for d in course.documents], f"{level.title} {' '.join(level.notions)}"
        )
    )
    if is_chapters(course):
        await _plan_chapter(session, provider, level, kept, extracts)
        return
    route = route_levels(level)
    path_text = _path_text(level)
    with meter.context(purpose="plan", **meter.of(course, level)):
        plan = await generate(
            provider,
            prompts.PLAN_SYSTEM,
            _with_memory(
                prompts.with_brief(
                    prompts.level_plan_prompt(
                        course.topic,
                        course.title,
                        _steps(route),
                        route.index(level),
                        extracts,
                        papers.format_for_prompt(course),
                        chapters=is_chapters(course),
                        path_text=path_text,
                    )
                    + prompts.kept_part(_kept_outline(kept), in_level=True)
                    + _map_for_plan(course, level)
                    + prompts.already_done_part(
                        [
                            (p["n"], p["title"], p["lessons"])
                            for p in (course.regeneration or {}).get("parts", [])
                        ]
                    ),
                    course.brief,
                ),
                memory_prompt(session, course.user_id, course.topic),
            ),
            LevelPlan,
        )
    for module in list(level.modules):
        session.delete(module)
    session.flush()

    def make_module(position: int, kind: str, title: str, objectives: list[str]) -> Module:
        return Module(
            course=course,
            course_level=level,
            position=position,
            kind=kind,
            title=title,
            objectives=objectives,
            level=level.level,
        )

    unit = "chapitre" if is_chapters(course) else "niveau"
    recap = make_module(
        0, "recap", RECAP_TITLE, [f"Revoir l'essentiel du {unit} en quelques minutes"]
    )
    recap.lessons = [
        Lesson(
            position=0,
            kind="recap",
            title=f"{RECAP_TITLE} : {level.title}",
            summary=f"Tout le {unit} en accéléré, une fiche de rappel à la fin, puis l'examen.",
        )
    ]
    modules = [recap]
    for module in kept:
        module.course_level = level
        module.position = len(modules)
        module.level = level.level
        # Tronc commun : l'ancienne branche n'existe pas forcément dans le nouveau plan, et le
        # module passe avant ses modules (tronc d'abord, puis les branches).
        module.branch = None
        for lesson in module.lessons:
            if lesson.kind == "lesson":
                lesson.notions = (
                    match_notions(lesson.notions or [lesson.title], level.notions) or None
                )
        modules.append(module)
    if kept:
        left = {
            k: v for k, v in (course.kept_modules or {}).items() if v != course.levels.index(level)
        }
        course.kept_modules = left or None
    offset = len(modules) - 1
    for i, m in enumerate(plan.modules, 1 + offset):
        regular = make_module(i, "module", m.title, m.objectives)
        regular.simple = m.simple
        regular.difficulty = m.difficulty
        # Déjà nettoyée par ModulePlan. Pas de branche en plus dans un parcours à chemins.
        regular.branch = None if path_text else m.branch
        regular.similar_to = regenerate.known_numbers(course, m.like_old)
        regular.lessons = [
            *(
                Lesson(
                    position=j,
                    kind="lesson",
                    title=lp.title,
                    summary=lp.summary,
                    # Aucune notion reconnue : rattachement par les mots du titre (None).
                    notions=match_notions(lp.notions, level.notions) or None,
                )
                for j, lp in enumerate(m.lessons)
            ),
            Lesson(
                position=len(m.lessons),
                kind="test",
                title=f"Test : {m.title}",
                summary="Vérifie que les objectifs du module sont acquis.",
            ),
        ]
        modules.append(regular)
    exam_title = CHAPTER_EXAM_TITLE if is_chapters(course) else EXAM_TITLE
    exam = make_module(
        len(modules), "exam", exam_title, [f"Mobiliser toutes les notions du {unit}"]
    )
    exam.lessons = [
        Lesson(
            position=0,
            kind="exam",
            title=f"{exam_title} : {level.title}",
            summary=f"Toutes les notions du {unit}.",
        )
    ]
    modules.append(exam)
    session.add_all(modules)
    level.status = "ready"
    level.error = None
    session.commit()
    session.refresh(level)


def _new_module(
    level: CourseLevel, position: int, plan: ModulePlan, detail: bool, test: bool
) -> Module:
    """Module planifié par l'IA, avec ses leçons et (si `test`) son test de fin."""
    module = Module(
        course=level.course,
        course_level=level,
        position=position,
        kind="module",
        title=plan.title,
        objectives=plan.objectives,
        level=level.level,
        simple=plan.simple,
        difficulty=plan.difficulty,
        detail=detail,
    )
    module.lessons = [
        Lesson(
            position=j,
            kind="lesson",
            title=lp.title,
            summary=lp.summary,
            notions=match_notions(lp.notions, level.notions) or None,
        )
        for j, lp in enumerate(plan.lessons)
    ]
    if test:
        module.lessons.append(
            Lesson(
                position=len(plan.lessons),
                kind="test",
                title=f"Test : {plan.title}",
                summary="Vérifie que l'essentiel est acquis.",
            )
        )
    return module


async def _plan_chapter(
    session: Session, provider: Provider, level: CourseLevel, kept: list[Module], extracts: str
) -> None:
    """Grand chapitre d'un cours : ses petits chapitres (modules), l'essentiel puis les
    détails facultatifs, chacun avec les points à réviser (leçons jamais écrites à l'avance).
    Ni test, ni examen, ni résumé express. Un module gardé à la réorientation compte dans
    l'essentiel."""
    course = level.course
    with meter.context(purpose="plan", **meter.of(course, level)):
        plan = await generate(
            provider,
            prompts.PLAN_SYSTEM,
            _with_memory(
                prompts.with_brief(
                    prompts.chapter_plan_prompt(
                        course.topic,
                        course.title,
                        _steps(course.levels),
                        course.levels.index(level),
                        extracts,
                        papers.format_for_prompt(course),
                    )
                    + prompts.kept_part(_kept_outline(kept), in_level=True)
                    + _map_for_plan(course, level),
                    course.brief,
                ),
                memory_prompt(session, course.user_id, course.topic),
            ),
            RevisionPlan,
        )
    for module in list(level.modules):
        session.delete(module)
    session.flush()
    modules: list[Module] = []
    for module in kept:
        module.course_level = level
        module.position = len(modules)
        module.level = level.level
        module.branch = None
        module.detail = False
        modules.append(module)
    if kept:
        left = {
            k: v for k, v in (course.kept_modules or {}).items() if v != course.levels.index(level)
        }
        course.kept_modules = left or None
    # Pas de test ni d'examen : un cours se révise avec l'assistant, petit chapitre par petit
    # chapitre ; ses « leçons » sont les points à revoir, jamais écrites à l'avance.
    for m in plan.essentials:
        modules.append(_new_module(level, len(modules), m, detail=False, test=False))
    for m in plan.details:
        modules.append(_new_module(level, len(modules), m, detail=True, test=False))
    session.add_all(modules)
    level.status = "ready"
    level.error = None
    session.commit()
    session.refresh(level)


def framing_sources(session: Session, docs: list[Document], course: Course | None = None) -> str:
    """Ce que lit l'IA de la discussion de cadrage ou de réorientation : une vue d'ensemble des
    documents et pages web fournis, et les papiers déjà trouvés pour le cours."""
    extracts = documents.format_passages(
        documents.overview(session, [d.id for d in docs], budget=framing.SOURCES_BUDGET)
    )
    listed = papers.format_for_prompt(course) if course is not None else ""
    if listed:
        listed = (
            "Papiers scientifiques du cours :\n<papiers>\n"
            + listed.replace("<", "‹").replace(">", "›")
            + "\n</papiers>"
        )
    return "\n\n".join(part for part in (extracts, listed) if part)


def owned_documents(
    session: Session, user_id: int, ids: list[int], course: Course | None = None
) -> list[Document]:
    """Les documents du compte (LookupError si l'un n'existe pas ou n'est pas à lui) ; ceux qui
    sont déjà dans `course` sont admis aussi, quel que soit l'auteur qui les a ajoutés."""
    stmt = select(Document).where(Document.id.in_(ids), Document.user_id == user_id)
    found = list(session.scalars(stmt)) if ids else []
    if course is not None:  # document déjà dans le cours, ajouté par un autre auteur
        known = {d.id for d in found}
        found += [d for d in course.documents if d.id in ids and d.id not in known]
    missing = set(ids) - {d.id for d in found}
    if missing:
        raise LookupError(f"Documents introuvables : {sorted(missing)}")
    return found


# Chargement d'un cours avec ses niveaux, modules et leçons (évite une requête par module).
COURSE_LOAD = (
    selectinload(Course.levels).selectinload(CourseLevel.modules).selectinload(Module.lessons),
)


def readable(user_id: int) -> ColumnElement[bool]:
    """Cours visibles par un compte : les siens, ceux qu'il suit, et les cours publics."""
    followed = select(CourseReader.course_id).where(CourseReader.user_id == user_id)
    return or_(Course.user_id == user_id, Course.visibility == "public", Course.id.in_(followed))


def list_courses(session: Session, user_id: int) -> list[Course]:
    """« Mes cours » : ceux du compte et ceux qu'il suit."""
    followed = select(CourseReader.course_id).where(CourseReader.user_id == user_id)
    stmt = (
        select(Course)
        .where(or_(Course.user_id == user_id, Course.id.in_(followed)))
        .options(*COURSE_LOAD)
        .order_by(Course.created_at.desc())
    )
    return list(session.scalars(stmt))


def get_course(session: Session, user_id: int, course_id: int) -> Course | None:
    stmt = select(Course).where(Course.id == course_id, readable(user_id)).options(*COURSE_LOAD)
    return session.scalars(stmt).first()


def get_lesson(session: Session, user_id: int, lesson_id: int) -> Lesson | None:
    stmt = select(Lesson).join(Module).join(Course).where(Lesson.id == lesson_id, readable(user_id))
    return session.scalars(stmt).first()


def role(session: Session, course: Course, user_id: int) -> str:
    """« owner » (créateur), « author » (co-auteur), « reader » (suit le cours) ou « visitor »
    (cours public non suivi)."""
    if course.user_id == user_id:
        return "owner"
    reader = session.get(CourseReader, (course.id, user_id))
    if reader is None:
        return "visitor"
    return "author" if reader.via == "author" else "reader"


def can_write(role: str) -> bool:
    """Ce rôle fait-il écrire et modifie-t-il le cours ?"""
    return role in ("owner", "author")


def level_lessons(level: CourseLevel) -> list[Lesson]:
    """Tout le contenu d'un niveau, dans l'ordre : résumé express, modules, examen."""
    return [lesson for module in level.modules for lesson in module.lessons]


def ordered_lessons(course: Course) -> list[Lesson]:
    """Tout le contenu du cours, niveau par niveau (résumés express compris)."""
    return [lesson for level in course.levels for lesson in level_lessons(level)]


def outline_text(course: Course) -> str:
    """Plan du cours en texte : niveaux, modules et leçons (pour l'IA)."""
    lines = [f"Sujet : {course.topic}", f"Titre : {course.title}", course.description]
    for lv in course.levels:
        where = f", chemin « {route_label(lv.path)} »" if lv.path else ""
        lines.append(f"Niveau « {lv.title} » ({lv.level}{where})")
        for m in lv.modules:
            lines.append(f"- {m.title} : " + " ; ".join(le.title for le in m.lessons))
    return "\n".join(lines)


def author_steps_left(course: Course, progress: "Progress") -> int:
    """Étapes que l'auteur doit encore faire avant de publier : toutes les leçons, tous les
    tests et examens, réussis ou non, de chaque branche (pas les résumés express, qui ne
    font que reprendre le niveau), sauf les chapitres facultatifs « pour aller plus loin » et
    les détails d'un cours en chapitres. Une étape mise à jour depuis qu'il l'a faite est à
    refaire. Un cours (en chapitres) n'a pas d'étape : il se révise avec l'assistant."""
    if is_chapters(course):
        return 0
    return sum(
        1
        for le in path_lessons(course)
        if not is_further(lesson_level(le))
        and not le.module.detail
        # Q9 : faite suffit, sans obligation de réussite (un test raté compte comme fait).
        and (le.id not in progress or updated_since(le, progress[le.id]))
    )


def path_lessons(course: Course) -> list[Lesson]:
    """Le parcours normal, sans les résumés express (on y accède depuis la page du niveau).

    Cours en chapitres : d'abord l'essentiel de tous les chapitres (le tour du cours), puis
    chapitre par chapitre son examen et ses détails, puis « pour aller plus loin »."""
    lessons = [le for le in ordered_lessons(course) if le.kind != "recap"]
    if not is_chapters(course):
        return lessons

    def first_pass(le: Lesson) -> bool:
        return le.module.kind == "module" and not le.module.detail

    core = {lv.id for lv in core_levels(course)}
    tour = [le for le in lessons if lesson_level(le).id in core and first_pass(le)]
    taken = {le.id for le in tour}
    return tour + [le for le in lessons if le.id not in taken]


def lesson_level(lesson: Lesson) -> CourseLevel:
    level = lesson.module.course_level
    assert level is not None, "toute leçon appartient à un niveau"
    return level


class Progress(dict[int, LessonProgress]):
    """Progression du compte sur les leçons du cours, par id de leçon ; `seen` : étapes
    ouvertes (seul le résumé express vu compte, voir lock_reason)."""

    def __init__(
        self,
        done: dict[int, LessonProgress] | None = None,
        seen: set[int] | None = None,
        unlocked: bool = False,
    ):
        super().__init__(done or {})
        self.seen: set[int] = seen or set()
        # Cours en chapitres : ordre levé par le compte, toutes les étapes ouvertes.
        self.unlocked = unlocked
        # Calculé une fois par requête : niveau -> raison de le garder fermé (None : ouvert).
        self.level_locks: dict[int, str | None] = {}


def progress_of(session: Session, user_id: int, course: Course) -> Progress:
    """Progression du compte sur les leçons du cours."""
    ids = [le.id for le in ordered_lessons(course)]
    unlocked = is_chapters(course) and is_unlocked(session, user_id, course)
    if not ids:
        return Progress(unlocked=unlocked)
    stmt = select(LessonProgress).where(
        LessonProgress.user_id == user_id, LessonProgress.lesson_id.in_(ids)
    )
    seen = select(LessonView.lesson_id).where(
        LessonView.user_id == user_id, LessonView.lesson_id.in_(ids)
    )
    return Progress(
        {p.lesson_id: p for p in session.scalars(stmt)}, set(session.scalars(seen)), unlocked
    )


def is_unlocked(session: Session, user_id: int, course: Course) -> bool:
    return session.get(CourseUnlock, (user_id, course.id)) is not None


def set_unlocked(session: Session, user_id: int, course: Course, unlocked: bool) -> None:
    """Cours en chapitres : lève (ou remet) l'ordre imposé pour ce compte."""
    found = session.get(CourseUnlock, (user_id, course.id))
    if unlocked and found is None:
        session.add(CourseUnlock(user_id=user_id, course_id=course.id))
    elif not unlocked and found is not None:
        session.delete(found)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()  # une autre requête vient de l'ajouter


def mark_seen(session: Session, user_id: int, lesson: Lesson) -> None:
    """Retient qu'un compte a ouvert une étape (sûr face à deux requêtes simultanées)."""
    if session.get(LessonView, (user_id, lesson.id)) is not None:
        return
    session.add(LessonView(user_id=user_id, lesson_id=lesson.id))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()  # une autre requête vient de l'ajouter


def branches(level: CourseLevel) -> dict[str, list[Lesson]]:
    """Leçons et tests de chaque branche du niveau, dans l'ordre (vide : pas de branche)."""
    out: dict[str, list[Lesson]] = {}
    for module in level.modules:
        if module.kind == "module" and module.branch:
            out.setdefault(module.branch, []).extend(module.lessons)
    return out


def _trunk(level: CourseLevel) -> list[Lesson]:
    return [
        le
        for m in level.modules
        if m.kind == "module" and not m.branch and not m.detail
        for le in m.lessons
    ]


def chosen_branch(level: CourseLevel, progress: Progress) -> str | None:
    """Branche du compte : une branche terminée d'abord, sinon la première commencée."""
    paths = branches(level)
    for name in paths:
        modules = [m for m in level.modules if m.kind == "module" and m.branch == name]
        if all(module_cleared(m, progress) for m in modules):
            return name
    for name, lessons in paths.items():
        if any(le.id in progress for le in lessons):
            return name
    return None


def module_cleared(module: Module, progress: Mapping[int, LessonProgress]) -> bool:
    """Section franchie : son test réussi (70 %), avec ou sans ses leçons. Un test raté ne
    valide rien, même si toutes les leçons sont faites. Section sans test (cas d'avant) :
    toutes ses étapes faites."""
    tests = [le for le in module.lessons if le.kind == "test"]
    if tests:
        return any(passed(le, progress) for le in tests)
    return all(le.id in progress for le in module.lessons)


def step_done(lesson: Lesson, progress: Mapping[int, LessonProgress]) -> bool:
    """Étape faite : une leçon (ou un résumé express) terminée ; un test ou un examen réussi."""
    if lesson.id not in progress:
        return False
    return lesson.kind in ("lesson", "recap") or bool(passed(lesson, progress))


def _level_lock(level: CourseLevel, progress: Progress) -> str | None:
    """On entre dans un niveau (ou un chapitre) une fois les précédents validés ; la partie
    « pour aller plus loin », facultative, est libre. Mis en cache dans `progress`."""
    if level.id in progress.level_locks:
        return progress.level_locks[level.id]
    reason = None
    if not is_further(level):
        unit = "chapitre" if is_chapters(level.course) else "niveau"
        # Sur un chemin : seulement les niveaux par où on y arrive. Les autres chemins, commencés
        # ou non, ne bloquent jamais celui-ci.
        core = [lv for lv in route_levels(level) if not is_further(lv)]
        before = core[: core.index(level)]
        if any(lv.status != "ready" for lv in before):
            reason = f"Un {unit} d'avant n'est pas encore prêt : il faut d'abord le préparer."
        elif any(validated_by(lv, progress) is None for lv in before):
            reason = (
                "Franchis d'abord l'essentiel du chapitre d'avant (ses tests), ou lève l'ordre "
                "imposé si tu le connais déjà."
                if is_chapters(level.course)
                else f"Valide d'abord le {unit} d'avant (son examen ou son résumé express)."
            )
    progress.level_locks[level.id] = reason
    return reason


def _module_open(module: Module, progress: Progress) -> bool:
    """Une section s'ouvre quand les sections d'avant sont franchies : tout le tronc commun
    pour une branche, plus les sections d'avant de la même branche."""
    level = module.course_level
    assert level is not None
    for other in level.modules:
        if other is module:
            return True
        if other.kind != "module" or (other.branch and other.branch != module.branch):
            continue
        if other.detail:
            continue  # Cours en chapitres : les détails ne bloquent jamais la suite.
        if not module_cleared(other, progress):
            return False
    return True


def lock_reason(lesson: Lesson, progress: Progress) -> str | None:
    """Pourquoi une étape est encore fermée (None : ouverte).

    On avance dans l'ordre : niveau après niveau (validé par son examen ou son résumé
    express), section après section, leçon après leçon. Le test d'une section s'ouvre dès
    qu'on y arrive : réussi, il la valide sans faire ses leçons. L'examen du niveau s'ouvre
    quand le tronc commun et une branche sont franchis, ou, si on saute des parties, une
    fois le résumé express vu. Une étape déjà faite, ou d'un niveau validé, reste ouverte.
    """
    level = lesson_level(lesson)
    if progress.unlocked or lesson.id in progress or validated_by(level, progress) is not None:
        return None
    unit = "chapitre" if is_chapters(level.course) else "niveau"
    closed = _level_lock(level, progress)
    if closed is not None:
        return closed
    if lesson.kind == "recap":
        return None
    if lesson.kind == "exam":
        if any(
            le.kind == "recap" and (le.id in progress.seen or le.id in progress)
            for le in level_lessons(level)
        ):
            return None
        trunk = [m for m in level.modules if m.kind == "module" and not m.branch and not m.detail]
        paths: dict[str, list[Module]] = {}
        for m in level.modules:
            if m.kind == "module" and m.branch:
                paths.setdefault(m.branch, []).append(m)
        if all(module_cleared(m, progress) for m in trunk) and (
            not paths or any(all(module_cleared(m, progress) for m in p) for p in paths.values())
        ):
            return None
        if is_chapters(level.course):
            return "L'examen s'ouvre une fois l'essentiel du chapitre revu (ou l'ordre levé)."
        return f"Pour passer l'examen sans tout faire, lis au moins le résumé express du {unit}."
    module = lesson.module
    if module.detail:
        # Cours en chapitres : les détails s'ouvrent une fois l'essentiel du chapitre franchi,
        # dans n'importe quel ordre.
        if all(module_cleared(m, progress) for m in essentials(level)):
            return None
        return "Les détails s'ouvrent après l'essentiel du chapitre (ou lève l'ordre imposé)."
    if not _module_open(module, progress):
        return "Réussis d'abord le test de la section d'avant (70 % de bonnes réponses)."
    if lesson.kind == "test" or module_cleared(module, progress):
        return None
    for le in module.lessons:
        if le is lesson:
            return None
        if le.kind == "lesson" and le.id not in progress:
            return "Fais d'abord la leçon d'avant (ou le test de la section pour la valider)."
    return None


def is_locked(lesson: Lesson, progress: Progress) -> bool:
    return lock_reason(lesson, progress) is not None


def passed(lesson: Lesson, progress: Mapping[int, LessonProgress]) -> bool | None:
    """Test ou examen réussi (70 % au moins) ; None pour une leçon ou un résumé express (qui
    ne se réussit pas : c'est l'examen qui suit qui valide le niveau)."""
    done = progress.get(lesson.id)
    if lesson.kind in ("lesson", "recap") or done is None or not done.score_total:
        return None
    return done.score_correct >= PASS_RATIO * done.score_total


def validated_by(level: CourseLevel, progress: Mapping[int, LessonProgress]) -> str | None:
    """Niveau validé par son examen réussi. « recap » : validé par un résumé express réussi
    avant qu'il ne devienne une leçon condensée (progression d'avant, gardée). « essentiel » :
    chapitre de cours dont l'essentiel est franchi (ses tests réussis), examen facultatif."""
    lessons = level_lessons(level)
    if any(le.kind == "exam" and passed(le, progress) for le in lessons):
        return "exam"
    if is_chapters(level.course) and level.status == "ready":
        core = essentials(level)
        if core and all(module_cleared(m, progress) for m in core):
            return "essentiel"
    if any(
        le.kind == "recap" and (done := progress.get(le.id)) is not None and done.validates_level
        for le in lessons
    ):
        return "recap"
    return None


def _all_validated(levels: list[CourseLevel], progress: Progress) -> bool:
    return bool(levels) and all(validated_by(lv, progress) is not None for lv in levels)


def _started(levels: list[CourseLevel], progress: Progress) -> bool:
    return any(
        le.id in progress or le.id in progress.seen for lv in levels for le in level_lessons(lv)
    )


def _started_paths(course: Course, progress: Progress) -> list[Path]:
    """Chemins commencés, là où en est le compte sur chacun : un chemin dont on a déjà pris une
    suite n'y est plus."""
    started = [p for p, levels in paths_of(course).items() if _started(levels, progress)]
    return [p for p in started if not any(q != p and leads_to(p, q) for q in started)]


def chosen_path(course: Course, progress: Progress) -> Path:
    """Chemin où en est le compte (() : aucun commencé). Plusieurs chemins peuvent être en
    cours en même temps, chacun à son rythme : c'est celui de la dernière étape faite, parmi
    ceux qui ne sont pas finis (sinon, parmi les finis)."""
    paths = paths_of(course)
    started = _started_paths(course, progress)
    current = [p for p in started if next_paths(paths, p) or not _all_validated(paths[p], progress)]

    def last_step(path: Path) -> float:
        done = [progress.get(le.id) for lv in paths[path] for le in level_lessons(lv)]
        return max((p.completed_at.timestamp() for p in done if p is not None), default=0.0)

    return max(current or started, key=last_step, default=())


def full_route(course: Course, path: Path) -> Path:
    """`path` prolongé jusqu'au bout d'un chemin (par défaut : le premier à chaque fois)."""
    paths = paths_of(course)
    while following := next_paths(paths, path):
        path = following[0]
    return path


def followed_levels(course: Course, progress: Progress) -> list[CourseLevel]:
    """Niveaux que suit le compte : tout le cours ; si le parcours se sépare, le tronc commun
    et les chemins commencés, chacun jusqu'à un bout (le premier tant que rien n'est choisi)."""
    started = _started_paths(course, progress)
    routes = [full_route(course, p) for p in started or [()]]
    return [lv for lv in core_levels(course) if any(leads_to(path_of(lv), r) for r in routes)]


def path_choice(course: Course, progress: Progress) -> bool:
    """C'est le moment de choisir un chemin : là où en est le compte, tout est validé jusqu'à
    une séparation, et aucune de ses suites n'est commencée."""
    here = chosen_path(course, progress)
    return bool(next_paths(paths_of(course), here)) and _all_validated(
        levels_to(course, here), progress
    )


def is_finished(course: Course, progress: Progress) -> bool:
    """Cours terminé : tous ses niveaux validés ; si le parcours se sépare, ceux d'une route
    complète (le tronc commun et un chemin jusqu'au bout)."""
    routes = full_routes(course)
    if not routes:
        return _all_validated(course.levels, progress)
    return any(_all_validated(levels_to(course, r), progress) for r in routes)


def next_lesson(lessons: list[Lesson], progress: Progress) -> Lesson | None:
    """Prochaine étape : le tronc commun, puis la branche commencée (sinon la première)."""
    if lessons:
        level = lesson_level(lessons[0])
        paths = branches(level)
        if paths and all(lesson_level(le) is level for le in lessons):
            keep = chosen_branch(level, progress) or next(iter(paths))
            skipped = {le.id for name, p in paths.items() if name != keep for le in p}
            lessons = [le for le in lessons if le.id not in skipped]
    return next(
        (
            le
            for le in lessons
            if le.kind != "recap"
            # Un test ou un examen raté reste à retenter.
            and not step_done(le, progress)
            # Section validée par son test : ses leçons restent à relire, pas à faire.
            and not (le.module.kind == "module" and module_cleared(le.module, progress))
            and not is_locked(le, progress)
        ),
        None,
    )


def course_next_lesson(course: Course, progress: Progress) -> Lesson | None:
    """Prochaine étape : dans le premier niveau pas encore validé (sinon n'importe où dans le
    cours, sans la partie « pour aller plus loin », facultative). Cours en chapitres : le tour
    de l'essentiel de tout le cours d'abord, puis les examens et les détails.

    Parcours qui se sépare : le tronc commun, puis le chemin où en est le compte (sinon le
    premier). Un chemin fini suffit : les autres restent ouverts, sans être proposés d'office."""
    levels = levels_to(course, full_route(course, chosen_path(course, progress)))
    core = {lv.id for lv in levels}
    if is_chapters(course):
        return next_lesson(
            [le for le in path_lessons(course) if lesson_level(le).id in core], progress
        )
    for level in levels:
        if validated_by(level, progress) is None:
            found = next_lesson(level_lessons(level), progress)
            if found is not None:
                return found
    return next_lesson([le for le in path_lessons(course) if lesson_level(le).id in core], progress)


async def generate_lesson(
    session: Session,
    provider: Provider,
    lesson: Lesson,
    feedback: str | None = None,
    deep_ai: Provider | None = None,
) -> Lesson:
    """Écrit la leçon. `feedback` : remarques d'une relecture à prendre en compte.
    `deep_ai` : IA qui mènera les préparations approfondies (l'IA principale du compte)."""
    # Décidé avant d'écrire : generate_lesson efface la relecture.
    major = lesson.blocks is not None and is_major_rewrite(lesson.review, feedback)

    module = lesson.module
    course = module.course
    # Mémoire du compte qui fait écrire le cours (l'auteur) et remarques validées.
    memory = memory_prompt(session, course.user_id, course.topic, lesson.id)

    step = lesson_level(lesson)

    async def write[T: LessonContent | TestContent](system: str, prompt: str, model: type[T]) -> T:
        prompt = _with_memory(prompt, memory) + rank_prompt()
        with meter.context(purpose=lesson.kind, **meter.of(course, step)):
            return await generate(
                provider,
                system,
                prompts.with_review(prompt, feedback) if feedback else prompt,
                model,
                wish=rank_defects,
            )

    doc_ids = [d.id for d in course.documents]
    level = step.level
    regular = [(m.title, m.objectives) for m in step.modules if m.kind == "module"]
    passages: list[documents.Passage] = []
    content: LessonContent | TestContent
    if lesson.kind in ("exam", "recap"):
        passages = documents.search(session, doc_ids, f"{step.title} {' '.join(step.notions)}")
        if lesson.kind == "exam":
            content = await write(
                prompts.TEST_SYSTEM,
                prompts.with_brief(
                    prompts.exam_prompt(
                        course.title,
                        level,
                        step.title,
                        regular,
                        documents.format_passages(passages),
                    ),
                    course.brief,
                ),
                ExamContent,
            )
        else:
            content = await write(
                prompts.RECAP_SYSTEM,
                prompts.with_brief(
                    prompts.recap_prompt(
                        course.title,
                        level,
                        step.title,
                        step.notions,
                        regular,
                        documents.format_passages(passages),
                    ),
                    course.brief,
                ),
                RecapContent,
            )
    elif lesson.kind == "test":
        passages = documents.search(
            session, doc_ids, f"{module.title} {' '.join(module.objectives)}"
        )
        content = await write(
            prompts.TEST_SYSTEM,
            prompts.with_brief(
                prompts.test_prompt(
                    course.title,
                    level,
                    module.title,
                    module.objectives,
                    [le.title for le in module.lessons if le.kind == "lesson"],
                    documents.format_passages(passages),
                )
                + (prompts.CHAPTER_TEST_PART if is_chapters(course) else ""),
                course.brief,
            ),
            TestContent,
        )
    else:
        # Carte du cours : les autres modules (de ce niveau et des autres) et l'essentiel
        # des leçons déjà écrites, pour ne pas les refaire.
        course_map = context.map_part(
            context.course_map(route_levels(step), _unit(course), step, lesson)
        ) + _path_text(step)
        passages = documents.search(
            session,
            doc_ids,
            f"{lesson.title} {lesson.summary} {module.title} {' '.join(module.objectives)}",
        )
        content = await write(
            prompts.LESSON_SYSTEM,
            prompts.with_brief(
                prompts.lesson_prompt(
                    f"{course.title}, étape « {step.title} »",
                    level,
                    module.title,
                    module.objectives,
                    lesson.title,
                    lesson.summary,
                    course_map,
                    documents.format_passages(passages),
                    papers.format_for_prompt(course),
                )
                + (prompts.chapter_lesson_part(module.detail) if is_chapters(course) else ""),
                course.brief,
            ),
            LessonContent,
        )
    blocks = [b.model_dump(mode="json") for b in content.blocks]
    if any(b.get("type") == "image" or b.get("image") for b in blocks):
        # Vraies images : cherchées sur Commons, choisies et décrites par l'IA si elle voit.
        with meter.context(purpose=lesson.kind, **meter.of(course, step)):
            blocks = await resolve_images(provider, blocks)
    lesson.blocks = blocks
    lesson.sources = [p.source() for p in passages] or None
    lesson.generated_at = datetime.now(UTC)
    if major:
        lesson.updated_at = lesson.generated_at
    lesson.generation_error = None
    lesson.generated_by = label_of(provider)
    # L'ancienne relecture portait sur l'ancien contenu.
    lesson.review = lesson.reviewed_by = lesson.review_error = None
    if lesson.kind == "lesson" and course.papers:
        papers.record_citations(session, lesson, course)
    # Les scores des lecteurs sont gardés (choix de Timothe, 2026-12-18) : une réécriture
    # importante marque seulement la leçon « mise à jour » pour ceux qui l'avaient faite.
    # Les versions adaptées partaient de l'ancien contenu : elles ne valent plus non plus.
    session.execute(delete(LessonAdaptation).where(LessonAdaptation.lesson_id == lesson.id))
    # Atelier : préparations approfondies proposées pour les questions sur une vraie image.
    workshops.propose(session, deep_ai or provider, lesson)
    session.commit()
    return lesson


def is_major_rewrite(review: dict[str, Any] | None, feedback: str | None) -> bool:
    """Réécriture importante : leçon réécrite de zéro (sans relecture), ou relecture qui
    demandait de la réécrire ou signalait un problème grave. Des retouches ne le sont pas."""
    if feedback is None or not review:
        return True
    if review.get("verdict") == "a_reecrire":
        return True
    return any(issue.get("severity") == "grave" for issue in review.get("issues") or [])


def updated_since(lesson: Lesson, done: LessonProgress | None) -> bool:
    """La leçon a été mise à jour depuis que ce compte l'a faite."""
    if done is None or lesson.updated_at is None:
        return False
    return _utc(lesson.updated_at) > _utc(done.completed_at)


def _utc(moment: datetime) -> datetime:
    # SQLite rend des dates sans fuseau (écrites en UTC) ; PostgreSQL, avec.
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


# Du plus faible au plus fort : un accès explicite n'est jamais remplacé par un plus faible
# (un lecteur venu du catalogue qui reçoit le lien le garde si le cours est dépublié).
_VIA_RANK = {"public": 0, "link": 1, "account": 2, "author": 3}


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
        # On garde le meilleur score : refaire une section ou retenter un test réussi, puis
        # le rater, ne dévalide ni la section ni le niveau. Une étape bien modifiée depuis
        # repart du nouveau score.
        better = (
            done is None
            or updated_since(lesson, done)
            or not done.score_total
            or correct * done.score_total >= done.score_correct * total
        )
        if done is None:
            done = LessonProgress(user_id=user_id, lesson_id=lesson.id)
            session.add(done)
        done.completed_at = datetime.now(UTC)
        # Seul un résumé express d'avant validait un niveau : le refaire, quel que soit le
        # score, retire cet acquis (c'est l'examen qui valide désormais).
        done.validates_level = False
        if better:
            done.score_correct = correct
            done.score_total = total
        try:
            session.commit()
            return
        except IntegrityError:
            session.rollback()
            if attempt:
                raise
