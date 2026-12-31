"""Remplir la banque de questions à la demande (CUL-15) : en général, sur un thème ou sur un
sujet précis.

Pour un sujet précis, l'IA corrige d'abord son nom et le range (`subjects.py`), et on reprend les
questions déjà écrites qui conviennent (sujets proches, questions générales) ; elle n'écrit que ce
qui manque. Le travail tourne en arrière-plan et peut être arrêté : chaque lot vérifié est
enregistré tout de suite, rien n'est perdu.

L'état est gardé en mémoire (un seul processus d'API), comme les parties qui se préparent.
"""

import asyncio
import logging
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.roles import LabeledProvider, label_of
from app.ai.routes import log_ai_failure
from app.culture import lots, rules, service, subjects
from app.culture.generate import BATCH_SIZE, Refused
from app.culture.schemas import BankOptionOut
from app.culture.service import CultureError
from app.culture.themes import THEME_BY_CODE
from app.usage.service import AIChoice, estimate_calls

logger = logging.getLogger(__name__)

# Nombres de questions proposés ; on peut en demander un autre.
COUNTS = (12, 24, 48)
# Lots de suite sans rien de nouveau avant d'arrêter.
FRUITLESS = 2
# Il en manque si peu qu'un lot de plus n'en vaut pas le prix.
CLOSE_ENOUGH = 3
# Une étape (recherche, ou un lot écrit et vérifié) plus longue est arrêtée.
STEP_LIMIT = 20 * 60.0
# Secondes laissées à la tâche pour s'arrêter quand on le demande.
STOP_WAIT = 5.0

# Jetons moyens par appel (entrée, sortie), pour l'estimation.
WRITE_TOKENS = (3_500.0, 4_500.0)
CHECK_TOKENS = (3_000.0, 1_500.0)
SEARCH_TOKENS = (4_000.0, 800.0)
# Comparaison aux questions qui ont les mêmes tags (CUL-27).
TWINS_TOKENS = (3_000.0, 300.0)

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


def option(
    session: Session, user_id: int, writer: Provider, reviewer: Provider | None, count: int
) -> BankOptionOut:
    """Coût probable de `count` questions, si tout est à écrire (recherche comprise)."""
    batches = math.ceil(count / BATCH_SIZE)
    cost, included = estimate(
        session,
        user_id,
        [
            (writer, batches, WRITE_TOKENS),
            (writer, 2, SEARCH_TOKENS),
            (reviewer or writer, batches, CHECK_TOKENS),
            (reviewer or writer, batches, TWINS_TOKENS),
        ],
    )
    return BankOptionOut(count=count, cost_usd=cost, included_usd=included)


def estimate(
    session: Session, user_id: int, parts: Sequence[tuple[Provider, int, tuple[float, float]]]
) -> tuple[float | None, float | None]:
    """Coût d'appels (IA, nombre, jetons) : payé avec une clé, et compris dans un abonnement.
    None : tarif inconnu."""
    lines = [
        line
        for provider, calls, tokens in parts
        for line in estimate_calls(session, user_id, _choice(provider), calls, tokens).lines
    ]
    if any(line.cost_usd is None for line in lines):
        return None, None
    return (
        round(sum(x.cost_usd or 0 for x in lines if not x.included), 4),
        round(sum(x.cost_usd or 0 for x in lines if x.included), 4),
    )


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
                    with lots.relayed():
                        found = await subjects.adopt(session, job.user_id, job.subject, writer)
                job.subject, job.reused, job.sources = found.name, found.reused, found.sources
                job.step = "write"
            fruitless = 0
            for _ in range(math.ceil((job.count - job.reused) / BATCH_SIZE)):
                if job.count - job.reused - job.added <= CLOSE_ENOUGH:
                    break
                async with asyncio.timeout(STEP_LIMIT):
                    with lots.relayed():
                        added = await service.fill_bank(
                            session, job.user_id, writer, reviewer, job.theme, job.subject
                        )
                job.added += added
                fruitless = 0 if added else fruitless + 1
                if fruitless == FRUITLESS:
                    error = (
                        "L'IA ne trouve plus de questions nouvelles : arrêté pour ne pas payer "
                        "pour rien."
                    )
                    break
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
