"""Application de test de bout en bout : la vraie API, avec un faux fournisseur d'IA.

Usage (base de développement) : uv run uvicorn tests.e2e_app:app --port 8000
Ne sert qu'aux tests manuels ou automatisés de l'interface, sans clé d'IA.
"""

import asyncio
import os
from typing import Any

from app.ai.roles import AISet
from app.ai.routes import get_ai, get_provider
from app.main import app
from tests.conftest import EXAM, LESSON, PLAN, TEST

# Délai simulé de chaque réponse (s), pour voir le suivi de génération dans l'interface.
DELAY = float(os.environ.get("E2E_DELAY", "0"))


class ScriptedProvider:
    name = "e2e"

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        await asyncio.sleep(DELAY)
        properties = schema.get("properties", {})
        if "verdict" in properties:  # relecture
            return {
                "verdict": "a_ameliorer",
                "summary": "Leçon claire ; le quiz final peut être plus exigeant.",
                "issues": [
                    {
                        "severity": "moyen",
                        "block": 3,
                        "problem": "Les distracteurs du quiz sont trop faciles.",
                        "fix": "Proposer « Watt » et « Coulomb ».",
                    }
                ],
                "suggestions": ["Ouvrir sur une ampoule qui grille : pourquoi ?"],
                "exercise_ideas": [
                    {
                        "title": "Le circuit mystère",
                        "description": "Retrouver la résistance cachée à partir de mesures.",
                        "block_type": "sandbox",
                    }
                ],
            }
        if "allowed" in properties:  # vérification avant publication
            personal = "tante" in prompt.lower()
            reason = "Ce cours porte sur une personne privée." if personal else "Sujet général."
            return {"allowed": not personal, "reason": reason}
        if "modules" in properties:
            return PLAN
        if "blocks" in properties:
            if "examen final" in prompt:
                return EXAM
            if "test de fin de module" in prompt:
                return TEST
            return LESSON
        cited = [1] if "[S1]" in prompt else []
        return {
            "answer": "Réponse du tuteur de test" + (" (voir [S1])." if cited else "."),
            "used_sources": cited,
        }


app.dependency_overrides[get_provider] = lambda: ScriptedProvider()
# IA de revue scriptée, relecture à la demande (bouton « Faire relire »).
app.dependency_overrides[get_ai] = lambda: AISet(
    main=ScriptedProvider(), review=ScriptedProvider(), review_auto=False
)
