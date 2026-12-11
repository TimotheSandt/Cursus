from fastapi.testclient import TestClient

from tests.conftest import LESSON, PLAN, FakeProvider


def _create(client: TestClient, fake: FakeProvider) -> dict:  # type: ignore[type-arg]
    fake.responses.append(PLAN)
    response = client.post("/api/courses", json={"topic": "électricité", "level": "debutant"})
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def test_create_course_builds_modules_and_lessons(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)

    assert course["title"] == "Les circuits électriques"
    assert course["provider"] == "fake"
    assert [m["title"] for m in course["modules"]] == ["Les bases", "La loi d'Ohm"]
    assert course["lessons_total"] == 3 and course["lessons_completed"] == 0
    assert course["next_lesson_id"] == course["modules"][0]["lessons"][0]["id"]
    assert "électricité" in fake_provider.prompts[0]


def test_invalid_ai_answer_is_retried_with_the_error(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend([{"title": "x", "description": "y", "modules": []}, PLAN])

    response = client.post("/api/courses", json={"topic": "électricité"})

    assert response.status_code == 201
    assert "invalide" in fake_provider.prompts[1]


def test_ai_failure_returns_502(client: TestClient, fake_provider: FakeProvider) -> None:
    response = client.post("/api/courses", json={"topic": "électricité"})
    assert response.status_code == 502
    assert client.get("/api/courses").json() == []


def test_generate_lesson_then_record_progress(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    first, second = (le["id"] for le in course["modules"][0]["lessons"])

    lesson = client.get(f"/api/lessons/{second}").json()
    assert lesson["blocks"] is None
    assert lesson["previous_lesson_id"] == first

    fake_provider.responses.append(LESSON)
    lesson = client.post(f"/api/lessons/{second}/generate").json()
    assert [b["type"] for b in lesson["blocks"]] == ["text", "function_plot", "quiz"]
    assert "Le courant" in fake_provider.prompts[-1]  # leçons précédentes données en contexte

    lesson = client.post(f"/api/lessons/{second}/progress", json={"correct": 1, "total": 1}).json()
    assert lesson["completed"] is True and lesson["score_correct"] == 1

    summary = client.get("/api/courses").json()[0]
    assert summary["lessons_completed"] == 1
    assert summary["next_lesson_id"] == first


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


def test_settings_lists_providers_and_saves_choice(client: TestClient) -> None:
    settings = client.get("/api/settings").json()
    assert settings["provider"] == "claude"
    configured = {p["name"]: p["configured"] for p in settings["providers"]}
    assert configured == {"claude": False, "gemini": True}

    assert client.put("/api/settings", json={"provider": "gemini"}).json()["provider"] == "gemini"
    assert client.get("/api/settings").json()["provider"] == "gemini"
    assert client.put("/api/settings", json={"provider": "autre"}).status_code == 422


def test_generate_returns_existing_lesson_unless_forced(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    lesson_id = course["modules"][0]["lessons"][0]["id"]
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{lesson_id}/generate")
    client.post(f"/api/lessons/{lesson_id}/progress", json={"correct": 1, "total": 1})
    calls = len(fake_provider.prompts)

    again = client.post(f"/api/lessons/{lesson_id}/generate").json()
    assert len(fake_provider.prompts) == calls  # pas de nouvel appel à l'IA
    assert again["completed"] is True

    fake_provider.responses.append(LESSON)
    forced = client.post(f"/api/lessons/{lesson_id}/generate?force=true").json()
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


def test_generation_locks_are_released(client: TestClient, fake_provider: FakeProvider) -> None:
    from app.courses.routes import _generation_locks

    course = _create(client, fake_provider)
    lesson_id = course["modules"][0]["lessons"][0]["id"]
    fake_provider.responses.append(LESSON)
    assert client.post(f"/api/lessons/{lesson_id}/generate").status_code == 200
    assert len(_generation_locks) == 0
