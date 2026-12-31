"""Culture générale : banque de questions, parties, réponses, défi du jour, révisions.

Les questions sont communes à tous les comptes (banque) ; les parties, réponses, niveaux,
révisions et signalements sont propres à chaque compte (filtrés par `user_id`).
"""

import logging
import random
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import Select, case, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.roles import label_of
from app.culture import rules, subjects, twins
from app.culture.generate import (
    BATCH_SIZE,
    ToCheck,
    VerifiedQuestion,
    check,
    clean_explanation,
    contradicts,
    write_batch,
)
from app.culture.popular import popular, visible
from app.culture.schemas import (
    AnswerStats,
    CultureOverview,
    DailyOut,
    InterestingListOut,
    InterestingOut,
    QuestionOut,
    QuizOut,
    QuizResult,
    QuizSummary,
    RankingOut,
    SubjectOut,
    SubjectsOut,
    ThemeOut,
)
from app.culture.themes import THEME_BY_CODE, THEMES
from app.learning import rules as learning_rules
from app.learning import service as learning
from app.mcq import cue_problems, display_orders, spread_ranks
from app.models import (
    QuizRoom,
    TriviaAnswer,
    TriviaDaily,
    TriviaProgress,
    TriviaQuestion,
    TriviaQuiz,
    TriviaRating,
    TriviaReport,
    TriviaReview,
    User,
)

# Une partie de thème relance l'IA quand il reste moins de questions jamais vues :
MIN_UNSEEN = rules.QUIZ_SIZE
# Sujets précis montrés dans « Quiz prêts ».
MAX_SUBJECTS = 12
# Sujets renvoyés par une recherche.
MAX_FOUND = 60
# Questions récentes passées à l'IA pour qu'elle ne les répète pas ; davantage sur un sujet
# précis, où elles se ressemblent plus.
AVOID, AVOID_SUBJECT = 60, 200
# Tours de « choisir, vérifier, remplacer les questions écartées » avant de servir une partie.
CONFIRM_ROUNDS = 3

logger = logging.getLogger(__name__)


class CultureError(Exception):
    """Partie impossible : la raison est montrée à l'élève."""

    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


# --- Lectures ---------------------------------------------------------------------------


def _seen(session: Session, user_id: int) -> set[int]:
    """Questions déjà servies au compte, dans n'importe quelle partie."""
    seen: set[int] = set()
    stmt = select(TriviaQuiz.question_ids).where(TriviaQuiz.user_id == user_id)
    for ids in session.scalars(stmt):
        seen.update(ids)
    return seen


def _reported(session: Session, user_id: int) -> set[int]:
    return set(
        session.scalars(select(TriviaReport.question_id).where(TriviaReport.user_id == user_id))
    )


def _active(
    session: Session, theme: str | None = None, subject_key: str = ""
) -> Select[TriviaQuestion]:
    """Questions actives. Celles d'un sujet précis ne servent qu'à ce sujet : sans
    `subject_key`, seules les questions de thème (sujet vide) sont prises."""
    stmt = select(TriviaQuestion).where(TriviaQuestion.status == "active")
    if theme:
        stmt = stmt.where(TriviaQuestion.theme == theme)
    if not subject_key:
        return stmt.where(TriviaQuestion.subject_key == "")
    return stmt.where(subjects.on_subject(session, subject_key))


def _ratings(
    session: Session, user_id: int, question_ids: Iterable[int] | None = None
) -> dict[int, str]:
    """Notes d'intérêt du compte, par question (seulement `question_ids` s'il est donné)."""
    stmt = select(TriviaRating.question_id, TriviaRating.rating).where(
        TriviaRating.user_id == user_id
    )
    if question_ids is not None:
        stmt = stmt.where(TriviaRating.question_id.in_(list(question_ids)))
    return dict(session.execute(stmt).all())


def _was_served(session: Session, user_id: int, question_id: int) -> bool:
    """La question a-t-elle été servie au compte ? Une réponse le prouve (requête indexée) ;
    sinon on ne regarde que les parties où une question peut rester sans réponse : pas finies,
    ou jouées dans un salon (temps écoulé)."""
    answered = session.scalar(
        select(
            exists().where(TriviaAnswer.user_id == user_id, TriviaAnswer.question_id == question_id)
        )
    )
    if answered:
        return True
    pending = select(TriviaQuiz.question_ids).where(
        TriviaQuiz.user_id == user_id,
        or_(TriviaQuiz.finished_at.is_(None), TriviaQuiz.kind == "room"),
    )
    return any(question_id in ids for ids in session.scalars(pending))


def _tastes(session: Session, user_id: int) -> tuple[dict[str, float], dict[str, float]]:
    """Intérêt du compte par thème et par sujet de cours normalisé (de -1 à 1)."""
    by_theme: dict[str, list[str]] = {}
    by_topic: dict[str, list[str]] = {}
    rows = session.execute(
        select(TriviaQuestion.theme, TriviaQuestion.topic, TriviaRating.rating)
        .join(TriviaRating, TriviaRating.question_id == TriviaQuestion.id)
        .where(TriviaRating.user_id == user_id)
    )
    for theme, topic, rating in rows:
        by_theme.setdefault(theme, []).append(rating)
        if topic:
            by_topic.setdefault(rules.normalize(topic), []).append(rating)
    themes = {k: v for k, r in by_theme.items() if (v := rules.interest(r)) is not None}
    topics = {k: v for k, r in by_topic.items() if (v := rules.interest(r)) is not None}
    return themes, topics


def level_of(session: Session, user_id: int, theme: str) -> int:
    found = session.get(TriviaProgress, (user_id, theme))
    return found.level if found else rules.MIN_LEVEL


def _stats(session: Session, question_ids: Iterable[int]) -> dict[int, AnswerStats]:
    ids = list(question_ids)
    if not ids:
        return {}
    rows = session.execute(
        select(
            TriviaAnswer.question_id,
            func.count(),
            func.sum(case((TriviaAnswer.correct.is_(True), 1), else_=0)),
        )
        .where(TriviaAnswer.question_id.in_(ids), TriviaAnswer.first.is_(True))
        .group_by(TriviaAnswer.question_id)
    ).all()
    out: dict[int, AnswerStats] = {}
    for qid, count, correct in rows:
        good = int(correct or 0)
        out[qid] = AnswerStats(
            count=int(count), correct=good, rate=round(100 * good / count) if count else None
        )
    return out


def stats_of(session: Session, question_id: int) -> AnswerStats | None:
    return _stats(session, [question_id]).get(question_id)


def _title(quiz: TriviaQuiz) -> str:
    if quiz.kind == "theme" and quiz.theme in THEME_BY_CODE:
        return THEME_BY_CODE[quiz.theme].label
    return {
        "mix": "Mélange",
        "subject": quiz.subject,
        "daily": "Défi du jour",
        "review": "À revoir",
        "room": "Salon entre amis",
    }.get(quiz.kind, "Culture G")


def _answers(session: Session, quiz: TriviaQuiz) -> dict[int, TriviaAnswer]:
    return {
        a.question_id: a
        for a in session.scalars(select(TriviaAnswer).where(TriviaAnswer.quiz_id == quiz.id))
    }


def display_order(session: Session, question_ids: Sequence[int]) -> dict[int, list[int]]:
    """Ordre d'affichage des choix de chaque question d'une partie. Il ne dépend que de ses
    questions : le même à chaque relecture, et pour tous les joueurs d'un salon."""
    found = {
        q.id: q
        for q in session.scalars(select(TriviaQuestion).where(TriviaQuestion.id.in_(question_ids)))
    }
    ids = [qid for qid in question_ids if qid in found]
    orders = display_orders(
        [(list(found[qid].choices), found[qid].correct_index) for qid in ids],
        seed=",".join(map(str, question_ids)),
    )
    return dict(zip(ids, orders, strict=True))


def question_out(
    q: TriviaQuestion,
    order: list[int],
    answer: TriviaAnswer | None,
    stats: AnswerStats | None,
    reported: bool,
    rating: str | None = None,
    *,
    revealed: bool = False,
    level: int | None = None,
) -> QuestionOut:
    """`level` : difficulté dans cette partie, si elle n'est pas celle de la question.
    `revealed` : montre la bonne réponse même sans réponse du compte (salon, temps écoulé)."""
    out = QuestionOut(
        id=q.id,
        theme=q.theme,
        difficulty=level or q.difficulty,
        kind="qcm" if q.kind == "qcm" else "vrai_faux",
        question=q.question,
        choices=list(q.choices),
        order=order,
        reported=reported,
        human=q.human,
    )
    if answer is not None:
        out.choice = answer.choice
        out.correct = answer.correct
    if answer is not None or revealed:
        out.rating = rating  # type: ignore[assignment]
        out.correct_index = q.correct_index
        out.explanation = clean_explanation(q.explanation)
        out.highlight = q.highlight or None
        out.topic = q.topic or None
        out.topics = [t for t in [q.topic, *(q.more_topics or [])] if t]
        out.stats = stats or AnswerStats(count=0, correct=0, rate=None)
    return out


def levels_of(game: TriviaQuiz | QuizRoom) -> dict[int, int]:
    """Difficulté des questions dans cette partie ; vide quand elle n'est pas notée."""
    if len(game.levels) != len(game.question_ids):
        return {}
    return dict(zip(game.question_ids, game.levels, strict=True))


def knew_daily(session: Session, day: str) -> list[int]:
    """Comptes qui ont vu les réponses du défi en le préparant : pas dans son classement."""
    daily = session.get(TriviaDaily, day)
    return list(daily.seen_by) if daily is not None else []


def _daily_ranking(session: Session, quiz: TriviaQuiz) -> RankingOut | None:
    knew = knew_daily(session, quiz.day)
    if quiz.user_id in knew:
        return None
    others = list(
        session.scalars(
            select(TriviaQuiz.correct).where(
                TriviaQuiz.kind == "daily",
                TriviaQuiz.day == quiz.day,
                TriviaQuiz.finished_at.is_not(None),
                TriviaQuiz.id != quiz.id,
                TriviaQuiz.user_id.not_in(knew),
            )
        )
    )
    r = rules.ranking(quiz.correct, others)
    return RankingOut(players=r.players, average=round(r.average, 1), beaten=r.beaten)


def _result(session: Session, quiz: TriviaQuiz, level_after: int | None) -> QuizResult:
    return QuizResult(
        correct=quiz.correct,
        total=len(quiz.question_ids),
        level_before=quiz.level,
        level_after=level_after,
        ranking=_daily_ranking(session, quiz) if quiz.kind == "daily" else None,
    )


def quiz_out(session: Session, user_id: int, quiz: TriviaQuiz) -> QuizOut:
    questions = {
        q.id: q
        for q in session.scalars(
            select(TriviaQuestion).where(TriviaQuestion.id.in_(quiz.question_ids))
        )
    }
    orders = display_order(session, quiz.question_ids)
    levels = levels_of(quiz)
    answers = _answers(session, quiz)
    # Partie de salon finie : les questions restées sans réponse montrent aussi la leur.
    revealed = quiz.kind == "room" and quiz.finished_at is not None
    stats = _stats(session, quiz.question_ids if revealed else answers)
    reported = _reported(session, user_id)
    ratings = _ratings(session, user_id, quiz.question_ids)
    result = None
    if quiz.finished_at is not None:
        after = level_of(session, user_id, quiz.theme) if quiz.level and quiz.theme else None
        result = _result(session, quiz, after)
    return QuizOut(
        id=quiz.id,
        kind=quiz.kind,
        title=_title(quiz),
        theme=quiz.theme,
        subject=quiz.subject,
        difficulty=quiz.difficulty,
        level=quiz.level,
        questions=[
            question_out(
                questions[qid],
                orders[qid],
                answers.get(qid),
                stats.get(qid),
                qid in reported,
                ratings.get(qid),
                revealed=revealed,
                level=levels.get(qid),
            )
            for qid in quiz.question_ids
            if qid in questions
        ],
        result=result,
    )


def get_quiz(session: Session, user_id: int, quiz_id: int) -> TriviaQuiz | None:
    """Partie du compte. Celle d'un salon ne s'ouvre qu'une fois finie : avant, elle donnerait
    les questions d'avance et la correction avant les autres."""
    quiz = session.get(TriviaQuiz, quiz_id)
    if quiz is None or quiz.user_id != user_id:
        return None
    return None if quiz.kind == "room" and quiz.finished_at is None else quiz


# --- Banque -----------------------------------------------------------------------------


def store(
    session: Session,
    user_id: int,
    ai: str,
    subject: str,
    questions: list[VerifiedQuestion],
    *,
    human: bool = False,
) -> list[int]:
    """Ajoute un lot à la banque, sans les doublons ; renvoie les questions ajoutées."""
    added: list[int] = []
    for q in questions:
        print_ = rules.fingerprint(q.question)
        if not print_ or session.scalar(
            select(TriviaQuestion.id).where(TriviaQuestion.fingerprint == print_)
        ):
            continue
        row = TriviaQuestion(
            theme=q.theme,
            subject=subject.strip()[:120],
            subject_key=rules.normalize(subject)[:120],
            difficulty=q.difficulty,
            kind=q.kind,
            question=q.question.strip(),
            choices=[c.strip() for c in q.choices],
            correct_index=q.correct_index,
            explanation=q.explanation.strip(),
            highlight=q.highlight,
            topic=q.topic.strip()[:120],
            more_topics=q.more_topics,
            tags=q.tags,
            fact=q.fact,
            compared=q.compared,
            fingerprint=print_,
            # write_batch ne renvoie que des questions confirmées par la vérification.
            checked=True,
            created_by=user_id,
            ai=ai[:120],
            human=human,
        )
        try:
            with session.begin_nested():
                session.add(row)
        except IntegrityError:
            continue  # même question ajoutée en même temps par une autre requête
        added.append(row.id)
    session.commit()
    return added


async def fill_bank(
    session: Session,
    user_id: int,
    writer: Provider,
    reviewer: Provider | None,
    theme: str | None,
    subject: str,
) -> int:
    """Écrit et vérifie un lot pour tous, sans tenir compte des goûts du compte ; renvoie le
    nombre ajouté. Refused et AIError remontent."""
    return await _fill(session, user_id, writer, reviewer, theme, subject, tastes=False)


async def write_chosen(
    session: Session,
    user_id: int,
    writer: Provider,
    reviewer: Provider | None,
    theme: str | None,
    subject: str,
    difficulty: int | None,
) -> list[int]:
    """Lot demandé par un rédacteur (CUL-25), dans la banque comme les autres ; renvoie les
    questions ajoutées. Refused et AIError remontent."""
    return await _write(
        session,
        user_id,
        writer,
        reviewer,
        theme,
        subject,
        tastes=False,
        difficulty=difficulty,
    )


def _recent_questions(session: Session, theme: str | None, subject_key: str) -> list[str]:
    stmt = select(TriviaQuestion.question).order_by(TriviaQuestion.id.desc())
    stmt = stmt.limit(AVOID_SUBJECT if subject_key else AVOID)
    if subject_key:
        stmt = stmt.where(subjects.on_subject(session, subject_key))
    elif theme:
        stmt = stmt.where(TriviaQuestion.theme == theme)
    return list(session.scalars(stmt))


def _rated_topics(
    session: Session, user_id: int, theme: str | None, limit: int = 8
) -> tuple[list[str], list[str]]:
    """Sujets de cours des questions que le compte a trouvées intéressantes, et de celles qui
    ne l'ont pas intéressé (les plus récentes d'abord) : l'IA en tient compte en écrivant."""
    stmt = (
        select(TriviaQuestion.topic, TriviaRating.rating)
        .join(TriviaRating, TriviaRating.question_id == TriviaQuestion.id)
        .where(TriviaRating.user_id == user_id, TriviaRating.rating != "moyen")
        .order_by(TriviaRating.updated_at.desc())
    )
    if theme:
        stmt = stmt.where(TriviaQuestion.theme == theme)
    likes: list[str] = []
    dislikes: list[str] = []
    for topic, rating in session.execute(stmt):
        target = likes if rating == "interessant" else dislikes
        if topic and topic not in target and len(target) < limit:
            target.append(topic)
    return likes, dislikes


async def _fill(
    session: Session,
    user_id: int,
    writer: Provider | None,
    reviewer: Provider | None,
    theme: str | None,
    subject: str,
    *,
    tastes: bool = True,
    difficulty: int | None = None,
) -> int:
    """Fait écrire un lot (voir _write) ; renvoie le nombre ajouté."""
    written = await _write(
        session,
        user_id,
        writer,
        reviewer,
        theme,
        subject,
        tastes=tastes,
        difficulty=difficulty,
    )
    return len(written)


async def _write(
    session: Session,
    user_id: int,
    writer: Provider | None,
    reviewer: Provider | None,
    theme: str | None,
    subject: str,
    *,
    tastes: bool,
    difficulty: int | None,
) -> list[int]:
    """Fait écrire un lot de questions par l'IA du compte, toutes de `difficulty` si elle est
    donnée ; renvoie celles qui sont ajoutées. Lève CultureError sans IA ;
    Refused et AIError remontent."""
    if writer is None:
        missing, choice = "", ""
        if difficulty is not None:
            missing = f" de difficulté « {rules.LEVEL_LABELS[difficulty]} »"
            choice = "choisis une autre difficulté, ou "
        raise CultureError(
            f"Il n'y a plus assez de questions nouvelles{missing} : {choice}ajoute une IA dans "
            "Réglages pour en faire écrire d'autres.",
            503,
        )
    key = subjects.key_of(subject)
    likes: list[str] = []
    dislikes: list[str] = []
    if tastes and not subject:
        likes, dislikes = _rated_topics(session, user_id, theme)
    recent = _recent_questions(session, theme, key)
    session.commit()  # rend la connexion à la base pendant l'attente de l'IA
    written = await write_batch(
        writer,
        reviewer,
        theme,
        subject,
        recent,
        likes=likes,
        dislikes=dislikes,
        difficulty=difficulty,
    )
    written = await twins.only_new(session, reviewer or writer, written)
    return store(session, user_id, label_of(writer), subject, written)


# --- Vérification des questions d'avant la vérification (CUL-10) -------------------------


async def confirm(
    session: Session, verifier: Provider | None, questions: list[TriviaQuestion]
) -> bool:
    """Vérifie les questions pas encore vérifiées parmi `questions` : confirmées, elles sont
    marquées ; sinon retirées pour tous. Sans IA, seules les contradictions évidentes sont
    retirées. Une vérification qui échoue laisse les questions telles quelles (la partie se
    joue quand même). Renvoie True si au moins une question a été retirée."""
    pending = [q for q in questions if not q.checked and q.status == "active"]
    if not pending:
        return False
    items = [
        ToCheck(q.question, list(q.choices), clean_explanation(q.explanation), q.correct_index)
        for q in pending
    ]
    verdicts: list[bool | None] = [
        False if contradicts(i) or cue_problems(i.choices, i.correct_index) else None for i in items
    ]
    if verifier is not None:
        try:
            checked = await check(verifier, items)
        except AIError as exc:
            logger.warning("Vérification des questions impossible : %s", exc)
        else:
            for i, c in enumerate(checked):
                if verdicts[i] is None:
                    verdicts[i] = c.good
                    if c.good:
                        # Réécrite si elle semblait dire le contraire de la réponse (CUL-17).
                        pending[i].explanation = c.explanation
                        pending[i].highlight = c.highlight
                        pending[i].tags = pending[i].tags or list(c.tags)
    removed = False
    for q, verdict in zip(pending, verdicts, strict=True):
        if verdict is True:
            q.checked = True
        elif verdict is False:
            q.status = "hidden"
            removed = True
    session.commit()
    return removed


def _quiz_of(q: TriviaQuestion) -> tuple[list[str], int]:
    return list(q.choices), q.correct_index


async def _pick_confirmed(
    session: Session,
    verifier: Provider | None,
    found: list[TriviaQuestion],
    wanted: dict[int, int],
    size: int = rules.QUIZ_SIZE,
) -> list[int]:
    """Choisit les questions d'une partie, vérifie celles qui ne l'ont jamais été et remplace
    celles qui sont écartées."""
    pool = spread_ranks(found, _quiz_of)
    ids: list[int] = []
    for _ in range(CONFIRM_ROUNDS):
        ids = rules.pick([(q.id, q.difficulty) for q in pool], wanted, size)
        picked = set(ids)
        chosen = [q for q in pool if q.id in picked]
        if not await confirm(session, verifier, chosen):
            return ids
        pool = [q for q in pool if q.status == "active"]
    return rules.pick([(q.id, q.difficulty) for q in pool], wanted, size)


# --- Questions des sujets rangés en dessous (CUL-19) --------------------------------------


@dataclass
class _Below:
    """Questions des sujets que contient le thème ou le sujet choisi, niveau par niveau."""

    # Par niveau : une question de chaque sujet d'abord, pour qu'aucun ne prenne toute la place.
    levels: list[list[int]]
    # Difficulté pour qui n'a pas choisi ces sujets.
    difficulty: dict[int, int]

    @property
    def count(self) -> int:
        return sum(map(len, self.levels))


def _below(
    found: list[dict[str, dict[int, int]]], exclude: set[int], only: int | None = None
) -> _Below:
    """`only` : seulement les questions de cette difficulté."""
    out = _Below([], {})
    for level in found:
        rounds: list[tuple[int, float, int]] = []
        for questions in level.values():
            ids = [
                q
                for q, d in questions.items()
                if q not in exclude and q not in out.difficulty and only in (None, d)
            ]
            random.shuffle(ids)
            rounds += [(n, random.random(), qid) for n, qid in enumerate(ids)]
            out.difficulty |= {qid: questions[qid] for qid in ids}
        out.levels.append([qid for _, _, qid in sorted(rounds)])
    return out


def _shares(own: bool, below: _Below, size: int) -> list[int]:
    """Combien de questions prendre à chaque niveau (le choisi d'abord) ; `own` : le niveau
    choisi a des questions, ou une IA pour en écrire."""
    own = own or below.count == 0  # rien nulle part : au niveau choisi d'en écrire, ou de le dire
    counts = rules.draw_depths([own, *map(bool, below.levels)], random.Random(), size)
    for depth, ids in enumerate(below.levels, 1):
        counts[0] += max(0, counts[depth] - len(ids))
        counts[depth] = min(counts[depth], len(ids))
    return counts


async def _compose(
    session: Session,
    verifier: Provider | None,
    own: list[TriviaQuestion],
    below: _Below,
    shares: list[int],
    wanted: dict[int, int],
) -> dict[int, int]:
    """Questions d'une partie, avec leur difficulté : celles du niveau choisi et celles d'en
    dessous, selon `shares`. Un niveau à court est complété par les autres. Deux questions qui
    font deviner la même chose n'y vont jamais ensemble, quitte à en rendre moins."""
    size = sum(wanted.values())

    def rows(ids: list[int]) -> list[TriviaQuestion]:
        stmt = select(TriviaQuestion).where(TriviaQuestion.id.in_(ids))
        found = {q.id: q for q in session.scalars(stmt)}
        return [found[qid] for qid in ids if qid in found]

    async def confirmed(ids: list[int], taken: list[int]) -> list[int]:
        found = rows(ids)
        await confirm(session, verifier, found)
        active = [q for q in found if q.status == "active"]
        return [q.id for q in twins.apart(active, rows(taken))]

    deeper = await confirmed(
        [qid for n, ids in zip(shares[1:], below.levels, strict=True) for qid in ids[:n]], []
    )
    left = dict(wanted)
    for qid in deeper:
        level = min((d for d in left if left[d]), key=lambda d: abs(d - below.difficulty[qid]))
        left[level] -= 1
    different = twins.apart(own, rows(deeper))
    ids = await _pick_confirmed(session, verifier, different, left, size - len(deeper))
    ids += deeper
    if missing := size - len(ids):
        spare = [qid for level in below.levels for qid in level if qid not in ids]
        ids += (await confirmed(spare[: 2 * missing], ids))[:missing]
    difficulty = {q.id: q.difficulty for q in own} | below.difficulty
    return {qid: difficulty[qid] for qid in ids}


def _rising(session: Session, levels: dict[int, int]) -> dict[int, int]:
    """Les questions de la plus facile à la plus difficile (voir rules.rising_order)."""
    rates = {qid: (s.correct, s.count) for qid, s in _stats(session, levels).items()}
    return rules.rising_order(levels, rates)


def _count_levels(questions: Iterable[TriviaQuestion]) -> Counter[int]:
    return Counter(q.difficulty for q in questions)


# --- Création d'une partie --------------------------------------------------------------


def reserved(session: Session) -> set[int]:
    """Questions choisies pour un défi que personne n'a encore commencé (CUL-25)."""
    # Le jour le plus en retard sur Terre : les défis d'avant sont passés pour tout le monde.
    oldest = (learning.now() - timedelta(hours=12)).date().isoformat()
    started = select(TriviaQuiz.day).where(TriviaQuiz.kind == "daily", TriviaQuiz.day >= oldest)
    stmt = select(TriviaDaily.question_ids).where(
        TriviaDaily.day >= oldest, TriviaDaily.day.not_in(started)
    )
    return {qid for ids in session.scalars(stmt) for qid in ids}


def _reserved_last(session: Session, found: list[TriviaQuestion]) -> list[TriviaQuestion]:
    """Mélange, puis sort celles d'un défi à venir, pour ne pas les montrer d'avance ; trop peu
    d'autres questions : elles restent, à la fin."""
    random.shuffle(found)
    kept_back = reserved(session)
    free = [q for q in found if q.id not in kept_back]
    if len(free) >= 2 * rules.QUIZ_SIZE:
        return free
    return free + [q for q in found if q.id in kept_back]


def _unseen(session: Session, user_id: int, stmt: Select[TriviaQuestion]) -> list[TriviaQuestion]:
    """Questions jamais vues ni signalées par le compte, mélangées, puis celles des thèmes et
    sujets qui lui plaisent d'abord (CUL-13)."""
    excluded = _seen(session, user_id) | _reported(session, user_id)
    found = _reserved_last(session, [q for q in session.scalars(stmt) if q.id not in excluded])
    themes, topics = _tastes(session, user_id)
    if not themes and not topics:
        return found
    by_id = {q.id: q for q in found}
    order = rules.by_interest(
        [(q.id, q.theme, rules.normalize(q.topic or "")) for q in found], themes, topics
    )
    return [by_id[qid] for qid in order]


def _new_quiz(
    session: Session,
    user_id: int,
    kind: str,
    questions: Sequence[int] | dict[int, int],
    *,
    theme: str | None = None,
    subject: str = "",
    level: int | None = None,
    difficulty: str = "",
) -> TriviaQuiz:
    """`questions` : ids dans l'ordre, avec leur difficulté dans la partie si elle est connue."""
    ids = list(questions)
    quiz = TriviaQuiz(
        user_id=user_id,
        kind=kind,
        theme=theme,
        subject=subject,
        level=level,
        difficulty=difficulty,
        day=learning.today_of(session, user_id).isoformat(),
        question_ids=ids,
        levels=list(questions.values()) if isinstance(questions, dict) else [],
    )
    session.add(quiz)
    for q in session.scalars(select(TriviaQuestion).where(TriviaQuestion.id.in_(ids))):
        q.served += 1
    session.commit()
    return quiz


def _open_daily(session: Session, user_id: int, day: str) -> TriviaQuiz | None:
    return session.scalar(
        select(TriviaQuiz).where(
            TriviaQuiz.user_id == user_id, TriviaQuiz.kind == "daily", TriviaQuiz.day == day
        )
    )


def daily_started(session: Session, day: str) -> bool:
    """Un compte a déjà ouvert ce défi : il ne change plus, pour rester le même pour tous."""
    return bool(
        session.scalar(select(exists().where(TriviaQuiz.kind == "daily", TriviaQuiz.day == day)))
    )


def locked_daily(session: Session, day: str) -> TriviaDaily | None:
    """Défi de ce jour, verrouillé jusqu'au prochain commit : un rédacteur ne le change pas
    pendant qu'un joueur l'ouvre."""
    stmt = select(TriviaDaily).where(TriviaDaily.day == day).with_for_update()
    return session.scalar(stmt.execution_options(populate_existing=True))


def active_only(session: Session, ids: Sequence[int]) -> list[int]:
    """Les questions encore en banque, dans le même ordre."""
    stmt = select(TriviaQuestion.id).where(
        TriviaQuestion.id.in_(ids), TriviaQuestion.status == "active"
    )
    active = set(session.scalars(stmt))
    return [qid for qid in ids if qid in active]


def _daily_pool(session: Session, kept: Sequence[int]) -> list[TriviaQuestion]:
    """De quoi compléter `kept`, sans les questions d'un autre défi préparé (sauf s'il n'en reste
    pas assez) : elles sortiraient un jour trop tôt."""
    found = [q for q in session.scalars(_active(session)) if q.id not in kept]
    kept_back = reserved(session)
    free = [q for q in found if q.id not in kept_back]
    return free if len(free) >= rules.QUIZ_SIZE - len(kept) else found


def _pick_daily(session: Session, kept: Sequence[int]) -> list[int]:
    """Complète `kept` à 10 questions de thèmes variés, de la plus facile à la plus difficile
    (CUL-23), les moins servies d'abord ; au plus 2 par thème quand c'est possible."""
    mine = list(session.scalars(select(TriviaQuestion).where(TriviaQuestion.id.in_(kept))))
    pool = _daily_pool(session, kept)
    random.shuffle(pool)
    pool.sort(key=lambda q: q.served)
    pool = twins.apart(pool, mine)
    per_theme: Counter[str] = Counter(q.theme for q in mine)
    spread: list[TriviaQuestion] = []
    for q in pool:
        if per_theme[q.theme] < 2:
            spread.append(q)
            per_theme[q.theme] += 1
    chosen = {q.id for q in spread}
    spread += [q for q in pool if q.id not in chosen]
    spread = spread_ranks(spread, _quiz_of)
    difficulty = {q.id: q.difficulty for q in [*spread, *mine]}
    picked = rules.pick(
        [(q.id, q.difficulty) for q in spread],
        rules.rest_of(rules.rising_mix(), _count_levels(mine)),
        rules.QUIZ_SIZE - len(kept),
    )
    ids = list(kept)
    for qid in _rising(session, {qid: difficulty[qid] for qid in picked}):
        ids = rules.insert_rising(ids, difficulty, qid)
    return ids


async def _fill_daily(
    session: Session,
    user_id: int,
    kept: Sequence[int],
    writer: Provider | None,
    reviewer: Provider | None,
) -> None:
    """Fait écrire ce qui manque au défi du jour : des questions, ou une difficulté presque
    absente de la banque (sans IA, ou si elle échoue, on se contente de ce qu'il y a)."""
    mine = session.scalars(select(TriviaQuestion).where(TriviaQuestion.id.in_(kept)))
    wanted = rules.rest_of(rules.rising_mix(), _count_levels(mine))
    have = _count_levels(_daily_pool(session, kept))
    need = rules.QUIZ_SIZE - len(kept)
    enough = have.total() >= need
    target = rules.to_write(have, wanted, need)
    if target is None or (enough and writer is None):
        return
    try:
        await _fill(session, user_id, writer, reviewer, None, "", difficulty=target or None)
    except AIError as exc:
        if not enough:
            raise
        logger.warning("Défi du jour sans questions nouvelles : %s", exc)


async def complete_daily(
    session: Session,
    user_id: int,
    kept: Sequence[int],
    writer: Provider | None,
    reviewer: Provider | None,
) -> list[int]:
    """Les 10 questions d'un défi : `kept`, dans leur ordre, et ce qu'il manque pris dans la
    banque et vérifié. N'enregistre pas le défi. Lève CultureError ou AIError."""
    if len(kept) >= rules.QUIZ_SIZE:
        return list(kept)
    await _fill_daily(session, user_id, kept, writer, reviewer)
    ids = _pick_daily(session, kept)
    for _ in range(CONFIRM_ROUNDS):
        chosen = list(session.scalars(select(TriviaQuestion).where(TriviaQuestion.id.in_(ids))))
        if not await confirm(session, reviewer or writer, chosen):
            break
        kept = active_only(session, kept)
        ids = _pick_daily(session, kept)
    if len(ids) < rules.QUIZ_SIZE:
        raise CultureError("Pas encore assez de questions pour le défi du jour.")
    return ids


async def _daily_questions(
    session: Session, user_id: int, day: str, writer: Provider | None, reviewer: Provider | None
) -> list[int]:
    """Questions du défi à ouvrir : celles déjà fixées, ou préparées (CUL-25) et complétées.
    Le défi reste verrouillé jusqu'au commit de la partie, qui le fixe pour tous."""
    for _ in range(CONFIRM_ROUNDS):
        daily = locked_daily(session, day)
        prepared = list(daily.question_ids) if daily is not None else []
        kept = active_only(session, prepared)
        if daily is not None and (len(kept) == rules.QUIZ_SIZE or daily_started(session, day)):
            return prepared
        session.commit()  # l'IA peut être longue : le verrou n'attend pas avec elle
        ids = await complete_daily(session, user_id, kept, writer, reviewer)
        daily = locked_daily(session, day)
        if daily is None and not prepared:
            try:
                with session.begin_nested():
                    session.add(TriviaDaily(day=day, question_ids=ids, seen_by=[]))
            except IntegrityError:
                continue  # fixé ou préparé en même temps par un autre compte
            return ids
        if (
            daily is not None
            and list(daily.question_ids) == prepared
            and not daily_started(session, day)
        ):
            daily.question_ids = ids
            return ids
        session.commit()
    raise CultureError("Le défi du jour vient de changer : réessaie.")


async def create_quiz(
    session: Session,
    user: User,
    kind: str,
    theme: str | None,
    subject: str,
    writer: Provider | None,
    reviewer: Provider | None,
    difficulty: str | None = None,
) -> TriviaQuiz:
    """Nouvelle partie (ou défi du jour déjà commencé). Lève CultureError, Refused, AIError.
    Les questions jamais vérifiées le sont avant d'être servies (IA de revue, sinon `writer`)."""
    uid = user.id
    verifier = reviewer or writer
    if kind == "review":
        today = learning.today_of(session, uid).isoformat()
        due_stmt = (
            select(TriviaQuestion)
            .join(TriviaReview, TriviaQuestion.id == TriviaReview.question_id)
            .outerjoin(
                TriviaRating,
                (TriviaRating.question_id == TriviaQuestion.id) & (TriviaRating.user_id == uid),
            )
            .where(
                TriviaReview.user_id == uid,
                TriviaReview.status == "open",
                TriviaReview.due <= today,
                TriviaQuestion.status == "active",
            )
            # Les questions notées « intéressantes » d'abord (CUL-13).
            .order_by(
                case((TriviaRating.rating == "interessant", 0), else_=1),
                TriviaReview.due,
                TriviaReview.id,
            )
        )

        def first_due() -> list[TriviaQuestion]:
            # Même chose à deviner qu'une autre : elle attend la prochaine révision.
            return twins.apart(session.scalars(due_stmt))[: rules.QUIZ_SIZE]

        for _ in range(CONFIRM_ROUNDS):
            if not await confirm(session, verifier, first_due()):
                break
        due = [q.id for q in first_due()]
        if not due:
            raise CultureError("Rien à revoir aujourd'hui.")
        return _new_quiz(session, uid, "review", due)

    if kind == "daily":
        day = learning.today_of(session, uid).isoformat()
        mine = _open_daily(session, uid, day)
        if mine is not None:
            return mine
        ids = await _daily_questions(session, uid, day, writer, reviewer)
        return _new_quiz(session, uid, "daily", ids)

    if kind == "theme":
        if theme not in THEME_BY_CODE:
            raise CultureError("Thème inconnu.", 422)
        chosen = difficulty or rules.BY_LEVEL
        level = level_of(session, uid, theme) if chosen == rules.BY_LEVEL else None
        wanted = rules.level_mix(level) if level else rules.quiz_mix(chosen)
        picked = await _quiz_questions(session, uid, writer, reviewer, theme, "", wanted)
        if len(picked) < rules.QUIZ_SIZE:
            raise CultureError("Pas assez de questions dans ce thème pour l'instant : réessaie.")
        return _new_quiz(session, uid, "theme", picked, theme=theme, level=level, difficulty=chosen)

    # Le niveau du compte n'existe que par thème.
    chosen = difficulty if difficulty in rules.FIXED else rules.RISING
    wanted = rules.quiz_mix(chosen)

    if kind == "mix":
        picked = await _quiz_questions(session, uid, writer, reviewer, None, "", wanted)
        if len(picked) < rules.QUIZ_SIZE:
            raise CultureError("Pas assez de questions pour l'instant : réessaie.")
        return _new_quiz(session, uid, "mix", picked, difficulty=chosen)

    if kind == "subject":
        if len(rules.normalize(subject)) < 2:
            raise CultureError("Indique un sujet.", 422)
        name = subjects.known_name(session, subject)
        found = _unseen(session, uid, _active(session, subject_key=subjects.key_of(name)))
        if rules.to_write(_count_levels(found), wanted, MIN_UNSEEN, balance=False) is not None:
            name = await name_subject(session, uid, writer, subject)
        picked = await _quiz_questions(session, uid, writer, reviewer, None, name, wanted)
        if len(picked) < rules.QUIZ_SIZE:
            raise CultureError("Pas assez de questions sur ce sujet pour l'instant : réessaie.")
        return _new_quiz(session, uid, "subject", picked, subject=name, difficulty=chosen)

    raise CultureError("Sorte de partie inconnue.", 422)


async def name_subject(
    session: Session, user_id: int, writer: Provider | None, subject: str
) -> str:
    """Nom du sujet qui sert pour ce qui a été tapé. La première fois, l'IA corrige le nom, le
    reconnaît s'il existe autrement dit, le range et lui rattache les questions qui conviennent
    (CUL-18) ; ensuite, il est connu. Refused et AIError remontent."""
    if writer is None or subjects.is_sorted(session, subject):
        return subjects.known_name(session, subject)
    return (await subjects.adopt(session, user_id, subject, writer)).name


async def _quiz_questions(
    session: Session,
    user_id: int,
    writer: Provider | None,
    reviewer: Provider | None,
    theme: str | None,
    subject: str,
    wanted: dict[int, int],
) -> dict[int, int]:
    """Questions jamais vues d'une partie de thème, de mélange ou de sujet, avec leur
    difficulté ; l'IA écrit ce qui manque. Une seule difficulté demandée et plus d'IA : refusé
    plutôt que complété avec d'autres difficultés."""
    size, only = sum(wanted.values()), rules.only_level(wanted)
    key = subjects.key_of(subject)
    excluded = _seen(session, user_id) | _reported(session, user_id)
    bank = subjects.Bank(session)
    below = _below(bank.levels(key) if key else bank.theme_levels(theme), excluded, only)
    own = _unseen(session, user_id, _active(session, theme, key))
    fitting = any(only in (None, q.difficulty) for q in own)
    shares = _shares(fitting or writer is not None, below, size)
    for n in range(rules.max_batches(size, BATCH_SIZE)):
        have = _count_levels(twins.apart(own))
        target = rules.to_write(have, wanted, shares[0], balance=n == 0)
        enough = (have.total() if only is None else have[only]) + below.count >= size
        # Sans IA, on se contente de ce qu'il y a si cela suffit.
        if target is None or (enough and writer is None):
            break
        try:
            added = await _fill(
                session, user_id, writer, reviewer, theme, subject, difficulty=target or None
            )
        except AIError as exc:
            if not enough:
                raise
            logger.warning("Partie jouée sans questions nouvelles : %s", exc)
            break
        own = _unseen(session, user_id, _active(session, theme, key))
        if not added:
            break
    picked = await _compose(session, reviewer or writer, own, below, shares, wanted)
    if len(picked) < size and writer is not None:
        # Trop de questions disaient la même chose, ou ont été écartées : un lot de plus.
        await _fill(session, user_id, writer, reviewer, theme, subject, difficulty=only)
        own = _unseen(session, user_id, _active(session, theme, key))
        picked = await _compose(session, reviewer or writer, own, below, shares, wanted)
    return _rising(session, picked)


def _group_target(
    session: Session, kind: str, theme: str | None, subject: str
) -> tuple[str | None, str, str]:
    """Thème, sujet et clé du sujet d'une partie de salon."""
    name = subjects.known_name(session, subject) if kind == "subject" else ""
    return (theme if kind == "theme" else None), name, subjects.key_of(name)


def missing_level(
    session: Session,
    user_ids: Sequence[int],
    kind: str,
    theme: str | None,
    subject: str,
    wanted: dict[int, int],
    *,
    balance: bool = True,
) -> int | None:
    """Difficulté qui manque parmi les questions qu'aucun de ces joueurs n'a vues ; 0 : de
    toutes ; None : il y en a assez (voir rules.to_write)."""
    theme, _, key = _group_target(session, kind, theme, subject)
    known = {q for uid in user_ids for q in (*_seen(session, uid), *_reported(session, uid))}
    fresh = [q for q in session.scalars(_active(session, theme, key)) if q.id not in known]
    have = _count_levels(twins.apart(fresh))
    return rules.to_write(have, wanted, sum(wanted.values()), balance=balance)


async def write_questions(
    session: Session,
    user_id: int,
    user_ids: Sequence[int],
    writer: Provider,
    reviewer: Provider | None,
    kind: str,
    theme: str | None,
    subject: str,
    wanted: dict[int, int],
) -> None:
    """Fait écrire un lot pour un salon par l'IA de `user_id`. Refused et AIError remontent."""
    if kind == "subject":
        await name_subject(session, user_id, writer, subject)
    level = missing_level(session, user_ids, kind, theme, subject, wanted)
    if level is None:
        return  # le sujet existait sous un autre nom, avec assez de questions
    theme, name, _ = _group_target(session, kind, theme, subject)
    await _fill(session, user_id, writer, reviewer, theme, name, difficulty=level or None)


async def group_questions(
    session: Session,
    host_id: int,
    user_ids: Sequence[int],
    kind: str,
    theme: str | None,
    subject: str,
    writer: Provider | None,
    reviewer: Provider | None,
    wanted: dict[int, int],
) -> dict[int, int]:
    """Questions d'une partie de salon, avec leur difficulté : jamais vues par aucun des
    joueurs. L'IA de l'hôte écrit ce qui manque ; sans IA (ou si elle échoue), celles que le
    moins de joueurs ont déjà vues complètent, d'abord dans la difficulté demandée. Lève
    CultureError ou Refused, ou AIError si la banque ne suffit pas."""
    size, only = sum(wanted.values()), rules.only_level(wanted)
    theme, name, key = _group_target(session, kind, theme, subject)
    seen = Counter(qid for uid in user_ids for qid in _seen(session, uid))
    reported = {qid for uid in user_ids for qid in _reported(session, uid)}

    def fits(q: TriviaQuestion) -> bool:
        return only in (None, q.difficulty)

    def pool() -> list[TriviaQuestion]:
        found = _reserved_last(
            session,
            [q for q in session.scalars(_active(session, theme, key)) if q.id not in reported],
        )
        return twins.apart(sorted(found, key=lambda q: (not fits(q), seen[q.id])))

    def fresh() -> list[TriviaQuestion]:
        return [q for q in found if fits(q) and not seen[q.id]]

    found = pool()
    if kind == "subject" and len(fresh()) < size:
        try:
            name = await name_subject(session, host_id, writer, subject)
        except AIError:
            if sum(map(fits, found)) < size:
                raise
        key = subjects.key_of(name)
        found = pool()
    bank = subjects.Bank(session)
    below = _below(
        bank.levels(key) if key else bank.theme_levels(theme), reported | {q for q in seen}, only
    )
    shares = _shares(any(map(fits, found)) or writer is not None, below, size)
    for n in range(rules.max_batches(size, BATCH_SIZE)):
        target = rules.to_write(_count_levels(fresh()), wanted, shares[0], balance=n == 0)
        if target is None:
            break
        try:
            added = await _fill(
                session, host_id, writer, reviewer, theme, name, difficulty=target or None
            )
        except (AIError, CultureError):
            if sum(map(fits, found)) + below.count < size:
                raise
            break
        found = pool()
        if not added:
            break
    # Assez de nouvelles : rien que des nouvelles. Sinon les moins vues, juste ce qu'il faut.
    new = fresh()
    usable = new if len(new) >= shares[0] else found[: shares[0]]
    verifier = reviewer or writer
    picked = await _compose(session, verifier, usable, below, shares, wanted)
    if len(picked) < size:
        # Des questions écartées à la vérification : la suite de la liste les remplace.
        there = list(session.scalars(select(TriviaQuestion).where(TriviaQuestion.id.in_(picked))))
        rest = {q.id: q for q in pool() if q.id not in picked}
        others = twins.apart(rest.values(), there)
        more = await _pick_confirmed(session, verifier, others, wanted, size - len(picked))
        picked |= {qid: rest[qid].difficulty for qid in more}
    if len(picked) < size:
        raise CultureError("Pas assez de questions pour l'instant : réessaie.")
    return _rising(session, picked)


# --- Réponses ---------------------------------------------------------------------------


def _review_after(
    session: Session, user_id: int, question_id: int, correct: bool, revising: bool, today: date
) -> None:
    """Met à jour « À revoir » : une erreur y entre (ou y revient) ; en révision, deux bonnes
    réponses d'affilée la rendent acquise."""
    found = session.scalar(
        select(TriviaReview).where(
            TriviaReview.user_id == user_id, TriviaReview.question_id == question_id
        )
    )
    if found is None:
        if not correct:
            r = learning_rules.review_mistake(0, False, today)
            session.add(
                TriviaReview(
                    user_id=user_id, question_id=question_id, streak=0, due=r.due.isoformat()
                )
            )
        return
    if revising or not correct:
        r = learning_rules.review_mistake(found.streak, correct, today)
        found.status, found.streak, found.due = r.status, r.streak, r.due.isoformat()


def record_answer(session: Session, user_id: int, quiz: TriviaQuiz, qid: int, choice: int) -> bool:
    """Corrige et enregistre une réponse (sans commit) ; renvoie si elle est juste. La partie
    doit être verrouillée par l'appelant (elle-même, ou le salon qui la contient)."""
    if qid not in quiz.question_ids:
        raise CultureError("Cette question n'est pas dans la partie.", 404)
    question = session.get(TriviaQuestion, qid)
    if question is None:
        raise CultureError("Question introuvable.", 404)
    if choice >= len(question.choices):
        raise CultureError("Choix inconnu.", 422)
    answered = select(TriviaAnswer.id).where(
        TriviaAnswer.user_id == user_id, TriviaAnswer.question_id == qid
    )
    if session.scalar(answered.where(TriviaAnswer.quiz_id == quiz.id)) is not None:
        raise CultureError("Tu as déjà répondu à cette question.")
    correct = choice == question.correct_index
    row = TriviaAnswer(
        user_id=user_id,
        quiz_id=quiz.id,
        question_id=qid,
        choice=choice,
        correct=correct,
        first=session.scalar(answered.limit(1)) is None,
    )
    try:
        with session.begin_nested():
            session.add(row)
    except IntegrityError as exc:
        raise CultureError("Tu as déjà répondu à cette question.") from exc
    today = learning.today_of(session, user_id)
    _review_after(session, user_id, qid, correct, quiz.kind == "review", today)
    if correct:
        quiz.correct += 1
    return correct


def answer(
    session: Session, user_id: int, quiz: TriviaQuiz, question_id: int, choice: int
) -> tuple[QuestionOut, bool, QuizResult | None]:
    """Corrige une réponse ; à la dernière, termine la partie (niveau, XP).

    La partie est verrouillée (SELECT … FOR UPDATE) le temps de la réponse : deux réponses
    envoyées en même temps passent l'une après l'autre, donc la dernière voit l'autre, termine
    bien la partie et le score n'en perd aucune."""
    session.refresh(quiz, with_for_update=True)
    if quiz.finished_at is not None:
        # Une partie de salon finit avec des questions sans réponse, corrigées à la relecture.
        raise CultureError("Cette partie est terminée.")
    record_answer(session, user_id, quiz, question_id, choice)
    answers = _answers(session, quiz)
    question = session.get_one(TriviaQuestion, question_id)
    finished = all(qid in answers for qid in quiz.question_ids)
    result: QuizResult | None = None
    level_after: int | None = None
    if finished:
        quiz.finished_at = datetime.now(UTC)
        # Le niveau du thème ne suit que les parties jouées « à mon niveau » (CUL-24).
        if quiz.theme and quiz.level:
            progress = session.get(TriviaProgress, (user_id, quiz.theme))
            if progress is None:
                progress = TriviaProgress(user_id=user_id, theme=quiz.theme, level=rules.MIN_LEVEL)
                session.add(progress)
            progress.level = rules.next_level(quiz.level, quiz.correct, len(quiz.question_ids))
            level_after = progress.level
    session.commit()
    if finished:
        gains = rules.quiz_xp(quiz.correct, len(quiz.question_ids), quiz.kind == "daily")
        result = _result(session, quiz, level_after)
        result.reward = learning.grant(session, user_id, gains)
    stats = _stats(session, [question_id]).get(question_id)
    out = question_out(
        question,
        display_order(session, quiz.question_ids)[question_id],
        answers[question_id],
        stats,
        question_id in _reported(session, user_id),
        _ratings(session, user_id, [question_id]).get(question_id),
        level=levels_of(quiz).get(question_id),
    )
    return out, finished, result


def rate(session: Session, user_id: int, question_id: int, rating: str | None) -> bool:
    """Note (ou dé-note avec None) une question servie au compte ; False si elle ne lui a
    jamais été servie. « Pas intéressante » la sort de « À revoir » ; une autre note l'y
    remet si elle en avait été sortie."""
    if session.get(TriviaQuestion, question_id) is None or not _was_served(
        session, user_id, question_id
    ):
        return False
    found = session.scalar(
        select(TriviaRating).where(
            TriviaRating.user_id == user_id, TriviaRating.question_id == question_id
        )
    )
    if rating is None:
        if found is not None:
            session.delete(found)
    elif found is None:
        session.add(TriviaRating(user_id=user_id, question_id=question_id, rating=rating))
    else:
        found.rating = rating
        found.updated_at = datetime.now(UTC)
    review = session.scalar(
        select(TriviaReview).where(
            TriviaReview.user_id == user_id, TriviaReview.question_id == question_id
        )
    )
    if review is not None:
        if rating == "pas_interessant" and review.status == "open":
            review.status = "skipped"
        elif rating != "pas_interessant" and review.status == "skipped":
            review.status = "open"
            review.due = learning.today_of(session, user_id).isoformat()
    try:
        session.commit()
    except IntegrityError:
        session.rollback()  # même note envoyée deux fois en même temps : la première compte
    return True


def _interesting(session: Session, user_id: int) -> Select[TriviaQuestion, datetime]:
    """Questions que le compte a notées « intéressant », les dernières notées d'abord. Une
    question notée avant d'y répondre n'y est pas encore : la liste montre les réponses. Celles
    mises de côté depuis (double, retirée) y restent."""
    # Partie de salon finie : les réponses ont été montrées même sans avoir répondu.
    revealed: set[int] = set()
    rooms = select(TriviaQuiz.question_ids).where(
        TriviaQuiz.user_id == user_id,
        TriviaQuiz.kind == "room",
        TriviaQuiz.finished_at.is_not(None),
    )
    for ids in session.scalars(rooms):
        revealed.update(ids)
    answered = exists().where(
        TriviaAnswer.user_id == user_id, TriviaAnswer.question_id == TriviaQuestion.id
    )
    return (
        select(TriviaQuestion, TriviaRating.updated_at)
        .join(TriviaRating, TriviaRating.question_id == TriviaQuestion.id)
        .where(
            TriviaRating.user_id == user_id,
            TriviaRating.rating == "interessant",
            or_(answered, TriviaQuestion.id.in_(revealed)),
        )
        .order_by(TriviaRating.updated_at.desc(), TriviaRating.id.desc())
    )


def interesting(
    session: Session, user_id: int, query: str, theme: str, limit: int
) -> InterestingListOut:
    """Questions notées « intéressant » (CUL-28), à relire : `query` cherche dans la question,
    les choix, l'explication et les cours proposés, sans accents ni majuscules."""
    words = rules.normalize(query).split()
    themes: Counter[str] = Counter()
    found: list[tuple[TriviaQuestion, datetime]] = []
    for q, rated_at in session.execute(_interesting(session, user_id)):
        themes[q.theme] += 1
        if theme and q.theme != theme:
            continue
        topics = [q.topic, *(q.more_topics or [])]
        text = rules.normalize(" ".join([q.question, q.explanation, *q.choices, *topics]))
        if all(w in text for w in words):
            found.append((q, rated_at))
    return InterestingListOut(
        total=len(found),
        themes=dict(themes),
        questions=[
            InterestingOut(
                id=q.id,
                theme=q.theme,
                difficulty=q.difficulty,
                kind="qcm" if q.kind == "qcm" else "vrai_faux",
                question=q.question,
                choices=list(q.choices),
                correct_index=q.correct_index,
                explanation=clean_explanation(q.explanation),
                highlight=q.highlight or None,
                topics=[t for t in [q.topic, *(q.more_topics or [])] if t],
                human=q.human,
                withdrawn=q.status == "hidden",
                rated_at=rated_at,
            )
            for q, rated_at in found[:limit]
        ],
    )


def report(session: Session, user: User, question_id: int, reason: str) -> bool | None:
    """Signale une question servie au compte ; renvoie si elle est retirée pour tous
    (None : question jamais servie à ce compte)."""
    question = session.get(TriviaQuestion, question_id)
    if question is None or question_id not in _seen(session, user.id):
        return None
    if question_id not in _reported(session, user.id):
        try:
            with session.begin_nested():
                session.add(
                    TriviaReport(user_id=user.id, question_id=question_id, reason=reason.strip())
                )
        except IntegrityError:
            pass
    count = session.scalar(
        select(func.count(func.distinct(TriviaReport.user_id))).where(
            TriviaReport.question_id == question_id
        )
    )
    if user.is_admin or (count or 0) >= rules.REPORTS_TO_HIDE:
        question.status = "hidden"
    session.commit()
    return question.status == "hidden"


# --- Vue d'ensemble ---------------------------------------------------------------------


def _summary(session: Session, quiz: TriviaQuiz) -> QuizSummary:
    answered = session.scalar(
        select(func.count()).select_from(TriviaAnswer).where(TriviaAnswer.quiz_id == quiz.id)
    )
    return QuizSummary(
        id=quiz.id,
        kind=quiz.kind,
        title=_title(quiz),
        day=quiz.day,
        correct=quiz.correct,
        answered=int(answered or 0),
        total=len(quiz.question_ids),
        finished=quiz.finished_at is not None,
    )


def _shown_subjects(
    session: Session, user_id: int, seen: set[int], hidden: set[int]
) -> dict[str, SubjectOut]:
    """Sujets précis que le compte peut voir et jouer, par clé. Le rangement des sujets les uns
    sous les autres ne se voit pas ici : c'est une simple liste."""
    bank = subjects.Bank(session)
    shown: dict[str, SubjectOut] = {}
    for key in visible(session, bank, user_id):
        ids = bank.questions(key).keys() - hidden
        if ids:
            shown[key] = SubjectOut(
                subject=bank.name(key) or key,
                theme=bank.theme(key),
                questions=len(ids),
                unseen=len(ids - seen),
            )
    return shown


def search_subjects(session: Session, user_id: int, query: str) -> SubjectsOut:
    """Sujets existants dont le nom, ou un autre nom connu, contient tous les mots cherchés."""
    words = rules.normalize(query).split()
    tree = subjects.Tree(session)
    names: dict[str, str] = {}
    for row in tree.rows.values():
        names[tree.canonical(row.key)] = f"{names.get(tree.canonical(row.key), '')} {row.key}"
    shown = _shown_subjects(session, user_id, _seen(session, user_id), _reported(session, user_id))
    found = [
        s
        for key, s in shown.items()
        if all(w in f"{key} {names.get(key, '')} {rules.normalize(s.subject)}" for w in words)
    ]
    found.sort(key=lambda s: rules.normalize(s.subject))
    return SubjectsOut(total=len(found), subjects=found[:MAX_FOUND])


def overview(session: Session, user_id: int, has_ai: bool) -> CultureOverview:
    seen = _seen(session, user_id)
    hidden_for_me = _reported(session, user_id)
    active = list(
        session.execute(
            select(
                TriviaQuestion.id,
                TriviaQuestion.theme,
            ).where(TriviaQuestion.status == "active", TriviaQuestion.subject_key == "")
        )
    )
    available: Counter[str] = Counter()
    unseen: Counter[str] = Counter()
    for qid, theme in active:
        if qid in hidden_for_me:
            continue
        available[theme] += 1
        if qid not in seen:
            unseen[theme] += 1
    per_theme = {
        theme: (int(total), int(good or 0))
        for theme, total, good in session.execute(
            select(
                TriviaQuestion.theme,
                func.count(),
                func.sum(case((TriviaAnswer.correct.is_(True), 1), else_=0)),
            )
            .join(TriviaQuestion, TriviaQuestion.id == TriviaAnswer.question_id)
            .where(TriviaAnswer.user_id == user_id)
            .group_by(TriviaQuestion.theme)
        )
    }
    themes_interest, _ = _tastes(session, user_id)
    levels = {
        p.theme: p.level
        for p in session.scalars(select(TriviaProgress).where(TriviaProgress.user_id == user_id))
    }
    themes = []
    for t in THEMES:
        lv = levels.get(t.code, rules.MIN_LEVEL)
        done, good = per_theme.get(t.code, (0, 0))
        themes.append(
            ThemeOut(
                code=t.code,
                label=t.label,
                icon=t.icon,
                level=lv,
                level_label=rules.LEVEL_LABELS[lv],
                answered=done,
                correct=good,
                available=available[t.code],
                unseen=unseen[t.code],
                interest=(
                    round(100 * themes_interest[t.code]) if t.code in themes_interest else None
                ),
            )
        )
    by_key = _shown_subjects(session, user_id, seen, hidden_for_me)
    ready = sorted(
        (s for s in by_key.values() if s.questions >= rules.QUIZ_SIZE),
        key=lambda s: (-s.unseen, -s.questions, s.subject),
    )[:MAX_SUBJECTS]

    local_day = learning.today_of(session, user_id)
    today = local_day.isoformat()
    mine = _open_daily(session, user_id, today)
    players = session.scalar(
        select(func.count())
        .select_from(TriviaQuiz)
        .where(
            TriviaQuiz.kind == "daily",
            TriviaQuiz.day == today,
            TriviaQuiz.finished_at.is_not(None),
        )
    )
    reviews = list(
        session.scalars(
            select(TriviaReview.due)
            .join(TriviaQuestion, TriviaQuestion.id == TriviaReview.question_id)
            .where(
                TriviaReview.user_id == user_id,
                TriviaReview.status == "open",
                TriviaQuestion.status == "active",
            )
        )
    )
    recent = list(
        session.scalars(
            select(TriviaQuiz)
            .where(
                TriviaQuiz.user_id == user_id,
                or_(TriviaQuiz.kind != "room", TriviaQuiz.finished_at.is_not(None)),
            )
            .order_by(TriviaQuiz.id.desc())
            .limit(6)
        )
    )
    total = sum(v[0] for v in per_theme.values())
    good = sum(v[1] for v in per_theme.values())
    return CultureOverview(
        themes=themes,
        daily=DailyOut(
            day=today,
            quiz_id=mine.id if mine else None,
            finished=bool(mine and mine.finished_at),
            correct=mine.correct if mine and mine.finished_at else None,
            players=int(players or 0),
        ),
        reviews_due=sum(1 for d in reviews if d <= today),
        reviews_open=len(reviews),
        subjects=ready,
        popular=popular(session, local_day, by_key, has_ai),
        recent=[_summary(session, q) for q in recent],
        answered=total,
        correct=good,
        has_ai=has_ai,
        interesting=session.scalar(
            select(func.count()).select_from(_interesting(session, user_id).subquery())
        )
        or 0,
    )
