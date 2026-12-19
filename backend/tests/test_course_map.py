"""CRS-11 : chaque module sait ce que contiennent les autres, pour ne pas se répéter."""

from fastapi.testclient import TestClient

from app.courses import context
from tests.conftest import LESSON, LEVEL_PLAN, FakeProvider, outline

OTHER_PLAN = {
    "modules": [
        {
            "title": "Les circuits",
            "objectives": ["Monter un circuit"],
            "lessons": [{"title": "En série", "summary": "Une seule boucle."}],
        }
    ]
}


def _course(client: TestClient, fake: FakeProvider) -> dict:  # type: ignore[type-arg]
    fake.responses.extend([outline("debutant", "intermediaire"), LEVEL_PLAN, OTHER_PLAN])
    created = client.post(
        "/api/courses",
        json={"topic": "électricité", "level": "debutant", "level_end": "intermediaire"},
    ).json()
    return client.get(f"/api/courses/{created['id']}").json()  # type: ignore[no-any-return]


def _lesson_id(level: dict, title: str) -> int:  # type: ignore[type-arg]
    return int(
        next(le["id"] for m in level["modules"] for le in m["lessons"] if le["title"] == title)
    )


def test_level_plan_knows_modules_already_planned_elsewhere(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    _course(client, fake_provider)
    first_plan, second_plan = fake_provider.prompts[1], fake_provider.prompts[2]
    # Le 1er niveau planifié n'a rien d'autre à voir que les notions des étapes.
    assert "<carte_du_cours>" not in first_plan
    # Le 2e connaît les modules et leçons du 1er, et la règle sur les répétitions.
    assert "<carte_du_cours>" in second_plan
    assert "Module « La loi d'Ohm »" in second_plan and "Le courant : Des charges" in second_plan
    assert "sans en abuser" in second_plan


def test_lesson_knows_other_modules_and_written_lessons(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course(client, fake_provider)
    first, second = course["levels"]
    fake_provider.responses.extend([LESSON, LESSON])
    client.post(f"/api/lessons/{_lesson_id(first, 'Le courant')}/generate")
    client.post(f"/api/lessons/{_lesson_id(first, 'U = RI')}/generate")
    prompt = fake_provider.prompts[-1]

    # Modules de ce niveau (avant et après), leçon à écrire repérée.
    assert "Module « Les bases »" in prompt
    assert "Module « La loi d'Ohm » (celui de cette leçon)" in prompt
    assert "U = RI : Relier tension et courant. ← la leçon à écrire" in prompt
    # Leçon pas encore écrite : son résumé, sans contenu ; leçon écrite : l'essentiel.
    assert "La tension : Une différence de potentiel." in prompt
    assert "· Pourquoi une ampoule s'allume-t-elle ?" in prompt
    # Les autres niveaux, et la règle : rappel bref permis, mais sans en abuser.
    assert "Autres étapes du cours" in prompt and "Module « Les circuits »" in prompt
    assert "En série" in prompt
    assert context.REPETITION_RULES in prompt
    # Le niveau suivant connaît ce qui a été écrit dans le premier.
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{_lesson_id(second, 'En série')}/generate")
    assert "· Pourquoi une ampoule" in fake_provider.prompts[-1]


def test_points_and_limits() -> None:
    long = "Mot " * 100 + "."
    assert context._first_sentence("## Titre **gras**. Suite.") == "Titre gras."
    assert context._first_sentence(long).endswith("…")
    assert len(context._first_sentence(long)) == context.POINT_CHARS
    assert context._safe("<b>") == "‹b›"
