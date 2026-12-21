"""Cours « classique » en chapitres (CRS-06) et idées de sujets de la page de création (CRS-07)."""

from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.courses.plan import ChaptersOutline
from app.courses.prompts import chapters_outline_prompt
from app.courses.routes import ideas_provider
from app.main import app
from app.models import CourseReader
from tests.conftest import (
    CHAPTER_PLAN,
    LESSON,
    PLAN,
    FakeProvider,
)


def _chapter(title: str, part: str = "coeur", document: str = "") -> dict[str, Any]:
    return {
        "title": title,
        "description": "…",
        "notions": [f"{title} 1", f"{title} 2"],
        "part": part,
        "document": document,
    }


def _chapters(*titles: str, further: list[str] | None = None) -> dict[str, Any]:
    return {
        "title": "Les couleurs",
        "description": "Un cours sur les couleurs.",
        "level": "avance",
        "domain": "arts",
        "discipline": "Peinture",
        "chapters": [_chapter(t) for t in titles],
        "further": [
            {"title": t, "description": "…", "notions": [f"{t} 1", f"{t} 2"]} for t in further or []
        ],
    }


def _create_chapters(client: TestClient, fake: FakeProvider, *titles: str) -> dict[str, Any]:
    fake.responses.extend([_chapters(*titles), *([CHAPTER_PLAN] * len(titles))])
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
    # Ni test ni examen : des petits chapitres de points à réviser avec l'assistant.
    modules = course["levels"][0]["modules"]
    assert {m["kind"] for m in modules} == {"module"}
    assert all(le["kind"] == "lesson" for m in modules for le in m["lessons"])
    assert "comme un vrai cours" in fake_provider.prompts[0]
    assert "pas de progression" in fake_provider.prompts[0]
    assert "Chapitre à planifier : 1 sur 2" in fake_provider.prompts[1]
    assert (course["domain"], course["discipline"]) == ("arts", "Peinture")


def test_chapter_notions_lose_their_source_markers(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    outline = _chapters("Un", "Deux")
    outline["chapters"][0]["notions"] = ["Vulkan [S1]", "Shaders [S2, S3]"]
    fake_provider.responses.extend([outline, CHAPTER_PLAN, CHAPTER_PLAN])
    created = client.post("/api/courses", json={"topic": "3D", "format": "cours"}).json()
    course = client.get(f"/api/courses/{created['id']}").json()
    assert course["levels"][0]["notions"] == ["Vulkan", "Shaders"]


def test_a_course_has_no_level_to_choose(client: TestClient, fake_provider: FakeProvider) -> None:
    # Pas de système de niveau pour un cours : une plage envoyée est ignorée, l'IA choisit.
    fake_provider.responses.extend([_chapters("Un", "Deux"), CHAPTER_PLAN, CHAPTER_PLAN])
    response = client.post(
        "/api/courses",
        json={"topic": "couleurs", "format": "cours", "level": "debutant", "level_end": "expert"},
    )
    assert response.status_code == 201, response.text
    course = client.get(f"/api/courses/{response.json()['id']}").json()
    assert course["level_auto"] is True
    assert (course["level"], course["level_end"]) == ("avance", "avance")


def test_too_few_chapters_are_refused_then_retried(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend(
        [_chapters("Seul"), _chapters("Un", "Deux"), *[CHAPTER_PLAN] * 2]
    )
    created = client.post("/api/courses", json={"topic": "couleurs", "format": "cours"}).json()
    course = client.get(f"/api/courses/{created['id']}").json()
    assert course["status"] == "ready" and len(course["levels"]) == 2
    assert "de 2 à 12 chapitres" in fake_provider.prompts[1]


def test_a_chapter_is_added_at_the_end(client: TestClient, fake_provider: FakeProvider) -> None:
    course = _create_chapters(client, fake_provider, "Le cercle chromatique", "Les contrastes")
    fake_provider.prompts.clear()
    new = {
        "title": "Les couleurs à l'écran",
        "description": "RVB.",
        "notions": ["RVB", "gamma"],
        "part": "approfondi",
    }
    fake_provider.responses.extend([new, CHAPTER_PLAN])

    response = client.post(
        f"/api/courses/{course['id']}/chapters", json={"subject": "les couleurs <b>sur écran</b>"}
    )

    assert response.status_code == 202, response.text
    course = client.get(f"/api/courses/{course['id']}").json()
    assert [lv["title"] for lv in course["levels"]][-1] == "Les couleurs à l'écran"
    last = course["levels"][-1]
    assert last["status"] == "ready" and last["level"] == "avance" and last["modules"]
    assert last["part"] == "approfondi"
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


def test_chapters_have_mini_levels_in_order(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    wrong = _chapters("Un", "Deux")
    wrong["chapters"] = [_chapter("Un", "approfondi"), _chapter("Deux", "bases")]
    right = _chapters("Un", "Deux")
    right["chapters"] = [_chapter("Un", "bases"), _chapter("Deux", "approfondi")]
    fake_provider.responses.extend([wrong, right, CHAPTER_PLAN, CHAPTER_PLAN])

    created = client.post("/api/courses", json={"topic": "couleurs", "format": "cours"}).json()

    course = client.get(f"/api/courses/{created['id']}").json()
    assert [lv["part"] for lv in course["levels"]] == ["bases", "approfondi"]
    assert "des bases à l'approfondissement" in fake_provider.prompts[1]
    assert "mini-niveau" in fake_provider.prompts[0]


def test_further_chapters_wait_and_do_not_count(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend(
        [
            _chapters("Un", "Deux", further=["La lumière", "Les pigments"]),
            CHAPTER_PLAN,
            CHAPTER_PLAN,
        ]
    )
    created = client.post("/api/courses", json={"topic": "couleurs", "format": "cours"}).json()
    course = client.get(f"/api/courses/{created['id']}").json()

    assert [(lv["title"], lv["part"], lv["status"]) for lv in course["levels"]] == [
        ("Un", "coeur", "ready"),
        ("Deux", "coeur", "ready"),
        ("La lumière", "plus_loin", "todo"),
        ("Les pigments", "plus_loin", "todo"),
    ]
    assert len(fake_provider.prompts) == 3  # pas de plan pour « aller plus loin »
    assert course["levels_total"] == 2
    assert "pour aller plus loin" in fake_provider.prompts[0]

    # Rien ne s'écrit à l'avance : les points se révisent avec l'assistant.
    assert course["lessons_generated"] == 0 and course["lessons_total"] == 6
    assert course["levels"][2]["status"] == "todo"
    steps = course["author_steps_left"]

    # Ouvert par l'élève : préparé à la demande (plan seulement).
    further = course["levels"][2]
    fake_provider.responses.append(CHAPTER_PLAN)
    url = f"/api/courses/{course['id']}/levels/{further['id']}/generate"
    assert client.post(url).status_code == 202
    course = client.get(f"/api/courses/{course['id']}").json()
    assert course["levels"][2]["status"] == "ready"
    assert course["levels"][3]["status"] == "todo"
    assert course["lessons_total"] == 6  # toujours le cours seul
    assert course["author_steps_left"] == steps  # pas exigé avant de publier


def test_an_unfinished_further_chapter_is_named_when_publishing(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend(
        [
            _chapters("Un", "Deux", further=["La lumière", "Les pigments"]),
            CHAPTER_PLAN,
            CHAPTER_PLAN,
        ]
    )
    course = client.post("/api/courses", json={"topic": "couleurs", "format": "cours"}).json()
    # Commencé, mais sa préparation échoue : la publication nomme ce chapitre.
    further = client.get(f"/api/courses/{course['id']}").json()["levels"][2]
    fake_provider.responses.append({"essentials": []})
    client.post(f"/api/courses/{course['id']}/levels/{further['id']}/generate")

    refused = client.post(f"/api/courses/{course['id']}/publish")

    assert refused.status_code == 422, refused.text
    assert "« La lumière »" in refused.json()["detail"]
    assert "Les pigments" not in refused.json()["detail"]  # pas préparé : ne bloque pas


def test_a_further_chapter_is_added_after_everything_and_a_core_one_before_it(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend([_chapters("Un", "Deux", further=["Loin"]), *[CHAPTER_PLAN] * 2])
    created = client.post("/api/courses", json={"topic": "couleurs", "format": "cours"}).json()
    url = f"/api/courses/{created['id']}/chapters"
    fake_provider.prompts.clear()

    fake_provider.responses.extend(
        [{**_chapter("Encore plus loin"), "part": "bases"}, CHAPTER_PLAN]
    )
    assert client.post(url, json={"subject": "la suite", "further": True}).status_code == 202
    assert "pour aller plus loin" in fake_provider.prompts[0]
    fake_provider.responses.extend([{**_chapter("Trois"), "part": "approfondi"}, CHAPTER_PLAN])
    assert client.post(url, json={"subject": "trois"}).status_code == 202

    course = client.get(f"/api/courses/{created['id']}").json()
    assert [(lv["title"], lv["part"]) for lv in course["levels"]] == [
        ("Un", "coeur"),
        ("Deux", "coeur"),
        ("Trois", "approfondi"),
        ("Loin", "plus_loin"),
        ("Encore plus loin", "plus_loin"),
    ]
    assert [lv["position"] for lv in course["levels"]] == [0, 1, 2, 3, 4]


def test_several_documents_keep_their_own_chapters(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    ids = [
        client.post(
            "/api/documents", files={"file": (name, f"# {name}\n\nDu texte sur {name}.".encode())}
        ).json()["id"]
        for name in ("optique.md", "peinture.md")
    ]
    mixed = _chapters("A", "B")
    mixed["chapters"] = [
        _chapter("Peinture 1", document="peinture.md"),
        _chapter("Optique 1", document="optique.md"),
    ]
    right = _chapters("A", "B")
    right["chapters"] = [
        _chapter("Optique 1", "bases", "optique.md"),
        _chapter("Optique 2", "coeur", "optique.md"),
        _chapter("Peinture 1", "bases", "peinture.md"),
    ]
    fake_provider.responses.extend([mixed, right, *[CHAPTER_PLAN] * 3])

    created = client.post(
        "/api/courses", json={"topic": "couleurs", "format": "cours", "document_ids": ids}
    ).json()

    course = client.get(f"/api/courses/{created['id']}").json()
    assert [lv["title"] for lv in course["levels"]] == ["Optique 1", "Optique 2", "Peinture 1"]
    assert "Garde-les séparés" in fake_provider.prompts[0]
    assert "- optique.md\n- peinture.md" in fake_provider.prompts[0]
    assert "l'ordre des documents" in fake_provider.prompts[1]


def test_document_names_match_what_the_ai_was_shown() -> None:
    # Chevrons neutralisés et nom tronqué dans la consigne : l'IA renvoie ce qu'elle a vu.
    names = ["<b>optique</b>.md", "p" * 250 + ".md"]
    prompt = chapters_outline_prompt("couleurs", "debutant", documents=names)
    shown = [
        line[2:]
        for line in prompt.splitlines()
        if line.startswith("- ‹b›") or line.startswith("- ppp")
    ]
    assert shown == ["‹b›optique‹/b›.md", "p" * 200]
    outline = _chapters("A", "B")
    outline["chapters"] = [_chapter("O", "bases", shown[0]), _chapter("P", "bases", shown[1])]
    assert ChaptersOutline.for_documents(names).model_validate(outline).chapters[1].title == "P"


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
        [_chapters("Peindre", "Mélanger", "Éclairer"), *[CHAPTER_PLAN] * 3]
    )
    body = {"brief": "- Plus de pratique", "level": "debutant", "level_end": "expert"}
    started = client.post(f"/api/courses/{course['id']}/reorient", json=body)
    assert started.status_code == 202, started.text
    after = client.get(f"/api/courses/{course['id']}").json()
    # Toujours un cours en chapitres, au niveau vu par l'IA (la plage envoyée est ignorée).
    assert after["format"] == "cours" and (after["level"], after["level_end"]) == (
        "avance",
        "avance",
    )
    assert [lv["title"] for lv in after["levels"]] == ["Peindre", "Mélanger", "Éclairer"]
    assert {lv["level"] for lv in after["levels"]} == {"avance"}


def test_chapter_course_reorientation_keeps_a_chapter_part(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create_chapters(client, fake_provider, "Le cercle chromatique", "Les contrastes")
    kept = next(m for m in course["levels"][1]["modules"] if m["kind"] == "module")
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{kept['lessons'][0]['id']}/generate")
    fake_provider.responses.extend(
        [{"keep": [1]}, _chapters("Peindre", "Mélanger", "Éclairer"), *[CHAPTER_PLAN] * 3]
    )
    body = {"brief": "- Plus de pratique", "level": "avance"}
    assert client.post(f"/api/courses/{course['id']}/reorient", json=body).status_code == 202
    after = client.get(f"/api/courses/{course['id']}").json()
    # Gardé dans le chapitre de même rang (le 2e), en tête (pas de résumé express).
    assert after["levels"][1]["modules"][0]["id"] == kept["id"]
    assert all(kept["id"] not in [m["id"] for m in lv["modules"]] for lv in after["levels"][::2])
