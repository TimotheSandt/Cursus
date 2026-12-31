"""Mécaniques d'apprentissage : XP, série, objectif du jour, badges, maîtrise, erreurs.

Appelé par les routes des cours après une étape terminée (`after_step`) et par ses
propres routes (statistiques, carnet d'erreurs, réglages).
"""

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.courses import service as courses
from app.courses.blocks import EXERCISE_TYPES
from app.learning import rules
from app.learning.schemas import (
    AnswerIn,
    BadgeOut,
    DayGoal,
    LearningStats,
    MistakeBook,
    MistakeOut,
    NotionCount,
    NotionState,
    PlayerOut,
    QuestOut,
    Reward,
    StreakOut,
    XPFactor,
    XPGain,
)
from app.models import (
    Course,
    CourseLevel,
    LearnerSettings,
    Lesson,
    LessonProgress,
    Mistake,
    Module,
    TriviaAnswer,
    TriviaQuiz,
    UserBadge,
    XPEvent,
)

DEFAULT_TIMEZONE = "Europe/Paris"
DEFAULT_GOAL = 50

# --- Réglages et jour local --------------------------------------------------------------


def settings_of(session: Session, user_id: int) -> LearnerSettings:
    """Réglages du compte (valeurs par défaut s'il n'en a jamais enregistré)."""
    found = session.get(LearnerSettings, user_id)
    return found or LearnerSettings(
        user_id=user_id, daily_goal=DEFAULT_GOAL, timezone=DEFAULT_TIMEZONE
    )


def valid_timezone(name: str) -> bool:
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return False
    return True


def save_settings(session: Session, user_id: int, daily_goal: int, timezone: str) -> None:
    found = session.get(LearnerSettings, user_id)
    if found is None:
        found = LearnerSettings(user_id=user_id)
        session.add(found)
    found.daily_goal = daily_goal
    found.timezone = timezone
    session.commit()


def now() -> datetime:
    """Heure actuelle (remplacée dans les tests pour avancer de quelques jours)."""
    return datetime.now(UTC)


def aware(value: datetime) -> datetime:
    """Date lue en base, avec son fuseau (SQLite le perd)."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def zone_of(session: Session, user_id: int) -> ZoneInfo:
    """Fuseau de l'apprenant (sinon Europe/Paris)."""
    return zone(settings_of(session, user_id).timezone)


def zone(name: str) -> ZoneInfo:
    """Fuseau de ce nom, sinon celui par défaut."""
    return ZoneInfo(name if valid_timezone(name) else DEFAULT_TIMEZONE)


def today_of(session: Session, user_id: int) -> date:
    """Jour local de l'apprenant (son fuseau, sinon Europe/Paris)."""
    return now().astimezone(zone_of(session, user_id)).date()


# --- XP, objectif, série ------------------------------------------------------------------


def add_xp(
    session: Session, user_id: int, day: date, gains: list[tuple[str, int]], lesson_id: int | None
) -> None:
    """Enregistre des gains d'XP (sans valider la transaction)."""
    for reason, amount in gains:
        if amount:
            session.add(
                XPEvent(
                    user_id=user_id,
                    day=day.isoformat(),
                    amount=amount,
                    reason=reason,
                    lesson_id=lesson_id,
                )
            )


def _events_of_day(session: Session, user_id: int, day: date) -> list[tuple[str, int | None]]:
    stmt = select(XPEvent.reason, XPEvent.lesson_id).where(
        XPEvent.user_id == user_id, XPEvent.day == day.isoformat()
    )
    return [(reason, lesson) for reason, lesson in session.execute(stmt)]


def quests_of_day(session: Session, user_id: int, day: date) -> list[QuestOut]:
    """Quêtes du jour du compte, avec leur avancement."""
    events = _events_of_day(session, user_id, day)
    reasons = {reason for reason, _ in events}
    out: list[QuestOut] = []
    for q in rules.daily_quests(day):
        progress = rules.quest_progress(q, events)
        out.append(
            QuestOut(
                code=q.code,
                title=q.title,
                icon=q.icon,
                target=q.target,
                progress=min(progress, q.target),
                done=rules.quest_reason(q.code) in reasons or progress >= q.target,
                xp=rules.QUEST_XP,
            )
        )
    return out


def award_quests(session: Session, user_id: int, day: date) -> list[tuple[str, int]]:
    """Ajoute les XP des quêtes du jour qui viennent d'être finies (sans valider)."""
    session.flush()
    events = _events_of_day(session, user_id, day)
    reasons = {reason for reason, _ in events}
    gains: list[tuple[str, int]] = []
    quests = rules.daily_quests(day)
    for q in quests:
        reason = rules.quest_reason(q.code)
        if reason not in reasons and rules.quest_progress(q, events) >= q.target:
            gains.append((reason, rules.QUEST_XP))
            reasons.add(reason)
    if "quests_all" not in reasons and all(rules.quest_reason(q.code) in reasons for q in quests):
        gains.append(("quests_all", rules.QUESTS_ALL_XP))
    add_xp(session, user_id, day, gains, None)
    return gains


def _player_out(total_xp: int) -> PlayerOut:
    p = rules.player_level(total_xp)
    return PlayerOut(level=p.level, title=p.title, into=p.into, needed=p.needed)


def _xp_by_day(session: Session, user_id: int) -> dict[str, int]:
    stmt = (
        select(XPEvent.day, func.sum(XPEvent.amount))
        .where(XPEvent.user_id == user_id)
        .group_by(XPEvent.day)
    )
    return {day: int(total or 0) for day, total in session.execute(stmt)}


def _streak(by_day: dict[str, int], today: date) -> rules.Streak:
    return rules.streak((date.fromisoformat(d) for d, xp in by_day.items() if xp > 0), today)


@dataclass(frozen=True)
class Standing:
    """Ce qu'un ami voit d'un compte."""

    level: int
    title: str
    streak: int


def standings(session: Session, user_ids: list[int]) -> dict[int, Standing]:
    """Niveau et série de plusieurs comptes, en deux requêtes quel que soit leur nombre."""
    by_user: dict[int, dict[str, int]] = {i: {} for i in user_ids}
    rows = session.execute(
        select(XPEvent.user_id, XPEvent.day, func.sum(XPEvent.amount))
        .where(XPEvent.user_id.in_(user_ids))
        .group_by(XPEvent.user_id, XPEvent.day)
    )
    for user_id, day, total in rows:
        by_user[user_id][day] = int(total or 0)
    zones = {
        user_id: name
        for user_id, name in session.execute(
            select(LearnerSettings.user_id, LearnerSettings.timezone).where(
                LearnerSettings.user_id.in_(user_ids)
            )
        )
    }
    moment = now()
    out: dict[int, Standing] = {}
    for user_id, by_day in by_user.items():
        level = rules.player_level(sum(by_day.values()))
        today = moment.astimezone(zone(zones.get(user_id, DEFAULT_TIMEZONE))).date()
        current = _streak(by_day, today).current
        out[user_id] = Standing(level=level.level, title=level.title, streak=current)
    return out


def _streak_out(s: rules.Streak) -> StreakOut:
    return StreakOut(current=s.current, best=s.best, freezes=s.freezes, active_today=s.active_today)


def _day_goal(by_day: dict[str, int], today: date, goal: int) -> DayGoal:
    xp = by_day.get(today.isoformat(), 0)
    return DayGoal(day=today.isoformat(), xp=xp, goal=goal, reached=xp >= goal)


# --- Notions et maîtrise -----------------------------------------------------------------


def lesson_notions(lesson: Lesson, level: CourseLevel) -> list[str]:
    """Notions d'une étape : celles du plan, sinon devinées par les mots du titre et du résumé.

    Un test reprend les notions des leçons de son module ; un examen ou un résumé express,
    tout le niveau (sans y rattacher d'erreur : voir `_mistake_notions`).
    """
    if lesson.kind == "test":
        out: list[str] = []
        for le in lesson.module.lessons:
            if le.kind == "lesson":
                out += [n for n in lesson_notions(le, level) if n not in out]
        return out
    if lesson.kind in ("exam", "recap"):
        return list(level.notions)
    if lesson.notions is not None:
        return [n for n in lesson.notions if n in level.notions]
    return rules.notions_of_text(level.notions, f"{lesson.title} {lesson.summary}")


def _block_text(block: dict[str, Any]) -> str:
    return " ".join(
        str(block.get(k, "")) for k in ("question", "prompt", "text", "instructions", "title")
    )


def _mistake_notions(mistake: Mistake, level: CourseLevel) -> list[str]:
    """Notions d'une erreur : celles de la leçon ; pour un examen, devinées par la question."""
    lesson = mistake.lesson
    if lesson.kind in ("exam", "recap"):
        return rules.notions_of_text(level.notions, _block_text(mistake.block))
    return lesson_notions(lesson, level)


def _open_mistakes(session: Session, user_id: int, lesson_ids: list[int]) -> list[Mistake]:
    if not lesson_ids:
        return []
    stmt = select(Mistake).where(
        Mistake.user_id == user_id, Mistake.status == "open", Mistake.lesson_id.in_(lesson_ids)
    )
    return list(session.scalars(stmt))


def _step(lesson: Lesson, progress: courses.Progress) -> rules.StepResult:
    done = progress.get(lesson.id)
    if done is None:
        return rules.StepResult(done=False)
    return rules.StepResult(
        done=True,
        correct=done.score_correct,
        total=done.score_total,
        passed=courses.passed(lesson, progress),
    )


def level_mastery(
    level: CourseLevel, progress: courses.Progress, mistakes: list[Mistake]
) -> list[NotionState]:
    """Maîtrise de chaque notion d'un niveau pour un compte."""
    lessons = courses.level_lessons(level)
    validated = courses.validated_by(level, progress) is not None
    wrong: Counter[str] = Counter()
    ids = {le.id for le in lessons}
    for m in mistakes:
        if m.lesson_id in ids:
            wrong.update(_mistake_notions(m, level))
    states: list[NotionState] = []
    for notion in level.notions:
        own = [le for le in lessons if le.kind == "lesson" and notion in lesson_notions(le, level)]
        modules = {le.module_id for le in own}
        tests = [le for le in lessons if le.kind == "test" and le.module_id in modules]
        states.append(
            NotionState(
                notion=notion,
                mastery=rules.mastery(
                    [_step(le, progress) for le in own],
                    [_step(le, progress) for le in tests],
                    level_validated=validated,
                    open_mistakes=wrong[notion],
                ),
            )
        )
    return states


def course_mastery(
    session: Session, user_id: int, course: Course, progress: courses.Progress
) -> dict[int, list[NotionState]]:
    """Maîtrise des notions de chaque niveau du cours, par id de niveau."""
    mistakes = _open_mistakes(session, user_id, [le.id for le in courses.ordered_lessons(course)])
    return {lv.id: level_mastery(lv, progress, mistakes) for lv in course.levels}


# --- Badges -------------------------------------------------------------------------------


def _courses_followed(session: Session, user_id: int) -> list[Course]:
    """Cours où le compte a terminé au moins une étape."""
    ids = (
        select(Module.course_id)
        .join(Lesson, Lesson.module_id == Module.id)
        .join(LessonProgress, LessonProgress.lesson_id == Lesson.id)
        .where(LessonProgress.user_id == user_id)
    )
    return list(session.scalars(select(Course).where(Course.id.in_(ids))))


@dataclass
class _Totals:
    levels: int = 0
    courses: int = 0
    notions: int = 0


def _course_totals(session: Session, user_id: int) -> _Totals:
    totals = _Totals()
    for course in _courses_followed(session, user_id):
        progress = courses.progress_of(session, user_id, course)
        validated = [lv for lv in course.levels if courses.validated_by(lv, progress)]
        totals.levels += len(validated)
        if courses.is_finished(course, progress):
            totals.courses += 1
        for states in course_mastery(session, user_id, course, progress).values():
            totals.notions += sum(1 for s in states if s.mastery == "maitrise")
    return totals


def _stats(session: Session, user_id: int, by_day: dict[str, int], today: date) -> dict[str, int]:
    done = session.execute(
        select(LessonProgress.score_correct, LessonProgress.score_total)
        .join(Lesson, Lesson.id == LessonProgress.lesson_id)
        .where(LessonProgress.user_id == user_id, Lesson.kind == "lesson")
    ).all()
    goal = settings_of(session, user_id).daily_goal
    fixed = session.scalar(
        select(func.count())
        .select_from(Mistake)
        .where(Mistake.user_id == user_id, Mistake.status == "fixed")
    )
    totals = _course_totals(session, user_id)
    culture_quizzes = session.scalar(
        select(func.count())
        .select_from(TriviaQuiz)
        .where(TriviaQuiz.user_id == user_id, TriviaQuiz.finished_at.is_not(None))
    )
    # Questions distinctes trouvées au moins une fois (une révision juste ne compte pas deux fois).
    culture_correct = session.scalar(
        select(func.count(func.distinct(TriviaAnswer.question_id))).where(
            TriviaAnswer.user_id == user_id, TriviaAnswer.correct.is_(True)
        )
    )
    quest_days = session.scalar(
        select(func.count())
        .select_from(XPEvent)
        .where(XPEvent.user_id == user_id, XPEvent.reason == "quests_all")
    )
    return {
        "quest_days": int(quest_days or 0),
        "player_level": rules.player_level(sum(by_day.values())).level,
        "lessons": len(done),
        "perfect": sum(1 for c, t in done if t and c == t),
        "best_streak": _streak(by_day, today).best,
        "goal_days": sum(1 for xp in by_day.values() if xp >= goal),
        "levels": totals.levels,
        "courses": totals.courses,
        "fixed": int(fixed or 0),
        "notions": totals.notions,
        "xp": sum(by_day.values()),
        "culture_quizzes": int(culture_quizzes or 0),
        "culture_correct": int(culture_correct or 0),
    }


def _award_badges(session: Session, user_id: int, stats: dict[str, int]) -> list[UserBadge]:
    """Enregistre les badges nouvellement atteints et les renvoie."""
    have = set(session.scalars(select(UserBadge.code).where(UserBadge.user_id == user_id)))
    new: list[UserBadge] = []
    for code in sorted(rules.earned_badges(stats) - have):
        badge = UserBadge(user_id=user_id, code=code, earned_at=datetime.now(UTC))
        try:
            # Point de reprise : un badge attribué en même temps par une autre requête
            # n'annule que son propre ajout.
            with session.begin_nested():
                session.add(badge)
        except IntegrityError:
            continue
        new.append(badge)
    if new:
        session.commit()
    return new


def _badge_out(code: str, earned_at: datetime | None) -> BadgeOut:
    b = rules.BADGE_BY_CODE[code]
    return BadgeOut(
        code=b.code, title=b.title, description=b.description, icon=b.icon, earned_at=earned_at
    )


# --- Carnet d'erreurs ----------------------------------------------------------------------


def _is_exercise(block: Any) -> bool:
    return isinstance(block, dict) and (
        block.get("type") in EXERCISE_TYPES
        or (block.get("type") == "sandbox" and bool(block.get("is_exercise")))
    )


def answers_match(
    blocks: list[dict[str, Any]], answers: list[AnswerIn], correct: int, total: int
) -> bool:
    """Réponses cohérentes avec le score : une par exercice, autant de justes que `correct`."""
    indexes = [a.index for a in answers]
    exercises = {i for i, b in enumerate(blocks) if _is_exercise(b)}
    return (
        len(set(indexes)) == len(indexes) == total
        and set(indexes) == exercises
        and sum(a.correct for a in answers) == correct
    )


def _record_answers(
    session: Session,
    user_id: int,
    lesson: Lesson,
    blocks: list[dict[str, Any]],
    answers: list[AnswerIn],
    adapted: bool,
    today: date,
) -> tuple[int, int, list[tuple[str, int]]]:
    """Note les erreurs d'une étape ; une erreur à revoir réussie compte comme une révision.

    Renvoie (nouvelles erreurs, erreurs corrigées, gains d'XP des révisions).
    """
    prefix = "a" if adapted else ""
    keys = {f"{prefix}{a.index}": a for a in answers if a.index < len(blocks)}
    existing = {
        m.block_key: m
        for m in session.scalars(
            select(Mistake).where(
                Mistake.user_id == user_id,
                Mistake.lesson_id == lesson.id,
                Mistake.block_key.in_(list(keys)),
            )
        )
    }
    new = fixed = 0
    gains: list[tuple[str, int]] = []
    for key, answer in keys.items():
        block = blocks[answer.index]
        if not _is_exercise(block):
            continue
        found = existing.get(key)
        if not answer.correct:
            if found is None:
                session.add(
                    Mistake(
                        user_id=user_id,
                        lesson_id=lesson.id,
                        block_key=key,
                        block=block,
                        given=answer.given,
                        due=rules.review_mistake(0, False, today).due.isoformat(),
                    )
                )
                new += 1
            else:
                if found.status == "fixed":
                    new += 1
                _apply_review(found, False, answer.given, today)
        elif found is not None and found.status == "open" and found.due <= today.isoformat():
            gain = _apply_review(found, True, answer.given, today)
            gains += gain
            fixed += found.status == "fixed"
    return new, fixed, gains


def _apply_review(m: Mistake, correct: bool, given: str, today: date) -> list[tuple[str, int]]:
    after = rules.review_mistake(m.streak, correct, today)
    m.status = after.status
    m.streak = after.streak
    m.due = after.due.isoformat()
    m.reviewed_at = datetime.now(UTC)
    if not correct:
        m.times_wrong += 1
        if given:
            m.given = given
        return []
    if after.status == "fixed":
        return [
            ("mistake_review", rules.XP_MISTAKE_REVIEW),
            ("mistake_fixed", rules.XP_MISTAKE_FIXED),
        ]
    return [("mistake_review", rules.XP_MISTAKE_REVIEW)]


def mistake_out(m: Mistake, today: date) -> MistakeOut:
    lesson = m.lesson
    level = courses.lesson_level(lesson)
    course = lesson.module.course
    return MistakeOut(
        id=m.id,
        course_id=course.id,
        course_title=course.title,
        level_title=level.title,
        lesson_id=lesson.id,
        lesson_title=lesson.title,
        lesson_kind=lesson.kind,
        notions=_mistake_notions(m, level),
        block=m.block,
        given=m.given,
        status="fixed" if m.status == "fixed" else "open",
        streak=m.streak,
        times_wrong=m.times_wrong,
        due=m.due,
        due_today=m.status == "open" and m.due <= today.isoformat(),
        created_at=m.created_at,
    )


def _readable_mistakes(session: Session, user_id: int) -> list[Mistake]:
    """Erreurs du compte sur des cours qu'il peut encore ouvrir."""
    stmt = (
        select(Mistake)
        .join(Lesson, Lesson.id == Mistake.lesson_id)
        .join(Module, Module.id == Lesson.module_id)
        .join(Course, Course.id == Module.course_id)
        .where(Mistake.user_id == user_id, courses.readable(user_id))
        .order_by(Mistake.due, Mistake.id)
    )
    return list(session.scalars(stmt))


FIXED_SHOWN = 20


def mistake_book(session: Session, user_id: int, course_id: int | None = None) -> MistakeBook:
    today = today_of(session, user_id)
    found = _readable_mistakes(session, user_id)
    if course_id is not None:
        found = [m for m in found if m.lesson.module.course_id == course_id]
    outs = [mistake_out(m, today) for m in found]
    fixed = sorted(
        (o for o in outs if o.status == "fixed"),
        key=lambda o: o.created_at,
        reverse=True,
    )
    still = [o for o in outs if o.status == "open"]
    counts: Counter[str] = Counter(n for o in still for n in o.notions)
    return MistakeBook(
        due=[o for o in still if o.due_today],
        later=[o for o in still if not o.due_today],
        fixed=fixed[:FIXED_SHOWN],
        fixed_total=len(fixed),
        by_notion=[NotionCount(notion=n, count=c) for n, c in counts.most_common() if c > 1],
    )


def get_mistake(session: Session, user_id: int, mistake_id: int) -> Mistake | None:
    found = session.get(Mistake, mistake_id)
    if found is None or found.user_id != user_id:
        return None
    course = found.lesson.module.course
    return found if courses.get_course(session, user_id, course.id) is not None else None


def review(
    session: Session, user_id: int, mistake: Mistake, correct: bool, given: str
) -> tuple[bool, Reward | None]:
    """Révision d'une erreur du carnet. Pas encore à revoir : simple entraînement."""
    today = today_of(session, user_id)
    if mistake.status != "open" or mistake.due > today.isoformat():
        return True, None
    before = _snapshot(session, user_id, today)
    gains = _apply_review(mistake, correct, given, today)
    add_xp(session, user_id, today, gains, mistake.lesson_id)
    quest_gains = award_quests(session, user_id, today)
    session.commit()
    level = courses.lesson_level(mistake.lesson)
    progress = courses.progress_of(session, user_id, mistake.lesson.module.course)
    notions = [
        s
        for s in level_mastery(
            level, progress, _open_mistakes(session, user_id, [mistake.lesson_id])
        )
        if s.notion in _mistake_notions(mistake, level)
    ]
    return False, _reward(
        session,
        user_id,
        today,
        before,
        gains,
        notions,
        new_mistakes=0,
        fixed=int(mistake.status == "fixed"),
        quest_gains=quest_gains,
    )


# --- Après une étape ----------------------------------------------------------------------


@dataclass(frozen=True)
class Before:
    """État d'une étape avant d'enregistrer le nouveau score."""

    done: bool
    correct: int | None
    passed: bool
    level_validated: bool


def before_step(lesson: Lesson, progress: courses.Progress) -> Before:
    done = progress.get(lesson.id)
    return Before(
        done=done is not None,
        correct=done.score_correct if done else None,
        passed=bool(courses.passed(lesson, progress)),
        level_validated=courses.validated_by(courses.lesson_level(lesson), progress) is not None,
    )


@dataclass(frozen=True)
class _Snapshot:
    total: int
    today_xp: int
    active_today: bool


def _snapshot(session: Session, user_id: int, today: date) -> _Snapshot:
    by_day = _xp_by_day(session, user_id)
    xp_today = by_day.get(today.isoformat(), 0)
    return _Snapshot(sum(by_day.values()), xp_today, xp_today > 0)


def _replayed_today(session: Session, user_id: int, lesson_id: int, today: date) -> bool:
    return (
        session.scalar(
            select(func.count())
            .select_from(XPEvent)
            .where(
                XPEvent.user_id == user_id,
                XPEvent.lesson_id == lesson_id,
                XPEvent.day == today.isoformat(),
                XPEvent.reason == "replay",
            )
        )
        or 0
    ) > 0


# Gains qui dépendent du score : seulement quand les réponses le justifient.
UNCHECKED_GAINS = {"exercises", "perfect", "improved"}


def after_step(
    session: Session,
    user_id: int,
    lesson: Lesson,
    before: Before,
    correct: int,
    total: int,
    answers: list[AnswerIn],
    blocks: list[dict[str, Any]],
    adapted: bool,
) -> Reward:
    """XP, erreurs et badges d'une étape dont le score vient d'être enregistré."""
    today = today_of(session, user_id)
    snap = _snapshot(session, user_id, today)
    course = lesson.module.course
    progress = courses.progress_of(session, user_id, course)
    level = courses.lesson_level(lesson)
    gains = rules.lesson_xp(
        correct=correct,
        total=total,
        passed=courses.passed(lesson, progress),
        first_time=not before.done,
        previous_correct=before.correct,
        previously_passed=before.passed,
        replayed_today=before.done and _replayed_today(session, user_id, lesson.id, today),
    )
    if total and not answers:
        # Score sans le détail des réponses (ancien client) : il n'est pas recoupé, donc
        # pas d'XP liés aux exercices justes.
        gains = [g for g in gains if g[0] not in UNCHECKED_GAINS]
    difficulty = module_difficulty(lesson.module)
    factor = rules.xp_factor(level.level, difficulty)
    gains = rules.scale_gains(gains, factor)
    if not before.level_validated and courses.validated_by(level, progress):
        gains.append(("level", rules.level_bonus(level.level)))
    new, fixed, review_gains = _record_answers(
        session, user_id, lesson, blocks, answers, adapted, today
    )
    gains += review_gains
    add_xp(session, user_id, today, gains, lesson.id)
    quest_gains = award_quests(session, user_id, today)
    session.commit()
    own = lesson_notions(lesson, level) if lesson.kind != "recap" else []
    mistakes = _open_mistakes(session, user_id, [le.id for le in courses.level_lessons(level)])
    notions = [s for s in level_mastery(level, progress, mistakes) if s.notion in own]
    reward = _reward(
        session,
        user_id,
        today,
        snap,
        gains,
        notions,
        new_mistakes=new,
        fixed=fixed,
        quest_gains=quest_gains,
    )
    reward.factor = XPFactor(value=round(factor, 2), level=level.level, difficulty=difficulty)
    return reward


def module_difficulty(module: Module) -> rules.Difficulty:
    """Difficulté d'un module (examen : difficile ; résumé et cours d'avant : moyen)."""
    if module.kind == "exam":
        return "difficile"
    for found in rules.DIFFICULTIES:
        if module.kind == "module" and module.difficulty == found:
            return found
    return "moyen"


def grant(session: Session, user_id: int, gains: list[tuple[str, int]]) -> Reward:
    """Ajoute des XP hors d'une étape de cours (culture générale) et renvoie la récompense
    (série, objectif du jour, badges)."""
    today = today_of(session, user_id)
    snap = _snapshot(session, user_id, today)
    add_xp(session, user_id, today, gains, None)
    quest_gains = award_quests(session, user_id, today)
    session.commit()
    return _reward(
        session, user_id, today, snap, gains, [], new_mistakes=0, fixed=0, quest_gains=quest_gains
    )


def _reward(
    session: Session,
    user_id: int,
    today: date,
    before: _Snapshot,
    gains: list[tuple[str, int]],
    notions: list[NotionState],
    *,
    new_mistakes: int,
    fixed: int,
    quest_gains: list[tuple[str, int]],
) -> Reward:
    by_day = _xp_by_day(session, user_id)
    goal = settings_of(session, user_id).daily_goal
    day = _day_goal(by_day, today, goal)
    new_badges = _award_badges(session, user_id, _stats(session, user_id, by_day, today))
    xp = sum(a for _, a in gains)
    total = sum(by_day.values())
    return Reward(
        xp=xp,
        gains=[
            XPGain(reason=r, label=rules.REASON_LABELS.get(r, r), amount=a) for r, a in gains if a
        ],
        total_xp=total,
        today=day,
        goal_just_reached=day.reached and before.today_xp < goal,
        streak=_streak_out(_streak(by_day, today)),
        streak_extended=xp > 0 and not before.active_today,
        new_badges=[_badge_out(b.code, b.earned_at) for b in new_badges],
        notions=notions,
        new_mistakes=new_mistakes,
        mistakes_fixed=fixed,
        player=_player_out(total),
        level_up=rules.player_level(total).level > rules.player_level(before.total).level,
        quests=quests_of_day(session, user_id, today),
        quests_completed=[r.removeprefix("quest_") for r, _ in quest_gains if r != "quests_all"],
        quest_xp=sum(a for _, a in quest_gains),
    )


# --- Statistiques ------------------------------------------------------------------------


def learning_stats(session: Session, user_id: int, *, full: bool = False) -> LearningStats:
    """XP, série, objectif, badges obtenus et erreurs à revoir.

    `full` : recalcule aussi les badges mérités (dont ceux de la progression d'avant le
    jalon) et les notions maîtrisées, ce qui parcourt tous les cours suivis. La barre du
    haut, appelée à chaque page, s'en passe.
    """
    today = today_of(session, user_id)
    by_day = _xp_by_day(session, user_id)
    goal = settings_of(session, user_id).daily_goal
    notions: int | None = None
    if full:
        stats = _stats(session, user_id, by_day, today)
        _award_badges(session, user_id, stats)
        notions = stats["notions"]
    earned = {
        b.code: b.earned_at
        for b in session.scalars(select(UserBadge).where(UserBadge.user_id == user_id))
    }
    mistakes = [m for m in _readable_mistakes(session, user_id) if m.status == "open"]
    return LearningStats(
        player=_player_out(sum(by_day.values())),
        quests=quests_of_day(session, user_id, today),
        total_xp=sum(by_day.values()),
        today=_day_goal(by_day, today, goal),
        streak=_streak_out(_streak(by_day, today)),
        badges=[_badge_out(b.code, earned.get(b.code)) for b in rules.BADGES],
        mistakes_due=sum(1 for m in mistakes if m.due <= today.isoformat()),
        mistakes_open=len(mistakes),
        notions_mastered=notions,
    )
