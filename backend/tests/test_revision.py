"""Cours en chapitres, pour travailler un cours ou réviser un examen (EXA-*, fondu dans
CRS-06) : niveau choisi par l'IA (ou par l'élève), chapitres en deux parties (l'essentiel qui
fait avancer, puis des détails jamais bloquants), tour de l'essentiel de tout le cours
d'abord, et ordre imposé qu'on peut lever."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.courses.blocks import exercise_count
from app.courses.plan import RevisionPlan
from app.courses.prompts import LESSON_SYSTEM
from tests.conftest import CHAPTER_PLAN, LESSON, PLAN, TEST, FakeProvider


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


def _lesson(client: TestClient, lesson: dict[str, Any]) -> Any:
    return client.get(f"/api/lessons/{lesson['id']}").json()


def _write(client: TestClient, fake: FakeProvider, lesson: dict[str, Any], content: Any) -> None:
    """Fait écrire l'étape (à la demande) avec le contenu donné."""
    fake.responses.append(content)
    response = client.post(f"/api/lessons/{lesson['id']}/generate")
    assert response.status_code in (200, 202), response.text


def _do(client: TestClient, fake: FakeProvider, lesson: dict[str, Any], content: Any) -> Any:
    """Fait écrire l'étape puis la fait sans faute."""
    _write(client, fake, lesson, content)
    total = exercise_count(content["blocks"])
    return client.post(
        f"/api/lessons/{lesson['id']}/progress", json={"correct": total, "total": total}
    )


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
    assert kinds == [("module", False), ("exam", False), ("module", True)]
    essential, exam, details = first["modules"]
    assert [le["kind"] for le in essential["lessons"]] == ["lesson", "lesson", "test"]
    # Les détails n'ont pas de test : ils se lisent, ils ne se valident pas.
    assert [le["kind"] for le in details["lessons"]] == ["lesson"]
    outline_prompt, plan_prompt = fake_provider.prompts[0], fake_provider.prompts[1]
    assert "COURS pour travailler un sujet" in outline_prompt
    assert "Choisis d'abord le niveau du cours" in outline_prompt
    assert "2 à 5 grands chapitres" in outline_prompt
    assert "petits chapitres" in plan_prompt
    assert "ESSENTIEL" in plan_prompt and "DÉTAILS" in plan_prompt
    assert "Chapitre à planifier : 1 sur 2" in plan_prompt


def test_a_level_chosen_by_the_learner_is_kept(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    # L'IA propose « avance » ; l'élève a choisi « debutant » : son choix l'emporte.
    course = _create(client, fake_provider, level="debutant", level_auto=False)

    assert course["level_auto"] is False
    assert (course["level"], course["level_end"]) == ("debutant", "debutant")
    assert {lv["level"] for lv in course["levels"]} == {"debutant"}
    assert "Mets `level` à « debutant »" in fake_provider.prompts[0]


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


def test_course_lessons_are_written_short_essentials_then_details(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    sections = _sections(course["levels"][0])
    fake_provider.prompts.clear()

    _write(client, fake_provider, sections["Essentiel"][0], LESSON)
    _write(client, fake_provider, sections["Essentiel"][2], TEST)
    _write(client, fake_provider, sections["Détails"][0], LESSON)

    essential, test, detail = fake_provider.prompts
    assert "ESSENTIEL du chapitre" in essential and "DÉTAILS" not in essential
    assert "Test court" in test
    assert "DÉTAILS facultatifs" in detail


def test_details_never_block_and_the_whole_course_is_toured_first(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    one, two = (_sections(lv) for lv in course["levels"])
    first, second, test = one["Essentiel"]
    detail = one["Détails"][0]
    exam = one["Examen du chapitre"][0]

    # Détails et chapitre suivant fermés tant que l'essentiel n'est pas franchi.
    assert "après l'essentiel" in _lesson(client, detail)["lock_reason"]
    assert "essentiel du chapitre d'avant" in _lesson(client, two["Essentiel"][0])["lock_reason"]
    assert "essentiel du chapitre revu" in _lesson(client, exam)["lock_reason"]
    assert _course(client, course)["next_lesson_id"] == first["id"]

    _do(client, fake_provider, first, LESSON)
    _do(client, fake_provider, second, LESSON)
    assert _do(client, fake_provider, test, TEST).json()["passed"] is True

    course_now = _course(client, course)
    level = course_now["levels"][0]
    # L'essentiel franchi valide le chapitre, sans examen ni détails.
    assert level["validated_by"] == "essentiel"
    assert not _lesson(client, detail)["locked"]
    assert not _lesson(client, exam)["locked"]
    assert not _lesson(client, two["Essentiel"][0])["locked"]
    # Le tour de l'essentiel continue au chapitre suivant avant les détails et l'examen.
    assert course_now["next_lesson_id"] == two["Essentiel"][0]["id"]
    # Les détails ne comptent pas dans ce que l'auteur doit faire avant de publier.
    before = course_now["author_steps_left"]
    _do(client, fake_provider, detail, LESSON)
    assert _course(client, course)["author_steps_left"] == before


def test_the_learner_can_lift_the_imposed_order(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    one, two = (_sections(lv) for lv in course["levels"])
    later = two["Détails"][0]
    assert _lesson(client, later)["locked"]

    lifted = client.put(f"/api/courses/{course['id']}/unlock", json={"unlocked": True})
    assert lifted.status_code == 200 and lifted.json()["unlocked"] is True
    assert not _lesson(client, later)["locked"]
    assert not _lesson(client, one["Essentiel"][1])["locked"]
    assert _do(client, fake_provider, two["Essentiel"][0], LESSON).status_code == 200

    back = client.put(f"/api/courses/{course['id']}/unlock", json={"unlocked": False})
    assert back.json()["unlocked"] is False
    assert _lesson(client, later)["locked"]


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
