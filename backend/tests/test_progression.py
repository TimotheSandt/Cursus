"""Avancer dans l'ordre : sections validées par leur test, niveau passé par son examen une
fois le résumé express vu, niveaux suivants fermés tant que le précédent n'est pas validé."""

from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient

from tests.conftest import (
    EXAM,
    LEVEL_CONTENT,
    LEVEL_PLAN,
    OUTLINE,
    FakeProvider,
    outline,
)


def _full_course(client: TestClient, fake: FakeProvider, levels: int = 1) -> Any:
    """Cours entièrement écrit (« Tout générer »), un ou deux niveaux de LEVEL_PLAN."""
    if levels == 1:
        fake.responses.extend([OUTLINE, LEVEL_PLAN, *LEVEL_CONTENT])
        body: dict[str, Any] = {"topic": "électricité", "generate_all": True}
    else:
        fake.responses.extend(
            [outline("debutant", "intermediaire"), LEVEL_PLAN, *LEVEL_CONTENT]
            + [LEVEL_PLAN, *LEVEL_CONTENT]
        )
        body = {
            "topic": "électricité",
            "generate_all": True,
            "level": "debutant",
            "level_end": "intermediaire",
        }
    created = client.post("/api/courses", json=body).json()
    return client.get(f"/api/courses/{created['id']}").json()


def _steps(level: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Étapes du niveau par titre de section : « Les bases » = [leçon, leçon, test]."""
    return {m["title"]: m["lessons"] for m in level["modules"]}


def _locked(client: TestClient, lesson: dict[str, Any]) -> bool:
    return bool(client.get(f"/api/lessons/{lesson['id']}").json()["locked"])


def _answer(client: TestClient, lesson: dict[str, Any], correct: int, total: int) -> Any:
    return client.post(
        f"/api/lessons/{lesson['id']}/progress", json={"correct": correct, "total": total}
    )


def _level(client: TestClient, course: dict[str, Any], index: int = 0) -> Any:
    return client.get(f"/api/courses/{course['id']}").json()["levels"][index]


def test_lessons_open_one_after_the_other(client: TestClient, fake_provider: FakeProvider) -> None:
    course = _full_course(client, fake_provider)
    steps = _steps(course["levels"][0])
    first, second, test = steps["Les bases"]
    ohm_lesson, ohm_test = steps["La loi d'Ohm"]

    assert not _locked(client, first)
    assert _locked(client, second)  # leçon d'après : pas encore
    assert not _locked(client, test)  # le test de la section est ouvert dès qu'on y arrive
    assert _locked(client, ohm_lesson) and _locked(client, ohm_test)  # section d'après
    refused = _answer(client, second, 1, 1)
    assert refused.status_code == 409 and "leçon d'avant" in refused.json()["detail"]
    # Contenu caché tant que c'est fermé.
    assert client.get(f"/api/lessons/{second['id']}").json()["blocks"] is None

    assert _answer(client, first, 1, 1).status_code == 200
    assert not _locked(client, second)
    assert _locked(client, ohm_lesson)
    _answer(client, second, 1, 1)
    # Test raté : la section n'est pas validée, même ses leçons faites (70 % demandés).
    failed = _answer(client, test, 3, 5).json()
    assert failed["passed"] is False
    assert _locked(client, ohm_lesson)
    assert (
        "test de la section d'avant"
        in client.get(f"/api/lessons/{ohm_lesson['id']}").json()["lock_reason"]
    )
    # On peut refaire la section depuis sa première leçon, ou retenter le test tout de suite.
    assert failed["section_first_lesson_id"] == first["id"]
    assert _level(client, course)["next_lesson_id"] == test["id"]  # à retenter
    assert _answer(client, test, 4, 5).json()["passed"] is True
    assert not _locked(client, ohm_lesson)
    # Rejouer un test réussi puis le rater ne dévalide rien : le meilleur score est gardé.
    again = _answer(client, test, 1, 5).json()
    assert again["passed"] is True and again["score_correct"] == 4
    assert not _locked(client, ohm_lesson)


def test_passing_a_section_test_validates_the_section(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _full_course(client, fake_provider)
    steps = _steps(course["levels"][0])
    first, second, test = steps["Les bases"]
    ohm_lesson = steps["La loi d'Ohm"][0]

    # Raté sans avoir fait les leçons : la section n'est pas validée.
    _answer(client, test, 2, 5)
    assert _locked(client, ohm_lesson) and _locked(client, second)
    # Réussi (70 %) : la section est validée, ses leçons s'ouvrent pour les relire.
    assert _answer(client, test, 4, 5).status_code == 200
    assert not _locked(client, ohm_lesson) and not _locked(client, second)
    level = _level(client, course)
    # Le chemin continue après la section validée, sans repasser par ses leçons.
    assert level["next_lesson_id"] == ohm_lesson["id"]
    assert not _locked(client, first)


def test_level_exam_after_seeing_the_recap_skips_the_level(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _full_course(client, fake_provider, levels=2)
    first_level, second_level = course["levels"]
    exam = {"id": first_level["exam_lesson_id"]}
    recap = {"id": first_level["recap_lesson_id"]}
    later = _steps(second_level)["Les bases"][0]

    shown = client.get(f"/api/lessons/{exam['id']}").json()
    assert shown["locked"] is True and shown["blocks"] is None
    assert "résumé express" in shown["lock_reason"]
    assert _locked(client, later)  # niveau d'après : fermé
    assert "niveau d'avant" in client.get(f"/api/lessons/{later['id']}").json()["lock_reason"]
    assert _locked(client, {"id": second_level["recap_lesson_id"]})

    # Sauter les parties : il faut au moins voir le résumé express ; il ouvre l'examen.
    assert client.get(f"/api/lessons/{recap['id']}").json()["blocks"]
    assert _locked(client, exam)  # un simple chargement (préchargement) ne compte pas
    assert client.post(f"/api/lessons/{recap['id']}/seen").status_code == 204  # affiché
    assert not _locked(client, exam)
    total = len(EXAM["blocks"]) - 1
    assert _answer(client, exam, 6, total).status_code == 200  # raté : rien ne change
    assert _locked(client, later)

    done = _answer(client, exam, total, total).json()
    assert done["passed"] is True
    # Niveau validé : le suivant s'ouvre, et tout le niveau passé reste ouvert à la relecture.
    assert _level(client, course)["validated_by"] == "exam"
    assert not _locked(client, later)
    assert not any(_locked(client, le) for le in _steps(first_level)["La loi d'Ohm"])
    assert client.get(f"/api/courses/{course['id']}").json()["next_lesson_id"] == later["id"]


def test_recap_seen_by_someone_else_does_not_open_my_exam(
    client: TestClient,
    fake_provider: FakeProvider,
    new_client: Callable[[str], TestClient],
) -> None:
    course = _full_course(client, fake_provider)
    level = course["levels"][0]
    token = client.post(f"/api/courses/{course['id']}/sharing/link").json()["link_token"]
    reader = new_client("lecteur@example.com")
    reader.post(f"/api/shared/{token}")

    assert reader.post(f"/api/lessons/{level['recap_lesson_id']}/seen").status_code == 204
    assert not _locked(reader, {"id": level["exam_lesson_id"]})
    # Chacun sa progression : l'auteur n'a pas vu le résumé, son examen reste fermé.
    assert _locked(client, {"id": level["exam_lesson_id"]})
    # Un compte sans accès ne marque rien : 404.
    stranger = new_client("inconnu@example.com")
    assert stranger.post(f"/api/lessons/{level['recap_lesson_id']}/seen").status_code == 404
    # Seul un résumé express se marque comme vu.
    assert client.post(f"/api/lessons/{level['exam_lesson_id']}/seen").status_code == 422


def test_author_can_publish_with_a_failed_exam(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    """Q9 : pour publier, l'auteur fait chaque étape, sans obligation de réussite."""
    course = _full_course(client, fake_provider)
    level = course["levels"][0]
    for module in level["modules"]:
        for le in module["lessons"]:
            if le["kind"] in ("lesson", "test"):
                total = 5 if le["kind"] == "test" else 1
                assert _answer(client, le, total, total).status_code == 200
    exam = {"id": level["exam_lesson_id"]}
    assert _answer(client, exam, 0, len(EXAM["blocks"]) - 1).json()["passed"] is False
    after = client.get(f"/api/courses/{course['id']}").json()
    assert after["author_steps_left"] == 0
