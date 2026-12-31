"""Préparation d'une partie en arrière-plan (CUL-14).

Quand il manque des questions, l'IA écrit un lot puis le vérifie : cela peut dépasser la durée
qu'un proxy accepte pour une requête (100 s chez Cloudflare, erreur 524). La partie se prépare
donc dans une tâche à part ; la requête n'attend que `WAIT` secondes, puis le navigateur suit
la préparation.

L'état est gardé en mémoire (un seul processus d'API, comme les autres générations) : seule la
dernière préparation de chaque compte est retenue. Un redémarrage l'oublie ; les questions déjà
enregistrées restent dans la banque.
"""

import asyncio
import logging
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.routes import ai_failure
from app.culture import contribute, lots, service
from app.culture.generate import Refused
from app.models import User

logger = logging.getLogger(__name__)

# Secondes pendant lesquelles la requête attend la partie : assez quand la banque suffit.
WAIT = 5.0
# Au-delà, la préparation est arrêtée : une IA qui ne répond plus ne bloque pas le compte.
LIMIT = 20 * 60.0


@dataclass
class Preparation:
    user_id: int
    kind: str
    theme: str | None
    subject: str
    difficulty: str | None = None
    id: str = field(default_factory=lambda: secrets.token_urlsafe(12))
    quiz_id: int | None = None
    # Échec : code HTTP et raison montrée à l'élève.
    error: tuple[int, str] | None = None
    # L'élève a déjà vu l'échec ; sinon il est montré à son retour sur la page.
    seen: bool = False
    # Référence gardée : asyncio ne retient pas lui-même les tâches en cours.
    task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return self.quiz_id is None and self.error is None

    def same_request(
        self, kind: str, theme: str | None, subject: str, difficulty: str | None
    ) -> bool:
        mine = (self.kind, self.theme, self.subject, self.difficulty)
        return mine == (kind, theme, subject, difficulty)


class Preparations:
    """Dernière préparation de chaque compte."""

    def __init__(self) -> None:
        self._by_user: dict[int, Preparation] = {}

    def running(self, user_id: int) -> Preparation | None:
        found = self._by_user.get(user_id)
        return found if found is not None and found.running else None

    def pending(self, user_id: int) -> Preparation | None:
        """Préparation en cours, ou échouée sans que l'élève l'ait vu."""
        found = self._by_user.get(user_id)
        if found is None or found.quiz_id is not None or found.seen:
            return None
        return found

    def get(self, user_id: int, preparation_id: str) -> Preparation | None:
        found = self._by_user.get(user_id)
        return found if found is not None and found.id == preparation_id else None

    def add(self, preparation: Preparation) -> None:
        self._by_user[preparation.user_id] = preparation

    def clear(self) -> None:
        self._by_user.clear()


preparations = Preparations()


def start(
    factory: Callable[[], Session],
    user_id: int,
    kind: str,
    theme: str | None,
    subject: str,
    writer: Provider | None,
    reviewer: Provider | None,
    difficulty: str | None = None,
) -> Preparation:
    """Lance la préparation (depuis la boucle asyncio de l'API)."""
    preparation = Preparation(user_id, kind, theme, subject, difficulty)
    preparations.add(preparation)
    preparation.task = asyncio.create_task(_run(factory, preparation, writer, reviewer))
    return preparation


async def _run(
    factory: Callable[[], Session],
    preparation: Preparation,
    writer: Provider | None,
    reviewer: Provider | None,
) -> None:
    p = preparation
    with factory() as session:
        try:
            user = session.get(User, p.user_id)
            if user is None:
                p.error = (404, "Compte introuvable")
                return
            try:
                async with asyncio.timeout(LIMIT):
                    with lots.relayed():
                        quiz = await service.create_quiz(
                            session,
                            user,
                            p.kind,
                            p.theme,
                            p.subject,
                            writer,
                            reviewer,
                            p.difficulty,
                        )
            except AIError as exc:
                if writer is None:  # sans IA, service lève CultureError : ne devrait pas arriver
                    p.error = (503, str(exc))
                    return
                failure: HTTPException = ai_failure(
                    exc, writer, user, "questions de culture générale"
                )
                p.error = (failure.status_code, str(failure.detail))
                return
            p.quiz_id = quiz.id
            contribute.after_quiz(factory, p.user_id, writer, reviewer)
        except service.CultureError as exc:
            p.error = (exc.status, str(exc))
        except Refused as exc:
            p.error = (422, f"Sujet refusé : {exc}")
        except TimeoutError:
            logger.warning("Partie de culture G arrêtée après %s s (compte %s)", LIMIT, p.user_id)
            p.error = (504, "L'IA met trop de temps à répondre : réessaie plus tard.")
        except Exception:
            logger.exception("Préparation d'une partie de culture G (compte %s)", p.user_id)
            p.error = (500, "Erreur interne pendant la préparation de la partie.")
