"""Partage par lien et par compte, progression par lecteur, publication, catalogue."""

import copy
from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from tests.conftest import (
    EXAM,
    LESSON,
    LEVEL_CONTENT,
    LEVEL_PLAN,
    PLAN,
    RECAP,
    TEST,
    FakeProvider,
    finish_course,
    outline,
)

FULL = [*PLAN, *LEVEL_CONTENT]


def _course(
    client: TestClient, fake: FakeProvider, full: bool = False, topic: str = "électricité"
) -> dict:  # type: ignore[type-arg]
    fake.responses.extend(FULL if full else PLAN)
    created = client.post("/api/courses", json={"topic": topic, "generate_all": full}).json()
    return client.get(f"/api/courses/{created['id']}").json()  # type: ignore[no-any-return]


def _first_lesson(course: dict) -> int:  # type: ignore[type-arg]
    return course["levels"][0]["modules"][1]["lessons"][0]["id"]  # type: ignore[no-any-return]


def test_link_share_gives_read_access_and_own_progress(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _course(client, fake_provider, full=True)
    lesson_id = _first_lesson(course)
    other = new_client("ami@example.com")
    assert other.get(f"/api/courses/{course['id']}").status_code == 404

    token = client.post(f"/api/courses/{course['id']}/sharing/link").json()["link_token"]
    opened = other.post(f"/api/shared/{token}")
    assert opened.status_code == 200 and opened.json()["course"]["role"] == "reader"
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
    assert sharing["readers"] == [
        {"id": 2, "email": None, "via": "link", "state": None}
    ]  # e-mail non révélé

    # Nouveau lien : l'ancien ne marche plus ; lien coupé : accès retiré.
    new_token = client.post(f"/api/courses/{course['id']}/sharing/link").json()["link_token"]
    assert new_token != token
    assert new_client("autre@example.com").post(f"/api/shared/{token}").status_code == 404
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
    reader = {"id": 2, "email": "ami@example.com", "via": "account", "state": None}
    assert shared["readers"] == [reader]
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
    other.post(f"/api/shared/{token}")
    assert other.delete(f"/api/courses/{course['id']}/follow").status_code == 204
    assert other.get("/api/courses").json() == []


def test_regenerating_a_lesson_keeps_readers_scores_and_marks_it_updated(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _course(client, fake_provider, full=True)
    lesson_id = _first_lesson(course)
    token = client.post(f"/api/courses/{course['id']}/sharing/link").json()["link_token"]
    other = new_client("ami@example.com")
    other.post(f"/api/shared/{token}")
    other.post(f"/api/lessons/{lesson_id}/progress", json={"correct": 1, "total": 1})

    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{lesson_id}/generate?force=true")
    got = other.get(f"/api/lessons/{lesson_id}").json()
    # Score gardé ; leçon réécrite de zéro : signalée au lecteur, qui peut la refaire.
    assert got["completed"] is True and got["score_correct"] == 1 and got["updated"] is True
    course_view = other.get(f"/api/courses/{course['id']}").json()
    summaries = [le for lv in course_view["levels"] for m in lv["modules"] for le in m["lessons"]]
    assert next(le for le in summaries if le["id"] == lesson_id)["updated"] is True
    # Pas pour l'auteur, qui ne l'avait pas faite.
    assert client.get(f"/api/lessons/{lesson_id}").json()["updated"] is False
    other.post(f"/api/lessons/{lesson_id}/progress", json={"correct": 1, "total": 1})
    assert other.get(f"/api/lessons/{lesson_id}").json()["updated"] is False


def test_publication_requires_a_complete_general_course(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    partial = _course(client, fake_provider)
    refused = client.post(f"/api/courses/{partial['id']}/publish")
    assert refused.status_code == 422 and "généré en entier" in refused.json()["detail"]

    personal = _course(client, fake_provider, full=True, topic="Ma tante Josiane")
    finish_course(client, personal["id"])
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
    finish_course(client, course["id"])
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


def _publish(client: TestClient, fake: FakeProvider, course_id: int) -> None:
    finish_course(client, course_id)
    fake.responses.append({"allowed": True, "reason": "Sujet général."})
    assert client.post(f"/api/courses/{course_id}/publish").status_code == 200


def test_reader_without_ai_gets_403_not_503(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    from fastapi import HTTPException

    from app.ai.routes import get_provider
    from app.main import app

    course = _course(client, fake_provider)
    token = client.post(f"/api/courses/{course['id']}/sharing/link").json()["link_token"]
    other = new_client("ami@example.com")
    other.post(f"/api/shared/{token}")

    def no_ai() -> None:
        raise HTTPException(status_code=503, detail="Aucun fournisseur d'IA configuré")

    app.dependency_overrides[get_provider] = no_ai
    lesson = _first_lesson(course)
    assert other.post(f"/api/lessons/{lesson}/generate").status_code == 403
    assert other.post(f"/api/courses/{course['id']}/generate").status_code == 403
    assert other.post(f"/api/courses/{course['id']}/publish").status_code == 403


def test_public_course_lessons_cannot_be_rewritten(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course(client, fake_provider, full=True)
    _publish(client, fake_provider, course["id"])
    calls = len(fake_provider.prompts)
    refused = client.post(f"/api/lessons/{_first_lesson(course)}/generate?force=true")
    assert refused.status_code == 409 and "catalogue" in refused.json()["detail"]
    assert len(fake_provider.prompts) == calls


def test_publication_checks_lesson_content_for_contact_details(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    leaky = copy.deepcopy(LESSON)
    leaky["blocks"].append({"type": "text", "markdown": "Écris-moi : prof@exemple.fr"})
    fake_provider.responses.extend([*PLAN, RECAP, leaky, LESSON, TEST, LESSON, TEST, EXAM])
    created = client.post("/api/courses", json={"topic": "électricité", "generate_all": True})
    refused = client.post(f"/api/courses/{created.json()['id']}/publish")
    assert refused.status_code == 422 and "e-mail" in refused.json()["detail"]


def test_catalog_level_filter_uses_the_course_range(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    three = [outline("debutant", "intermediaire", "avance")]
    for _ in range(3):
        three += [LEVEL_PLAN, *LEVEL_CONTENT]
    fake_provider.responses.extend(three)
    created = client.post(
        "/api/courses",
        json={
            "topic": "électricité",
            "level": "debutant",
            "level_end": "avance",
            "generate_all": True,
        },
    ).json()
    _publish(client, fake_provider, created["id"])

    def ids(level: str) -> list[int]:
        return [c["id"] for c in client.get("/api/catalog", params={"level": level}).json()]

    assert ids("intermediaire") == [created["id"]]
    assert ids("avance") == [created["id"]]
    assert ids("expert") == []


def test_opening_a_link_is_a_post_and_is_idempotent(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _course(client, fake_provider)
    token = client.post(f"/api/courses/{course['id']}/sharing/link").json()["link_token"]
    other = new_client("ami@example.com")
    assert other.get(f"/api/shared/{token}").status_code == 405  # pas d'effet de bord en GET
    assert other.post(f"/api/shared/{token}").status_code == 200
    assert other.post(f"/api/shared/{token}").status_code == 200
    assert len(client.get(f"/api/courses/{course['id']}/sharing").json()["readers"]) == 1


def test_link_access_survives_unpublishing(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    """Un lecteur venu du catalogue qui reçoit ensuite le lien garde l'accès par le lien."""
    course = _course(client, fake_provider, full=True)
    _publish(client, fake_provider, course["id"])
    other = new_client("ami@example.com")
    other.post(f"/api/courses/{course['id']}/follow")
    token = client.post(f"/api/courses/{course['id']}/sharing/link").json()["link_token"]
    other.post(f"/api/shared/{token}")
    client.delete(f"/api/courses/{course['id']}/publish")
    assert other.get(f"/api/courses/{course['id']}").status_code == 200


def test_adding_a_reader_twice_from_two_sessions_does_not_fail(
    client: TestClient,
    fake_provider: FakeProvider,
    new_client: Callable[[str], TestClient],
    session_factory: "sessionmaker[Session]",
) -> None:
    """Deux requêtes simultanées (double clic, deux onglets) : pas d'erreur 500."""
    from app.courses import service
    from app.models import Course, CourseReader

    course = _course(client, fake_provider)
    new_client("ami@example.com")
    with session_factory() as first, session_factory() as second:
        c1 = first.get(Course, course["id"])
        c2 = second.get(Course, course["id"])
        assert c1 is not None and c2 is not None
        assert first.get(CourseReader, (c1.id, 2)) is None  # chacune croit qu'il manque
        assert second.get(CourseReader, (c2.id, 2)) is None
        service.add_reader(first, c1, 2, "link")
        service.add_reader(second, c2, 2, "link")
    assert client.get(f"/api/courses/{course['id']}/sharing").json()["readers"][0]["via"] == "link"
