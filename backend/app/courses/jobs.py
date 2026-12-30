"""Générations en arrière-plan : plan du cours, leçons, cours complet.

Une génération peut durer plusieurs minutes, au-delà de ce qu'accepte Cloudflare pour une
requête (100 s). La requête lance donc le travail et répond tout de suite ; l'interface suit
l'avancement en relisant le cours ou la leçon.

L'état « en cours » est gardé en mémoire : il vaut pour un seul processus (un worker uvicorn,
comme en prod). Après un redémarrage, un plan resté « planning » est affiché comme interrompu
et peut être relancé.

Un auteur peut arrêter ce qui tourne sur son cours (`stop`, GEN-03) : l'appel à l'IA est coupé
tout de suite, ce qui est déjà écrit reste, et la suite se reprend comme après une erreur.
"""

import asyncio
import logging
from collections import Counter
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine, Iterable
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.ai import pool
from app.ai.base import AIError, Provider
from app.ai.roles import AISet
from app.ai.routes import log_ai_failure
from app.courses import coauthors, review, service, sources
from app.models import Course, CourseLevel, Lesson
from app.workshop import service as workshops

logger = logging.getLogger("cursus.ai")

SessionFactory = Callable[[], Session]
INTERNAL_ERROR = "Erreur interne pendant la génération (voir les journaux du serveur)."
# Notés sur ce qui n'a pas été écrit parce qu'un auteur a arrêté la génération.
STOPPED = "Écriture arrêtée : rien n'est gardé de cette étape."
STOPPED_PLAN = "Tu as arrêté la préparation du plan."
# Attente de la fin des tâches arrêtées (s) : le processus de Claude met quelques secondes à
# se fermer.
STOP_WAIT = 20.0


class _LessonLocks:
    """Un verrou par leçon en cours de génération, supprimé quand plus personne ne l'attend."""

    def __init__(self) -> None:
        self._locks: dict[int, tuple[asyncio.Lock, int]] = {}

    @asynccontextmanager
    async def hold(self, key: int) -> AsyncIterator[None]:
        lock, users = self._locks.get(key, (asyncio.Lock(), 0))
        self._locks[key] = (lock, users + 1)
        try:
            async with lock:
                yield
        finally:
            lock, users = self._locks[key]
            if users == 1:
                del self._locks[key]
            else:
                self._locks[key] = (lock, users - 1)

    def __len__(self) -> int:
        return len(self._locks)


@dataclass(eq=False)
class Job:
    """Une tâche en cours sur un cours, qu'un auteur peut arrêter."""

    course_id: int
    # Leçons que la tâche doit écrire et que l'interface montre déjà « en cours ».
    lessons: Iterable[int] = ()
    task: "asyncio.Task[None] | None" = None
    stopping: bool = False
    ended: asyncio.Event = field(default_factory=asyncio.Event)
    # Ce que l'arrêt a coupé, dit à l'élève.
    notes: list[str] = field(default_factory=list)
    abandoned: set[int] = field(default_factory=set)


_current: ContextVar[Job | None] = ContextVar("job", default=None)


def _cut(note: str, lesson_id: int | None = None) -> None:
    """La tâche vient d'être arrêtée ici : retient ce qui est abandonné."""
    job = _current.get()
    if job is not None:
        job.notes.append(note)
        if lesson_id is not None:
            job.abandoned.add(lesson_id)


class Jobs:
    def __init__(self) -> None:
        # Tâches qu'on peut arrêter, et bilan du dernier arrêt de chaque cours (jusqu'à la
        # génération suivante).
        self.running: set[Job] = set()
        self.stop_notes: dict[int, str] = {}
        # Cours dont le plan ou la génération complète tourne (une seule à la fois : 409).
        self.courses: set[int] = set()
        # Niveaux dont le plan ou le contenu est en cours de génération.
        self.levels: set[int] = set()
        # Leçons en cours de génération : nombre de tâches qui la marquent (une génération
        # complète et une demande de l'élève peuvent viser la même leçon). Chaque tâche ne
        # retire que sa propre marque.
        self._lessons: Counter[int] = Counter()
        self.locks = _LessonLocks()
        # Leçons en cours de relecture : nombre de tâches qui la marquent (relecture
        # automatique et bouton « Faire relire »), comme pour les générations.
        self._reviews: Counter[int] = Counter()
        # Ensembles (section, niveau ou cours) en cours de relecture d'ensemble : une seule
        # relecture à la fois par ensemble.
        self.scopes: set[tuple[str, int]] = set()
        # Ensembles dont une leçon a été écrite pendant leur relecture : un tour de plus à
        # la fin, pour relire ce qui ne l'est pas encore.
        self.scopes_again: set[tuple[str, int]] = set()

    def start_lesson(self, lesson_id: int) -> None:
        self._lessons[lesson_id] += 1

    def end_lesson(self, lesson_id: int) -> None:
        self._lessons[lesson_id] -= 1
        if self._lessons[lesson_id] <= 0:
            del self._lessons[lesson_id]

    def lesson_running(self, lesson_id: int) -> bool:
        return self._lessons[lesson_id] > 0

    def clear(self) -> None:
        self.running.clear()
        self.stop_notes.clear()
        self.courses.clear()
        self.levels.clear()
        self._lessons.clear()
        self._reviews.clear()
        self.scopes.clear()
        self.scopes_again.clear()

    def start_review(self, lesson_id: int) -> None:
        self._reviews[lesson_id] += 1

    def end_review(self, lesson_id: int) -> None:
        self._reviews[lesson_id] -= 1
        if self._reviews[lesson_id] <= 0:
            del self._reviews[lesson_id]

    def review_running(self, lesson_id: int) -> bool:
        return self._reviews[lesson_id] > 0


jobs = Jobs()


async def _stoppable(
    factory: SessionFactory,
    course_id: int,
    work: Coroutine[None, None, None],
    lessons: Iterable[int] = (),
) -> None:
    """Fait `work` dans une tâche à part, que `stop` peut couper sans toucher à la requête qui
    l'a lancée. Après un arrêt, remet le cours dans un état clair avant de rendre la main."""
    job = Job(course_id, lessons)
    jobs.stop_notes.pop(course_id, None)
    token = _current.set(job)
    try:
        job.task = asyncio.create_task(work)
    finally:
        _current.reset(token)
    jobs.running.add(job)
    try:
        await asyncio.wait({job.task})
        if job.task.cancelled():
            _settle_stop(factory, job)
        else:
            job.task.result()  # erreur imprévue : journalisée comme avant
    except asyncio.CancelledError:  # arrêt du serveur
        job.task.cancel()
        raise
    finally:
        jobs.running.discard(job)
        job.ended.set()


def _settle_stop(factory: SessionFactory, job: Job) -> None:
    """Ce qui n'est pas écrit attend une reprise, sans passer pour une panne."""
    with factory() as session:
        course = session.get(Course, job.course_id)
        if course is None:
            return
        if course.status == "planning":
            course.status, course.error = "failed", STOPPED_PLAN
        for level in course.levels:
            if level.status == "planning":
                level.status, level.error = service.TODO, None
        for lesson_id in {*job.abandoned, *job.lessons}:
            lesson = session.get(Lesson, lesson_id)
            if lesson is not None and lesson.blocks is None:
                lesson.generation_error = STOPPED
        session.commit()


async def stop(course_id: int) -> None:
    """Arrête tout ce qui s'écrit ou se relit sur le cours, et attend que ce soit fini."""
    stopping = [j for j in jobs.running if j.course_id == course_id]
    if not stopping:
        return
    for job in stopping:
        # Une seule annulation : une seconde couperait la fermeture propre de l'appel à l'IA.
        if job.task is not None and not job.stopping:
            job.stopping = True
            job.task.cancel()
    async with asyncio.timeout(STOP_WAIT):
        for job in stopping:
            await job.ended.wait()
    if any(j.task is not None and j.task.cancelled() for j in stopping):
        notes = [n for j in stopping for n in j.notes]
        jobs.stop_notes[course_id] = " ".join(
            notes or ["Ce qui était déjà écrit est gardé, rien n'a été perdu."]
        )


async def _review_one(session: Session, ai: AISet, lesson: Lesson, user_id: int) -> bool:
    """Relit la leçon avec l'IA de revue ; un échec est noté sur la leçon, sans la toucher.
    Renvoie True si une relecture a été enregistrée."""
    if ai.review is None or lesson.blocks is None:
        return False
    title = lesson.title
    jobs.start_review(lesson.id)
    try:
        await review.review_lesson(session, ai.review, lesson)
        return True
    except asyncio.CancelledError:
        _cut(f"« {title} » est écrite et gardée ; seule sa relecture est abandonnée.")
        raise
    except AIError as exc:
        log_ai_failure(exc, ai.review, user_id, f"relecture de « {lesson.title} »")
        session.rollback()
        lesson.review_error = str(exc)
        session.commit()
    except Exception:
        logger.exception("Relecture de la leçon %s", lesson.id)
        session.rollback()
        lesson.review_error = INTERNAL_ERROR
        session.commit()
    finally:
        jobs.end_review(lesson.id)
    return False


async def _in_turn(
    session: Session, ai: AISet, work: Callable[[AISet], Awaitable[str | None]], user_id: int
) -> tuple[str | None, AISet, int]:
    """Fait `work` (qui renvoie son message d'erreur éventuel) avec l'IA qui doit le faire :
    celles de `ai`, ou, dans un cours à plusieurs auteurs, celles de l'auteur dont c'est le
    tour. Si l'IA d'un auteur échoue ou n'est plus prêtée, son tour est rendu et le suivant
    essaie. Renvoie l'erreur, les IA employées et leur propriétaire."""
    turns = coauthors.turns_of(ai)
    if turns is None:
        return await work(ai), ai, user_id
    tried: set[int] = set()
    error: str = coauthors.NOBODY
    while (turn := turns.reserve(session, tried)) is not None:
        used = coauthors.with_turns(turn.ai, turns)
        done = False
        try:
            failure = await work(used)
            done = failure is None
        except asyncio.CancelledError:
            session.rollback()  # rien d'à moitié écrit ne doit partir avec le tour rendu
            raise
        finally:
            if not done:
                pool.cancel(session, turn)
        if failure is None:
            return None, used, turn.user_id
        error = failure
        if error == INTERNAL_ERROR:  # pas la faute de l'IA : inutile de payer un autre essai
            break
        tried.add(turn.user_id)
    return error, ai, user_id


def writer_of(ai: AISet, lesson: Lesson) -> Provider:
    """IA qui écrit (et réécrit) cette leçon."""
    return ai.writer(lesson.kind, service.lesson_level(lesson).level, lesson.module.simple)


async def _write(
    session: Session,
    ai: AISet,
    provider: Provider,
    lesson: Lesson,
    user_id: int,
    feedback: str | None,
) -> str | None:
    """Écrit la leçon ; renvoie le message d'erreur éventuel (la leçon reste inchangée).
    L'atelier (préparation approfondie) est toujours mené par l'IA principale."""
    lesson_id, title, rewrite = lesson.id, lesson.title, lesson.blocks is not None
    jobs.start_lesson(lesson_id)
    try:
        await service.generate_lesson(session, provider, lesson, feedback, deep_ai=ai.main)
    except asyncio.CancelledError:
        if rewrite:
            _cut(f"La réécriture de « {title} » est abandonnée : la version d'avant reste.")
        else:
            _cut(
                f"« {title} » était en cours d'écriture : cette étape est abandonnée et sera "
                "écrite depuis le début à la reprise.",
                lesson_id,
            )
        raise
    except AIError as exc:
        log_ai_failure(exc, provider, user_id, f"génération de « {lesson.title} »")
        session.rollback()
        return str(exc)
    except Exception:
        logger.exception("Génération de la leçon %s", lesson.id)
        session.rollback()
        return INTERNAL_ERROR
    finally:
        jobs.end_lesson(lesson_id)
    return None


async def _auto_workshops(session: Session, provider: Provider, lesson: Lesson) -> None:
    """Préparations approfondies lancées d'office si l'auteur l'a permis (réglage, non par
    défaut) ; sinon elles attendent son accord. Appelée une fois la version finale de la
    leçon fixée (après la relecture et ses réécritures), hors du verrou de la leçon."""
    if not workshops.settings_auto(session, lesson.module.course.user_id):
        return
    for workshop in workshops.of_lesson(session, lesson.id):
        if workshop.status == "proposed":
            await workshops.run(session, provider, workshop)


async def _review_loop(session: Session, ai: AISet, lesson: Lesson, user_id: int) -> None:
    """Relecture, puis tant que le relecteur n'est pas satisfait et qu'il reste des tours :
    le rapport va à l'IA qui a écrit la leçon, qui applique les remarques qu'elle juge
    justes ; la nouvelle version est relue à son tour."""
    provider = writer_of(ai, lesson)
    rewrites = 0
    while await _review_one(session, ai, lesson, user_id):
        if lesson.review is None or lesson.review.get("verdict") == "bon":
            return
        if rewrites >= ai.review_iterations:
            return
        if lesson.module.course.visibility == "public":
            # Contenu vérifié avant publication : relecture seule, pas de réécriture.
            return
        feedback = review.feedback_for(lesson)
        kept_review, kept_by = lesson.review, lesson.reviewed_by
        error = await _write(session, ai, provider, lesson, user_id, feedback)
        if error:
            # La leçon relue reste en place, avec sa relecture.
            lesson.review, lesson.reviewed_by = kept_review, kept_by
            lesson.review_error = f"Réécriture après relecture impossible : {error}"
            session.commit()
            return
        rewrites += 1
        lesson.review_rewrites += 1
        session.commit()


async def _rewrite_after_review(session: Session, ai: AISet, lesson: Lesson, user_id: int) -> bool:
    """Réécriture d'une leçon d'après sa relecture, sous son verrou ; renvoie True si elle a
    été réécrite (sinon la leçon relue reste en place, avec sa relecture)."""
    async with jobs.locks.hold(lesson.id):
        session.refresh(lesson)
        if lesson.review is None or lesson.blocks is None:
            return False  # réécrite entre-temps par une autre demande
        feedback = review.feedback_for(lesson)
        kept_review, kept_by = lesson.review, lesson.reviewed_by
        ai = coauthors.writer_ai(session, ai, lesson)
        error = await _write(session, ai, writer_of(ai, lesson), lesson, user_id, feedback)
        if error:
            lesson.review, lesson.reviewed_by = kept_review, kept_by
            lesson.review_error = f"Réécriture après relecture impossible : {error}"
            session.commit()
            return False
        lesson.review_rewrites += 1
        session.commit()
        return True


async def _review_batch(
    session: Session, ai: AISet, scope: review.Scope, batch: list[Lesson], user_id: int
) -> list[Lesson]:
    """Un appel de relecture d'ensemble ; un échec est noté sur les leçons, sans les toucher."""
    assert ai.review is not None
    for lesson in batch:
        jobs.start_review(lesson.id)
    try:
        return await review.review_batch(session, ai.review, scope, batch)
    except asyncio.CancelledError:
        _cut("Les leçons écrites sont gardées ; seule leur relecture d'ensemble est abandonnée.")
        raise
    except AIError as exc:
        log_ai_failure(exc, ai.review, user_id, f"relecture de {scope.label}")
        message = str(exc)
    except Exception:
        logger.exception("Relecture de %s %s", scope.kind, scope.id)
        message = INTERNAL_ERROR
    finally:
        for lesson in batch:
            jobs.end_review(lesson.id)
    session.rollback()
    for lesson in batch:
        lesson.review_error = message
    session.commit()
    return []


async def _review_scope_loop(
    session: Session, ai: AISet, scope: review.Scope, user_id: int
) -> bool:
    """Relecture d'un ensemble entièrement écrit : l'IA de revue lit tout l'ensemble et juge
    les leçons pas encore relues ; celles qui ne la satisfont pas vont à l'IA qui les a
    écrites, puis seules les leçons réécrites sont relues à nouveau (avec tout l'ensemble
    sous les yeux), tant qu'il reste des tours. Renvoie True si cet appel a mené la
    relecture jusqu'au bout (False si une autre tâche la mène déjà)."""
    if ai.review is None:
        return False
    if scope.key in jobs.scopes:
        # Relecture déjà en cours : elle refera un tour à la fin pour cette leçon.
        jobs.scopes_again.add(scope.key)
        return False
    jobs.scopes.add(scope.key)
    try:
        targets = review.pending(scope)
        while targets:
            await _review_rounds(session, ai, scope, targets, user_id)
            if scope.key not in jobs.scopes_again:
                return True
            jobs.scopes_again.discard(scope.key)
            session.expire_all()  # leçons écrites par d'autres tâches pendant la relecture
            targets = review.pending(scope)
        return True
    finally:
        jobs.scopes.discard(scope.key)
        jobs.scopes_again.discard(scope.key)


async def _review_rounds(
    session: Session, ai: AISet, scope: review.Scope, targets: list[Lesson], user_id: int
) -> None:
    """Relecture de ces leçons, puis réécriture de celles qui ne satisfont pas le relecteur et
    nouvelle relecture des leçons réécrites, tant qu'il reste des tours."""
    rewrites = 0
    while targets:
        reviewed: list[Lesson] = []
        for batch in review.batches(scope, targets):
            reviewed += await _review_batch(session, ai, scope, batch, user_id)
        if rewrites >= ai.review_iterations or scope.course.visibility == "public":
            return  # contenu public vérifié avant publication : relecture seule
        to_fix = [
            le for le in reviewed if le.review is not None and le.review.get("verdict") != "bon"
        ]
        targets = [le for le in to_fix if await _rewrite_after_review(session, ai, le, user_id)]
        rewrites += 1


async def review_written(session: Session, ai: AISet, lesson: Lesson, user_id: int) -> None:
    """Relecture automatique après l'écriture d'une leçon, selon ce que la revue lit d'un
    coup : la leçon seule tout de suite, sinon son ensemble quand il est entièrement écrit."""
    if not ai.review_auto or ai.review is None:
        return
    if ai.review_scope == "lecon":
        async with jobs.locks.hold(lesson.id):
            session.refresh(lesson)
            if lesson.blocks is not None and lesson.review is None:
                await _review_loop(session, ai, lesson, user_id)
        return
    # Les autres leçons de l'ensemble ont pu être écrites par d'autres tâches : relues en base.
    session.expire_all()
    scope = review.scope_of(ai.review_scope, lesson)
    if scope is not None:
        # Atelier automatique une fois l'ensemble relu (et ses leçons réécrites au besoin),
        # par la tâche qui a mené la relecture : sinon elle tourne encore.
        if not await _review_scope_loop(session, ai, scope, user_id):
            return
        for each in scope.lessons:
            await _auto_workshops(session, ai.main, each)


def _scope_reviewed(ai: AISet) -> bool:
    """La leçon sera relue avec son ensemble (section, niveau, cours) : l'atelier automatique
    attend cette relecture, qui peut la réécrire."""
    return ai.review_auto and ai.review is not None and ai.review_scope != "lecon"


async def _generate_one(
    session: Session,
    ai: AISet,
    lesson: Lesson,
    user_id: int,
    force: bool,
    apply_review: bool = False,
    remark: str | None = None,
) -> str | None:
    """Génère une leçon sous son verrou, puis la fait relire (et réécrire) si le compte l'a
    demandé ; renvoie le message d'erreur éventuel de la génération. `remark` : ce que l'élève
    veut changer dans une leçon déjà écrite."""
    async with jobs.locks.hold(lesson.id):
        session.refresh(lesson)
        if lesson.blocks is not None and not force:
            return None
        feedback = review.feedback_for(lesson) if apply_review else None
        rewrites = lesson.review_rewrites + 1 if feedback else 0
        if remark and lesson.blocks is not None:
            feedback = (
                f"Demande de l'élève : {remark}\n\nVersion actuelle :\n"
                f"{review.numbered_blocks(lesson.blocks)}"
            )

        async def write(used: AISet) -> str | None:
            return await _write(session, used, writer_of(used, lesson), lesson, user_id, feedback)

        error, ai, writer_id = await _in_turn(session, ai, write, user_id)
        if error:
            lesson.generation_error = error
            session.commit()
            return error
        lesson.review_rewrites = rewrites
        lesson.written_by_id = writer_id
        session.commit()
    # Hors du verrou : une relecture d'ensemble peut réécrire d'autres leçons (sous leurs
    # propres verrous).
    await review_written(session, ai, lesson, user_id)
    if not _scope_reviewed(ai):
        await _auto_workshops(session, ai.main, lesson)
    return None


async def _plan_level(session: Session, ai: AISet, level: CourseLevel, user_id: int) -> bool:
    """Plan détaillé d'un niveau ; en cas d'échec, le niveau passe « failed »."""
    level.status, level.error = "planning", None
    session.commit()
    title = level.title

    async def plan(used: AISet) -> str | None:
        try:
            await service.plan_level(session, used.main, level)
        except asyncio.CancelledError:
            _cut(f"Le plan de « {title} » est abandonné : il sera refait à la reprise.")
            raise
        except AIError as exc:
            log_ai_failure(exc, used.main, user_id, f"plan du niveau « {level.title} »")
            session.rollback()
            return str(exc)
        except Exception:
            logger.exception("Plan du niveau %s", level.id)
            session.rollback()
            return INTERNAL_ERROR
        return None

    error, _, _ = await _in_turn(session, ai, plan, user_id)
    if error:
        level.status, level.error = "failed", error
        session.commit()
    return error is None


async def write_lesson(
    session: Session,
    ai: AISet,
    lesson: Lesson,
    user_id: int,
    force: bool = False,
    remark: str | None = None,
) -> str | None:
    """Écrit (ou réécrit, `force`) une leçon et la fait relire, pour une écriture menée ailleurs
    (app Claude) ; renvoie le message d'erreur éventuel."""
    return await _generate_one(session, ai, lesson, user_id, force, remark=remark)


async def plan_one(session: Session, ai: AISet, level: CourseLevel, user_id: int) -> str | None:
    """Plan d'un niveau, pour une écriture menée ailleurs (app Claude) ; renvoie le message
    d'erreur éventuel."""
    jobs.levels.add(level.id)
    try:
        return None if await _plan_level(session, ai, level, user_id) else level.error
    finally:
        jobs.levels.discard(level.id)


async def _plan_missing(session: Session, ai: AISet, course: Course, user_id: int) -> None:
    """Plans des niveaux pas encore prêts, dans l'ordre ; un échec n'arrête pas les suivants.
    La partie « pour aller plus loin » attend que l'élève l'ouvre."""
    for level in service.core_levels(course):
        if level.status == "ready":
            continue
        jobs.levels.add(level.id)
        try:
            await _plan_level(session, ai, level, user_id)
        finally:
            jobs.levels.discard(level.id)


async def _fill_level(session: Session, ai: AISet, level: CourseLevel, user_id: int) -> str | None:
    """Plan (s'il manque) puis contenu d'un niveau ; renvoie la 1re erreur rencontrée."""
    jobs.levels.add(level.id)
    try:
        if level.status != "ready" and not await _plan_level(session, ai, level, user_id):
            return f"{level.title} : {level.error}"
        if service.is_chapters(level.course):
            return None  # Un cours se révise avec l'assistant : rien n'est écrit à l'avance.
        for lesson in service.level_lessons(level):
            if lesson.blocks is not None:
                continue
            error = await _generate_one(session, ai, lesson, user_id, force=False)
            if error:
                return f"{lesson.title} : {error}"
        return None
    finally:
        jobs.levels.discard(level.id)


async def _generate_remaining(session: Session, ai: AISet, course: Course, user_id: int) -> None:
    """Génère, niveau par niveau, tout ce qui manque au cours (sans la partie « pour aller
    plus loin », facultative) ; s'arrête à la 1re erreur."""
    for level in service.core_levels(course):
        error = await _fill_level(session, ai, level, user_id)
        if error:
            course.error = error
            # Les niveaux suivants pas encore planifiés le disent, sans faire croire à une panne.
            for later in course.levels:
                if later.status == "planning":
                    later.status = "failed"
                    later.error = f"Plan pas encore écrit : la génération s'est arrêtée ({error})."
            session.commit()
            return


async def run_plan(factory: SessionFactory, ai: AISet, course_id: int, user_id: int) -> None:
    """Niveaux du cours et leurs plans, puis tout le contenu si la génération complète est
    demandée."""

    async def work() -> None:
        with factory() as session:
            course = session.get(Course, course_id)
            if course is None:
                return

            async def plan(used: AISet) -> str | None:
                try:
                    # Plans : toujours par l'IA principale.
                    await service.plan_course(session, used.main, course)
                except AIError as exc:
                    log_ai_failure(exc, used.main, user_id, "création de cours")
                    session.rollback()
                    return str(exc)
                except Exception:
                    logger.exception("Plan du cours %s", course_id)
                    session.rollback()
                    return INTERNAL_ERROR
                return None

            error, _, _ = await _in_turn(session, ai, plan, user_id)
            if error:
                course.status, course.error = "failed", error
                session.commit()
                return
            # Papiers choisis et documents du cours : premier classement des sources.
            await sources.auto_rank(session, ai.light or ai.main, course)
            if course.full_generation:
                await _generate_remaining(session, ai, course, user_id)
                await sources.auto_rank(session, ai.light or ai.main, course)
            else:
                await _plan_missing(session, ai, course, user_id)

    try:
        await _stoppable(factory, course_id, work())
    finally:
        jobs.courses.discard(course_id)


async def run_full(factory: SessionFactory, ai: AISet, course_id: int, user_id: int) -> None:
    """Génère tout ce qui manque d'un cours déjà découpé en niveaux (reprend après une erreur
    ou un arrêt)."""

    async def work() -> None:
        with factory() as session:
            course = session.get(Course, course_id)
            if course is None:
                return
            await _generate_remaining(session, ai, course, user_id)
            await sources.auto_rank(session, ai.light or ai.main, course)

    try:
        await _stoppable(factory, course_id, work())
    finally:
        jobs.courses.discard(course_id)


async def run_level(
    factory: SessionFactory, ai: AISet, course_id: int, level_id: int, user_id: int
) -> None:
    """Génère tout ce qui manque d'un niveau (plan compris s'il avait échoué)."""

    async def work() -> None:
        with factory() as session:
            level = session.get(CourseLevel, level_id)
            if level is None:
                return
            error = await _fill_level(session, ai, level, user_id)
            if error:
                level.course.error = error
                session.commit()
            await sources.auto_rank(session, ai.light or ai.main, level.course)

    try:
        await _stoppable(factory, course_id, work())
    finally:
        jobs.levels.discard(level_id)  # marque posée par la route, même si le niveau a disparu
        jobs.courses.discard(course_id)


async def run_fit_documents(
    factory: SessionFactory, ai: AISet, course_id: int, document_ids: list[int], user_id: int
) -> None:
    """Documents ajoutés à un cours : l'IA les range (petit chapitre ajouté, titre élargi) et
    planifie un nouveau grand chapitre s'il le faut (voir courses/doc_fit.py)."""
    from app.courses.doc_fit import fit_documents  # évite un import circulaire

    async def work() -> None:
        with factory() as session:
            course = session.get(Course, course_id)
            if course is None:
                return
            added = [d for d in course.documents if d.id in set(document_ids)]
            subjects: list[str] = []
            created: list[CourseLevel] = []

            async def guarded(used: AISet, call: Callable[[], Awaitable[None]]) -> str | None:
                try:
                    await call()
                except AIError as exc:
                    log_ai_failure(exc, used.main, user_id, "documents ajoutés")
                    session.rollback()
                    return str(exc)
                except Exception:
                    logger.exception("Documents ajoutés au cours %s", course_id)
                    session.rollback()
                    return INTERNAL_ERROR
                return None

            async def fit(used: AISet) -> str | None:
                async def call() -> None:
                    try:
                        found = await fit_documents(session, used.main, course, added)
                    except asyncio.CancelledError:
                        _cut(
                            "Les documents ajoutés restent dans le cours, mais ne sont pas rangés "
                            "dans ses chapitres."
                        )
                        raise
                    subjects.extend(found.new_chapters)

                return await guarded(used, call)

            error, _, _ = await _in_turn(session, ai, fit, user_id)
            for subject in subjects:

                async def chapter(used: AISet, subject: str = subject) -> str | None:
                    async def call() -> None:
                        created.append(
                            await service.new_chapter(session, used.main, course, subject)
                        )

                    return await guarded(used, call)

                error, _, _ = await _in_turn(session, ai, chapter, user_id)
                if error:
                    break
                level = created[-1]
                jobs.levels.add(level.id)
                try:
                    await _plan_level(session, ai, level, user_id)
                finally:
                    jobs.levels.discard(level.id)
            if error:
                course.error = f"Rangement des documents ajoutés : {error}"
                session.commit()

    try:
        await _stoppable(factory, course_id, work())
    finally:
        jobs.courses.discard(course_id)


def unit_lessons(unit: str, lesson: Lesson) -> list[Lesson]:
    """Ce qu'une demande d'écriture de cette leçon génère, dans l'ordre : la leçon seule, sa
    section ou tout son niveau (réglage `generation_unit`)."""
    if unit == "section":
        return list(lesson.module.lessons)
    if unit == "niveau":
        return service.level_lessons(service.lesson_level(lesson))
    return [lesson]


async def run_lesson(
    factory: SessionFactory,
    ai: AISet,
    course_id: int,
    lesson_id: int,
    user_id: int,
    force: bool,
    apply_review: bool = False,
) -> None:
    """Écrit la leçon demandée, puis, si le compte génère par section ou par niveau, le reste
    de sa section ou de son niveau (s'arrête à la 1re erreur). Une réécriture demandée
    (`force`) ne vise que la leçon."""

    async def work() -> None:
        with factory() as session:
            lesson = session.get(Lesson, lesson_id)
            if lesson is None:
                return
            error = await _generate_one(session, ai, lesson, user_id, force, apply_review)
            if error or force:
                return
            for other in unit_lessons(ai.generation_unit, lesson):
                if other.id != lesson.id and other.blocks is None:
                    if await _generate_one(session, ai, other, user_id, force=False):
                        return

    try:
        await _stoppable(factory, course_id, work(), [lesson_id])
    finally:
        jobs.end_lesson(lesson_id)  # marque posée par la route qui a lancé la tâche


async def run_ahead(
    factory: SessionFactory, ai: AISet, course_id: int, lesson_ids: list[int], user_id: int
) -> None:
    """Leçons écrites d'avance par l'IA d'un auteur (COA-04), dans l'ordre ; s'arrête à la 1re
    erreur, notée sur la leçon."""
    left = list(lesson_ids)

    async def work() -> None:
        with factory() as session:
            while left:
                lesson = session.get(Lesson, left[0])
                if lesson is not None and await _generate_one(session, ai, lesson, user_id, False):
                    return
                jobs.end_lesson(left.pop(0))

    try:
        await _stoppable(factory, course_id, work(), left)
    except Exception:
        logger.exception("Leçons d'avance du cours %s", course_id)
    finally:
        for lesson_id in left:  # marques posées par la route
            jobs.end_lesson(lesson_id)


async def run_review(
    factory: SessionFactory, ai: AISet, course_id: int, lesson_id: int, user_id: int
) -> None:
    async def work() -> None:
        with factory() as session:
            lesson = session.get(Lesson, lesson_id)
            if lesson is not None:
                async with jobs.locks.hold(lesson_id):  # pas pendant une réécriture
                    session.refresh(lesson)
                    await _review_loop(session, ai, lesson, user_id)
                await _auto_workshops(session, ai.main, lesson)

    try:
        await _stoppable(factory, course_id, work())
    finally:
        jobs.end_review(lesson_id)  # marque posée par la route


async def run_source_rank(factory: SessionFactory, provider: Provider, course_id: int) -> None:
    """Reclassement des sources d'un cours (après « Trouver des papiers »)."""
    with factory() as session:
        course = session.get(Course, course_id)
        if course is not None:
            await sources.auto_rank(session, provider, course)
