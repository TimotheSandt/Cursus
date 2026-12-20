from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.courses.jobs import jobs
from app.models import Course
from tests.conftest import (
    EXAM,
    LESSON,
    LEVEL_CONTENT,
    LEVEL_PLAN,
    OUTLINE,
    PLAN,
    RECAP,
    TEST,
    FakeProvider,
    outline,
)


def _create(client: TestClient, fake: FakeProvider, **body: object) -> dict:  # type: ignore[type-arg]
    """Crée un cours ; le plan est généré en arrière-plan (fini quand TestClient rend la main)."""
    fake.responses.extend(PLAN)
    response = client.post("/api/courses", json={"topic": "électricité", **body})
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "planning"
    course = client.get(f"/api/courses/{response.json()['id']}").json()
    assert course["status"] == "ready", course
    return course  # type: ignore[no-any-return]


def _lessons(course: dict, kind: str | None = None) -> list[dict]:  # type: ignore[type-arg]
    return [
        le
        for lv in course["levels"]
        for m in lv["modules"]
        for le in m["lessons"]
        if kind is None or le["kind"] == kind
    ]


def test_create_course_builds_levels_with_recap_modules_tests_and_exam(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)

    assert course["title"] == "Les circuits électriques"
    assert course["provider"] == "fake"
    [level] = course["levels"]
    assert (level["title"], level["level"], level["status"]) == (
        "Premiers circuits", "debutant", "ready",
    )  # fmt: skip
    assert level["notions"] == ["courant", "tension", "loi d'Ohm"]
    assert [(m["kind"], m["title"]) for m in level["modules"]] == [
        ("recap", "Résumé express"),
        ("module", "Les bases"),
        ("module", "La loi d'Ohm"),
        ("exam", "Examen du niveau"),
    ]
    assert [le["kind"] for le in _lessons(course)] == [
        "recap", "lesson", "lesson", "test", "lesson", "test", "exam",
    ]  # fmt: skip
    assert _lessons(course, "test")[0]["title"] == "Test : Les bases"
    assert course["lessons_total"] == 7 and course["lessons_completed"] == 0
    assert (course["levels_total"], course["levels_validated"]) == (1, 0)
    # On commence par la première leçon (le résumé express est à part).
    first = level["modules"][1]["lessons"][0]["id"]
    assert course["next_lesson_id"] == level["next_lesson_id"] == first
    assert level["recap_lesson_id"] == _lessons(course, "recap")[0]["id"]
    assert level["exam_lesson_id"] == _lessons(course, "exam")[0]["id"]
    assert course["level"] == course["level_end"] == "debutant"
    assert _lessons(course, "exam")[0]["locked"] is True
    assert "électricité" in fake_provider.prompts[0]
    assert "Premiers circuits" in fake_provider.prompts[1]  # plan du niveau


def test_levels_cover_the_range_with_intermediate_steps(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    steps = outline("debutant", "intermediaire", "intermediaire", "avance")
    fake_provider.responses.extend([steps, *[LEVEL_PLAN] * 4])
    created = client.post(
        "/api/courses", json={"topic": "électricité", "level": "debutant", "level_end": "avance"}
    ).json()
    course = client.get(f"/api/courses/{created['id']}").json()

    assert (course["level"], course["level_end"]) == ("debutant", "avance")
    assert "de « debutant » à « avance »" in fake_provider.prompts[0]
    assert [lv["level"] for lv in course["levels"]] == [
        "debutant", "intermediaire", "intermediaire", "avance",
    ]  # fmt: skip
    assert all(lv["status"] == "ready" for lv in course["levels"])
    # Chaque plan de niveau connaît les autres étapes, pour ne pas les refaire.
    second = fake_provider.prompts[2]
    assert "Étape à planifier : 2 sur 4" in second and "Autres étapes" in second
    assert "bien séparés" in second
    # Chaque niveau est complet : son résumé express et son examen.
    assert all(lv["recap_lesson_id"] and lv["exam_lesson_id"] for lv in course["levels"])


def test_outline_outside_the_range_is_refused_then_retried(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend([outline("debutant", "expert"), outline("expert"), LEVEL_PLAN])
    created = client.post("/api/courses", json={"topic": "électricité", "level": "expert"}).json()
    course = client.get(f"/api/courses/{created['id']}").json()
    assert course["status"] == "ready" and course["level_end"] == "expert"
    assert "hors de la plage" in fake_provider.prompts[1]
    assert "subtilités" in fake_provider.prompts[0]

    response = client.post(
        "/api/courses", json={"topic": "x y", "level": "avance", "level_end": "debutant"}
    )
    assert response.status_code == 422


def test_invalid_ai_answer_is_retried_with_the_error(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend([{"title": "x", "description": "y", "levels": []}, *PLAN])

    created = client.post("/api/courses", json={"topic": "électricité"}).json()

    assert client.get(f"/api/courses/{created['id']}").json()["status"] == "ready"
    assert "invalide" in fake_provider.prompts[1]


def test_level_plan_failure_is_shown_and_retried_from_the_level(
    client: TestClient, fake_provider: FakeProvider, caplog: pytest.LogCaptureFixture
) -> None:
    fake_provider.responses.append(OUTLINE)  # puis plus de réponse : le plan du niveau échoue
    created = client.post("/api/courses", json={"topic": "électricité"}).json()
    course = client.get(f"/api/courses/{created['id']}").json()
    [level] = course["levels"]
    assert course["status"] == "ready" and level["status"] == "failed" and level["error"]
    assert level["modules"] == []
    assert "Échec IA (plan du niveau" in caplog.text

    fake_provider.responses.extend([LEVEL_PLAN, *LEVEL_CONTENT])
    url = f"/api/courses/{course['id']}/levels/{level['id']}/generate"
    assert client.post(url).status_code == 202
    level = client.get(f"/api/courses/{course['id']}").json()["levels"][0]
    assert level["status"] == "ready" and level["error"] is None
    assert level["lessons_generated"] == level["lessons_total"] == 7


def test_plan_failure_is_logged_shown_and_can_be_retried(
    client: TestClient, fake_provider: FakeProvider, caplog: pytest.LogCaptureFixture
) -> None:
    created = client.post("/api/courses", json={"topic": "électricité"})
    assert created.status_code == 201  # réponse immédiate : rien à couper pour Cloudflare
    course = client.get(f"/api/courses/{created.json()['id']}").json()

    assert course["status"] == "failed"
    assert course["error"]  # la cause est montrée à l'utilisateur
    assert "Échec IA (création de cours" in caplog.text

    fake_provider.responses.extend(PLAN)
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
    first, second, test = (le["id"] for le in course["levels"][0]["modules"][1]["lessons"])
    # La 2e leçon reste fermée (contenu caché) tant que la 1re n'est pas faite.
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{first}/generate")
    locked = client.get(f"/api/lessons/{second}").json()
    assert locked["locked"] is True
    assert "leçon d'avant" in locked["lock_reason"]
    assert (
        client.post(f"/api/lessons/{second}/progress", json={"correct": 1, "total": 1}).status_code
        == 409
    )
    client.post(f"/api/lessons/{first}/progress", json={"correct": 1, "total": 1})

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
    assert summary["lessons_completed"] == 2 and summary["lessons_generated"] == 2
    assert summary["next_lesson_id"] == test


def test_lesson_failure_is_kept_on_the_lesson(
    client: TestClient, fake_provider: FakeProvider, caplog: pytest.LogCaptureFixture
) -> None:
    course = _create(client, fake_provider)
    lesson_id = course["levels"][0]["modules"][1]["lessons"][0]["id"]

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
    lesson_id = course["levels"][0]["modules"][1]["lessons"][0]["id"]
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
    fake_provider.responses.extend([*PLAN, *LEVEL_CONTENT])
    created = client.post("/api/courses", json={"topic": "électricité", "generate_all": True})
    course = client.get(f"/api/courses/{created.json()['id']}").json()

    assert course["full_generation"] is True and course["generating"] is False
    assert course["lessons_generated"] == course["lessons_total"] == 7
    assert "résumé express" in fake_provider.prompts[2]
    assert (
        "Test : " not in fake_provider.prompts[5]
        and "test de fin de module" in (fake_provider.prompts[5])
    )
    assert "examen de ce niveau" in fake_provider.prompts[8]
    assert len(jobs.locks) == 0 and not jobs.levels


def test_full_generation_stops_on_error_and_resumes(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend([*PLAN, RECAP, LESSON])  # puis plus de réponse : erreur
    created = client.post("/api/courses", json={"topic": "électricité", "generate_all": True})
    course = client.get(f"/api/courses/{created.json()['id']}").json()
    assert course["lessons_generated"] == 2
    assert course["error"].startswith("La tension : ")

    fake_provider.responses.extend([LESSON, TEST, LESSON, TEST, EXAM])
    assert client.post(f"/api/courses/{course['id']}/generate").status_code == 202
    course = client.get(f"/api/courses/{course['id']}").json()
    assert course["lessons_generated"] == 7 and course["error"] is None


def _two_levels(client: TestClient, fake: FakeProvider) -> dict:  # type: ignore[type-arg]
    fake.responses.extend([outline("debutant", "intermediaire"), LEVEL_PLAN, LEVEL_PLAN])
    created = client.post(
        "/api/courses",
        json={"topic": "électricité", "level": "debutant", "level_end": "intermediaire"},
    ).json()
    return client.get(f"/api/courses/{created['id']}").json()  # type: ignore[no-any-return]


def test_full_generation_error_marks_unplanned_levels_honestly(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend([outline("debutant", "intermediaire"), LEVEL_PLAN, RECAP])
    created = client.post(
        "/api/courses",
        json={
            "topic": "électricité",
            "level": "debutant",
            "level_end": "intermediaire",
            "generate_all": True,
        },
    ).json()
    course = client.get(f"/api/courses/{created['id']}").json()
    second = course["levels"][1]
    assert course["error"].startswith("Le courant : ")
    assert second["status"] == "failed" and "pas encore écrit" in second["error"]
    assert "redémarrage" not in second["error"]

    fake_provider.responses.extend([*LEVEL_CONTENT[1:], LEVEL_PLAN, *LEVEL_CONTENT])
    client.post(f"/api/courses/{course['id']}/generate")
    course = client.get(f"/api/courses/{course['id']}").json()
    assert course["error"] is None and all(lv["status"] == "ready" for lv in course["levels"])
    assert course["lessons_generated"] == course["lessons_total"] == 14


def test_generate_one_level_only(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _two_levels(client, fake_provider)
    first, second = course["levels"]
    assert first["lessons_generated"] == second["lessons_generated"] == 0

    fake_provider.responses.extend(LEVEL_CONTENT)
    url = f"/api/courses/{course['id']}/levels/{second['id']}/generate"
    assert client.post(url).status_code == 202
    course = client.get(f"/api/courses/{course['id']}").json()
    first, second = course["levels"]
    assert first["lessons_generated"] == 0
    assert second["lessons_generated"] == second["lessons_total"] == 7
    assert not second["generating"] and course["error"] is None
    # Leçons déjà vues : celles du niveau seulement (les niveaux sont séparés).
    assert "Étape intermediaire" in fake_provider.prompts[-6]

    other_level = f"/api/courses/{course['id']}/levels/999999/generate"
    assert client.post(other_level).status_code == 404
    jobs.courses.add(course["id"])
    assert client.post(url).status_code == 409
    jobs.courses.discard(course["id"])
    # Un autre compte ne voit pas le cours.
    assert new_client("autre@example.com").post(url).status_code == 404


def test_recap_is_a_quick_lesson_then_the_exam_validates_the_level(
    client: TestClient, fake_provider: FakeProvider, session_factory: sessionmaker[Session]
) -> None:
    course = _two_levels(client, fake_provider)
    first, second = course["levels"]
    recap_id = first["recap_lesson_id"]
    fake_provider.responses.append(RECAP)
    client.post(f"/api/lessons/{recap_id}/generate")
    recap = client.get(f"/api/lessons/{recap_id}").json()
    assert recap["kind"] == "recap" and recap["locked"] is False
    assert recap["blocks"][-1]["type"] == "text"  # la fiche de rappel, juste avant l'examen
    assert (recap["level_id"], recap["level"]) == (first["id"], "debutant")
    assert recap["previous_lesson_id"] is None
    # Après le résumé express : l'examen du niveau, directement.
    assert recap["next_lesson_id"] == first["exam_lesson_id"]

    # Le résumé ne se réussit pas : même parfait, il ne valide pas le niveau.
    done = client.post(f"/api/lessons/{recap_id}/progress", json={"correct": 4, "total": 4})
    assert done.json()["passed"] is None and done.json()["completed"] is True
    course = client.get(f"/api/courses/{course['id']}").json()
    assert course["levels_validated"] == 0

    fake_provider.responses.append(EXAM)
    exam_id = first["exam_lesson_id"]
    client.post(f"/api/lessons/{exam_id}/generate")
    client.post(f"/api/lessons/{exam_id}/progress", json={"correct": 10, "total": 10})
    course = client.get(f"/api/courses/{course['id']}").json()
    first, second = course["levels"]
    assert first["validated_by"] == "exam" and second["validated"] is False
    # Le niveau validé est sauté : on reprend au début du niveau suivant.
    assert course["next_lesson_id"] == second["modules"][1]["lessons"][0]["id"]


def test_level_validated_by_an_old_recap_stays_validated(
    client: TestClient, fake_provider: FakeProvider, session_factory: sessionmaker[Session]
) -> None:
    """Un résumé express réussi avant le changement (migration d8b3f6a2c9e4) reste acquis,
    jusqu'à ce qu'on le refasse."""
    from app.models import LessonProgress

    course = _two_levels(client, fake_provider)
    first = course["levels"][0]
    recap_id = first["recap_lesson_id"]
    with session_factory() as session:
        session.add(
            LessonProgress(
                user_id=1, lesson_id=recap_id, score_correct=3, score_total=4, validates_level=True
            )
        )
        session.commit()
    level = client.get(f"/api/courses/{course['id']}").json()["levels"][0]
    assert level["validated_by"] == "recap"

    fake_provider.responses.append(RECAP)
    client.post(f"/api/lessons/{recap_id}/generate", params={"force": True})
    # Refait, même moins bien (2/4 au lieu de 3/4) : l'acquis de l'ancien résumé tombe.
    client.post(f"/api/lessons/{recap_id}/progress", json={"correct": 2, "total": 4})
    level = client.get(f"/api/courses/{course['id']}").json()["levels"][0]
    assert level["validated"] is False


def test_level_exam_opens_when_its_own_level_is_done(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _two_levels(client, fake_provider)
    first, second = course["levels"]
    fake_provider.responses.extend(LEVEL_CONTENT)
    client.post(f"/api/courses/{course['id']}/levels/{first['id']}/generate")
    course = client.get(f"/api/courses/{course['id']}").json()
    first = course["levels"][0]
    for module in first["modules"]:
        for lesson in module["lessons"]:
            if lesson["kind"] in ("lesson", "test"):
                total = 1 if lesson["kind"] == "lesson" else 5
                client.post(
                    f"/api/lessons/{lesson['id']}/progress", json={"correct": total, "total": total}
                )
    # Le niveau 2 n'est pas commencé : l'examen du niveau 1 s'ouvre quand même.
    exam = client.get(f"/api/lessons/{first['exam_lesson_id']}").json()
    assert exam["locked"] is False and exam["level_title"] == "Étape debutant"
    client.post(f"/api/lessons/{exam['id']}/progress", json={"correct": 7, "total": 10})
    first = client.get(f"/api/courses/{course['id']}").json()["levels"][0]
    assert first["validated_by"] == "exam"
    second_exam = client.get(f"/api/lessons/{second['exam_lesson_id']}").json()
    assert second_exam["locked"] is True


def test_tests_are_scored_and_exam_opens_when_everything_is_done(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend([*PLAN, *LEVEL_CONTENT])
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

    # Un test raté ne valide rien, même toutes les leçons faites : l'examen reste fermé.
    assert client.get(f"/api/lessons/{exam_id}").json()["locked"] is True
    client.post(f"/api/lessons/{second_test}/progress", json={"correct": 4, "total": 5})
    exam = client.get(f"/api/lessons/{exam_id}").json()
    assert exam["locked"] is False and len(exam["blocks"]) == 11


def test_progress_rejects_more_correct_than_total(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    lesson_id = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    response = client.post(f"/api/lessons/{lesson_id}/progress", json={"correct": 2, "total": 1})
    assert response.status_code == 422


def test_progress_requires_a_generated_lesson(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    lesson_id = course["levels"][0]["modules"][1]["lessons"][0]["id"]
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
    lesson_id = course["levels"][0]["modules"][1]["lessons"][0]["id"]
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
    # Scores gardés malgré la réécriture (décision de Timothe, 2026-12-18).
    assert forced["completed"] is True and forced["score_correct"] == 1


def test_progress_total_must_match_exercise_count(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    lesson_id = course["levels"][0]["modules"][1]["lessons"][0]["id"]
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
    lesson_id = course["levels"][0]["modules"][1]["lessons"][0]["id"]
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


def test_lesson_lists_the_steps_of_its_module(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    """UI-19 : la leçon donne les étapes de son module, pour l'avancement affiché en haut."""
    course = _create(client, fake_provider)
    module = course["levels"][0]["modules"][1]
    first, second, test = (le["id"] for le in module["lessons"])

    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{first}/generate")
    client.post(f"/api/lessons/{first}/progress", json={"correct": 1, "total": 1})

    steps = client.get(f"/api/lessons/{second}").json()["module_steps"]
    assert [s["id"] for s in steps] == [first, second, test]
    assert [s["kind"] for s in steps] == ["lesson", "lesson", "test"]
    assert [s["completed"] for s in steps] == [True, False, False]
