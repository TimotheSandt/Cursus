import copy

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.courses.jobs import jobs
from app.models import Course
from tests.conftest import EXAM, LESSON, PLAN, TEST, FakeProvider


def _create(client: TestClient, fake: FakeProvider, **body: object) -> dict:  # type: ignore[type-arg]
    """Crée un cours ; le plan est généré en arrière-plan (fini quand TestClient rend la main)."""
    fake.responses.append(PLAN)
    response = client.post("/api/courses", json={"topic": "électricité", **body})
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "planning"
    course = client.get(f"/api/courses/{response.json()['id']}").json()
    assert course["status"] == "ready", course
    return course  # type: ignore[no-any-return]


def _lessons(course: dict, kind: str | None = None) -> list[dict]:  # type: ignore[type-arg]
    return [
        le for m in course["modules"] for le in m["lessons"] if kind is None or le["kind"] == kind
    ]


def test_create_course_builds_modules_tests_and_exam(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)

    assert course["title"] == "Les circuits électriques"
    assert course["provider"] == "fake"
    assert [m["title"] for m in course["modules"]] == ["Les bases", "La loi d'Ohm", "Examen final"]
    assert [le["kind"] for le in _lessons(course)] == [
        "lesson", "lesson", "test", "lesson", "test", "exam",
    ]  # fmt: skip
    assert _lessons(course, "test")[0]["title"] == "Test : Les bases"
    assert course["lessons_total"] == 6 and course["lessons_completed"] == 0
    assert course["next_lesson_id"] == course["modules"][0]["lessons"][0]["id"]
    assert course["level"] == course["level_end"] == "debutant"
    assert _lessons(course, "exam")[0]["locked"] is True
    assert "électricité" in fake_provider.prompts[0]


def test_level_range_goes_to_the_prompt_and_bounds_module_levels(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    plan = copy.deepcopy(PLAN)
    plan["modules"][1]["level"] = "expert"  # type: ignore[index]
    fake_provider.responses.append(plan)
    created = client.post(
        "/api/courses", json={"topic": "électricité", "level": "debutant", "level_end": "avance"}
    ).json()
    course = client.get(f"/api/courses/{created['id']}").json()

    assert (course["level"], course["level_end"]) == ("debutant", "avance")
    assert "jusqu'à avancé" in fake_provider.prompts[0]
    # Hors de la plage demandée : ramené au niveau d'arrivée.
    assert [m["level"] for m in course["modules"]] == ["debutant", "avance", "avance"]


def test_expert_level_and_invalid_range(client: TestClient, fake_provider: FakeProvider) -> None:
    course = _create(client, fake_provider, level="expert")
    assert course["level_end"] == "expert"
    assert "subtilités" in fake_provider.prompts[0]

    response = client.post(
        "/api/courses", json={"topic": "x y", "level": "avance", "level_end": "debutant"}
    )
    assert response.status_code == 422


def test_invalid_ai_answer_is_retried_with_the_error(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend([{"title": "x", "description": "y", "modules": []}, PLAN])

    created = client.post("/api/courses", json={"topic": "électricité"}).json()

    assert client.get(f"/api/courses/{created['id']}").json()["status"] == "ready"
    assert "invalide" in fake_provider.prompts[1]


def test_plan_failure_is_logged_shown_and_can_be_retried(
    client: TestClient, fake_provider: FakeProvider, caplog: pytest.LogCaptureFixture
) -> None:
    created = client.post("/api/courses", json={"topic": "électricité"})
    assert created.status_code == 201  # réponse immédiate : rien à couper pour Cloudflare
    course = client.get(f"/api/courses/{created.json()['id']}").json()

    assert course["status"] == "failed"
    assert course["error"]  # la cause est montrée à l'utilisateur
    assert "Échec IA (création de cours" in caplog.text

    fake_provider.responses.append(PLAN)
    retried = client.post(f"/api/courses/{course['id']}/generate")
    assert retried.status_code == 202
    course = client.get(f"/api/courses/{course['id']}").json()
    assert course["status"] == "ready" and course["error"] is None


def test_interrupted_plan_is_shown_as_failed(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    with session_factory() as session:
        user_id = client.get("/api/auth/me").json()["id"]
        course = Course(
            user_id=user_id,
            topic="t",
            level="debutant",
            title="t",
            description="",
            provider="fake",
            status="planning",
        )
        session.add(course)
        session.commit()
        course_id = course.id

    shown = client.get(f"/api/courses/{course_id}").json()
    assert shown["status"] == "failed" and "interrompue" in shown["error"]


def test_generate_lesson_in_background_then_record_progress(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    first, second, _test = (le["id"] for le in course["modules"][0]["lessons"])

    lesson = client.get(f"/api/lessons/{second}").json()
    assert lesson["blocks"] is None
    assert lesson["previous_lesson_id"] == first

    fake_provider.responses.append(LESSON)
    started = client.post(f"/api/lessons/{second}/generate")
    assert started.status_code == 202 and started.json()["generating"] is True
    lesson = client.get(f"/api/lessons/{second}").json()
    assert lesson["generating"] is False
    assert [b["type"] for b in lesson["blocks"]] == ["text", "function_plot", "quiz"]
    assert "Le courant" in fake_provider.prompts[-1]  # leçons précédentes données en contexte

    lesson = client.post(f"/api/lessons/{second}/progress", json={"correct": 1, "total": 1}).json()
    assert lesson["completed"] is True and lesson["score_correct"] == 1
    assert lesson["passed"] is None  # pas de réussite / échec pour une leçon

    summary = client.get("/api/courses").json()[0]
    assert summary["lessons_completed"] == 1 and summary["lessons_generated"] == 1
    assert summary["next_lesson_id"] == first


def test_lesson_failure_is_kept_on_the_lesson(
    client: TestClient, fake_provider: FakeProvider, caplog: pytest.LogCaptureFixture
) -> None:
    course = _create(client, fake_provider)
    lesson_id = course["modules"][0]["lessons"][0]["id"]

    client.post(f"/api/lessons/{lesson_id}/generate")
    lesson = client.get(f"/api/lessons/{lesson_id}").json()
    assert lesson["blocks"] is None and lesson["generation_error"]
    assert "Échec IA (génération de « Le courant »" in caplog.text

    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{lesson_id}/generate")
    lesson = client.get(f"/api/lessons/{lesson_id}").json()
    assert lesson["blocks"] is not None and lesson["generation_error"] is None


def test_running_generation_is_not_started_twice(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    lesson_id = course["modules"][0]["lessons"][0]["id"]
    calls = len(fake_provider.prompts)

    jobs.start_lesson(lesson_id)  # génération déjà lancée (autre onglet)
    response = client.post(f"/api/lessons/{lesson_id}/generate")
    assert response.status_code == 202 and response.json()["generating"] is True
    assert len(fake_provider.prompts) == calls

    jobs.courses.add(course["id"])
    assert client.post(f"/api/courses/{course['id']}/generate").status_code == 409


def test_full_generation_writes_lessons_tests_and_exam(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend([PLAN, LESSON, LESSON, TEST, LESSON, TEST, EXAM])
    created = client.post("/api/courses", json={"topic": "électricité", "generate_all": True})
    course = client.get(f"/api/courses/{created.json()['id']}").json()

    assert course["full_generation"] is True and course["generating"] is False
    assert course["lessons_generated"] == course["lessons_total"] == 6
    assert (
        "Test : " not in fake_provider.prompts[3]
        and "test de fin de module" in (fake_provider.prompts[3])
    )
    assert "examen final" in fake_provider.prompts[6]
    assert len(jobs.locks) == 0


def test_full_generation_stops_on_error_and_resumes(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend([PLAN, LESSON])  # puis plus de réponse : erreur
    created = client.post("/api/courses", json={"topic": "électricité", "generate_all": True})
    course = client.get(f"/api/courses/{created.json()['id']}").json()
    assert course["lessons_generated"] == 1
    assert course["error"].startswith("La tension : ")

    fake_provider.responses.extend([LESSON, TEST, LESSON, TEST, EXAM])
    assert client.post(f"/api/courses/{course['id']}/generate").status_code == 202
    course = client.get(f"/api/courses/{course['id']}").json()
    assert course["lessons_generated"] == 6 and course["error"] is None


def test_tests_are_scored_and_exam_opens_when_everything_is_done(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend([PLAN, LESSON, LESSON, TEST, LESSON, TEST, EXAM])
    created = client.post("/api/courses", json={"topic": "électricité", "generate_all": True})
    course = client.get(f"/api/courses/{created.json()['id']}").json()
    exam_id = _lessons(course, "exam")[0]["id"]

    exam = client.get(f"/api/lessons/{exam_id}").json()
    assert exam["locked"] is True and exam["blocks"] is None  # contenu caché
    assert client.post(f"/api/lessons/{exam_id}/generate").status_code == 409
    response = client.post(f"/api/lessons/{exam_id}/progress", json={"correct": 0, "total": 10})
    assert response.status_code == 409

    first_test, second_test = (le["id"] for le in _lessons(course, "test"))
    passed = client.post(f"/api/lessons/{first_test}/progress", json={"correct": 4, "total": 5})
    failed = client.post(f"/api/lessons/{second_test}/progress", json={"correct": 3, "total": 5})
    assert passed.json()["passed"] is True and failed.json()["passed"] is False
    for lesson in _lessons(course, "lesson"):
        client.post(f"/api/lessons/{lesson['id']}/progress", json={"correct": 1, "total": 1})

    exam = client.get(f"/api/lessons/{exam_id}").json()
    assert exam["locked"] is False and len(exam["blocks"]) == 11


def test_progress_rejects_more_correct_than_total(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    lesson_id = course["modules"][0]["lessons"][0]["id"]
    response = client.post(f"/api/lessons/{lesson_id}/progress", json={"correct": 2, "total": 1})
    assert response.status_code == 422


def test_progress_requires_a_generated_lesson(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    lesson_id = course["modules"][0]["lessons"][0]["id"]
    response = client.post(f"/api/lessons/{lesson_id}/progress", json={"correct": 0, "total": 0})
    assert response.status_code == 409


def test_delete_course(client: TestClient, fake_provider: FakeProvider) -> None:
    course = _create(client, fake_provider)
    assert client.delete(f"/api/courses/{course['id']}").status_code == 204
    assert client.get(f"/api/courses/{course['id']}").status_code == 404


def test_unknown_ids_return_404(client: TestClient) -> None:
    assert client.get("/api/courses/999").status_code == 404
    assert client.get("/api/lessons/999").status_code == 404
    assert client.post("/api/courses/999/generate").status_code == 404


def test_generate_returns_existing_lesson_unless_forced(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    lesson_id = course["modules"][0]["lessons"][0]["id"]
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{lesson_id}/generate")
    client.post(f"/api/lessons/{lesson_id}/progress", json={"correct": 1, "total": 1})
    calls = len(fake_provider.prompts)

    again = client.post(f"/api/lessons/{lesson_id}/generate")
    assert again.status_code == 200
    assert len(fake_provider.prompts) == calls  # pas de nouvel appel à l'IA
    assert again.json()["completed"] is True

    fake_provider.responses.append(LESSON)
    assert client.post(f"/api/lessons/{lesson_id}/generate?force=true").status_code == 202
    forced = client.get(f"/api/lessons/{lesson_id}").json()
    assert len(fake_provider.prompts) == calls + 1
    assert forced["completed"] is False and forced["score_correct"] is None


def test_progress_total_must_match_exercise_count(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    lesson_id = course["modules"][0]["lessons"][0]["id"]
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{lesson_id}/generate")
    for total in (5, 0):  # LESSON contient un seul exercice
        response = client.post(
            f"/api/lessons/{lesson_id}/progress", json={"correct": 0, "total": total}
        )
        assert response.status_code == 422


def test_generation_locks_and_running_marks_are_released(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    lesson_id = course["modules"][0]["lessons"][0]["id"]
    fake_provider.responses.append(LESSON)
    assert client.post(f"/api/lessons/{lesson_id}/generate").status_code == 202
    assert len(jobs.locks) == 0 and not jobs.lesson_running(lesson_id) and not jobs.courses


def test_running_mark_stays_while_another_task_still_targets_the_lesson() -> None:
    """Une génération complète qui finit une leçon ne retire pas la marque d'une demande
    de l'élève encore en attente du verrou."""
    from app.courses.jobs import Jobs

    marks = Jobs()
    marks.start_lesson(7)  # demande de l'élève (route), en attente du verrou
    marks.start_lesson(7)  # génération complète en train d'écrire la leçon
    marks.end_lesson(7)  # la génération complète a fini
    assert marks.lesson_running(7)
    marks.end_lesson(7)
    assert not marks.lesson_running(7)
