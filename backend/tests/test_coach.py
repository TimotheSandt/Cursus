"""Révision menée par l'assistant (ASR-*)."""

from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient

from tests.conftest import LESSON, PLAN, FakeProvider


def _step(message: str = "On révise.", **extra: Any) -> dict[str, Any]:
    return {
        "message": message,
        "blocks": [],
        "lesson_ids": [],
        "suggestions": ["Plus vite", "Réexplique"],
        "done": False,
        "remember": [],
        **extra,
    }


QUIZ = {
    "type": "quiz",
    "question": "Unité de la tension ?",
    "choices": ["Volt", "Ohm", "Ampère"],
    "correct_index": 0,
    "explanation": "La tension se mesure en volts.",
}


def _course(client: TestClient, fake: FakeProvider) -> dict[str, Any]:
    fake.responses.extend(PLAN)
    created = client.post("/api/courses", json={"topic": "électricité"}).json()
    return client.get(f"/api/courses/{created['id']}").json()  # type: ignore[no-any-return]


def _lesson_ids(course: dict[str, Any]) -> list[int]:
    return [
        le["id"]
        for m in course["levels"][0]["modules"]
        for le in m["lessons"]
        if le["kind"] == "lesson"
    ]


def test_start_gives_the_plan_profile_and_pace_to_the_ai(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course(client, fake_provider)
    first = _lesson_ids(course)[0]
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{first}/generate")

    fake_provider.responses.append(
        _step("Salut ! On commence par le courant.", blocks=[QUIZ], lesson_ids=[first, 9999])
    )
    sent = client.post(
        f"/api/courses/{course['id']}/coach", json={"pace": "rapide", "goal": "la loi d'Ohm"}
    )
    assert sent.status_code == 201, sent.text
    body = sent.json()["session"]
    assert body["scope"] == "Tout le cours"
    assert body["pace"] == "rapide"
    assert body["covered"] == 1 and body["total"] == 3
    assert body["covered_ids"] == [first]  # 9999 n'est pas une leçon du cours : ignorée
    [turn] = body["turns"]
    assert turn["role"] == "assistant"
    assert turn["blocks"][0]["type"] == "quiz"
    assert turn["suggestions"] == ["Plus vite", "Réexplique"]

    prompt = fake_provider.prompts[-1]
    assert f"[L{first}] Le courant" in prompt
    assert "RAPIDE" in prompt
    assert "la loi d'Ohm" in prompt
    assert "QCM : Unité de la résistance ? (réponse : Ohm)" in prompt  # contenu de la leçon
    assert "<profil>" in prompt
    assert "début de la séance" in prompt


def test_results_are_checked_counted_and_shown_to_the_ai(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course(client, fake_provider)
    fake_provider.responses.append(_step(blocks=[{"type": "text", "markdown": "x"}, QUIZ]))
    coach = client.post(f"/api/courses/{course['id']}/coach", json={}).json()["session"]
    url = f"/api/coach/{coach['id']}/turns"

    # Le bloc 0 est un texte, pas un exercice ; le bloc 5 n'existe pas.
    for index in (0, 5):
        bad = client.post(url, json={"results": [{"index": index, "correct": True}]})
        assert bad.status_code == 409
    assert client.post(url, json={}).status_code == 422

    fake_provider.responses.append(_step("Presque ! La tension se mesure en volts."))
    sent = client.post(
        url,
        json={"results": [{"index": 1, "correct": False, "given": "Ohm"}], "pace": "approfondi"},
    )
    assert sent.status_code == 200, sent.text
    body = sent.json()["session"]
    assert (body["correct"], body["answered"], body["pace"]) == (0, 1, "approfondi")
    assert [t["role"] for t in body["turns"]] == ["assistant", "user", "assistant"]
    prompt = fake_provider.prompts[-1]
    assert "exercice 2 : faux (réponse : Ohm)" in prompt
    assert "APPROFONDI" in prompt
    assert "Unité de la tension ?" in prompt  # l'exercice posé est dans l'historique

    # Plus d'exercice en attente : le dernier tour n'en a pas.
    again = client.post(url, json={"results": [{"index": 1, "correct": True}]})
    assert again.status_code == 409


def test_finish_makes_a_review_and_closes_the_session(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course(client, fake_provider)
    fake_provider.responses.append(_step(blocks=[QUIZ]))
    coach = client.post(f"/api/courses/{course['id']}/coach", json={}).json()["session"]
    fake_provider.responses.append(
        _step(
            "Bilan : la tension est acquise.",
            done=True,
            remember=[{"kind": "skill", "text": "Connaît l'unité de la tension.", "domain": None}],
        )
    )
    sent = client.post(
        f"/api/coach/{coach['id']}/turns",
        json={"results": [{"index": 0, "correct": True, "given": "Volt"}], "finish": True},
    )
    body = sent.json()
    assert body["session"]["status"] == "done"
    assert body["session"]["correct"] == 1
    assert [n["text"] for n in body["remembered"]] == ["Connaît l'unité de la tension."]
    assert "fais le bilan" in fake_provider.prompts[-1]
    # Le bilan connaît la dernière réponse de l'élève.
    assert "exercice 1 : juste (réponse : Volt)" in fake_provider.prompts[-1]
    # Une bonne réponse rapporte de l'XP.
    assert client.get("/api/learning").json()["total_xp"] == 1

    listed = client.get(f"/api/courses/{course['id']}/coach").json()
    assert [(s["id"], s["status"]) for s in listed] == [(coach["id"], "done")]


def test_invalid_ai_blocks_are_refused_and_nothing_is_saved(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course(client, fake_provider)
    sandbox = {
        "type": "sandbox",
        "title": "x",
        "html": "<p>",
        "height": 300,
        "is_exercise": False,
        "instructions": "x",
    }
    fake_provider.responses.extend([_step(blocks=[sandbox]), _step(blocks=[QUIZ] * 4)])
    sent = client.post(f"/api/courses/{course['id']}/coach", json={})
    assert sent.status_code == 424, sent.text
    assert client.get(f"/api/courses/{course['id']}/coach").json() == []


def test_scope_can_be_one_level(client: TestClient, fake_provider: FakeProvider) -> None:
    course = _course(client, fake_provider)
    level = course["levels"][0]
    fake_provider.responses.append(_step())
    sent = client.post(f"/api/courses/{course['id']}/coach", json={"level_id": level["id"]})
    assert sent.json()["session"]["scope"] == level["title"]
    assert "Révision de le niveau / chapitre" in fake_provider.prompts[-1]
    unknown = client.post(f"/api/courses/{course['id']}/coach", json={"level_id": 999})
    assert unknown.status_code == 404


def test_sessions_are_private_to_their_account(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _course(client, fake_provider)
    fake_provider.responses.append(_step())
    coach = client.post(f"/api/courses/{course['id']}/coach", json={}).json()["session"]

    other = new_client("autre@exemple.fr")
    assert other.get(f"/api/coach/{coach['id']}").status_code == 404
    assert other.post(f"/api/coach/{coach['id']}/turns", json={"message": "x"}).status_code == 404
    assert other.delete(f"/api/coach/{coach['id']}").status_code == 404
    assert other.get(f"/api/courses/{course['id']}/coach").status_code == 404
    assert other.post(f"/api/courses/{course['id']}/coach", json={}).status_code == 404

    assert client.delete(f"/api/coach/{coach['id']}").status_code == 204
    assert client.get(f"/api/coach/{coach['id']}").status_code == 404


def test_a_turn_played_twice_counts_once(client: TestClient, fake_provider: FakeProvider) -> None:
    """Deux envois du même tour : le second, arrivé pendant que l'IA répondait au premier,
    est refusé sans rien compter (ici simulé en jouant le tour pendant l'appel à l'IA)."""
    course = _course(client, fake_provider)
    fake_provider.responses.append(_step(blocks=[QUIZ]))
    coach = client.post(f"/api/courses/{course['id']}/coach", json={}).json()["session"]
    url = f"/api/coach/{coach['id']}/turns"
    answer = {"results": [{"index": 0, "correct": True}]}

    original = fake_provider.complete_json
    calls = 0

    async def twice(system: str, prompt: str, schema: dict[str, Any]) -> Any:
        nonlocal calls
        calls += 1
        if calls == 1:  # pendant ce premier appel, l'autre envoi est joué jusqu'au bout
            fake_provider.responses.insert(1, _step("Second."))
            assert client.post(url, json=answer).status_code == 200
        return await original(system, prompt, schema)

    fake_provider.complete_json = twice  # type: ignore[method-assign]
    fake_provider.responses.append(_step("Premier."))
    late = client.post(url, json=answer)
    assert late.status_code == 409, late.text
    body = client.get(f"/api/coach/{coach['id']}").json()
    assert (body["correct"], body["answered"], len(body["turns"])) == (1, 1, 3)
