"""Conversion des anciens cours (EXA-07) : chaque ancien chapitre devient un petit chapitre,
regroupé en grands chapitres ; les séances de l'assistant et leur historique suivent."""

import asyncio
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.courses import convert
from app.models import CoachSession, CoachTurn, Course, CourseLevel, Lesson, Module, User
from tests.conftest import FakeProvider


def _old_chapter(course: Course, position: int, title: str, part: str = "coeur") -> list[Any]:
    """Chapitre d'avant : section (leçons + test) puis examen du chapitre."""
    level = CourseLevel(
        course=course,
        position=position,
        level="avance",
        title=title,
        description=f"Tout sur {title}.",
        notions=[f"{title} A", f"{title} B"],
        status="ready",
        part=part,
    )
    section = Module(
        course=course, course_level=level, position=0, kind="module", title=f"{title} : bases"
    )
    section.objectives = [f"Comprendre {title}"]
    section.lessons = [
        Lesson(position=0, kind="lesson", title=f"{title} 1", summary="…", blocks=[]),
        Lesson(position=1, kind="lesson", title=f"{title} 2", summary="…"),
        Lesson(position=2, kind="test", title="Test", summary="…"),
    ]
    exam = Module(course=course, course_level=level, position=1, kind="exam", title="Examen")
    exam.lessons = [Lesson(position=0, kind="exam", title="Examen", summary="…")]
    return [level, section, exam]


def _old_course(factory: sessionmaker[Session], chapters: int, further: int = 0) -> dict[str, Any]:
    with factory() as session:
        user = session.scalars(select(User)).one()
        course = Course(
            user_id=user.id,
            topic="thermodynamique",
            level="avance",
            level_end="avance",
            title="Thermo",
            description="…",
            provider="fake",
            format="cours",
        )
        session.add(course)
        for i in range(chapters):
            session.add_all(_old_chapter(course, i, f"Ch{i + 1}"))
        for j in range(further):
            session.add_all(_old_chapter(course, chapters + j, f"Loin{j + 1}", part="plus_loin"))
        session.flush()
        first = course.levels[0]
        lesson_ids = [le.id for le in first.modules[0].lessons if le.kind == "lesson"]
        coach = CoachSession(
            user_id=user.id,
            course_id=course.id,
            level_id=first.id,
            plan=[{"lesson_id": lesson_ids[1], "priority": "essentiel", "reason": "…"}],
            covered=[lesson_ids[0]],
        )
        whole = CoachSession(user_id=user.id, course_id=course.id)
        session.add_all([coach, whole])
        session.flush()
        session.add(CoachTurn(session_id=coach.id, role="assistant", content="Salut"))
        session.commit()
        return {"course": course.id, "coach": coach.id, "whole": whole.id, "lessons": lesson_ids}


def _run(factory: sessionmaker[Session], provider: FakeProvider | None) -> int:
    said: list[str] = []
    count = asyncio.run(convert.convert_all(factory, lambda _s, _u: provider, said.append))
    assert len(said) == count
    return count


def test_old_chapters_become_small_chapters_grouped_by_the_ai(
    client: TestClient, fake_provider: FakeProvider, session_factory: sessionmaker[Session]
) -> None:
    made = _old_course(session_factory, 4, further=1)
    grouping = {
        "groups": [
            {"title": "Les bases", "description": "Début.", "chapters": [1, 2]},
            {"title": "La suite", "description": "Fin.", "chapters": [3, 4]},
        ]
    }
    fake_provider.responses.extend([{"groups": [{"title": "Tout", "chapters": [1, 3]}]}, grouping])

    assert _run(session_factory, fake_provider) == 1

    # Premier regroupement incomplet refusé : l'IA recommence.
    assert "chaque chapitre de 1 à 4" in fake_provider.prompts[1]
    course = client.get(f"/api/courses/{made['course']}").json()
    assert course["level_auto"] is True
    assert [(lv["title"], lv["part"]) for lv in course["levels"]] == [
        ("Les bases", "coeur"),
        ("La suite", "coeur"),
        ("Pour aller plus loin", "plus_loin"),
    ]
    first = course["levels"][0]
    assert [m["title"] for m in first["modules"]] == ["Ch1", "Ch2"]
    # Que des points à réviser : tests et examens retirés, leçons gardées (mêmes ids).
    lessons = first["modules"][0]["lessons"]
    assert [(le["id"], le["kind"]) for le in lessons] == [(i, "lesson") for i in made["lessons"]]
    assert all(m["kind"] == "module" for lv in course["levels"] for m in lv["modules"])

    # La séance de l'ancien chapitre 1 suit son petit chapitre, avec tout son historique.
    coach = client.get(f"/api/coach/{made['coach']}").json()
    assert coach["level_id"] == first["id"]
    assert coach["module_id"] == first["modules"][0]["id"]
    assert coach["covered_ids"] == [made["lessons"][0]]
    assert [p["lesson_id"] for p in coach["plan"]] == [made["lessons"][1]]
    assert [t["content"] for t in coach["turns"]] == ["Salut"]
    whole = client.get(f"/api/coach/{made['whole']}").json()
    assert whole["level_id"] is None and whole["module_id"] is None

    # Déjà converti : rien à refaire.
    assert _run(session_factory, fake_provider) == 0


def test_without_ai_chapters_are_grouped_in_order(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    made = _old_course(session_factory, 12)

    assert _run(session_factory, None) == 1

    course = client.get(f"/api/courses/{made['course']}").json()
    assert len(course["levels"]) == 4
    assert [len(lv["modules"]) for lv in course["levels"]] == [3, 3, 3, 3]
    assert course["levels"][0]["title"] == "Ch1 → Ch3"
    with session_factory() as session:
        assert session.scalars(select(Lesson).where(Lesson.kind != "lesson")).all() == []


def test_a_parcours_and_a_new_course_are_left_alone(
    client: TestClient, fake_provider: FakeProvider, session_factory: sessionmaker[Session]
) -> None:
    from tests.conftest import CHAPTER_PLAN, PLAN
    from tests.test_revision import _outline

    fake_provider.responses.extend(PLAN)
    client.post("/api/courses", json={"topic": "électricité"})
    fake_provider.responses.extend([_outline("Un", "Deux"), CHAPTER_PLAN, CHAPTER_PLAN])
    client.post("/api/courses", json={"topic": "thermo", "format": "cours"})

    assert _run(session_factory, fake_provider) == 0


def test_a_course_that_cannot_be_converted_does_not_stop_the_others(
    client: TestClient, session_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = _old_course(session_factory, 2)
    fine = _old_course(session_factory, 3)
    real = convert.convert_course

    def flaky(session: Session, course: Course, grouping: convert.Grouping) -> None:
        if course.id == broken["course"]:
            raise RuntimeError("base surprise")
        real(session, course, grouping)

    monkeypatch.setattr(convert, "convert_course", flaky)
    said: list[str] = []
    count = asyncio.run(convert.convert_all(session_factory, lambda _s, _u: None, said.append))
    assert count == 1 and "non converti (base surprise)" in said[0]
    assert len(client.get(f"/api/courses/{fine['course']}").json()["levels"]) == 1
    # Le cours en échec reste tel qu'il était, prêt pour la prochaine mise à jour.
    with session_factory() as session:
        course = session.get(Course, broken["course"])
        assert course is not None and convert.needs_conversion(course)


def test_a_course_without_main_chapter_is_skipped(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    made = _old_course(session_factory, 0, further=1)
    said: list[str] = []
    assert asyncio.run(convert.convert_all(session_factory, lambda _s, _u: None, said.append)) == 0
    assert "aucun chapitre" in said[0]
    with session_factory() as session:
        course = session.get(Course, made["course"])
        assert course is not None and convert.needs_conversion(course)
