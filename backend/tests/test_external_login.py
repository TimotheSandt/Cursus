"""Connexion avec Google, GitHub ou Discord (ACC-10)."""

from collections.abc import Callable, Iterator
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.auth import external
from app.config import Settings
from app.main import app
from app.models import LoginIdentity, LoginProvider, User
from tests.conftest import PASSWORD
from tests.fake_login import CLIENT_ID, SECRET, FakeServices

ACCESS = {"client_id": CLIENT_ID, "secret": SECRET}
EMAIL = "lea@example.com"


@pytest.fixture
def services(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeServices]:
    fake = FakeServices()
    monkeypatch.setattr(external, "transport", fake.transport())
    yield fake


@pytest.fixture
def admin(new_client: Callable[[str], TestClient], services: FakeServices) -> TestClient:
    """Administrateur qui a configuré les trois services."""
    client = new_client("admin@example.com")
    for kind in external.SERVICES:
        response = client.put(f"/api/admin/login-providers/{kind}", json=ACCESS)
        assert response.status_code == 200, response.text
    return client


@pytest.fixture
def visitor(admin: TestClient) -> TestClient:
    return TestClient(app, follow_redirects=False)


def go(
    client: TestClient,
    services: FakeServices,
    kind: str = "google",
    *,
    target: str = "/",
    link: bool = False,
) -> str:
    """Passe par le service et renvoie la page du site où l'on revient."""
    started = client.post(f"/api/auth/external/{kind}/start", json={"next": target, "link": link})
    assert started.status_code == 200, started.text
    code, state = services.accept(started.json()["url"])
    return back(client, kind, code=code, state=state)


def back(client: TestClient, kind: str, **query: str) -> str:
    response = client.get(
        f"/api/auth/external/{kind}/callback", params=query, follow_redirects=False
    )
    assert response.status_code == 303
    location = response.headers["location"]
    assert location.startswith("http://localhost:3000/")
    return location.removeprefix("http://localhost:3000")


def failure(path: str) -> str:
    return parse_qs(urlsplit(path).query)["erreur"][0]


# --- Configuration ----------------------------------------------------------------------------


def test_only_configured_services_are_offered(
    new_client: Callable[[str], TestClient], anonymous_client: TestClient, services: FakeServices
) -> None:
    admin = new_client("admin@example.com")
    assert anonymous_client.get("/api/auth/options").json()["providers"] == []
    start = anonymous_client.post("/api/auth/external/google/start", json={})
    assert start.status_code == 404
    saved = admin.put("/api/admin/login-providers/google", json=ACCESS)
    google = saved.json()[0]
    assert google["ready"] and google["client_id"] == CLIENT_ID and SECRET not in saved.text
    assert google["callback_url"] == "http://localhost:3000/api/auth/external/google/callback"
    assert anonymous_client.get("/api/auth/options").json()["providers"] == [
        {"kind": "google", "label": "Google"}
    ]
    admin.delete("/api/admin/login-providers/google")
    assert anonymous_client.get("/api/auth/options").json()["providers"] == []


def test_secret_is_encrypted_and_kept_when_not_given(
    admin: TestClient, session_factory: sessionmaker[Session], settings: Settings
) -> None:
    with session_factory() as s:
        row = s.get(LoginProvider, "google")
        assert row and SECRET not in row.secret
    again = admin.put("/api/admin/login-providers/google", json={"client_id": CLIENT_ID})
    assert again.status_code == 200 and again.json()[0]["ready"]
    # SECRET_KEY changée : le service n'est plus proposé au lieu d'échouer.
    settings.secret_key = Fernet.generate_key().decode()
    assert admin.get("/api/admin/login-providers").json()[0]["ready"] is False
    assert admin.get("/api/auth/options").json()["providers"] == []


def test_wrong_access_is_refused_when_saving(admin: TestClient, services: FakeServices) -> None:
    wrong = {"client_id": CLIENT_ID, "secret": "faux"}
    assert admin.put("/api/admin/login-providers/google", json=wrong).status_code == 422
    services.down = True  # pas de réponse : on enregistre quand même
    assert admin.put("/api/admin/login-providers/google", json=wrong).status_code == 200


def test_only_the_admin_configures(
    admin: TestClient, new_client: Callable[..., TestClient]
) -> None:
    other = new_client("autre@example.com")
    assert other.get("/api/admin/login-providers").status_code == 403
    assert other.put("/api/admin/login-providers/google", json=ACCESS).status_code == 403
    assert other.delete("/api/admin/login-providers/google").status_code == 403


# --- Connexion --------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["google", "github", "discord"])
def test_new_account_then_same_account(
    kind: str, visitor: TestClient, services: FakeServices
) -> None:
    assert go(visitor, services, kind, target="/salons/12?x=1") == "/salons/12?x=1"
    me = visitor.get("/api/auth/me").json()
    assert me["email"] == EMAIL and me["username"] is None and me["is_admin"] is False
    # L'e-mail peut changer chez le service : c'est toujours le même compte.
    services.person["email"] = "nouveau@example.com"
    other_browser = TestClient(app)
    assert go(other_browser, services, kind) == "/"
    assert other_browser.get("/api/auth/me").json()["id"] == me["id"]


def test_same_email_is_never_linked_alone(
    visitor: TestClient, services: FakeServices, new_client: Callable[[str], TestClient]
) -> None:
    owner = new_client(EMAIL).get("/api/auth/me").json()
    path = go(visitor, services, target="/cartes")
    assert path.startswith("/login?relier=google")
    assert visitor.get("/api/auth/me").status_code == 401
    waiting = visitor.get("/api/auth/external/pending").json()
    assert waiting == {"kind": "google", "label": "Google", "email": EMAIL, "next": "/cartes"}
    assert visitor.post("/api/auth/external/attach").status_code == 401
    visitor.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert visitor.post("/api/auth/external/attach").status_code == 204
    assert visitor.get("/api/auth/external/pending").status_code == 404
    fresh = TestClient(app)
    assert go(fresh, services) == "/"
    assert fresh.get("/api/auth/me").json()["id"] == owner["id"]


def test_pending_service_is_not_attached_to_another_account(
    visitor: TestClient, services: FakeServices, new_client: Callable[[str], TestClient]
) -> None:
    new_client(EMAIL)
    new_client("autre@example.com")
    go(visitor, services)
    visitor.post("/api/auth/login", json={"email": "autre@example.com", "password": PASSWORD})
    assert visitor.post("/api/auth/external/attach").status_code == 409


def test_unverified_email_is_refused(visitor: TestClient, services: FakeServices) -> None:
    services.person["verified"] = False
    for kind in external.SERVICES:
        assert failure(go(visitor, services, kind)) == "email"
    assert visitor.get("/api/auth/me").status_code == 401


def test_closed_registration_still_lets_linked_accounts_in(
    visitor: TestClient, services: FakeServices, settings: Settings
) -> None:
    go(visitor, services)
    visitor.get("/api/auth/me")
    settings.allow_registration = False
    assert go(TestClient(app), services) == "/"
    services.person = {"id": "43", "email": "tom@example.com", "verified": True}
    path = go(TestClient(app), services, target="/amis")
    assert failure(path) == "ferme" and "next=%2Famis" in path


def test_suspended_account_stays_out(
    admin: TestClient, visitor: TestClient, services: FakeServices
) -> None:
    go(visitor, services)
    user_id = visitor.get("/api/auth/me").json()["id"]
    admin.put(f"/api/admin/accounts/{user_id}", json={"suspended": True})
    fresh = TestClient(app)
    assert failure(go(fresh, services)) == "suspendu"
    assert fresh.get("/api/auth/me").status_code == 401


def test_return_must_match_the_browser_that_started(
    visitor: TestClient, services: FakeServices
) -> None:
    url = visitor.post("/api/auth/external/google/start", json={}).json()["url"]
    code, state = services.accept(url)
    # Lien de retour ouvert par quelqu'un d'autre, mauvais state, mauvais service.
    assert failure(back(TestClient(app), "google", code=code, state=state)) == "expire"
    assert failure(back(visitor, "google", code=code, state="autre")) == "expire"
    url = visitor.post("/api/auth/external/google/start", json={}).json()["url"]
    code, state = services.accept(url)
    assert failure(back(visitor, "github", code=code, state=state)) == "expire"
    assert visitor.get("/api/auth/me").status_code == 401


def test_flow_expires(
    visitor: TestClient, services: FakeServices, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(external, "FLOW_TTL", -1)
    url = visitor.post("/api/auth/external/google/start", json={}).json()["url"]
    visitor.cookies.set("cursus_service", "illisible", path="/api/auth/external")
    code, state = services.accept(url)
    assert failure(back(visitor, "google", code=code, state=state)) == "expire"


def test_refusal_and_outage(visitor: TestClient, services: FakeServices) -> None:
    def state() -> str:
        url = visitor.post("/api/auth/external/google/start", json={}).json()["url"]
        return services.accept(url)[1]

    assert failure(back(visitor, "google", error="access_denied", state=state())) == "annule"
    assert failure(back(visitor, "google", code="inventé", state=state())) == "echec"
    services.down = True
    assert failure(go(visitor, services)) == "echec"


@pytest.mark.parametrize("target", ["https://evil.example", "evil", "/\r\nSet-Cookie: a=b", "/é"])
def test_next_page_stays_on_the_site(
    target: str, visitor: TestClient, services: FakeServices
) -> None:
    assert go(visitor, services, target=target) == "/settings?welcome=1"


def test_double_slash_stays_on_the_site(visitor: TestClient, services: FakeServices) -> None:
    # `back` vérifie que l'adresse commence par celle du site.
    assert go(visitor, services, target="//evil.example") == "//evil.example"


def test_long_next_page_fits_in_the_cookie(visitor: TestClient) -> None:
    target = "/connexion-claude?state=" + "a" * (external.MAX_NEXT - 24)
    response = visitor.post("/api/auth/external/google/start", json={"next": target})
    assert response.status_code == 200
    assert len(response.headers["set-cookie"]) < 4096


# --- Relier depuis Réglages -------------------------------------------------------------------


def test_link_and_unlink_from_settings(
    admin: TestClient, services: FakeServices, new_client: Callable[[str], TestClient]
) -> None:
    client = new_client("moi@example.com")
    assert go(client, services, link=True) == "/settings#connexion"
    google = client.get("/api/auth/external").json()[0]
    assert google["email"] == EMAIL and google["can_detach"]
    fresh = TestClient(app)
    go(fresh, services)
    assert fresh.get("/api/auth/me").json()["email"] == "moi@example.com"
    # Déjà pris par un autre compte Cursus.
    other = new_client("autre@example.com")
    assert failure(go(other, services, link=True)) == "autre-compte"
    # Un seul compte Google à la fois.
    services.person["id"] = "77"
    assert failure(go(client, services, link=True)) == "deja-relie"
    assert client.delete("/api/auth/external/google").status_code == 204
    assert client.get("/api/auth/external").json()[0]["email"] is None


def test_linking_needs_the_same_session(
    admin: TestClient, services: FakeServices, new_client: Callable[[str], TestClient]
) -> None:
    anonymous = TestClient(app).post("/api/auth/external/google/start", json={"link": True})
    assert anonymous.status_code == 401
    client = new_client("moi@example.com")
    url = client.post("/api/auth/external/google/start", json={"link": True}).json()["url"]
    code, state = services.accept(url)
    client.post("/api/auth/logout")
    assert failure(back(client, "google", code=code, state=state)) == "expire"


def test_last_way_in_is_kept(
    admin: TestClient, visitor: TestClient, services: FakeServices
) -> None:
    go(visitor, services)
    assert visitor.delete("/api/auth/external/google").status_code == 409
    go(visitor, services, "github", link=True)
    # Un service retiré du site ne compte pas comme moyen de se connecter.
    admin.delete("/api/admin/login-providers/github")
    assert visitor.delete("/api/auth/external/google").status_code == 409
    admin.put("/api/admin/login-providers/github", json=ACCESS)
    assert visitor.delete("/api/auth/external/google").status_code == 204


def test_account_without_password(
    admin: TestClient,
    visitor: TestClient,
    services: FakeServices,
    session_factory: sessionmaker[Session],
) -> None:
    go(visitor, services)
    for password in ("", "None", "!"):
        login = {"email": EMAIL, "password": password}
        assert TestClient(app).post("/api/auth/login", json=login).status_code == 401
    # Lien de l'administrateur : un mot de passe, et les services reliés sont retirés.
    user_id = visitor.get("/api/auth/me").json()["id"]
    token = admin.post(f"/api/admin/accounts/{user_id}/password-link").json()["token"]
    TestClient(app).post("/api/auth/reset", json={"token": token, "password": PASSWORD})
    with session_factory() as s:
        assert s.query(LoginIdentity).count() == 0
    login = {"email": EMAIL, "password": PASSWORD}
    assert TestClient(app).post("/api/auth/login", json=login).status_code == 200


def test_deleting_the_account_frees_the_service(
    admin: TestClient,
    visitor: TestClient,
    services: FakeServices,
    session_factory: sessionmaker[Session],
) -> None:
    go(visitor, services)
    user_id = visitor.get("/api/auth/me").json()["id"]
    admin.post(f"/api/admin/accounts/{user_id}/delete", json={"confirm": EMAIL})
    with session_factory() as s:
        s.query(LoginIdentity).filter_by(user_id=user_id).delete()  # SQLite : pas de CASCADE
        assert s.get(User, user_id) is None
        s.commit()
    assert go(TestClient(app), services) == "/settings?welcome=1"


def test_same_email_as_an_account_without_password(
    visitor: TestClient, services: FakeServices
) -> None:
    go(visitor, services, "google")
    assert failure(go(TestClient(app), services, "github")) == "autre-service"
    assert go(visitor, services, "github", link=True) == "/settings#connexion"
    assert go(TestClient(app), services, "github") == "/"


def test_choose_a_first_password(visitor: TestClient, services: FakeServices) -> None:
    go(visitor, services)
    assert visitor.get("/api/auth/me").json()["has_password"] is False
    weak = visitor.put("/api/auth/password", json={"password": "azerty"})
    assert weak.status_code == 422
    assert visitor.put("/api/auth/password", json={"password": PASSWORD}).status_code == 204
    assert visitor.get("/api/auth/me").json()["has_password"] is True
    # Ensuite, l'actuel est redemandé.
    again = visitor.put("/api/auth/password", json={"password": PASSWORD + "-2"})
    assert again.status_code == 422
    login = {"email": EMAIL, "password": PASSWORD}
    assert TestClient(app).post("/api/auth/login", json=login).status_code == 200
    assert visitor.delete("/api/auth/external/google").status_code == 204
