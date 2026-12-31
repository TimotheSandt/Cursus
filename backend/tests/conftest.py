import itertools
import os
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai import routes as ai_routes
from app.ai.base import AIError
from app.ai.routes import get_provider
from app.auth import security
from app.auth.routes import login_attempts
from app.cards.generate import jobs as card_jobs
from app.claude_app.desk import desk
from app.config import Settings, get_settings
from app.courses import ideas, service, sources
from app.courses.jobs import jobs
from app.culture import contribute, doubles, lots, review, tagging
from app.culture.bank import bank_jobs
from app.culture.editor import editor_jobs
from app.culture.jobs import preparations
from app.db import Base, get_session, get_session_factory
from app.main import app
from app.models import User
from app.profile.jobs import jobs as profile_jobs
from app.usage import pricing
from app.workshop import service as workshops

# Clé Fernet de test (32 octets en base64 url).
TEST_SECRET_KEY = "Y2xlLWRlLXRlc3QtY2hpZmZyZW1lbnQtY3Vyc3VzLTE="
PASSWORD = "mot-de-passe-solide"

# Découpage du cours en niveaux (ici un seul : le cours par défaut est « débutant »).
OUTLINE = {
    "title": "Les circuits électriques",
    "description": "Comprendre tension, courant et résistance.",
    "levels": [
        {
            "level": "debutant",
            "title": "Premiers circuits",
            "description": "Savoir ce que sont courant, tension et résistance.",
            "notions": ["courant", "tension", "loi d'Ohm"],
        }
    ],
}

# Plan détaillé d'un niveau.
LEVEL_PLAN = {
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

# Réponses de l'IA pour créer un cours d'un niveau : découpage, puis plan du niveau.
PLAN = [OUTLINE, LEVEL_PLAN]


def outline(*levels: str) -> dict[str, Any]:
    """Découpage en une étape par niveau donné."""
    return {
        **OUTLINE,
        "levels": [
            {"level": lv, "title": f"Étape {lv}", "description": "…", "notions": ["a", "b"]}
            for lv in levels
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


def _quiz(i: int) -> dict[str, Any]:
    return {
        "type": "quiz",
        "question": f"Question {i} ?",
        "choices": ["a", "b", "c"],
        "correct_index": 0,
        "explanation": "Parce que.",
    }


# Test de module : une introduction et 5 questions notées (le minimum).
TEST = {
    "blocks": [{"type": "text", "markdown": "Ce test vérifie le module."}]
    + [_quiz(i) for i in range(5)]
}
# Examen de niveau : 10 questions (le minimum).
EXAM = {
    "blocks": [{"type": "text", "markdown": "Examen du niveau."}] + [_quiz(i) for i in range(10)]
}
# Résumé express : une fiche de rappel et 4 questions (le minimum).
# Résumé express : une leçon condensée (ici 4 questions) qui finit par la fiche de rappel.
RECAP = {
    "blocks": [{"type": "text", "markdown": "Tout le niveau en accéléré."}]
    + [_quiz(i) for i in range(4)]
    + [{"type": "text", "markdown": "- Courant : débit de charges."}]
}
# Tout le contenu d'un niveau de LEVEL_PLAN, dans l'ordre de génération.
LEVEL_CONTENT = [RECAP, LESSON, LESSON, TEST, LESSON, TEST, EXAM]


def _chapter_module(title: str, lessons: int) -> dict[str, Any]:
    return {
        "title": title,
        "objectives": [f"Savoir {title}"],
        "lessons": [{"title": f"{title} {i}", "summary": "…"} for i in range(lessons)],
    }


# Plan d'un chapitre de cours : l'essentiel (une section de 2 leçons + test), puis une
# section de détails ; son contenu, dans l'ordre : leçons et test de l'essentiel, examen,
# leçon de détails.
CHAPTER_PLAN = {
    "essentials": [_chapter_module("Essentiel", 2)],
    "details": [_chapter_module("Détails", 1)],
}
CHAPTER_CONTENT = [LESSON, LESSON, TEST, EXAM, LESSON]


class FakeProvider:
    """Fournisseur de test : renvoie des réponses préparées, dans l'ordre."""

    name = "fake"

    def __init__(self, responses: list[Any] | None = None) -> None:
        self.responses = list(responses or [])
        self.prompts: list[str] = []
        # Classements des sources (automatiques ou demandés), à part : ils se glissent entre
        # les autres appels. Sans réponse préparée, le classement échoue (sans conséquence).
        self.rankings: list[Any] = []
        self.ranking_prompts: list[str] = []

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        if system == sources.RANK_SYSTEM:
            self.ranking_prompts.append(prompt)
            if not self.rankings:
                raise AIError("plus de classement préparé")
            return self.rankings.pop(0)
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


_level_bounds = service.level_bounds


@pytest.fixture(autouse=True)
def short_courses(monkeypatch: pytest.MonkeyPatch) -> None:
    """Parcours courts pendant les tests : la plage demandée est suivie (« débutant » par
    défaut), comme pour un parcours créé avant que tous aillent des bases à l'expert. Le vrai
    comportement se teste avec `full_range`."""
    monkeypatch.setattr(service, "level_bounds", lambda _format, level, end: (level, end or level))


@pytest.fixture(autouse=True)
def no_price_download(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Un test qui démarre l'application entière (`with client`) ne relève pas les vrais tarifs :
    chaque test part des tarifs intégrés."""
    monkeypatch.setattr(get_settings(), "ai_prices_url", "")
    pricing.set_live(None)
    yield
    pricing.set_live(None)


@pytest.fixture
def full_range(short_courses: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """Parcours réels : toujours des bases au niveau expert."""
    monkeypatch.setattr(service, "level_bounds", _level_bounds)


@pytest.fixture
def fake_provider() -> FakeProvider:
    return FakeProvider()


@pytest.fixture(autouse=True)
def fast_password_hashing(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """scrypt allégé pendant les tests (le vrai coût est volontairement lent)."""
    monkeypatch.setattr(security, "_N", 2**10)
    # Pas d'attente entre deux tests de connexion (sauf test dédié).
    monkeypatch.setattr(ai_routes, "TEST_INTERVAL", 0.0)
    monkeypatch.setattr(ai_routes, "MODELS_INTERVAL", 0.0)
    login_attempts._failures.clear()
    ai_routes._last_test.clear()
    ai_routes._last_models.clear()
    ai_routes._models_cache.clear()
    jobs.clear()
    desk.clear()
    card_jobs.clear()
    profile_jobs.clear()
    preparations.clear()
    bank_jobs.clear()
    editor_jobs.clear()
    contribute.clear()
    review.current.job = None
    tagging.current.job = None
    doubles.current.job = None
    monkeypatch.setattr(lots, "PAUSE", 0.0)
    ideas.cache.clear()
    workshops.running.clear()
    yield
    login_attempts._failures.clear()
    ai_routes._last_test.clear()
    ai_routes._last_models.clear()
    ai_routes._models_cache.clear()


@pytest.fixture
def settings() -> Settings:
    return Settings(
        secret_key=TEST_SECRET_KEY,
        admin_email=None,
    )


@pytest.fixture
def anonymous_client(
    session_factory: sessionmaker[Session], settings: Settings
) -> Iterator[TestClient]:
    """Client sans compte ; l'IA réelle n'est pas remplacée."""

    def _session() -> Iterator[Session]:
        with session_factory() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    app.dependency_overrides[get_settings] = lambda: settings
    yield TestClient(app)
    app.dependency_overrides.clear()


_numbers = itertools.count(1)


def register(client: TestClient, email: str) -> TestClient:
    """Inscrit un compte, avec un pseudo quelconque."""
    body = {"email": email, "password": PASSWORD, "username": f"eleve-{next(_numbers)}"}
    response = client.post("/api/auth/register", json=body)
    assert response.status_code == 201, response.text
    return client


@pytest.fixture
def new_client(anonymous_client: TestClient) -> Callable[[str], TestClient]:
    """Fabrique un client connecté à un nouveau compte (cookies séparés)."""

    def make(email: str) -> TestClient:
        return register(TestClient(app), email)

    return make


@pytest.fixture
def before_usernames(
    session_factory: sessionmaker[Session],
) -> Callable[[TestClient], TestClient]:
    """Retire son pseudo à un compte, comme ceux créés avant qu'il soit obligatoire."""

    def forget(client: TestClient) -> TestClient:
        user_id = client.get("/api/auth/me").json()["id"]
        with session_factory() as s:
            user = s.get_one(User, user_id)
            user.username = user.username_key = None
            s.commit()
        return client

    return forget


@pytest.fixture
def client(anonymous_client: TestClient, fake_provider: FakeProvider) -> TestClient:
    """Client connecté (premier compte, donc administrateur), avec le faux fournisseur."""
    app.dependency_overrides[get_provider] = lambda: fake_provider
    return register(anonymous_client, "eleve@example.com")


def finish_course(client: TestClient, course_id: int) -> None:
    """Le compte fait sans faute toutes les étapes du parcours (pas les résumés express) :
    ce qu'il faut à l'auteur pour publier."""
    from app.courses.blocks import exercise_count

    course = client.get(f"/api/courses/{course_id}").json()
    for level in course["levels"]:
        for module in level["modules"]:
            for le in module["lessons"]:
                if le["kind"] == "recap":
                    continue
                blocks = client.get(f"/api/lessons/{le['id']}").json()["blocks"]
                total = exercise_count(blocks)
                body = {"correct": total, "total": total}
                done = client.post(f"/api/lessons/{le['id']}/progress", json=body)
                assert done.status_code == 200, done.text
