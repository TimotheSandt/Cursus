"""Suivi du coût des IA : relevé des jetons, synthèse par fournisseur/modèle/cours/niveau,
tarifs saisis, estimation avant création."""

import asyncio
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.ai import claude, http
from app.ai import routes as ai_routes
from app.ai.base import AIError
from app.ai.roles import LabeledProvider
from app.ai.routes import get_ai, get_provider
from app.config import Settings
from app.main import app
from app.models import User
from app.usage import meter
from app.usage.pricing import Price, find_price
from tests.conftest import LEVEL_CONTENT, PLAN, FakeProvider


class CountingProvider(FakeProvider):
    """Faux fournisseur qui signale des jetons pour chaque réponse, comme les vrais."""

    def __init__(self, responses: list[Any], tokens: tuple[int, int] = (1000, 2000)) -> None:
        super().__init__(responses)
        self.tokens = tokens

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        meter.report(*self.tokens)
        return await super().complete_json(system, prompt, schema)


def metered(
    factory: Callable[[], Session],
    inner: Any,
    user_id: int = 1,
    kind: str = "gemini",
    model: str = "gemini-3.5-flash",
) -> LabeledProvider:
    return LabeledProvider(
        inner, f"Gemini · {model}", meter.Meter(factory, user_id, kind, "Gemini perso", model)
    )


def _use(provider: Any) -> None:
    app.dependency_overrides[get_provider] = lambda: provider


# --- Tarifs --------------------------------------------------------------------------------


def test_find_price_exact_dated_prefixed_custom_and_unknown() -> None:
    assert find_price("Qwen3.5-397B-A17B") == Price(0.71, 4.25)  # OVH, casse ignorée
    assert find_price("gpt-oss-120b") == Price(0.09, 0.47)
    assert find_price("claude-sonnet-5-5") == Price(2.0, 10.0)
    assert find_price("claude-opus-5-5-20261101") == Price(4.0, 20.0)
    assert find_price("anthropic/claude-haiku-5-5") == Price(0.10, 0.50)
    assert find_price("models/gemini-3.5-flash") == Price(1.50, 9.0)
    assert find_price("mon-modele") is None
    custom = {"mon-modele": Price(1, 2), "gemini-3.5-flash": Price(0, 0)}
    assert find_price("mon-modele", custom) == Price(1, 2)
    assert find_price("gemini-3.5-flash", custom) == Price(0, 0)  # le tarif du compte d'abord
    assert Price(2.0, 10.0).cost(1_000_000, 100_000) == pytest.approx(3.0)


# --- Relevé des jetons par les fournisseurs ------------------------------------------------


def test_providers_report_tokens() -> None:
    with meter.collect() as reports:
        http._report_openai({"usage": {"prompt_tokens": 10, "completion_tokens": 20}})
        http._report_openai({"usage": {"prompt_tokens": 1, "completion_tokens": 2, "cost": 0.5}})
        http._report_openai({"choices": []})  # pas de champ usage : rien
        claude._report(
            SimpleNamespace(  # type: ignore[arg-type]
                usage={
                    "input_tokens": 5,
                    "cache_creation_input_tokens": 100,
                    "cache_read_input_tokens": 50,
                    "output_tokens": 7,
                },
                total_cost_usd=0.01,
            )
        )
    assert reports == [
        meter.Report(10, 20, None),
        meter.Report(1, 2, 0.5),
        meter.Report(155, 7, 0.01),
    ]
    # Hors d'un relevé : sans effet.
    meter.report(1, 1)


def test_failed_call_is_still_recorded(
    session_factory: sessionmaker[Session], client: TestClient
) -> None:
    provider = metered(session_factory, CountingProvider([]))  # aucune réponse : AIError
    with pytest.raises(AIError):
        asyncio.run(provider.complete_json("s", "p", {}))
    data = client.get("/api/usage").json()
    assert data["total"]["calls"] == 1
    assert data["total"]["input_tokens"] == 1000
    assert data["outside_courses"]["calls"] == 1


# --- Synthèse ------------------------------------------------------------------------------


def _full_course(client: TestClient, factory: Callable[[], Session]) -> dict[str, Any]:
    _use(metered(factory, CountingProvider(PLAN + LEVEL_CONTENT)))
    created = client.post("/api/courses", json={"topic": "électricité", "generate_all": True})
    assert created.status_code == 201, created.text
    return dict(client.get(f"/api/courses/{created.json()['id']}").json())


def test_summary_by_provider_model_course_level_and_purpose(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    course = _full_course(client, session_factory)
    assert course["error"] is None
    data = client.get("/api/usage").json()

    # Découpage + plan du niveau + 7 étapes (résumé, 3 leçons, 2 tests, examen).
    total = data["total"]
    assert total["calls"] == 9
    assert total["input_tokens"] == 9000 and total["output_tokens"] == 18000
    # Gemini 3.5 Flash : 1,50 $ / 9 $ par million de jetons.
    assert total["cost_usd"] == pytest.approx(9 * (1000 * 1.5 + 2000 * 9) / 1e6)
    assert total["unpriced_calls"] == 0

    [provider] = data["providers"]
    assert provider["kind"] == "gemini" and provider["connection"] == "Gemini perso"
    assert [m["model"] for m in provider["models"]] == ["gemini-3.5-flash"]

    [line] = data["courses"]
    assert line["course_id"] == course["id"] and line["exists"]
    assert line["title"] == course["title"]  # titre écrit par le plan, pas le sujet
    levels = {lv["title"]: lv["totals"]["calls"] for lv in line["levels"]}
    level_title = course["levels"][0]["title"]
    assert levels == {"Tout le cours": 1, level_title: 8}
    purposes = {p["purpose"]: p["totals"]["calls"] for p in line["purposes"]}
    assert purposes == {"plan": 2, "lesson": 3, "test": 2, "exam": 1, "recap": 1}
    assert {p["label"] for p in data["purposes"]} >= {"Plans", "Leçons", "Examens"}
    assert len(data["daily"]) == 1 and data["daily"][0]["totals"]["calls"] == 9

    # Cours supprimé : son coût reste compté.
    assert client.delete(f"/api/courses/{course['id']}").status_code == 204
    [line] = client.get("/api/usage").json()["courses"]
    assert not line["exists"] and line["totals"]["calls"] == 9
    assert client.get("/api/usage?days=7").json()["total"]["calls"] == 9


def test_renamed_connection_keeps_its_costs(
    client: TestClient, session_factory: sessionmaker[Session], settings: Settings
) -> None:
    """Renommer une connexion ne crée pas un nouveau fournisseur dans les coûts : ses appels
    passés restent sur la même ligne, affichée sous son nom actuel (CST-06)."""
    body = {"label": "Gemini perso", "model": "gemini-3.5-flash", "secret": "k"}
    created = client.post("/api/settings/connections", json={"kind": "gemini", **body})
    conn_id = created.json()["connections"][-1]["id"]

    def call() -> None:
        with session_factory() as session:
            user = session.query(User).one()
            ai = ai_routes._ai_set(session, settings, user, session_factory)
        assert ai is not None and isinstance(ai.main, LabeledProvider)
        assert ai.main.usage is not None
        ai.main.usage.save([meter.Report(1000, 2000)])

    call()
    assert (
        client.put(
            f"/api/settings/connections/{conn_id}", json={**body, "label": "Gemini école"}
        ).status_code
        == 200
    )
    call()
    [provider] = client.get("/api/usage").json()["providers"]
    assert provider["connection"] == "Gemini école" and provider["totals"]["calls"] == 2
    assert provider["connection_id"] == conn_id

    # Connexion supprimée : ses coûts restent, sous son dernier nom. Sans nom choisi, la
    # ligne prend le nom du fournisseur ; un appel enregistré avant le suivi par connexion
    # (sans connection_id) reste regroupé par nom.
    created = client.post("/api/settings/connections", json={"kind": "gemini", **body, "label": ""})
    second = created.json()["connections"][-1]["id"]
    assert client.delete(f"/api/settings/connections/{conn_id}").status_code == 200
    call()
    meter.Meter(session_factory, 1, "gemini", "Ancien nom", "m").save([meter.Report(1, 1)])
    names = {p["connection"]: p for p in client.get("/api/usage").json()["providers"]}
    assert set(names) == {"Gemini école", "Gemini", "Ancien nom"}
    assert names["Gemini"]["connection_id"] == second
    assert names["Gemini école"]["totals"]["calls"] == 2
    assert names["Ancien nom"]["connection_id"] is None


def test_subscription_is_included_and_local_is_free(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    async def run() -> None:
        sub = metered(
            session_factory,
            CountingProvider([{}]),
            kind="claude_subscription",
            model="claude-sonnet-5-5",
        )
        local = metered(session_factory, CountingProvider([{}]), kind="ollama", model="llama4")
        await sub.complete_json("s", "p", {})
        await local.complete_json("s", "p", {})

    asyncio.run(run())
    data = client.get("/api/usage").json()
    assert data["total"]["cost_usd"] == 0
    assert data["total"]["included_usd"] == pytest.approx((1000 * 2 + 2000 * 10) / 1e6)
    subs = {p["kind"]: p["subscription"] for p in data["providers"]}
    assert subs == {"claude_subscription": True, "ollama": False}
    assert data["unpriced_models"] == []


def test_custom_price_prices_unknown_model(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    provider = metered(
        session_factory, CountingProvider([{}]), kind="openai_compatible", model="m1"
    )
    asyncio.run(provider.complete_json("s", "p", {}))
    data = client.get("/api/usage").json()
    assert data["total"]["unpriced_calls"] == 1 and data["unpriced_models"] == ["m1"]

    saved = client.put(
        "/api/usage/prices", json={"model": "m1", "input_per_mtok": 1, "output_per_mtok": 2}
    )
    assert saved.status_code == 200
    assert saved.json()["custom"] == [{"model": "m1", "input_per_mtok": 1, "output_per_mtok": 2}]
    assert any(p["model"] == "claude-opus-5-5" for p in saved.json()["builtin"])
    data = client.get("/api/usage").json()
    assert data["total"]["cost_usd"] == pytest.approx((1000 * 1 + 2000 * 2) / 1e6)
    assert data["unpriced_models"] == []

    assert client.delete("/api/usage/prices?model=m1").json()["custom"] == []
    assert client.delete("/api/usage/prices?model=m1").status_code == 404
    bad = client.put(
        "/api/usage/prices", json={"model": "m1", "input_per_mtok": -1, "output_per_mtok": 1}
    )
    assert bad.status_code == 422


def test_usage_and_prices_are_per_account(
    client: TestClient,
    session_factory: sessionmaker[Session],
    new_client: Callable[[str], TestClient],
) -> None:
    _full_course(client, session_factory)
    client.put("/api/usage/prices", json={"model": "m1", "input_per_mtok": 1, "output_per_mtok": 1})
    other = new_client("autre@example.com")
    data = other.get("/api/usage").json()
    assert data["total"]["calls"] == 0 and data["courses"] == [] and data["providers"] == []
    assert other.get("/api/usage/prices").json()["custom"] == []
    assert other.delete("/api/usage/prices?model=m1").status_code == 404


def test_usage_requires_login(anonymous_client: TestClient) -> None:
    assert anonymous_client.get("/api/usage").status_code == 401
    assert anonymous_client.post("/api/usage/estimate", json={}).status_code == 401
    assert anonymous_client.get("/api/usage/prices").status_code == 401


# --- Estimation ----------------------------------------------------------------------------


def test_estimate_with_defaults(client: TestClient, session_factory: sessionmaker[Session]) -> None:
    _use(metered(session_factory, CountingProvider([])))
    response = client.post("/api/usage/estimate", json={"level": "debutant", "level_end": "avance"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["basis"] == "defaults" and data["levels"] == 3
    assert data["now"] == data["plan"]
    [plan_line] = data["plan"]["lines"]
    # Découpage + un plan par niveau.
    assert plan_line["role"] == "main" and plan_line["calls"] == 4
    assert plan_line["model"] == "gemini-3.5-flash"
    assert 0 < data["plan"]["cost_usd"] < data["full"]["cost_usd"]
    # Cours complet : 14 étapes par niveau en plus des plans.
    assert data["full"]["lines"][0]["calls"] == 4 + 3 * 14

    papers = client.post(
        "/api/usage/estimate", json={"level": "debutant", "use_papers": True, "generate_all": True}
    ).json()
    assert papers["plan"]["lines"][0]["calls"] == 2 + 2
    assert papers["now"] == papers["full"]
    bad = client.post("/api/usage/estimate", json={"level": "expert", "level_end": "debutant"})
    assert bad.status_code == 422


def test_estimate_uses_history_and_roles(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    from app.ai.roles import AISet

    _full_course(client, session_factory)
    main = metered(session_factory, CountingProvider([]), model="claude-opus-5-5", kind="anthropic")
    light = metered(session_factory, CountingProvider([]), model="gemini-3.5-flash")
    review = metered(
        session_factory, CountingProvider([]), model="mon-relecteur", kind="openai_compatible"
    )
    app.dependency_overrides[get_ai] = lambda: AISet(
        main=main,
        light=light,
        review=review,
        light_levels=frozenset({"debutant"}),
        review_auto=True,
        review_scope="lecon",
    )
    data = client.post(
        "/api/usage/estimate", json={"level": "debutant", "level_end": "intermediaire"}
    ).json()
    # Assez d'appels pour le plan, les leçons, les tests, mais pas pour tout (relectures…).
    assert data["basis"] == "mixed"
    # Étapes par niveau d'après le cours déjà fait : 3 leçons, 2 tests, 1 résumé, 1 examen.
    assert data["steps_per_level"] == {"lesson": 3, "test": 2, "recap": 1, "exam": 1}
    lines = {line["role"]: line for line in data["full"]["lines"]}
    # Débutant (sauf examen) par l'IA économique, intermédiaire par l'IA principale.
    assert lines["light"]["calls"] == 6 and lines["light"]["model"] == "gemini-3.5-flash"
    assert lines["main"]["calls"] == 3 + 1 + 7
    # Relecture de chaque étape, modèle sans tarif : coût inconnu signalé.
    assert lines["review"]["calls"] == 14 and lines["review"]["cost_usd"] is None
    assert data["full"]["unpriced_models"] == ["mon-relecteur"]
    # Leçons : moyenne de l'historique (1000 jetons d'entrée par appel, 3 appels relevés).
    assert lines["light"]["input_tokens"] == 3 * 1000 + 2 * 3500 + 1 * 3500


def test_estimate_counts_whole_level_and_course_reviews(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    from app.ai.roles import AISet

    main = metered(session_factory, CountingProvider([]))
    review = metered(session_factory, CountingProvider([]), model="gemini-3.1-flash-lite")

    def review_line(scope: str, iterations: int) -> dict[str, Any]:
        app.dependency_overrides[get_ai] = lambda: AISet(
            main=main,
            review=review,
            review_auto=True,
            review_scope=scope,
            review_iterations=iterations,
        )
        data = client.post(
            "/api/usage/estimate", json={"level": "debutant", "level_end": "intermediaire"}
        ).json()
        line: dict[str, Any] = next(li for li in data["full"]["lines"] if li["role"] == "review")
        return line

    # Sans historique : 14 étapes par niveau, 65 000 jetons écrits par niveau (contenu relu).
    by_lesson = review_line("lecon", 1)
    assert by_lesson["calls"] == 28 and by_lesson["input_tokens"] == 28 * 6_000
    # Niveau entier : 2 appels par niveau (8 étapes jugées au plus par appel), chacun lit tout
    # le niveau, plus une relecture après les réécritures (une étape sur quatre).
    level = review_line("niveau", 1)
    assert level["calls"] == 2 * (2 + 1)
    assert level["input_tokens"] == 6 * (65_000 + 1_500)
    assert level["output_tokens"] == 2 * (14 + 3.5) * 1_500
    assert level["input_tokens"] > by_lesson["input_tokens"]
    # Sans aller-retour : pas de relecture après réécriture.
    assert review_line("niveau", 0)["calls"] == 4
    # Cours entier : chaque appel lit le cours, plafonné à 75 000 jetons.
    course = review_line("cours", 1)
    assert course["calls"] == 4 + 1 and course["input_tokens"] == 5 * (75_000 + 1_500)
    # Sections : une par test de module, plus le résumé et l'examen (5 par niveau).
    section = review_line("section", 0)
    assert section["calls"] == 10 and section["input_tokens"] == 10 * (13_000 + 1_500)


def test_gemini_reports_thoughts_as_output(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.ai.gemini import GeminiProvider

    provider = GeminiProvider("cle", "gemini-3.5-flash")
    response = SimpleNamespace(
        text='{"a": 1}',
        usage_metadata=SimpleNamespace(
            prompt_token_count=100, candidates_token_count=20, thoughts_token_count=30
        ),
    )

    async def fake(**_: Any) -> Any:
        return response

    monkeypatch.setattr(provider._client.aio.models, "generate_content", fake)
    with meter.collect() as reports:
        assert asyncio.run(provider.complete_json("s", "p", {})) == {"a": 1}
    assert reports == [meter.Report(100, 50)]
