"""Papiers scientifiques : recherche (bases simulées), choix par l'IA, cours, leçons, tuteur."""

from collections.abc import Callable, Iterator
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from app.papers import client as papers_client
from tests.conftest import LESSON, LEVEL_PLAN, PLAN, FakeProvider, outline


def s2_item(n: int, review: bool = False, abstract: str = "An abstract.") -> dict[str, Any]:
    return {
        "paperId": f"s2-{n}",
        "title": f"Paper {n}",
        "authors": [{"name": "Ada Lovelace"}, {"name": "Alan Turing"}],
        "year": 2020 + n,
        "abstract": abstract,
        "externalIds": {"DOI": f"10.1000/{n}"},
        "url": f"https://www.semanticscholar.org/paper/s2-{n}",
        "openAccessPdf": {"url": f"https://example.org/{n}.pdf"} if n % 2 else None,
        "citationCount": 10 * n,
        "venue": "Nature",
        "publicationTypes": ["Review"] if review else ["JournalArticle"],
    }


ARXIV = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2101.00001v2</id>
    <published>2021-01-01T00:00:00Z</published>
    <title>Quantum
      tunnelling</title>
    <summary>We study tunnelling.</summary>
    <author><name>Emmy Noether</name></author>
    <link title="pdf" href="https://arxiv.org/pdf/2101.00001v2"/>
  </entry>
</feed>"""


class FakeBases:
    """Semantic Scholar et arXiv simulés ; garde les requêtes reçues."""

    def __init__(self) -> None:
        self.s2: list[dict[str, Any]] | int = [s2_item(n) for n in range(1, 6)]
        self.arxiv: str | int = ARXIV
        self.requests: list[httpx2.Request] = []
        # Codes d'erreur renvoyés par Semantic Scholar à partir du 2e appel (quota).
        self.s2_later: int | None = None

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if request.url.host == "api.semanticscholar.org":
            if isinstance(self.s2, int):
                return httpx2.Response(self.s2)
            s2_calls = sum(r.url.host == "api.semanticscholar.org" for r in self.requests)
            if self.s2_later and s2_calls > 1:
                return httpx2.Response(self.s2_later)
            items = self.s2
            if request.url.params.get("publicationTypes") == "Review":
                items = [i for i in items if "Review" in i["publicationTypes"]]
            return httpx2.Response(200, json={"data": items})
        if isinstance(self.arxiv, int):
            return httpx2.Response(self.arxiv)
        return httpx2.Response(200, text=self.arxiv)


@pytest.fixture
def bases(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeBases]:
    fake = FakeBases()
    monkeypatch.setattr(
        papers_client,
        "client_factory",
        lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(fake.handler)),
    )
    yield fake


QUERY = {"query": "electric circuits"}


def picks(*numbers: int) -> dict[str, Any]:
    return {"picks": [{"number": n, "reason": f"Raison {n}."} for n in numbers]}


def _lesson_id(course: dict[str, Any]) -> int:
    return course["levels"][0]["modules"][1]["lessons"][0]["id"]  # type: ignore[no-any-return]


def test_search_falls_back_to_arxiv_and_cleans_entries(bases: FakeBases) -> None:
    import asyncio

    bases.s2 = 429  # quota partagé saturé
    found = asyncio.run(papers_client.search("tunnelling"))
    assert [(p.source, p.external_id, p.title, p.year) for p in found] == [
        ("arxiv", "2101.00001v2", "Quantum tunnelling", 2021)
    ]
    assert found[0].pdf_url == "https://arxiv.org/pdf/2101.00001v2"

    bases.arxiv = 503
    with pytest.raises(papers_client.PaperSearchError):
        asyncio.run(papers_client.search("tunnelling"))

    # Entités XML refusées avant l'analyse.
    bases.arxiv = ARXIV.replace(
        "<feed", '<!DOCTYPE f [<!ENTITY x SYSTEM "file:///etc/passwd">]>\n<feed', 1
    )
    with pytest.raises(papers_client.PaperSearchError):
        asyncio.run(papers_client.search("tunnelling"))


def test_reviews_first_for_beginners_and_papers_without_abstract_skipped(
    bases: FakeBases,
) -> None:
    import asyncio

    bases.s2 = [s2_item(1, review=True), s2_item(2), s2_item(3, abstract="")]
    found = asyncio.run(papers_client.search("circuits", reviews=True))
    # Une seule synthèse : élargi à tous les papiers ; celui sans résumé est écarté.
    assert [p.external_id for p in found] == ["s2-1", "s2-2"]
    assert bases.requests[0].url.params["publicationTypes"] == "Review"
    assert found[0].url == "https://doi.org/10.1000/1" and found[0].is_review


def test_course_based_on_papers_cites_them_in_lessons(
    client: TestClient, fake_provider: FakeProvider, bases: FakeBases
) -> None:
    cited = {"blocks": [*LESSON["blocks"], {"type": "text", "markdown": "Voir [P2] et [P9]."}]}
    fake_provider.responses.extend(
        [QUERY, picks(3, 1, 3, 42), outline("avance"), LEVEL_PLAN, cited]
    )
    created = client.post(
        "/api/courses", json={"topic": "électricité", "level": "avance", "use_papers": True}
    ).json()
    course = client.get(f"/api/courses/{created['id']}").json()
    assert course["use_papers"] is True
    # Numéros hors liste ou en double ignorés : jamais de papier inventé.
    assert [p["title"] for p in course["papers"]] == ["Paper 3", "Paper 1"]
    assert "[P1] Paper 3" in fake_provider.prompts[2]  # le plan voit les papiers
    assert "publicationTypes" not in bases.requests[0].url.params  # avancé : pas que des synthèses

    lesson = client.post(f"/api/lessons/{_lesson_id(course)}/generate")
    lesson = client.get(f"/api/lessons/{_lesson_id(course)}").json()
    assert "[P2] Paper 1" in fake_provider.prompts[-1]
    # [P2] cité (Paper 1) ; [P9] n'existe pas.
    assert [(p["title"], p["cited"]) for p in lesson["papers"]] == [("Paper 1", True)]


def test_course_is_planned_without_papers_when_bases_are_down(
    client: TestClient, fake_provider: FakeProvider, bases: FakeBases
) -> None:
    bases.s2, bases.arxiv = 503, 503
    fake_provider.responses.extend([QUERY, *PLAN])
    created = client.post("/api/courses", json={"topic": "électricité", "use_papers": True})
    course = client.get(f"/api/courses/{created.json()['id']}").json()
    assert course["status"] == "ready" and course["papers"] == []


def test_further_reading_for_a_lesson(
    client: TestClient,
    fake_provider: FakeProvider,
    bases: FakeBases,
    new_client: Callable[[str], TestClient],
) -> None:
    fake_provider.responses.extend([*PLAN, LESSON])
    created = client.post("/api/courses", json={"topic": "électricité"})
    course = client.get(f"/api/courses/{created.json()['id']}").json()
    lesson_id = _lesson_id(course)
    assert client.post(f"/api/lessons/{lesson_id}/papers").status_code == 409  # pas écrite
    client.post(f"/api/lessons/{lesson_id}/generate")

    fake_provider.responses.extend([QUERY, picks(2, 5)])
    lesson = client.post(f"/api/lessons/{lesson_id}/papers").json()
    assert [(p["title"], p["reason"], p["cited"]) for p in lesson["papers"]] == [
        ("Paper 2", "Raison 2.", False),
        ("Paper 5", "Raison 5.", False),
    ]
    # Débutant : synthèses demandées d'abord.
    assert bases.requests[0].url.params["publicationTypes"] == "Review"

    # Nouvelle recherche : les anciennes suggestions sont remplacées, le papier est réutilisé.
    fake_provider.responses.extend([QUERY, picks(5)])
    lesson = client.post(f"/api/lessons/{lesson_id}/papers").json()
    assert [p["title"] for p in lesson["papers"]] == ["Paper 5"]

    # Un lecteur voit les lectures, sans pouvoir en chercher (IA de l'auteur).
    token = client.post(f"/api/courses/{course['id']}/sharing/link").json()["link_token"]
    other = new_client("ami@example.com")
    other.post(f"/api/shared/{token}")
    assert [p["title"] for p in other.get(f"/api/lessons/{lesson_id}").json()["papers"]] == [
        "Paper 5"
    ]
    assert other.post(f"/api/lessons/{lesson_id}/papers").status_code == 403

    bases.s2, bases.arxiv = 503, 503
    fake_provider.responses.append(QUERY)
    failed = client.post(f"/api/lessons/{lesson_id}/papers")
    assert failed.status_code == 503 and "ne répondent pas" in failed.json()["detail"]


def test_tutor_suggests_real_papers(
    client: TestClient, fake_provider: FakeProvider, bases: FakeBases
) -> None:
    fake_provider.responses.append(
        {"answer": "Voici des lectures.", "used_sources": [], "paper_query": "circuits"}
    )
    response = client.post(
        "/api/chat",
        json={"messages": [{"role": "user", "content": "Un papier sur les circuits ?"}]},
    ).json()
    assert response["answer"] == "Voici des lectures."
    assert [p["title"] for p in response["papers"]] == ["Paper 1", "Paper 2", "Paper 3"]

    fake_provider.responses.append({"answer": "Bonjour", "used_sources": []})
    calls = len(bases.requests)
    response = client.post(
        "/api/chat", json={"messages": [{"role": "user", "content": "Salut"}]}
    ).json()
    assert response["papers"] == [] and len(bases.requests) == calls


def test_reviews_kept_when_the_wider_search_hits_the_quota(bases: FakeBases) -> None:
    import asyncio

    bases.s2 = [s2_item(1, review=True), s2_item(2)]
    bases.s2_later = 429
    found = asyncio.run(papers_client.search("circuits", reviews=True))
    assert [p.external_id for p in found] == ["s2-1"]
    assert all(r.url.host == "api.semanticscholar.org" for r in bases.requests)  # pas d'arXiv


def test_course_is_planned_without_papers_when_the_ai_fails_on_them(
    client: TestClient, fake_provider: FakeProvider, bases: FakeBases
) -> None:
    # Choix des papiers invalide (numéro manquant) : l'étape est sautée, le plan se fait.
    bad = {"picks": [{"reason": "x"}]}
    fake_provider.responses.extend([QUERY, bad, bad, *PLAN])  # 2 essais ratés, puis le plan
    created = client.post("/api/courses", json={"topic": "électricité", "use_papers": True})
    course = client.get(f"/api/courses/{created.json()['id']}").json()
    assert course["status"] == "ready" and course["papers"] == []
