"""Rédaction de la Culture G (CUL-25, CUL-26) : préparer le défi du lendemain et écrire des
questions à la main. Pour l'administrateur et les comptes à qui il a donné ce rôle (ADM-10).

Toute question passe par la même vérification que celles de l'IA (`generate.check`) avant
d'entrer dans la banque, avec l'IA du rédacteur. Un défi préparé peut être incomplet : ce qui
manque est tiré dans la banque quand le premier joueur l'ouvre (`service._daily_questions`). Dès
qu'un joueur l'a ouvert, il ne change plus.

Les appels à l'IA peuvent dépasser la durée permise à une requête : ils tournent en arrière-plan.
Leur état est gardé en mémoire (un seul processus d'API), le dernier de chaque compte.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from difflib import get_close_matches
from typing import Literal

from sqlalchemy import ColumnElement, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.routes import log_ai_failure
from app.culture import generate, lots, popular, rules, service, subjects, twins
from app.culture.generate import AIQuestion, Refused, Sketch, VerifiedQuestion
from app.culture.service import CultureError
from app.culture.themes import THEME_CODES
from app.learning import service as learning
from app.mcq import cue_problems
from app.models import AdminAction, LearnerSettings, TriviaDaily, TriviaQuestion
from app.usage import meter

logger = logging.getLogger(__name__)

# Au-delà, le travail est arrêté : une IA qui ne répond plus ne bloque pas le compte.
LIMIT = 20 * 60.0
NEED_AI = "Ajoute une IA dans Réglages : c'est elle qui vérifie les questions."
MOVED = "Ce défi a changé entre-temps, ou un joueur l'a commencé : regarde sa nouvelle version."

# draw : compléter avec la banque ; write : questions de l'IA ; complete : remplir ce qui manque
# d'une question ; fix : ses fautes ; save : la vérifier et l'enregistrer.
JobKind = Literal["draw", "write", "complete", "fix", "save"]


@dataclass
class Draft:
    """Question écrite à la main, telle qu'elle est dans le formulaire."""

    # Vide avec un sujet nouveau : l'IA le range, et la question prend son thème.
    theme: str
    difficulty: int
    kind: Literal["vrai_faux", "qcm"]
    question: str
    choices: list[str]
    correct_index: int
    explanation: str = ""
    subject: str = ""
    topic: str = ""
    # L'IA a rempli une partie de la question : elle n'est plus « écrite par un humain ».
    ai_helped: bool = False


@dataclass
class EditorJob:
    user_id: int
    kind: JobKind
    status: Literal["running", "done", "failed"] = "running"
    # Questions écrites par l'IA (write), ou enregistrée (save).
    question_ids: list[int] = field(default_factory=list)
    # Formulaire rempli ou corrigé par l'IA, ou à revoir après un refus.
    draft: Draft | None = None
    # Question que ce formulaire modifie.
    edits: int | None = None
    error: str | None = None
    # Référence gardée : asyncio ne retient pas lui-même les tâches en cours.
    task: asyncio.Task[None] | None = None


class EditorJobs:
    """Dernier travail de chaque rédacteur."""

    def __init__(self) -> None:
        self._by_user: dict[int, EditorJob] = {}

    def get(self, user_id: int) -> EditorJob | None:
        return self._by_user.get(user_id)

    def add(self, job: EditorJob) -> None:
        self._by_user[job.user_id] = job

    def forget(self, user_id: int) -> None:
        found = self._by_user.get(user_id)
        if found is not None and found.status != "running":
            del self._by_user[user_id]

    def clear(self) -> None:
        self._by_user.clear()


editor_jobs = EditorJobs()


# --- Quel défi, et jusqu'à quand ----------------------------------------------------------


def open_day(session: Session, user_id: int) -> str:
    """Prochain défi à préparer : demain, au jour local du rédacteur. Des joueurs plus à l'est
    l'ont déjà commencé : le suivant."""
    day = learning.today_of(session, user_id) + timedelta(days=1)
    # 26 h au plus entre deux fuseaux : jamais plus de deux jours de décalage.
    for _ in range(2):
        if not service.daily_started(session, day.isoformat()):
            break
        day += timedelta(days=1)
    return day.isoformat()


def opens_at(session: Session, day: str) -> datetime:
    """Moment où ce jour commence pour le premier compte, selon les fuseaux choisis."""
    names = {*session.scalars(select(LearnerSettings.timezone).distinct())}
    zones = {learning.zone(n) for n in names | {learning.DEFAULT_TIMEZONE}}
    start = date.fromisoformat(day)
    return min(datetime.combine(start, time(), z).astimezone(UTC) for z in zones)


# --- Changer le défi ----------------------------------------------------------------------


def saw_answers(session: Session, day: str, user_id: int) -> None:
    """Le compte vient de voir les réponses de ce défi : il sort de son classement."""
    daily = service.locked_daily(session, day)
    if daily is not None and daily.question_ids and user_id not in daily.seen_by:
        daily.seen_by = [*daily.seen_by, user_id]
    session.commit()


def change(
    session: Session, user_id: int, day: str, update: Callable[[list[int]], list[int]]
) -> None:
    """Applique `update` aux questions du défi, sauf s'il est commencé (CultureError). Plus
    aucune question : il sera tiré au sort comme les autres."""
    daily = service.locked_daily(session, day)
    if service.daily_started(session, day):
        session.rollback()
        raise CultureError(MOVED)
    ids = update(service.active_only(session, daily.question_ids) if daily else [])
    if len(ids) > rules.QUIZ_SIZE or len(set(ids)) != len(ids):
        session.rollback()
        raise CultureError(
            "Le défi a déjà ses 10 questions, ou celle-ci y est déjà : remplace-en ou retires-en "
            "une."
        )
    if not ids:
        if daily is not None:
            session.delete(daily)
    elif daily is not None:
        daily.question_ids = ids
        if user_id not in daily.seen_by:
            daily.seen_by = [*daily.seen_by, user_id]
    else:
        session.add(TriviaDaily(day=day, question_ids=ids, seen_by=[user_id]))
        session.add(AdminAction(text=f"Défi du {day} préparé par le compte n° {user_id}"))
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()  # ouvert ou préparé au même moment par un autre compte
        raise CultureError(MOVED) from exc


def arrange(session: Session, user_id: int, day: str, before: list[int], ids: list[int]) -> None:
    """Change l'ordre ou retire des questions. `before` : ce que le rédacteur voyait."""

    def update(current: list[int]) -> list[int]:
        if current != before or not set(ids) <= set(current):
            raise CultureError(MOVED)
        return ids

    change(session, user_id, day, update)


def _placed(
    session: Session, current: list[int], new: Sequence[int], replace: int | None
) -> list[int]:
    """`new` à la place de `replace`, sinon chacune selon sa difficulté. Refuse (CultureError)
    une question qui fait deviner la même chose qu'une autre du défi."""
    asked = {
        q.id: q
        for q in session.scalars(
            select(TriviaQuestion).where(TriviaQuestion.id.in_([*current, *new]))
        )
    }
    others = [asked[qid] for qid in current if qid in asked and qid not in (replace, *new)]
    if len(twins.apart([asked[qid] for qid in new], others)) < len(new):
        raise CultureError("Une question du défi fait déjà deviner la même chose.")
    if replace is not None:
        if replace not in current:
            raise CultureError(MOVED)
        at = current.index(replace)
        return [*current[:at], *new, *current[at + 1 :]]
    levels = {qid: q.difficulty for qid, q in asked.items()}
    ids = list(current)
    for qid in new:
        ids = rules.insert_rising(ids, levels, qid)
    return ids


async def add(
    session: Session,
    user_id: int,
    day: str,
    ids: list[int],
    replace: int | None,
    verifier: Provider | None,
) -> None:
    """Met des questions de la banque dans le défi. Une question d'avant la vérification est
    vérifiée d'abord."""
    found = list(
        session.scalars(
            select(TriviaQuestion).where(
                TriviaQuestion.id.in_(ids),
                TriviaQuestion.status == "active",
                *not_personal(session),
            )
        )
    )
    if len(found) != len(set(ids)):
        raise CultureError("Cette question n'est plus dans la banque.", 404)
    if any(not q.checked for q in found):
        if verifier is None:
            raise CultureError(NEED_AI, 503)
        if await service.confirm(session, verifier, found):
            raise CultureError("L'IA juge cette question fausse ou ambiguë : elle est retirée.")
        if any(not q.checked for q in found):
            raise CultureError("L'IA n'a pas pu vérifier cette question : réessaie.", 503)
    change(session, user_id, day, lambda current: _placed(session, current, ids, replace))


def not_personal(session: Session) -> list[ColumnElement[bool]]:
    """Condition : pas une question d'un sujet jugé personnel (vu seulement par qui l'a joué)."""
    tree = subjects.Tree(session)
    keys = [k for row in tree.subjects() if row.personal for k in tree.names_of(row.key)]
    return [TriviaQuestion.subject_key.not_in(keys)] if keys else []


def refuse_personal(session: Session, subject: str) -> None:
    row = subjects.Tree(session).get(subjects.key_of(subject)) if subject else None
    if row is not None and row.personal:
        raise CultureError("Ce sujet est personnel : il ne va pas dans le défi.")


@dataclass(frozen=True)
class Category:
    """Sujet précis déjà en banque, proposé pour ranger une question."""

    subject: str
    theme: str
    questions: int


MAX_CATEGORIES = 24
# Deux mots aussi proches n'en font sans doute qu'un, mal tapé (« volcant », « volcans »).
SAME_WORD = 0.8


def categories(session: Session, user_id: int, query: str) -> tuple[bool, list[Category]]:
    """Sujets existants qui ont tous les mots cherchés, sous n'importe lequel de leurs noms, puis
    ceux qui leur ressemblent ; sans recherche, les plus fournis. Jamais un sujet personnel.
    Renvoie aussi si l'un d'eux porte déjà exactement ce nom : pas besoin de le créer."""
    bank = subjects.Bank(session)
    tree = bank.tree
    wanted, words = subjects.key_of(query), rules.normalize(query).split()
    exact, found = False, []
    for key in popular.visible(session, bank, user_id):
        row = tree.get(key)
        if row is not None and row.personal:
            continue
        name = bank.name(key) or key
        names = {rules.normalize(name), *tree.names_of(key)}
        text = " ".join(names)
        if all(w in text for w in words):
            rank = 0 if wanted in names else 1
        elif all(get_close_matches(w, text.split(), 1, SAME_WORD) for w in words):
            rank = 2
        else:
            continue
        exact = exact or bool(wanted and not rank)
        category = Category(name, bank.theme(key), len(bank.own(key)))
        found.append((rank, -category.questions, rules.normalize(name), category))
    found.sort(key=lambda f: f[:3])
    return exact, [f[3] for f in found[:MAX_CATEGORIES]]


# --- Écrire à la main ---------------------------------------------------------------------


def validated(draft: Draft) -> AIQuestion:
    """La question prête à être vérifiée ; CultureError avec ce qui ne va pas."""
    choices = (
        ["Vrai", "Faux"]
        if draft.kind == "vrai_faux"
        else [" ".join(c.split()) for c in draft.choices]
    )
    problem = ""
    if len(draft.question.strip()) < 8:
        problem = "Écris la question."
    elif not draft.theme and len(rules.normalize(draft.subject)) < 2:
        problem = "Choisis une catégorie."
    elif len(choices) != (2 if draft.kind == "vrai_faux" else 4) or not all(choices):
        problem = "Remplis les 4 choix."
    elif len({c.casefold() for c in choices}) != len(choices):
        problem = "Les 4 choix doivent être différents."
    elif not 0 <= draft.correct_index < len(choices):
        problem = "Indique la bonne réponse."
    elif len(draft.explanation.strip()) < 20:
        problem = "Écris une explication d'au moins une phrase : c'est elle qui fait apprendre."
    elif cues := cue_problems(choices, draft.correct_index):
        problem = f"La bonne réponse se devine : {'; '.join(cues)}."
    if problem:
        raise CultureError(problem, 422)
    return AIQuestion.model_validate(
        {
            # Sujet nouveau : provisoire, `_save` met le thème où il est rangé.
            "theme": draft.theme or THEME_CODES[0],
            "difficulty": draft.difficulty,
            "kind": draft.kind,
            "question": " ".join(draft.question.split()),
            "choices": choices,
            "correct_index": draft.correct_index,
            "explanation": " ".join(draft.explanation.split()),
            # Facultatif : sans cours à proposer, la question n'en propose pas.
            "topic": draft.topic.strip() or "aucun",
        }
    )


def may_edit(question: TriviaQuestion, user_id: int, admin: bool, coming: set[int]) -> bool:
    """Ses propres questions, celles d'un défi à venir (`coming`), et tout pour l'administrateur."""
    return admin or question.created_by == user_id or question.id in coming


def check_edit(session: Session, draft: Draft, edits: TriviaQuestion | None) -> None:
    """Refuse un doublon avant de payer la vérification. Une question déjà jouée ne change pas de
    réponse sous le même énoncé : les réponses des joueurs deviendraient fausses."""
    same = session.scalar(
        select(TriviaQuestion).where(
            TriviaQuestion.fingerprint == rules.fingerprint(draft.question)
        )
    )
    if same is None:
        return
    if edits is None or same.id != edits.id:
        raise CultureError("Cette question est déjà dans la banque.")
    if edits.served and not _same_answers(edits, validated(draft)):
        raise CultureError(
            "Cette question a déjà été jouée : pour changer ses choix, change aussi son énoncé."
        )


def _same_answers(row: TriviaQuestion, q: AIQuestion) -> bool:
    return (row.kind, list(row.choices), row.correct_index) == (q.kind, q.choices, q.correct_index)


def _record(
    session: Session, user_id: int, draft: Draft, q: VerifiedQuestion, edits: int | None
) -> int:
    """Enregistre la question vérifiée ; renvoie son numéro. Modifier une question déjà jouée en
    crée une autre : l'ancienne reste, avec les réponses des joueurs."""
    old = session.get(TriviaQuestion, edits) if edits is not None else None
    # Reprendre à la main une question de l'IA n'en fait pas une question d'humain.
    human = not draft.ai_helped and (old is None or old.human)
    q.topic = "" if q.topic == "aucun" else q.topic
    print_ = rules.fingerprint(q.question)
    if old is not None and (
        not old.served or (old.fingerprint == print_ and _same_answers(old, q))
    ):
        old.theme, old.difficulty, old.kind = q.theme, q.difficulty, q.kind
        old.question, old.choices, old.correct_index = q.question, q.choices, q.correct_index
        old.explanation, old.highlight = q.explanation, q.highlight
        old.topic, old.fingerprint, old.human = q.topic, print_, human
        old.tags, old.fact, old.compared = q.tags, q.fact, q.compared
        old.checked = True
        try:
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            raise CultureError("Cette question est déjà dans la banque.") from exc
        return old.id
    subject = draft.subject if old is None else old.subject
    ai = old.ai if old is not None else ""
    added = service.store(session, user_id, ai, subject, [q], human=human)
    if not added:
        raise CultureError("Cette question est déjà dans la banque.")
    return added[0]


async def _save(
    session: Session,
    job: EditorJob,
    writer: Provider,
    verifier: Provider,
    day: str | None,
    replace: int | None,
) -> None:
    draft = job.draft
    assert draft is not None
    if job.edits is None and draft.subject:
        draft.subject = await service.name_subject(session, job.user_id, writer, draft.subject)
        key = subjects.key_of(draft.subject)
        bank = subjects.Bank(session)
        draft.theme = bank.theme(bank.tree.canonical(key)) or draft.theme
    if not draft.theme:  # jamais le thème provisoire de `validated`
        raise CultureError("Cette catégorie n'est rangée sous aucun thème : choisis-en une autre.")
    q = validated(draft)
    if day is not None:
        old = session.get(TriviaQuestion, job.edits) if job.edits is not None else None
        refuse_personal(session, draft.subject if old is None else old.subject)
    session.commit()  # rend la connexion à la base pendant l'attente de l'IA
    with meter.context(purpose="culture"):
        [checked] = await generate.check(verifier, [generate.to_check(q)])
    if not checked.good:
        raise CultureError(checked.reason or "L'IA n'a pas pu vérifier la question : réessaie.")
    verified = VerifiedQuestion.model_validate(
        {
            **q.model_dump(),
            "explanation": checked.explanation,
            "highlight": checked.highlight,
            "tags": checked.tags,
        }
    )
    before = session.get(TriviaQuestion, job.edits) if job.edits is not None else None
    if (
        before is not None
        and before.fingerprint == rules.fingerprint(q.question)
        and _same_answers(before, q)
    ):
        # Même question qu'avant : rien à comparer, elle garde ses liens avec les autres.
        verified.tags, verified.fact = verified.tags or list(before.tags), before.fact
        verified.compared = before.compared
    else:
        for other in (
            await twins.compare(session, verifier, [verified], ignore=job.edits)
        ).values():
            raise CultureError(f"La banque pose déjà cette question autrement : « {other} »")
    qid = _record(session, job.user_id, draft, verified, job.edits)
    job.question_ids = [qid]
    # Enregistrée : le formulaire ne sert plus, même si le défi n'en veut plus.
    job.draft = None
    if day is None or (qid == job.edits and qid == replace):
        return
    try:
        change(session, job.user_id, day, lambda ids: _placed(session, ids, [qid], replace))
    except CultureError as exc:
        raise CultureError(f"La question est dans la banque, mais pas dans le défi. {exc}") from exc


# --- Travail en arrière-plan --------------------------------------------------------------


def start(
    factory: Callable[[], Session],
    user_id: int,
    kind: JobKind,
    writer: Provider | None,
    reviewer: Provider | None,
    *,
    day: str | None = None,
    theme: str | None = None,
    subject: str = "",
    difficulty: int | None = None,
    draft: Draft | None = None,
    edits: int | None = None,
    replace: int | None = None,
) -> EditorJob:
    """Lance un travail (depuis la boucle asyncio de l'API). Lève CultureError."""
    if writer is None and kind != "draw":
        raise CultureError(NEED_AI, 503)
    current = editor_jobs.get(user_id)
    if current is not None and current.status == "running":
        raise CultureError("L'IA travaille déjà pour toi : attends qu'elle ait fini.")
    job = EditorJob(user_id, kind, draft=draft, edits=edits)
    editor_jobs.add(job)

    async def work(session: Session) -> None:
        if kind == "draw":
            assert day is not None
            daily = session.get(TriviaDaily, day)
            before = service.active_only(session, daily.question_ids) if daily else []
            ids = await service.complete_daily(session, user_id, before, writer, reviewer)

            def update(now: list[int]) -> list[int]:
                if now != before:
                    raise CultureError(MOVED)
                return ids

            change(session, user_id, day, update)
            return
        assert writer is not None
        if kind == "write":
            name = subject
            if subject:
                name = await service.name_subject(session, user_id, writer, subject)
                refuse_personal(session, name)
            job.question_ids = await service.write_chosen(
                session, user_id, writer, reviewer, theme, name, difficulty
            )
            if not job.question_ids:
                raise CultureError("L'IA n'a rien trouvé de nouveau et de sûr : réessaie.")
        elif kind == "save":
            await _save(session, job, writer, reviewer or writer, day, replace)
        elif draft is not None and kind == "complete":
            await _complete(job, draft, writer)
        elif draft is not None:
            await _fix(draft, writer)

    job.task = asyncio.create_task(_run(factory, job, writer, work))
    return job


async def _complete(job: EditorJob, draft: Draft, writer: Provider) -> None:
    q = await generate.complete(
        writer,
        Sketch(
            draft.theme,
            draft.difficulty,
            draft.kind,
            draft.question,
            draft.choices,
            draft.correct_index,
            draft.explanation,
            draft.topic,
            draft.subject,
        ),
    )
    job.draft = Draft(
        theme=q.theme,
        difficulty=q.difficulty,
        kind=q.kind,
        question=q.question,
        choices=list(q.choices),
        correct_index=q.correct_index,
        explanation=q.explanation,
        subject=draft.subject,
        topic=q.topic,
        ai_helped=True,
    )


async def _fix(draft: Draft, writer: Provider) -> None:
    texts = [draft.question, draft.explanation]
    if draft.kind == "qcm":
        texts += draft.choices
    filled = [i for i, t in enumerate(texts) if t.strip()]
    for i, new in zip(
        filled, await generate.fix_typos(writer, [texts[i] for i in filled]), strict=True
    ):
        texts[i] = new
    draft.question, draft.explanation = texts[:2]
    if draft.kind == "qcm":
        draft.choices = texts[2:]


async def _run(
    factory: Callable[[], Session],
    job: EditorJob,
    writer: Provider | None,
    work: Callable[[Session], Awaitable[None]],
) -> None:
    try:
        with factory() as session:
            async with asyncio.timeout(LIMIT):
                with lots.relayed():
                    await work(session)
        job.status = "done"
        return
    except CultureError as exc:
        job.error = str(exc)
    except Refused as exc:
        job.error = f"Sujet refusé : {exc}"
    except AIError as exc:
        if writer is not None:
            log_ai_failure(exc, writer, job.user_id, "rédaction de la culture générale")
        job.error = str(exc)
    except TimeoutError:
        job.error = "L'IA met trop de temps à répondre : réessaie plus tard."
    except Exception:
        logger.exception("Rédaction de la culture générale (compte %s)", job.user_id)
        job.error = "Erreur interne pendant le travail de l'IA."
    job.status = "failed"
