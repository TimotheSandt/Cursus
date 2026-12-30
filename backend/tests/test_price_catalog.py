"""Tarifs et modèles relevés automatiquement (CST-07, CST-08)."""

import asyncio
import copy
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.ai import routes as ai_routes
from app.ai.base import AIError
from app.ai.http import _HttpProvider
from app.models import AIUsage, PriceCatalog, User
from app.usage import catalog, pricing
from app.usage.pricing import PRICES, PRICES_DATE, Price, find_price

Factory = sessionmaker[Session]
URL = "https://prix.example/modeles.json"
NOW = datetime(2026, 12, 30, 8, tzinfo=UTC)


def entry(provider: str, read: Any, written: Any, **more: Any) -> dict[str, Any]:
    """Modèle au format de LiteLLM ; prix en dollars par million de jetons."""
    return {
        "litellm_provider": provider,
        "mode": "chat",
        "input_cost_per_token": read / 1e6 if isinstance(read, int | float) else read,
        "output_cost_per_token": written / 1e6 if isinstance(written, int | float) else written,
        **more,
    }


BODY: dict[str, Any] = {
    "sample_spec": {"mode": "one of: chat, embedding…", "litellm_provider": "…"},
    "claude-opus-5-5": entry("anthropic", 4, 20),
    "gemini/gemini-4-argon": entry("gemini", 4, 20),
    "vertex_ai/gemini-4-argon": entry("vertex_ai", 9, 90),
    "gpt-6.2-sol": entry("openai", 2, 10),
    "mistral/mistral-large-latest": entry("mistral", 0.7, 2.1),
}


@pytest.fixture(autouse=True)
def clean() -> Iterator[None]:
    pricing.set_live(None)
    yield
    pricing.set_live(None)
    catalog.source.transport = None


def serve(body: Any, status: int = 200) -> list[httpx2.Request]:
    calls: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        return httpx2.Response(status, json=body)

    catalog.source.transport = httpx2.MockTransport(handle)
    return calls


def refresh(factory: Factory, now: datetime = NOW) -> bool:
    return asyncio.run(catalog.refresh(factory, URL, now))


def test_new_model_gets_its_price_and_new_prices_replace_builtin(session_factory: Factory) -> None:
    assert find_price("gemini-4-argon") is None
    serve(BODY)
    assert refresh(session_factory)
    assert find_price("gemini-4-argon") == pricing.Listed(4, 20, "gemini")  # pas celui de Vertex
    assert find_price("models/gemini-4-argon-001") is not None
    assert find_price("mistral-large-latest") == pricing.Listed(0.7, 2.1, "mistral")
    # Absent du relevé : tarif intégré. Tarif du compte : toujours d'abord.
    assert find_price("gpt-6-luna") == PRICES["gpt-6-luna"]
    assert find_price("gemini-4-argon", {"gemini-4-argon": Price(1, 1)}) == Price(1, 1)
    # Autre modèle au nom proche : prix inconnu, pas celui du voisin.
    assert find_price("gemini-4-argon-ultra") is None


def test_source_is_read_again_only_when_old_and_kept_after_a_restart(
    session_factory: Factory,
) -> None:
    calls = serve(BODY)
    assert refresh(session_factory)
    pricing.set_live(None)  # redémarrage
    assert not refresh(session_factory, NOW + timedelta(hours=1))
    assert len(calls) == 1 and find_price("gemini-4-argon") is not None
    assert refresh(session_factory, NOW + catalog.REFRESH_EVERY)
    assert len(calls) == 2
    with session_factory() as s:
        assert s.query(PriceCatalog).count() == 1


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({}, 200),
        ([], 200),
        ({"claude-opus-5-5": BODY["claude-opus-5-5"]}, 200),  # tronqué
        (BODY, 500),
    ],
)
def test_broken_source_keeps_last_known_prices(
    session_factory: Factory, body: Any, status: int
) -> None:
    serve(BODY)
    refresh(session_factory)
    serve(body, status)
    with pytest.raises(catalog.CatalogError):
        refresh(session_factory, NOW + timedelta(days=1))
    assert find_price("gemini-4-argon") == pricing.Listed(4, 20, "gemini")
    assert pricing.prices_date() == "2026-12-30"


def test_background_task_survives_a_failure(
    session_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(catalog, "TICK_SECONDS", 0.0)
    calls: list[int] = []

    def handle(_: httpx2.Request) -> httpx2.Response:
        calls.append(1)
        if len(calls) == 1:
            raise httpx2.ConnectError("panne")
        return httpx2.Response(200, json=BODY)

    catalog.source.transport = httpx2.MockTransport(handle)

    async def run() -> None:
        task = asyncio.create_task(catalog.keep_fresh(session_factory, URL))
        for _ in range(500):
            if pricing.is_live():
                break
            await asyncio.sleep(0.01)
        task.cancel()

    asyncio.run(run())
    assert len(calls) == 2 and pricing.is_live()


def test_absurd_missing_or_free_prices_are_never_used() -> None:
    body = copy.deepcopy(BODY)
    body["gpt-6.2-sol"] = entry("openai", 0.002, 0.01)  # 1 000 fois moins cher
    body["gpt-gratuit"] = entry("openai", 0, 0)
    body["gpt-sans-prix"] = {"litellm_provider": "openai", "mode": "chat"}
    body["gpt-texte"] = entry("openai", "2", "10")
    body["gpt-nan"] = entry("openai", float("nan"), 1)
    body["gpt-image"] = {**entry("openai", 1, 1), "mode": "image_generation"}
    body["us/claude-opus-5-5"] = entry("anthropic", 5, 30)
    found = catalog.parse(body, {}, date(2026, 12, 30))
    assert found["gpt-6.2-sol"] == pricing.Listed(2, 10, "openai")
    assert found["claude-opus-5-5"].input_per_mtok == 4
    assert not {"gpt-gratuit", "gpt-sans-prix", "gpt-texte", "gpt-nan", "gpt-image"} & set(found)


def test_past_costs_do_not_follow_new_prices(client: TestClient, session_factory: Factory) -> None:
    with session_factory() as s:
        user = s.query(User).one()
        for source, cost in (("price", 0.5), ("none", None)):
            s.add(
                AIUsage(
                    user_id=user.id,
                    provider_kind="mistral",
                    model="mistral-large-latest",
                    input_tokens=1_000_000,
                    output_tokens=0,
                    cost_usd=cost,
                    cost_source=source,
                )
            )
        s.commit()
    serve(BODY)
    refresh(session_factory)
    # 0,50 $ figé ; l'appel sans prix prend le tarif actuel (0,70 $).
    assert client.get("/api/usage").json()["total"]["cost_usd"] == pytest.approx(1.2)
    price = {"model": "mistral-large-latest", "input_per_mtok": 3, "output_per_mtok": 3}
    client.put("/api/usage/prices", json=price)
    assert client.get("/api/usage").json()["total"]["cost_usd"] == pytest.approx(6)


def test_prices_and_suggested_models_follow_the_catalog(
    client: TestClient, session_factory: Factory
) -> None:
    before = client.get("/api/usage/prices").json()
    assert (before["prices_date"], before["automatic"]) == (PRICES_DATE, False)
    body = copy.deepcopy(BODY)
    body["claude-nouveau-6"] = entry("anthropic", 1, 2)
    body["claude-ancien-1"] = entry("anthropic", 1, 2, deprecation_date="2026-01-01")
    body["claude-haiku-5-5"] = entry("anthropic", 0.1, 0.5, deprecation_date="2026-12-15")
    serve(body)
    refresh(session_factory)
    after = client.get("/api/usage/prices").json()
    assert (after["prices_date"], after["automatic"]) == ("2026-12-30", True)
    names = [p["model"] for p in after["builtin"]]
    assert "gemini-4-argon" in names and "claude-ancien-1" not in names
    assert find_price("claude-ancien-1") is not None  # retiré : son prix sert encore
    kinds = {k["name"]: k["models"] for k in client.get("/api/settings").json()["kinds"]}
    for kind in ("anthropic", "claude_subscription"):
        assert "claude-nouveau-6" in kinds[kind] and "claude-ancien-1" not in kinds[kind]
        assert "claude-haiku-5-5" not in kinds[kind]  # conseillé par Cursus, mais retiré depuis


def test_provider_model_list_is_cached_until_refresh_or_new_key(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        return httpx2.Response(200, json={"data": [{"id": f"m{len(calls)}"}]})

    monkeypatch.setattr(_HttpProvider, "transport", httpx2.MockTransport(handle))
    created = client.post(
        "/api/settings/connections", json={"kind": "openai", "model": "m", "secret": "k1"}
    ).json()
    conn_id = created["connections"][-1]["id"]
    url = f"/api/settings/connections/{conn_id}/models"
    assert client.get(url).json()["models"] == ["m1"]
    assert client.get(url).json()["models"] == ["m1"]
    assert client.get(f"{url}?refresh=true").json()["models"] == ["m2"]
    client.put(f"/api/settings/connections/{conn_id}", json={"model": "m", "secret": "k2"})
    assert client.get(url).json()["models"] == ["m3"]
    monkeypatch.setattr(ai_routes, "MODELS_TTL", 0.0)  # liste lue ensuite : expirée d'emblée
    assert client.get(f"{url}?refresh=true").json()["models"] == ["m4"]
    assert client.get(url).json()["models"] == ["m5"]


def test_failed_model_list_is_kept_a_moment_and_never_shown_to_a_friend(
    client: TestClient,
    new_client: Callable[[str], TestClient],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    async def fail(conn: Any, is_admin: bool) -> list[str]:
        calls.append(conn.kind)
        raise AIError("https://ia.interne.example injoignable")

    monkeypatch.setattr(ai_routes, "list_models", fail)
    friend = new_client("lea@example.com")
    friend.put("/api/auth/username", json={"username": "lea"})
    client.put("/api/auth/username", json={"username": "timothe"})
    body = {
        "kind": "openai_compatible",
        "model": "m",
        "secret": "k",
        "base_url": "https://ia.interne.example/v1",
    }
    conn_id = client.post("/api/settings/connections", json=body).json()["connections"][-1]["id"]
    share = {"connection_id": conn_id, "username": "lea", "limit_usd": 1}
    share_id = client.post("/api/settings/shares", json=share).json()["given"][-1]["id"]
    friend.post(f"/api/settings/shares/{share_id}/accept")

    url = f"/api/settings/connections/{conn_id}/models"
    assert "interne" in client.get(url).json()["error"]
    assert "interne" in client.get(url).json()["error"]
    assert len(calls) == 1
    assert friend.get(url).json()["error"] == "Service injoignable."
    client.get(f"{url}?refresh=true")
    assert len(calls) == 3
