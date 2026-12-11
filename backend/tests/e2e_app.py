"""Application de test de bout en bout : la vraie API, avec un faux fournisseur d'IA.

Usage (base de développement) : uv run uvicorn tests.e2e_app:app --port 8000
Ne sert qu'aux tests manuels ou automatisés de l'interface, sans clé d'IA.
"""

from typing import Any

from app.courses.routes import get_provider
from app.main import app
from tests.conftest import LESSON, PLAN


class ScriptedProvider:
    name = "e2e"

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        properties = schema.get("properties", {})
        if "modules" in properties:
            return PLAN
        if "blocks" in properties:
            return LESSON
        cited = [1] if "[S1]" in prompt else []
        return {
            "answer": "Réponse du tuteur de test" + (" (voir [S1])." if cited else "."),
            "used_sources": cited,
        }


app.dependency_overrides[get_provider] = lambda: ScriptedProvider()
