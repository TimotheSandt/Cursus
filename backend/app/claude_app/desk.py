"""Bureau d'écriture : les consignes que Cursus prépare, posées là pour l'app d'IA de l'élève
(Claude, Codex, Gemini…).

Toute l'écriture d'un cours passe par `Provider.complete_json` (plan, leçons, tests, relecture,
corrections). `DeskProvider` est un fournisseur comme un autre, sauf qu'il n'appelle aucune IA : il
pose la consigne sur le bureau et attend que l'app, dans la discussion de l'élève, la prenne et
rende le résultat par le connecteur. Consignes, contrôles et relecture sont donc exactement ceux
d'un cours écrit par le serveur.

L'état est en mémoire, comme les générations en arrière-plan (`courses/jobs.py`) : un seul
processus. Après un redémarrage, ce qui était écrit est en base ; on reprend par `commencer`.
"""

import asyncio
import hashlib
import json
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.ai.base import AIError
from app.usage import meter

NAME = "claude_app"
# Fin du nom d'auteur d'une leçon écrite par une app : « Claude (ton app) ».
LABEL_END = " (ton app)"
# Sans nouvelle de l'app pendant ce temps, l'écriture s'arrête (ce qui est écrit reste).
IDLE_TIMEOUT = 45 * 60.0
# Erreurs renvoyées à l'app : le début suffit (une erreur Pydantic sur un bloc est très longue).
MAX_ERROR_CHARS = 3000

LEFT = "Ton app n'a plus répondu : relance l'écriture depuis ta discussion avec elle."
STOPPED = "Écriture arrêtée."

KINDS = {
    "plan": "plan du cours",
    "lesson": "leçon",
    "test": "test de section",
    "exam": "examen",
    "recap": "résumé express",
    "review": "relecture",
    "papers": "choix de papiers scientifiques",
    "sources": "classement des sources",
}


@dataclass
class Brief:
    """Une consigne à remplir par l'app."""

    id: str
    kind: str
    system: str
    prompt: str
    schema: dict[str, Any]
    answer: "asyncio.Future[Any]"
    # Version précédente refusée : ce qu'il faut corriger.
    error: str | None = None

    @property
    def rules(self) -> str:
        """Empreinte des règles et du format, pour ne pas les renvoyer à chaque leçon."""
        text = self.system + json.dumps(self.schema, sort_keys=True)
        return hashlib.sha256(text.encode()).hexdigest()


@dataclass
class Seat:
    """Écriture en cours d'un cours par l'app de l'élève."""

    user_id: int
    course_id: int
    # App qui écrit : « Claude », « Codex »…
    app: str = "Claude"
    # Ce que fait Cursus ou l'app en ce moment, pour la page du cours et pour l'app.
    activity: str = "préparation"
    # Titres des étapes écrites depuis le début de cette écriture.
    written: list[str] = field(default_factory=list)
    wanted: int = 0
    current: Brief | None = None
    done: bool = False
    error: str | None = None
    # Règles déjà données dans cette discussion.
    rules_sent: set[str] = field(default_factory=set)
    # Dernière consigne donnée, en morceaux si elle est longue.
    parts: list[str] = field(default_factory=list)
    parts_of: str | None = None
    task: "asyncio.Task[None] | None" = None
    _changed: asyncio.Event = field(default_factory=asyncio.Event)

    @property
    def doing(self) -> str:
        """`activity`, en disant quand l'app relit ce qu'elle vient d'écrire."""
        if self.current is not None and self.current.kind == "review":
            return self.activity.replace("écriture de", "relecture de", 1)
        return self.activity

    @property
    def stopped(self) -> bool:
        return self.error in (LEFT, STOPPED)

    def _notify(self) -> None:
        self._changed.set()
        self._changed = asyncio.Event()

    async def ask(self, brief: Brief) -> Any:
        """Pose la consigne et attend le travail de l'app."""
        if self.stopped:
            raise AIError(self.error or STOPPED)
        self.current = brief
        self._notify()
        try:
            return await asyncio.wait_for(brief.answer, IDLE_TIMEOUT)
        except TimeoutError as exc:
            self.error = LEFT
            raise AIError(LEFT) from exc
        finally:
            self.current = None

    def submit(self, brief_id: str, content: Any) -> bool:
        """Travail rendu par l'app ; False si cette consigne n'est plus attendue."""
        brief = self.current
        if brief is None or brief.id != brief_id or brief.answer.done():
            return False
        brief.answer.set_result(content)
        self.current = None
        return True

    def stop(self) -> None:
        self.error = STOPPED
        if self.current is not None and not self.current.answer.done():
            self.current.answer.set_exception(AIError(STOPPED))
        self._notify()

    def finish(self) -> None:
        self.done = True
        self._notify()

    async def next(self, timeout: float) -> Brief | None:
        """Prochaine consigne ; None si c'est fini ou si rien n'est prêt à temps."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while self.current is None and not self.done:
            left = deadline - loop.time()
            if left <= 0:
                return None
            try:
                await asyncio.wait_for(self._changed.wait(), left)
            except TimeoutError:
                return None
        return self.current


class DeskProvider:
    """Fournisseur d'IA dont les réponses viennent de l'app d'IA de l'élève."""

    name = NAME
    vision = False
    attempts = 4

    def __init__(self, seat: Seat, on_wait: Callable[[], None]) -> None:
        self.seat = seat
        # Rend la connexion à la base avant d'attendre (l'app peut mettre des minutes).
        self.on_wait = on_wait
        self._last: Brief | None = None

    @property
    def label(self) -> str:
        return self.seat.app + LABEL_END

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        return await self._ask(system, prompt, schema, meter.current().purpose, None)

    async def correct_json(self, error: str) -> Any:
        last = self._last
        assert last is not None, "rien à corriger avant une première réponse"
        return await self._ask(
            last.system, last.prompt, last.schema, last.kind, error[:MAX_ERROR_CHARS]
        )

    async def _ask(
        self, system: str, prompt: str, schema: dict[str, Any], kind: str, error: str | None
    ) -> Any:
        self.on_wait()
        brief = Brief(
            id=secrets.token_hex(4),
            kind=kind,
            system=system,
            prompt=prompt,
            schema=schema,
            answer=asyncio.get_running_loop().create_future(),
            error=error,
        )
        self._last = brief
        return await self.seat.ask(brief)


class Desk:
    """Écritures en cours, par cours."""

    def __init__(self) -> None:
        self.seats: dict[int, Seat] = {}

    def of(self, user_id: int, course_id: int) -> Seat | None:
        seat = self.seats.get(course_id)
        return seat if seat is not None and seat.user_id == user_id else None

    def running(self, course_id: int) -> bool:
        seat = self.seats.get(course_id)
        return seat is not None and not seat.done

    def by_brief(self, user_id: int, brief_id: str) -> Seat | None:
        """Écriture de ce compte qui attend cette consigne."""
        for seat in self.seats.values():
            if seat.user_id == user_id and seat.current and seat.current.id == brief_id:
                return seat
        return None

    def stop_account(self, user_id: int) -> None:
        """Arrête les écritures d'un compte (coupé, suspendu ou supprimé), depuis n'importe quel
        fil : l'arrêt se fait dans la boucle où tourne l'écriture."""
        for seat in list(self.seats.values()):
            if seat.user_id == user_id and not seat.done and seat.task is not None:
                seat.task.get_loop().call_soon_threadsafe(seat.stop)

    def clear(self) -> None:
        self.seats.clear()


desk = Desk()
