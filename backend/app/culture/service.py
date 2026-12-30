"""Culture générale : banque de questions, parties, réponses, défi du jour, révisions.

Les questions sont communes à tous les comptes (banque) ; les parties, réponses, niveaux,
révisions et signalements sont propres à chaque compte (filtrés par `user_id`).
"""

import logging
import random
from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime

from sqlalchemy import ColumnElement, Select, case, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.roles import label_of
from app.culture import rules
from app.culture.generate import (
    ToCheck,
    VerifiedQuestion,
    check,
    clean_explanation,
    contradicts,
    write_batch,
)
from app.culture.popular import popular, ready_keys
from app.culture.schemas import (
    AnswerStats,
    CultureOverview,
    DailyOut,
    QuestionOut,
    QuizOut,
    QuizResult,
    QuizSummary,
    RankingOut,
    SubjectOut,
    ThemeOut,
)
from app.culture.themes import THEME_BY_CODE, THEMES
from app.learning import rules as learning_rules
from app.learning import service as learning
from app.mcq import cue_problems, display_orders, spread_ranks
from app.models import (
    TriviaAnswer,
    TriviaDaily,
    TriviaProgress,
    TriviaQuestion,
    TriviaQuestionSubject,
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
# Questions récentes passées à l'IA pour qu'elle ne les répète pas.
AVOID = 60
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
    return stmt.where(_on_subject(subject_key))


def _on_subject(subject_key: str) -> ColumnElement[bool]:
    """Questions écrites pour ce sujet, ou reprises d'ailleurs pour lui (CUL-15)."""
    linked = select(TriviaQuestionSubject.question_id).where(
        TriviaQuestionSubject.subject_key == subject_key
    )
    return or_(TriviaQuestion.subject_key == subject_key, TriviaQuestion.id.in_(linked))


def _subject_name(session: Session, subject_key: str) -> str | None:
    """Orthographe du sujet déjà en banque, s'il l'est."""
    return session.scalar(
        select(TriviaQuestion.subject).where(TriviaQuestion.subject_key == subject_key).limit(1)
    ) or session.scalar(
        select(TriviaQuestionSubject.subject)
        .where(TriviaQuestionSubject.subject_key == subject_key)
        .limit(1)
    )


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
) -> QuestionOut:
    """`revealed` : montre la bonne réponse même sans réponse du compte (salon, temps écoulé)."""
    out = QuestionOut(
        id=q.id,
        theme=q.theme,
        difficulty=q.difficulty,
        kind="qcm" if q.kind == "qcm" else "vrai_faux",
        question=q.question,
        choices=list(q.choices),
        order=order,
        reported=reported,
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


def _daily_ranking(session: Session, quiz: TriviaQuiz) -> RankingOut:
    others = list(
        session.scalars(
            select(TriviaQuiz.correct).where(
                TriviaQuiz.kind == "daily",
                TriviaQuiz.day == quiz.day,
                TriviaQuiz.finished_at.is_not(None),
                TriviaQuiz.id != quiz.id,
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
    answers = _answers(session, quiz)
    # Partie de salon finie : les questions restées sans réponse montrent aussi la leur.
    revealed = quiz.kind == "room" and quiz.finished_at is not None
    stats = _stats(session, quiz.question_ids if revealed else answers)
    reported = _reported(session, user_id)
    ratings = _ratings(session, user_id, quiz.question_ids)
    result = None
    if quiz.finished_at is not None:
        themed = quiz.kind == "theme" and quiz.theme
        after = level_of(session, user_id, quiz.theme) if themed and quiz.theme else None
        result = _result(session, quiz, after)
    return QuizOut(
        id=quiz.id,
        kind=quiz.kind,
        title=_title(quiz),
        theme=quiz.theme,
        subject=quiz.subject,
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
) -> int:
    """Ajoute un lot à la banque, sans les doublons ; renvoie le nombre ajouté."""
    added = 0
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
            fingerprint=print_,
            # write_batch ne renvoie que des questions confirmées par la vérification.
            checked=True,
            created_by=user_id,
            ai=ai[:120],
        )
        try:
            with session.begin_nested():
                session.add(row)
        except IntegrityError:
            continue  # même question ajoutée en même temps par une autre requête
        added += 1
    session.commit()
    return added


def link_questions(
    session: Session, user_id: int, question_ids: Iterable[int], subject: str
) -> int:
    """Fait servir aussi ces questions pour `subject` ; renvoie le nombre rattaché."""
    name = subject.strip()[:120]
    key = rules.normalize(subject)[:120]
    linked = 0
    for qid in question_ids:
        try:
            with session.begin_nested():
                session.add(
                    TriviaQuestionSubject(
                        question_id=qid, subject_key=key, subject=name, created_by=user_id
                    )
                )
        except IntegrityError:
            continue  # rattachée en même temps par un autre compte
        linked += 1
    session.commit()
    return linked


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


def _recent_questions(session: Session, theme: str | None, subject_key: str) -> list[str]:
    stmt = select(TriviaQuestion.question).order_by(TriviaQuestion.id.desc()).limit(AVOID)
    if subject_key:
        stmt = stmt.where(_on_subject(subject_key))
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
) -> int:
    """Fait écrire un lot de questions par l'IA du compte. Lève CultureError sans IA ;
    Refused et AIError remontent."""
    if writer is None:
        raise CultureError(
            "Il n'y a plus assez de questions nouvelles : ajoute une IA dans Réglages pour "
            "en faire écrire d'autres.",
            503,
        )
    key = rules.normalize(subject)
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
    )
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
) -> list[int]:
    """Choisit les questions d'une partie, vérifie celles qui ne l'ont jamais été et remplace
    celles qui sont écartées."""
    pool = spread_ranks(found, _quiz_of)
    ids: list[int] = []
    for _ in range(CONFIRM_ROUNDS):
        ids = rules.pick([(q.id, q.difficulty) for q in pool], wanted)
        picked = set(ids)
        chosen = [q for q in pool if q.id in picked]
        if not await confirm(session, verifier, chosen):
            return ids
        pool = [q for q in pool if q.status == "active"]
    return rules.pick([(q.id, q.difficulty) for q in pool], wanted)


# --- Création d'une partie --------------------------------------------------------------


def _unseen(session: Session, user_id: int, stmt: Select[TriviaQuestion]) -> list[TriviaQuestion]:
    """Questions jamais vues ni signalées par le compte, mélangées, puis celles des thèmes et
    sujets qui lui plaisent d'abord (CUL-13)."""
    excluded = _seen(session, user_id) | _reported(session, user_id)
    found = [q for q in session.scalars(stmt) if q.id not in excluded]
    random.shuffle(found)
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
    ids: list[int],
    *,
    theme: str | None = None,
    subject: str = "",
    level: int | None = None,
) -> TriviaQuiz:
    quiz = TriviaQuiz(
        user_id=user_id,
        kind=kind,
        theme=theme,
        subject=subject,
        level=level,
        day=learning.today_of(session, user_id).isoformat(),
        question_ids=ids,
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


async def _pick_daily_confirmed(session: Session, verifier: Provider | None) -> list[int]:
    ids: list[int] = []
    for _ in range(CONFIRM_ROUNDS):
        ids = _pick_daily(session)
        chosen = list(session.scalars(select(TriviaQuestion).where(TriviaQuestion.id.in_(ids))))
        if not await confirm(session, verifier, chosen):
            return ids
    return _pick_daily(session)


def _pick_daily(session: Session) -> list[int]:
    """10 questions de thèmes variés, surtout moyennes, les moins servies d'abord ;
    au plus 2 par thème quand c'est possible."""
    pool = list(session.scalars(_active(session)))
    random.shuffle(pool)
    pool.sort(key=lambda q: q.served)
    per_theme: Counter[str] = Counter()
    spread: list[TriviaQuestion] = []
    for q in pool:
        if per_theme[q.theme] < 2:
            spread.append(q)
            per_theme[q.theme] += 1
    chosen = {q.id for q in spread}
    spread += [q for q in pool if q.id not in chosen]
    spread = spread_ranks(spread, _quiz_of)
    return rules.pick([(q.id, q.difficulty) for q in spread], {1: 3, 2: 5, 3: 2})


async def create_quiz(
    session: Session,
    user: User,
    kind: str,
    theme: str | None,
    subject: str,
    writer: Provider | None,
    reviewer: Provider | None,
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
            .limit(rules.QUIZ_SIZE)
        )
        for _ in range(CONFIRM_ROUNDS):
            if not await confirm(session, verifier, list(session.scalars(due_stmt))):
                break
        due = [q.id for q in session.scalars(due_stmt)]
        if not due:
            raise CultureError("Rien à revoir aujourd'hui.")
        return _new_quiz(session, uid, "review", due)

    if kind == "daily":
        day = learning.today_of(session, uid).isoformat()
        mine = _open_daily(session, uid, day)
        if mine is not None:
            return mine
        daily = session.get(TriviaDaily, day)
        if daily is None:
            bank = session.scalar(select(func.count()).select_from(_active(session).subquery()))
            if (bank or 0) < rules.QUIZ_SIZE:
                await _fill(session, uid, writer, reviewer, None, "")
            ids = await _pick_daily_confirmed(session, verifier)
            if len(ids) < rules.QUIZ_SIZE:
                raise CultureError("Pas encore assez de questions pour le défi du jour.")
            daily = TriviaDaily(day=day, question_ids=ids)
            try:
                with session.begin_nested():
                    session.add(daily)
            except IntegrityError:
                # Choisi en même temps par un autre compte : on prend le sien.
                daily = session.get(TriviaDaily, day)
                assert daily is not None
        return _new_quiz(session, uid, "daily", list(daily.question_ids))

    if kind == "theme":
        if theme not in THEME_BY_CODE:
            raise CultureError("Thème inconnu.", 422)
        level = level_of(session, uid, theme)
        wanted = rules.level_mix(level)
        found = _unseen(session, uid, _active(session, theme))
        at_level = sum(1 for q in found if q.difficulty == level)
        if len(found) < MIN_UNSEEN or at_level < wanted[level] // 2:
            await _fill(session, uid, writer, reviewer, theme, "")
            found = _unseen(session, uid, _active(session, theme))
        ids = await _pick_confirmed(session, verifier, found, wanted)
        if len(ids) < rules.QUIZ_SIZE:
            raise CultureError("Pas assez de questions dans ce thème pour l'instant : réessaie.")
        return _new_quiz(session, uid, "theme", ids, theme=theme, level=level)

    if kind == "mix":
        found = _unseen(session, uid, _active(session))
        if len(found) < MIN_UNSEEN:
            await _fill(session, uid, writer, reviewer, None, "")
            found = _unseen(session, uid, _active(session))
        ids = await _pick_confirmed(session, verifier, found, {1: 3, 2: 4, 3: 3})
        if len(ids) < rules.QUIZ_SIZE:
            raise CultureError("Pas assez de questions pour l'instant : réessaie.")
        return _new_quiz(session, uid, "mix", ids)

    if kind == "subject":
        clean = " ".join(subject.split())
        key = rules.normalize(clean)
        if len(key) < 2:
            raise CultureError("Indique un sujet.", 422)
        found = _unseen(session, uid, _active(session, subject_key=key[:120]))
        if len(found) < MIN_UNSEEN:
            # Garde l'orthographe du sujet déjà connu, s'il l'est.
            known = _subject_name(session, key[:120])
            await _fill(session, uid, writer, reviewer, None, known or clean)
            found = _unseen(session, uid, _active(session, subject_key=key[:120]))
        ids = await _pick_confirmed(session, verifier, found, {1: 3, 2: 4, 3: 3})
        if len(ids) < rules.QUIZ_SIZE:
            raise CultureError("Pas assez de questions sur ce sujet pour l'instant : réessaie.")
        stored = _subject_name(session, key[:120])
        return _new_quiz(session, uid, "subject", ids, subject=stored or clean)

    raise CultureError("Sorte de partie inconnue.", 422)


def _group_target(kind: str, theme: str | None, subject: str) -> tuple[str | None, str, str]:
    """Thème, sujet et clé du sujet d'une partie de salon."""
    clean = " ".join(subject.split()) if kind == "subject" else ""
    return (theme if kind == "theme" else None), clean, rules.normalize(clean)[:120]


def needs_questions(
    session: Session, user_ids: Sequence[int], kind: str, theme: str | None, subject: str
) -> bool:
    """Il manque des questions qu'aucun de ces joueurs n'a vues."""
    theme, _, key = _group_target(kind, theme, subject)
    known = {q for uid in user_ids for q in (*_seen(session, uid), *_reported(session, uid))}
    fresh = sum(1 for q in session.scalars(_active(session, theme, key)) if q.id not in known)
    return fresh < rules.QUIZ_SIZE


async def write_questions(
    session: Session,
    user_id: int,
    writer: Provider,
    reviewer: Provider | None,
    kind: str,
    theme: str | None,
    subject: str,
) -> None:
    """Fait écrire un lot pour un salon par l'IA de `user_id`. Refused et AIError remontent."""
    theme, clean, _ = _group_target(kind, theme, subject)
    await _fill(session, user_id, writer, reviewer, theme, clean)


async def group_questions(
    session: Session,
    host_id: int,
    user_ids: Sequence[int],
    kind: str,
    theme: str | None,
    subject: str,
    writer: Provider | None,
    reviewer: Provider | None,
) -> list[int]:
    """Questions d'une partie de salon : jamais vues par aucun des joueurs. L'IA de l'hôte en
    écrit s'il en manque ; sans IA (ou si elle échoue), celles que le moins de joueurs ont déjà
    vues complètent. Lève CultureError ou Refused, ou AIError si la banque ne suffit pas."""
    theme, clean, key = _group_target(kind, theme, subject)
    stmt = _active(session, theme, key)
    seen = Counter(qid for uid in user_ids for qid in _seen(session, uid))
    reported = {qid for uid in user_ids for qid in _reported(session, uid)}

    def pool() -> list[TriviaQuestion]:
        found = [q for q in session.scalars(stmt) if q.id not in reported]
        random.shuffle(found)
        return sorted(found, key=lambda q: seen[q.id])

    found = pool()
    if sum(1 for q in found if not seen[q.id]) < rules.QUIZ_SIZE:
        try:
            await _fill(session, host_id, writer, reviewer, theme, clean)
        except (AIError, CultureError):
            if len(found) < rules.QUIZ_SIZE:
                raise
        found = pool()
    fresh = [q for q in found if not seen[q.id]]
    # Assez de nouvelles : rien que des nouvelles. Sinon les moins vues, juste ce qu'il faut.
    usable = fresh if len(fresh) >= rules.QUIZ_SIZE else found[: rules.QUIZ_SIZE]
    ids = await _pick_confirmed(session, reviewer or writer, usable, {1: 3, 2: 4, 3: 3})
    if len(ids) < rules.QUIZ_SIZE:
        # Des questions écartées à la vérification : la suite de la liste les remplace.
        rest = [q for q in pool() if q.id not in ids]
        extra = await _pick_confirmed(session, reviewer or writer, rest, {1: 3, 2: 4, 3: 3})
        ids += extra[: rules.QUIZ_SIZE - len(ids)]
    if len(ids) < rules.QUIZ_SIZE:
        raise CultureError("Pas assez de questions pour l'instant : réessaie.")
    return ids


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
        if quiz.kind == "theme" and quiz.theme:
            progress = session.get(TriviaProgress, (user_id, quiz.theme))
            if progress is None:
                progress = TriviaProgress(user_id=user_id, theme=quiz.theme, level=rules.MIN_LEVEL)
                session.add(progress)
            progress.level = rules.next_level(
                quiz.level or progress.level, quiz.correct, len(quiz.question_ids)
            )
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


def overview(session: Session, user_id: int, has_ai: bool) -> CultureOverview:
    seen = _seen(session, user_id)
    hidden_for_me = _reported(session, user_id)
    active = list(
        session.execute(
            select(
                TriviaQuestion.id,
                TriviaQuestion.theme,
                TriviaQuestion.subject,
                TriviaQuestion.subject_key,
            ).where(TriviaQuestion.status == "active")
        )
    )
    available: Counter[str] = Counter()
    unseen: Counter[str] = Counter()
    subjects: dict[str, list[tuple[int, str, str]]] = {}
    for qid, theme, subject, key in active:
        if qid in hidden_for_me:
            continue
        if key:
            subjects.setdefault(key, []).append((qid, theme, subject))
            continue
        available[theme] += 1
        if qid not in seen:
            unseen[theme] += 1
    theme_by_id = {qid: theme for qid, theme, _, _ in active}
    for qid, key, subject in session.execute(
        select(
            TriviaQuestionSubject.question_id,
            TriviaQuestionSubject.subject_key,
            TriviaQuestionSubject.subject,
        )
    ):
        if qid in theme_by_id and qid not in hidden_for_me:
            subjects.setdefault(key, []).append((qid, theme_by_id[qid], subject))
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
    by_key = {
        key: SubjectOut(
            subject=rows[0][2],
            theme=Counter(r[1] for r in rows).most_common(1)[0][0],
            questions=len(rows),
            unseen=sum(1 for r in rows if r[0] not in seen),
        )
        for key, rows in subjects.items()
    }
    # Un sujet joué par un seul autre compte n'est pas montré : il dirait ce qu'il a joué.
    visible = ready_keys(session, user_id)
    ready = sorted(
        (s for k, s in by_key.items() if k in visible and s.questions >= rules.QUIZ_SIZE),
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
    )
