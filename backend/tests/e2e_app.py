"""Application de test de bout en bout : la vraie API, avec un faux fournisseur d'IA.

Usage (base de développement) : uv run uvicorn tests.e2e_app:app --port 8000
Ne sert qu'aux tests manuels ou automatisés de l'interface, sans clé d'IA.
"""

import asyncio
import copy
import os
from typing import Any

from app.ai.routes import get_provider
from app.main import app
from tests.conftest import EXAM, LESSON, PLAN, TEST

# Délai simulé de chaque réponse (s), pour voir le suivi de génération dans l'interface.
DELAY = float(os.environ.get("E2E_DELAY", "0"))


class ScriptedProvider:
    name = "e2e"

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        await asyncio.sleep(DELAY)
        properties = schema.get("properties", {})
        if "allowed" in properties:  # vérification avant publication
            personal = "tante" in prompt.lower()
            reason = "Ce cours porte sur une personne privée." if personal else "Sujet général."
            return {"allowed": not personal, "reason": reason}
        if "modules" in properties:
            return PLAN
        if "verdict" in properties:  # relecture d'une suggestion
            wrong = "ampère" in prompt.lower()
            return {
                "verdict": "rejected" if wrong else "accepted",
                "domain": "électricité",
                "reason": "La tension se mesure en volts." if wrong else "Bonne remarque, merci !",
                "note": "" if wrong else "Préciser le symbole Ω de l'ohm.",
                "general": True,
            }
        if "remember" in properties:  # assistant global
            return {
                "answer": "**Bilan** : tu as commencé les circuits électriques. Continue !",
                "remember": [{"kind": "preference", "text": "Aime les bilans courts"}],
            }
        if "blocks" in properties:
            if "examen final" in prompt:
                return EXAM
            if "test de fin de module" in prompt:
                return TEST
            if "version adaptée" in prompt:  # leçon adaptée : texte d'accueil changé
                blocks: list[dict[str, Any]] = copy.deepcopy(LESSON["blocks"])  # type: ignore[arg-type]
                blocks[0]["markdown"] = "Version adaptée : imagine un tuyau d'eau…"
                return {"blocks": blocks}
            return LESSON
        cited = [1] if "[S1]" in prompt else []
        return {
            "answer": "Réponse du tuteur de test" + (" (voir [S1])." if cited else "."),
            "used_sources": cited,
        }


app.dependency_overrides[get_provider] = lambda: ScriptedProvider()
