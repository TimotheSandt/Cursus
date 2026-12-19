"""Cours « classique » en chapitres (CRS-06) et idées de sujets de la page de création (CRS-07)."""

from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.courses.routes import ideas_provider
from app.main import app
from app.models import CourseReader
from tests.conftest import LESSON, LEVEL_PLAN, PLAN, FakeProvider


def _chapters(*titles: str) -> dict[str, Any]:
    return {
        "title": "Les couleurs",
        "description": "Un cours sur les couleurs.",
        "domain": "arts",
        "discipline": "Peinture",
        "chapters": [
            {"title": t, "description": "…", "notions": [f"{t} 1", f"{t} 2"]} for t in titles
        ],
    }


def _create_chapters(client: TestClient, fake: FakeProvider, *titles: str) -> dict[str, Any]:
    fake.responses.extend([_chapters(*titles), *([LEVEL_PLAN] * len(titles))])
    response = client.post(
        "/api/courses", json={"topic": "théorie des couleurs", "format": "cours", "level": "avance"}
    )
    assert response.status_code == 201, response.text
    course: dict[str, Any] = client.get(f"/api/courses/{response.json()['id']}").json()
    assert course["status"] == "ready", course
    return course


def test_chapter_course_is_split_in_chapters_at_one_level(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create_chapters(client, fake_provider, "Le cercle chromatique", "Les contrastes")

    assert course["format"] == "cours"
    assert (course["level"], course["level_end"]) == ("avance", "avance")
    assert [lv["title"] for lv in course["levels"]] == ["Le cercle chromatique", "Les contrastes"]
    assert {lv["level"] for lv in course["levels"]} == {"avance"}
    assert all(lv["status"] == "ready" for lv in course["levels"])
    exam = course["levels"][0]["modules"][-1]
    assert exam["title"] == "Examen du chapitre"
    assert "comme un vrai cours" in fake_provider.prompts[0]
    assert "pas de progression" in fake_provider.prompts[0]
    assert "Chapitre à planifier : 1 sur 2" in fake_provider.prompts[1]
    assert (course["domain"], course["discipline"]) == ("arts", "Peinture")


def test_chapter_notions_lose_their_source_markers(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    outline = _chapters("Un", "Deux")
    outline["chapters"][0]["notions"] = ["Vulkan [S1]", "Shaders [S2, S3]"]
    fake_provider.responses.extend([outline, LEVEL_PLAN, LEVEL_PLAN])
    created = client.post("/api/courses", json={"topic": "3D", "format": "cours"}).json()
    course = client.get(f"/api/courses/{created['id']}").json()
    assert course["levels"][0]["notions"] == ["Vulkan", "Shaders"]


def test_chapter_course_has_a_single_level(client: TestClient) -> None:
    response = client.post(
        "/api/courses",
        json={"topic": "couleurs", "format": "cours", "level": "debutant", "level_end": "expert"},
    )
    assert response.status_code == 422


def test_too_few_chapters_are_refused_then_retried(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend([_chapters("Seul"), _chapters("Un", "Deux"), *[LEVEL_PLAN] * 2])
    created = client.post("/api/courses", json={"topic": "couleurs", "format": "cours"}).json()
    course = client.get(f"/api/courses/{created['id']}").json()
    assert course["status"] == "ready" and len(course["levels"]) == 2
    assert "de 2 à 10 chapitres" in fake_provider.prompts[1]


def test_a_chapter_is_added_at_the_end(client: TestClient, fake_provider: FakeProvider) -> None:
    course = _create_chapters(client, fake_provider, "Le cercle chromatique", "Les contrastes")
    fake_provider.prompts.clear()
    new = {"title": "Les couleurs à l'écran", "description": "RVB.", "notions": ["RVB", "gamma"]}
    fake_provider.responses.extend([new, LEVEL_PLAN])

    response = client.post(
        f"/api/courses/{course['id']}/chapters", json={"subject": "les couleurs <b>sur écran</b>"}
    )

    assert response.status_code == 202, response.text
    course = client.get(f"/api/courses/{course['id']}").json()
    assert [lv["title"] for lv in course["levels"]][-1] == "Les couleurs à l'écran"
    last = course["levels"][-1]
    assert last["status"] == "ready" and last["level"] == "avance" and last["modules"]
    assert last["position"] > course["levels"][-2]["position"]
    prompt = fake_provider.prompts[0]
    assert "Le cercle chromatique" in prompt and "Les contrastes" in prompt
    assert "<souhait>\nles couleurs ‹b›sur écran‹/b›\n</souhait>" in prompt
    assert "Chapitre à planifier : 3 sur 3" in fake_provider.prompts[1]


def test_chapter_failure_is_shown_on_the_course(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create_chapters(client, fake_provider, "Un", "Deux")
    response = client.post(f"/api/courses/{course['id']}/chapters", json={"subject": "la suite"})
    assert response.status_code == 202
    course = client.get(f"/api/courses/{course['id']}").json()
    assert len(course["levels"]) == 2
    assert course["error"].startswith("Nouveau chapitre « la suite »")


def test_only_the_author_adds_chapters_to_a_chapter_course(
    client: TestClient,
    fake_provider: FakeProvider,
    new_client: Callable[[str], TestClient],
    session_factory: sessionmaker[Session],
) -> None:
    fake_provider.responses.extend(PLAN)
    parcours = client.post("/api/courses", json={"topic": "électricité"}).json()
    url = f"/api/courses/{parcours['id']}/chapters"
    assert client.post(url, json={"subject": "la suite"}).status_code == 409

    course = _create_chapters(client, fake_provider, "Un", "Deux")
    url = f"/api/courses/{course['id']}/chapters"
    other = new_client("autre@example.com")
    assert other.post(url, json={"subject": "la suite"}).status_code == 404
    other_id = other.get("/api/auth/me").json()["id"]
    with session_factory() as session:
        session.add(CourseReader(course_id=course["id"], user_id=other_id, via="link"))
        session.commit()
    assert other.post(url, json={"subject": "la suite"}).status_code == 403


def test_estimate_of_a_chapter_course_counts_several_chapters(client: TestClient) -> None:
    one = client.post("/api/usage/estimate", json={"level": "avance"}).json()
    chapters = client.post("/api/usage/estimate", json={"level": "avance", "format": "cours"})
    assert chapters.status_code == 200
    assert one["levels"] == 1 and chapters.json()["levels"] == 5


# --- Idées de sujets --------------------------------------------------------------------

IDEAS = {
    "ideas": [
        {"topic": "Les circuits RC", "kind": "proche", "reason": "La suite de l'électricité."},
        {"topic": "L'électromagnétisme", "kind": "proche", "reason": "Même domaine."},
        {"topic": "L'électronique avec Arduino", "kind": "a_cote", "reason": "Une application."},
        {"topic": "L'histoire de la photographie", "kind": "loin", "reason": "Pour changer."},
    ]
}


def _with_ideas_ai(fake: FakeProvider) -> None:
    app.dependency_overrides[ideas_provider] = lambda: fake


def test_ideas_without_courses_are_the_starting_list(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    _with_ideas_ai(fake_provider)
    out = client.get("/api/courses/ideas").json()
    assert out["personalized"] is False and out["error"] is None
    assert [i["topic"] for i in out["ideas"]][:2] == ["L'électricité", "La théorie des couleurs"]
    assert fake_provider.prompts == []


def test_ideas_follow_the_courses_and_are_kept_until_they_change(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend(PLAN)
    course = client.post("/api/courses", json={"topic": "électricité"}).json()
    _with_ideas_ai(fake_provider)
    fake_provider.prompts.clear()
    fake_provider.responses.append(IDEAS)

    out = client.get("/api/courses/ideas").json()

    assert out["personalized"] is True and out["by"] == "fake"
    assert [i["kind"] for i in out["ideas"]] == ["proche", "proche", "a_cote", "loin"]
    assert "Les circuits électriques" in fake_provider.prompts[0]
    assert "pas commencé" in fake_provider.prompts[0]
    # Rien n'a changé : pas de nouvel appel à l'IA.
    assert client.get("/api/courses/ideas").json() == out
    assert len(fake_provider.prompts) == 1

    # « D'autres idées » : l'IA est relancée sans reproposer les mêmes.
    fake_provider.responses.append(IDEAS)
    client.get("/api/courses/ideas?refresh=true")
    assert "Les circuits RC" in fake_provider.prompts[1]
    assert "déjà proposées" in fake_provider.prompts[1]

    # Échec d'un « D'autres idées » : les idées restent, avec le message.
    failed = client.get("/api/courses/ideas?refresh=true").json()
    assert failed["personalized"] is True and failed["ideas"] == out["ideas"]
    assert failed["error"].startswith("Idées adaptées indisponibles")
    assert client.get("/api/courses/ideas").json()["error"] is None

    # Les cours changent : les idées aussi.
    client.delete(f"/api/courses/{course['id']}")
    assert client.get("/api/courses/ideas").json()["personalized"] is False


def test_ideas_drop_a_topic_already_followed_and_check_the_mix(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend(PLAN)
    client.post("/api/courses", json={"topic": "électricité"})
    _with_ideas_ai(fake_provider)
    wrong = {"ideas": IDEAS["ideas"][:3]}  # pas d'idée « loin »
    same = {"ideas": [{**IDEAS["ideas"][0], "topic": "électricité"}, *IDEAS["ideas"][1:]]}
    fake_provider.responses.extend([wrong, same])

    out = client.get("/api/courses/ideas").json()

    assert "exactement 2 idées" in fake_provider.prompts[-1]
    assert [i["topic"] for i in out["ideas"]] == [
        "L'électromagnétisme", "L'électronique avec Arduino", "L'histoire de la photographie",
    ]  # fmt: skip


def test_ideas_that_are_all_followed_already_are_not_kept(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    for topic in ("électricité", "magnétisme", "optique"):
        fake_provider.responses.extend(PLAN)
        client.post("/api/courses", json={"topic": topic})
    _with_ideas_ai(fake_provider)
    known = ["Électricité", "magnétisme ", "optique", "Les circuits électriques"]
    same = {"ideas": [{**idea, "topic": t} for idea, t in zip(IDEAS["ideas"], known, strict=True)]}
    fake_provider.responses.append(same)

    out = client.get("/api/courses/ideas").json()

    assert out["personalized"] is False and "déjà" in out["error"]
    fake_provider.responses.append(IDEAS)
    assert client.get("/api/courses/ideas").json()["personalized"] is True


def test_ideas_fall_back_to_the_starting_list_when_the_ai_fails(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend(PLAN)
    client.post("/api/courses", json={"topic": "électricité"})
    _with_ideas_ai(fake_provider)

    out = client.get("/api/courses/ideas").json()

    assert out["personalized"] is False
    assert out["error"].startswith("Idées adaptées indisponibles")


def test_ideas_without_ai_say_how_to_get_them(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend(PLAN)
    client.post("/api/courses", json={"topic": "électricité"})
    app.dependency_overrides[ideas_provider] = lambda: None
    out = client.get("/api/courses/ideas").json()
    assert out["personalized"] is False and "Réglages" in out["error"]


def test_ideas_only_use_the_account_s_own_courses(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    fake_provider.responses.extend(PLAN)
    client.post("/api/courses", json={"topic": "électricité"})
    _with_ideas_ai(fake_provider)
    other = new_client("autre@example.com")
    out = other.get("/api/courses/ideas").json()
    assert out["personalized"] is False
    assert len(fake_provider.prompts) == 2  # seulement le plan du cours de l'autre compte


def test_ideas_need_an_account(anonymous_client: TestClient) -> None:
    assert anonymous_client.get("/api/courses/ideas").status_code == 401


def test_chapter_course_can_be_reoriented_at_one_level(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create_chapters(client, fake_provider, "Le cercle chromatique", "Les contrastes")
    fake_provider.responses.extend(
        [_chapters("Peindre", "Mélanger", "Éclairer"), *[LEVEL_PLAN] * 3]
    )
    body = {"brief": "- Plus de pratique", "level": "debutant", "level_end": "expert"}
    started = client.post(f"/api/courses/{course['id']}/reorient", json=body)
    assert started.status_code == 202, started.text
    after = client.get(f"/api/courses/{course['id']}").json()
    # Toujours un cours en chapitres, à un seul niveau (celui choisi).
    assert after["format"] == "cours" and (after["level"], after["level_end"]) == (
        "debutant",
        "debutant",
    )
    assert [lv["title"] for lv in after["levels"]] == ["Peindre", "Mélanger", "Éclairer"]
    assert {lv["level"] for lv in after["levels"]} == {"debutant"}


def test_chapter_course_reorientation_keeps_a_chapter_part(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create_chapters(client, fake_provider, "Le cercle chromatique", "Les contrastes")
    kept = next(m for m in course["levels"][1]["modules"] if m["kind"] == "module")
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{kept['lessons'][0]['id']}/generate")
    fake_provider.responses.extend(
        [{"keep": [1]}, _chapters("Peindre", "Mélanger", "Éclairer"), *[LEVEL_PLAN] * 3]
    )
    body = {"brief": "- Plus de pratique", "level": "avance"}
    assert client.post(f"/api/courses/{course['id']}/reorient", json=body).status_code == 202
    after = client.get(f"/api/courses/{course['id']}").json()
    # Gardé dans le chapitre de même rang (le 2e), juste après le résumé express.
    assert after["levels"][1]["modules"][1]["id"] == kept["id"]
    assert all(kept["id"] not in [m["id"] for m in lv["modules"]] for lv in after["levels"][::2])
