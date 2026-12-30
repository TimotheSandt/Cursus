"""Remplir la banque de questions à la demande (CUL-15) : en général, sur un thème ou sur un
sujet précis.

Pour un sujet précis, on reprend d'abord les questions déjà écrites qui conviennent (sujets
proches, questions générales) ; l'IA n'écrit que ce qui manque. Le travail tourne en arrière-plan
et peut être arrêté : chaque lot vérifié est enregistré tout de suite, rien n'est perdu.

L'état est gardé en mémoire (un seul processus d'API), comme les parties qui se préparent.
"""

import asyncio
import logging
import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.roles import LabeledProvider, label_of
from app.ai.routes import log_ai_failure
from app.culture import rules, service, similar
from app.culture.generate import BATCH_SIZE, Refused
from app.culture.schemas import BankOptionOut
from app.culture.service import CultureError
from app.culture.themes import THEME_BY_CODE
from app.models import TriviaQuestion, TriviaQuestionSubject
from app.usage.service import AIChoice, estimate_calls

logger = logging.getLogger(__name__)

# Nombres de questions proposés ; le plus grand est la limite d'un lancement.
COUNTS = (12, 24, 48)
# Il en manque si peu qu'un lot de plus n'en vaut pas le prix.
CLOSE_ENOUGH = 3
# Une étape (recherche, ou un lot écrit et vérifié) plus longue est arrêtée.
STEP_LIMIT = 15 * 60.0
# Secondes laissées à la tâche pour s'arrêter quand on le demande.
STOP_WAIT = 5.0

# Jetons moyens par appel (entrée, sortie), pour l'estimation.
WRITE_TOKENS = (3_500.0, 4_500.0)
CHECK_TOKENS = (3_000.0, 1_500.0)
SEARCH_TOKENS = (3_000.0, 300.0)

BankKind = Literal["general", "theme", "subject"]
BankStatus = Literal["running", "done", "stopped", "failed"]


@dataclass
class BankJob:
    user_id: int
    kind: BankKind
    theme: str | None
    # Sujet tapé, puis celui de la banque s'il y était déjà sous un autre nom.
    subject: str
    count: int
    status: BankStatus = "running"
    step: Literal["search", "write"] = "write"
    # Questions reprises d'autres sujets, et questions nouvelles.
    reused: int = 0
    added: int = 0
    # Sujets d'où viennent les questions reprises.
    sources: list[str] = field(default_factory=list)
    error: str | None = None
    # Référence gardée : asyncio ne retient pas lui-même les tâches en cours.
    task: asyncio.Task[None] | None = None


class BankJobs:
    """Dernier remplissage de chaque compte."""

    def __init__(self) -> None:
        self._by_user: dict[int, BankJob] = {}

    def get(self, user_id: int) -> BankJob | None:
        return self._by_user.get(user_id)

    def add(self, job: BankJob) -> None:
        self._by_user[job.user_id] = job

    def forget(self, user_id: int) -> None:
        """Oublie un remplissage fini (son bilan a été lu)."""
        found = self._by_user.get(user_id)
        if found is None or found.status == "running":
            return
        # Arrêté mais pas encore fini : gardé, sinon un second remplissage pourrait partir.
        if found.task is None or found.task.done():
            del self._by_user[user_id]

    def clear(self) -> None:
        self._by_user.clear()


bank_jobs = BankJobs()


# --- Estimation ---------------------------------------------------------------------------


def _choice(provider: Provider) -> AIChoice:
    usage = provider.usage if isinstance(provider, LabeledProvider) else None
    if usage is None:
        return AIChoice(label_of(provider), provider.name, provider.name)
    return AIChoice(label_of(provider), usage.kind, usage.model)


def options(
    session: Session, user_id: int, writer: Provider, reviewer: Provider | None
) -> list[BankOptionOut]:
    """Coût probable de chaque nombre de questions, si tout est à écrire (recherche comprise)."""
    out = []
    for count in COUNTS:
        batches = math.ceil(count / BATCH_SIZE)
        parts = [
            (_choice(writer), batches, WRITE_TOKENS),
            (_choice(writer), 2, SEARCH_TOKENS),
            (_choice(reviewer or writer), batches, CHECK_TOKENS),
        ]
        lines = [
            line
            for choice, calls, tokens in parts
            for line in estimate_calls(session, user_id, choice, calls, tokens).lines
        ]
        unknown = any(line.cost_usd is None for line in lines)
        out.append(
            BankOptionOut(
                count=count,
                cost_usd=None
                if unknown
                else round(sum(x.cost_usd or 0 for x in lines if not x.included), 4),
                included_usd=None
                if unknown
                else round(sum(x.cost_usd or 0 for x in lines if x.included), 4),
            )
        )
    return out


# --- Questions reprises -------------------------------------------------------------------


def _bank_subjects(session: Session) -> dict[str, tuple[str, set[int]]]:
    """Sujets précis de la banque : clé → (nom, questions actives), reprises comprises."""
    out: dict[str, tuple[str, set[int]]] = {}
    own = select(TriviaQuestion.subject_key, TriviaQuestion.subject, TriviaQuestion.id).where(
        TriviaQuestion.status == "active", TriviaQuestion.subject_key != ""
    )
    linked = (
        select(
            TriviaQuestionSubject.subject_key,
            TriviaQuestionSubject.subject,
            TriviaQuestionSubject.question_id,
        )
        .join(TriviaQuestion, TriviaQuestion.id == TriviaQuestionSubject.question_id)
        .where(TriviaQuestion.status == "active")
    )
    for stmt in (own, linked):
        for key, name, qid in session.execute(stmt):
            out.setdefault(key, (name, set()))[1].add(qid)
    return out


def _candidates(
    session: Session, exclude: set[int], close: set[int], wanted: set[str]
) -> list[tuple[int, str]]:
    """Questions à faire relire : celles des sujets proches d'abord, puis celles, de toute la
    banque, qui contiennent le plus de mots cherchés."""
    rows = session.execute(
        select(
            TriviaQuestion.id,
            TriviaQuestion.question,
            TriviaQuestion.choices,
            TriviaQuestion.correct_index,
            TriviaQuestion.topic,
        ).where(TriviaQuestion.status == "active")
    )
    scored = []
    for qid, question, choices, right, topic in rows:
        if qid in exclude:
            continue
        # La bonne réponse fait partie du sujet (« Quel volcan… ? » → « Le Vésuve »).
        answer = "" if choices == ["Vrai", "Faux"] else f" (réponse : {choices[right]})"
        text = f"{question}{answer}"
        score = similar.word_score(f"{text} {topic}", wanted)
        if qid in close or score:
            scored.append((qid not in close, -score, qid, text))
    return [(qid, text) for _, _, qid, text in sorted(scored)[: similar.MAX_CANDIDATES]]


async def _reuse(session: Session, job: BankJob, ai: Provider) -> None:
    """Rattache au sujet les questions déjà en banque qui lui conviennent."""
    subjects = _bank_subjects(session)
    key = rules.normalize(job.subject)[:120]
    if key in subjects:
        job.subject = subjects[key][0]
    others = [(k, *subjects[k]) for k in subjects if k != key]
    # Les sujets qui partagent un mot d'abord : la liste montrée à l'IA est limitée.
    words = similar.stems([job.subject])
    others.sort(key=lambda s: (-similar.word_score(s[1], words), -len(s[2])))
    others = others[: similar.MAX_SUBJECTS]
    session.commit()  # rend la connexion à la base pendant l'attente de l'IA
    found = await similar.find_related(ai, job.subject, [name for _, name, _ in others])
    related = set(found.related)
    if found.same is not None and key not in subjects:
        # Même sujet sous un autre nom : on complète sa banque au lieu d'en ouvrir une autre.
        key, job.subject = others[found.same][0], others[found.same][1]
        related.discard(found.same)
    elif found.same is not None:
        related.add(found.same)
    close = {qid for n in related for qid in others[n][2]}
    already = subjects[key][1] if key in subjects else set()
    wanted = words | similar.stems(found.keywords)
    candidates = _candidates(session, already, close, wanted)
    session.commit()
    kept = await similar.fitting(ai, job.subject, [text for _, text in candidates])
    ids = [candidates[n][0] for n in kept]
    job.reused = service.link_questions(session, job.user_id, ids, job.subject)
    taken = set(ids)
    job.sources = [name for _, name, own in others if own & taken][:5]


# --- Travail en arrière-plan --------------------------------------------------------------


def start(
    factory: Callable[[], Session],
    user_id: int,
    kind: BankKind,
    theme: str | None,
    subject: str,
    count: int,
    writer: Provider | None,
    reviewer: Provider | None,
) -> BankJob:
    """Lance le remplissage (depuis la boucle asyncio de l'API). Lève CultureError."""
    if writer is None:
        raise CultureError("Ajoute une IA dans Réglages pour faire écrire des questions.", 503)
    if kind == "theme" and theme not in THEME_BY_CODE:
        raise CultureError("Thème inconnu.", 422)
    clean = " ".join(subject.split()) if kind == "subject" else ""
    if kind == "subject" and len(rules.normalize(clean)) < 2:
        raise CultureError("Indique un sujet.", 422)
    current = bank_jobs.get(user_id)
    if current is not None and current.status == "running":
        raise CultureError("Des questions s'écrivent déjà : attends la fin ou arrête-les.")
    if current is not None and current.task is not None and not current.task.done():
        # Arrêtée, mais l'IA tarde à rendre la main : un seul remplissage à la fois.
        raise CultureError("L'arrêt se termine : réessaie dans quelques secondes.")
    job = BankJob(user_id, kind, theme if kind == "theme" else None, clean, count)
    if kind == "subject":
        job.step = "search"
    bank_jobs.add(job)
    job.task = asyncio.create_task(_run(factory, job, writer, reviewer))
    return job


async def stop(job: BankJob) -> None:
    """Arrête tout de suite : l'étape en cours est abandonnée, les lots enregistrés restent."""
    if job.status != "running" or job.task is None:
        return
    job.status = "stopped"
    job.task.cancel()
    await asyncio.wait({job.task}, timeout=STOP_WAIT)


async def _run(
    factory: Callable[[], Session], job: BankJob, writer: Provider, reviewer: Provider | None
) -> None:
    error = None
    try:
        with factory() as session:
            if job.kind == "subject":
                async with asyncio.timeout(STEP_LIMIT):
                    await _reuse(session, job, writer)
                job.step = "write"
            for _ in range(math.ceil((job.count - job.reused) / BATCH_SIZE)):
                if job.count - job.reused - job.added <= CLOSE_ENOUGH:
                    break
                async with asyncio.timeout(STEP_LIMIT):
                    job.added += await service.fill_bank(
                        session, job.user_id, writer, reviewer, job.theme, job.subject
                    )
    except Refused as exc:
        error = f"Sujet refusé : {exc}"
    except AIError as exc:
        log_ai_failure(exc, writer, job.user_id, "banque de questions")
        error = str(exc)
    except TimeoutError:
        logger.warning("Banque de questions : étape trop longue (compte %s)", job.user_id)
        error = "L'IA met trop de temps à répondre : réessaie plus tard."
    except Exception:
        logger.exception("Remplissage de la banque de questions (compte %s)", job.user_id)
        error = "Erreur interne pendant l'écriture des questions."
    if job.status == "running":
        job.error = error
        job.status = "failed" if error else "done"
