"""Carte du savoir (domaine › discipline › cours) et branches du chemin."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.courses.plan import LevelPlan
from tests.conftest import LESSON, LEVEL_PLAN, OUTLINE, TEST, FakeProvider


def _module(title: str, branch: str | None = None) -> dict[str, Any]:
    return {
        "title": title,
        "objectives": ["…"],
        "lessons": [{"title": f"Leçon {title}", "summary": "…"}],
        "branch": branch,
    }


BRANCHED = {
    "modules": [
        _module("Tronc"),
        _module("Vitesse", "Physique"),
        _module("Accélération", "Physique"),
        _module("Extremums", "Optimisation"),
    ]
}


def test_branches_come_after_the_trunk_and_are_grouped() -> None:
    LevelPlan.model_validate(BRANCHED)
    LevelPlan.model_validate(LEVEL_PLAN)  # sans branche
    bad = [
        [_module("A", "x"), _module("B")],  # pas de tronc au début
        [_module("A"), _module("B", "x"), _module("C")],  # tronc après une branche
        [_module("A"), _module("B", "x")],  # une seule branche
        [_module("A"), _module("B", "x"), _module("C", "y"), _module("D", "x")],  # éparpillée
        [_module("A")] + [_module(str(i), str(i)) for i in range(4)],  # trop de branches
    ]
    for modules in bad:
        with pytest.raises(ValidationError):
            LevelPlan.model_validate({"modules": modules})


def _create(client: TestClient, fake: FakeProvider, outline: dict[str, Any], plan: Any) -> Any:
    fake.responses.extend([outline, plan])
    created = client.post("/api/courses", json={"topic": "dérivées"}).json()
    return client.get(f"/api/courses/{created['id']}").json()


def _done(client: TestClient, fake: FakeProvider, lesson: dict[str, Any]) -> Any:
    content = TEST if lesson["kind"] == "test" else LESSON
    fake.responses.append(content)
    client.post(f"/api/lessons/{lesson['id']}/generate")
    total = 5 if lesson["kind"] == "test" else 1
    return client.post(
        f"/api/lessons/{lesson['id']}/progress", json={"correct": total, "total": total}
    ).json()


def test_path_follows_trunk_then_one_branch_then_exam(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider, OUTLINE, BRANCHED)
    level = course["levels"][0]
    modules = {m["title"]: m for m in level["modules"]}
    assert [m["branch"] for m in level["modules"]] == [
        None,
        None,
        "Physique",
        "Physique",
        "Optimisation",
        None,
    ]
    trunk = modules["Tronc"]["lessons"]
    for lesson in trunk:
        _done(client, fake_provider, lesson)
    level = client.get(f"/api/courses/{course['id']}").json()["levels"][0]
    # Aucune branche choisie : la première est proposée.
    assert level["chosen_branch"] is None
    assert level["next_lesson_id"] == modules["Vitesse"]["lessons"][0]["id"]

    # On choisit l'optimisation : le chemin continue dans cette branche.
    branch = modules["Extremums"]["lessons"]
    _done(client, fake_provider, branch[0])
    level = client.get(f"/api/courses/{course['id']}").json()["levels"][0]
    assert level["chosen_branch"] == "Optimisation"
    assert level["next_lesson_id"] == branch[1]["id"]

    exam_id = level["exam_lesson_id"]
    assert client.get(f"/api/lessons/{exam_id}").json()["locked"] is True
    _done(client, fake_provider, branch[1])
    # Tronc + une branche : l'examen s'ouvre, sans faire la branche « Physique ».
    level = client.get(f"/api/courses/{course['id']}").json()["levels"][0]
    assert client.get(f"/api/lessons/{exam_id}").json()["locked"] is False
    assert level["next_lesson_id"] == exam_id

    # Une étape dans l'autre branche ne détourne pas le chemin : la branche finie reste choisie.
    _done(client, fake_provider, modules["Vitesse"]["lessons"][0])
    level = client.get(f"/api/courses/{course['id']}").json()["levels"][0]
    assert level["chosen_branch"] == "Optimisation"
    assert level["next_lesson_id"] == exam_id


def test_outline_places_the_course_on_the_map(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    outline = {**OUTLINE, "domain": "sciences", "discipline": "physique"}
    course = _create(client, fake_provider, outline, LEVEL_PLAN)
    assert (course["domain"], course["discipline"]) == ("sciences", "Physique")
    first = course["levels"][0]["modules"][1]["lessons"][0]
    _done(client, fake_provider, first)

    found = client.get("/api/map").json()["domains"]
    assert [d["key"] for d in found] == [
        "sciences",
        "ingenierie",
        "programmation",
        "arts",
        "langues",
        "sciences_humaines",
        "autre",
    ]
    sciences = found[0]
    assert sciences["courses"] == 1
    discipline = sciences["disciplines"][0]
    assert discipline["name"] == "Physique" and discipline["public_courses"] == 0
    mapped = discipline["courses"][0]
    assert mapped["lessons_completed"] == 1
    assert {n["notion"]: n["mastery"] for n in mapped["notions"]}["courant"] == "decouverte"


def test_unclassified_courses_and_classification_by_the_author(
    client: TestClient,
    fake_provider: FakeProvider,
    new_client: Callable[[str], TestClient],
) -> None:
    course = _create(client, fake_provider, OUTLINE, LEVEL_PLAN)  # pas de domaine
    assert course["domain"] == "autre"
    url = f"/api/courses/{course['id']}/classification"
    other = new_client("autre@example.com")
    assert other.put(url, json={"domain": "arts", "discipline": "x"}).status_code == 404
    assert client.put(url, json={"domain": "mars", "discipline": "x"}).status_code == 422
    ok = client.put(url, json={"domain": "ingenierie", "discipline": "  électronique "})
    assert ok.json() == {"domain": "ingenierie", "discipline": "Électronique"}
    domains = {d["key"]: d for d in client.get("/api/map").json()["domains"]}
    assert domains["ingenierie"]["disciplines"][0]["name"] == "Électronique"
    # L'autre compte ne voit pas ce cours privé sur sa carte.
    assert all(d["courses"] == 0 for d in other.get("/api/map").json()["domains"])


def test_public_courses_are_counted_on_others_maps(
    client: TestClient,
    fake_provider: FakeProvider,
    new_client: Callable[[str], TestClient],
) -> None:
    course = _create(client, fake_provider, OUTLINE, LEVEL_PLAN)
    client.put(
        f"/api/courses/{course['id']}/classification",
        json={"domain": "sciences", "discipline": "Physique"},
    )
    from app.db import get_session
    from app.main import app
    from app.models import Course

    session = next(app.dependency_overrides[get_session]())
    found = session.get(Course, course["id"])
    assert found is not None
    found.visibility = "public"
    session.commit()

    other = new_client("autre@example.com")
    sciences = other.get("/api/map").json()["domains"][0]
    assert sciences["courses"] == 0
    assert sciences["disciplines"] == [{"name": "Physique", "courses": [], "public_courses": 1}]
    # L'auteur ne compte pas son propre cours comme « public à découvrir ».
    mine = client.get("/api/map").json()["domains"][0]["disciplines"][0]
    assert mine["public_courses"] == 0 and len(mine["courses"]) == 1

    # Un domaine inconnu en base n'est pas compté (ni ajouté à la carte).
    found.domain = "mars"
    session.commit()
    domains = other.get("/api/map").json()["domains"]
    assert "mars" not in {d["key"] for d in domains}
    assert all(d["disciplines"] == [] for d in domains)


def test_module_difficulty_is_normalised_and_never_blocks_the_plan() -> None:
    values = ["Difficile.", " FACILE ", "moderate", None, "intermédiaire"]
    plan = LevelPlan.model_validate(
        {"modules": [{**_module(str(i)), "difficulty": v} for i, v in enumerate(values)]}
    )
    assert [m.difficulty for m in plan.modules] == [
        "difficile",
        "facile",
        "moyen",
        "moyen",
        "moyen",
    ]


def test_blank_branch_names_are_trunk_modules() -> None:
    plan = LevelPlan.model_validate(
        {"modules": [_module("A", "  "), _module("B", " x "), _module("C", "y")]}
    )
    assert [m.branch for m in plan.modules] == [None, "x", "y"]
    with pytest.raises(ValidationError):  # « tronc » au milieu des branches : refusé
        LevelPlan.model_validate(
            {"modules": [_module("A"), _module("B", "x"), _module("C", " "), _module("D", "y")]}
        )


def test_same_discipline_name_in_two_domains_keeps_each_spelling(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    first = _create(client, fake_provider, OUTLINE, LEVEL_PLAN)
    second = _create(client, fake_provider, OUTLINE, LEVEL_PLAN)
    client.put(
        f"/api/courses/{first['id']}/classification",
        json={"domain": "langues", "discipline": "Anglais"},
    )
    client.put(
        f"/api/courses/{second['id']}/classification",
        json={"domain": "autre", "discipline": "anglais technique"},
    )
    client.put(
        f"/api/courses/{second['id']}/classification",
        json={"domain": "autre", "discipline": "anglais"},
    )
    domains = {d["key"]: d for d in client.get("/api/map").json()["domains"]}
    assert domains["langues"]["disciplines"][0]["name"] == "Anglais"
    assert domains["autre"]["disciplines"][0]["name"] == "Anglais"  # sa propre graphie
    assert len(domains["autre"]["disciplines"]) == 1


def test_same_notion_in_two_levels_shows_the_best_state(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    from tests.conftest import outline

    two = outline("debutant", "intermediaire")  # notions « a » et « b » aux deux niveaux
    fake_provider.responses.extend([two, LEVEL_PLAN, LEVEL_PLAN])
    created = client.post(
        "/api/courses", json={"topic": "xy", "level": "debutant", "level_end": "intermediaire"}
    ).json()
    course = client.get(f"/api/courses/{created['id']}").json()
    first, second = course["levels"]
    from tests.conftest import EXAM, RECAP

    def pass_exam(level: dict[str, Any], correct: int) -> None:
        """Résumé express lu, puis examen du niveau réussi : le niveau est validé."""
        fake_provider.responses.extend([RECAP, EXAM])
        client.post(f"/api/lessons/{level['recap_lesson_id']}/generate")
        client.post(f"/api/lessons/{level['recap_lesson_id']}/seen")
        exam = level["exam_lesson_id"]
        client.post(f"/api/lessons/{exam}/generate")
        answers = [{"index": i, "correct": i <= correct} for i in range(1, 11)]
        done = client.post(
            f"/api/lessons/{exam}/progress",
            json={"correct": correct, "total": 10, "answers": answers},
        )
        assert done.json()["passed"] is True

    # Le 1er niveau, validé juste (7/10), ouvre le 2e ; le 2e est validé sans faute.
    pass_exam(first, 7)
    pass_exam(second, 10)
    mapped = client.get("/api/map").json()["domains"][-1]["disciplines"][0]["courses"][0]
    assert {n["notion"]: n["mastery"] for n in mapped["notions"]} == {
        "a": "maitrise",
        "b": "maitrise",
    }
