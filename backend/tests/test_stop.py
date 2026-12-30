"""Arrêt d'une génération en cours (GEN-03)."""

import asyncio
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.ai import pool
from app.ai.roles import AISet
from app.ai.routes import get_ai
from app.courses import coauthors, jobs
from app.images.commons import Commons
from app.main import app
from app.models import Lesson, Workshop
from app.workshop import service as workshops
from tests.conftest import LESSON, LEVEL_CONTENT, LEVEL_PLAN, PLAN, RECAP, FakeProvider, outline


class HangingProvider(FakeProvider):
    """Donne ses réponses, puis reste en plein appel jusqu'à ce qu'on l'arrête."""

    def __init__(self, responses: list[Any] | None = None) -> None:
        super().__init__(responses)
        self.waiting = threading.Event()
        self.cut = 0

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        if self.responses:
            return await super().complete_json(system, prompt, schema)
        self.prompts.append(prompt)
        self.waiting.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            self.cut += 1
            raise


@pytest.fixture
def fake_provider() -> HangingProvider:
    return HangingProvider()


@pytest.fixture
def web(client: TestClient) -> Iterator[TestClient]:
    """Une seule boucle asyncio pour toutes les requêtes, comme sur le serveur."""
    with client as c:
        yield c


class Launched:
    """Requête lancée à côté : le client de test n'y répond qu'à la fin du travail."""

    def __init__(self, web: TestClient, fake: HangingProvider, url: str, body: Any = None) -> None:
        fake.waiting.clear()
        self.thread = threading.Thread(target=lambda: web.post(url, json=body), daemon=True)
        self.thread.start()
        assert fake.waiting.wait(10), "l'IA n'a pas été appelée"

    def ended(self) -> bool:
        self.thread.join(10)
        return not self.thread.is_alive()


def _course(web: TestClient, fake: HangingProvider, *plan: Any) -> dict[str, Any]:
    fake.responses.extend(plan or PLAN)
    body = {"topic": "électricité"}
    if plan:
        body |= {"level": "debutant", "level_end": "intermediaire"}
    return _get(web, web.post("/api/courses", json=body).json()["id"])


def _get(web: TestClient, course_id: int) -> dict[str, Any]:
    course: dict[str, Any] = web.get(f"/api/courses/{course_id}").json()
    return course


def _stop(web: TestClient, course_id: int) -> dict[str, Any]:
    response = web.post(f"/api/courses/{course_id}/stop")
    assert response.status_code == 200, response.text
    course: dict[str, Any] = response.json()
    return course


def _steps(course: dict[str, Any]) -> list[dict[str, Any]]:
    return [le for lv in course["levels"] for m in lv["modules"] for le in m["lessons"]]


def _idle(course_id: int) -> bool:
    state = jobs.jobs
    return not (
        state.courses or state.levels or state.running or state._lessons or state._reviews
    ) and not len(state.locks)


def test_stop_keeps_what_is_written_and_resumes(
    web: TestClient, fake_provider: HangingProvider
) -> None:
    course_id = _course(web, fake_provider)["id"]
    fake_provider.responses.extend([RECAP, LESSON])
    run = Launched(web, fake_provider, f"/api/courses/{course_id}/generate")
    assert _get(web, course_id)["generating"] is True

    course = _stop(web, course_id)
    assert run.ended() and fake_provider.cut == 1 and _idle(course_id)
    assert (course["generating"], course["error"], course["lessons_generated"]) == (False, None, 2)
    # L'élève sait ce que devient l'étape en cours d'écriture.
    assert "« La tension » était en cours d'écriture" in course["stopped"]
    assert "abandonnée" in course["stopped"]
    cut = [le for le in _steps(course) if le["stopped"]]
    assert [le["title"] for le in cut] == ["La tension"] and not cut[0]["generated"]
    # L'ouvrir ne la montre pas en panne, et rien ne la relance tout seul.
    lesson = web.get(f"/api/lessons/{cut[0]['id']}").json()
    assert lesson["stopped"] is True and lesson["generating"] is False

    fake_provider.responses.extend(LEVEL_CONTENT[2:])
    assert web.post(f"/api/courses/{course_id}/generate").status_code == 202
    course = _get(web, course_id)
    assert course["lessons_generated"] == course["lessons_total"] == 7
    assert course["stopped"] is None and not any(le["stopped"] for le in _steps(course))


def test_stop_one_level(web: TestClient, fake_provider: HangingProvider) -> None:
    course = _course(
        web, fake_provider, outline("debutant", "intermediaire"), LEVEL_PLAN, LEVEL_PLAN
    )
    second = course["levels"][1]["id"]
    run = Launched(web, fake_provider, f"/api/courses/{course['id']}/levels/{second}/generate")
    course = _stop(web, course["id"])
    assert run.ended() and _idle(course["id"])
    assert [lv["generating"] for lv in course["levels"]] == [False, False]
    assert course["error"] is None and "abandonnée" in course["stopped"]


def test_stop_during_a_level_plan(web: TestClient, fake_provider: HangingProvider) -> None:
    """Plan coupé : le niveau attend, sans passer pour une panne ou un redémarrage."""
    fake_provider.responses.extend([outline("debutant", "intermediaire"), LEVEL_PLAN])
    body = {"topic": "x y", "level": "debutant", "level_end": "intermediaire"}
    run = Launched(web, fake_provider, "/api/courses", body)
    course_id = web.get("/api/courses").json()[0]["id"]
    course = _stop(web, course_id)
    assert run.ended()
    first, second = course["levels"]
    assert (first["status"], second["status"], second["error"]) == ("ready", "todo", None)
    assert "Le plan de « Étape intermediaire » est abandonné" in course["stopped"]

    fake_provider.responses.extend([*LEVEL_CONTENT, LEVEL_PLAN, *LEVEL_CONTENT])
    web.post(f"/api/courses/{course_id}/generate")
    assert _get(web, course_id)["lessons_generated"] == 14


def test_stop_during_the_course_plan(web: TestClient, fake_provider: HangingProvider) -> None:
    run = Launched(web, fake_provider, "/api/courses", {"topic": "x y"})
    course_id = web.get("/api/courses").json()[0]["id"]
    course = _stop(web, course_id)
    assert run.ended() and course["status"] == "failed" and course["stopped"]
    assert course["error"] == jobs.STOPPED_PLAN

    fake_provider.responses.extend(PLAN)
    web.post(f"/api/courses/{course_id}/generate")
    assert _get(web, course_id)["status"] == "ready"


def test_stop_a_rewrite_keeps_the_old_version(
    web: TestClient, fake_provider: HangingProvider
) -> None:
    course = _course(web, fake_provider)
    lesson_id = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    fake_provider.responses.append(LESSON)
    web.post(f"/api/lessons/{lesson_id}/generate")
    before = web.get(f"/api/lessons/{lesson_id}").json()["blocks"]

    run = Launched(web, fake_provider, f"/api/lessons/{lesson_id}/generate?force=true")
    assert "la version d'avant reste" in _stop(web, course["id"])["stopped"]
    assert run.ended()
    lesson = web.get(f"/api/lessons/{lesson_id}").json()
    assert lesson["blocks"] == before and before
    assert lesson["stopped"] is False and lesson["generation_error"] is None


def test_stop_also_stops_a_lesson_waiting_for_its_turn(
    web: TestClient, fake_provider: HangingProvider
) -> None:
    """Leçon demandée pendant que « Tout générer » l'écrit : elle ne repart pas après l'arrêt."""
    course = _course(web, fake_provider)
    recap = course["levels"][0]["recap_lesson_id"]
    full = Launched(web, fake_provider, f"/api/courses/{course['id']}/generate")
    jobs.jobs.end_lesson(recap)  # l'interface l'a demandée juste avant que la marque soit posée
    alone = threading.Thread(target=lambda: web.post(f"/api/lessons/{recap}/generate"))
    alone.start()
    deadline = time.monotonic() + 5
    while len(jobs.jobs.running) < 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    jobs.jobs.start_lesson(recap)
    course = _stop(web, course["id"])
    alone.join(10)
    assert full.ended() and not alone.is_alive() and _idle(course["id"])
    assert len(fake_provider.prompts) == 3 and course["lessons_generated"] == 0  # plan, puis recap


def test_stop_during_the_review_keeps_the_lesson(
    web: TestClient, fake_provider: HangingProvider
) -> None:
    course = _course(web, fake_provider)
    lesson_id = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    writer = FakeProvider([LESSON])
    app.dependency_overrides[get_ai] = lambda: AISet(
        main=writer, review=fake_provider, review_auto=True, review_scope="lecon"
    )
    run = Launched(web, fake_provider, f"/api/lessons/{lesson_id}/generate")
    course = _stop(web, course["id"])
    assert run.ended() and _idle(course["id"])
    assert "écrite et gardée" in course["stopped"] and course["lessons_generated"] == 1
    lesson = web.get(f"/api/lessons/{lesson_id}").json()
    assert lesson["blocks"] and lesson["reviewing"] is False and lesson["review_error"] is None


def test_stop_without_generation_changes_nothing(
    web: TestClient, fake_provider: HangingProvider
) -> None:
    course = _course(web, fake_provider)
    assert _stop(web, course["id"]) == course


def test_only_authors_stop_a_generation(
    web: TestClient, fake_provider: HangingProvider, new_client: Callable[[str], TestClient]
) -> None:
    course_id = _course(web, fake_provider)["id"]
    token = web.post(f"/api/courses/{course_id}/sharing/link").json()["link_token"]
    reader, stranger = new_client("ami@example.com"), new_client("autre@example.com")
    reader.portal = stranger.portal = web.portal
    assert reader.post(f"/api/shared/{token}").status_code == 200

    run = Launched(web, fake_provider, f"/api/courses/{course_id}/generate")
    assert reader.post(f"/api/courses/{course_id}/stop").status_code == 403
    assert stranger.post(f"/api/courses/{course_id}/stop").status_code == 404
    assert fake_provider.cut == 0 and _get(web, course_id)["generating"] is True
    assert _stop(web, course_id)["stopped"] and run.ended()
    assert _get(reader, course_id)["stopped"] is None


def test_stop_gives_the_turn_back(
    web: TestClient,
    fake_provider: HangingProvider,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cours à plusieurs auteurs : une étape abandonnée ne compte pas comme un tour."""
    course = _course(web, fake_provider)
    given_back: list[int] = []

    class Turns:
        def reserve(self, _session: Session, _tried: set[int]) -> pool.Turn:
            return pool.Turn(7, 1, AISet(main=fake_provider))

    turns = Turns()
    monkeypatch.setattr(coauthors, "turns_of", lambda _ai: turns)
    monkeypatch.setattr(coauthors, "with_turns", lambda ai, _turns: ai)
    monkeypatch.setattr(pool, "cancel", lambda _s, turn: given_back.append(turn.id))
    run = Launched(web, fake_provider, f"/api/courses/{course['id']}/generate")
    _stop(web, course["id"])
    assert run.ended() and given_back == [7]


def test_stopped_workshop_is_proposed_again(
    web: TestClient,
    fake_provider: HangingProvider,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    course_id = _course(web, fake_provider)["id"]
    lesson_id = _steps(_get(web, course_id))[1]["id"]
    with session_factory() as session:
        lesson = session.get(Lesson, lesson_id)
        assert lesson is not None
        lesson.blocks = [
            {
                "type": "open_answer",
                "prompt": "Que vois-tu ?",
                "expected": ["un tram", "une rue"],
                "method": "Regarder.",
                "model_answer": "Un tram.",
                "image": {
                    "query": "tram",
                    "alt": "Un tram",
                    "url": "https://upload.wikimedia.org/x.jpg",
                },
            }
        ]
        user_id = lesson.module.course.user_id
        workshop = Workshop(
            lesson_id=lesson_id, user_id=user_id, block_index=0, reason="Un tram.", estimate={}
        )
        session.add(workshop)
        session.commit()
        started = asyncio.Event()

        async def download(_url: str) -> bytes:
            started.set()
            await asyncio.Event().wait()
            return b""

        monkeypatch.setattr(workshops, "sees_images", lambda _p: True)
        monkeypatch.setattr(Commons, "download", staticmethod(download))

        async def scenario() -> None:
            task = asyncio.create_task(workshops.run(session, fake_provider, workshop))
            await asyncio.wait_for(started.wait(), 5)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

        asyncio.run(scenario())
        session.refresh(workshop)
        assert workshop.status == "proposed" and workshop.id not in workshops.running.ids
