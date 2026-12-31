"""Interface commune aux fournisseurs d'IA."""

import base64
import json
import logging
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, Protocol, cast, runtime_checkable

from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)


class AIError(Exception):
    """Le fournisseur n'a pas pu produire une réponse exploitable."""


class AIUnavailable(AIError):
    """L'IA d'un autre compte ne peut plus servir : accord retiré, partage en pause ou limite
    atteinte. Ce n'est pas une panne."""


class AITooSlow(AIError):
    """L'IA n'a pas répondu dans le temps donné par `patience`."""


@dataclass(frozen=True)
class Patience:
    limit: float
    backups: bool
    again: bool


_patience: ContextVar[Patience | None] = ContextVar("ai_patience", default=None)


def current_patience() -> Patience | None:
    return _patience.get()


@contextmanager
def patience(limit: float, *, backups: bool = True, again: bool = False) -> Iterator[None]:
    """Laisse `limit` secondes à chaque IA pour répondre ; au-delà, AITooSlow, et les IA de
    secours prennent la suite. Une limite posée autour de tout l'appel les arrêterait aussi.
    `backups=False` : une IA trop lente n'est pas remplacée (l'appelant veut lui demander moins).
    `again` : si aucune n'a répondu à temps, `generate` repose la question une fois."""
    token = _patience.set(Patience(limit, backups, again))
    try:
        yield
    finally:
        _patience.reset(token)


class Provider(Protocol):
    name: str

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        """Renvoie un objet JSON (déjà décodé) qui doit respecter `schema`."""
        ...


@dataclass(frozen=True)
class Image:
    """Image jointe à une demande (vue par une IA qui sait lire les images)."""

    data: bytes
    media_type: str  # image/jpeg, image/png, image/webp ou image/gif

    def b64(self) -> str:
        return base64.b64encode(self.data).decode()


class VisionProvider(Provider, Protocol):
    """Fournisseur qui accepte des images avec la consigne (Claude, Gemini, OpenAI…).

    Le modèle choisi peut quand même les refuser : l'appel lève alors AIError."""

    vision: bool

    async def complete_json_images(
        self, system: str, prompt: str, schema: dict[str, Any], images: Sequence[Image]
    ) -> Any: ...


@runtime_checkable
class ChatProvider(Provider, Protocol):
    """Fournisseur qui garde la demande en tête : on lui renvoie seulement l'erreur."""

    attempts: int

    async def correct_json(self, error: str) -> Any:
        """Nouvelle version de la dernière réponse, corrigée."""
        ...


def sees_images(provider: Provider) -> bool:
    return bool(getattr(provider, "vision", False)) and hasattr(provider, "complete_json_images")


_DROP_KEYS = {"discriminator", "default", "title"}


def to_json_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Schéma JSON du modèle, sans références ($ref) ni mots-clés mal gérés par les fournisseurs."""
    raw = model.model_json_schema()
    defs: dict[str, Any] = raw.pop("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(defs[node["$ref"].split("/")[-1]])
            out = {
                ("anyOf" if k == "oneOf" else k): walk_properties(v)
                if k == "properties"
                else walk(v)
                for k, v in node.items()
                if k not in _DROP_KEYS
            }
            if out.get("type") == "object":
                out["additionalProperties"] = False
            return out
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    def walk_properties(props: dict[str, Any]) -> dict[str, Any]:
        # Les clés de « properties » sont des noms de champs (« title », « default »...),
        # pas des mots-clés de schéma : on les garde toutes.
        return {name: walk(sub) for name, sub in props.items()}

    result: dict[str, Any] = walk(raw)
    return result


async def generate[T: BaseModel](
    provider: Provider,
    system: str,
    prompt: str,
    model: type[T],
    attempts: int = 2,
    images: Sequence[Image] = (),
    lenient: type[T] | None = None,
    wish: Callable[[T], list[str]] | None = None,
) -> T:
    """Demande au fournisseur un objet `model` ; renvoie l'erreur de validation à l'IA si besoin.

    `images` : jointes seulement si le fournisseur sait les lire (sinon ignorées).
    `lenient` : variante de `model` plus tolérante (ex. qui écarte un exercice fautif au lieu
    de tout refuser), utilisée seulement pour valider le dernier essai.
    `wish` : défauts d'une réponse valide qui méritent un essai de plus, mais pas un échec : si
    la correction échoue, la première réponse est gardée."""
    schema = to_json_schema(model)
    # Une IA qui garde la discussion en tête (l'app Claude) ne reçoit que l'erreur à corriger, et
    # a droit à plus d'essais : son travail est déjà payé par l'élève.
    chat = provider if isinstance(provider, ChatProvider) else None
    if chat is not None:
        attempts = max(attempts, chat.attempts)
    current = prompt
    last_error = ""
    kept: T | None = None
    seeing = cast(VisionProvider, provider) if images and sees_images(provider) else None
    given = current_patience()
    again = given is not None and given.again

    async def ask() -> Any:
        if chat is not None and last_error:
            return await chat.correct_json(last_error)
        if seeing is not None:
            return await seeing.complete_json_images(system, current, schema, images)
        return await provider.complete_json(system, current, schema)

    for attempt in range(1, attempts + 1):
        try:
            try:
                data = await ask()
            except AITooSlow as exc:
                if not again or kept is not None:
                    raise
                again = False
                logger.warning("Aucune réponse à temps, nouvel essai : %s", exc)
                data = await ask()
        except AIError:
            if kept is not None:
                return kept
            raise
        check = lenient if lenient is not None and attempt == attempts else model
        try:
            result = check.model_validate(data)
        except ValidationError as exc:
            last_error = str(exc)
            logger.warning("Réponse IA invalide (essai %d) : %s", attempt, last_error)
        else:
            # Un seul essai de plus pour un défaut léger.
            defects = wish(result) if wish and kept is None and attempt < attempts else []
            if not defects:
                return result
            kept, last_error = result, " ; ".join(defects)
            logger.info("Réponse IA à améliorer (essai %d) : %s", attempt, last_error)
        current = (
            f"{prompt}\n\nTa réponse précédente était invalide :\n{last_error}\n"
            f"Réponse précédente :\n{json.dumps(data, ensure_ascii=False)[:4000]}\n"
            "Corrige ces erreurs et renvoie un objet complet."
        )
    if kept is not None:
        return kept
    raise AIError(f"Réponse de l'IA invalide après {attempts} essais : {last_error}")
