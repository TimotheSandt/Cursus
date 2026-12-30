"""Espace d'administration : comptes, partage bloqué, cours retirés, signalements, site."""

import asyncio
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.ai import pool
from app.ai.base import AIUnavailable
from app.ai.registry import AIContext
from app.config import Settings
from app.models import (
    AIGrant,
    AITurn,
    Course,
    CourseAuthor,
    CourseReader,
    PasswordReset,
    QuizRoom,
    TriviaQuestion,
    TriviaReport,
    User,
    XPEvent,
)
from tests.conftest import LEVEL_CONTENT, PASSWORD, PLAN, FakeProvider, outline
from tests.test_ai_sharing import SHARES, ai_calls, ai_of, connect, people, share

People = tuple[TestClient, TestClient, TestClient]
__all__ = ["ai_calls", "people"]  # fixtures reprises
ROOM = {"kind": "mix", "seconds": 20, "shared_ai": True}
Make = Callable[[str], TestClient]
OK = {"allowed": True, "reason": ""}


@pytest.fixture(autouse=True)
def cascades(session_factory: sessionmaker[Session]) -> Iterator[None]:
    """SQLite n'applique les CASCADE que si on le demande (PostgreSQL toujours)."""
    engine = session_factory.kw["bind"]
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def _on(connection: Any, _: Any) -> None:
            connection.execute("PRAGMA foreign_keys=ON")

        engine.dispose()  # base en mémoire : recréée avec la nouvelle connexion
        from app.db import Base

        Base.metadata.create_all(engine)
    yield


def _accounts(admin: TestClient) -> dict[str, dict[str, Any]]:
    return {a["email"]: a for a in admin.get("/api/admin/accounts").json()}


def _public_course(author: TestClient, factory: sessionmaker[Session], fake: FakeProvider) -> int:
    """Parcours de `author` mis au catalogue (la publication elle-même : test_sharing.py)."""
    fake.responses.extend([outline("debutant"), PLAN[1], *LEVEL_CONTENT])
    body = {"topic": "électricité", "generate_all": True}
    course_id = int(author.post("/api/courses", json=body).json()["id"])
    with factory() as s:
        s.execute(update(Course).where(Course.id == course_id).values(visibility="public"))
        s.commit()
    return course_id


def test_only_the_admin_gets_in(client: TestClient, new_client: Make) -> None:
    other = new_client("ami@example.com")
    calls = [
        ("GET", "/accounts", None),
        ("PUT", "/accounts/1", {"suspended": True}),
        ("POST", "/accounts/1/password-link", None),
        ("POST", "/accounts/1/delete", {"confirm": "eleve@example.com"}),
        ("GET", "/courses", None),
        ("POST", "/courses/1/remove", {"reason": "parce que"}),
        ("POST", "/courses/1/allow", None),
        ("POST", "/courses/1/dismiss", None),
        ("GET", "/reports", None),
        ("POST", "/questions/1", {"keep": True}),
        ("GET", "/site", None),
        ("PUT", "/site", {"registration_open": False}),
    ]
    for method, path, body in calls:
        assert other.request(method, f"/api/admin{path}", json=body).status_code == 403, path
    # Et l'administrateur ne peut pas s'enfermer dehors.
    assert client.put("/api/admin/accounts/1", json={"suspended": True}).status_code == 409
    body = {"confirm": "eleve@example.com"}
    assert client.post("/api/admin/accounts/1/delete", json=body).status_code == 409


def test_accounts_show_counts_and_last_visit(
    client: TestClient,
    new_client: Make,
    session_factory: sessionmaker[Session],
    fake_provider: FakeProvider,
) -> None:
    author, reader = new_client("auteur@example.com"), new_client("ami@example.com")
    course_id = _public_course(author, session_factory, fake_provider)
    reader.post(f"/api/courses/{course_id}/follow")
    seen = _accounts(client)["auteur@example.com"]
    assert (seen["courses"], seen["shared"], seen["public"], seen["followers"]) == (1, 1, 1, 1)
    assert seen["last_seen_at"] is not None


def test_blocked_account_cannot_share_and_leaves_the_catalog(
    client: TestClient,
    new_client: Make,
    session_factory: sessionmaker[Session],
    fake_provider: FakeProvider,
) -> None:
    author, reader = new_client("auteur@example.com"), new_client("ami@example.com")
    friend = new_client("proche@example.com")
    course_id = _public_course(author, session_factory, fake_provider)
    url = f"/api/courses/{course_id}"
    token = author.post(f"{url}/sharing/link").json()["link_token"]
    author.post(f"{url}/sharing/accounts", json={"email": "proche@example.com"})
    reader.post(f"{url}/follow")

    assert client.put("/api/admin/accounts/2", json={"sharing_blocked": True}).status_code == 200
    assert author.get("/api/auth/me").json()["sharing_blocked"] is True
    assert client.get("/api/catalog").json() == []
    assert reader.get(url).status_code == 404
    assert reader.post(f"/api/shared/{token}").status_code == 404
    assert friend.get(url).status_code == 200  # accès donné à un compte précis : gardé
    assert author.get(url).status_code == 200  # il continue d'apprendre seul

    room = {"kind": "melange", "theme": None, "subject": "", "seconds": 20}
    for path, body in (
        (f"{url}/sharing/link", None),
        (f"{url}/sharing/accounts", {"email": "ami@example.com"}),
        (f"{url}/sharing/reshare", None),
        (f"{url}/publish", None),
        ("/api/exercises/1/shares", {"email": "ami@example.com"}),
        ("/api/rooms", room),
        ("/api/rooms/ABCDEF/invites", {"username": "ami"}),
    ):
        assert author.post(path, json=body).status_code == 403, path

    client.put("/api/admin/accounts/2", json={"sharing_blocked": False})
    assert author.post(f"{url}/sharing/link").status_code == 200


def test_block_during_the_publication_check_wins(
    client: TestClient,
    new_client: Make,
    session_factory: sessionmaker[Session],
    fake_provider: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.courses import sharing
    from tests.conftest import finish_course

    author = new_client("auteur@example.com")
    course_id = _public_course(author, session_factory, fake_provider)
    finish_course(author, course_id)
    author.delete(f"/api/courses/{course_id}/publish")

    async def verdict(*_: Any) -> sharing.PublishCheck:
        client.put("/api/admin/accounts/2", json={"sharing_blocked": True})
        return sharing.PublishCheck(allowed=True, reason="")

    monkeypatch.setattr(sharing, "generate", verdict)
    assert author.post(f"/api/courses/{course_id}/publish").status_code == 422
    assert client.get("/api/catalog").json() == []


def test_suspended_account_is_logged_out_until_reactivated(
    client: TestClient, new_client: Make
) -> None:
    other = new_client("ami@example.com")
    login = {"email": "ami@example.com", "password": PASSWORD}
    client.put("/api/admin/accounts/2", json={"suspended": True})
    assert other.get("/api/auth/me").status_code == 401
    assert other.post("/api/auth/login", json=login).status_code == 403
    # Un mauvais mot de passe ne dit pas que le compte est suspendu.
    assert other.post("/api/auth/login", json={**login, "password": "non"}).status_code == 401
    client.put("/api/admin/accounts/2", json={"suspended": False})
    assert other.post("/api/auth/login", json=login).status_code == 200


def test_password_link_works_once(
    client: TestClient, new_client: Make, session_factory: sessionmaker[Session]
) -> None:
    other = new_client("ami@example.com")

    def link() -> str:
        return str(client.post("/api/admin/accounts/2/password-link").json()["token"])

    old, token = link(), link()
    new = "un-nouveau-mot-de-passe"
    assert other.post("/api/auth/reset", json={"token": old, "password": new}).status_code == 404
    assert other.post("/api/auth/reset", json={"token": token, "password": "court"}).is_error
    assert other.post("/api/auth/reset", json={"token": token, "password": new}).status_code == 204
    assert other.post("/api/auth/reset", json={"token": token, "password": new}).status_code == 404
    assert other.get("/api/auth/me").status_code == 401  # sessions ouvertes fermées
    login = {"email": "ami@example.com", "password": PASSWORD}
    assert other.post("/api/auth/login", json=login).status_code == 401
    assert other.post("/api/auth/login", json={**login, "password": new}).status_code == 200

    late = link()
    with session_factory() as s:
        s.execute(update(PasswordReset).values(expires_at=datetime.now(UTC) - timedelta(hours=1)))
        s.commit()
    assert other.post("/api/auth/reset", json={"token": late, "password": new}).status_code == 404


@pytest.mark.parametrize("keep", [True, False])
def test_delete_account_with_or_without_its_public_courses(
    client: TestClient,
    new_client: Make,
    session_factory: sessionmaker[Session],
    fake_provider: FakeProvider,
    before_usernames: Callable[[TestClient], TestClient],
    keep: bool,
) -> None:
    author, reader = (
        before_usernames(new_client("auteur@example.com")),
        new_client("ami@example.com"),
    )
    course_id = _public_course(author, session_factory, fake_provider)
    fake_provider.responses.extend(PLAN)
    private_id = author.post("/api/courses", json={"topic": "secret"}).json()["id"]
    client.post(f"/api/courses/{course_id}/follow")
    course = reader.post(f"/api/courses/{course_id}/follow").json()
    lesson_id = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    reader.post(f"/api/lessons/{lesson_id}/progress", json={"correct": 1, "total": 1})

    client.post("/api/admin/accounts/2/password-link")
    client.put("/api/admin/accounts/2", json={"suspended": True})
    client.put("/api/admin/accounts/2", json={"suspended": False})
    url = "/api/admin/accounts/2/delete"
    assert client.post(url, json={"confirm": "autre"}).status_code == 422
    body = {"confirm": "auteur@example.com", "keep_public": keep}
    assert client.post(url, json=body).status_code == 204
    assert author.get("/api/auth/me").status_code == 401
    assert "auteur@example.com" not in _accounts(client)
    with session_factory() as s:
        assert s.get(Course, private_id) is None
        readers = set(s.scalars(select(CourseReader.user_id)))
    if keep:
        assert client.get(f"/api/courses/{course_id}").json()["role"] == "owner"
        assert reader.get(f"/api/lessons/{lesson_id}").json()["completed"] is True
        assert readers == {3}
    else:
        assert reader.get(f"/api/courses/{course_id}").status_code == 404
        assert readers == set()
    # L'e-mail du compte supprimé ne reste pas dans le journal.
    texts = [a["text"] for a in client.get("/api/admin/site").json()["actions"]]
    assert texts[0].startswith("Compte n° 2 supprimé") and "auteur@" not in " ".join(texts)


def test_removed_course_tells_its_author_and_stays_out(
    client: TestClient,
    new_client: Make,
    session_factory: sessionmaker[Session],
    fake_provider: FakeProvider,
) -> None:
    author, reader = new_client("auteur@example.com"), new_client("ami@example.com")
    course_id = _public_course(author, session_factory, fake_provider)
    fake_provider.responses.extend(PLAN)
    private_id = author.post("/api/courses", json={"topic": "secret"}).json()["id"]
    url = f"/api/courses/{course_id}"
    reader.post(f"{url}/follow")

    # Un cours privé n'est ni listé ni touché.
    assert [c["id"] for c in client.get("/api/admin/courses").json()] == [course_id]
    body = {"reason": "Contenu faux"}
    assert client.post(f"/api/admin/courses/{private_id}/remove", json=body).status_code == 404

    assert client.post(f"/api/admin/courses/{course_id}/remove", json=body).status_code == 204
    assert reader.get(url).status_code == 404
    assert author.get(url).json()["removed_reason"] == "Contenu faux"
    refused = author.post(f"{url}/sharing/link")
    assert refused.status_code == 409 and "Contenu faux" in refused.json()["detail"]
    assert author.post(f"{url}/publish").status_code == 409
    accounts = {"email": "ami@example.com"}
    assert author.post(f"{url}/sharing/accounts", json=accounts).status_code == 409

    client.post(f"/api/admin/courses/{course_id}/allow")
    assert author.post(f"{url}/sharing/link").status_code == 200


def test_course_reports_reach_the_admin(
    client: TestClient,
    new_client: Make,
    session_factory: sessionmaker[Session],
    fake_provider: FakeProvider,
) -> None:
    author, reader = new_client("auteur@example.com"), new_client("ami@example.com")
    course_id = _public_course(author, session_factory, fake_provider)
    url = f"/api/courses/{course_id}/report"
    assert author.post(url, json={"reason": "le mien"}).status_code == 409
    assert reader.post(url, json={"reason": "  "}).status_code == 422
    for reason in ("Une erreur", "Une erreur au module 2"):
        assert reader.post(url, json={"reason": reason}).status_code == 204
    [found] = client.get("/api/admin/reports").json()["courses"]
    assert found["reasons"] == ["Une erreur au module 2"]
    client.post(f"/api/admin/courses/{course_id}/dismiss")
    assert client.get("/api/admin/reports").json()["courses"] == []
    assert len(client.get("/api/catalog").json()) == 1

    # Un cours qu'on ne voit pas ne se signale pas.
    author.delete(f"/api/courses/{course_id}/publish")
    assert reader.post(url, json={"reason": "encore"}).status_code == 404


@pytest.mark.parametrize("keep", [True, False])
def test_reported_question_is_kept_or_hidden(
    client: TestClient, new_client: Make, session_factory: sessionmaker[Session], keep: bool
) -> None:
    new_client("ami@example.com")
    with session_factory() as s:
        for i in (1, 2):
            s.add(
                TriviaQuestion(
                    id=i,
                    theme="monde",
                    difficulty=1,
                    kind="qcm",
                    question=f"Question {i} ?",
                    choices=["Sydney", "Canberra"],
                    correct_index=1,
                    explanation="…",
                    fingerprint=str(i),
                    status="hidden",
                )
            )
        s.flush()
        s.add(TriviaReport(user_id=2, question_id=1, reason="Fausse"))
        # Retirée par l'administrateur lui-même : rien à décider.
        s.add(TriviaReport(user_id=1, question_id=2, reason=""))
        s.commit()
    [found] = client.get("/api/admin/reports").json()["questions"]
    assert (found["question_id"], found["answer"], found["hidden"]) == (1, "Canberra", True)
    client.post("/api/admin/questions/1", json={"keep": keep})
    assert client.get("/api/admin/reports").json()["questions"] == []
    with session_factory() as s:
        question = s.get(TriviaQuestion, 1)
        assert question is not None and question.status == ("active" if keep else "hidden")


def test_admin_closes_registrations(client: TestClient, new_client: Make) -> None:
    assert client.get("/api/admin/site").json()["registration_open"] is True
    client.put("/api/admin/site", json={"registration_open": False})
    body = {"email": "tard@example.com", "password": PASSWORD, "username": "tard"}
    assert client.post("/api/auth/register", json=body).status_code == 403
    client.put("/api/admin/site", json={"registration_open": True})
    new_client("tard@example.com")
    texts = [a["text"] for a in client.get("/api/admin/site").json()["actions"]]
    assert texts == ["Inscriptions ouvertes", "Inscriptions fermées"]


def test_visit_is_noted_at_most_every_few_minutes(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    def seen() -> datetime | None:
        with session_factory() as s:
            return s.scalar(select(User.last_seen_at).where(User.id == 1))

    client.get("/api/auth/me")
    first = seen()
    client.get("/api/auth/me")
    assert first is not None and seen() == first


def test_blocked_or_suspended_account_and_its_lent_ai(
    people: People,
    ai_calls: list[Any],
    session_factory: sessionmaker[Session],
    settings: Settings,
) -> None:
    """Bloqué : plus de nouveau prêt, les prêts acceptés restent. Suspendu : ils s'arrêtent."""
    admin, lea, maxou = people
    conn_id = connect(lea)
    accepted = share(lea, conn_id, username="max")
    maxou.post(f"{SHARES}/{accepted}/accept")
    share(lea, conn_id, username="timothe")
    ai = ai_of(session_factory, settings, "max")
    assert ai is not None

    admin.put("/api/admin/accounts/2", json={"sharing_blocked": True})
    body = {"connection_id": conn_id, "username": "timothe", "limit_usd": 5}
    assert lea.post(SHARES, json=body).status_code == 403
    assert [g["username"] for g in lea.get(SHARES).json()["given"]] == ["max"]
    asyncio.run(ai.main.complete_json("s", "p", {}))

    # Prêteuse ou emprunteur suspendu : même un travail déjà lancé s'arrête.
    for user_id in (2, 3):
        url = f"/api/admin/accounts/{user_id}"
        admin.put(url, json={"suspended": True})
        with pytest.raises(AIUnavailable):
            asyncio.run(ai.main.complete_json("s", "p", {}))
        admin.put(url, json={"suspended": False})
    asyncio.run(ai.main.complete_json("s", "p", {}))


def test_blocked_account_keeps_friends_and_suspended_one_leaves_the_ranking(
    people: People, session_factory: sessionmaker[Session]
) -> None:
    admin, lea, maxou = people
    lea.post("/api/friends", json={"username": "timothe"})
    admin.post("/api/friends/2/accept")
    lea.post("/api/friends", json={"username": "max"})
    assert [p["username"] for p in maxou.get("/api/friends").json()["received"]] == ["lea"]
    lea.put("/api/leaderboard/site", json={"joined": True})

    admin.put("/api/admin/accounts/2", json={"sharing_blocked": True})
    assert maxou.get("/api/friends").json()["received"] == []
    assert lea.post("/api/friends", json={"username": "max"}).status_code == 403
    assert [f["username"] for f in lea.get("/api/friends").json()["friends"]] == ["timothe"]

    def ranked() -> list[str]:
        rows = maxou.get("/api/leaderboard", params={"scope": "site"}).json()["rows"]
        return [r["username"] for r in rows]

    with session_factory() as s:
        day = datetime.now(UTC).date().isoformat()
        s.add(XPEvent(user_id=2, reason="lesson", day=day, amount=20))
        s.commit()
    assert ranked() == ["lea"]
    admin.put("/api/admin/accounts/2", json={"suspended": True})
    assert ranked() == []


def test_blocked_or_deleted_creator_and_co_authors(
    people: People, session_factory: sessionmaker[Session]
) -> None:
    admin, lea, maxou = people
    connect(maxou)
    with session_factory() as s:
        course = Course(
            user_id=2,
            topic="électricité",
            title="Électricité",
            level="debutant",
            description="",
            provider="",
        )
        s.add(course)
        s.commit()
        course_id = course.id
    authors = f"/api/courses/{course_id}/authors"
    for name in ("timothe", "max"):
        assert lea.post(authors, json={"username": name}).status_code == 201
    invitation = f"/api/author-invitations/{course_id}/accept"

    # Un compte bloqué peut rejoindre le cours, sans y prêter son IA.
    admin.put("/api/admin/accounts/3", json={"sharing_blocked": True})
    assert maxou.post(invitation, json={"lends": True}).status_code == 403
    assert maxou.post(invitation, json={"lends": False}).status_code == 200
    assert maxou.put(f"{authors}/me", json={"lends": True}).status_code == 403
    admin.put("/api/admin/accounts/3", json={"sharing_blocked": False})
    assert maxou.put(f"{authors}/me", json={"lends": True}).status_code == 200

    # Créatrice bloquée : plus d'invitation, celles sans réponse tombent, les auteurs restent.
    admin.put("/api/admin/accounts/2", json={"sharing_blocked": True})
    assert admin.get("/api/author-invitations").json() == []
    assert lea.post(authors, json={"username": "timothe"}).status_code == 403
    assert [a["username"] for a in lea.get(authors).json()["authors"]] == ["lea", "max"]

    # Cours retiré par l'administrateur : pas de nouvel auteur non plus.
    admin.put("/api/admin/accounts/2", json={"sharing_blocked": False})
    with session_factory() as s:
        s.execute(update(Course).values(removed_reason="Hors sujet"))
        s.commit()
    assert lea.post(authors, json={"username": "timothe"}).status_code == 409

    admin.post("/api/admin/accounts/2/delete", json={"confirm": "lea"})
    assert maxou.get(f"/api/courses/{course_id}").status_code == 404
    with session_factory() as s:
        assert s.scalars(select(CourseAuthor)).all() == []
        assert s.scalars(select(AIGrant)).all() == []


def test_blocked_player_keeps_playing_but_no_longer_lends(people: People) -> None:
    admin, lea, maxou = people
    connect(lea)
    connect(maxou)
    code = admin.post("/api/rooms", json=ROOM).json()["code"]
    for player in (lea, maxou):
        assert player.post(f"/api/rooms/{code}/join").status_code == 200
    lend = f"/api/rooms/{code}/ai"
    assert lea.put(lend, json={"on": True, "limit_usd": 5}).status_code == 200
    for user_id in (2, 3):
        admin.put(f"/api/admin/accounts/{user_id}", json={"sharing_blocked": True})

    # Pas de nouvel accord, mais celui déjà donné peut encore baisser ou s'arrêter.
    assert maxou.put(lend, json={"on": True}).status_code == 403
    assert maxou.get(f"/api/rooms/{code}").status_code == 200
    assert lea.put(lend, json={"on": True, "limit_usd": 1}).status_code == 200
    assert lea.put(lend, json={"on": False}).status_code == 200
    assert lea.put(lend, json={"on": True}).status_code == 403


def test_suspended_contributor_is_skipped_and_deletion_clears_agreements(
    people: People, session_factory: sessionmaker[Session], settings: Settings
) -> None:
    admin, lea, maxou = people
    connect(lea)
    connect(maxou)
    with session_factory() as s:
        room = QuizRoom(code="ABCDEF", host_id=2, kind="melange", seconds=20)
        s.add(room)
        s.commit()
        context = AIContext("room", room.id)
        for user_id in (2, 3):
            pool.allow(s, context, user_id, None)

    admin.put("/api/admin/accounts/2", json={"suspended": True})
    assert admin.get("/api/players", params={"q": "lea"}).json() == []
    with session_factory() as s:
        turn = pool.reserve(s, settings, session_factory, context, 3)
        assert turn is not None and turn.user_id == 3

    admin.post("/api/admin/accounts/2/delete", json={"confirm": "lea"})
    with session_factory() as s:
        assert s.scalars(select(AIGrant)).all() == [] and s.scalars(select(AITurn)).all() == []
