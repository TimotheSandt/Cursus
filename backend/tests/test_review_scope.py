"""Relecture d'un niveau entier (ou d'une section, ou du cours entier) une fois tout écrit,
et génération par section ou par niveau (AIP-15, AIP-16)."""

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.ai.roles import AISet
from app.ai.routes import get_ai
from app.courses import review, service
from app.main import app
from app.models import Course
from tests.conftest import LESSON, LEVEL_CONTENT, LEVEL_PLAN, PLAN, FakeProvider, outline


class Named(FakeProvider):
    def __init__(self, label: str, responses: list[Any] | None = None) -> None:
        super().__init__(responses)
        self.label = label


@pytest.fixture
def use_ai() -> Iterator[Callable[[AISet], None]]:
    def use(ai: AISet) -> None:
        app.dependency_overrides[get_ai] = lambda: ai

    yield use
    app.dependency_overrides.pop(get_ai, None)


def verdict(number: int, value: str = "bon") -> dict[str, Any]:
    return {
        "lesson": number,
        "verdict": value,
        "summary": f"Avis sur L{number}.",
        "issues": []
        if value == "bon"
        else [{"severity": "moyen", "block": 1, "problem": f"Souci en L{number}.", "fix": "…"}],
        "suggestions": [],
        "exercise_ideas": [],
    }


def scope_review(*items: dict[str, Any]) -> dict[str, Any]:
    return {"overview": "Progression régulière, une répétition.", "lessons": list(items)}


def _course(client: TestClient, **body: Any) -> dict[str, Any]:
    created = client.post("/api/courses", json={"topic": "électricité", **body})
    assert created.status_code == 201, created.text
    data: dict[str, Any] = client.get(f"/api/courses/{created.json()['id']}").json()
    return data


def _level_lessons(level: dict[str, Any]) -> list[dict[str, Any]]:
    return [le for m in level["modules"] for le in m["lessons"]]


@pytest.fixture
def all_lessons(session_factory: sessionmaker[Session]) -> Callable[[int], list[dict[str, Any]]]:
    """Leçons du cours telles qu'en base, dans l'ordre (la lecture par l'API masque les
    étapes pas encore ouvertes)."""

    def read(course_id: int) -> list[dict[str, Any]]:
        with session_factory() as session:
            course = session.get(Course, course_id)
            assert course is not None
            return [
                {
                    "id": le.id,
                    "module_id": le.module_id,
                    "title": le.title,
                    "blocks": le.blocks,
                    "generation_error": le.generation_error,
                    "review": le.review,
                    "reviewed_by": le.reviewed_by,
                    "review_error": le.review_error,
                    "review_rewrites": le.review_rewrites,
                }
                for le in service.ordered_lessons(course)
            ]

    return read


def test_level_is_reviewed_once_entirely_written(
    client: TestClient,
    use_ai: Callable[[AISet], None],
    all_lessons: Callable[[int], list[dict[str, Any]]],
) -> None:
    main = Named("Principale · m", [*PLAN])
    reviewer = Named("Revue · r", [scope_review(*(verdict(n) for n in range(1, 8)))])
    use_ai(AISet(main=main, review=reviewer, review_auto=True))  # portée par défaut : niveau
    course = _course(client)
    level = course["levels"][0]
    lessons = _level_lessons(level)
    # Une leçon écrite seule : le niveau n'est pas fini, pas de relecture.
    main.responses.append(LESSON)
    client.post(f"/api/lessons/{lessons[1]['id']}/generate")
    assert not reviewer.prompts
    # Le reste du niveau : une seule relecture, qui lit les 7 étapes.
    rest = [c for i, c in enumerate(LEVEL_CONTENT) if i != 1]
    main.responses += rest
    client.post(f"/api/courses/{course['id']}/levels/{level['id']}/generate")
    assert not main.responses
    assert len(reviewer.prompts) == 1
    prompt = reviewer.prompts[0]
    assert prompt.count("— À RELIRE") == 7 and "Relis le niveau « Premiers circuits »" in prompt
    assert "=== L7 · Examen du niveau" in prompt
    got = all_lessons(course["id"])
    assert all(le["review"]["verdict"] == "bon" for le in got)
    assert got[0]["review"]["overview"] == "Progression régulière, une répétition."
    assert got[0]["reviewed_by"] == "Revue · r"


def test_level_review_sends_lessons_back_to_writer_then_rereads_only_them(
    client: TestClient,
    use_ai: Callable[[AISet], None],
    all_lessons: Callable[[int], list[dict[str, Any]]],
) -> None:
    main = Named("Principale · m", [*PLAN, *LEVEL_CONTENT])
    first = scope_review(*(verdict(n, "a_ameliorer" if n == 2 else "bon") for n in range(1, 8)))
    reviewer = Named("Revue · r", [first, scope_review(verdict(2))])
    use_ai(AISet(main=main, review=reviewer, review_auto=True, review_iterations=2))
    course = _course(client)
    level = course["levels"][0]
    main.responses.append(LESSON)  # réécriture de L2 seulement
    client.post(f"/api/courses/{course['id']}/levels/{level['id']}/generate")
    assert not main.responses and not reviewer.responses
    rewrite = main.prompts[-1]
    assert "Souci en L2." in rewrite and "Avis sur l'ensemble relu" in rewrite
    # Deuxième lecture : tout le niveau en contexte, seule L2 à juger.
    second = reviewer.prompts[1]
    assert second.count("— À RELIRE") == 1 and second.count("— contexte") == 6
    assert "=== L2 · Leçon « Le courant » (section « Les bases »" in second
    got = all_lessons(course["id"])
    assert got[1]["review_rewrites"] == 1 and got[1]["review"]["verdict"] == "bon"
    assert [le["review_rewrites"] for le in got].count(0) == 6


def test_forgotten_lesson_is_flagged_and_reviewed_next_time(
    client: TestClient,
    use_ai: Callable[[AISet], None],
    all_lessons: Callable[[int], list[dict[str, Any]]],
) -> None:
    main = Named("Principale · m", [*PLAN, *LEVEL_CONTENT])
    # Avis inventé (L9), en double (L1) ou oublié (L5).
    kept = [verdict(n) for n in (1, 2, 3, 4, 6, 7)]
    reviewer = Named("Revue · r", [scope_review(*kept, verdict(9), verdict(1, "a_reecrire"))])
    use_ai(AISet(main=main, review=reviewer, review_auto=True))
    course = _course(client)
    level = course["levels"][0]
    client.post(f"/api/courses/{course['id']}/levels/{level['id']}/generate")
    got = all_lessons(course["id"])
    assert got[0]["review"]["verdict"] == "bon"
    assert got[4]["review"] is None and "pas rendu d'avis" in got[4]["review_error"]
    # La leçon oubliée, réécrite : relue à nouveau, seule (le reste l'est déjà).
    reviewer.responses.append(scope_review(verdict(5)))
    main.responses.append(LESSON)
    client.post(f"/api/lessons/{got[4]['id']}/generate", params={"force": True})
    assert len(reviewer.prompts) == 2 and reviewer.prompts[-1].count("— À RELIRE") == 1
    assert all_lessons(course["id"])[4]["review"]["verdict"] == "bon"


def test_lesson_written_during_a_review_gets_an_extra_round(
    client: TestClient,
    use_ai: Callable[[AISet], None],
    all_lessons: Callable[[int], list[dict[str, Any]]],
    session_factory: sessionmaker[Session],
) -> None:
    from app.courses import jobs
    from app.models import Lesson

    main = Named("Principale · m", [*PLAN, *LEVEL_CONTENT])
    ai_box: list[AISet] = []

    class Reviewer(Named):
        async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
            if not self.prompts:
                # Pendant la 1re relecture, une autre tâche finit d'écrire une leçon du
                # niveau : la relecture en cours ne doit pas l'oublier.
                with session_factory() as other:
                    lesson = other.get(Lesson, ids[2])
                    assert lesson is not None
                    await jobs._review_written(other, ai_box[0], lesson, 1)
            return await super().complete_json(system, prompt, schema)

    # 1re relecture : avis sur toutes les étapes sauf L3 (écrite pendant la relecture).
    first = scope_review(*(verdict(n) for n in (1, 2, 4, 5, 6, 7)))
    reviewer = Reviewer("Revue · r", [first, scope_review(verdict(3))])
    ai_box.append(AISet(main=main, review=reviewer, review_auto=True))
    use_ai(ai_box[0])
    course = _course(client)
    level = course["levels"][0]
    ids = [le["id"] for le in _level_lessons(level)]
    client.post(f"/api/courses/{course['id']}/levels/{level['id']}/generate")
    assert len(reviewer.prompts) == 2 and reviewer.prompts[1].count("— À RELIRE") == 1
    assert all(le["review"]["verdict"] == "bon" for le in all_lessons(course["id"]))
    assert not jobs.jobs.scopes and not jobs.jobs.scopes_again


def test_review_failure_is_noted_on_each_lesson(
    client: TestClient,
    use_ai: Callable[[AISet], None],
    all_lessons: Callable[[int], list[dict[str, Any]]],
) -> None:
    main = Named("Principale · m", [*PLAN, *LEVEL_CONTENT])
    use_ai(AISet(main=main, review=Named("Revue · r", []), review_auto=True))
    course = _course(client)
    level = course["levels"][0]
    client.post(f"/api/courses/{course['id']}/levels/{level['id']}/generate")
    got = all_lessons(course["id"])
    assert all(le["blocks"] is not None and le["generation_error"] is None for le in got)
    assert all(le["review_error"] == "plus de réponse préparée" for le in got)


def test_section_scope_and_generation_by_section(
    client: TestClient,
    use_ai: Callable[[AISet], None],
    all_lessons: Callable[[int], list[dict[str, Any]]],
) -> None:
    main = Named("Principale · m", [*PLAN])
    reviewer = Named("Revue · r", [scope_review(verdict(1), verdict(2), verdict(3))])
    use_ai(
        AISet(
            main=main,
            review=reviewer,
            review_auto=True,
            review_scope="section",
            generation_unit="section",
        )
    )
    course = _course(client)
    level = course["levels"][0]
    bases = next(m for m in level["modules"] if m["title"] == "Les bases")
    # Ouvrir la 1re leçon écrit toute la section : 2 leçons et son test.
    main.responses += [LESSON, LESSON, LEVEL_CONTENT[3]]
    client.post(f"/api/lessons/{bases['lessons'][0]['id']}/generate")
    assert not main.responses
    assert len(reviewer.prompts) == 1
    assert "la section « Les bases »" in reviewer.prompts[0]
    assert reviewer.prompts[0].count("— À RELIRE") == 3
    other = [le for le in all_lessons(course["id"]) if le["module_id"] != bases["id"]]
    assert all(le["blocks"] is None for le in other)


def test_generation_by_level_writes_the_whole_level_then_reviews_it(
    client: TestClient,
    use_ai: Callable[[AISet], None],
    all_lessons: Callable[[int], list[dict[str, Any]]],
) -> None:
    main = Named("Principale · m", [*PLAN])
    reviewer = Named("Revue · r", [scope_review(*(verdict(n) for n in range(1, 8)))])
    use_ai(AISet(main=main, review=reviewer, review_auto=True, generation_unit="niveau"))
    course = _course(client)
    lessons = _level_lessons(course["levels"][0])
    # La leçon demandée d'abord, puis le reste du niveau dans l'ordre.
    order = [1, 0, 2, 3, 4, 5, 6]
    main.responses += [LEVEL_CONTENT[i] for i in order]
    client.post(f"/api/lessons/{lessons[1]['id']}/generate")
    assert not main.responses
    got = all_lessons(course["id"])
    assert all(le["blocks"] is not None for le in got)
    assert len(reviewer.prompts) == 1
    # Réécrire une leçon ne régénère pas le reste.
    main.responses.append(LESSON)
    reviewer.responses.append(scope_review(verdict(2)))
    client.post(f"/api/lessons/{lessons[1]['id']}/generate", params={"force": True})
    assert not main.responses and len(main.prompts) == 2 + 7 + 1


def test_course_scope_waits_for_every_level(
    client: TestClient,
    use_ai: Callable[[AISet], None],
    all_lessons: Callable[[int], list[dict[str, Any]]],
) -> None:
    main = Named("Principale · m", [outline("debutant", "intermediaire"), LEVEL_PLAN, LEVEL_PLAN])
    reviewer = Named("Revue · r", [])
    use_ai(AISet(main=main, review=reviewer, review_auto=True, review_scope="cours"))
    course = _course(client, level="debutant", level_end="intermediaire")
    first, second = course["levels"]
    main.responses += LEVEL_CONTENT
    client.post(f"/api/courses/{course['id']}/levels/{first['id']}/generate")
    assert not reviewer.prompts
    # 14 étapes : deux appels (au plus 8 leçons à juger par appel).
    reviewer.responses += [
        scope_review(*(verdict(n) for n in range(1, 9))),
        scope_review(*(verdict(n) for n in range(9, 15))),
    ]
    main.responses += LEVEL_CONTENT
    client.post(f"/api/courses/{course['id']}/levels/{second['id']}/generate")
    assert len(reviewer.prompts) == 2
    assert all("le cours entier" in p for p in reviewer.prompts)
    assert [p.count("— À RELIRE") for p in reviewer.prompts] == [8, 6]
    assert all(le["review"]["verdict"] == "bon" for le in all_lessons(course["id"]))


def test_lesson_scope_keeps_reviewing_each_lesson(
    client: TestClient,
    use_ai: Callable[[AISet], None],
    all_lessons: Callable[[int], list[dict[str, Any]]],
) -> None:
    main = Named("Principale · m", [*PLAN, LESSON])
    plain = {k: v for k, v in verdict(1).items() if k != "lesson"}
    reviewer = Named("Revue · r", [plain])
    use_ai(AISet(main=main, review=reviewer, review_auto=True, review_scope="lecon"))
    course = _course(client)
    lessons = _level_lessons(course["levels"][0])
    client.post(f"/api/lessons/{lessons[1]['id']}/generate")
    assert all_lessons(course["id"])[1]["review"]["verdict"] == "bon"


def test_batches_split_large_scopes() -> None:
    class L:
        def __init__(self, size: int) -> None:
            self.blocks = [{"type": "text", "markdown": "x" * size}]

    small = [L(10) for _ in range(10)]
    scope = review.Scope("niveau", 1, "le niveau", None, None, small)  # type: ignore[arg-type]
    assert [len(b) for b in review.batches(scope, small)] == [8, 2]  # type: ignore[arg-type]
    # Leçons longues (40 000 caractères au plus chacune) : la moitié de la place au plus.
    big = [L(review.MAX_LESSON_CHARS) for _ in range(6)]
    scope = review.Scope("cours", 1, "le cours", None, None, big)  # type: ignore[arg-type]
    assert [len(b) for b in review.batches(scope, big)] == [3, 3]  # type: ignore[arg-type]


def test_settings_save_review_scope_and_generation_unit(client: TestClient) -> None:
    got = client.get("/api/settings").json()
    assert got["review_scope"] == "niveau" and got["generation_unit"] == "lecon"
    body = {"review_scope": "cours", "generation_unit": "section"}
    saved = client.put("/api/settings/roles", json=body).json()
    assert saved["review_scope"] == "cours" and saved["generation_unit"] == "section"
    bad = client.put("/api/settings/roles", json={"review_scope": "chapitre"})
    assert bad.status_code == 422


def test_course_options_override_scope_and_unit() -> None:
    from app.ai.routes import course_ai

    base = AISet(main=FakeProvider())
    ai = course_ai(
        base,
        {"review_scope": "section", "generation_unit": "niveau"},
        None,  # type: ignore[arg-type]
        None,  # type: ignore[arg-type]
        None,  # type: ignore[arg-type]
    )
    assert ai.review_scope == "section" and ai.generation_unit == "niveau"
    assert course_ai(base, {"use_light": False}, None, None, None).review_scope == "niveau"  # type: ignore[arg-type]
