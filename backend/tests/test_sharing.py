"""Partage par lien et par compte, progression par lecteur, publication, catalogue."""

from collections.abc import Callable

from fastapi.testclient import TestClient

from tests.conftest import EXAM, LESSON, PLAN, TEST, FakeProvider

FULL = [PLAN, LESSON, LESSON, TEST, LESSON, TEST, EXAM]


def _course(
    client: TestClient, fake: FakeProvider, full: bool = False, topic: str = "électricité"
) -> dict:  # type: ignore[type-arg]
    fake.responses.extend(FULL if full else [PLAN])
    created = client.post("/api/courses", json={"topic": topic, "generate_all": full}).json()
    return client.get(f"/api/courses/{created['id']}").json()  # type: ignore[no-any-return]


def _first_lesson(course: dict) -> int:  # type: ignore[type-arg]
    return course["modules"][0]["lessons"][0]["id"]  # type: ignore[no-any-return]


def test_link_share_gives_read_access_and_own_progress(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _course(client, fake_provider, full=True)
    lesson_id = _first_lesson(course)
    other = new_client("ami@example.com")
    assert other.get(f"/api/courses/{course['id']}").status_code == 404

    token = client.post(f"/api/courses/{course['id']}/sharing/link").json()["link_token"]
    opened = other.get(f"/api/shared/{token}")
    assert opened.status_code == 200 and opened.json()["role"] == "reader"
    assert [c["id"] for c in other.get("/api/courses").json()] == [course["id"]]

    # Chacun sa progression.
    other.post(f"/api/lessons/{lesson_id}/progress", json={"correct": 1, "total": 1})
    assert other.get(f"/api/lessons/{lesson_id}").json()["completed"] is True
    assert client.get(f"/api/lessons/{lesson_id}").json()["completed"] is False

    # Un lecteur ne modifie rien.
    assert other.post(f"/api/lessons/{lesson_id}/generate?force=true").status_code == 403
    assert other.delete(f"/api/courses/{course['id']}").status_code == 403
    assert other.get(f"/api/courses/{course['id']}/sharing").status_code == 403
    assert other.post(f"/api/courses/{course['id']}/generate").status_code == 403

    sharing = client.get(f"/api/courses/{course['id']}/sharing").json()
    assert sharing["readers"] == [{"id": 2, "email": None, "via": "link"}]  # e-mail non révélé

    # Nouveau lien : l'ancien ne marche plus ; lien coupé : accès retiré.
    new_token = client.post(f"/api/courses/{course['id']}/sharing/link").json()["link_token"]
    assert new_token != token
    assert new_client("autre@example.com").get(f"/api/shared/{token}").status_code == 404
    client.delete(f"/api/courses/{course['id']}/sharing/link")
    assert other.get(f"/api/courses/{course['id']}").status_code == 404


def test_share_with_accounts(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _course(client, fake_provider)
    url = f"/api/courses/{course['id']}/sharing/accounts"
    other = new_client("ami@example.com")

    assert client.post(url, json={"email": "inconnu@example.com"}).status_code == 404
    assert client.post(url, json={"email": "eleve@example.com"}).status_code == 422
    shared = client.post(url, json={"email": " Ami@Example.com "}).json()
    assert shared["readers"] == [{"id": 2, "email": "ami@example.com", "via": "account"}]
    assert other.get(f"/api/courses/{course['id']}").json()["role"] == "reader"

    # Une leçon pas encore écrite : seul l'auteur peut la faire écrire (ses clés d'IA).
    assert other.post(f"/api/lessons/{_first_lesson(course)}/generate").status_code == 403

    client.delete(f"/api/courses/{course['id']}/sharing/readers/2")
    assert other.get(f"/api/courses/{course['id']}").status_code == 404


def test_reader_can_leave_a_course(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _course(client, fake_provider)
    token = client.post(f"/api/courses/{course['id']}/sharing/link").json()["link_token"]
    other = new_client("ami@example.com")
    other.get(f"/api/shared/{token}")
    assert other.delete(f"/api/courses/{course['id']}/follow").status_code == 204
    assert other.get("/api/courses").json() == []


def test_regenerating_a_lesson_resets_every_readers_score(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _course(client, fake_provider, full=True)
    lesson_id = _first_lesson(course)
    token = client.post(f"/api/courses/{course['id']}/sharing/link").json()["link_token"]
    other = new_client("ami@example.com")
    other.get(f"/api/shared/{token}")
    other.post(f"/api/lessons/{lesson_id}/progress", json={"correct": 1, "total": 1})

    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{lesson_id}/generate?force=true")
    assert other.get(f"/api/lessons/{lesson_id}").json()["completed"] is False


def test_publication_requires_a_complete_general_course(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    partial = _course(client, fake_provider)
    refused = client.post(f"/api/courses/{partial['id']}/publish")
    assert refused.status_code == 422 and "généré en entier" in refused.json()["detail"]

    personal = _course(client, fake_provider, full=True, topic="Ma tante Josiane")
    fake_provider.responses.append(
        {"allowed": False, "reason": "Ce cours porte sur une personne privée."}
    )
    refused = client.post(f"/api/courses/{personal['id']}/publish")
    assert refused.status_code == 422 and "personne privée" in refused.json()["detail"]
    assert "Ma tante Josiane" in fake_provider.prompts[-1]  # le plan est soumis à l'IA

    # Coordonnées : refus sans même interroger l'IA.
    contact = _course(client, fake_provider, full=True, topic="Contact : jean@exemple.fr")
    calls = len(fake_provider.prompts)
    refused = client.post(f"/api/courses/{contact['id']}/publish")
    assert refused.status_code == 422 and "e-mail" in refused.json()["detail"]
    assert len(fake_provider.prompts) == calls


def test_course_from_documents_cannot_be_public(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    doc = client.post("/api/documents", files={"file": ("a.txt", b"Cours de M. Dupont.")})
    fake_provider.responses.extend(FULL)
    created = client.post(
        "/api/courses",
        json={"topic": "x y", "generate_all": True, "document_ids": [doc.json()["id"]]},
    ).json()
    refused = client.post(f"/api/courses/{created['id']}/publish")
    assert refused.status_code == 422 and "documents" in refused.json()["detail"]
    # Le partage par lien reste possible.
    assert client.post(f"/api/courses/{created['id']}/sharing/link").status_code == 200


def test_public_catalog_similar_topics_and_unpublish(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _course(client, fake_provider, full=True, topic="L'électricité")
    fake_provider.responses.append({"allowed": True, "reason": "Sujet général."})
    published = client.post(f"/api/courses/{course['id']}/publish").json()
    assert published["visibility"] == "public"

    other = new_client("curieux@example.com")
    found = other.get("/api/catalog/similar", params={"topic": "electricite"}).json()
    assert [s["course"]["id"] for s in found] == [course["id"]]
    assert other.get("/api/catalog/similar", params={"topic": "la cuisine"}).json() == []
    assert [c["id"] for c in other.get("/api/catalog", params={"q": "circuits"}).json()] == [
        course["id"]
    ]
    assert other.get("/api/catalog", params={"q": "cuisine"}).json() == []

    # Ouvert sans le suivre : visiteur ; une leçon faite l'ajoute à « Mes cours ».
    assert other.get(f"/api/courses/{course['id']}").json()["role"] == "visitor"
    assert other.get("/api/courses").json() == []
    lesson_id = _first_lesson(course)
    other.post(f"/api/lessons/{lesson_id}/progress", json={"correct": 1, "total": 1})
    assert [c["role"] for c in other.get("/api/courses").json()] == ["reader"]

    client.delete(f"/api/courses/{course['id']}/publish")
    assert other.get(f"/api/courses/{course['id']}").status_code == 404
    assert other.get("/api/catalog").json() == []
