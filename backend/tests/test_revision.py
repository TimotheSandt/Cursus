"""Cours en chapitres, pour travailler un cours ou réviser un examen (EXA-*, fondu dans
CRS-06) : niveau vu par l'IA (pas de choix de niveau), grands chapitres faits de petits
chapitres (l'essentiel puis des détails), dont les points se révisent avec l'assistant :
rien n'est écrit à l'avance, ni test ni examen."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.courses.plan import RevisionPlan
from app.courses.prompts import LESSON_SYSTEM
from tests.conftest import CHAPTER_PLAN, PLAN, FakeProvider


def _outline(*titles: str, further: tuple[str, ...] = ()) -> dict[str, Any]:
    def chapter(title: str) -> dict[str, Any]:
        return {
            "title": title,
            "description": "…",
            "notions": [f"{title} 1", f"{title} 2"],
            "part": "coeur",
        }

    return {
        "title": "Thermodynamique (révision)",
        "description": "Réviser l'examen de thermodynamique.",
        "level": "avance",
        "domain": "sciences",
        "discipline": "Physique",
        "chapters": [chapter(t) for t in titles],
        "further": [chapter(t) for t in further],
    }


def _module(title: str, lessons: int) -> dict[str, Any]:
    return {
        "title": title,
        "objectives": [f"Savoir {title}"],
        "lessons": [{"title": f"{title} {i}", "summary": "…"} for i in range(lessons)],
    }


def _create(client: TestClient, fake: FakeProvider, chapters: int = 2, **body: Any) -> Any:
    titles = [f"Chapitre {i + 1}" for i in range(chapters)]
    fake.responses.extend([_outline(*titles), *[CHAPTER_PLAN] * chapters])
    response = client.post(
        "/api/courses",
        # Le niveau envoyé est ignoré : l'IA choisit celui du cours.
        json={
            k: v
            for k, v in {
                "topic": "thermodynamique",
                "format": "cours",
                "level": "expert",
                "level_auto": True,
                **body,
            }.items()
            if v is not None
        },
    )
    assert response.status_code == 201, response.text
    course = client.get(f"/api/courses/{response.json()['id']}").json()
    assert course["status"] == "ready", course
    return course


def _sections(level: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    return {m["title"]: m["lessons"] for m in level["modules"]}


def _course(client: TestClient, course: dict[str, Any]) -> Any:
    return client.get(f"/api/courses/{course['id']}").json()


def test_course_picks_its_level_and_splits_chapters_in_two(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)

    assert course["format"] == "cours" and course["level_auto"] is True
    assert (course["level"], course["level_end"]) == ("avance", "avance")
    assert [lv["title"] for lv in course["levels"]] == ["Chapitre 1", "Chapitre 2"]
    first = course["levels"][0]
    assert first["part"] == "coeur" and first["recap_lesson_id"] is None
    kinds = [(m["kind"], m["detail"]) for m in first["modules"]]
    assert kinds == [("module", False), ("module", True)]
    essential, details = first["modules"]
    # Que des points à réviser, jamais écrits à l'avance : ni test, ni examen.
    assert [le["kind"] for le in essential["lessons"]] == ["lesson", "lesson"]
    assert [le["kind"] for le in details["lessons"]] == ["lesson"]
    assert course["lessons_generated"] == 0
    outline_prompt, plan_prompt = fake_provider.prompts[0], fake_provider.prompts[1]
    assert "COURS pour travailler un sujet" in outline_prompt
    assert "Choisis d'abord le niveau du cours" in outline_prompt
    assert "2 à 5 grands chapitres" in outline_prompt
    assert "petits chapitres" in plan_prompt
    assert "Rien n'est écrit à l'avance" in plan_prompt
    assert "Chapitre à planifier : 1 sur 2" in plan_prompt


def test_a_level_sent_by_the_learner_is_ignored(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    # Pas de système de niveau pour un cours : l'IA voit le niveau en révisant.
    course = _create(client, fake_provider, level="debutant", level_auto=False)

    assert course["level_auto"] is True
    assert (course["level"], course["level_end"]) == ("avance", "avance")
    assert "Choisis d'abord le niveau du cours" in fake_provider.prompts[0]


def test_an_old_exam_revision_request_becomes_a_course(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    # Ancien client (app mobile) : « revision » devient un cours dont l'IA choisit le niveau.
    course = _create(
        client,
        fake_provider,
        format="revision",
        level_auto=None,
        level="debutant",
        level_end="expert",
    )

    assert course["format"] == "cours" and course["level_auto"] is True
    assert course["level"] == "avance"
    estimate = client.post("/api/usage/estimate", json={"format": "revision"})
    assert estimate.status_code == 200, estimate.text


def test_the_ai_must_give_the_level_it_chooses(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    without = {k: v for k, v in _outline("Un", "Deux").items() if k != "level"}
    fake_provider.responses.extend([without, _outline("Un", "Deux"), CHAPTER_PLAN, CHAPTER_PLAN])
    created = client.post(
        "/api/courses", json={"topic": "thermodynamique", "format": "cours", "level_auto": True}
    ).json()
    course = client.get(f"/api/courses/{created['id']}").json()
    # Premier plan sans niveau refusé : nouvel essai, qui le donne.
    assert course["status"] == "ready" and course["level"] == "avance"
    assert "choisis le niveau du cours" in fake_provider.prompts[1]


def test_course_points_are_never_written_in_advance(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    point = _sections(course["levels"][0])["Essentiel"][0]
    fake_provider.prompts.clear()

    refused = client.post(f"/api/lessons/{point['id']}/generate")

    assert refused.status_code == 409
    assert "assistant" in refused.json()["detail"]
    assert fake_provider.prompts == []


def test_a_course_is_published_without_anything_written(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    assert course["author_steps_left"] == 0
    fake_provider.responses.append({"allowed": True, "reason": "Sujet général."})
    published = client.post(f"/api/courses/{course['id']}/publish")
    assert published.status_code == 200, published.text


def test_lifting_the_order_is_per_account_and_only_for_a_course(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _create(client, fake_provider)
    other = new_client("autre@example.com")
    # Cours privé d'un autre compte : introuvable.
    assert other.put(
        f"/api/courses/{course['id']}/unlock", json={"unlocked": True}
    ).status_code == (404)
    assert _course(client, course)["unlocked"] is False

    fake_provider.responses.extend(PLAN)
    normal = client.post("/api/courses", json={"topic": "électricité"}).json()
    refused = client.put(f"/api/courses/{normal['id']}/unlock", json={"unlocked": True})
    assert refused.status_code == 409


def test_revision_plan_keeps_essentials_short_and_without_branches() -> None:
    with pytest.raises(ValidationError):
        RevisionPlan.model_validate({"essentials": [_module(f"E{i}", 2) for i in range(5)]})
    with pytest.raises(ValidationError):
        RevisionPlan.model_validate({"essentials": []})
    plan = RevisionPlan.model_validate(
        {"essentials": [{**_module("E", 2), "branch": "Option"}], "details": []}
    )
    assert plan.essentials[0].branch is None


def test_lessons_skip_details_that_serve_little() -> None:
    # Aussi hors révision : une leçon va à l'essentiel.
    assert "Va à l'essentiel" in LESSON_SYSTEM
