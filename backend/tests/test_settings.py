from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.ai.base import AIError
from app.ai.claude import ClaudeProvider
from app.ai.registry import UserKeys, build_provider, default_provider, list_providers
from app.auth import crypto
from app.config import Settings
from app.models import UserSettings
from tests.conftest import TEST_SECRET_KEY


def test_encryption_roundtrip_and_wrong_key() -> None:
    stored = crypto.encrypt(TEST_SECRET_KEY, "sk-ant-api03-secret")
    assert "secret" not in stored
    assert crypto.decrypt(TEST_SECRET_KEY, stored) == "sk-ant-api03-secret"
    other = "YXV0cmUtY2xlLWNoaWZmcmVtZW50LWN1cnN1cy0wMDI="
    with pytest.raises(crypto.KeyStoreError):
        crypto.decrypt(other, stored)
    with pytest.raises(crypto.KeyStoreError, match="SECRET_KEY"):
        crypto.encrypt(None, "x")


def test_server_subscription_is_admin_only() -> None:
    settings = Settings(claude_code_oauth_token="token-du-serveur", gemini_api_key="cle-serveur")
    admin = [p.name for p in list_providers(settings, True, UserKeys())]
    user = [p.name for p in list_providers(settings, False, UserKeys())]
    assert admin == ["claude", "anthropic", "gemini"] and user == ["anthropic", "gemini"]
    with pytest.raises(AIError, match="propriétaire"):
        build_provider("claude", settings, False, UserKeys())
    # Un utilisateur sans clé n'utilise pas la clé Gemini du serveur.
    with pytest.raises(AIError, match="Gemini"):
        build_provider("gemini", settings, False, UserKeys())
    assert build_provider("gemini", settings, True, UserKeys()).name == "gemini"
    assert default_provider(settings, False, UserKeys(gemini="k")) == "gemini"


def test_user_api_key_never_falls_back_to_server_token() -> None:
    provider = ClaudeProvider("m", api_key="sk-ant-utilisateur")
    assert provider._env == {
        "CLAUDE_CODE_OAUTH_TOKEN": "",
        "ANTHROPIC_API_KEY": "sk-ant-utilisateur",
    }
    with pytest.raises(ValueError):
        ClaudeProvider("m", api_key="a", oauth_token="b")


def test_keys_are_encrypted_masked_and_per_account(
    client: TestClient,
    new_client: Callable[[str], TestClient],
    session_factory: sessionmaker[Session],
) -> None:
    out = client.put("/api/settings/keys", json={"anthropic": "sk-ant-api03-abcd1234"}).json()
    status = {k["name"]: k for k in out["keys"]}
    assert status["anthropic"] == {"name": "anthropic", "is_set": True, "hint": "1234"}
    assert "sk-ant-api03-abcd1234" not in str(out)
    assert {p["name"]: p["configured"] for p in out["providers"]}["anthropic"] is True

    with session_factory() as s:
        stored = s.query(UserSettings).one()
        assert stored.anthropic_api_key and "abcd1234" not in stored.anthropic_api_key

    other = new_client("autre@example.com").get("/api/settings").json()
    assert {k["name"]: k["is_set"] for k in other["keys"]} == {"anthropic": False, "gemini": False}
    assert "claude" not in {p["name"] for p in other["providers"]}

    cleared = client.put("/api/settings/keys", json={"anthropic": ""}).json()
    assert {k["name"]: k["is_set"] for k in cleared["keys"]}["anthropic"] is False


def test_provider_choice_is_per_account(
    client: TestClient, new_client: Callable[[str], TestClient]
) -> None:
    assert client.put("/api/settings", json={"provider": "gemini"}).json()["provider"] == "gemini"
    assert client.put("/api/settings", json={"provider": "autre"}).status_code == 422
    other = new_client("autre@example.com")
    assert other.put("/api/settings", json={"provider": "claude"}).status_code == 422
    assert client.get("/api/settings").json()["provider"] == "gemini"


def test_keys_cannot_be_saved_without_secret_key(client: TestClient, settings: Settings) -> None:
    settings.secret_key = None
    assert client.get("/api/settings").json()["can_store_keys"] is False
    response = client.put("/api/settings/keys", json={"gemini": "AIza-test"})
    assert response.status_code == 503 and "SECRET_KEY" in response.json()["detail"]


def test_user_without_key_gets_a_clear_message(
    anonymous_client: TestClient, new_client: Callable[[str], TestClient]
) -> None:
    new_client("admin@example.com")
    user = new_client("eleve@example.com")
    response = user.post("/api/courses", json={"topic": "électricité"})
    assert response.status_code == 503
    assert "Réglages" in response.json()["detail"]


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
