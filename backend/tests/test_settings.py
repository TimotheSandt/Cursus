import asyncio
import json
import socket
from collections.abc import Callable, Iterator
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from app.ai.base import AIError
from app.ai.claude import ClaudeProvider
from app.ai.http import OllamaProvider, OpenAICompatibleProvider, _HttpProvider, resolve_public
from app.ai.registry import Connection, build_provider
from app.auth import crypto
from tests.conftest import TEST_SECRET_KEY

SCHEMA = {"type": "object", "properties": {"a": {"type": "integer"}}}


@pytest.fixture
def http_calls() -> Iterator[list[httpx2.Request]]:
    """Remplace le réseau des fournisseurs HTTP ; la réponse dépend de la requête."""
    calls: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        body = json.loads(request.content)
        if request.url.path.endswith("/api/chat"):
            return httpx2.Response(200, json={"message": {"content": '{"reponse": "ok"}'}})
        if request.headers.get("authorization") == "Bearer mauvaise":
            return httpx2.Response(401, json={"error": {"message": "invalid key"}})
        if body["response_format"]["type"] == "json_schema" and "sans-schema" in body["model"]:
            return httpx2.Response(400, json={"error": {"message": "json_schema unsupported"}})
        content = '```json\n{"a": 1, "reponse": "ok"}\n```'
        return httpx2.Response(200, json={"choices": [{"message": {"content": content}}]})

    _HttpProvider.transport = httpx2.MockTransport(handle)
    yield calls
    _HttpProvider.transport = None


def test_encryption_roundtrip_and_wrong_key() -> None:
    stored = crypto.encrypt(TEST_SECRET_KEY, "sk-ant-api03-secret")
    assert "secret" not in stored
    assert crypto.decrypt(TEST_SECRET_KEY, stored) == "sk-ant-api03-secret"
    other = "YXV0cmUtY2xlLWNoaWZmcmVtZW50LWN1cnN1cy0wMDI="
    with pytest.raises(crypto.KeyStoreError):
        crypto.decrypt(other, stored)
    with pytest.raises(crypto.KeyStoreError, match="SECRET_KEY"):
        crypto.encrypt(None, "x")


def test_subscription_is_offered_to_the_admin_only(
    client: TestClient, new_client: Callable[[str], TestClient]
) -> None:
    admin_kinds = [k["name"] for k in client.get("/api/settings").json()["kinds"]]
    assert admin_kinds[0] == "claude_subscription"
    assert {"anthropic", "gemini", "openai", "mistral", "openrouter", "ollama"} <= set(admin_kinds)
    user = new_client("autre@example.com")
    assert "claude_subscription" not in [
        k["name"] for k in user.get("/api/settings").json()["kinds"]
    ]
    saved = user.post(
        "/api/settings/connections",
        json={"kind": "claude_subscription", "model": "claude-sonnet-5-5", "secret": "sk-x"},
    )
    assert saved.status_code == 404
    conn = Connection("claude_subscription", "m", None, "sk-ant-oat01-x")
    with pytest.raises(AIError, match="inconnu"):
        build_provider(conn, is_admin=False)
    assert isinstance(build_provider(conn, is_admin=True), ClaudeProvider)


def test_claude_auth_methods_never_mix() -> None:
    provider = ClaudeProvider("m", api_key="sk-ant-utilisateur")
    assert provider._env == {
        "CLAUDE_CODE_OAUTH_TOKEN": "",
        "ANTHROPIC_API_KEY": "sk-ant-utilisateur",
    }
    with pytest.raises(ValueError):
        ClaudeProvider("m", api_key="a", oauth_token="b")


def test_user_without_connection_gets_a_clear_message(
    anonymous_client: TestClient, new_client: Callable[[str], TestClient]
) -> None:
    new_client("admin@example.com")
    user = new_client("eleve@example.com")
    response = user.post("/api/courses", json={"topic": "électricité"})
    assert response.status_code == 503
    assert "Réglages" in response.json()["detail"]


def _fake_dns(monkeypatch: pytest.MonkeyPatch, table: dict[str, list[str]]) -> None:
    def getaddrinfo(host: str, *args: Any, **kwargs: Any) -> list[Any]:
        return [
            (socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))
            for ip in table[host]
        ]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)


@pytest.mark.parametrize(
    "addresses",
    [
        ["10.0.0.5"],
        ["::1"],
        ["::ffff:127.0.0.1"],
        ["fe80::1%eth0"],
        ["93.184.216.34", "192.168.1.2"],
    ],
)
def test_private_resolutions_are_refused(
    monkeypatch: pytest.MonkeyPatch, addresses: list[str]
) -> None:
    _fake_dns(monkeypatch, {"piege.example": addresses})
    with pytest.raises(AIError, match="privé"):
        asyncio.run(resolve_public("https://piege.example/v1"))


def test_user_requests_go_to_the_checked_ip(
    monkeypatch: pytest.MonkeyPatch, http_calls: list[httpx2.Request]
) -> None:
    """La connexion se fait à l'IP vérifiée (pas de seconde résolution), avec le nom d'origine
    pour Host et pour le certificat (SNI)."""
    _fake_dns(monkeypatch, {"llm.example": ["93.184.216.34"]})
    provider = OpenAICompatibleProvider(
        "Test", "https://llm.example:8443/v1", "m", None, public_only=True
    )
    asyncio.run(provider.complete_json("sys", "q", SCHEMA))
    request = http_calls[0]
    assert request.url.host == "93.184.216.34" and request.url.port == 8443
    assert request.headers["host"] == "llm.example:8443"
    assert request.extensions["sni_hostname"] == "llm.example"

    http_calls.clear()
    _fake_dns(monkeypatch, {"llm.example": ["2606:4700::6810:84e5"]})
    asyncio.run(provider.complete_json("sys", "q", SCHEMA))
    assert str(http_calls[0].url) == "https://[2606:4700::6810:84e5]:8443/v1/chat/completions"


def test_user_errors_hide_response_bodies(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_dns(monkeypatch, {"llm.example": ["93.184.216.34"]})
    responses = iter(
        [
            httpx2.Response(500, text="secret interne"),
            httpx2.Response(302, headers={"location": "http://127.0.0.1/"}),
        ]
    )
    _HttpProvider.transport = httpx2.MockTransport(lambda request: next(responses))
    try:
        provider = OllamaProvider("https://llm.example", "m", None, public_only=True)
        with pytest.raises(AIError) as error:
            asyncio.run(provider.complete_json("sys", "q", SCHEMA))
        assert str(error.value) == "Ollama : erreur 500"
        with pytest.raises(AIError, match="redirige"):
            asyncio.run(provider.complete_json("sys", "q", SCHEMA))
    finally:
        _HttpProvider.transport = None


def test_openai_compatible_falls_back_to_json_mode(http_calls: list[httpx2.Request]) -> None:
    provider = OpenAICompatibleProvider(
        "Test", "http://llm.local/v1/", "modele-sans-schema", None, public_only=False
    )
    assert asyncio.run(provider.complete_json("sys", "q", SCHEMA)) == {"a": 1, "reponse": "ok"}
    first, second = (json.loads(r.content) for r in http_calls)
    assert first["response_format"]["json_schema"]["schema"] == SCHEMA
    assert second["response_format"] == {"type": "json_object"}
    assert '"integer"' in second["messages"][0]["content"]
    assert "authorization" not in http_calls[0].headers


def test_ollama_uses_native_api_with_schema(http_calls: list[httpx2.Request]) -> None:
    provider = OllamaProvider("https://t.example/v1", "qwen3", "jeton", public_only=False)
    assert asyncio.run(provider.complete_json("sys", "q", SCHEMA)) == {"reponse": "ok"}
    request = http_calls[0]
    body: dict[str, Any] = json.loads(request.content)
    assert str(request.url) == "https://t.example/api/chat"
    assert body["format"] == SCHEMA and body["stream"] is False
    assert request.headers["authorization"] == "Bearer jeton"


def test_documents_and_chat_are_private(
    client: TestClient, new_client: Callable[[str], TestClient]
) -> None:
    doc = client.post(
        "/api/documents", files={"file": ("notes.md", b"# Ohm\\nU = RI", "text/markdown")}
    ).json()
    other = new_client("intrus@example.com")
    assert other.get("/api/documents").json() == []
    assert other.delete(f"/api/documents/{doc['id']}").status_code == 404
    created = other.post("/api/courses", json={"topic": "x", "document_ids": [doc["id"]]})
    assert created.status_code == 422
    chat = other.post(
        "/api/chat", json={"messages": [{"role": "user", "content": "?"}], "course_id": 1}
    )
    assert chat.status_code == 404
    assert client.get("/api/documents").json()[0]["id"] == doc["id"]


def test_ovh_ai_endpoints_is_offered_to_every_account(
    new_client: Callable[[str], TestClient],
) -> None:
    """GPU-01 : IA open source d'OVH, avec la clé du compte, à adresse fixe."""
    user = new_client("ovh@example.com")
    kinds = {k["name"]: k for k in user.get("/api/settings").json()["kinds"]}
    assert kinds["ovh_ai_endpoints"]["default_model"] == "gpt-oss-120b"
    assert "Qwen3.5-397B-A17B" in kinds["ovh_ai_endpoints"]["models"]
    conn = Connection("ovh_ai_endpoints", "gpt-oss-120b", None, "jeton-ovh")
    provider = build_provider(conn, is_admin=False)
    assert isinstance(provider, OpenAICompatibleProvider)
    assert provider._base == "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1"
    assert provider._label == "IA open source (OVH AI Endpoints)"
    with pytest.raises(AIError, match="incomplète"):
        build_provider(Connection("ovh_ai_endpoints", "gpt-oss-120b", None, None), False)
