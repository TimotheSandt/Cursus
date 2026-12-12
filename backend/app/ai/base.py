"""Interface commune aux fournisseurs d'IA."""

import json
import logging
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)


class AIError(Exception):
    """Le fournisseur n'a pas pu produire une réponse exploitable."""


class Provider(Protocol):
    name: str

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        """Renvoie un objet JSON (déjà décodé) qui doit respecter `schema`."""
        ...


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
    provider: Provider, system: str, prompt: str, model: type[T], attempts: int = 2
) -> T:
    """Demande au fournisseur un objet `model` ; renvoie l'erreur de validation à l'IA si besoin."""
    schema = to_json_schema(model)
    current = prompt
    last_error = ""
    for attempt in range(1, attempts + 1):
        data = await provider.complete_json(system, current, schema)
        try:
            return model.model_validate(data)
        except ValidationError as exc:
            last_error = str(exc)
            logger.warning("Réponse IA invalide (essai %d) : %s", attempt, last_error)
            current = (
                f"{prompt}\n\nTa réponse précédente était invalide :\n{last_error}\n"
                f"Réponse précédente :\n{json.dumps(data, ensure_ascii=False)[:4000]}\n"
                "Corrige ces erreurs et renvoie un objet complet."
            )
    raise AIError(f"Réponse de l'IA invalide après {attempts} essais : {last_error}")
