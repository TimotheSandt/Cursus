import os
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.base import AIError
from app.config import Settings, get_settings
from app.courses.routes import get_provider
from app.db import Base, get_session
from app.main import app

PLAN = {
    "title": "Les circuits électriques",
    "description": "Comprendre tension, courant et résistance.",
    "modules": [
        {
            "title": "Les bases",
            "objectives": ["Savoir ce qu'est un courant"],
            "lessons": [
                {"title": "Le courant", "summary": "Des charges qui bougent."},
                {"title": "La tension", "summary": "Une différence de potentiel."},
            ],
        },
        {
            "title": "La loi d'Ohm",
            "objectives": ["Calculer U = RI"],
            "lessons": [{"title": "U = RI", "summary": "Relier tension et courant."}],
        },
    ],
}

LESSON = {
    "blocks": [
        {"type": "text", "markdown": "Pourquoi une ampoule s'allume-t-elle ?"},
        {
            "type": "function_plot",
            "title": "Loi d'Ohm",
            "curves": [{"expr": "R*x", "label": "U"}],
            "x_min": 0,
            "x_max": 10,
            "y_min": None,
            "y_max": None,
            "params": [
                {"name": "R", "label": "Résistance", "min": 1, "max": 100, "step": 1, "default": 10}
            ],
            "caption": "Plus R est grand, plus la pente est forte.",
        },
        {
            "type": "quiz",
            "question": "Unité de la résistance ?",
            "choices": ["Volt", "Ohm", "Ampère"],
            "correct_index": 1,
            "explanation": "La résistance se mesure en ohms.",
        },
    ]
}


class FakeProvider:
    """Fournisseur de test : renvoie des réponses préparées, dans l'ordre."""

    name = "fake"

    def __init__(self, responses: list[Any] | None = None) -> None:
        self.responses = list(responses or [])
        self.prompts: list[str] = []

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        self.prompts.append(prompt)
        if not self.responses:
            raise AIError("plus de réponse préparée")
        return self.responses.pop(0)


@pytest.fixture
def session_factory() -> Iterator[sessionmaker[Session]]:
    url = os.environ.get("TEST_DATABASE_URL", "sqlite://")
    kwargs: dict[str, Any] = (
        {"connect_args": {"check_same_thread": False}, "poolclass": StaticPool}
        if url.startswith("sqlite")
        else {}
    )
    engine = create_engine(url, **kwargs)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, expire_on_commit=False)
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def fake_provider() -> FakeProvider:
    return FakeProvider()


@pytest.fixture
def client(
    session_factory: sessionmaker[Session], fake_provider: FakeProvider
) -> Iterator[TestClient]:
    def _session() -> Iterator[Session]:
        with session_factory() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[get_provider] = lambda: fake_provider
    app.dependency_overrides[get_settings] = lambda: Settings(
        claude_code_oauth_token=None, gemini_api_key="cle-de-test"
    )
    yield TestClient(app)
    app.dependency_overrides.clear()
