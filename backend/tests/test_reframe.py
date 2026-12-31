"""Réorienter un cours qui ne plaît pas (CAD-03), et publication réservée à un cours que
l'auteur a fait en entier."""

from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient

from app.courses.blocks import exercise_count
from tests.conftest import (
    LESSON,
    LEVEL_CONTENT,
    LEVEL_PLAN,
    PLAN,
    FakeProvider,
    finish_course,
    outline,
)

FULL = [*PLAN, *LEVEL_CONTENT]
NEW_BRIEF = "- Électronique pour Arduino\n- Peu de théorie, beaucoup de montages"


def _course(client: TestClient, fake: FakeProvider, full: bool = False) -> dict[str, Any]:
    fake.responses.extend(FULL if full else PLAN)
    created = client.post("/api/courses", json={"topic": "électricité", "generate_all": full})
    return client.get(f"/api/courses/{created.json()['id']}").json()  # type: ignore[no-any-return]


def _lessons(course: dict[str, Any]) -> list[dict[str, Any]]:
    return [le for lv in course["levels"] for m in lv["modules"] for le in m["lessons"]]


def _done(client: TestClient, lesson_id: int) -> None:
    """Le compte fait la leçon, sans faute."""
    blocks = client.get(f"/api/lessons/{lesson_id}").json()["blocks"]
    total = exercise_count(blocks)
    body = {"correct": total, "total": total}
    assert client.post(f"/api/lessons/{lesson_id}/progress", json=body).status_code == 200


def test_reframe_discussion_sees_the_current_plan(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course(client, fake_provider)
    url = f"/api/courses/{course['id']}/reframe"
    # L'élève commence : sans son message, l'IA n'est pas sollicitée.
    calls = len(fake_provider.prompts)
    assert client.post(url, json={}).status_code == 422
    assert len(fake_provider.prompts) == calls
    fake_provider.responses.append(
        {"reply": "Je peux tout axer sur des montages.", "choices": ["Arduino"], "ready": False}
    )
    opening = {"role": "user", "content": "Trop théorique"}
    first = client.post(url, json={"messages": [opening]}).json()
    assert first["reply"] == "Je peux tout axer sur des montages." and not first["ready"]
    prompt = fake_provider.prompts[-1]
    # Le plan actuel est donné à l'IA, comme une donnée délimitée.
    assert "<cours_actuel>" in prompt and "- Les bases : Le courant ; La tension" in prompt
    assert "électricité" in prompt

    fake_provider.responses.append(
        {"reply": "Voici la nouvelle direction.", "ready": True, "brief": NEW_BRIEF}
    )
    messages = [
        opening,
        {"role": "assistant", "content": first["reply"]},
        {"role": "user", "content": "Trop théorique, je veux faire de l'Arduino"},
    ]
    done = client.post(url, json={"messages": messages}).json()
    assert done["ready"] and done["brief"] == NEW_BRIEF
    # Rien n'est changé tant que l'élève n'a pas validé.
    assert client.get(f"/api/courses/{course['id']}").json()["brief"] is None

    # Mêmes garde-fous que le cadrage avant création.
    ask = {"role": "assistant", "content": "Question ?"}
    assert client.post(url, json={"messages": [ask]}).status_code == 422
    assert client.post(url, json={"messages": [ask], "finish": True}).status_code == 422


def test_reorient_replaces_the_plan_lessons_and_progress(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course(client, fake_provider, full=True)
    old_ids = {le["id"] for le in _lessons(course)}
    first = next(le for le in _lessons(course) if le["kind"] == "lesson")
    _done(client, first["id"])

    # L'IA ne garde rien : tout est refait.
    fake_provider.responses.extend([{"keep": []}, outline("intermediaire"), LEVEL_PLAN])
    started = client.post(
        f"/api/courses/{course['id']}/reorient",
        json={"brief": f" {NEW_BRIEF} ", "level": "intermediaire"},
    )
    assert started.status_code == 202
    after = client.get(f"/api/courses/{course['id']}").json()
    assert after["brief"] == NEW_BRIEF
    assert (after["level"], after["level_end"]) == ("intermediaire", "intermediaire")
    assert after["status"] == "ready" and not after["full_generation"]
    # Nouveau plan, fait avec les nouvelles attentes ; anciennes leçons et progression parties.
    assert all("Arduino" in p for p in fake_provider.prompts[-len(PLAN) :])
    # (SQLite peut réutiliser les numéros des leçons supprimées : on compare le contenu.)
    assert [lv["level"] for lv in after["levels"]] == ["intermediaire"]
    assert after["lessons_total"] == len(old_ids)
    assert after["lessons_generated"] == 0 and after["lessons_completed"] == 0
    assert after["author_steps_left"] == after["lessons_total"] - 1  # sans le résumé express


def test_reorient_with_full_generation_and_failed_plan_keeps_old_content(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course(client, fake_provider)
    old_ids = {le["id"] for le in _lessons(course)}
    # Plan raté (plus de réponse) : l'ancien contenu reste, l'erreur est montrée.
    failed = client.post(
        f"/api/courses/{course['id']}/reorient",
        json={"brief": NEW_BRIEF, "generate_all": True},
    ).json()
    assert failed["status"] in ("planning", "failed")
    after = client.get(f"/api/courses/{course['id']}").json()
    assert after["status"] == "failed" and after["error"]
    assert {le["id"] for le in _lessons(after)} == old_ids
    # « Relancer » refait le plan avec les nouvelles attentes, puis génère tout.
    fake_provider.responses.extend(FULL)
    client.post(f"/api/courses/{course['id']}/generate")
    after = client.get(f"/api/courses/{course['id']}").json()
    assert after["status"] == "ready" and after["brief"] == NEW_BRIEF
    assert after["lessons_generated"] == after["lessons_total"] > 0


def test_reorient_is_for_the_author_before_publication(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _course(client, fake_provider, full=True)
    token = client.post(f"/api/courses/{course['id']}/sharing/link").json()["link_token"]
    other = new_client("ami@example.com")
    other.post(f"/api/shared/{token}")
    body = {"brief": NEW_BRIEF}
    assert other.post(f"/api/courses/{course['id']}/reframe", json={}).status_code == 403
    assert other.post(f"/api/courses/{course['id']}/reorient", json=body).status_code == 403
    # Attentes vides ou niveaux inversés : refusés.
    url = f"/api/courses/{course['id']}/reorient"
    assert client.post(url, json={"brief": "  "}).status_code == 422
    bad = {"brief": NEW_BRIEF, "level": "expert", "level_end": "debutant"}
    assert client.post(url, json=bad).status_code == 422

    finish_course(client, course["id"])
    fake_provider.responses.append({"allowed": True, "reason": "Sujet général."})
    assert client.post(f"/api/courses/{course['id']}/publish").status_code == 200
    calls = len(fake_provider.prompts)
    for path, payload in (("reframe", {}), ("reorient", body)):
        refused = client.post(f"/api/courses/{course['id']}/{path}", json=payload)
        assert refused.status_code == 409 and "avant de le publier" in refused.json()["detail"]
    assert len(fake_provider.prompts) == calls


def test_reorient_waits_for_running_generation(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    from app.courses.jobs import jobs

    course = _course(client, fake_provider)
    lesson = next(le for le in _lessons(course) if le["kind"] == "lesson")
    jobs.start_lesson(lesson["id"])
    try:
        refused = client.post(f"/api/courses/{course['id']}/reorient", json={"brief": NEW_BRIEF})
        assert refused.status_code == 409
    finally:
        jobs.end_lesson(lesson["id"])


def test_publication_requires_the_author_to_finish_the_course(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _course(client, fake_provider, full=True)
    steps = [le for le in _lessons(course) if le["kind"] != "recap"]
    assert course["author_steps_left"] == len(steps)
    url = f"/api/courses/{course['id']}/publish"
    calls = len(fake_provider.prompts)
    refused = client.post(url)
    assert refused.status_code == 422 and f"{len(steps)} étapes" in refused.json()["detail"]
    assert len(fake_provider.prompts) == calls  # refus avant de solliciter l'IA

    # Le résumé express n'est pas demandé ; tout le reste l'est.
    finish_course(client, course["id"])
    done = client.get(f"/api/courses/{course['id']}").json()
    assert done["author_steps_left"] == 0

    # Leçon réécrite de zéro depuis : à refaire avant de publier.
    first = next(le for le in steps if le["kind"] == "lesson")
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{first['id']}/generate?force=true")
    assert client.get(f"/api/courses/{course['id']}").json()["author_steps_left"] == 1
    refused = client.post(url)
    assert refused.status_code == 422 and "1 étape." in refused.json()["detail"]
    _done(client, first["id"])

    fake_provider.responses.append({"allowed": True, "reason": "Sujet général."})
    assert client.post(url).json()["visibility"] == "public"

    # Un lecteur ne voit pas ce compteur.
    other = new_client("curieux@example.com")
    assert other.get(f"/api/courses/{course['id']}").json()["author_steps_left"] is None


def test_ai_keeps_parts_that_still_fit_with_their_content_and_progress(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course(client, fake_provider, full=True)
    level = course["levels"][0]
    kept = next(m for m in level["modules"] if m["title"] == "Les bases")
    dropped = next(m for m in level["modules"] if m["title"] == "La loi d'Ohm")
    kept_lesson = kept["lessons"][0]
    # On avance dans l'ordre : toute la première section, puis la suivante.
    for lesson in kept["lessons"]:
        _done(client, lesson["id"])
    _done(client, dropped["lessons"][0]["id"])
    url = f"/api/courses/{course['id']}/reorient"

    # Nouveau parcours intermédiaire → avancé. L'IA garde la partie n° 1 (« Les bases » ; un
    # numéro inconnu et un doublon sont ignorés), qui va dans le niveau le plus proche.
    keep = {"keep": [1, 1, 7], "reason": "Les bases servent toujours."}
    fake_provider.responses.extend(
        [keep, outline("intermediaire", "avance"), LEVEL_PLAN, LEVEL_PLAN]
    )
    body = {"brief": NEW_BRIEF, "level": "intermediaire", "level_end": "avance"}
    assert client.post(url, json=body).status_code == 202
    choice = fake_provider.prompts[-4]
    # L'IA voit les parties écrites, numérotées, et les nouvelles attentes.
    assert "1. « Les bases »" in choice and "2. « La loi d'Ohm »" in choice
    assert "Arduino" in choice and "<parties_existantes>" in choice
    plan_prompts = fake_provider.prompts[-3:]
    # L'IA sait ce qui est gardé, au découpage et dans le plan du niveau qui le reçoit.
    assert all("<parties_gardees>" in p and "« Les bases »" in p for p in plan_prompts[:2])
    assert "déjà dans cette étape" in plan_prompts[1]
    assert "<parties_gardees>" not in plan_prompts[2]

    after = client.get(f"/api/courses/{course['id']}").json()
    first, second = after["levels"]
    titles = [m["title"] for m in first["modules"]]
    # Résumé express, partie gardée, puis le nouveau plan, puis l'examen.
    assert titles[:2] == ["Résumé express", "Les bases"] and titles[-1] == "Examen du niveau"
    moved = first["modules"][1]
    assert [le["id"] for le in moved["lessons"]] == [le["id"] for le in kept["lessons"]]
    assert moved["lessons"][0]["generated"] and moved["lessons"][0]["completed"]
    assert kept["id"] not in [m["id"] for m in second["modules"]]
    # Seule la progression sur la partie gardée reste.
    assert after["lessons_completed"] == len(kept["lessons"])
    lesson = client.get(f"/api/lessons/{kept_lesson['id']}").json()
    assert lesson["level"] == "intermediaire" and lesson["blocks"]
    assert after["author_steps_left"] == after["lessons_total"] - 2 - len(kept["lessons"])


def test_kept_part_from_a_branch_joins_the_common_trunk(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    def module(title: str, branch: str | None = None) -> dict[str, Any]:
        lessons = [{"title": f"{title} {i}", "summary": "…"} for i in (1, 2)]
        return {"title": title, "objectives": ["Savoir"], "lessons": lessons, "branch": branch}

    branched = {
        "modules": [
            module("Les bases"),
            module("Diodes", "Électronique"),
            module("Lignes", "Énergie"),
        ]
    }
    fake_provider.responses.extend([PLAN[0], branched])
    created = client.post("/api/courses", json={"topic": "électricité"}).json()
    course = client.get(f"/api/courses/{created['id']}").json()
    diodes = next(m for m in course["levels"][0]["modules"] if m["title"] == "Diodes")
    assert diodes["branch"] == "Électronique"
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{diodes['lessons'][0]['id']}/generate")

    fake_provider.responses.extend([{"keep": [1]}, *PLAN])
    url = f"/api/courses/{course['id']}/reorient"
    assert client.post(url, json={"brief": NEW_BRIEF}).status_code == 202
    after = client.get(f"/api/courses/{course['id']}").json()
    moved = after["levels"][0]["modules"][1]
    assert moved["id"] == diodes["id"] and moved["branch"] is None


def test_kept_parts_from_two_levels_keep_the_old_order(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend([outline("debutant", "intermediaire"), LEVEL_PLAN, LEVEL_PLAN])
    created = client.post(
        "/api/courses", json={"topic": "électricité", "level_end": "intermediaire"}
    ).json()
    course = client.get(f"/api/courses/{created['id']}").json()
    # Rang 2 dans le 1er niveau, rang 1 dans le 2e : l'ordre du cours doit l'emporter.
    first = course["levels"][0]["modules"][2]
    second = course["levels"][1]["modules"][1]
    for m in (first, second):
        fake_provider.responses.append(LESSON)
        client.post(f"/api/lessons/{m['lessons'][0]['id']}/generate")

    # Nouveau cours à un seul niveau : les deux parties gardées y vont.
    fake_provider.responses.extend([{"keep": [2, 1]}, outline("intermediaire"), LEVEL_PLAN])
    body = {"brief": NEW_BRIEF, "level": "intermediaire"}
    assert client.post(f"/api/courses/{course['id']}/reorient", json=body).status_code == 202
    after = client.get(f"/api/courses/{course['id']}").json()
    ids = [m["id"] for m in after["levels"][0]["modules"]]
    assert ids[1:3] == [first["id"], second["id"]]


def test_keep_choice_is_remembered_when_the_new_plan_is_retried(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course(client, fake_provider, full=True)
    url = f"/api/courses/{course['id']}/reorient"
    for keep in ([], [1]):
        # Choix fait, puis plan raté (plus de réponse) : l'ancien contenu reste.
        fake_provider.responses.append({"keep": keep})
        assert client.post(url, json={"brief": NEW_BRIEF}).status_code == 202
        assert client.get(f"/api/courses/{course['id']}").json()["status"] == "failed"
        # « Relancer » refait le plan sans redemander le choix à l'IA.
        calls = len(fake_provider.prompts)
        fake_provider.responses.extend(PLAN)
        client.post(f"/api/courses/{course['id']}/generate")
        assert len(fake_provider.prompts) == calls + len(PLAN)
        assert all("<parties_existantes>" not in p for p in fake_provider.prompts[calls:])
        after = client.get(f"/api/courses/{course['id']}").json()
        assert after["status"] == "ready"
        modules = [m["title"] for m in after["levels"][0]["modules"]]
        # Partie n° 1 gardée : « Les bases » en double (gardée + nouveau plan).
        assert modules.count("Les bases") == (2 if keep else 1)
        # Remet du contenu écrit pour le tour suivant.
        fake_provider.responses.extend(LEVEL_CONTENT)
        client.post(f"/api/courses/{course['id']}/generate")


def test_reframe_discussion_reads_the_course_sources(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    upload = client.post(
        "/api/documents",
        files={"file": ("poly.md", b"# Partie A\nLes ponts de Wheatstone.")},
    )
    fake_provider.responses.extend(PLAN)
    created = client.post(
        "/api/courses", json={"topic": "électricité", "document_ids": [upload.json()["id"]]}
    )
    assert created.status_code == 201, created.text
    fake_provider.responses.append({"reply": "Je peux aller plus loin.", "ready": False})
    body = {"messages": [{"role": "user", "content": "Trop court"}]}
    assert client.post(f"/api/courses/{created.json()['id']}/reframe", json=body).status_code == 200
    prompt = fake_provider.prompts[-1]
    assert "<cours_actuel>" in prompt
    assert "<extraits>" in prompt and "ponts de Wheatstone" in prompt
