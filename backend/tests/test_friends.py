"""Amis : demandes, accords, isolation ; classements entre amis (AMI-*)."""

import os
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session, sessionmaker

from app.friends import rules, service
from app.learning import rules as learning_rules
from app.learning import service as learning
from app.models import QuizRoom, QuizRoomPlayer, TriviaQuiz, User, XPEvent

NewClient = Callable[[str], TestClient]
Factory = sessionmaker[Session]

# Un mercredi : la semaine commence le lundi 14.
NOW = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def wednesday(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(learning, "now", lambda: NOW)


def _named(client: TestClient, username: str) -> TestClient:
    response = client.put("/api/auth/username", json={"username": username})
    assert response.status_code == 200, response.text
    return client


@pytest.fixture
def ana(client: TestClient) -> TestClient:
    return _named(client, "Ana")


@pytest.fixture
def bob(ana: TestClient, new_client: NewClient) -> TestClient:
    return _named(new_client("bob@example.com"), "Bob")


@pytest.fixture
def chloe(ana: TestClient, new_client: NewClient) -> TestClient:
    return _named(new_client("chloe@example.com"), "Chloé")


def _id(client: TestClient) -> int:
    found: int = client.get("/api/auth/me").json()["id"]
    return found


def _ask(client: TestClient, username: str) -> Any:
    return client.post("/api/friends", json={"username": username})


def _befriend(a: TestClient, b: TestClient) -> None:
    assert _ask(a, b.get("/api/auth/me").json()["username"]).status_code == 200
    assert b.post(f"/api/friends/{_id(a)}/accept").status_code == 200


def _names(people: list[dict[str, Any]]) -> list[str]:
    return [p["username"] for p in people]


def _xp(factory: Factory, user_id: int, amount: int, reason: str, day: str = "2026-12-16") -> None:
    with factory() as s:
        s.add(XPEvent(user_id=user_id, day=day, amount=amount, reason=reason))
        s.commit()


def _board(
    client: TestClient, board: str = "global", period: str = "week", scope: str = "friends"
) -> list[Any]:
    params = {"board": board, "period": period, "scope": scope}
    response = client.get("/api/leaderboard", params=params)
    assert response.status_code == 200, response.text
    return [(r["username"], r["value"], r["rank"]) for r in response.json()["rows"]]


# --- Règles --------------------------------------------------------------------------------


def test_ties_share_a_place_and_zero_is_not_ranked() -> None:
    found = [(p.user_id, p.rank) for p in rules.places({1: 10, 2: 30, 3: 10, 4: 0, 5: 5})]
    assert found == [(2, 1), (1, 2), (3, 2), (5, 4), (4, None)]


def test_period_starts_on_monday_or_on_the_first() -> None:
    assert rules.since("week", date(2026, 12, 16)) == date(2026, 12, 14)
    assert rules.since("week", date(2026, 12, 14)) == date(2026, 12, 14)
    assert rules.since("month", date(2026, 12, 16)) == date(2026, 12, 1)
    assert rules.since("all", date(2026, 12, 16)) is None


def test_every_xp_reason_belongs_to_one_board() -> None:
    """Une nouvelle raison d'XP doit être rangée dans un classement (les quêtes : global)."""
    placed = [reason for reasons in rules.REASONS.values() for reason in reasons]
    assert len(placed) == len(set(placed))
    known = {r for r in learning_rules.REASON_LABELS if not r.startswith("quest")}
    assert known <= set(placed)


# --- Demandes ------------------------------------------------------------------------------


def test_request_is_accepted_then_removed(ana: TestClient, bob: TestClient) -> None:
    # Sans tenir compte des majuscules, comme la recherche de joueurs.
    assert _names(_ask(ana, "bob").json()["sent"]) == ["Bob"]
    # Redemander ne change rien.
    assert _names(_ask(ana, "Bob").json()["sent"]) == ["Bob"]
    seen = bob.get("/api/friends").json()
    assert (_names(seen["received"]), seen["friends"]) == (["Ana"], [])
    # Celui qui demande ne peut pas accepter à la place de l'autre.
    assert ana.post(f"/api/friends/{_id(bob)}/accept").status_code == 404

    accepted = bob.post(f"/api/friends/{_id(ana)}/accept").json()
    assert (_names(accepted["friends"]), accepted["received"]) == (["Ana"], [])
    assert "example.com" not in str(accepted)
    assert _names(ana.get("/api/friends").json()["friends"]) == ["Bob"]
    assert _ask(ana, "Bob").status_code == 409

    assert bob.delete(f"/api/friends/{_id(ana)}").json()["friends"] == []
    assert ana.get("/api/friends").json()["friends"] == []
    assert ana.delete(f"/api/friends/{_id(bob)}").status_code == 404


def test_crossed_requests_make_friends(ana: TestClient, bob: TestClient) -> None:
    _ask(ana, "Bob")
    assert _names(_ask(bob, "Ana").json()["friends"]) == ["Ana"]


def test_sent_request_can_be_cancelled(ana: TestClient, bob: TestClient) -> None:
    _ask(ana, "Bob")
    # Celui qui la reçoit répond par accepter ou refuser, pas en la supprimant.
    assert bob.delete(f"/api/friends/{_id(ana)}").status_code == 404
    assert ana.delete(f"/api/friends/{_id(bob)}").json()["sent"] == []
    assert bob.get("/api/friends").json()["received"] == []


def test_declined_request_cannot_be_repeated(
    ana: TestClient, bob: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ask(ana, "Bob")
    assert bob.post(f"/api/friends/{_id(ana)}/decline").json()["received"] == []
    assert ana.get("/api/friends").json()["sent"] == []
    assert _ask(ana, "Bob").status_code == 409
    assert ana.delete(f"/api/friends/{_id(bob)}").status_code == 404
    assert bob.get("/api/friends").json()["received"] == []

    # L'autre, lui, peut changer d'avis ; Ana doit alors accepter.
    assert _names(_ask(bob, "Ana").json()["sent"]) == ["Ana"]
    assert ana.post(f"/api/friends/{_id(bob)}/decline").status_code == 200
    later = NOW + timedelta(days=rules.DECLINED_DAYS + 1)
    monkeypatch.setattr(learning, "now", lambda: later)
    assert _names(_ask(bob, "Ana").json()["sent"]) == ["Ana"]


def test_bad_requests(
    client: TestClient,
    new_client: NewClient,
    before_usernames: Callable[[TestClient], TestClient],
) -> None:
    before_usernames(client)
    bob = _named(new_client("bob@example.com"), "Bob")
    assert _ask(client, "Bob").status_code == 409  # pas encore de pseudo
    assert _ask(bob, "bob").status_code == 409
    assert _ask(bob, "personne").status_code == 404
    assert bob.post("/api/friends/999/accept").status_code == 404


def test_limits(
    ana: TestClient, bob: TestClient, chloe: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rules, "MAX_PENDING", 1)
    _ask(ana, "Bob")
    assert _ask(ana, "Chloé").status_code == 409
    monkeypatch.setattr(rules, "MAX_FRIENDS", 1)
    assert bob.post(f"/api/friends/{_id(ana)}/accept").status_code == 200
    _ask(chloe, "Bob")
    assert bob.post(f"/api/friends/{_id(chloe)}/accept").status_code == 409


def test_players_met_in_a_room_are_suggested(
    ana: TestClient, bob: TestClient, session_factory: Factory
) -> None:
    with session_factory() as s:
        room = QuizRoom(code="AB3DEF", host_id=_id(ana), kind="mix", seconds=20)
        s.add(room)
        s.flush()
        s.add_all(QuizRoomPlayer(room_id=room.id, user_id=i) for i in (_id(ana), _id(bob)))
        s.commit()
    assert ana.get("/api/friends").json()["suggestions"] == ["Bob"]
    assert _ask(ana, "Bob").json()["suggestions"] == []


# --- Classements ---------------------------------------------------------------------------


def test_leaderboards_by_activity_and_period(
    ana: TestClient, bob: TestClient, session_factory: Factory
) -> None:
    _befriend(ana, bob)
    a, b = _id(ana), _id(bob)
    _xp(session_factory, a, 10, "lesson")
    _xp(session_factory, a, 10, "quests_all")
    _xp(session_factory, a, 100, "level", day="2026-12-13")  # dimanche : semaine d'avant
    _xp(session_factory, b, 15, "culture", day="2026-12-14")
    _xp(session_factory, b, 2, "card_review", day="2026-11-30")

    assert _board(ana) == [("Ana", 20, 1), ("Bob", 15, 2)]
    assert _board(bob) == _board(ana)
    assert _board(ana, "courses") == [("Ana", 10, 1), ("Bob", 0, None)]
    assert _board(ana, "courses", "month") == [("Ana", 110, 1), ("Bob", 0, None)]
    assert _board(ana, "culture") == [("Bob", 15, 1), ("Ana", 0, None)]
    assert _board(ana, "reviews", "month") == [("Ana", 0, None), ("Bob", 0, None)]
    assert _board(ana, "reviews", "all") == [("Bob", 2, 1), ("Ana", 0, None)]
    assert ana.get("/api/leaderboard?board=autre").status_code == 422


def test_daily_challenge_board(ana: TestClient, bob: TestClient, session_factory: Factory) -> None:
    _befriend(ana, bob)
    with session_factory() as s:
        for user_id, correct, day, done in (
            (_id(ana), 6, "2026-12-16", NOW),
            (_id(bob), 9, "2026-12-15", NOW),  # hier
            (_id(bob), 3, "2026-12-16", None),  # pas finie : rien ne fuite
        ):
            s.add(
                TriviaQuiz(
                    user_id=user_id,
                    kind="daily",
                    day=day,
                    question_ids=[],
                    correct=correct,
                    finished_at=done,
                )
            )
        s.commit()
    assert _board(ana, "daily") == [("Ana", 6, 1), ("Bob", 0, None)]


def test_only_accepted_friends_are_ranked(
    ana: TestClient, bob: TestClient, chloe: TestClient, session_factory: Factory
) -> None:
    """Isolation : ni un inconnu, ni une demande en attente, ni l'ami d'un ami."""
    for client in (bob, chloe):
        _xp(session_factory, _id(client), 500, "lesson")
    _ask(ana, "Bob")
    assert _board(ana) == [("Ana", 0, None)]
    assert _board(bob) == [("Bob", 500, 1)]
    bob.post(f"/api/friends/{_id(ana)}/accept")
    _befriend(bob, chloe)
    assert _board(ana) == [("Bob", 500, 1), ("Ana", 0, None)]
    assert _names(ana.get("/api/friends").json()["friends"]) == ["Bob"]
    ana.delete(f"/api/friends/{_id(bob)}")
    assert _board(ana) == [("Ana", 0, None)]


def test_site_board_keeps_me_and_the_one_ahead() -> None:
    ranked = rules.places({1: 50, 2: 40, 3: 30, 4: 20, 5: 20, 6: 0})
    assert [p.user_id for p in rules.shortened(ranked, 1, 2)] == [1, 2]
    # Ex æquo avec 4 : celui à rattraper est 3.
    assert [p.user_id for p in rules.shortened(ranked, 5, 2)] == [1, 2, 3, 5]
    assert [p.user_id for p in rules.shortened(ranked, 3, 2)] == [1, 2, 3]
    assert [p.user_id for p in rules.shortened(ranked, 6, 2)] == [1, 2, 5, 6]
    # Pas inscrit : les premiers seulement, sans ceux qui n'ont rien gagné.
    assert [p.user_id for p in rules.shortened(ranked, 9, 9)] == [1, 2, 3, 4, 5]


def test_site_board_shows_only_accounts_that_agreed(
    ana: TestClient, bob: TestClient, chloe: TestClient, session_factory: Factory
) -> None:
    for client, amount in ((ana, 10), (bob, 20), (chloe, 30)):
        _xp(session_factory, _id(client), amount, "lesson")
    # Personne par défaut, pas même pour soi.
    assert _board(ana, scope="site") == []

    assert bob.put("/api/leaderboard/site", json={"joined": True}).status_code == 204
    # Visible de tous, sans être ami ; Ana et Chloé n'y sont pas, même pour Bob.
    for client in (ana, bob):
        assert _board(client, scope="site") == [("Bob", 20, 1)]
    seen = ana.get("/api/leaderboard?scope=site")
    assert (seen.json()["joined"], "example.com" in seen.text) == (False, False)
    assert bob.get("/api/leaderboard?scope=site").json()["joined"] is True
    # Accepter le site n'ajoute personne aux classements entre amis.
    assert _board(ana) == [("Ana", 10, 1)]

    ana.put("/api/leaderboard/site", json={"joined": True})
    assert _board(ana, "courses", scope="site") == [("Bob", 20, 1), ("Ana", 10, 2)]
    bob.put("/api/leaderboard/site", json={"joined": False})
    assert _board(bob, scope="site") == [("Ana", 10, 1)]


def test_site_board_needs_a_username(
    client: TestClient, before_usernames: Callable[[TestClient], TestClient]
) -> None:
    assert (
        before_usernames(client).put("/api/leaderboard/site", json={"joined": True}).status_code
        == 409
    )


def test_friend_shows_level_and_streak(
    ana: TestClient, bob: TestClient, session_factory: Factory
) -> None:
    _befriend(ana, bob)
    _xp(session_factory, _id(bob), 60, "lesson", day="2026-12-15")
    _xp(session_factory, _id(bob), 5, "lesson")
    friend = ana.get("/api/friends").json()["friends"][0]
    stats = bob.get("/api/learning").json()
    assert (friend["level"], friend["title"]) == (
        stats["player"]["level"],
        stats["player"]["title"],
    )
    assert friend["streak"] == stats["streak"]["current"] == 2


def test_standings_take_the_same_number_of_queries_for_any_group(
    ana: TestClient, bob: TestClient, chloe: TestClient, session_factory: Factory
) -> None:
    """Fuseaux lus en une fois ; chacun garde son jour local pour sa série."""
    bob.put("/api/learning/settings", json={"daily_goal": 50, "timezone": "Pacific/Kiritimati"})
    # Le 16 à midi UTC, il est déjà le 17 pour Bob : gagné le 15, sa série est perdue.
    for client in (bob, chloe):
        _xp(session_factory, _id(client), 10, "lesson", day="2026-12-15")
    ids = [_id(ana), _id(bob), _id(chloe)]
    counts: list[int] = []
    with session_factory() as s:
        seen: list[str] = []
        listener = event.listens_for(s.get_bind(), "before_cursor_execute")
        listener(lambda *args: seen.append(args[2]))
        for group in (ids[:1], ids):
            seen.clear()
            found = learning.standings(s, group)
            counts.append(len(seen))
    assert counts == [2, 2]
    assert [found[i].streak for i in ids] == [0, 0, 1]


def test_account_is_required(anonymous_client: TestClient) -> None:
    assert anonymous_client.get("/api/friends").status_code == 401
    assert anonymous_client.get("/api/leaderboard").status_code == 401
    joined = anonymous_client.put("/api/leaderboard/site", json={"joined": True})
    assert joined.status_code == 401
    assert _ask(anonymous_client, "Ana").status_code == 401


@pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL", "").startswith("postgresql"),
    reason="deux connexions à la fois : PostgreSQL seulement",
)
def test_simultaneous_crossed_requests(
    ana: TestClient, bob: TestClient, session_factory: Factory
) -> None:
    ready = threading.Barrier(2)

    def ask(client: TestClient, username: str) -> int:
        ready.wait()
        code: int = _ask(client, username).status_code
        return code

    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(ask, (ana, bob), ("Bob", "Ana")))
    assert codes == [200, 200]
    assert _names(ana.get("/api/friends").json()["friends"]) == ["Bob"]
    with session_factory() as s:
        assert len(list(s.scalars(select(User)))) == 2


def test_a_request_that_could_not_be_saved_is_not_announced_as_sent(
    ana: TestClient, bob: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "_ask", lambda *_: False)
    assert ana.post("/api/friends", json={"username": "Bob"}).status_code == 409
