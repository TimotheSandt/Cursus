"""Salon participatif (SAL-06) : les IA des joueurs d'accord écrivent à tour de rôle."""

import json
from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai import pool
from app.ai.base import AIError
from app.ai.http import _HttpProvider
from app.ai.registry import Connection
from app.ai.roles import AISet
from app.models import AIConnection, AIGrant, AITurn, AIUsage, QuizRoom, TriviaQuestion, User
from app.rooms import service
from tests.test_ai_sharing import connect
from tests.test_culture import CultureFake, batch
from tests.test_rooms import (  # noqa: F401 (fixtures)
    Clock,
    _named,
    _player,
    _room,
    _start,
    _state,
    ana,
    bob,
    clock,
    writer,
)

Factory = sessionmaker[Session]
Fakes = dict[str, CultureFake]


class Broken(CultureFake):
    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        raise AIError("clé sk-privee refusée")


@pytest.fixture
def fakes(monkeypatch: pytest.MonkeyPatch, writer: CultureFake) -> Fakes:  # noqa: F811
    """Une fausse IA par joueur, à la place de celle de ses connexions utilisables."""
    found = {name: CultureFake() for name in ("Ana", "Bob", "Cléo")}

    def build(
        session: Session, user: User, connections: dict[int, Connection], *_: Any
    ) -> AISet | None:
        return AISet(found[user.username or ""]) if connections else None

    monkeypatch.setattr(pool, "build_set", build)
    return found


@pytest.fixture
def cleo(ana: TestClient, new_client: Callable[[str], TestClient]) -> TestClient:  # noqa: F811
    return _named(new_client("cleo@example.com"), "Cléo")


def _share(client: TestClient, code: str, on: bool = True, limit: float | None = None) -> Any:
    return client.put(f"/api/rooms/{code}/ai", json={"on": on, "limit_usd": limit})


def _again(factory: Factory) -> None:
    """Finit la partie, toutes les questions déjà vues : la suivante en demande de nouvelles."""
    with factory() as session:
        session.scalars(select(QuizRoom)).one().status = "finished"
        for q in session.scalars(select(TriviaQuestion)):
            q.status = "hidden"
        session.commit()


def _wait(client: TestClient, code: str) -> dict[str, Any]:
    for _ in range(200):
        state = _state(client, code)
        if state["status"] != "writing":
            return state
    raise AssertionError("l'écriture ne finit pas")


def test_players_take_turns(
    ana: TestClient,  # noqa: F811
    bob: TestClient,  # noqa: F811
    cleo: TestClient,
    fakes: Fakes,
    writer: CultureFake,  # noqa: F811
    session_factory: Factory,
) -> None:
    for client in (ana, bob, cleo):
        connect(client)
    code = _room(ana, bob, cleo, shared_ai=True)
    # L'hôte participe d'office en activant l'option ; les autres choisissent. Cléo refuse.
    assert _share(bob, code).status_code == 200
    state = _state(cleo, code)
    assert [p["username"] for p in state["players"] if p["ai"]] == ["Ana", "Bob"]
    assert state["my_ai"] is None
    for name in ("Ana", "Bob", "Ana", "Bob"):
        fakes[name].responses = [batch()]
        state = _start(ana, code)
        assert state["status"] == "running", state["error"]
        assert state["writer"] == name
        _again(session_factory)
    state = _state(bob, code)
    assert [p["ai_turns"] for p in state["players"]] == [2, 2, 0]
    assert not fakes["Cléo"].prompts and not writer.prompts


def test_the_next_ai_takes_over_a_failure(
    ana: TestClient,  # noqa: F811
    bob: TestClient,  # noqa: F811
    fakes: Fakes,
    session_factory: Factory,
) -> None:
    connect(ana)
    connect(bob)
    code = _room(ana, bob, shared_ai=True)
    _share(bob, code)
    fakes["Ana"] = Broken()
    fakes["Bob"].responses = [batch()]
    state = _start(ana, code)
    assert state["status"] == "running" and state["writer"] == "Bob"
    with session_factory() as session:
        assert len(session.scalars(select(AITurn)).all()) == 1  # l'échec n'est pas un tour
    _again(session_factory)
    fakes["Bob"] = Broken()
    state = _start(ana, code)
    assert state["status"] == "lobby"
    assert "n'a pas répondu" in state["error"] and "sk-privee" not in state["error"]


def test_nobody_agrees(
    ana: TestClient,  # noqa: F811
    bob: TestClient,  # noqa: F811
    fakes: Fakes,
    writer: CultureFake,  # noqa: F811
) -> None:
    connect(ana)
    connect(bob)
    code = _room(ana, bob, shared_ai=True)
    assert _share(ana, code, on=False).json()["my_ai"] is None
    state = _start(ana, code)
    assert state["status"] == "lobby" and "Mon IA participe" in state["error"]
    assert not writer.prompts and not fakes["Ana"].prompts and not fakes["Bob"].prompts


def _subscription(factory: Factory, username: str) -> None:
    with factory() as session:
        user = session.scalars(select(User).where(User.username == username)).one()
        user.is_admin = True
        for conn in session.scalars(select(AIConnection).where(AIConnection.user_id == user.id)):
            conn.kind = "claude_subscription"
        session.commit()


def test_subscription_only_writes_what_its_owner_launches(
    ana: TestClient,  # noqa: F811
    bob: TestClient,  # noqa: F811
    fakes: Fakes,
    session_factory: Factory,
) -> None:
    connect(bob)
    _subscription(session_factory, "Bob")
    code = _room(ana, bob, shared_ai=True)
    assert _share(bob, code).status_code == 200
    fakes["Bob"].responses = [batch()]
    # Ana lance : l'abonnement de Bob ne sert pas.
    state = _start(ana, code)
    assert state["status"] == "lobby" and not fakes["Bob"].prompts
    # Bob écrit sa part lui-même ; Ana lance ensuite avec ces questions.
    assert bob.post(f"/api/rooms/{code}/write").json()["status"] == "writing"
    state = _wait(ana, code)
    assert (state["status"], state["error"], state["writer"]) == ("lobby", None, "Bob")
    assert _player(state, "Bob")["ai_turns"] == 1
    again = bob.post(f"/api/rooms/{code}/write")
    assert again.status_code == 409 and "assez de questions" in again.json()["detail"]
    assert _start(ana, code)["status"] == "running"
    assert len(fakes["Bob"].prompts) == 1


def test_agreement_is_checked(
    ana: TestClient,  # noqa: F811
    bob: TestClient,  # noqa: F811
    cleo: TestClient,
    fakes: Fakes,
    session_factory: Factory,
) -> None:
    connect(ana)
    code = _room(ana, bob)
    assert _share(ana, code).status_code == 409  # salon où l'hôte écrit
    assert ana.post(f"/api/rooms/{code}/write").status_code == 409
    assert ana.put(f"/api/rooms/{code}", json={"shared_ai": True}).json()["my_ai"] is not None
    # Sans IA à soi ; hors du salon ; sans accord.
    assert _share(bob, code).status_code == 409
    assert bob.post(f"/api/rooms/{code}/write").status_code == 409
    assert _share(cleo, code).status_code == 403
    assert cleo.post(f"/api/rooms/{code}/write").status_code == 403
    assert _share(ana, code, limit=0).status_code == 422
    # Couper puis remettre l'option garde la limite choisie.
    assert _share(ana, code, limit=0.5).json()["my_ai"]["limit_usd"] == 0.5
    ana.put(f"/api/rooms/{code}", json={"shared_ai": False})
    state = ana.put(f"/api/rooms/{code}", json={"shared_ai": True}).json()
    assert state["my_ai"]["limit_usd"] == 0.5
    # Partir retire l'accord ; le dernier parti efface tout.
    ana.post(f"/api/rooms/{code}/leave")
    with session_factory() as session:
        assert session.scalars(select(AIGrant)).all() == []


def test_old_room_forgets_agreements(
    ana: TestClient,  # noqa: F811
    bob: TestClient,  # noqa: F811
    fakes: Fakes,
    clock: Clock,  # noqa: F811
    session_factory: Factory,
) -> None:
    connect(ana)
    _room(ana, shared_ai=True)
    clock.forward(25 * 3600)
    _room(bob)
    with session_factory() as session:
        assert session.scalars(select(AIGrant)).all() == []


def test_write_cut_by_a_restart(
    ana: TestClient,  # noqa: F811
    session_factory: Factory,
) -> None:
    code = _room(ana)
    with session_factory() as session:
        session.scalars(select(QuizRoom)).one().status = "writing"
        session.commit()
    service.preparing.clear()
    state = _state(ana, code)
    assert state["status"] == "lobby" and "interrompue" in state["error"]


def test_real_ai_calls_are_paid_by_their_owner_until_the_limit(
    ana: TestClient,  # noqa: F811
    bob: TestClient,  # noqa: F811
    session_factory: Factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sans fausse IA : vraies connexions, seul le réseau est simulé."""
    ai = CultureFake()

    async def handle(request: httpx2.Request) -> httpx2.Response:
        system, prompt = (m["content"] for m in json.loads(request.content)["messages"][:2])
        if "Choix : " not in prompt:
            ai.responses = [batch()]
        data = await ai.complete_json(system, prompt, {})
        body = {
            "choices": [{"message": {"content": json.dumps(data)}}],
            "usage": {"prompt_tokens": 1000, "completion_tokens": 1000},
        }
        return httpx2.Response(200, json=body)

    monkeypatch.setattr(_HttpProvider, "transport", httpx2.MockTransport(handle))
    connect(ana)
    connect(bob)
    code = _room(ana, bob, shared_ai=True)
    assert _share(bob, code, limit=0.02).status_code == 200
    writers = []
    for _ in range(4):
        state = _start(ana, code)
        assert state["status"] == "running", state["error"]
        writers.append(state["writer"])
        _again(session_factory)
    # Bob a dépassé sa limite à son premier tour : le suivant revient à Ana.
    assert writers == ["Ana", "Bob", "Ana", "Ana"]
    spent = _state(bob, code)["my_ai"]["spent_usd"]
    assert spent == pytest.approx(0.024)
    with session_factory() as session:
        ids = {u.username: u.id for u in session.scalars(select(User))}
        paid = session.scalars(select(AIUsage).where(AIUsage.paid_by_id == ids["Bob"])).all()
        assert len(paid) == 2
        assert {(u.user_id, u.context_kind) for u in paid} == {(ids["Ana"], "room")}
