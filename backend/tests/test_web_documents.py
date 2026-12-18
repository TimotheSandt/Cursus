"""Documents créés depuis une page web (DOC-07)."""

from collections.abc import Callable, Iterator

import httpx2
import pytest
from fastapi.testclient import TestClient

from app.documents import web
from app.documents.web import WebError, check_page_url, html_to_text
from tests.conftest import LESSON, PLAN, FakeProvider
from tests.test_documents import make_pdf

ARTICLE = "La photosynthèse transforme la lumière en énergie chimique. " * 12
PAGE = f"""<!doctype html><html><head><title>Photosynthèse — Wiki</title>
<style>body {{ color: red }}</style><script>alert('menu')</script></head>
<body><header>Menu du site</header><nav><a href="/">Accueil</a></nav>
<main><h1>La photosynthèse</h1><p>{ARTICLE}</p>
<ul><li>Chlorophylle</li><li>Lumière</li></ul></main>
<footer>Mentions légales</footer></body></html>"""

Handler = Callable[[httpx2.Request], httpx2.Response]


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Handler]]:
    """Faux Internet : nom → réponse ; « interne.local » résout vers une IP privée."""
    routes: dict[str, Handler] = {}
    seen: list[httpx2.Request] = []

    async def resolve(url: str) -> str:
        host = httpx2.URL(url).host
        if host == "interne.local":
            from app.ai.base import AIError

            raise AIError(f"Adresse refusée : {host} pointe vers un réseau privé ou local.")
        return "93.184.216.34"

    def handle(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        assert request.url.host == "93.184.216.34"  # connexion à l'IP vérifiée
        host = request.headers["host"]
        return routes[host + request.url.path](request)

    monkeypatch.setattr(web, "resolve_public", resolve)
    monkeypatch.setattr(web.Fetcher, "transport", httpx2.MockTransport(handle))
    yield routes


def _html(body: str, status: int = 200) -> Handler:
    return lambda _: httpx2.Response(
        status, content=body.encode(), headers={"content-type": "text/html; charset=utf-8"}
    )


def test_html_to_text_keeps_main_content_only() -> None:
    title, text = html_to_text(PAGE)
    assert title == "Photosynthèse — Wiki"
    assert "# La photosynthèse" in text
    assert "- Chlorophylle" in text
    for noise in ("Menu du site", "Accueil", "Mentions légales", "alert", "color"):
        assert noise not in text


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("fr.wikipedia.org/wiki/Ohm", "https://fr.wikipedia.org/wiki/Ohm"),
        ("https://exemple.fr/a?b=1#partie", "https://exemple.fr/a?b=1"),
        ("https://exemple.fr", "https://exemple.fr/"),
    ],
)
def test_check_page_url(url: str, expected: str) -> None:
    assert check_page_url(url) == expected


@pytest.mark.parametrize("url", ["http://exemple.fr", "ftp://exemple.fr/x", "https://a:b@x.fr"])
def test_check_page_url_rejects(url: str) -> None:
    with pytest.raises(WebError):
        check_page_url(url)


def test_import_url_creates_a_document(client: TestClient, site: dict[str, Handler]) -> None:
    site["exemple.fr/photo"] = _html(PAGE)
    response = client.post("/api/documents/url", json={"url": "https://exemple.fr/photo"})
    assert response.status_code == 201, response.text
    doc = response.json()
    assert doc["filename"] == "Photosynthèse — Wiki"
    assert doc["kind"] == "web"
    assert doc["source_url"] == "https://exemple.fr/photo"
    assert doc["chunk_count"] >= 1
    assert client.get("/api/documents").json()[0]["source_url"] == "https://exemple.fr/photo"


def test_import_url_follows_redirects_and_checks_each_one(
    client: TestClient, site: dict[str, Handler]
) -> None:
    site["exemple.fr/court"] = lambda _: httpx2.Response(
        301, headers={"location": "https://www.exemple.fr/long"}
    )
    site["www.exemple.fr/long"] = _html(PAGE)
    doc = client.post("/api/documents/url", json={"url": "https://exemple.fr/court"}).json()
    assert doc["source_url"] == "https://www.exemple.fr/long"

    # Une redirection vers le réseau interne est refusée.
    site["exemple.fr/piege"] = lambda _: httpx2.Response(
        302, headers={"location": "https://interne.local/admin"}
    )
    response = client.post("/api/documents/url", json={"url": "https://exemple.fr/piege"})
    assert response.status_code == 422
    assert "réseau privé" in response.json()["detail"]


def test_import_url_rejects_private_http_and_errors(
    client: TestClient, site: dict[str, Handler]
) -> None:
    site["exemple.fr/absent"] = _html("introuvable", status=404)
    site["exemple.fr/vide"] = _html("<html><body><div id=app></div><script>x</script></body>")
    site["exemple.fr/image"] = lambda _: httpx2.Response(
        200, content=b"\x89PNG", headers={"content-type": "image/png"}
    )
    cases = {
        "https://interne.local/": "réseau privé",
        "http://exemple.fr/": "https://",
        "https://exemple.fr/absent": "erreur 404",
        "https://exemple.fr/vide": "JavaScript",
        "https://exemple.fr/image": "image/png",
    }
    for url, message in cases.items():
        response = client.post("/api/documents/url", json={"url": url})
        assert response.status_code == 422, url
        assert message in response.json()["detail"], url
    assert client.get("/api/documents").json() == []


def test_import_url_caps_the_size(
    client: TestClient, site: dict[str, Handler], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(web, "MAX_BYTES", 1000)
    site["exemple.fr/gros"] = _html(PAGE)
    response = client.post("/api/documents/url", json={"url": "https://exemple.fr/gros"})
    assert response.status_code == 422
    assert "volumineuse" in response.json()["detail"]


def test_import_url_reads_an_online_pdf(client: TestClient, site: dict[str, Handler]) -> None:
    site["exemple.fr/cours.pdf"] = lambda _: httpx2.Response(
        200, content=make_pdf(["Ohm", "Kirchhoff"]), headers={"content-type": "application/pdf"}
    )
    doc = client.post("/api/documents/url", json={"url": "https://exemple.fr/cours.pdf"}).json()
    assert (doc["kind"], doc["filename"], doc["page_count"]) == ("pdf", "cours.pdf", 2)


def test_course_from_a_web_page_cites_its_url(
    client: TestClient, fake_provider: FakeProvider, site: dict[str, Handler]
) -> None:
    site["exemple.fr/ohm"] = _html(
        "<title>Loi d'Ohm</title><article>"
        + "<p>La tension et le courant sont reliés par la loi d'Ohm : U = RI.</p>" * 8
        + "</article>"
    )
    doc = client.post("/api/documents/url", json={"url": "https://exemple.fr/ohm"}).json()
    fake_provider.responses.extend([*PLAN, LESSON])
    created = client.post(
        "/api/courses", json={"topic": "La photosynthèse", "document_ids": [doc["id"]]}
    ).json()
    assert "[S1] Loi d'Ohm (https://exemple.fr/ohm)" in fake_provider.prompts[0]
    course = client.get(f"/api/courses/{created['id']}").json()
    lesson_id = course["levels"][0]["modules"][2]["lessons"][0]["id"]
    client.post(f"/api/lessons/{lesson_id}/generate")
    lesson = client.get(f"/api/lessons/{lesson_id}").json()
    assert lesson["sources"][0]["url"] == "https://exemple.fr/ohm"


def test_web_documents_are_private(
    client: TestClient, new_client: Callable[[str], TestClient], site: dict[str, Handler]
) -> None:
    site["exemple.fr/photo"] = _html(PAGE)
    doc = client.post("/api/documents/url", json={"url": "https://exemple.fr/photo"}).json()
    other = new_client("autre@example.com")
    assert other.get("/api/documents").json() == []
    assert other.delete(f"/api/documents/{doc['id']}").status_code == 404
