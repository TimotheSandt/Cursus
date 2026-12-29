from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.auth.security import hash_password, verify_password
from app.config import Settings
from app.models import AuthSession, Course, User
from tests.conftest import PASSWORD, register


def test_password_hash_roundtrip() -> None:
    stored = hash_password("correct horse")
    assert stored.startswith("scrypt$") and "correct horse" not in stored
    assert verify_password("correct horse", stored)
    assert not verify_password("autre chose", stored)
    assert not verify_password("x", "pas-un-hash")


def test_routes_require_an_account(anonymous_client: TestClient) -> None:
    for method, path in [
        ("get", "/api/courses"),
        ("get", "/api/documents"),
        ("get", "/api/settings"),
        ("get", "/api/auth/me"),
        ("post", "/api/chat"),
    ]:
        assert getattr(anonymous_client, method)(path).status_code == 401, path
    assert anonymous_client.get("/api/health").status_code == 200


def test_register_login_logout(anonymous_client: TestClient) -> None:
    c = anonymous_client
    me = register(c, "Alice@Example.com").get("/api/auth/me").json()
    assert me["email"] == "alice@example.com" and me["is_admin"] is True
    cookie = c.cookies.get("cursus_session")
    assert cookie

    assert c.post("/api/auth/logout").status_code == 204
    assert c.get("/api/auth/me").status_code == 401

    bad = c.post("/api/auth/login", json={"email": "alice@example.com", "password": "faux"})
    assert bad.status_code == 401
    ok = c.post("/api/auth/login", json={"email": "ALICE@example.com", "password": PASSWORD})
    assert ok.status_code == 200 and c.get("/api/auth/me").status_code == 200


def test_session_cookie_is_http_only_and_lax(anonymous_client: TestClient) -> None:
    response = anonymous_client.post(
        "/api/auth/register", json={"email": "a@example.com", "password": PASSWORD}
    )
    header = response.headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=lax" in header


def test_registration_rules(anonymous_client: TestClient, settings: Settings) -> None:
    c = anonymous_client
    register(c, "a@example.com")
    dup = c.post("/api/auth/register", json={"email": "A@example.com", "password": PASSWORD})
    assert dup.status_code == 409
    short = c.post("/api/auth/register", json={"email": "b@example.com", "password": "court"})
    assert short.status_code == 422
    not_email = c.post("/api/auth/register", json={"email": "pas-un-mail", "password": PASSWORD})
    assert not_email.status_code == 422

    settings.allow_registration = False
    closed = c.post("/api/auth/register", json={"email": "c@example.com", "password": PASSWORD})
    assert closed.status_code == 403


def test_only_first_account_or_admin_email_is_admin(
    new_client: Callable[[str], TestClient], settings: Settings
) -> None:
    assert new_client("premier@example.com").get("/api/auth/me").json()["is_admin"] is True
    assert new_client("second@example.com").get("/api/auth/me").json()["is_admin"] is False
    settings.admin_email = "Proprio@example.com"
    assert new_client("proprio@example.com").get("/api/auth/me").json()["is_admin"] is True


def test_admin_claims_data_created_before_accounts(
    anonymous_client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    with session_factory() as s:
        s.add(
            Course(topic="t", level="debutant", title="Ancien cours", description="d", provider="x")
        )
        s.commit()
    titles = [
        c["title"] for c in register(anonymous_client, "a@example.com").get("/api/courses").json()
    ]
    assert titles == ["Ancien cours"]


def test_login_attempts_are_limited(anonymous_client: TestClient) -> None:
    register(anonymous_client, "a@example.com").post("/api/auth/logout")
    for _ in range(10):
        anonymous_client.post("/api/auth/login", json={"email": "a@example.com", "password": "x"})
    good = anonymous_client.post(
        "/api/auth/login", json={"email": "a@example.com", "password": PASSWORD}
    )
    assert good.status_code == 429


def test_expired_session_is_refused(
    anonymous_client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    register(anonymous_client, "a@example.com")
    with session_factory() as s:
        from datetime import UTC, datetime, timedelta

        for auth in s.query(AuthSession):
            auth.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        s.commit()
    assert anonymous_client.get("/api/auth/me").status_code == 401


def test_cross_site_writes_are_refused(client: TestClient) -> None:
    response = client.post(
        "/api/courses", json={"topic": "x"}, headers={"Origin": "https://evil.example"}
    )
    assert response.status_code == 403


def test_allowed_origin_ignores_trailing_slash(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.main

    configured = Settings(cors_origins=["https://cursus.test/"])
    monkeypatch.setattr(app.main, "get_settings", lambda: configured)
    response = client.post(
        "/api/courses", json={"topic": ""}, headers={"Origin": "https://cursus.test"}
    )
    assert response.status_code == 422  # passe le contrôle d'origine, refusé par la validation


@pytest.mark.parametrize("path", ["/api/courses/{id}", "/api/lessons/{lesson}"])
def test_accounts_do_not_see_each_other(
    path: str,
    client: TestClient,
    new_client: Callable[[str], TestClient],
    fake_provider: object,
) -> None:
    from tests.conftest import PLAN, FakeProvider

    assert isinstance(fake_provider, FakeProvider)
    fake_provider.responses.extend(PLAN)
    created = client.post("/api/courses", json={"topic": "électricité"}).json()
    course = client.get(f"/api/courses/{created['id']}").json()
    other = new_client("intrus@example.com")
    url = path.format(id=course["id"], lesson=course["levels"][0]["modules"][1]["lessons"][0]["id"])
    assert client.get(url).status_code == 200
    assert other.get(url).status_code == 404
    assert other.get("/api/courses").json() == []


def test_users_are_stored_without_plain_password(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    with session_factory() as s:
        user = s.query(User).one()
        assert PASSWORD not in user.password_hash


def test_mobile_token_login(anonymous_client: TestClient) -> None:
    """MOB-02 : l'app mobile se connecte par jeton (en-tête Authorization), sans cookie."""
    c = anonymous_client
    register(c, "mobile@example.com")
    c.post("/api/auth/logout")
    c.cookies.clear()

    bad = c.post("/api/auth/token", json={"email": "mobile@example.com", "password": "faux"})
    assert bad.status_code == 401
    response = c.post("/api/auth/token", json={"email": "Mobile@example.com", "password": PASSWORD})
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == "mobile@example.com"
    assert "set-cookie" not in response.headers and not c.cookies

    headers = {"Authorization": f"Bearer {body['token']}"}
    assert c.get("/api/auth/me", headers=headers).json()["email"] == "mobile@example.com"
    assert c.get("/api/courses", headers=headers).status_code == 200
    assert c.get("/api/auth/me", headers={"Authorization": "Bearer faux"}).status_code == 401
    assert c.get("/api/auth/me", headers={"Authorization": body["token"]}).status_code == 401

    assert c.post("/api/auth/logout", headers=headers).status_code == 204
    assert c.get("/api/auth/me", headers=headers).status_code == 401


def test_mobile_token_is_rate_limited(anonymous_client: TestClient) -> None:
    c = anonymous_client
    for _ in range(10):
        c.post("/api/auth/token", json={"email": "x@example.com", "password": "faux"})
    blocked = c.post("/api/auth/token", json={"email": "x@example.com", "password": "faux"})
    assert blocked.status_code == 429
