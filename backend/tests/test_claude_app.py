"""Connecteur Claude (CLA-*) : autorisation OAuth, outils MCP, et écriture d'un cours depuis
l'app Claude de l'élève, avec les mêmes contrôles et la même relecture qu'au serveur."""

import asyncio
import base64
import hashlib
import json
import re
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.ai.roles import AISet
from app.claude_app import oauth, tools
from app.claude_app.desk import LEFT, desk
from app.courses import jobs, service
from app.main import app
from app.models import ClaudeGrant, Course, Lesson
from tests.conftest import (
    CHAPTER_PLAN,
    EXAM,
    LESSON,
    LEVEL_PLAN,
    OUTLINE,
    RECAP,
    TEST,
    FakeProvider,
    outline,
    register,
)
from tests.test_course_format import _chapters

CALLBACK = "https://claude.ai/api/mcp/auth_callback"
VERIFIER = "v" * 64
CHALLENGE = (
    base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()
)
MCP_URL = "http://localhost:3000/api/mcp"

GOOD = {
    "verdict": "bon",
    "summary": "Rien à redire.",
    "issues": [],
    "suggestions": [],
    "exercise_ideas": [],
}
BAD = {
    **GOOD,
    "verdict": "a_ameliorer",
    "summary": "Une erreur.",
    "issues": [{"severity": "grave", "block": 1, "problem": "Volt au lieu d'ohm.", "fix": "Ohm."}],
}
BRIEF = re.compile(r"^CONSIGNE ([0-9a-f]{8}) · ([^·]+) · (.*)$", re.M)


@pytest.fixture(autouse=True)
def short_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tools, "WAIT", 5.0)
    oauth._codes.clear()


@pytest.fixture
def web(anonymous_client: TestClient) -> Iterator[TestClient]:
    """Élève connecté, sans aucune IA. Une seule boucle asyncio pour toutes les requêtes : une
    écriture vit entre deux appels de Claude, comme sur le serveur."""
    with anonymous_client as client:
        yield register(client, "eleve@example.com")


def ask_access(client: TestClient, **changes: Any) -> Any:
    body = {
        "response_type": "code",
        "client_id": "claude",
        "redirect_uri": CALLBACK,
        "code_challenge": CHALLENGE,
        "code_challenge_method": "S256",
        "state": "abc",
        "resource": MCP_URL,
        **changes,
    }
    return client.post("/api/oauth/authorize", json=body)


def code_of(response: Any) -> str:
    assert response.status_code == 200, response.text
    url = urlsplit(response.json()["redirect_to"])
    query = parse_qs(url.query)
    assert query["state"] == ["abc"]
    code: str = query["code"][0]
    return code


def exchange(client: TestClient, code: str, **changes: str) -> Any:
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "code_verifier": VERIFIER,
        "redirect_uri": CALLBACK,
        "client_id": "claude",
        **changes,
    }
    return client.post("/api/oauth/token", data=form)


class Claude:
    """L'app Claude vue du connecteur : un jeton et des appels d'outils, jamais de cookie."""

    def __init__(self, site: TestClient, token: str) -> None:
        self.site, self.token = site, token

    def rpc(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        response = self.site.post(
            "/api/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
            headers={
                "Authorization": f"Bearer {self.token}",
                "Cookie": "",
                "Origin": "https://claude.ai",
            },
        )
        assert response.status_code == 200, response.text
        data: dict[str, Any] = response.json()
        return data

    def call(self, name: str, *, fails: bool = False, **arguments: Any) -> str:
        result = self.rpc("tools/call", {"name": name, "arguments": arguments})["result"]
        text: str = result["content"][0]["text"]
        assert result["isError"] is fails, text
        return text

    def give(self, text: str, content: Any) -> str:
        """Rend `content` pour la consigne contenue dans `text`."""
        return self.call("rendre", consigne=brief(text)[0], contenu=content)

    def write(self, text: str, *contents: Any) -> str:
        for content in contents:
            text = self.give(text, content)
        return text


def brief(text: str) -> tuple[str, str, str]:
    found = BRIEF.search(text)
    assert found, text
    return found[1], found[2], found[3]


def connect(client: TestClient) -> Claude:
    tokens = exchange(client, code_of(ask_access(client))).json()
    return Claude(client, tokens["access_token"])


def new_course(client: TestClient, **body: Any) -> dict[str, Any]:
    response = client.post("/api/claude/courses", json={"topic": "électricité", **body})
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


def course_of(client: TestClient, course_id: int) -> dict[str, Any]:
    data: dict[str, Any] = client.get(f"/api/courses/{course_id}").json()
    return data


@pytest.fixture
def lessons(session_factory: sessionmaker[Session]) -> Callable[[int], dict[str, Lesson]]:
    """Leçons du cours telles qu'en base (la lecture par l'API masque celles pas ouvertes)."""

    def read(course_id: int) -> dict[str, Lesson]:
        with session_factory() as session:
            course = session.get(Course, course_id)
            assert course is not None
            return {f"{le.kind}:{le.title}": le for le in service.ordered_lessons(course)}

    return read


# --- Autorisation --------------------------------------------------------------------------


def test_discovery_points_to_this_site(anonymous_client: TestClient) -> None:
    denied = anonymous_client.post("/api/mcp", json={})
    assert denied.status_code == 401
    pointer = re.search(r'resource_metadata="([^"]+)"', denied.headers["www-authenticate"])
    assert pointer
    resource = anonymous_client.get(urlsplit(pointer[1]).path).json()
    assert resource["resource"] == MCP_URL
    standard = anonymous_client.get("/.well-known/oauth-protected-resource/api/mcp").json()
    assert standard == resource
    server = anonymous_client.get("/.well-known/oauth-authorization-server/api/oauth").json()
    assert server["issuer"] == resource["authorization_servers"][0]
    assert server["authorization_endpoint"] == "http://localhost:3000/connexion-app"
    assert server["code_challenge_methods_supported"] == ["S256"]


CODEX = "http://127.0.0.1:41234/callback/x7"
GEMINI = "https://oauth-redirect.googleusercontent.com/r/user_bound_custom-mcp-1a2b"


def sign_up(client: TestClient, *uris: str, **fields: Any) -> Any:
    return client.post("/api/oauth/register", json={"redirect_uris": list(uris), **fields})


@pytest.mark.parametrize(
    ("name", "uri", "expected"),
    [
        ("Claude", CALLBACK, ("known", "Claude", None)),
        ("Claude Code (cursus)", "http://localhost:3/callback", ("computer", "Claude", None)),
        ("Codex", CODEX, ("computer", "Codex", None)),
        (
            "Gemini CLI MCP Client",
            "http://localhost:4/oauth/callback",
            ("computer", "Gemini CLI", None),
        ),
        ("n'importe", "https://chatgpt.com/connector/oauth/AbC_9", ("known", "ChatGPT", None)),
        (None, GEMINI, ("known", "Gemini", None)),
        ("x", "https://antigravity.google/oauth-callback", ("known", "Antigravity", None)),
        ("x", "cursor://anysphere.cursor-mcp/oauth/callback", ("known", "Cursor", None)),
        (None, "http://[::1]:5/x", ("computer", "Programme de ton ordinateur", None)),
        # Un site inconnu est montré par son adresse, quel que soit le nom qu'il se donne.
        ("Claude", "https://Evil.example/cb?a=1", ("site", "evil.example", "Claude")),
        (
            "Gemini",
            "https://oauth-redirect.googleusercontent.com/r/projet-inconnu",
            ("site", "oauth-redirect.googleusercontent.com", "Gemini"),
        ),
    ],
)
def test_app_is_named_after_where_the_access_goes(
    web: TestClient, name: str | None, uri: str, expected: tuple[str, str, str | None]
) -> None:
    app_id = sign_up(web, uri, client_name=name).json()["client_id"]
    asked = {"client_id": app_id, "redirect_uri": uri}
    seen = web.get("/api/oauth/app", params=asked).json()
    assert (seen["kind"], seen["name"], seen["claims"]) == expected
    code = code_of(ask_access(web, **asked))
    assert exchange(web, code, **asked).status_code == 200
    assert TestClient(app).get("/api/oauth/app", params=asked).status_code == 401


@pytest.mark.parametrize(
    "uri",
    [
        "http://evil.example/callback",
        "http://localhost.evil.example/callback",
        "http://localhost@evil.example/callback",
        "https://user@evil.example/callback",
        "https://evil.example/callback#x",
        "https://evil.example\\@claude.ai/callback",
        "https://claude.ai\n.evil.example/",
        "https://intranet/callback",
        "javascript:alert(1)",
        "data:text/html,x",
        "monapp://callback",
        "https://evil.example/" + "a" * 500,
    ],
)
def test_unsafe_return_address_is_refused(anonymous_client: TestClient, uri: str) -> None:
    bad = sign_up(anonymous_client, uri)
    assert bad.status_code == 400 and bad.json()["error"] == "invalid_redirect_uri"


def test_code_only_goes_to_an_address_the_app_registered(web: TestClient) -> None:
    client_id = sign_up(web, CODEX, "javascript:alert(1)", client_name="Codex").json()["client_id"]
    # Le port d'un programme local change à chaque lancement, pas le reste.
    moved = CODEX.replace("41234", "50000")
    assert ask_access(web, client_id=client_id, redirect_uri=moved).status_code == 200
    for uri in (CODEX + "/autre", CALLBACK, "https://evil.example/", "javascript:alert(1)"):
        assert ask_access(web, client_id=client_id, redirect_uri=uri).status_code == 400
    # Un `client_id` fabriqué ou retouché ne vaut rien.
    body, mac = client_id.split(".")
    for forged in (body, f"{body}.", f"{body}A.{mac}", f"{body}.{mac[:-1]}", "é.é", ""):
        assert ask_access(web, client_id=forged, redirect_uri=CODEX).status_code == 400


def test_app_with_a_secret_must_give_it(web: TestClient) -> None:
    """Gemini (l'app) s'identifie par l'en-tête Basic, d'autres dans le formulaire."""
    made = sign_up(web, GEMINI, token_endpoint_auth_method="client_secret_basic").json()
    assert made["token_endpoint_auth_method"] == "client_secret_basic"
    asked = {"client_id": made["client_id"], "redirect_uri": GEMINI}

    def trade(form: dict[str, str], secret: str | None) -> Any:
        pair = base64.b64encode(f"{made['client_id']}:{secret}".encode()).decode()
        headers = {"Authorization": f"Basic {pair}"} if secret else {}
        return web.post("/api/oauth/token", data=form, headers=headers)

    def form() -> dict[str, str]:
        code = code_of(ask_access(web, **asked))
        kind = {"grant_type": "authorization_code", "code_verifier": VERIFIER}
        return {**kind, "code": code, "redirect_uri": GEMINI}

    assert trade(form(), "faux").json()["error"] == "invalid_client"
    assert trade({**form(), "client_id": made["client_id"]}, None).status_code == 400
    in_form = {**form(), "client_id": made["client_id"], "client_secret": made["client_secret"]}
    assert trade(in_form, None).status_code == 200
    tokens = trade(form(), made["client_secret"]).json()
    again = {"grant_type": "refresh_token", "refresh_token": tokens["refresh_token"]}
    assert trade(again, "faux").status_code == 400
    assert trade(again, made["client_secret"]).status_code == 200
    assert [c["client"] for c in web.get("/api/claude").json()["connections"]] == ["Gemini"] * 2


def test_another_app_writes_under_its_own_name(
    web: TestClient, lessons: Callable[[int], dict[str, Lesson]]
) -> None:
    client_id = sign_up(web, CODEX, client_name="Codex").json()["client_id"]
    asked = {"client_id": client_id, "redirect_uri": CODEX}
    codex = Claude(
        web, exchange(web, code_of(ask_access(web, **asked)), **asked).json()["access_token"]
    )
    course_id = new_course(web)["id"]
    text = codex.call("commencer", cours_id=course_id, lecons=1)
    assert web.get(f"/api/courses/{course_id}/claude").json()["app"] == "Codex"
    text = codex.write(text, OUTLINE, LEVEL_PLAN, LESSON)
    # Arrêt juste avant la relecture : l'app la reprend, comme Claude.
    codex.call("arreter", cours_id=course_id)
    assert lessons(course_id)["lesson:Le courant"].generated_by == "Codex (ton app)"
    text = codex.call("commencer", cours_id=course_id, lecons=1)
    assert brief(text)[1].strip() == "relecture"
    assert "Claude" not in tools.INSTRUCTIONS + json.dumps(
        [t.spec() for t in tools.TOOLS.values()], ensure_ascii=False
    )


def test_long_brief_comes_in_parts(web: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tools, "MAX_CHARS", 1500)
    course_id = new_course(web)["id"]
    claude = connect(web)
    text = claude.call("commencer", cours_id=course_id, lecons=1)
    total = int(re.findall(r"PARTIE 1 SUR (\d+)", text)[0])
    assert total > 1 and "</demande>" not in text
    parts = [text]
    for n in range(2, total + 1):
        assert f"partie={n}." in parts[-1]
        parts.append(claude.call("consigne_en_cours", cours_id=course_id, partie=n))
    assert "</demande>" in parts[-1] and "avant d'écrire, lis la suite" not in parts[-1]
    assert all(len(p) < 1700 for p in parts)
    assert "n'existe pas" in claude.call(
        "consigne_en_cours", fails=True, cours_id=course_id, partie=total + 1
    )
    # Relire le début ne redécoupe pas : règles et parties suivantes restent les mêmes.
    assert claude.call("consigne_en_cours", cours_id=course_id) == parts[0]
    assert claude.call("consigne_en_cours", cours_id=course_id, partie=2) == parts[1]
    assert "CONSIGNE" in claude.give(text, OUTLINE)


@pytest.mark.parametrize(
    "uri",
    [
        "https://claude.ai.evil.example/api/mcp/auth_callback",
        "https://claude.ai/api/mcp/auth_callback?next=https://evil.example",
        "http://claude.ai/api/mcp/auth_callback",
        "http://localhost@evil.example/callback",
        "http://localhost:1/autre",
        "http://localhost:x/callback",
        "javascript:alert(1)",
    ],
)
def test_code_never_leaves_for_another_address(web: TestClient, uri: str) -> None:
    assert ask_access(web, redirect_uri=uri).status_code == 400


def test_claude_code_returns_to_the_students_machine(web: TestClient) -> None:
    uri = "http://localhost:54321/callback"
    code = code_of(ask_access(web, redirect_uri=uri))
    assert exchange(web, code, redirect_uri=uri).status_code == 200
    assert web.get("/api/claude").json()["connections"][0]["client"] == "Claude Code"


def test_authorize_needs_the_site_session_and_this_site(web: TestClient) -> None:
    assert ask_access(TestClient(app)).status_code == 401
    assert ask_access(web, resource="https://ailleurs.example/api/mcp").status_code == 400
    assert ask_access(web, code_challenge_method="plain").status_code == 422
    # Un autre site ne peut pas donner l'accord à la place de l'élève.
    forged = web.post("/api/oauth/authorize", json={}, headers={"Origin": "https://evil.example"})
    assert forged.status_code == 403


def test_refusal_goes_back_to_claude_without_code(web: TestClient) -> None:
    refused = ask_access(web, approve=False).json()["redirect_to"]
    assert parse_qs(urlsplit(refused).query) == {
        "error": ["access_denied"],
        "state": ["abc"],
        "iss": ["http://localhost:3000/api/oauth"],
    }


def test_code_is_single_use_and_bound_to_its_request(web: TestClient) -> None:
    code = code_of(ask_access(web))
    assert exchange(web, code, code_verifier="x" * 64).json()["error"] == "invalid_grant"
    # Même l'échec l'a consommé.
    assert exchange(web, code).status_code == 400
    code = code_of(ask_access(web))
    assert exchange(web, code, redirect_uri="http://localhost:1/callback").status_code == 400
    code = code_of(ask_access(web))
    assert exchange(web, code).status_code == 200
    assert exchange(web, code).status_code == 400


def test_code_expires(web: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(oauth, "CODE_TTL", -1.0)
    assert exchange(web, code_of(ask_access(web))).status_code == 400


def test_refresh_rotates_and_disconnect_cuts_everything(
    web: TestClient, session_factory: sessionmaker[Session]
) -> None:
    first = exchange(web, code_of(ask_access(web))).json()

    def renew(token: str) -> Any:
        form = {"grant_type": "refresh_token", "refresh_token": token}
        return web.post("/api/oauth/token", data=form)

    lost = renew(first["refresh_token"])
    assert lost.status_code == 200
    # Réponse perdue en route : le même jeton se renouvelle encore, pendant un court moment.
    second = renew(first["refresh_token"])
    assert second.status_code == 200
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(oauth, "REFRESH_GRACE", timedelta(0))
        assert renew(first["refresh_token"]).json()["error"] == "invalid_grant"
    assert renew(lost.json()["refresh_token"]).json()["error"] == "invalid_grant"
    bearer = {"Authorization": f"Bearer {first['access_token']}"}
    assert web.post("/api/mcp", json={}, headers=bearer).status_code == 401
    claude = Claude(web, second.json()["access_token"])
    assert "Aucun cours" in claude.call("mes_cours")
    # En base, seulement des empreintes.
    with session_factory() as session:
        grant = session.query(ClaudeGrant).one()
        assert second.json()["access_token"] not in (grant.access_hash, grant.refresh_hash)
    assert len(web.get("/api/claude").json()["connections"]) == 1
    assert web.delete("/api/claude").json()["connections"] == []
    bearer = {"Authorization": f"Bearer {claude.token}"}
    assert web.post("/api/mcp", json={}, headers=bearer).status_code == 401
    assert renew(second.json()["refresh_token"]).status_code == 400


def test_oldest_connection_is_dropped(web: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(oauth, "MAX_GRANTS", 2)
    old = connect(web)
    connect(web)
    connect(web)
    assert len(web.get("/api/claude").json()["connections"]) == 2
    bearer = {"Authorization": f"Bearer {old.token}"}
    assert web.post("/api/mcp", json={}, headers=bearer).status_code == 401


def test_token_and_cookie_do_not_replace_each_other(web: TestClient) -> None:
    claude = connect(web)
    # Le cookie du site n'ouvre pas le connecteur…
    assert web.post("/api/mcp", json={}).status_code == 401
    # …et le jeton du connecteur n'ouvre rien d'autre que lui.
    stranger = TestClient(app, headers={"Authorization": f"Bearer {claude.token}"})
    for path in ("/api/courses", "/api/settings", "/api/claude"):
        assert stranger.get(path).status_code == 401


# --- Protocole -----------------------------------------------------------------------------


def test_protocol_basics(web: TestClient) -> None:
    claude = connect(web)
    hello = claude.rpc("initialize", {"protocolVersion": "2025-06-18"})["result"]
    assert hello["protocolVersion"] == "2025-06-18" and "Cursus" in hello["instructions"]
    assert claude.rpc("initialize", {"protocolVersion": "1999"})["result"]["protocolVersion"]
    listed = claude.rpc("tools/list")["result"]["tools"]
    assert {t["name"] for t in listed} == set(tools.TOOLS)
    assert all(t["inputSchema"]["type"] == "object" for t in listed)
    # Une app qui vérifie ses appels (Gemini CLI) doit laisser passer n'importe quel contenu.
    sent = next(t for t in listed if t["name"] == "rendre")["inputSchema"]["properties"]["contenu"]
    assert {"type": "object", "additionalProperties": True} in sent["anyOf"]
    assert claude.rpc("ping")["result"] == {}
    assert claude.rpc("prompts/list")["error"]["code"] == -32601
    bearer = {"Authorization": f"Bearer {claude.token}"}
    note = {"jsonrpc": "2.0", "method": "notifications/initialized"}
    assert web.post("/api/mcp", json=note, headers=bearer).status_code == 202
    assert web.post("/api/mcp", content=b"{", headers=bearer).status_code == 400
    assert web.post("/api/mcp", json=[1], headers=bearer).status_code == 400
    assert web.get("/api/mcp", headers=bearer).status_code == 405
    assert "Outil inconnu" in claude.call("supprimer", fails=True)
    assert "invalides" in claude.call("commencer", fails=True, cours_id=1, lecons=500)


# --- Écriture ------------------------------------------------------------------------------


def test_course_waits_for_claude_without_any_ai(web: TestClient) -> None:
    course = new_course(web)
    assert (course["status"], course["claude_app"], course["error"]) == ("waiting", True, None)
    state = web.get(f"/api/courses/{course['id']}/claude").json()
    assert state["url"] == MCP_URL and state["connections"] == [] and not state["running"]
    listed = connect(web).call("mes_cours")
    assert f"cours_id {course['id']}" in listed and "plan à écrire" in listed


def test_claude_writes_plan_lessons_tests_with_review(
    web: TestClient, lessons: Callable[[int], dict[str, Lesson]]
) -> None:
    course_id = new_course(web, brief="Je bricole.")["id"]
    claude = connect(web)
    assert "Je bricole." in claude.call("voir_cours", cours_id=course_id)

    text = claude.call("commencer", cours_id=course_id, lecons=2, attentes="Pour des LED.")
    assert brief(text)[1].strip() == "plan du cours"
    assert "<regles>" in text and "<format_json>" in text and "Pour des LED." in text
    state = web.get(f"/api/courses/{course_id}/claude").json()
    assert state["running"] and state["wanted"] == 2
    assert course_of(web, course_id)["status"] == "planning"

    # Plan refusé par les contrôles : Claude reçoit l'erreur, pas une fin.
    text = claude.give(text, {"title": "Sans niveaux"})
    assert "ne passe pas les contrôles" in text and "levels" in text
    text = claude.write(text, OUTLINE, LEVEL_PLAN)
    assert brief(text)[1].strip() == "leçon"

    # Leçon, relue par Claude lui-même (aucune IA de revue), corrigée, relue.
    text = claude.give(text, LESSON)
    assert brief(text)[1:] == ("relecture", "relecture de « Le courant »")
    text = claude.give(text, BAD)
    assert brief(text)[1].strip() == "leçon" and "Volt au lieu d'ohm." in text
    # Règles déjà données : pas répétées.
    assert "<format_json>" not in text and "Mêmes règles" in text
    fixed = {"blocks": [{"type": "text", "markdown": "Corrigé."}, *LESSON["blocks"]]}
    text = claude.write(text, fixed, GOOD)
    # 2e leçon, puis le test de la section, en plus des 2 demandées ; la section 2 attend.
    text = claude.write(text, json.dumps(LESSON), GOOD)
    assert brief(text)[1].strip() == "test de section"
    text = claude.write(text, TEST, GOOD)
    assert text.startswith("Terminé") and f"/courses/{course_id}" in text

    stored = lessons(course_id)
    first = stored["lesson:Le courant"]
    assert first.blocks and first.blocks[0]["markdown"] == "Corrigé."
    assert first.review and first.review["verdict"] == "bon"
    assert first.generated_by == first.reviewed_by == "Claude (ton app)"
    assert stored["lesson:U = RI"].blocks is None
    course = course_of(web, course_id)
    assert course["status"] == "ready" and not course["generating"]
    state = web.get(f"/api/courses/{course_id}/claude").json()
    assert not state["running"] and len(state["written"]) == 3


def test_rest_of_the_level_includes_recap_and_exam(
    web: TestClient, lessons: Callable[[int], dict[str, Lesson]]
) -> None:
    course_id = new_course(web, ai_options={"use_review": False})["id"]
    claude = connect(web)
    text = claude.call("commencer", cours_id=course_id, lecons=20)
    text = claude.write(text, OUTLINE, LEVEL_PLAN, LESSON, LESSON, TEST, LESSON, TEST)
    kinds = [brief(text)[1].strip()]
    content = {"résumé express": RECAP, "examen": EXAM}
    text = claude.give(text, content[kinds[0]])
    kinds.append(brief(text)[1].strip())
    text = claude.give(text, content[kinds[1]])
    assert sorted(kinds) == ["examen", "résumé express"] and text.startswith("Terminé")
    assert all(le.blocks and le.review is None for le in lessons(course_id).values())


def test_review_goes_to_the_accounts_review_ai(web: TestClient) -> None:
    """Une IA de revue réglée dans Cursus garde son rôle : Claude écrit, elle relit."""
    course_id = new_course(web)["id"]
    claude = connect(web)
    reviewer = FakeProvider([BAD, GOOD])
    never = FakeProvider()
    ai = AISet(main=never, light=never, review=reviewer, review_auto=True, review_iterations=1)
    ai = replace(ai, review_scope="lecon")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(tools, "_review_ai", lambda *_: ai)
        text = claude.call("commencer", cours_id=course_id, lecons=1)
    text = claude.write(text, OUTLINE, LEVEL_PLAN, LESSON)
    # La correction demandée par l'autre IA revient à Claude.
    assert brief(text)[1].strip() == "leçon" and "Volt au lieu d'ohm." in text
    assert claude.give(text, LESSON).startswith("Terminé")
    assert len(reviewer.prompts) == 2 and not never.prompts


def test_plan_only_then_resume_where_it_stopped(web: TestClient) -> None:
    course_id = new_course(web)["id"]
    claude = connect(web)
    text = claude.write(claude.call("commencer", cours_id=course_id), OUTLINE, LEVEL_PLAN)
    assert text.startswith("Terminé") and "Aucune leçon" in text
    text = claude.call("commencer", cours_id=course_id, lecons=1)
    assert brief(text)[1].strip() == "leçon" and "Le courant" in text


def test_stop_keeps_what_is_written(
    web: TestClient, lessons: Callable[[int], dict[str, Lesson]]
) -> None:
    course_id = new_course(web, ai_options={"use_review": False})["id"]
    claude = connect(web)
    text = claude.call("commencer", cours_id=course_id, lecons=5)
    text = claude.write(text, OUTLINE, LEVEL_PLAN, LESSON)
    late = brief(text)[0]
    assert web.post(f"/api/courses/{course_id}/claude/stop").status_code == 200
    # Un contenu rendu après l'arrêt n'est pas enregistré, et Claude le sait.
    assert "n'a pas été enregistré" in claude.call(
        "rendre", fails=True, consigne=late, contenu=LESSON
    )
    stored = lessons(course_id)
    assert stored["lesson:Le courant"].blocks and not stored["lesson:La tension"].blocks
    assert stored["lesson:La tension"].generation_error is None
    course = course_of(web, course_id)
    assert (course["status"], course["error"], course["generating"]) == ("ready", None, False)
    text = claude.call("commencer", cours_id=course_id, lecons=1)
    assert "La tension" in text
    assert "Écriture arrêtée" in claude.call("arreter", cours_id=course_id)


def test_count_ignores_lessons_already_written(
    web: TestClient, lessons: Callable[[int], dict[str, Lesson]]
) -> None:
    course_id = new_course(web, ai_options={"use_review": False})["id"]
    claude = connect(web)
    text = claude.call("commencer", cours_id=course_id, lecons=1)
    claude.write(text, OUTLINE, LEVEL_PLAN, LESSON)
    # Deux de plus : la 2e, le test de sa section, puis la 3e et le sien.
    text = claude.call("commencer", cours_id=course_id, lecons=2)
    text = claude.write(text, LESSON, TEST, LESSON, TEST)
    written = [k for k, le in lessons(course_id).items() if le.blocks and k.startswith("lesson:")]
    assert len(written) == 3
    claude.call("arreter", cours_id=course_id)


def test_switch_writer_after_an_interrupted_writing(web: TestClient) -> None:
    course_id = new_course(web)["id"]
    claude = connect(web)
    text = claude.call("commencer", cours_id=course_id, lecons=1)
    path = f"/api/courses/{course_id}/claude"
    assert web.put(path, json={"claude_app": False}).status_code == 409
    web.post(f"{path}/stop")
    claude.call("consigne_en_cours", cours_id=course_id)  # attend la fin
    assert web.put(path, json={"claude_app": False}).json()["claude_app"] is False
    claude.call("rendre", fails=True, consigne=brief(text)[0], contenu=OUTLINE)
    assert web.put(path, json={"claude_app": True}).json()["status"] == "waiting"
    assert "CONSIGNE" in claude.call("commencer", cours_id=course_id, lecons=1)


def test_stop_before_the_plan_leaves_the_course_waiting(web: TestClient) -> None:
    course_id = new_course(web)["id"]
    claude = connect(web)
    claude.call("commencer", cours_id=course_id, lecons=1)
    claude.call("arreter", cours_id=course_id)
    claude.call("consigne_en_cours", cours_id=course_id)  # attend la fin
    course = course_of(web, course_id)
    assert (course["status"], course["error"]) == ("waiting", None)


def test_silence_ends_the_writing(web: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.claude_app.desk.IDLE_TIMEOUT", 0.05)
    course_id = new_course(web)["id"]
    claude = connect(web)
    claude.call("commencer", cours_id=course_id, lecons=1)
    for _ in range(100):
        if not desk.running(course_id):
            break
        web.get("/api/health")
    course = course_of(web, course_id)
    assert (course["status"], course["error"]) == ("waiting", LEFT)


def test_new_conversation_gets_the_rules_again(web: TestClient) -> None:
    course_id = new_course(web, ai_options={"use_review": False})["id"]
    claude = connect(web)
    text = claude.call("commencer", cours_id=course_id, lecons=3)
    text = claude.write(text, OUTLINE, LEVEL_PLAN, LESSON)
    assert "<format_json>" not in text
    again = claude.call("commencer", cours_id=course_id, lecons=1)
    assert "déjà en cours" in again and "<format_json>" in again
    assert brief(again)[0] == brief(text)[0]
    assert "<format_json>" not in claude.call("consigne_en_cours", cours_id=course_id)
    assert "<format_json>" in claude.call("consigne_en_cours", cours_id=course_id, complete=True)


def test_invalid_lessons_end_with_a_clear_error(web: TestClient) -> None:
    course_id = new_course(web)["id"]
    claude = connect(web)
    text = claude.write(claude.call("commencer", cours_id=course_id, lecons=1), OUTLINE, LEVEL_PLAN)
    for _ in range(4):
        assert "Terminé" not in text
        text = claude.give(text, {"blocks": []})
    assert text.startswith("L'écriture s'est arrêtée")
    assert course_of(web, course_id)["status"] == "ready"


def test_rewrite_one_lesson_with_the_students_remark(
    web: TestClient, lessons: Callable[[int], dict[str, Lesson]]
) -> None:
    course_id = new_course(web, ai_options={"use_review": False})["id"]
    claude = connect(web)
    text = claude.call("commencer", cours_id=course_id, lecons=1)
    claude.write(text, OUTLINE, LEVEL_PLAN, LESSON)
    lesson_id = lessons(course_id)["lesson:Le courant"].id
    text = claude.call(
        "commencer", cours_id=course_id, lecon_id=lesson_id, remarque="Plus d'exemples de LED."
    )
    assert "Plus d'exemples de LED." in text
    new = {"blocks": [{"type": "text", "markdown": "Avec des LED."}, *LESSON["blocks"]]}
    assert claude.give(text, new).startswith("Terminé")
    blocks = lessons(course_id)["lesson:Le courant"].blocks
    assert blocks and blocks[0]["markdown"] == "Avec des LED."
    assert "n'est pas dans ce cours" in claude.call(
        "commencer", fails=True, cours_id=course_id, lecon_id=99999
    )


@pytest.mark.usefixtures("full_range")
def test_start_at_a_chosen_level(web: TestClient) -> None:
    course_id = new_course(web, ai_options={"use_review": False})["id"]
    claude = connect(web)
    text = claude.call("commencer", cours_id=course_id)
    plan = outline("debutant", "intermediaire", "avance", "expert")
    claude.write(text, plan, LEVEL_PLAN)
    levels = course_of(web, course_id)["levels"]
    assert [lv["status"] for lv in levels] == ["ready", "todo", "todo", "todo"]
    text = claude.call("commencer", cours_id=course_id, lecons=1, niveau_id=levels[1]["id"])
    now = course_of(web, course_id)["levels"]
    assert [lv["status"] for lv in now] == ["ready", "planning", "todo", "todo"]
    assert "Étape intermediaire" in text and brief(text)[1].strip() == "plan du cours"


def test_chapter_course_only_gets_its_plan(web: TestClient) -> None:
    course_id = new_course(web, format="cours", level="debutant")["id"]
    claude = connect(web)
    text = claude.call("commencer", cours_id=course_id)
    text = claude.write(text, _chapters("Le cercle", "Les tons"), CHAPTER_PLAN, CHAPTER_PLAN)
    assert text.startswith("Terminé")
    assert {lv["status"] for lv in course_of(web, course_id)["levels"]} == {"ready"}


# --- Cloisonnement et choix de qui écrit ----------------------------------------------------


def test_accounts_are_isolated(web: TestClient) -> None:
    course_id = new_course(web)["id"]
    owner = connect(web)
    text = owner.call("commencer", cours_id=course_id, lecons=1)
    other = register(TestClient(app), "autre@example.com")
    other.portal = web.portal
    intruder = connect(other)
    assert "Aucun cours" in intruder.call("mes_cours")
    for tool in ("voir_cours", "commencer"):
        assert "n'existe pas" in intruder.call(tool, fails=True, cours_id=course_id)
    assert "Aucune écriture" in intruder.call("consigne_en_cours", fails=True, cours_id=course_id)
    assert "Aucune écriture" in intruder.call("arreter", cours_id=course_id)
    intruder.call("rendre", fails=True, consigne=brief(text)[0], contenu=OUTLINE)
    assert other.get(f"/api/courses/{course_id}/claude").status_code == 404
    assert other.post(f"/api/courses/{course_id}/claude/stop").status_code == 404
    body = {"claude_app": False}
    assert other.put(f"/api/courses/{course_id}/claude", json=body).status_code == 404
    reorient = {"brief": "à moi"}
    path = f"/api/courses/{course_id}/claude/reorient"
    assert other.post(path, json=reorient).status_code == 404
    assert other.get("/api/claude").json()["connections"][0]["client"] == "App Claude"
    assert desk.running(course_id)
    other.delete("/api/claude")
    assert len(web.get("/api/claude").json()["connections"]) == 1


def test_server_ai_leaves_a_claude_course_alone(client: TestClient, fake_provider: Any) -> None:
    with client:
        course_id = new_course(client)["id"]
        refused = client.post(f"/api/courses/{course_id}/generate")
        assert refused.status_code == 409 and "app d'IA" in refused.json()["detail"]
        # Changement d'avis : les IA de Réglages prennent la suite.
        path = f"/api/courses/{course_id}/claude"
        course = client.put(path, json={"claude_app": False}).json()
        assert (course["status"], course["claude_app"]) == ("failed", False)
        fake_provider.responses += [OUTLINE, LEVEL_PLAN]
        assert client.post(f"/api/courses/{course_id}/generate").status_code == 202
        assert course_of(client, course_id)["status"] == "ready"
        claude = connect(client)
        assert "pas confiée" in claude.call("voir_cours", fails=True, cours_id=course_id)
        # Et dans l'autre sens.
        assert client.put(path, json={"claude_app": True}).json()["status"] == "ready"
        text = claude.call("commencer", cours_id=course_id, lecons=1)
        assert client.put(path, json={"claude_app": False}).status_code == 409
        first = course_of(client, course_id)["levels"][0]
        lesson = next(
            le for m in first["modules"] for le in m["lessons"] if le["title"] == "Le courant"
        )
        assert client.post(f"/api/lessons/{lesson['id']}/generate").status_code == 409
        level = f"/api/courses/{course_id}/levels/{first['id']}/generate"
        assert client.post(level).status_code == 409
        reorient = client.post(f"/api/courses/{course_id}/reorient", json={"brief": "x"})
        assert reorient.status_code == 409 and "app d'IA" in reorient.json()["detail"]
        assert brief(text)


def test_reorient_waits_for_claude(web: TestClient) -> None:
    course_id = new_course(web)["id"]
    claude = connect(web)
    text = claude.call("commencer", cours_id=course_id)
    path = f"/api/courses/{course_id}/claude/reorient"
    assert web.post(path, json={"brief": "Plutôt la domotique."}).status_code == 409
    claude.write(text, OUTLINE, LEVEL_PLAN)
    course = web.post(path, json={"brief": "Plutôt la domotique."}).json()
    assert course["status"] == "waiting"
    assert "Plutôt la domotique." in claude.call("commencer", cours_id=course_id)


def test_course_deleted_while_writing(web: TestClient) -> None:
    course_id = new_course(web)["id"]
    claude = connect(web)
    text = claude.call("commencer", cours_id=course_id)
    deleted = web.delete(f"/api/courses/{course_id}")
    if deleted.status_code == 204:
        assert claude.give(text, OUTLINE).startswith("L'écriture s'est arrêtée")
    else:
        assert deleted.status_code == 409


# --- Vrai client de connecteur --------------------------------------------------------------


def test_official_mcp_client_connects_and_writes(web: TestClient, settings: Any) -> None:
    """Le client MCP officiel fait tout le chemin : découverte, enregistrement, accord,
    échange du code, puis écriture du plan et d'une leçon."""
    from mcp import ClientSession
    from mcp.client.auth import AuthorizationCodeResult, OAuthClientProvider
    from mcp.client.streamable_http import streamable_http_client
    from mcp.shared.auth import OAuthClientMetadata

    course_id = new_course(web, ai_options={"use_review": False})["id"]
    back: dict[str, str] = {}

    class Storage:
        tokens: Any = None
        client: Any = None

        async def get_tokens(self) -> Any:
            return self.tokens

        async def set_tokens(self, tokens: Any) -> None:
            self.tokens = tokens

        async def get_client_info(self) -> Any:
            return self.client

        async def set_client_info(self, client_info: Any) -> None:
            self.client = client_info

    async def open_browser(url: str) -> None:
        # La page /connexion-app transmet la demande telle quelle quand l'élève accepte.
        assert url.startswith("http://localhost:3000/connexion-app?")
        asked = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        fields = oauth.AuthorizeIn.model_fields
        body = {k: v for k, v in asked.items() if k in fields}
        answer = await asyncio.to_thread(web.post, "/api/oauth/authorize", json=body)
        assert answer.status_code == 200, answer.text
        query = parse_qs(urlsplit(answer.json()["redirect_to"]).query)
        back.update({k: v[0] for k, v in query.items()})

    async def wait_callback() -> AuthorizationCodeResult:
        return AuthorizationCodeResult(
            code=back["code"], state=back.get("state"), iss=back.get("iss")
        )

    async def scenario() -> None:
        auth = OAuthClientProvider(
            server_url=MCP_URL,
            client_metadata=OAuthClientMetadata.model_validate(
                {"client_name": "Claude", "redirect_uris": [CALLBACK]}
            ),
            storage=Storage(),
            redirect_handler=open_browser,
            callback_handler=wait_callback,
        )
        transport = httpx2.ASGITransport(app=app)
        async with (
            httpx2.AsyncClient(transport=transport, auth=auth) as http,
            streamable_http_client(MCP_URL, http_client=http) as streams,
            ClientSession(streams[0], streams[1]) as mcp,
        ):
            await mcp.initialize()
            assert {t.name for t in (await mcp.list_tools()).tools} == set(tools.TOOLS)

            async def call(name: str, **arguments: Any) -> str:
                result: Any = await mcp.call_tool(name, arguments)
                text: str = result.content[0].text
                assert not result.is_error, text
                return text

            text = await call("commencer", cours_id=course_id, lecons=1)
            for content in (OUTLINE, LEVEL_PLAN, LESSON):
                text = await call("rendre", consigne=brief(text)[0], contenu=content)
            assert text.startswith("Terminé")

    asyncio.run(scenario())
    assert course_of(web, course_id)["status"] == "ready"


def test_new_documents_do_not_start_the_server_ai(web: TestClient) -> None:
    course_id = new_course(web, format="cours", level="debutant")["id"]
    files = {"file": ("notes.txt", b"Notes de cours. " * 30, "text/plain")}
    document_id = web.post("/api/documents", files=files).json()["id"]
    sent = web.put(f"/api/courses/{course_id}/documents", json={"document_ids": [document_id]})
    assert (sent.status_code, "app d'IA" in sent.json()["detail"]) == (409, True)
    assert course_of(web, course_id)["documents"] == []


@pytest.mark.parametrize("cut", ["disconnect", "suspend", "delete", "password"])
def test_cut_account_loses_its_claude_app_and_its_writing(web: TestClient, cut: str) -> None:
    """`web`, premier compte, est l'administrateur ; l'élève écrit un cours avec son app."""
    student = register(TestClient(app), "ami@example.com")
    student.portal = web.portal
    course_id = new_course(student)["id"]
    claude = connect(student)
    claude.call("commencer", cours_id=course_id, lecons=1)
    seat = desk.seats[course_id]
    pending = code_of(ask_access(student))
    user_id = student.get("/api/auth/me").json()["id"]
    account = f"/api/admin/accounts/{user_id}"
    if cut == "disconnect":
        assert student.delete("/api/claude").status_code == 200
    elif cut == "suspend":
        assert web.put(account, json={"suspended": True}).status_code == 200
    elif cut == "delete":
        name = student.get("/api/auth/me").json()["username"]
        body = {"confirm": name, "keep_public": False}
        assert web.post(f"{account}/delete", json=body).status_code == 204
    else:
        token = web.post(f"{account}/password-link").json()["token"]
        reset = web.post("/api/auth/reset", json={"token": token, "password": "nouveau-mot-1"})
        assert reset.is_success, reset.text

    ping = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    headers = {"Authorization": f"Bearer {claude.token}"}
    assert web.post("/api/mcp", json=ping, headers=headers).status_code == 401
    assert exchange(web, pending).json()["error"] == "invalid_grant"
    assert web.portal is not None

    async def ended() -> None:
        assert seat.task is not None
        await asyncio.wait_for(seat.task, 5)

    web.portal.call(ended)
    assert (seat.done, seat.stopped) == (True, True)
    assert course_id not in jobs.jobs.courses
    if cut == "suspend":  # réactivé, il doit reconnecter son app
        assert web.put(account, json={"suspended": False}).status_code == 200
        assert web.post("/api/mcp", json=ping, headers=headers).status_code == 401
