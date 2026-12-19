"""Sources d'un cours : papiers et documents réunis, classés par poids puis par l'IA."""

from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session, sessionmaker

from tests.conftest import LESSON, LEVEL_PLAN, FakeProvider, outline
from tests.test_papers import QUERY, FakeBases, bases, picks  # noqa: F401  (fixture)


def _course_with_sources(client: TestClient, fake_provider: FakeProvider) -> dict[str, Any]:
    """Cours appuyé sur 2 papiers et 1 document ; une leçon cite [P2] et le document, une
    autre propose 2 lectures."""
    text = "Le courant : des charges qui bougent. La tension, différence de potentiel."
    up = client.post("/api/documents", files={"file": ("ohm.md", text.encode())})
    doc = up.json()
    cited = {"blocks": [*LESSON["blocks"], {"type": "text", "markdown": "Voir [P2]."}]}
    fake_provider.responses.extend([QUERY, picks(3, 1), outline("avance"), LEVEL_PLAN])
    created = client.post(
        "/api/courses",
        json={
            "topic": "électricité",
            "level": "avance",
            "use_papers": True,
            "document_ids": [doc["id"]],
        },
    ).json()
    course: dict[str, Any] = client.get(f"/api/courses/{created['id']}").json()
    lessons = [le["id"] for m in course["levels"][0]["modules"] for le in m["lessons"]]
    fake_provider.responses.append(cited)
    client.post(f"/api/lessons/{lessons[1]}/generate")
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{lessons[2]}/generate")
    fake_provider.responses.extend([QUERY, picks(4, 5)])
    client.post(f"/api/lessons/{lessons[2]}/papers")
    return course


def test_sources_gathered_and_weighted(
    client: TestClient,
    fake_provider: FakeProvider,
    bases: FakeBases,  # noqa: F811
    new_client: Callable[[str], TestClient],
) -> None:
    course = _course_with_sources(client, fake_provider)
    out = client.get(f"/api/courses/{course['id']}/sources").json()
    titles = [(s["title"], s["kind"], s["tier"]) for s in out["sources"]]
    # Base du cours + citée dans 2 leçons (document), base + citée (Paper 1), base seule
    # (Paper 3), puis les lectures proposées.
    assert titles == [
        ("ohm.md", "document", "essentielle"),
        ("Paper 1", "paper", "essentielle"),
        ("Paper 3", "paper", "essentielle"),
        ("Paper 5", "paper", "autre"),
        ("Paper 4", "paper", "autre"),
    ]
    assert out["ranked_by"] is None
    assert [u["title"] for u in out["sources"][0]["cited_in"]] == ["Le courant", "La tension"]
    paper1 = out["sources"][1]
    assert paper1["base"] and len(paper1["cited_in"]) == 1 and paper1["paper"]["year"] == 2021
    assert out["sources"][3]["reasons"] == ["Raison 5."]

    # Un autre compte ne voit pas les sources d'un cours privé.
    other = new_client("autre@example.com")
    assert other.get(f"/api/courses/{course['id']}/sources").status_code == 404
    assert other.post(f"/api/courses/{course['id']}/sources/rank").status_code == 404

    # Un lecteur les voit, sans pouvoir les faire classer.
    token = client.post(f"/api/courses/{course['id']}/sharing/link").json()["link_token"]
    other.post(f"/api/shared/{token}")
    assert len(other.get(f"/api/courses/{course['id']}/sources").json()["sources"]) == 5
    assert other.post(f"/api/courses/{course['id']}/sources/rank").status_code == 403


def test_ai_picks_essentials_and_gems_only_from_the_list(
    client: TestClient,
    fake_provider: FakeProvider,
    bases: FakeBases,  # noqa: F811
) -> None:
    course = _course_with_sources(client, fake_provider)
    fake_provider.rankings.append(
        {
            "picks": [
                {"number": 2, "tier": "essentielle", "reason": "Le cœur du cours."},
                {"number": 4, "tier": "pepite", "reason": "Une idée surprenante."},
                {"number": 2, "tier": "pepite", "reason": "Doublon ignoré."},
                {"number": 99, "tier": "essentielle", "reason": "Inventée."},
            ]
        }
    )
    out = client.post(f"/api/courses/{course['id']}/sources/rank").json()
    prompt = fake_provider.ranking_prompts[-1]
    assert "Paper 5" in prompt and "citée dans" in prompt
    assert [(s["title"], s["tier"], s["note"]) for s in out["sources"]] == [
        ("Paper 1", "essentielle", "Le cœur du cours."),
        ("Paper 5", "pepite", "Une idée surprenante."),
        ("ohm.md", "autre", None),
        ("Paper 3", "autre", None),
        ("Paper 4", "autre", None),
    ]
    assert out["ranked_by"] == "fake" and out["ranked_at"]
    # Gardé avec le cours.
    again = client.get(f"/api/courses/{course['id']}/sources").json()
    assert again["sources"] == out["sources"]

    # Échec de l'IA : 424, l'ancien classement reste.
    failed = client.post(f"/api/courses/{course['id']}/sources/rank")
    assert failed.status_code == 424
    assert client.get(f"/api/courses/{course['id']}/sources").json() == again

    # Réponse sans aucun choix valide : un échec aussi, l'ancien classement reste.
    fake_provider.rankings.append(
        {"picks": [{"number": 42, "tier": "pepite", "reason": "Inventée."}]}
    )
    empty = client.post(f"/api/courses/{course['id']}/sources/rank")
    assert empty.status_code == 424 and "aucune source" in empty.json()["detail"]
    assert client.get(f"/api/courses/{course['id']}/sources").json() == again


def test_course_without_sources(client: TestClient, fake_provider: FakeProvider) -> None:
    fake_provider.responses.extend([outline("debutant"), LEVEL_PLAN])
    created = client.post("/api/courses", json={"topic": "électricité"}).json()
    out = client.get(f"/api/courses/{created['id']}/sources").json()
    assert out == {"sources": [], "ranked_by": None, "ranked_at": None}
    assert client.post(f"/api/courses/{created['id']}/sources/rank").status_code == 409


def test_sources_ranked_automatically_when_new_ones_arrive(
    client: TestClient,
    fake_provider: FakeProvider,
    bases: FakeBases,  # noqa: F811
) -> None:
    first = {"picks": [{"number": 1, "tier": "essentielle", "reason": "Base."}]}
    fake_provider.rankings.extend([first])
    course = _course_with_sources(client, fake_provider)
    # Classé une fois à la création (papiers choisis + document), puis à l'arrivée des
    # lectures proposées : la 2e fois, plus de réponse préparée, l'échec est ignoré.
    assert len(fake_provider.ranking_prompts) == 2
    assert "Paper 4" not in fake_provider.ranking_prompts[0]
    assert "Paper 4" in fake_provider.ranking_prompts[1]
    out = client.get(f"/api/courses/{course['id']}/sources").json()
    assert out["ranked_by"] == "fake"  # l'ancien classement reste
    assert out["sources"][0]["tier"] == "essentielle" and out["sources"][0]["note"] == "Base."

    # Reclassé si les sources ont changé depuis le dernier classement réussi, sinon rien.
    lesson_id = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    fake_provider.rankings.append(
        {"picks": [{"number": 2, "tier": "pepite", "reason": "Étonnant."}]}
    )
    fake_provider.responses.extend([QUERY, picks(4, 5)])
    client.post(f"/api/lessons/{lesson_id}/papers")
    assert len(fake_provider.ranking_prompts) == 3  # le classement précédent avait échoué
    fake_provider.responses.extend([QUERY, picks(5, 4)])
    client.post(f"/api/lessons/{lesson_id}/papers")
    assert len(fake_provider.ranking_prompts) == 3  # mêmes sources : rien à reclasser
    fake_provider.rankings.append(first)
    client.post(f"/api/courses/{course['id']}/sources/rank")  # à la demande : toujours
    assert len(fake_provider.ranking_prompts) == 4


def test_sources_read_lesson_papers_in_one_query(
    client: TestClient,
    fake_provider: FakeProvider,
    bases: FakeBases,  # noqa: F811
    session_factory: sessionmaker[Session],
) -> None:
    course = _course_with_sources(client, fake_provider)
    engine = session_factory.kw["bind"]
    statements: list[str] = []

    def record(*args: Any) -> None:
        statements.append(args[2])

    event.listen(engine, "before_cursor_execute", record)
    try:
        client.get(f"/api/courses/{course['id']}/sources")
    finally:
        event.remove(engine, "before_cursor_execute", record)
    # Une seule lecture des lectures de leçons, quel que soit le nombre de leçons.
    assert sum("FROM lesson_papers" in s for s in statements) == 1
