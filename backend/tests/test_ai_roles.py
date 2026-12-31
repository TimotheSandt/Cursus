"""Plusieurs connexions et modèles par fournisseur, IA par rôle (plan, leçons simples,
relecture), revue des leçons."""

import json
from collections.abc import Callable, Iterator
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.ai import routes as ai_routes
from app.ai.http import _HttpProvider
from app.ai.roles import LEVELS, AISet, level_range
from app.ai.routes import get_ai, get_provider
from app.courses.schemas import LEVEL_ORDER
from app.main import app
from app.models import AIConnection
from tests.conftest import LESSON, LEVEL_PLAN, PLAN, TEST, FakeProvider, outline


def add(client: TestClient, kind: str, **body: Any) -> int:
    """Ajoute une connexion et renvoie son id."""
    response = client.post("/api/settings/connections", json={"kind": kind, **body})
    assert response.status_code == 201, response.text
    return int(response.json()["connections"][-1]["id"])


REVIEW = {
    "verdict": "a_ameliorer",
    "summary": "Leçon claire, un exercice à revoir.",
    "issues": [
        {"severity": "moyen", "block": 3, "problem": "Distracteurs faibles.", "fix": "Ajouter…"},
        {"severity": "mineur", "block": 99, "problem": "Bloc inventé.", "fix": ""},
    ],
    "suggestions": ["Commencer par une ampoule qui grille."],
    "exercise_ideas": [
        {
            "title": "Le circuit mystère",
            "description": "Trouver la résistance.",
            "block_type": "sandbox",
        }
    ],
}


class Named(FakeProvider):
    def __init__(self, label: str, responses: list[Any] | None = None) -> None:
        super().__init__(responses)
        self.label = label


@pytest.fixture
def ai_override() -> Iterator[Callable[[AISet], None]]:
    def use(ai: AISet) -> None:
        app.dependency_overrides[get_ai] = lambda: ai

    yield use
    app.dependency_overrides.pop(get_ai, None)


def test_levels_match_course_levels() -> None:
    assert list(LEVELS) == LEVEL_ORDER


# --- Connexions et rôles -------------------------------------------------------------------


def test_connections_are_encrypted_masked_and_per_account(
    client: TestClient,
    new_client: Callable[[str], TestClient],
    session_factory: sessionmaker[Session],
) -> None:
    create = {"kind": "anthropic", "model": "claude-sonnet-5-5"}
    assert client.post("/api/settings/connections", json=create).status_code == 422  # clé
    out = client.post(
        "/api/settings/connections",
        json={**create, "label": " Clé perso ", "secret": "sk-ant-api03-abcd1234"},
    )
    data = out.json()
    conn_id = data["connections"][0]["id"]
    assert data["connections"] == [
        {
            "id": conn_id,
            "kind": "anthropic",
            "label": "Clé perso",
            "model": "claude-sonnet-5-5",
            "base_url": None,
            "secret_hint": "1234",
            "complete": True,
            "options": None,
            "models": data["connections"][0]["models"],
            "shared_by": None,
        }
    ]
    # Aucun rôle choisi : la première connexion complète sert d'IA principale.
    assert data["roles"] == {}
    assert data["active"] == {"main": "Clé perso · claude-sonnet-5-5"}
    assert data["light_max_level"] == "debutant" and data["review_auto"] is True
    assert "sk-ant-api03-abcd1234" not in out.text
    with session_factory() as s:
        secret = s.query(AIConnection).one().secret
        assert secret and "abcd1234" not in secret

    # Secret absent : inchangé ; le modèle change.
    url = f"/api/settings/connections/{conn_id}"
    data = client.put(url, json={"model": "claude-opus-5-5"}).json()
    assert data["connections"][0]["secret_hint"] == "1234"
    assert data["connections"][0]["model"] == "claude-opus-5-5"
    assert client.put(url, json={"model": "m", "secret": ""}).status_code == 422

    other = new_client("autre@example.com")
    assert other.get("/api/settings").json()["connections"] == []
    assert other.put(url, json={"model": "m"}).status_code == 404
    assert other.delete(url).status_code == 404
    assert other.post(f"{url}/test").status_code == 404

    assert client.delete(url).json()["connections"] == []
    assert client.delete(url).status_code == 404


def test_several_connections_of_one_kind_and_models_per_role(
    client: TestClient, new_client: Callable[[str], TestClient]
) -> None:
    perso = add(client, "gemini", label="Perso", model="gemini-3.5-flash", secret="k1")
    pro = add(client, "gemini", label="Pro", model="gemini-3.5-pro", secret="k2")
    roles = {
        "main": {"connection_id": pro, "model": None},
        # Même clé que l'IA principale, autre modèle.
        "light": {"connection_id": pro, "model": "gemini-3.5-flash-lite"},
        "review": {"connection_id": perso, "model": ""},
        "light_max_level": "intermediaire",
        "review_auto": False,
    }
    data = client.put("/api/settings/roles", json=roles).json()
    assert data["roles"] == {
        "main": {"connection_id": pro, "model": None},
        "light": {"connection_id": pro, "model": "gemini-3.5-flash-lite"},
        "review": {"connection_id": perso, "model": None},
    }
    assert data["active"] == {
        "main": "Pro · gemini-3.5-pro",
        "light": "Pro · gemini-3.5-flash-lite",
        "review": "Perso · gemini-3.5-flash",
    }
    assert data["light_max_level"] == "intermediaire" and data["review_auto"] is False

    # Un compte ne peut viser que ses propres connexions.
    other = new_client("autre@example.com")
    stolen = other.put("/api/settings/roles", json={"main": {"connection_id": pro}})
    assert stolen.status_code == 422
    bad_level = client.put("/api/settings/roles", json={"light_max_level": "facile"})
    assert bad_level.status_code == 422
    bad_model = client.put(
        "/api/settings/roles", json={"main": {"connection_id": pro, "model": "a b"}}
    )
    assert bad_model.status_code == 422

    # Supprimer une connexion retire les rôles qui la visaient.
    data = client.delete(f"/api/settings/connections/{pro}").json()
    assert data["roles"] == {"review": {"connection_id": perso, "model": None}}
    assert data["active"] == {
        "main": "Perso · gemini-3.5-flash",
        "review": "Perso · gemini-3.5-flash",
    }
    # Un rôle absent n'est plus utilisé.
    data = client.put("/api/settings/roles", json={"main": {"connection_id": perso}}).json()
    assert set(data["roles"]) == {"main"} and set(data["active"]) == {"main"}


def test_connections_are_limited_per_account(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ai_routes, "MAX_CONNECTIONS", 2)
    add(client, "gemini", model="g", secret="k1")
    add(client, "gemini", model="g", secret="k2")
    third = client.post(
        "/api/settings/connections", json={"kind": "gemini", "model": "g", "secret": "k3"}
    )
    assert third.status_code == 422


def test_secrets_cannot_be_saved_without_secret_key(client: TestClient, settings: Any) -> None:
    settings.secret_key = None
    assert client.get("/api/settings").json()["can_store_keys"] is False
    response = client.post(
        "/api/settings/connections", json={"kind": "gemini", "model": "g", "secret": "AIza"}
    )
    assert response.status_code == 503 and "SECRET_KEY" in response.json()["detail"]


def test_incomplete_choice_falls_back_to_a_complete_connection(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    add(client, "anthropic", model="m", secret="k1")
    gemini = add(client, "gemini", model="g", secret="k2")
    data = client.put(
        "/api/settings/roles",
        json={"main": {"connection_id": gemini}, "review": {"connection_id": gemini}},
    ).json()
    assert data["active"]["main"] == "Gemini · g"
    with session_factory() as s:  # secret devenu illisible (SECRET_KEY changée, par exemple)
        s.query(AIConnection).filter_by(kind="gemini").one().secret = "illisible"
        s.commit()
    # L'IA principale se rabat sur une connexion complète ; la revue n'est plus active.
    data = client.get("/api/settings").json()
    assert data["active"] == {"main": "Claude (clé API Anthropic) · m"}


@pytest.fixture
def http_calls() -> Iterator[list[httpx2.Request]]:
    calls: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        if request.headers.get("authorization") == "Bearer mauvaise":
            return httpx2.Response(401, json={"error": {"message": "invalid key"}})
        content = '{"reponse": "ok"}'
        return httpx2.Response(200, json={"choices": [{"message": {"content": content}}]})

    _HttpProvider.transport = httpx2.MockTransport(handle)
    yield calls
    _HttpProvider.transport = None


def test_connection_test_reports_success_and_failure(
    client: TestClient, http_calls: list[httpx2.Request]
) -> None:
    conn_id = add(client, "openai", model="gpt-6.2-sol", secret="sk-bonne")
    url = f"/api/settings/connections/{conn_id}"
    assert client.post(f"{url}/test").json() == {
        "ok": True,
        "message": "Connexion réussie avec gpt-6.2-sol.",
    }
    assert str(http_calls[0].url) == "https://api.openai.com/v1/chat/completions"
    assert http_calls[0].headers["authorization"] == "Bearer sk-bonne"
    # Un autre modèle avec la même clé (choix d'un rôle).
    other = client.post(f"{url}/test", params={"model": "gpt-6.2-mini"}).json()
    assert other["message"] == "Connexion réussie avec gpt-6.2-mini."
    assert json.loads(http_calls[1].content)["model"] == "gpt-6.2-mini"
    assert client.post(f"{url}/test", params={"model": "a b"}).status_code == 422
    client.put(url, json={"model": "gpt-6.2-sol", "secret": "mauvaise"})
    failed = client.post(f"{url}/test").json()
    assert failed["ok"] is False and "clé refusée" in failed["message"]
    assert client.post("/api/settings/connections/999/test").status_code == 404


def test_user_urls_must_be_public_https(
    anonymous_client: TestClient, new_client: Callable[[str], TestClient]
) -> None:
    admin = new_client("admin@example.com")
    user = new_client("eleve@example.com")
    url = "/api/settings/connections"
    ollama = {"kind": "ollama", "model": "qwen3"}
    assert user.post(url, json=ollama).status_code == 422  # adresse requise
    http = user.post(url, json={**ollama, "base_url": "http://mon-tunnel.example"})
    assert http.status_code == 422 and "https" in http.json()["detail"]
    creds = user.post(url, json={**ollama, "base_url": "https://a:b@x.example"})
    assert creds.status_code == 422
    # Adresse en https mais qui pointe vers la machine : refusée au moment de l'appel.
    conn_id = add(user, "ollama", model="qwen3", base_url="https://127.0.0.1:11434")
    result = user.post(f"{url}/{conn_id}/test").json()
    assert result["ok"] is False and "privé" in result["message"]
    # Même contrôle quand on modifie l'adresse.
    changed = user.put(f"{url}/{conn_id}", json={"model": "q", "base_url": "http://x.example"})
    assert changed.status_code == 422
    # L'administrateur peut viser son propre réseau.
    saved = admin.post(url, json={**ollama, "base_url": "http://192.168.1.20:11434/"})
    assert saved.json()["connections"][0]["base_url"] == "http://192.168.1.20:11434"


def test_subscription_cannot_be_used_once_no_longer_admin(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    from app.models import User

    add(client, "claude_subscription", model="claude-sonnet-5-5", secret="sk-ant-oat01-x")
    with session_factory() as s:
        s.query(User).one().is_admin = False
        s.commit()
    data = client.get("/api/settings").json()
    assert data["connections"] == [] and data["active"] == {}


# --- IA par rôle pendant la génération ------------------------------------------------------


def _create(client: TestClient, **body: Any) -> dict[str, Any]:
    response = client.post("/api/courses", json={"topic": "électricité", **body})
    assert response.status_code == 201, response.text
    data: dict[str, Any] = client.get(f"/api/courses/{response.json()['id']}").json()
    return data


def _lessons(course: dict[str, Any]) -> list[dict[str, Any]]:
    """Leçons ordinaires du cours (sans résumé express, tests ni examen)."""
    return [
        lesson
        for level in course["levels"]
        for module in level["modules"]
        for lesson in module["lessons"]
        if lesson["kind"] == "lesson"
    ]


def test_plan_by_main_simple_lessons_by_light_ai(
    client: TestClient, ai_override: Callable[[AISet], None]
) -> None:
    # Découpage et plans des deux niveaux : toujours l'IA principale.
    main = Named(
        "Principale · gros", [outline("debutant", "intermediaire"), LEVEL_PLAN, LEVEL_PLAN]
    )
    light = Named("Économique · petit", [])
    ai_override(AISet(main=main, light=light, light_levels=frozenset({"debutant"})))
    course = _create(client, level="debutant", level_end="intermediaire")
    assert not main.responses and not light.prompts
    by_level = {lv["level"]: lv for lv in course["levels"]}

    def first(level: str, kind: str) -> int:
        lessons = [le for m in by_level[level]["modules"] for le in m["lessons"]]
        return int(next(le["id"] for le in lessons if le["kind"] == kind))

    light.responses += [LESSON, TEST]
    main.responses += [LESSON]
    for lesson_id, writer in [
        (first("debutant", "lesson"), "Économique · petit"),
        (first("debutant", "test"), "Économique · petit"),
        (first("intermediaire", "lesson"), "Principale · gros"),
    ]:
        client.post(f"/api/lessons/{lesson_id}/generate")
        assert client.get(f"/api/lessons/{lesson_id}").json()["generated_by"] == writer
    assert not light.responses and not main.responses


def test_exam_is_always_written_by_main_ai() -> None:
    main, light = FakeProvider(), FakeProvider()
    ai = AISet(main=main, light=light, light_levels=frozenset(LEVELS))
    assert ai.writer("exam", "debutant") is main
    assert ai.writer("test", "debutant") is light
    assert AISet(main=main).writer("lesson", "debutant") is main


# --- Relecture -----------------------------------------------------------------------------


def test_lessons_are_reviewed_after_generation_and_review_is_private(
    client: TestClient,
    ai_override: Callable[[AISet], None],
    new_client: Callable[[str], TestClient],
) -> None:
    main = Named("Principale · m", [*PLAN, LESSON])
    reviewer = Named("Revue · r", [REVIEW])
    ai_override(AISet(main=main, review=reviewer, review_auto=True, review_scope="lecon"))
    lesson_id = _lessons(_create(client))[0]["id"]
    client.post(f"/api/lessons/{lesson_id}/generate")
    got = client.get(f"/api/lessons/{lesson_id}").json()
    assert got["reviewed_by"] == "Revue · r" and got["reviewing"] is False
    assert got["review"]["verdict"] == "a_ameliorer"
    issues = got["review"]["issues"]
    assert [i["block"] for i in issues] == [3, None]  # numéro inventé rattaché à la leçon
    # Le relecteur voit les blocs numérotés.
    assert '[1] {"type": "text"' in reviewer.prompts[0]

    # Un lecteur ne voit pas la relecture.
    course_id = got["course_id"]
    token = client.post(f"/api/courses/{course_id}/sharing/link").json()["link_token"]
    reader = new_client("ami@example.com")
    reader.post(f"/api/shared/{token}")
    seen = reader.get(f"/api/lessons/{lesson_id}").json()
    assert seen["review"] is None and seen["reviewed_by"] is None
    assert reader.post(f"/api/lessons/{lesson_id}/review").status_code == 403


def test_review_on_demand_and_rewrite_with_review(
    client: TestClient, ai_override: Callable[[AISet], None]
) -> None:
    main = Named("Principale · m", [*PLAN, LESSON, LESSON])
    reviewer = Named("Revue · r", [{"oops": 1}, {"oops": 2}, REVIEW])
    ai_override(AISet(main=main, review=None))
    lesson_id = _lessons(_create(client))[0]["id"]
    url = f"/api/lessons/{lesson_id}"
    assert client.post(f"{url}/review").status_code == 409  # pas encore écrite
    client.post(f"{url}/generate")
    no_reviewer = client.post(f"{url}/review")
    assert no_reviewer.status_code == 422 and "Réglages" in no_reviewer.json()["detail"]
    assert client.post(f"{url}/generate", params={"apply_review": True}).status_code == 409

    ai_override(AISet(main=main, review=reviewer, review_auto=False))
    # Réponse invalide deux fois : l'erreur est notée, la leçon reste intacte.
    assert client.post(f"{url}/review").status_code == 202
    got = client.get(url).json()
    assert got["review"] is None and "invalide" in got["review_error"]
    assert got["blocks"] is not None
    assert client.post(f"{url}/review").status_code == 202
    got = client.get(url).json()
    assert got["review"]["summary"] == REVIEW["summary"] and got["review_error"] is None

    # Réécriture qui tient compte de la relecture ; l'ancienne relecture disparaît.
    assert client.post(f"{url}/generate", params={"apply_review": True}).status_code == 202
    assert "Distracteurs faibles." in main.prompts[-1]
    assert "Le circuit mystère" in main.prompts[-1]
    got = client.get(url).json()
    assert got["review"] is None and got["reviewed_by"] is None


def test_review_failure_does_not_fail_generation(
    client: TestClient, ai_override: Callable[[AISet], None]
) -> None:
    main = Named("Principale · m", [*PLAN, LESSON])
    ai_override(AISet(main=main, review=FakeProvider([]), review_auto=True, review_scope="lecon"))
    lesson_id = _lessons(_create(client))[0]["id"]
    client.post(f"/api/lessons/{lesson_id}/generate")
    got = client.get(f"/api/lessons/{lesson_id}").json()
    assert got["blocks"] is not None and got["generation_error"] is None
    assert got["review"] is None and got["review_error"] == "plus de réponse préparée"


def test_review_marks_are_counted() -> None:
    from app.courses.jobs import Jobs

    jobs = Jobs()
    jobs.start_review(1)  # bouton « Faire relire »
    jobs.start_review(1)  # relecture automatique
    jobs.end_review(1)
    assert jobs.review_running(1)
    jobs.end_review(1)
    assert not jobs.review_running(1)


def test_account_ai_is_built_once_per_request(
    client: TestClient, fake_provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_provider.responses.extend(PLAN)
    lesson_id = _lessons(_create(client))[0]["id"]
    add(client, "gemini", model="g", secret="k")
    app.dependency_overrides.pop(get_provider)  # vraie IA du compte, sans appel réseau ici
    calls: list[int] = []
    real = ai_routes._ai_set

    def counted(*args: Any) -> Any:
        calls.append(1)
        return real(*args)

    monkeypatch.setattr(ai_routes, "_ai_set", counted)
    # IA principale et IA par rôle résolues (puis 409 : leçon pas encore écrite).
    assert client.post(f"/api/lessons/{lesson_id}/review").status_code == 409
    assert len(calls) == 1


def test_broken_secondary_ai_does_not_block_main_ai(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    session_factory: sessionmaker[Session],
    settings: Any,
) -> None:
    from app.ai import registry
    from app.ai.base import AIError as Error
    from app.models import User

    main_id = add(client, "anthropic", model="m", secret="k1")
    review_id = add(client, "openai", model="o", secret="k2")
    client.put(
        "/api/settings/roles",
        json={"main": {"connection_id": main_id}, "review": {"connection_id": review_id}},
    )
    real = registry.build_provider

    def build(conn: Any, is_admin: bool) -> Any:
        if conn.kind == "openai":
            raise Error("OpenAI : configuration cassée")
        return real(conn, is_admin)

    monkeypatch.setattr(ai_routes, "build_provider", build)
    app.dependency_overrides.pop(get_provider)
    with session_factory() as session:
        user = session.query(User).one()
        ai = ai_routes._ai_set(session, settings, user)
        session.rollback()  # pas de transaction laissée ouverte (PostgreSQL : drop_all bloqué)
    assert ai is not None and ai.review is None
    assert ai_routes.get_provider(ai) is ai.main
    # Réglages : la revue n'est pas affichée comme active, la cause est donnée.
    data = client.get("/api/settings").json()
    assert set(data["active"]) == {"main"}
    assert data["errors"] == {"review": "OpenAI : configuration cassée"}


def test_broken_main_ai_is_reported_not_replaced(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """IA principale choisie mais inutilisable : erreur claire, pas de repli silencieux sur
    une autre IA que l'utilisateur n'a pas choisie."""
    from app.ai.base import AIError as Error

    add(client, "anthropic", model="m", secret="k1")
    broken = add(client, "openai", model="o", secret="k2")
    client.put("/api/settings/roles", json={"main": {"connection_id": broken}})

    def build(conn: Any, is_admin: bool) -> Any:
        if conn.kind == "openai":
            raise Error("OpenAI : configuration cassée")
        return FakeProvider()

    monkeypatch.setattr(ai_routes, "build_provider", build)
    app.dependency_overrides.pop(get_provider)
    data = client.get("/api/settings").json()
    assert "main" not in data["active"]
    assert data["errors"] == {"main": "OpenAI : configuration cassée"}
    response = client.post("/api/courses", json={"topic": "électricité"})
    assert response.status_code == 503
    assert response.json()["detail"] == "OpenAI : configuration cassée"


# --- IA économique : plage de niveaux et délégation -----------------------------------------


def test_light_range_delegation_and_iterations_are_saved(client: TestClient) -> None:
    main_id = add(client, "anthropic", model="m", secret="k1")
    roles: dict[str, Any] = {"main": {"connection_id": main_id}}
    data = client.get("/api/settings").json()
    assert (data["light_min_level"], data["light_max_level"]) == ("debutant", "debutant")
    assert data["light_auto"] is True and data["review_iterations"] == 1
    saved = client.put(
        "/api/settings/roles",
        json={
            **roles,
            "light_min_level": "intermediaire",
            "light_max_level": "avance",
            "light_auto": False,
            "review_iterations": 3,
        },
    ).json()
    assert (saved["light_min_level"], saved["light_max_level"]) == ("intermediaire", "avance")
    assert saved["light_auto"] is False and saved["review_iterations"] == 3
    backwards = {**roles, "light_min_level": "avance", "light_max_level": "debutant"}
    assert client.put("/api/settings/roles", json=backwards).status_code == 422
    too_many = {**roles, "review_iterations": 6}
    assert client.put("/api/settings/roles", json=too_many).status_code == 422


def test_main_ai_may_delegate_simple_modules_but_never_expert() -> None:
    main, light = FakeProvider(), FakeProvider()
    ai = AISet(main=main, light=light, light_levels=level_range("debutant", "debutant"))
    assert ai.writer("lesson", "avance", simple=True) is main  # délégation désactivée
    ai = AISet(
        main=main, light=light, light_levels=level_range("debutant", "debutant"), light_auto=True
    )
    assert ai.writer("lesson", "debutant") is light  # dans la plage
    assert ai.writer("lesson", "avance") is main
    assert ai.writer("lesson", "avance", simple=True) is light  # jugé simple
    assert ai.writer("lesson", "expert", simple=True) is main  # jamais d'office à l'expert
    assert ai.writer("exam", "avance", simple=True) is main
    # L'utilisateur peut mettre l'expert dans la plage.
    everything = AISet(main=main, light=light, light_levels=level_range("debutant", "expert"))
    assert everything.writer("lesson", "expert") is light
    assert level_range("avance", "intermediaire") == frozenset()


def test_modules_judged_simple_by_main_ai_go_to_light_ai(
    client: TestClient, ai_override: Callable[[AISet], None]
) -> None:
    plan = json.loads(json.dumps(LEVEL_PLAN))
    plan["modules"][0]["simple"] = True
    main = Named("Principale · gros", [outline("avance"), plan])
    light = Named("Économique · petit", [LESSON])
    ai_override(AISet(main=main, light=light, light_auto=True))
    course = _create(client, level="avance")
    assert [m["title"] for m in course["levels"][0]["modules"] if m["kind"] == "module"]
    simple_lesson, hard_lesson = _lessons(course)[0], _lessons(course)[-1]
    client.post(f"/api/lessons/{simple_lesson['id']}/generate")
    got = client.get(f"/api/lessons/{simple_lesson['id']}").json()
    assert got["generated_by"] == "Économique · petit"
    main.responses.append(LESSON)
    client.post(f"/api/lessons/{hard_lesson['id']}/generate")
    assert client.get(f"/api/lessons/{hard_lesson['id']}").json()["generated_by"] == (
        "Principale · gros"
    )


# --- Boucle relecture → corrections ----------------------------------------------------------


def test_review_report_goes_back_to_the_writer_until_satisfied(
    client: TestClient, ai_override: Callable[[AISet], None]
) -> None:
    good = {**REVIEW, "verdict": "bon", "issues": []}
    main = Named("Principale · m", [*PLAN, LESSON, LESSON, LESSON])
    reviewer = Named("Revue · r", [REVIEW, REVIEW, good])
    ai_override(
        AISet(
            main=main, review=reviewer, review_auto=True, review_iterations=3, review_scope="lecon"
        )
    )
    lesson_id = _lessons(_create(client))[0]["id"]
    client.post(f"/api/lessons/{lesson_id}/generate")
    got = client.get(f"/api/lessons/{lesson_id}").json()
    # Deux réécritures par l'IA qui a écrit, puis le relecteur est satisfait.
    assert got["review_rewrites"] == 2 and got["review"]["verdict"] == "bon"
    assert not reviewer.responses and not main.responses
    rewrite = main.prompts[-1]
    assert "Distracteurs faibles." in rewrite and "Version relue" in rewrite
    assert "ignore" in rewrite  # l'IA garde la main sur les remarques


def test_review_iterations_limit_and_zero_means_review_only(
    client: TestClient, ai_override: Callable[[AISet], None]
) -> None:
    main = Named("Principale · m", [*PLAN, LESSON, LESSON])
    reviewer = Named("Revue · r", [REVIEW, REVIEW])
    ai_override(
        AISet(
            main=main, review=reviewer, review_auto=True, review_iterations=1, review_scope="lecon"
        )
    )
    lesson_id = _lessons(_create(client))[0]["id"]
    client.post(f"/api/lessons/{lesson_id}/generate")
    got = client.get(f"/api/lessons/{lesson_id}").json()
    assert got["review_rewrites"] == 1 and got["review"]["verdict"] == "a_ameliorer"
    assert not main.responses and not reviewer.responses

    # 0 tour : relecture seule, à la demande.
    reviewer.responses.append(REVIEW)
    ai_override(AISet(main=main, review=reviewer, review_iterations=0))
    assert client.post(f"/api/lessons/{lesson_id}/review").status_code == 202
    assert client.get(f"/api/lessons/{lesson_id}").json()["review_rewrites"] == 1


def test_failed_rewrite_keeps_reviewed_lesson(
    client: TestClient, ai_override: Callable[[AISet], None]
) -> None:
    main = Named("Principale · m", [*PLAN, LESSON])  # plus de réponse pour la réécriture
    reviewer = Named("Revue · r", [REVIEW])
    ai_override(
        AISet(
            main=main, review=reviewer, review_auto=True, review_iterations=2, review_scope="lecon"
        )
    )
    lesson_id = _lessons(_create(client))[0]["id"]
    client.post(f"/api/lessons/{lesson_id}/generate")
    got = client.get(f"/api/lessons/{lesson_id}").json()
    assert got["blocks"] is not None and got["generation_error"] is None
    assert got["review"]["verdict"] == "a_ameliorer" and got["review_rewrites"] == 0
    assert "Réécriture après relecture impossible" in got["review_error"]


# --- Paramètres avancés d'un cours -----------------------------------------------------------


def test_course_options_override_account_ais(
    client: TestClient,
    ai_override: Callable[[AISet], None],
    monkeypatch: pytest.MonkeyPatch,
    session_factory: sessionmaker[Session],
) -> None:
    from app.models import Course

    other = add(client, "openai", label="Rapide", model="o-mini", secret="k")
    built: dict[str, Named] = {}

    def build(conn: Any, is_admin: bool) -> Any:
        provider = built.setdefault(conn.model, Named(conn.model, []))
        return provider

    monkeypatch.setattr(ai_routes, "build_provider", build)
    main = Named("Principale · m", [*PLAN])
    account_light = Named("Économique · compte", [])
    reviewer = Named("Revue · r", [])
    ai_override(
        AISet(
            main=main,
            light=account_light,
            review=reviewer,
            light_levels=frozenset({"debutant"}),
            review_auto=True,
        )
    )
    options = {
        "light": {"connection_id": other, "model": "o-nano"},
        "use_review": False,
        "review_iterations": 4,
    }
    course = _create(client, ai_options=options)
    with session_factory() as session:
        stored = session.get(Course, course["id"])
        assert stored is not None and stored.ai_options == options
    built["o-nano"].responses.append(LESSON)
    lesson_id = _lessons(course)[0]["id"]
    client.post(f"/api/lessons/{lesson_id}/generate")
    got = client.get(f"/api/lessons/{lesson_id}").json()
    assert got["generated_by"] == "Rapide · o-nano"  # IA économique du cours
    assert got["review"] is None and not reviewer.prompts  # relecture coupée pour ce cours
    assert not account_light.prompts
    no_reviewer = client.post(f"/api/lessons/{lesson_id}/review")
    assert no_reviewer.status_code == 422

    # Sans IA économique pour ce cours : tout par l'IA principale.
    main.responses += [*PLAN, LESSON]
    course = _create(client, ai_options={"use_light": False})
    lesson_id = _lessons(course)[0]["id"]
    client.post(f"/api/lessons/{lesson_id}/generate")
    assert client.get(f"/api/lessons/{lesson_id}").json()["generated_by"] == "Principale · m"


def test_course_options_only_accept_own_connections_and_valid_values(
    client: TestClient,
    new_client: Callable[[str], TestClient],
    fake_provider: FakeProvider,
) -> None:
    other_client = new_client("autre@exemple.fr")
    foreign = add(other_client, "gemini", model="g", secret="k")
    fake_provider.responses.extend(PLAN)
    refused = client.post(
        "/api/courses",
        json={"topic": "électricité", "ai_options": {"main": {"connection_id": foreign}}},
    )
    assert refused.status_code == 422
    for bad in (
        {"review_iterations": 9},
        {"light_min_level": "expert", "light_max_level": "debutant"},
    ):
        response = client.post("/api/courses", json={"topic": "électricité", "ai_options": bad})
        assert response.status_code == 422
    assert fake_provider.responses == PLAN  # aucun cours créé


def test_course_options_apply_levels_and_flags() -> None:
    from types import SimpleNamespace

    main, light = FakeProvider(), FakeProvider()
    base = AISet(main=main, light=light, light_levels=frozenset({"debutant"}), light_auto=True)
    user: Any = SimpleNamespace(id=1, is_admin=False)
    session: Any = None
    ai = ai_routes.course_ai(
        base,
        {"light_max_level": "avance", "light_auto": False, "review_iterations": 2},
        session,
        None,  # type: ignore[arg-type]
        user,
    )
    assert ai.light_levels == level_range("debutant", "avance")
    assert ai.light_auto is False and ai.review_iterations == 2 and ai.light is light
    assert ai_routes.course_ai(base, None, session, None, user) is base  # type: ignore[arg-type]


def test_public_course_lessons_are_reviewed_but_never_rewritten(
    client: TestClient,
    ai_override: Callable[[AISet], None],
    session_factory: sessionmaker[Session],
) -> None:
    from app.models import Course

    main = Named("Principale · m", [*PLAN, LESSON])
    reviewer = Named("Revue · r", [REVIEW])
    ai_override(AISet(main=main, review=reviewer, review_iterations=3))
    course = _create(client)
    main.responses.append(LESSON)  # réécriture possible : elle ne doit pas avoir lieu
    lesson_id = _lessons(course)[0]["id"]
    client.post(f"/api/lessons/{lesson_id}/generate")
    assert len(main.responses) == 1
    with session_factory() as session:
        stored = session.get(Course, course["id"])
        assert stored is not None
        stored.visibility = "public"
        session.commit()
    before = client.get(f"/api/lessons/{lesson_id}").json()["blocks"]
    assert client.post(f"/api/lessons/{lesson_id}/review").status_code == 202
    got = client.get(f"/api/lessons/{lesson_id}").json()
    assert got["review"]["verdict"] == "a_ameliorer" and got["review_rewrites"] == 0
    assert got["blocks"] == before and got["review_error"] is None
    assert len(main.responses) == 1


def test_broken_course_main_ai_is_reported_at_creation(
    client: TestClient,
    ai_override: Callable[[AISet], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.ai.base import AIError as Error

    broken = add(client, "openai", model="o", secret="k")

    def build(conn: Any, is_admin: bool) -> Any:
        raise Error("OpenAI : configuration cassée")

    monkeypatch.setattr(ai_routes, "build_provider", build)
    ai_override(AISet(main=Named("Principale · m", [])))
    response = client.post(
        "/api/courses",
        json={"topic": "électricité", "ai_options": {"main": {"connection_id": broken}}},
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "OpenAI : configuration cassée"


def test_only_major_rewrites_mark_the_lesson_updated() -> None:
    from app.courses.service import is_major_rewrite

    assert is_major_rewrite(None, None)  # réécrite de zéro
    assert is_major_rewrite({**REVIEW, "verdict": "a_reecrire"}, "remarques")
    grave = {**REVIEW, "issues": [{"severity": "grave", "problem": "Faux."}]}
    assert is_major_rewrite(grave, "remarques")
    assert not is_major_rewrite(REVIEW, "remarques")  # retouches (moyen, mineur)


def test_small_review_fixes_keep_lesson_done_without_update_mark(
    client: TestClient, ai_override: Callable[[AISet], None]
) -> None:
    main = Named("Principale · m", [*PLAN, LESSON, LESSON])
    reviewer = Named("Revue · r", [REVIEW])
    ai_override(AISet(main=main, review=reviewer, review_iterations=0))
    lesson_id = _lessons(_create(client))[0]["id"]
    client.post(f"/api/lessons/{lesson_id}/generate")
    client.post(f"/api/lessons/{lesson_id}/progress", json={"correct": 1, "total": 1})
    client.post(f"/api/lessons/{lesson_id}/review")
    client.post(f"/api/lessons/{lesson_id}/generate", params={"apply_review": True})
    got = client.get(f"/api/lessons/{lesson_id}").json()
    assert got["completed"] is True and got["updated"] is False and not main.responses


# --- Modèles proposés -----------------------------------------------------------------------


def test_known_models_are_offered_for_each_provider(client: TestClient) -> None:
    kinds = {k["name"]: k for k in client.get("/api/settings").json()["kinds"]}
    assert "claude-sonnet-5-5" in kinds["anthropic"]["models"]
    assert "gpt-6.2-sol" in kinds["openai"]["models"]
    assert kinds["ollama"]["models"] == []  # modèles installés : seulement via le fournisseur


def test_provider_model_list_is_read_with_the_connection_key(
    client: TestClient,
    new_client: Callable[[str], TestClient],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        if request.headers.get("authorization") == "Bearer mauvaise":
            return httpx2.Response(401, json={"error": {"message": "invalid key"}})
        data = [{"id": "gpt-6.2-sol"}, {"id": "gpt-6-luna"}, {"id": "a b"}, {"oops": 1}]
        return httpx2.Response(200, json={"object": "list", "data": data})

    monkeypatch.setattr(_HttpProvider, "transport", httpx2.MockTransport(handle))
    conn_id = add(client, "openai", model="gpt-6.2-sol", secret="sk-bonne")
    url = f"/api/settings/connections/{conn_id}/models"
    listed = client.get(url).json()
    assert (listed["models"], listed["error"]) == (["gpt-6-luna", "gpt-6.2-sol"], None)
    assert str(calls[0].url) == "https://api.openai.com/v1/models"
    assert calls[0].method == "GET" and calls[0].headers["authorization"] == "Bearer sk-bonne"

    client.put(f"/api/settings/connections/{conn_id}", json={"model": "m", "secret": "mauvaise"})
    failed = client.get(url).json()
    assert failed["models"] == [] and "clé refusée" in failed["error"]
    # Connexion d'un autre compte : introuvable.
    assert new_client("autre@exemple.fr").get(url).status_code == 404


def test_model_list_requests_are_spaced(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ai_routes, "MODELS_INTERVAL", 60.0)
    monkeypatch.setattr(
        _HttpProvider,
        "transport",
        httpx2.MockTransport(lambda r: httpx2.Response(200, json={"data": []})),
    )
    url = f"/api/settings/connections/{add(client, 'openai', model='m', secret='k')}/models"
    assert client.get(url).status_code == 200
    assert client.get(url).status_code == 200  # déjà lue : pas de nouvel appel
    assert client.get(f"{url}?refresh=true").status_code == 429


def test_ollama_and_anthropic_model_lists(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio

    from app.ai.base import AIError
    from app.ai.claude import ClaudeProvider
    from app.ai.http import OllamaProvider

    def ollama(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/api/tags"
        return httpx2.Response(200, json={"models": [{"name": "llama4:8b"}, {"name": "qwen3"}]})

    monkeypatch.setattr(_HttpProvider, "transport", httpx2.MockTransport(ollama))
    local = OllamaProvider("http://localhost:11434/v1", "m", None, public_only=False)
    assert asyncio.run(local.list_models()) == ["llama4:8b", "qwen3"]

    def anthropic(request: httpx2.Request) -> httpx2.Response:
        assert request.headers["x-api-key"] == "sk-ant"
        return httpx2.Response(200, json={"data": [{"id": "claude-opus-5-5"}]})

    monkeypatch.setattr(ClaudeProvider, "transport", httpx2.MockTransport(anthropic))
    assert asyncio.run(ClaudeProvider("m", api_key="sk-ant").list_models()) == ["claude-opus-5-5"]
    subscription = ClaudeProvider("m", oauth_token="tok")
    with pytest.raises(AIError, match="abonnement"):
        asyncio.run(subscription.list_models())
