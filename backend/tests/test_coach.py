"""Révision menée par l'assistant (ASR-*)."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.coach import service as coach_service
from tests.conftest import LESSON, PLAN, FakeProvider
from tests.test_open_answer import OPEN, _grade


def _step(message: str = "On révise.", **extra: Any) -> dict[str, Any]:
    return {
        "message": message,
        "blocks": [],
        "lesson_ids": [],
        "suggestions": ["Plus vite", "Réexplique"],
        "done": False,
        "plan": [],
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
    assert "Phase actuelle : diagnostic" in prompt
    assert "ce qu'il sait déjà" in prompt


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


LONG_QUIZ = {
    "type": "quiz",
    "question": "Pourquoi indexer une colonne ?",
    "choices": [
        "Pour accélérer les recherches sur cette colonne en évitant de parcourir toute la table",
        "Par habitude",
        "Pour rien",
    ],
    "correct_index": 0,
    "explanation": "Un index évite le parcours complet.",
}
BROKEN_QUIZ = {**QUIZ, "correct_index": 7}


def test_a_long_right_answer_is_allowed_and_a_broken_block_dropped_alone(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course(client, fake_provider)
    # Une bonne réponse plus longue, une fois : permis (comme les parenthèses).
    fake_provider.responses.append(_step(blocks=[LONG_QUIZ]))
    first = client.post(f"/api/courses/{course['id']}/coach", json={})
    assert first.status_code == 201, first.text
    coach = first.json()["session"]
    url = f"/api/coach/{coach['id']}/turns"

    # Deux fois la plus longue dans le tour : renvoyé à l'IA, puis accepté au dernier essai.
    fake_provider.responses.extend([_step(blocks=[LONG_QUIZ, LONG_QUIZ])] * 2)
    second = client.post(url, json={"message": "Suite"})
    assert second.status_code == 200, second.text
    assert len(second.json()["session"]["turns"][-1]["blocks"]) == 2
    assert "nettement le plus long" in fake_provider.prompts[-1]

    # Un QCM faux aux deux essais : retiré seul, le reste du tour est gardé.
    fake_provider.responses.extend([_step(blocks=[BROKEN_QUIZ, QUIZ])] * 2)
    third = client.post(url, json={"message": "Suite"})
    assert third.status_code == 200, third.text
    last = third.json()["session"]["turns"][-1]
    assert last["blocks"] == [QUIZ]
    # L'élève sait qu'un exercice a été retiré et peut en redemander un.
    assert last["content"].endswith(coach_service.DROPPED_NOTE)
    assert last["suggestions"][0] == coach_service.ANOTHER_EXERCISE
    # Des suggestions mal typées restent refusées, comme au premier essai.
    with pytest.raises(ValidationError):
        coach_service.LenientCoachStep.model_validate(
            {**_step(blocks=[BROKEN_QUIZ]), "suggestions": "Plus vite"}
        )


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


def test_diagnostic_ends_with_a_plan_that_orders_the_revision(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course(client, fake_provider)
    first, second, third = _lesson_ids(course)
    fake_provider.responses.append(_step("Que sais-tu déjà ?", blocks=[QUIZ]))
    coach = client.post(f"/api/courses/{course['id']}/coach", json={}).json()["session"]
    assert (coach["phase"], coach["plan"]) == ("diagnostic", [])
    url = f"/api/coach/{coach['id']}/turns"

    plan = [
        {"lesson_id": third, "priority": "essentiel", "reason": "Tombe à chaque examen."},
        {"lesson_id": 9999, "priority": "essentiel", "reason": "Pas dans le cours."},
        {"lesson_id": first, "priority": "point_faible", "reason": "Raté au test."},
        {"lesson_id": third, "priority": "acquis", "reason": "Doublon."},
    ]
    fake_provider.responses.append(_step("Voici ton plan.", plan=plan, lesson_ids=[third]))
    body = client.post(url, json={"results": [{"index": 0, "correct": False}]}).json()["session"]
    assert body["phase"] == "revision"
    assert [(p["lesson_id"], p["priority"], p["covered"]) for p in body["plan"]] == [
        (third, "essentiel", True),
        (first, "point_faible", False),
    ]
    assert body["plan"][0]["title"] == "U = RI"

    # Le tour suivant suit le plan : il est dans la consigne, et la leçon suivante du plan
    # (avant celles qu'il ne cite pas) est dans le contenu donné à l'IA.
    fake_provider.responses.append(_step())
    client.post(url, json={"message": "Continue"})
    prompt = fake_provider.prompts[-1]
    assert "Phase actuelle : révision. Plan de révision suivi" in prompt
    assert f"1. [L{third}] U = RI (essentiel) : Tombe à chaque examen. · déjà révisée" in prompt
    assert f"2. [L{first}] Le courant (point_faible)" in prompt
    assert prompt.index(f"[L{first}] Le courant\n") < prompt.index(f"[L{second}] La tension\n")


def test_diagnostic_is_kept_short_and_can_be_skipped(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course(client, fake_provider)
    fake_provider.responses.append(_step())
    coach = client.post(f"/api/courses/{course['id']}/coach", json={}).json()["session"]
    for _ in range(3):
        fake_provider.responses.append(_step())
        client.post(f"/api/coach/{coach['id']}/turns", json={"message": "Je ne sais pas"})
    assert "assez duré" not in fake_provider.prompts[-1]
    fake_provider.responses.append(_step())  # 7 tours déjà joués : il faut le plan
    client.post(f"/api/coach/{coach['id']}/turns", json={"message": "Je ne sais pas"})
    assert "assez duré" in fake_provider.prompts[-1]

    fake_provider.responses.append(_step())
    skipped = client.post(f"/api/courses/{course['id']}/coach", json={"diagnostic": False})
    assert skipped.json()["session"]["phase"] == "revision"
    assert "réviser tout de suite : fais le plan" in fake_provider.prompts[-1]


def test_open_answers_are_graded_by_the_ai(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _course(client, fake_provider)
    fake_provider.responses.append(_step(blocks=[QUIZ, OPEN]))
    coach = client.post(f"/api/courses/{course['id']}/coach", json={}).json()["session"]
    url = f"/api/coach/{coach['id']}/open-answer"

    fake_provider.responses.append(_grade(80))
    graded = client.post(url, json={"index": 1, "answer": "Le café Lumière et le tram."})
    assert graded.status_code == 200, graded.text
    assert graded.json()["correct"] is True
    assert "Le café Lumière et le tram." in fake_provider.prompts[-1]

    assert client.post(url, json={"index": 0, "answer": "x"}).status_code == 404  # un QCM
    assert client.post(url, json={"index": 5, "answer": "x"}).status_code == 404
    other = new_client("autre@exemple.fr")
    assert other.post(url, json={"index": 1, "answer": "x"}).status_code == 404

    # Le résultat compte comme les autres exercices.
    fake_provider.responses.append(_step())
    sent = client.post(
        f"/api/coach/{coach['id']}/turns",
        json={"results": [{"index": 1, "correct": True, "given": "Le café et le tram."}]},
    )
    assert sent.json()["session"]["correct"] == 1


def test_open_answers_with_an_image_are_refused(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course(client, fake_provider)
    image = {**OPEN, "image": {"query": "rue", "alt": "Une rue"}}
    fake_provider.responses.extend([_step(blocks=[image]), _step(blocks=[image])])
    sent = client.post(f"/api/courses/{course['id']}/coach", json={})
    # Refusée aux deux essais : la question est retirée, le reste du tour est gardé.
    assert sent.status_code == 201, sent.text
    # Tous les blocs retirés : le tour reste, avec la note et la relance.
    assert sent.json()["session"]["turns"][0]["blocks"] == []
    assert "Un autre exercice" in sent.json()["session"]["turns"][0]["suggestions"]
    assert "image et deep_work à null" in fake_provider.prompts[-1]


SHEET = "# Fiche : circuits\n\n## La loi d'Ohm\n\n$U = RI$ : la tension est proportionnelle."


def test_revision_sheet_is_written_then_changed_on_request(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _course(client, fake_provider)
    fake_provider.responses.append(_step(blocks=[QUIZ]))
    coach = client.post(f"/api/courses/{course['id']}/coach", json={}).json()["session"]
    url = f"/api/coach/{coach['id']}/sheet"

    fake_provider.responses.append({"markdown": SHEET})
    written = client.post(url, json={})
    assert written.status_code == 200, written.text
    assert written.json()["sheet"] == SHEET
    assert "Unité de la tension ?" in fake_provider.prompts[-1]  # la séance sert à la fiche

    fake_provider.responses.append({"markdown": SHEET + "\n\n## Exemple\n\n20 Ω, 0,5 A : 10 V."})
    changed = client.post(url, json={"request": "Ajoute un exemple chiffré"}).json()
    assert changed["sheet"].endswith("10 V.")
    prompt = fake_provider.prompts[-1]
    assert f"<fiche_actuelle>\n{SHEET}\n</fiche_actuelle>" in prompt
    assert "<demande>\nAjoute un exemple chiffré\n</demande>" in prompt

    fake_provider.responses.extend([{"markdown": "trop court"}] * 2)
    assert client.post(url, json={}).status_code == 424
    assert client.get(f"/api/coach/{coach['id']}").json()["sheet"].endswith("10 V.")
    assert new_client("autre@exemple.fr").post(url, json={}).status_code == 404


def test_race_keeps_the_best_result_and_gives_xp_once(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _course(client, fake_provider)
    fake_provider.responses.append(_step())
    coach = client.post(f"/api/courses/{course['id']}/coach", json={}).json()["session"]
    url = f"/api/coach/{coach['id']}/race"
    assert client.post(f"{url}/result", json={"correct": 1, "seconds": 9}).status_code == 409

    fake_provider.responses.extend([{"questions": [QUIZ] * 5}] * 2)  # trop peu de questions
    assert client.post(url).status_code == 424
    fake_provider.responses.append({"questions": [QUIZ] * 8})
    race = client.post(url).json()["race"]
    assert (len(race["questions"]), race["best"]) == (8, None)

    first = client.post(f"{url}/result", json={"correct": 6, "seconds": 40}).json()
    assert first["best"] is True
    assert first["session"]["race"]["best"] == {"correct": 6, "total": 8, "seconds": 40}
    slower = client.post(f"{url}/result", json={"correct": 6, "seconds": 55}).json()
    assert slower["best"] is False
    faster = client.post(f"{url}/result", json={"correct": 6, "seconds": 31.25}).json()
    assert faster["session"]["race"]["best"]["seconds"] == 31.2
    assert client.post(f"{url}/result", json={"correct": 9, "seconds": 9}).status_code == 409
    assert client.get("/api/learning").json()["total_xp"] == 6  # une fois
    # Temps impossible (moins d'une demi-seconde par question) : refusé.
    assert client.post(f"{url}/result", json={"correct": 8, "seconds": 3}).status_code == 409
    # Nouvelle course : le meilleur résultat reste, l'XP n'est pas redonnée dans la séance.
    fake_provider.responses.append({"questions": [QUIZ] * 8})
    again = client.post(url).json()["race"]
    assert again["best"]["seconds"] == 31.2
    perfect = client.post(f"{url}/result", json={"correct": 8, "seconds": 20}).json()
    assert perfect["best"] and perfect["session"]["race"]["best"]["correct"] == 8
    assert client.get("/api/learning").json()["total_xp"] == 6

    assert new_client("autre@exemple.fr").post(url).status_code == 404


def test_nothing_to_revise_is_a_conflict_not_a_crash(
    client: TestClient, fake_provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    course = _course(client, fake_provider)
    # Plan encore sans leçon (cours en cours de création, niveau pas encore planifié).
    monkeypatch.setattr(coach_service, "scope_lessons", lambda course, level: [])
    sent = client.post(f"/api/courses/{course['id']}/coach", json={})
    assert sent.status_code == 409
    assert "Rien à réviser" in sent.json()["detail"]
    assert client.get(f"/api/courses/{course['id']}/coach").json() == []


MINI = {
    "title": "Électricité en 5 minutes",
    "blocks": [
        {
            "type": "text",
            "markdown": "**Courant** : des charges qui circulent dans un circuit fermé.",
        },
        {"type": "math", "latex": "U = R I", "caption": "La loi d'Ohm"},
        {"type": "text", "markdown": "**Piège** : l'ampèremètre se branche en série."},
    ],
    "test": [QUIZ] * 6,
}


def test_mini_course_condenses_everything_then_tests_it(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _course(client, fake_provider)
    fake_provider.responses.append(_step())
    coach = client.post(f"/api/courses/{course['id']}/coach", json={}).json()["session"]
    url = f"/api/coach/{coach['id']}/mini"
    assert coach["mini"] is None
    assert client.post(f"{url}/result", json={"correct": 1, "total": 6}).status_code == 409

    # Un exercice dans la partie cours, ou trop peu de questions : refusé.
    bad = {**MINI, "blocks": [*MINI["blocks"], QUIZ]}
    fake_provider.responses.extend([bad, {**MINI, "test": [QUIZ] * 3}])
    assert client.post(url).status_code == 424
    # Une question fautive aux deux essais : retirée seule, il en reste assez.
    telling = {**MINI, "test": [*MINI["test"], BROKEN_QUIZ]}
    fake_provider.responses.extend([telling, telling])
    mini = client.post(url).json()["mini"]
    assert (mini["title"], len(mini["blocks"]), len(mini["test"]), mini["best"]) == (
        "Électricité en 5 minutes",
        3,
        6,
        None,
    )
    assert "<lecons>" in fake_provider.prompts[-1]

    first = client.post(f"{url}/result", json={"correct": 4, "total": 6}).json()
    assert first["best"] and first["session"]["mini"]["best"] == {"correct": 4, "total": 6}
    worse = client.post(f"{url}/result", json={"correct": 3, "total": 6}).json()
    assert not worse["best"]
    assert client.post(f"{url}/result", json={"correct": 7, "total": 6}).status_code == 409
    # Score d'un test qui n'est plus celui du mini cours (réécrit entre-temps) : refusé.
    assert client.post(f"{url}/result", json={"correct": 5, "total": 8}).status_code == 409
    assert client.get("/api/learning").json()["total_xp"] == 4  # une fois par séance

    # Réécrit : le meilleur score reste, pas de nouvelles XP.
    fake_provider.responses.append(MINI)
    assert client.post(url).json()["mini"]["best"]["correct"] == 4
    client.post(f"{url}/result", json={"correct": 6, "total": 6})
    assert client.get("/api/learning").json()["total_xp"] == 4

    other = new_client("autre@exemple.fr")
    assert other.post(url).status_code == 404
    assert other.post(f"{url}/result", json={"correct": 1, "total": 6}).status_code == 404
