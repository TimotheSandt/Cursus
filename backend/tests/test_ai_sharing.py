"""Partage d'une connexion d'IA avec un ami (AIP-19) et IA de plusieurs comptes pour un contenu
écrit à plusieurs (AIP-20)."""

import asyncio
import json
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.ai import pool, sharing
from app.ai import routes as ai_routes
from app.ai.anthropic_api import AnthropicApiProvider
from app.ai.base import AIError, AIUnavailable
from app.ai.claude import ClaudeProvider
from app.ai.http import _HttpProvider
from app.ai.model_rule import ModelRule
from app.ai.registry import AIContext
from app.ai.roles import AISet, LabeledProvider
from app.ai.routes import _ai_set
from app.ai.sharing import context_spent
from app.config import Settings
from app.models import AIPrice, AIShare, AITurn, AIUsage, User
from app.usage.meter import Report
from app.usage.pricing import HIGHEST_PRICE
from app.usage.service import summary

Factory = sessionmaker[Session]
SHARES = "/api/settings/shares"
KEY = "sk-cle-secrete-abcd"
# 1 000 jetons lus et 1 000 écrits au tarif de gpt-6.2-sol (2 $ et 10 $ par million).
CALL_COST = 0.012


@pytest.fixture
def ai_calls() -> Iterator[list[httpx2.Request]]:
    calls: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        if request.method == "GET":
            return httpx2.Response(200, json={"data": [{"id": "gpt-6.2-sol"}]})
        body = {
            "choices": [{"message": {"content": '{"reponse": "ok"}'}}],
            "usage": {"prompt_tokens": 1000, "completion_tokens": 1000},
        }
        return httpx2.Response(200, json=body)

    _HttpProvider.transport = httpx2.MockTransport(handle)
    yield calls
    _HttpProvider.transport = None


def connect(client: TestClient, kind: str = "openai", model: str = "gpt-6.2-sol") -> int:
    body = {"kind": kind, "model": model, "secret": KEY, "label": "Clé boulot"}
    if kind == "openai_compatible":
        body["base_url"] = "https://ia.interne.example/v1"
    response = client.post("/api/settings/connections", json=body)
    assert response.status_code == 201, response.text
    return int(response.json()["connections"][-1]["id"])


@pytest.fixture
def people(new_client: Callable[[str], TestClient]) -> tuple[TestClient, TestClient, TestClient]:
    """Timothe (administrateur), Léa et Max, chacun avec un pseudo."""
    out = []
    for name in ("timothe", "lea", "max"):
        client = new_client(f"{name}@example.com")
        assert client.put("/api/auth/username", json={"username": name}).status_code == 200
        out.append(client)
    return out[0], out[1], out[2]


def share(owner: TestClient, conn_id: int, limit: float = 5, username: str = "lea") -> int:
    body = {"connection_id": conn_id, "username": username, "limit_usd": limit}
    response = owner.post(SHARES, json=body)
    assert response.status_code == 201, response.text
    return int(response.json()["given"][-1]["id"])


def ai_of(factory: Factory, settings: Settings, name: str) -> AISet | None:
    with factory() as s:
        user = s.query(User).filter_by(username=name).one()
        return _ai_set(s, settings, user, factory)


def ask(ai: AISet | None) -> Any:
    assert ai is not None
    return asyncio.run(ai.main.complete_json("s", "p", {"type": "object"}))


# --- Partage entre amis ---------------------------------------------------------------------


def test_friend_uses_the_shared_ai_without_seeing_the_key(
    people: tuple[TestClient, TestClient, TestClient],
    session_factory: Factory,
    settings: Settings,
    ai_calls: list[httpx2.Request],
) -> None:
    owner, friend, other = people
    conn_id = connect(owner)
    share_id = share(owner, conn_id, username="LÉA")  # pseudo : ni majuscules ni accents

    # Rien ne marche tant que l'invitation n'est pas acceptée, et par le bon compte.
    assert ai_of(session_factory, settings, "lea") is None
    [invite] = friend.get(SHARES).json()["received"]
    assert (invite["username"], invite["accepted"], invite["limit_usd"]) == ("timothe", False, 5)
    assert invite["connection"] == "OpenAI"  # pas le nom donné par le propriétaire
    assert other.post(f"{SHARES}/{share_id}/accept").status_code == 404
    assert owner.post(f"{SHARES}/{share_id}/accept").status_code == 404
    assert friend.post(f"{SHARES}/{share_id}/accept").status_code == 200

    response = friend.get("/api/settings")
    [conn] = response.json()["connections"]
    assert conn["id"] == conn_id and conn["complete"] and conn["shared_by"] == "timothe"
    assert conn["secret_hint"] is None and conn["base_url"] is None
    assert KEY not in response.text and KEY[-4:] not in response.text
    assert "boulot" not in response.text
    assert response.json()["active"] == {"main": "OpenAI (de timothe) · gpt-6.2-sol"}

    assert ask(ai_of(session_factory, settings, "lea")) == {"reponse": "ok"}
    assert ai_calls[-1].headers["authorization"] == f"Bearer {KEY}"
    models = friend.get(f"/api/settings/connections/{conn_id}/models").json()
    assert (models["models"], models["error"]) == (["gpt-6.2-sol"], None)

    # L'invité ne peut ni modifier, ni supprimer, ni repartager.
    url = f"/api/settings/connections/{conn_id}"
    assert friend.put(url, json={"model": "m"}).status_code == 404
    assert friend.delete(url).status_code == 404
    assert other.post(f"{url}/test").status_code == 404
    again = {"connection_id": conn_id, "username": "max", "limit_usd": 1}
    assert friend.post(SHARES, json=again).status_code == 404
    # Un compte sans rapport ne voit rien et ne touche à rien.
    assert other.get(SHARES).json() == {"given": [], "received": []}
    assert other.delete(f"{SHARES}/{share_id}").status_code == 404
    change = {"limit_usd": 900, "paused": False}
    assert friend.put(f"{SHARES}/{share_id}", json=change).status_code == 404


def test_limit_is_checked_before_each_call_and_starts_again_each_month(
    people: tuple[TestClient, TestClient, TestClient],
    session_factory: Factory,
    settings: Settings,
    ai_calls: list[httpx2.Request],
) -> None:
    owner, friend, _ = people
    share_id = share(owner, connect(owner), limit=0.1)
    friend.post(f"{SHARES}/{share_id}/accept")
    # Le tarif de l'invité ne compte pas pour la limite.
    free = {"model": "gpt-6.2-sol", "input_per_mtok": 0, "output_per_mtok": 0}
    friend.put("/api/usage/prices", json=free)
    ai = ai_of(session_factory, settings, "lea")
    for _ in range(9):  # 9 × 0,012 = 0,108 : le 9e appel passe encore, le 10e non
        ask(ai)
    with pytest.raises(AIUnavailable, match="Limite du mois"):
        ask(ai)
    assert len(ai_calls) == 9
    [given] = owner.get(SHARES).json()["given"]
    assert given["spent_usd"] == pytest.approx(9 * CALL_COST)

    # Arrêter puis refaire le partage ne remet pas le compteur à zéro.
    owner.delete(f"{SHARES}/{share_id}")
    share_id = share(owner, given["connection_id"], limit=0.1)
    friend.post(f"{SHARES}/{share_id}/accept")
    with pytest.raises(AIUnavailable):
        ask(ai_of(session_factory, settings, "lea"))
    owner.put(f"{SHARES}/{share_id}", json={"limit_usd": 1, "paused": False})
    ask(ai_of(session_factory, settings, "lea"))
    owner.put(f"{SHARES}/{share_id}", json={"limit_usd": 0.1, "paused": False})
    with session_factory() as s:  # le mois dernier ne compte plus
        before = sharing.month_start() - timedelta(seconds=1)
        s.query(AIUsage).update({"created_at": before})
        s.commit()
    ask(ai_of(session_factory, settings, "lea"))


def test_friend_can_test_the_lent_ai_within_the_limit(
    people: tuple[TestClient, TestClient, TestClient], ai_calls: list[httpx2.Request]
) -> None:
    owner, friend, _ = people
    conn_id = connect(owner)
    share_id = share(owner, conn_id, limit=0.1)
    url = f"/api/settings/connections/{conn_id}/test"
    assert friend.post(url).status_code == 404  # pas encore acceptée
    friend.post(f"{SHARES}/{share_id}/accept")

    def test(model: str | None = None) -> dict[str, Any]:
        ai_routes._last_test.clear()  # sans attendre entre deux essais
        result: dict[str, Any] = friend.post(url, params={"model": model} if model else {}).json()
        return result

    assert "pas encore de tarif connu" in test("modele-inconnu")["message"]
    rule = {"limit_usd": 0.1, "paused": False, "models_mode": "except", "models": ["gpt-6-luna"]}
    owner.put(f"{SHARES}/{share_id}", json=rule)
    assert "ne te permet pas" in test("gpt-6-luna")["message"]
    assert ai_calls == []

    for _ in range(9):  # 9 × 0,012 dépasse la limite : le 10e essai est refusé
        assert test() == {"ok": True, "message": "Connexion réussie avec gpt-6.2-sol."}
    assert owner.get(SHARES).json()["given"][0]["spent_usd"] == pytest.approx(9 * CALL_COST)
    refused = test()
    assert not refused["ok"] and "Limite du mois" in refused["message"]
    assert len(ai_calls) == 9


def test_pause_and_stop_apply_to_running_work(
    people: tuple[TestClient, TestClient, TestClient],
    session_factory: Factory,
    settings: Settings,
    ai_calls: list[httpx2.Request],
) -> None:
    owner, friend, _ = people
    conn_id = connect(owner)
    share_id = share(owner, conn_id)
    friend.post(f"{SHARES}/{share_id}/accept")
    roles = {"main": {"connection_id": conn_id, "model": None}}
    assert friend.put("/api/settings/roles", json=roles).status_code == 200
    running = ai_of(session_factory, settings, "lea")  # génération déjà lancée

    owner.put(f"{SHARES}/{share_id}", json={"limit_usd": 5, "paused": True})
    with pytest.raises(AIUnavailable, match="pause"):
        ask(running)
    assert friend.get("/api/settings").json()["connections"][0]["complete"] is False
    owner.put(f"{SHARES}/{share_id}", json={"limit_usd": 5, "paused": False})
    ask(running)

    assert friend.delete(f"{SHARES}/{share_id}").json()["received"] == []  # l'invité s'en va
    with pytest.raises(AIUnavailable, match="ne partage plus"):
        ask(running)
    data = friend.get("/api/settings").json()
    assert data["connections"] == [] and data["roles"] == {}
    assert len(ai_calls) == 1


def test_what_can_be_shared_and_with_whom(
    people: tuple[TestClient, TestClient, TestClient],
    new_client: Callable[[str], TestClient],
    before_usernames: Callable[[TestClient], TestClient],
) -> None:
    owner, _, _ = people
    conn_id = connect(owner)
    subscription = connect(owner, "claude_subscription", "claude-sonnet-5-5")

    def refused(client: TestClient, **changes: Any) -> int:
        body = {"connection_id": conn_id, "username": "lea", "limit_usd": 5, **changes}
        return client.post(SHARES, json=body).status_code

    assert refused(owner, connection_id=subscription) == 422
    assert refused(owner, username="personne") == 404
    assert refused(owner, username="timothe") == 422
    assert refused(owner, limit_usd=0) == 422
    kinds = {k["name"]: k["shareable"] for k in owner.get("/api/settings").json()["kinds"]}
    assert not kinds["claude_subscription"] and not kinds["ollama"] and kinds["gemini"]
    share(owner, conn_id)
    assert refused(owner) == 409  # déjà partagée avec Léa
    unnamed = before_usernames(new_client("sans-pseudo@example.com"))
    assert refused(unnamed, connection_id=connect(unnamed)) == 409


def test_subscription_share_forced_in_base_is_ignored(
    people: tuple[TestClient, TestClient, TestClient], session_factory: Factory, settings: Settings
) -> None:
    owner, _, _ = people
    conn_id = connect(owner, "claude_subscription", "claude-sonnet-5-5")
    with session_factory() as s:
        lea = s.query(User).filter_by(username="lea").one()
        now = datetime.now(UTC)
        s.add(AIShare(connection_id=conn_id, user_id=lea.id, limit_usd=5, accepted_at=now))
        s.commit()
    assert ai_of(session_factory, settings, "lea") is None


def test_model_without_price_needs_one_from_the_owner(
    people: tuple[TestClient, TestClient, TestClient],
    session_factory: Factory,
    settings: Settings,
    ai_calls: list[httpx2.Request],
) -> None:
    owner, friend, _ = people
    share_id = share(owner, connect(owner, model="modele-inconnu"))
    friend.post(f"{SHARES}/{share_id}/accept")
    with pytest.raises(AIError, match="pas encore de tarif connu"):
        ai_of(session_factory, settings, "lea")
    price = {"model": "modele-inconnu", "input_per_mtok": 1, "output_per_mtok": 1}
    owner.put("/api/usage/prices", json=price)
    ask(ai_of(session_factory, settings, "lea"))
    assert owner.get(SHARES).json()["given"][0]["spent_usd"] == pytest.approx(0.002)


def test_costs_page_of_both_sides(
    people: tuple[TestClient, TestClient, TestClient],
    session_factory: Factory,
    settings: Settings,
    ai_calls: list[httpx2.Request],
) -> None:
    owner, friend, _ = people
    share_id = share(owner, connect(owner))
    friend.post(f"{SHARES}/{share_id}/accept")
    ask(ai_of(session_factory, settings, "lea"))
    ask(ai_of(session_factory, settings, "timothe"))
    mine = friend.get("/api/usage").json()
    assert mine["total"]["cost_usd"] == 0
    assert mine["total"]["offered_usd"] == pytest.approx(CALL_COST)
    assert mine["providers"][0]["connection"] == "OpenAI (de timothe)" and mine["shared"] == []
    theirs = owner.get("/api/usage").json()
    assert theirs["total"]["cost_usd"] == pytest.approx(CALL_COST)  # ses propres appels
    [line] = theirs["shared"]
    assert (line["username"], line["connection"], line["calls"]) == ("lea", "Clé boulot", 1)
    assert line["cost_usd"] == pytest.approx(CALL_COST)


class Silent:
    """Fournisseur qui ne donne pas ses jetons, ou échoue en citant la clé et l'adresse."""

    name = "silent"

    def __init__(self, error: str | None = None) -> None:
        self.error = error

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        if self.error:
            raise AIError(self.error)
        return {"texte": "x" * 300}


def test_tokens_are_estimated_and_secrets_removed_from_errors() -> None:
    from app.ai.registry import Connection
    from app.usage import meter

    class Open(sharing.Guard):
        def check(self) -> None:
            return

    conn = Connection("openai_compatible", "m", "https://ia.interne.example/v1", KEY)
    guard = Open(None, None, "m")  # type: ignore[arg-type]
    with meter.collect() as reports:
        asyncio.run(
            sharing.SharedProvider(Silent(), conn, guard).complete_json("s" * 300, "p" * 300, {})
        )
    assert reports[0].input_tokens >= 200 and reports[0].output_tokens >= 100
    failing = Silent(f"échec avec {KEY} sur ia.interne.example")
    with pytest.raises(AIError) as caught:
        asyncio.run(sharing.SharedProvider(failing, conn, guard).complete_json("s", "p", {}))
    assert str(caught.value) == "échec avec … sur …"
    with pytest.raises(AIError):  # sans suivi de la limite : aucun appel
        asyncio.run(sharing.SharedProvider(Silent(), conn, None).complete_json("s", "p", {}))


# --- Claude par l'API -----------------------------------------------------------------------


def _claude_answer(text: str, stop: str = "end_turn") -> bytes:
    message: dict[str, Any] = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-sonnet-5-5",
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": 100, "output_tokens": 1},
    }
    events: list[dict[str, Any]] = [
        {"type": "message_start", "message": message},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "text_delta", "text": text},
        },
        {"type": "content_block_stop", "index": 0},
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop, "stop_sequence": None},
            "usage": {"output_tokens": 50},
        },
        {"type": "message_stop"},
    ]
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


@pytest.fixture
def claude_api() -> Iterator[tuple[list[httpx2.Request], list[httpx2.Response]]]:
    calls: list[httpx2.Request] = []
    answers: list[httpx2.Response] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        return answers.pop(0)

    AnthropicApiProvider.http_client = anthropic.DefaultAsyncHttpxClient(
        transport=httpx2.MockTransport(handle)
    )
    yield calls, answers
    AnthropicApiProvider.http_client = None


def _sse(content: bytes) -> httpx2.Response:
    return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=content)


def test_shared_claude_key_goes_through_the_api_not_claude_code(
    people: tuple[TestClient, TestClient, TestClient],
    session_factory: Factory,
    settings: Settings,
    claude_api: tuple[list[httpx2.Request], list[httpx2.Response]],
) -> None:
    calls, answers = claude_api
    owner, friend, _ = people
    share_id = share(owner, connect(owner, "anthropic", "claude-sonnet-5-5"))
    friend.post(f"{SHARES}/{share_id}/accept")
    mine = ai_of(session_factory, settings, "timothe")
    assert mine is not None and isinstance(mine.main, LabeledProvider)
    assert isinstance(mine.main.inner, ClaudeProvider)  # le propriétaire : inchangé
    theirs = ai_of(session_factory, settings, "lea")

    answers.append(_sse(_claude_answer('```json\n{"reponse": "ok"}\n```')))
    assert ask(theirs) == {"reponse": "ok"}
    assert str(calls[0].url) == "https://api.anthropic.com/v1/messages"
    assert calls[0].headers["authorization"] == f"Bearer {KEY}"
    # 100 jetons lus à 2 $, 50 écrits à 10 $ par million.
    assert owner.get(SHARES).json()["given"][0]["spent_usd"] == pytest.approx(0.0007)

    answers.append(_sse(_claude_answer("", stop="refusal")))
    with pytest.raises(AIError, match="refusée par le modèle"):
        ask(theirs)
    error = {"type": "error", "error": {"type": "authentication_error", "message": "bad"}}
    answers.append(httpx2.Response(401, json=error))
    with pytest.raises(AIError, match="clé refusée"):
        ask(theirs)


# --- Contenu écrit à plusieurs ----------------------------------------------------------------

ROOM = AIContext("room", 7)


def ids(factory: Factory) -> dict[str, int]:
    with factory() as s:
        return {u.username: u.id for u in s.query(User) if u.username}


def test_turns_are_fair_and_a_failed_turn_does_not_count(
    people: tuple[TestClient, TestClient, TestClient],
    session_factory: Factory,
    settings: Settings,
    ai_calls: list[httpx2.Request],
) -> None:
    owner, friend, other = people
    for client in (owner, friend, other):
        connect(client)
    user = ids(session_factory)
    with session_factory() as s:

        def reserve(**kwargs: Any) -> pool.Turn | None:
            return pool.reserve(s, settings, session_factory, ROOM, user["timothe"], **kwargs)

        assert reserve() is None  # personne n'a donné son accord
        pool.allow(s, ROOM, user["timothe"], None)
        pool.allow(s, ROOM, user["lea"], 5)
        order = [turn.user_id for _ in range(4) if (turn := reserve())]
        assert order == [user["timothe"], user["lea"], user["timothe"], user["lea"]]
        # L'écriture échoue : le tour est rendu, on passe au suivant.
        turn = reserve()
        assert turn is not None and turn.user_id == user["timothe"]
        pool.cancel(s, turn)
        backup = reserve(exclude={turn.user_id})
        assert backup is not None and backup.user_id == user["lea"]
        assert reserve(exclude=user.values()) is None
        # Un nouveau venu n'a pas encore servi : à lui. Un autre contenu compte à part.
        pool.allow(s, ROOM, user["max"], None)
        late = reserve()
        assert late is not None and late.user_id == user["max"]
        assert pool.contributors(s, AIContext("course", 7)) == []

        # La dépense va au contributeur, au nom de celui qui a lancé.
        ask(backup.ai)
        lea = next(c for c in pool.contributors(s, ROOM) if c.user_id == user["lea"])
        assert lea.spent_usd == pytest.approx(CALL_COST) and lea.turns == 3
        row = s.query(AIUsage).one()
        assert (row.user_id, row.paid_by_id) == (user["timothe"], user["lea"])
        assert (row.context_kind, row.context_id) == ("room", 7)
        pool.close(s, ROOM)
        s.commit()
        assert pool.contributors(s, ROOM) == [] and s.query(AITurn).count() == 0
    assert friend.get("/api/usage").json()["shared"][0]["username"] == "timothe"


def test_grant_limit_and_withdrawal_stop_the_running_turn(
    people: tuple[TestClient, TestClient, TestClient],
    session_factory: Factory,
    settings: Settings,
    ai_calls: list[httpx2.Request],
) -> None:
    owner, friend, _ = people
    connect(friend)
    user = ids(session_factory)
    with session_factory() as s:
        pool.allow(s, ROOM, user["lea"], CALL_COST)

        def ai() -> AISet | None:
            return pool.contributor_ai(
                s, settings, session_factory, ROOM, user["lea"], user["timothe"]
            )

        running = ai()
        ask(running)
        with pytest.raises(AIUnavailable, match="limite"):
            ask(running)
        assert ai() is None  # sautée dans l'ordre des tours
        pool.allow(s, ROOM, user["lea"], None)
        ask(running)
        pool.withdraw(s, ROOM, user["lea"])
        with pytest.raises(AIUnavailable, match="ne prête plus"):
            ask(running)
        assert ai() is None


def test_subscription_serves_only_what_its_holder_starts(
    people: tuple[TestClient, TestClient, TestClient], session_factory: Factory, settings: Settings
) -> None:
    owner, friend, _ = people
    connect(owner, "claude_subscription", "claude-sonnet-5-5")
    user = ids(session_factory)
    course = AIContext("course", 1)
    with session_factory() as s:
        pool.allow(s, course, user["timothe"], None)

        def ai(launcher: str) -> AISet | None:
            return pool.contributor_ai(
                s,
                settings,
                session_factory,
                course,
                user["timothe"],
                user[launcher],
            )

        assert ai("timothe") is not None
        assert ai("lea") is None  # lancé par un autre : jamais
        # Avec une clé API en plus, c'est elle qui sert pour les autres.
        connect(owner)
        lent = ai("lea")
        assert lent is not None and isinstance(lent.main, LabeledProvider)
        assert lent.main.label == "OpenAI (de timothe) · gpt-6.2-sol"


def test_an_ai_lent_by_a_friend_serves_within_both_limits(
    people: tuple[TestClient, TestClient, TestClient],
    session_factory: Factory,
    settings: Settings,
    ai_calls: list[httpx2.Request],
) -> None:
    """Timothe prête son IA à Léa ; elle sert dans un salon où Léa participe, même si Max lance.
    La dépense compte dans la limite du prêt et dans celle de Léa ici, pas dans celle de Timothe."""
    owner, friend, _ = people
    share_id = share(owner, connect(owner))
    friend.post(f"{SHARES}/{share_id}/accept")
    user = ids(session_factory)
    with session_factory() as s:
        pool.allow(s, ROOM, user["lea"], None)
        pool.allow(s, ROOM, user["timothe"], None)
        s.get_one(AIShare, share_id).limit_usd = 3 * CALL_COST
        s.commit()
        turn = pool.reserve(s, settings, session_factory, ROOM, user["max"], {user["timothe"]})
        assert turn is not None and turn.user_id == user["lea"]
        ask(turn.ai)
        row = s.query(AIUsage).one()
        assert (row.user_id, row.paid_by_id) == (user["lea"], user["timothe"])
        assert (row.contributor_id, row.context_id) == (user["lea"], ROOM.id)
        assert context_spent(s, ROOM, user["lea"]) == pytest.approx(CALL_COST)
        assert context_spent(s, ROOM, user["timothe"]) == 0
        assert owner.get(SHARES).json()["given"][0]["spent_usd"] == pytest.approx(CALL_COST)

        # Tour de Timothe lancé par Léa : son IA à lui, le prêt ne bouge pas.
        own = pool.contributor_ai(s, settings, session_factory, ROOM, user["timothe"], user["lea"])
        ask(own)
        assert context_spent(s, ROOM, user["timothe"]) == pytest.approx(CALL_COST)
        assert owner.get(SHARES).json()["given"][0]["spent_usd"] == pytest.approx(CALL_COST)

        # Accord de Léa retiré, puis limite du prêt, puis pause : la génération en cours s'arrête.
        pool.withdraw(s, ROOM, user["lea"])
        with pytest.raises(AIUnavailable, match="lea ne prête plus"):
            ask(turn.ai)
        pool.allow(s, ROOM, user["lea"], None)
        ask(turn.ai)
        ask(turn.ai)
        with pytest.raises(AIUnavailable, match="Limite du mois"):
            ask(turn.ai)
        assert "Limite du mois" in (
            pool.problem(s, settings, session_factory, ROOM, user["lea"]) or ""
        )
        owner.put(f"{SHARES}/{share_id}", json={"limit_usd": 5, "paused": True})
        s.expire_all()
        with pytest.raises(AIUnavailable, match="en pause"):
            ask(turn.ai)

        # Modèle interdit par Timothe (AIP-21) : refusé aussi dans un contenu à plusieurs.
        rule = {"limit_usd": 5, "paused": False, "models_mode": "except", "models": ["gpt-6.2-sol"]}
        owner.put(f"{SHARES}/{share_id}", json=rule)
        s.expire_all()
        sent = len(ai_calls)
        with pytest.raises(AIUnavailable, match="ne te permet pas"):
            ask(turn.ai)
        assert len(ai_calls) == sent


def test_the_real_reason_is_given(
    people: tuple[TestClient, TestClient, TestClient], session_factory: Factory, settings: Settings
) -> None:
    owner, friend, _ = people
    user = ids(session_factory)["lea"]
    with session_factory() as s:

        def why() -> str:
            return pool.problem(s, settings, session_factory, ROOM, user) or ""

        pool.allow(s, ROOM, user, None)
        assert "pas encore d'IA" in why()
        share_id = share(owner, connect(owner, model="modele-inconnu"))
        friend.post(f"{SHARES}/{share_id}/accept")
        assert "pas encore de tarif connu pour modele-inconnu" in why()
        connect(friend)
        s.add(
            AIUsage(
                user_id=user,
                provider_kind="openai",
                model="m",
                cost_usd=1.5,
                context_kind="room",
                context_id=ROOM.id,
            )
        )
        s.commit()
        pool.allow(s, ROOM, user, 1)
        assert "déjà dépensé 1,50 $" in why()


def test_simultaneous_reservations_pick_different_people(
    people: tuple[TestClient, TestClient, TestClient],
    session_factory: Factory,
    settings: Settings,
) -> None:
    """Deux leçons lancées en même temps : pas deux fois la même personne (PostgreSQL : SQLite
    n'a qu'une connexion pendant les tests)."""
    owner, friend, _ = people
    with session_factory() as s:
        if s.get_bind().dialect.name != "postgresql":
            pytest.skip("verrou de ligne : PostgreSQL seulement")
    connect(owner)
    connect(friend)
    user = ids(session_factory)
    with session_factory() as s:
        pool.allow(s, ROOM, user["timothe"], None)
        pool.allow(s, ROOM, user["lea"], None)

    def one(_: int) -> int:
        with session_factory() as s:
            turn = pool.reserve(s, settings, session_factory, ROOM, user["timothe"])
            assert turn is not None
            return turn.user_id

    with ThreadPoolExecutor(4) as workers:
        served = list(workers.map(one, range(8)))
    assert sorted(served) == sorted([user["timothe"], user["lea"]] * 4)


@pytest.mark.parametrize("own_price", [False, True])
def test_grant_limit_counts_calls_started_by_the_contributor(
    people: tuple[TestClient, TestClient, TestClient],
    session_factory: Factory,
    settings: Settings,
    own_price: bool,
) -> None:
    """Lancé par le contributeur lui-même, avec un modèle sans tarif intégré : compté dans sa
    limite, à son tarif s'il en a indiqué un, sinon au plus haut ; jamais « offert »."""
    owner, _, _ = people
    connect(owner, model="modele-inconnu")
    user = ids(session_factory)["timothe"]
    if own_price:
        with session_factory() as s:
            s.add(
                AIPrice(
                    user_id=user, model="modele-inconnu", input_per_mtok=1.0, output_per_mtok=2.0
                )
            )
            s.commit()
    with session_factory() as s:
        pool.allow(s, ROOM, user, 0.5)
        ai = pool.contributor_ai(s, settings, session_factory, ROOM, user, user)
        assert ai is not None and isinstance(ai.main, LabeledProvider)
        assert ai.main.usage is not None
        ai.main.usage.save([Report(1_000_000, 0)])
        expected = 1.0 if own_price else HIGHEST_PRICE.cost(1_000_000, 0)
        assert context_spent(s, ROOM, user) == pytest.approx(expected)
        assert pool.contributor_ai(s, settings, session_factory, ROOM, user, user) is None
        total = summary(s, user).total
        assert total.offered_usd == 0
        assert (total.cost_usd, total.unpriced_calls) == ((1.0, 0) if own_price else (0, 1))


def test_model_rule_sees_through_other_spellings() -> None:
    only = ModelRule("only", ("claude-sonnet-5-5",))
    assert only.allows("claude-sonnet-5-5-20261101") and only.allows("anthropic/claude-sonnet-5-5")
    assert not only.allows("claude-sonnet-5") and not only.allows("claude-opus-5-5")
    but = ModelRule("except", ("claude-opus-5-5", "gpt-6.2", "mistral-large-2512"))
    for refused in (
        "claude-opus-5-5",
        "Claude-Opus-5-5-20261101",
        "anthropic/claude-opus-5-5:nitro",
        "claude-opus-5-5-latest",
        "mistral-large-latest",
        "openrouter/auto",
    ):
        assert not but.allows(refused), refused
    # Un autre modèle au nom proche reste permis.
    for allowed in ("claude-opus-5", "gpt-6.2-mini", "mistral-large-2407"):
        assert but.allows(allowed), allowed
    assert not ModelRule("except", ("mistral-large-latest",)).allows("mistral-large-2512")
    assert ModelRule("only", ("b", "a")).default("c", ["a"]) == "b"
    assert but.default("claude-opus-5-5", ["claude-opus-5-5", "claude-sonnet-5-5"]) == (
        "claude-sonnet-5-5"
    )


def test_owner_chooses_the_allowed_models(
    people: tuple[TestClient, TestClient, TestClient],
    session_factory: Factory,
    settings: Settings,
    ai_calls: list[httpx2.Request],
) -> None:
    owner, friend, other = people
    conn_id = connect(owner)
    body = {"connection_id": conn_id, "username": "lea", "limit_usd": 5}
    empty = owner.post(SHARES, json={**body, "models_mode": "only", "models": []})
    assert empty.status_code == 422
    # Le modèle par défaut de la connexion n'est pas dans la liste : l'invitée part du premier.
    rule = {"models_mode": "only", "models": ["gpt-6-luna", "gpt-6-luna"]}
    created = owner.post(SHARES, json={**body, **rule})
    assert created.status_code == 201, created.text
    share_id = created.json()["given"][0]["id"]
    assert created.json()["given"][0]["models"] == ["gpt-6-luna"]
    assert friend.post(f"{SHARES}/{share_id}/accept").status_code == 200
    seen = friend.get("/api/settings").json()["connections"][0]
    assert (seen["model"], seen["models"]) == ("gpt-6-luna", ["gpt-6-luna"])
    listed = friend.get(f"/api/settings/connections/{conn_id}/models").json()
    assert listed["models"] == []  # le fournisseur n'a que gpt-6.2-sol
    assert list(listed["prices"]) == ["gpt-6-luna"]  # rien sur les modèles interdits

    # Un modèle interdit ne s'enregistre nulle part.
    choice = {"connection_id": conn_id, "model": "gpt-6.2-sol"}
    levels = {"light_min_level": "debutant", "light_max_level": "debutant"}
    refused = [
        friend.put("/api/settings/roles", json={"main": choice, **levels}),
        friend.put("/api/settings/fallbacks", json={"entries": [choice], "enabled": True}),
    ]
    for response in refused:
        assert response.status_code == 422, response.text
        assert "ne te permet pas" in response.text

    # Règle changée pendant une génération : l'appel suivant est refusé, sans partir.
    ai = ai_of(session_factory, settings, "lea")
    assert ai is not None
    ai_calls.clear()
    asyncio.run(ai.main.complete_json("s", "p", {}))
    assert len(ai_calls) == 1
    change = {"limit_usd": 5, "paused": False, "models_mode": "except", "models": ["gpt-6-luna"]}
    assert other.put(f"{SHARES}/{share_id}", json=change).status_code == 404
    assert friend.put(f"{SHARES}/{share_id}", json=change).status_code == 404
    assert owner.put(f"{SHARES}/{share_id}", json=change).status_code == 200
    with pytest.raises(AIUnavailable, match="ne te permet pas"):
        asyncio.run(ai.main.complete_json("s", "p", {}))
    assert len(ai_calls) == 1
    seen = friend.get("/api/settings").json()["connections"][0]
    assert seen["model"] == "gpt-6.2-sol" and "gpt-6-luna" not in seen["models"]
    # La liste gardée en mémoire suit la nouvelle règle, sans redemander au fournisseur.
    listed = friend.get(f"/api/settings/connections/{conn_id}/models").json()
    assert listed["models"] == ["gpt-6.2-sol"] and "gpt-6-luna" not in listed["prices"]
    assert len(ai_calls) == 1

    # Changer seulement la limite garde la règle ; « tous » la retire.
    kept = owner.put(f"{SHARES}/{share_id}", json={"limit_usd": 6, "paused": False}).json()
    assert kept["given"][0]["models_mode"] == "except"
    free = {"limit_usd": 6, "paused": False, "models_mode": "all"}
    assert owner.put(f"{SHARES}/{share_id}", json=free).json()["given"][0]["models"] == []


def test_model_prices_are_those_of_the_payer(
    people: tuple[TestClient, TestClient, TestClient], ai_calls: list[httpx2.Request]
) -> None:
    owner, friend, other = people
    conn_id = connect(owner)
    friend.post(f"{SHARES}/{share(owner, conn_id)}/accept")
    owner.put(
        "/api/usage/prices",
        json={"model": "gpt-6.2-sol", "input_per_mtok": 3, "output_per_mtok": 7},
    )
    friend.put(
        "/api/usage/prices",
        json={"model": "gpt-6.2-sol", "input_per_mtok": 0, "output_per_mtok": 0},
    )
    url = f"/api/settings/connections/{conn_id}/models"
    for client in (owner, friend):
        prices = client.get(url).json()["prices"]
        assert prices["gpt-6.2-sol"] == {"input_per_mtok": 3, "output_per_mtok": 7}
        # Un modèle connu, même absent de la liste du fournisseur.
        assert prices["gpt-6-luna"] == {"input_per_mtok": 0.1, "output_per_mtok": 0.5}
    assert other.get(url).status_code == 404


def test_a_role_forbidden_later_is_reported_and_falls_back(
    people: tuple[TestClient, TestClient, TestClient],
    session_factory: Factory,
    settings: Settings,
    ai_calls: list[httpx2.Request],
) -> None:
    owner, friend, _ = people
    conn_id = connect(owner)
    share_id = share(owner, conn_id)
    mine = connect(friend)
    assert friend.post(f"{SHARES}/{share_id}/accept").status_code == 200
    choice = {"connection_id": conn_id, "model": "gpt-6.2-sol"}
    levels = {"light_min_level": "debutant", "light_max_level": "debutant"}
    roles = {"main": choice, **levels}
    assert friend.put("/api/settings/roles", json=roles).status_code == 200
    rule = {"limit_usd": 5, "models_mode": "except", "models": ["gpt-6.2-sol"]}
    assert owner.put(f"{SHARES}/{share_id}", json=rule).status_code == 200
    out = friend.get("/api/settings").json()
    assert "ne te permet pas" in out["errors"]["main"]
    assert all(
        (f["connection_id"], f["model"]) != (conn_id, "gpt-6.2-sol") for f in out["fallbacks"]
    )
    # Le reste des réglages s'enregistre encore.
    assert friend.put("/api/settings/roles", json={**roles, "light_auto": False}).is_success
    only_mine = {"entries": [{"connection_id": mine, "model": "gpt-6.2-sol"}], "enabled": True}
    assert friend.put("/api/settings/fallbacks", json=only_mine).status_code == 200
    ai = ai_of(session_factory, settings, "lea")
    assert ai is not None
    asyncio.run(ai.main.complete_json("s", "p", {}))
    with session_factory() as s:
        assert [(u.connection_id, u.paid_by_id) for u in s.query(AIUsage)] == [(mine, None)]
