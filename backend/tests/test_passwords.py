"""Mots de passe : règles, changement et réglage de l'espace admin (ACC-08, ACC-09, ADM-07)."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.auth import passwords
from app.main import app
from tests.conftest import PASSWORD

NEW = "girafe-violon-nuage-42"
NewClient = Callable[[str], TestClient]


@pytest.mark.parametrize(
    "password",
    [
        "x7Gk2pQz9Lm",  # 11 caractères
        "motdepasse123",
        "azertyuiop123456",
        "password12345",
        "aaaaaaaaaaaaaaaa",
        "bonjourbonjour",
        "zoe.lambertin",
        "Lambertin2024",
        "zozodu33zozodu33",
    ],
)
def test_weak_password_is_refused(password: str) -> None:
    with pytest.raises(passwords.WeakPassword):
        passwords.check(password, False, "zoe.lambertin@example.com", "zozodu33")


@pytest.mark.parametrize("password", [PASSWORD, NEW, "x7Gk2pQz9LmV", "é" * 5 + NEW, NEW * 9])
def test_strong_password_is_accepted(password: str) -> None:
    passwords.check(password, False, "zoe.lambertin@example.com", "zozodu33")


def _register(email: str, username: str, password: str) -> Any:
    body = {"email": email, "username": username, "password": password}
    return TestClient(app).post("/api/auth/register", json=body)


def test_admin_allows_weak_passwords(client: TestClient, anonymous_client: TestClient) -> None:
    options = TestClient(app).get("/api/auth/options").json()
    assert options["password_min_length"] == 12 and options["weak_passwords_allowed"] is False
    refused = _register("zoe@example.com", "zoe", "motdepasse123")
    assert refused.status_code == 422 and "deviner" in refused.json()["detail"]

    # Un réglage ne touche pas l'autre.
    site = client.put("/api/admin/site", json={"allow_weak_passwords": True}).json()
    assert (site["allow_weak_passwords"], site["registration_open"]) == (True, True)
    assert site["actions"][0]["text"] == "Mots de passe faibles autorisés"
    options = TestClient(app).get("/api/auth/options").json()
    assert options["password_min_length"] == 4 and options["weak_passwords_allowed"] is True
    assert _register("zoe@example.com", "zoe", "abc").status_code == 422
    assert _register("zoe@example.com", "zoe", "abcd").status_code == 201

    # Option retirée : le compte au mot de passe faible se connecte toujours.
    client.put("/api/admin/site", json={"allow_weak_passwords": False})
    login = {"email": "zoe@example.com", "password": "abcd"}
    assert TestClient(app).post("/api/auth/login", json=login).status_code == 200
    assert _register("max@example.com", "max", "abcd").status_code == 422


def test_only_the_admin_sets_the_option(client: TestClient, new_client: NewClient) -> None:
    other = new_client("ami@example.com")
    body = {"allow_weak_passwords": True}
    assert other.put("/api/admin/site", json=body).status_code == 403


def test_reset_link_survives_a_weak_password(client: TestClient, new_client: NewClient) -> None:
    other = new_client("ami@example.com")
    token = client.post("/api/admin/accounts/2/password-link").json()["token"]
    weak = other.post("/api/auth/reset", json={"token": token, "password": "motdepasse123"})
    assert weak.status_code == 422 and "deviner" in weak.json()["detail"]
    assert other.get("/api/auth/me").status_code == 200  # rien n'a changé
    assert other.post("/api/auth/reset", json={"token": token, "password": NEW}).status_code == 204


def _change(client: TestClient, current: str, password: str) -> Any:
    body = {"current_password": current, "password": password}
    return client.put("/api/auth/password", json=body)


def test_change_password_closes_the_other_sessions(new_client: NewClient) -> None:
    here = new_client("ami@example.com")
    login = {"email": "ami@example.com", "password": PASSWORD}
    elsewhere = TestClient(app)
    assert elsewhere.post("/api/auth/login", json=login).status_code == 200

    assert _change(here, "faux", NEW).status_code == 422
    assert _change(here, PASSWORD, "motdepasse123").status_code == 422
    assert elsewhere.get("/api/auth/me").status_code == 200
    assert _change(here, PASSWORD, NEW).status_code == 204

    assert here.get("/api/auth/me").status_code == 200
    assert elsewhere.get("/api/auth/me").status_code == 401
    assert elsewhere.post("/api/auth/login", json=login).status_code == 401
    login["password"] = NEW
    assert elsewhere.post("/api/auth/login", json=login).status_code == 200


def test_change_password_touches_only_its_account(
    client: TestClient, new_client: NewClient
) -> None:
    assert TestClient(app).put("/api/auth/password", json={}).status_code == 401
    other = new_client("ami@example.com")
    assert _change(other, PASSWORD, NEW).status_code == 204
    assert client.get("/api/auth/me").status_code == 200
    login = {"email": "eleve@example.com", "password": PASSWORD}
    assert TestClient(app).post("/api/auth/login", json=login).status_code == 200


def test_change_password_attempts_are_limited(client: TestClient) -> None:
    for _ in range(10):
        _change(client, "faux", NEW)
    assert _change(client, PASSWORD, NEW).status_code == 429
