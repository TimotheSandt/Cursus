"""Atelier (EXO-03/04) : outils isolés, IA qui examine l'image, accord, réglage, isolation."""

import asyncio
import io
import sys
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from PIL import Image as PILImage
from sqlalchemy import delete
from sqlalchemy.orm import Session, sessionmaker

from app.ai.base import Image
from app.ai.roles import LEVELS, AISet
from app.ai.routes import get_ai, get_provider
from app.images.commons import Commons
from app.main import app
from app.models import Lesson, Workshop
from app.workshop import sandbox
from app.workshop import service as workshops
from app.workshop.agent import Step, prepare
from tests.conftest import PLAN, FakeProvider
from tests.test_images import QUESTION, SeeingProvider


def _jpeg() -> bytes:
    picture = PILImage.new("RGB", (400, 300), (200, 30, 40))
    buffer = io.BytesIO()
    picture.save(buffer, format="JPEG")
    return buffer.getvalue()


JPEG = _jpeg()


@pytest.fixture
def commons() -> Iterator[None]:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.host == "commons.wikimedia.org":
            page = {
                "title": "File:Rue.jpg",
                "index": 1,
                "imageinfo": [
                    {
                        "thumburl": "https://upload.wikimedia.org/t/rue.jpg/1024px-rue.jpg",
                        "descriptionurl": "https://commons.wikimedia.org/wiki/File:Rue.jpg",
                    }
                ],
            }
            return httpx2.Response(200, json={"query": {"pages": [page]}})
        return httpx2.Response(200, content=JPEG)

    Commons.transport = httpx2.MockTransport(handler)
    yield
    Commons.transport = None


def _step(action: str, **extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "finding": "rien",
        "thought": "Voir.",
        "action": action,
        "expected": [],
        "method": "",
        "model_answer": "",
        "seen": "",
        "doubts": [],
    }
    return {**base, **extra}


FINISH = _step(
    "finish",
    finding="L'enseigne se lit : Café Lumière.",
    expected=["L'enseigne Café Lumière", "Le tram rouge", "L'ombre longue"],
    method="Zoomer sur chaque indice, puis recouper.",
    model_answer="Café Lumière et tram : à chercher sur une carte ; ombre : fin de journée.",
    seen="Rue, tram rouge, enseigne Café Lumière.",
    doubts=["La ligne du tram reste illisible."],
)
PICK = {
    "choice": 0,
    "reason": "ok",
    "seen": "Une rue.",
    "expected": ["Un tram", "Une enseigne"],
    "method": "Regarder.",
    "model_answer": "Tram et enseigne.",
}
DEEP_QUESTION = {**QUESTION, "deep_work": "Lire l'enseigne demande de zoomer."}


# --- Outils isolés -------------------------------------------------------------------------


def test_tools_run_in_a_separate_process_and_return_images() -> None:
    picture = Image(JPEG, "image/jpeg")
    info = asyncio.run(sandbox.run_tool("info", {}, picture))
    assert "400 × 300" in info.text and info.image is None
    zoom = asyncio.run(sandbox.run_tool("zoom", {"x": 0.5, "y": 0.5, "w": 0.2, "h": 0.2}, picture))
    assert zoom.image is not None and zoom.image.data[:2] == b"\xff\xd8"
    broken = asyncio.run(sandbox.run_tool("info", {}, Image(b"pas une image", "image/png")))
    assert broken.text.startswith("Échec de l'outil")
    assert sandbox.command()[-1].endswith("runner.py")


def test_a_tool_that_takes_too_long_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sandbox, "TIMEOUT", 0.001)
    with pytest.raises(sandbox.SandboxError, match="trop long"):
        asyncio.run(sandbox.run_tool("info", {}, Image(JPEG, "image/jpeg")))


def test_nothing_started_by_a_tool_survives_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    pid_file = tmp_path / "pid"
    script = (
        "import subprocess, sys, time\n"
        "p = subprocess.Popen(['sleep', '30'])\n"
        "open(sys.argv[1], 'w').write(str(p.pid))\n"
        "time.sleep(30)\n"
    )
    monkeypatch.setattr(
        sandbox, "command", lambda *_: [sys.executable, "-c", script, str(pid_file)]
    )
    monkeypatch.setattr(sandbox, "TIMEOUT", 1.0)
    started = time.monotonic()
    with pytest.raises(sandbox.SandboxError, match="trop long"):
        asyncio.run(sandbox.run_tool("info", {}, Image(JPEG, "image/jpeg")))
    # Le petit-enfant tenait la sortie ouverte : sans le tuer, l'appel attendait 30 s.
    assert time.monotonic() - started < 10
    stat = Path(f"/proc/{pid_file.read_text()}/stat")
    deadline = time.monotonic() + 5
    while stat.exists() and stat.read_text().split()[2] != "Z" and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not stat.exists() or stat.read_text().split()[2] == "Z"


def test_steps_need_a_valid_zone_and_a_full_answer() -> None:
    with pytest.raises(ValueError, match="entre 0 et 1"):
        Step.model_validate(_step("zoom", x=0.2, y=1.5, w=0.1, h=0.1))
    with pytest.raises(ValueError, match="2 à 12"):
        Step.model_validate({**FINISH, "expected": ["seul"]})


def test_the_ai_examines_the_image_then_rewrites_the_answer_key() -> None:
    from app.courses.blocks import OpenAnswerBlock

    block = OpenAnswerBlock.model_validate(
        {**QUESTION, "image": {**QUESTION["image"], "url": "https://upload.wikimedia.org/a.jpg"}}
    )
    provider = SeeingProvider([_step("zoom", x=0.6, y=0.2, w=0.3, h=0.2), FINISH])
    outcome = asyncio.run(prepare(provider, block, Image(JPEG, "image/jpeg")))
    assert outcome.block.expected == FINISH["expected"]
    assert outcome.block.image is not None and outcome.block.image.seen == FINISH["seen"]
    assert outcome.steps[0]["action"] == "zoom" and "Zone agrandie" in outcome.steps[0]["result"]
    assert outcome.steps[0]["finding"] == FINISH["finding"]
    # 1re étape : l'image d'origine ; 2e : l'origine et la zone agrandie.
    assert [len(i) for i in provider.images] == [1, 2]
    assert "zoom" in provider.prompts[1] and "Étape 2 sur" in provider.prompts[1]


# --- Proposition, accord, réglage ---------------------------------------------------------


@pytest.fixture
def seeing(client: TestClient) -> SeeingProvider:
    provider = SeeingProvider()
    app.dependency_overrides[get_provider] = lambda: provider
    return provider


def _lesson(client: TestClient, provider: FakeProvider) -> int:
    provider.responses.extend(PLAN)
    course_id = client.post("/api/courses", json={"topic": "OSINT"}).json()["id"]
    course = client.get(f"/api/courses/{course_id}").json()
    lesson_id: int = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    text = {"type": "text", "markdown": "Une photo dit beaucoup."}
    quiz = {
        "type": "quiz",
        "question": "OSINT ?",
        "choices": ["a", "b"],
        "correct_index": 0,
        "explanation": "a",
    }
    provider.responses.extend([{"blocks": [text, quiz, DEEP_QUESTION]}, PICK])
    assert client.post(f"/api/lessons/{lesson_id}/generate").status_code in (200, 202)
    return lesson_id


def test_deep_work_is_proposed_with_an_estimate_and_waits_for_approval(
    client: TestClient, seeing: SeeingProvider, commons: None
) -> None:
    lesson_id = _lesson(client, seeing)
    found = client.get(f"/api/lessons/{lesson_id}/workshops").json()
    assert [w["status"] for w in found] == ["proposed"]
    estimate = found[0]["estimate"]
    assert estimate["steps"] == 8 and estimate["input_tokens"] == 44_000
    assert estimate["minutes_min"] >= 1 and estimate["minutes_max"] > estimate["minutes_min"]
    assert found[0]["reason"] == DEEP_QUESTION["deep_work"]
    assert not seeing.responses  # rien n'a tourné sans accord

    seeing.responses.extend([_step("info"), FINISH])
    started = client.post(f"/api/workshops/{found[0]['id']}/start")
    assert started.status_code == 202, started.text
    done = client.get(f"/api/lessons/{lesson_id}/workshops").json()[0]
    assert done["status"] == "done", done
    assert [s["action"] for s in done["steps"]] == ["info", "finish"]
    block = client.get(f"/api/lessons/{lesson_id}").json()["blocks"][2]
    assert block["expected"] == FINISH["expected"]
    assert client.post(f"/api/workshops/{found[0]['id']}/start").status_code == 409


def test_auto_setting_runs_deep_work_without_asking(
    client: TestClient, seeing: SeeingProvider, commons: None
) -> None:
    assert client.get("/api/settings/workshop").json() == {"auto": False}
    assert client.put("/api/settings/workshop", json={"auto": True}).json() == {"auto": True}
    seeing.responses.extend(PLAN)
    course_id = client.post("/api/courses", json={"topic": "OSINT"}).json()["id"]
    course = client.get(f"/api/courses/{course_id}").json()
    lesson_id = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    text = {"type": "text", "markdown": "Une photo."}
    seeing.responses.extend([{"blocks": [text, text, DEEP_QUESTION]}, PICK, FINISH])
    assert client.post(f"/api/lessons/{lesson_id}/generate").status_code in (200, 202)
    assert client.get(f"/api/lessons/{lesson_id}/workshops").json()[0]["status"] == "done"


def test_deep_work_is_led_by_the_main_ai_even_when_the_light_ai_wrote_the_lesson(
    client: TestClient, commons: None
) -> None:
    main, light = SeeingProvider(PLAN), FakeProvider()  # l'IA économique ne voit pas
    app.dependency_overrides[get_ai] = lambda: AISet(
        main=main, light=light, light_levels=frozenset(LEVELS)
    )
    try:
        client.put("/api/settings/workshop", json={"auto": True})
        course_id = client.post("/api/courses", json={"topic": "OSINT"}).json()["id"]
        course = client.get(f"/api/courses/{course_id}").json()
        lesson_id = course["levels"][0]["modules"][1]["lessons"][0]["id"]
        text = {"type": "text", "markdown": "Une photo."}
        light.responses.append({"blocks": [text, text, DEEP_QUESTION]})
        main.responses.extend([_step("info"), FINISH])
        client.post(f"/api/lessons/{lesson_id}/generate")
        found = client.get(f"/api/lessons/{lesson_id}/workshops").json()
        assert [w["status"] for w in found] == ["done"]
        assert not light.responses and not main.responses
        assert len(main.images) == 2  # la préparation a bien vu la photo
    finally:
        app.dependency_overrides.pop(get_ai, None)


def test_auto_deep_work_runs_once_on_the_final_version_after_review(
    client: TestClient, commons: None
) -> None:
    from tests.test_ai_roles import REVIEW

    text = {"type": "text", "markdown": "Une photo."}
    lesson = {"blocks": [text, text, DEEP_QUESTION]}
    # Écriture, réécriture après relecture, puis une seule préparation (2 étapes).
    main = SeeingProvider([*PLAN, lesson, PICK, lesson, PICK, _step("info"), FINISH])
    reviewer = FakeProvider([REVIEW, REVIEW])
    app.dependency_overrides[get_ai] = lambda: AISet(
        main=main, review=reviewer, review_auto=True, review_iterations=1, review_scope="lecon"
    )
    try:
        client.put("/api/settings/workshop", json={"auto": True})
        course_id = client.post("/api/courses", json={"topic": "OSINT"}).json()["id"]
        course = client.get(f"/api/courses/{course_id}").json()
        lessons = [le["id"] for le in course["levels"][0]["modules"][1]["lessons"]]
        client.post(f"/api/lessons/{lessons[0]}/generate")
        assert client.get(f"/api/lessons/{lessons[0]}").json()["review_rewrites"] == 1
        found = client.get(f"/api/lessons/{lessons[0]}/workshops").json()
        assert [w["status"] for w in found] == ["done"]
        assert not main.responses and not reviewer.responses

        # Relecture du niveau entier : l'atelier attend que le niveau soit écrit et relu.
        app.dependency_overrides[get_ai] = lambda: AISet(
            main=main, review=reviewer, review_auto=True, review_scope="niveau"
        )
        main.responses.extend([lesson, PICK])
        client.post(f"/api/lessons/{lessons[1]}/generate")
        waiting = client.get(f"/api/lessons/{lessons[1]}/workshops").json()
        assert [w["status"] for w in waiting] == ["proposed"]
        assert not main.responses
    finally:
        app.dependency_overrides.pop(get_ai, None)


def test_a_lesson_rewritten_during_the_work_is_kept(
    client: TestClient,
    seeing: SeeingProvider,
    commons: None,
    session_factory: sessionmaker[Session],
) -> None:
    lesson_id = _lesson(client, seeing)
    workshop_id = client.get(f"/api/lessons/{lesson_id}/workshops").json()[0]["id"]

    class Rewritten(SeeingProvider):
        """Une autre tâche réécrit la question pendant que l'IA examine l'image."""

        drop_workshop = False

        async def complete_json_images(
            self, system: str, prompt: str, schema: dict[str, Any], images: Sequence[Image]
        ) -> Any:
            with session_factory() as other:
                lesson = other.get(Lesson, lesson_id)
                assert lesson is not None and lesson.blocks is not None
                blocks = list(lesson.blocks)
                blocks[2] = {**blocks[2], "prompt": "Nouvelle question ?"}
                lesson.blocks = blocks
                if self.drop_workshop:
                    other.execute(delete(Workshop).where(Workshop.lesson_id == lesson_id))
                other.commit()
            return await super().complete_json_images(system, prompt, schema, images)

    provider = Rewritten([FINISH])
    with session_factory() as s:
        workshop = s.get(Workshop, workshop_id)
        assert workshop is not None
        asyncio.run(workshops.run(s, provider, workshop))
    shown = client.get(f"/api/lessons/{lesson_id}/workshops").json()[0]
    assert shown["status"] == "failed" and "réécrite" in shown["error"]
    block = client.get(f"/api/lessons/{lesson_id}").json()["blocks"][2]
    assert block["prompt"] == "Nouvelle question ?" and block["expected"] == PICK["expected"]

    # Réécriture qui a remplacé les propositions : rien à noter, aucune erreur.
    client.post(f"/api/workshops/{workshop_id}/decline")
    provider = Rewritten([FINISH])
    provider.drop_workshop = True
    with session_factory() as s:
        workshop = s.get(Workshop, workshop_id)
        assert workshop is not None
        asyncio.run(workshops.run(s, provider, workshop))
    assert client.get(f"/api/lessons/{lesson_id}/workshops").json() == []
    assert workshop_id not in workshops.running.ids


def test_declining_and_failures(
    client: TestClient,
    seeing: SeeingProvider,
    commons: None,
    session_factory: sessionmaker[Session],
) -> None:
    lesson_id = _lesson(client, seeing)
    workshop_id = client.get(f"/api/lessons/{lesson_id}/workshops").json()[0]["id"]
    # L'IA ne conclut pas : échec, la leçon ne change pas, on peut relancer.
    seeing.responses.extend([_step("info")] * 7 + [_step("info")])
    client.post(f"/api/workshops/{workshop_id}/start")
    failed = client.get(f"/api/lessons/{lesson_id}/workshops").json()[0]
    assert failed["status"] == "failed" and "n'a pas conclu" in failed["error"]
    assert (
        client.get(f"/api/lessons/{lesson_id}").json()["blocks"][2]["expected"] == PICK["expected"]
    )
    out = client.post(f"/api/workshops/{workshop_id}/decline")
    assert out.json()["status"] == "declined"
    # Un atelier resté « running » après un redémarrage est affiché comme interrompu.
    with session_factory() as s:
        workshop = s.get(Workshop, workshop_id)
        assert workshop is not None
        workshop.status = "running"
        s.commit()
    shown = client.get(f"/api/lessons/{lesson_id}/workshops").json()[0]
    assert shown["status"] == "failed" and "interrompue" in shown["error"]


def test_no_proposal_without_an_ai_that_sees(
    client: TestClient, fake_provider: FakeProvider, commons: None
) -> None:
    lesson_id = _lesson(client, fake_provider)
    assert client.get(f"/api/lessons/{lesson_id}/workshops").json() == []


def test_only_the_author_sees_and_starts_deep_work(
    client: TestClient,
    seeing: SeeingProvider,
    commons: None,
    new_client: Callable[[str], TestClient],
    session_factory: sessionmaker[Session],
) -> None:
    lesson_id = _lesson(client, seeing)
    workshop_id = client.get(f"/api/lessons/{lesson_id}/workshops").json()[0]["id"]
    other = new_client("autre@example.com")
    assert other.get(f"/api/lessons/{lesson_id}/workshops").status_code == 404
    assert other.post(f"/api/workshops/{workshop_id}/start").status_code == 404
    assert other.post(f"/api/workshops/{workshop_id}/decline").status_code == 404
    # Réécrire la leçon efface les anciennes propositions.
    with session_factory() as s:
        assert s.get(Lesson, lesson_id) is not None
    seeing.responses.append({"blocks": [{"type": "text", "markdown": "x"}] * 2 + [QUESTION]})
    seeing.responses.append(PICK)
    client.post(f"/api/lessons/{lesson_id}/generate?force=true")
    assert client.get(f"/api/lessons/{lesson_id}/workshops").json() == []


def test_auto_deep_work_waits_for_the_task_leading_a_scope_review() -> None:
    """Une relecture d'ensemble déjà menée par une autre tâche : l'appel rend la main sans
    lancer l'atelier (la tâche qui relit le lancera sur la version finale)."""
    from types import SimpleNamespace

    from app.courses import jobs as course_jobs

    key = ("niveau", 999)
    scope = SimpleNamespace(key=key, lessons=[])
    ai = AISet(main=FakeProvider(), review=FakeProvider(), review_auto=True)
    course_jobs.jobs.scopes.add(key)
    try:
        led = asyncio.run(course_jobs._review_scope_loop(None, ai, scope, 1))  # type: ignore[arg-type]
        assert led is False and key in course_jobs.jobs.scopes_again
    finally:
        course_jobs.jobs.scopes.discard(key)
        course_jobs.jobs.scopes_again.discard(key)
