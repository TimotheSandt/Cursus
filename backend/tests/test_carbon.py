"""Estimation de l'impact carbone des IA (ordre de grandeur, voir app/usage/carbon.py)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.usage import carbon
from tests.test_usage import CountingProvider, _full_course, _use, metered


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ("claude-haiku-5-5", "small"),
        ("gemini-3.1-flash-lite", "small"),
        ("gpt-6-luna", "small"),
        ("llama3.1:8b", "small"),
        ("gemini-3.5-flash", "medium"),
        ("claude-sonnet-5-5", "medium"),
        ("models/gemini-3.1-pro-preview", "medium"),
        ("qwen2.5:72b", "medium"),
        ("anthropic/claude-opus-5-5", "large"),
        ("claude-fable-5-2", "large"),
        ("mistral-large-latest", "large"),
        ("llama3.1:405b", "large"),
        ("modele-inconnu", "medium"),
        # La taille écrite dans le nom passe avant les indices.
        ("gemma-2-27b", "medium"),
        ("llama-3.3-70b-instruct", "medium"),
        ("gemma3:4b", "small"),
        # Un indice court ne vaut que pour un mot entier.
        ("minimax-m2", "medium"),
        ("solar-pro", "medium"),
        ("phi4", "small"),
    ],
)
def test_model_class(model: str, expected: str) -> None:
    assert carbon.model_class(model) == expected


def test_footprint_formula() -> None:
    # Modèle moyen : 1,2 Wh par millier de jetons générés ; l'entrée compte pour 5 %.
    impact = carbon.footprint("claude-sonnet-5-5", 10_000, 1_000)
    assert impact.energy_wh == pytest.approx((1_000 + 10_000 * 0.05) / 1000 * 1.2)
    assert impact.co2_g == pytest.approx(impact.energy_wh / 1000 * 458)
    # Un grand modèle émet plus qu'un petit pour les mêmes jetons.
    small = carbon.footprint("claude-haiku-5-5", 1000, 1000).co2_g
    assert small < carbon.footprint("claude-opus-5-5", 1000, 1000).co2_g
    assert carbon.footprint("x", 0, 0).co2_g == 0


def test_summary_and_estimate_include_carbon(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    _full_course(client, session_factory)
    data = client.get("/api/usage").json()
    expected = 9 * carbon.footprint("gemini-3.5-flash", 1000, 2000).co2_g
    assert data["total"]["co2_g"] == pytest.approx(expected)
    assert data["total"]["energy_wh"] > 0
    [course] = data["courses"]
    assert course["totals"]["co2_g"] == pytest.approx(expected)
    assert data["carbon"]["grid_g_per_kwh"] == 458
    assert data["carbon"]["sources"] and data["carbon"]["sources"][0]["url"].startswith("https")

    _use(metered(session_factory, CountingProvider([])))
    estimate = client.post("/api/usage/estimate", json={"level": "debutant"}).json()
    assert 0 < estimate["plan"]["co2_g"] < estimate["full"]["co2_g"]
    assert estimate["full"]["lines"][0]["co2_g"] == pytest.approx(estimate["full"]["co2_g"])
    assert estimate["carbon"]["method_date"] == carbon.METHOD_DATE
