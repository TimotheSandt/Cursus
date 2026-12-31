"""Suggestions relues par l'IA, confiance par domaine, mémoire globale et par compte,
leçons adaptées à un compte."""

import copy
from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient

from tests.conftest import LESSON, PLAN, FakeProvider


def _course(client: TestClient, fake: FakeProvider, topic: str = "électricité") -> dict:  # type: ignore[type-arg]
    fake.responses.extend(PLAN)
    created = client.post("/api/courses", json={"topic": topic}).json()
    return client.get(f"/api/courses/{created['id']}").json()  # type: ignore[no-any-return]


def _lesson(client: TestClient, fake: FakeProvider, topic: str = "électricité") -> int:
    course = _course(client, fake, topic)
    lesson_id: int = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    fake.responses.append(LESSON)
    client.post(f"/api/lessons/{lesson_id}/generate")
    return lesson_id


def _review(
    verdict: str, note: str = "", general: bool = False, domain: str = "électricité"
) -> dict[str, Any]:
    return {
        "verdict": verdict,
        "domain": domain,
        "reason": f"Verdict : {verdict}.",
        "note": note,
        "general": general,
    }


def _suggest(client: TestClient, kind: str, text: str, **ids: int) -> dict:  # type: ignore[type-arg]
    response = client.post("/api/suggestions", json={"kind": kind, "text": text, **ids})
    assert response.status_code == 202, response.text
    return client.get("/api/suggestions").json()[0]  # type: ignore[no-any-return]


def test_content_suggestion_is_reviewed_and_trust_grows_per_domain(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    lesson_id = _lesson(client, fake_provider)
    fake_provider.responses.append(
        _review("accepted", "La résistance se mesure en ohms (Ω).", general=True)
    )
    first = _suggest(client, "content", "L'unité devrait avoir son symbole Ω.", lesson_id=lesson_id)
    assert first["status"] == "accepted"
    assert first["domain"] == "électricité" and first["reason"] == "Verdict : accepted."
    prompt = fake_provider.prompts[-2]  # le dernier appel applique la suggestion à la leçon
    assert "Leçon concernée : Le courant" in prompt
    assert "QCM : Unité de la résistance ?" in prompt
    assert "« L'unité devrait avoir son symbole Ω. »" in prompt
    assert "0.50 en tout, sur 0 suggestion" in prompt  # inconnu : confiance neutre

    profile = client.get("/api/profile").json()
    assert profile["trust"] == [
        {"domain": "électricité", "score": 0.667, "reviewed": 1, "accepted": 1}
    ]
    assert [(n["kind"], n["domain"]) for n in profile["notes"]] == [("content", "électricité")]
    # Pas encore assez de suggestions relues pour la mémoire commune.
    assert client.get("/api/memory/global").json() == []

    # Après 3 suggestions justes dans ce domaine, une nouvelle correction devient commune.
    for i in range(3):
        fake_provider.responses.append(_review("accepted", f"Fait vérifié n° {i}.", general=True))
        _suggest(client, "content", f"Remarque juste n° {i}", lesson_id=lesson_id)
    assert "électricité" in fake_provider.prompts[-2]  # domaine déjà connu proposé à l'IA
    shared = client.get("/api/memory/global").json()
    assert [n["text"] for n in shared] == ["Fait vérifié n° 2."]

    # Une erreur fait baisser la confiance ; rien n'est retenu.
    fake_provider.responses.append(_review("rejected"))
    _suggest(client, "content", "La tension se mesure en ampères.", lesson_id=lesson_id)
    trust = client.get("/api/profile").json()["trust"][0]
    assert trust["reviewed"] == 5 and trust["accepted"] == 4
    assert trust["score"] == round(5 / 7, 3)
    assert len(client.get("/api/profile").json()["notes"]) == 4


def test_general_but_untrusted_or_partial_corrections_stay_personal(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    lesson_id = _lesson(client, fake_provider)
    fake_provider.responses.append(_review("partial", "Précision utile.", general=True))
    assert _suggest(client, "content", "Il manque un détail.", lesson_id=lesson_id)["status"] == (
        "partial"
    )
    assert client.get("/api/memory/global").json() == []
    assert client.get("/api/profile").json()["trust"][0]["score"] == round(1.5 / 3, 3)


def test_pedagogy_suggestions_feed_personal_and_global_memory(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    fake_provider.responses.append(
        _review(
            "accepted", "J'apprends mieux avec des exemples de la vie courante.", False, "méthode"
        )
    )
    _suggest(client, "pedagogy", "Plus d'exemples concrets s'il te plaît")
    fake_provider.responses.append(
        _review("accepted", "Commencer chaque leçon par une énigme.", True, "méthode")
    )
    _suggest(client, "pedagogy", "Les énigmes au début donnent envie")

    kinds = sorted(n["kind"] for n in client.get("/api/profile").json()["notes"])
    assert kinds == ["preference", "preference"]
    shared = client.get("/api/memory/global").json()
    assert [(n["kind"], n["text"]) for n in shared] == [
        ("pedagogy", "Commencer chaque leçon par une énigme.")
    ]
    # La pédagogie ne compte pas dans la confiance sur le contenu.
    assert client.get("/api/profile").json()["trust"] == []

    # Le prochain cours de l'élève tient compte de sa préférence et de la bonne pratique…
    _course(client, fake_provider, "optique")
    plan_prompt = fake_provider.prompts[-1]
    assert "Comment cet élève aime apprendre :\n- J'apprends mieux" in plan_prompt
    assert "- Commencer chaque leçon par une énigme." in plan_prompt
    # … un autre compte n'a que la bonne pratique commune.
    other = new_client("ami@example.com")
    fake_provider.responses.extend(PLAN)
    other.post("/api/courses", json={"topic": "chimie"})
    assert "Commencer chaque leçon par une énigme." in fake_provider.prompts[-1]
    assert "J'apprends mieux" not in fake_provider.prompts[-1]


def test_lesson_regeneration_uses_accepted_remarks_and_topic_corrections(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    lesson_id = _lesson(client, fake_provider)
    fake_provider.responses.append(_review("accepted", "Le symbole de l'ohm est Ω."))
    _suggest(client, "content", "Il faudrait le symbole Ω.", lesson_id=lesson_id)

    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{lesson_id}/generate?force=true")
    prompt = fake_provider.prompts[-1]
    assert (
        "Corrections et remarques validées sur ce sujet :\n- Le symbole de l'ohm est Ω." in prompt
    )
    assert "version précédente de cette leçon (corrige ces points) :\n- Il faudrait le symbole" in (
        prompt
    )

    # Sujet sans rapport : la correction n'est pas reprise.
    _course(client, fake_provider, "histoire romaine")
    assert "Le symbole de l'ohm" not in fake_provider.prompts[-1]


def test_failed_review_can_be_retried(client: TestClient, fake_provider: FakeProvider) -> None:
    # Aucune réponse préparée : l'IA échoue.
    failed = _suggest(client, "pedagogy", "Des schémas plus grands")
    assert failed["status"] == "failed" and "plus de réponse" in failed["reason"]
    fake_provider.responses.append(_review("accepted", "Préfère les grands schémas.", False))
    retried = client.post(f"/api/suggestions/{failed['id']}/review")
    assert retried.status_code == 202
    assert client.get("/api/suggestions").json()[0]["status"] == "accepted"
    # Déjà relue : pas de nouvelle relecture.
    assert client.post(f"/api/suggestions/{failed['id']}/review").status_code == 409
    assert client.delete(f"/api/suggestions/{failed['id']}").status_code == 204
    assert client.get("/api/suggestions").json() == []


def test_profile_data_is_private(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    lesson_id = _lesson(client, fake_provider)
    course_id = client.get(f"/api/lessons/{lesson_id}").json()["course_id"]
    note = client.post("/api/profile/notes", json={"kind": "preference", "text": "Le matin"}).json()
    fake_provider.responses.append(_review("rejected"))
    mine = _suggest(client, "content", "Une remarque fausse", lesson_id=lesson_id)

    other = new_client("ami@example.com")
    # Cours privé d'un autre : ni suggestion, ni adaptation.
    for ids in ({"lesson_id": lesson_id}, {"course_id": course_id}):
        body = {"kind": "content", "text": "Je m'invite", **ids}
        assert other.post("/api/suggestions", json=body).status_code == 404
    assert other.post(f"/api/lessons/{lesson_id}/adapt", json={}).status_code == 404
    assert other.delete(f"/api/lessons/{lesson_id}/adapt").status_code == 404
    # Ni ses suggestions, ni ses notes, ni la mémoire commune (réservée à l'admin).
    assert other.get("/api/suggestions").json() == []
    assert other.post(f"/api/suggestions/{mine['id']}/review").status_code == 404
    assert other.delete(f"/api/suggestions/{mine['id']}").status_code == 404
    assert other.delete(f"/api/profile/notes/{note['id']}").status_code == 404
    assert other.get("/api/profile").json()["notes"] == []
    assert other.get("/api/memory/global").status_code == 403
    assert other.delete("/api/memory/global/1").status_code == 403
    # Une note personnelle n'est pas supprimable comme note commune.
    assert client.delete(f"/api/memory/global/{note['id']}").status_code == 404
    assert client.delete(f"/api/profile/notes/{note['id']}").status_code == 204


def test_profile_notes_and_course_stats(client: TestClient, fake_provider: FakeProvider) -> None:
    lesson_id = _lesson(client, fake_provider)
    client.post(f"/api/lessons/{lesson_id}/progress", json={"correct": 1, "total": 1})
    created = client.post(
        "/api/profile/notes",
        json={"kind": "skill", "text": "Sait dériver un polynôme", "domain": "analyse"},
    )
    assert created.status_code == 201 and created.json()["source"] == "user"
    bad = client.post("/api/profile/notes", json={"kind": "content", "text": "Pas pour moi"})
    assert bad.status_code == 422

    profile = client.get("/api/profile").json()
    assert profile["courses"][0]["lessons_done"] == 1
    assert profile["courses"][0]["lessons_total"] == 3
    assert profile["courses"][0]["role"] == "owner"
    assert profile["trust_overall"]["score"] == 0.5


def test_lesson_adapted_for_a_reader_only(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    lesson_id = _lesson(client, fake_provider)
    course_id = client.get(f"/api/lessons/{lesson_id}").json()["course_id"]
    token = client.post(f"/api/courses/{course_id}/sharing/link").json()["link_token"]
    reader = new_client("ami@example.com")
    reader.post(f"/api/shared/{token}")
    reader.post("/api/profile/notes", json={"kind": "preference", "text": "Aime les analogies"})

    adapted = copy.deepcopy(LESSON)
    adapted["blocks"] = adapted["blocks"][:1] + adapted["blocks"][2:] + [adapted["blocks"][2]]
    fake_provider.responses.append(adapted)
    started = reader.post(f"/api/lessons/{lesson_id}/adapt", json={"request": "Plus simple"})
    assert started.status_code == 202, started.text
    prompt = fake_provider.prompts[-1]
    assert "- Aime les analogies" in prompt and "« Plus simple »" in prompt
    assert '"Unité de la résistance ?"' in prompt  # leçon d'origine fournie

    seen = reader.get(f"/api/lessons/{lesson_id}").json()
    assert seen["adaptation"]["status"] == "ready"
    assert len(seen["adaptation"]["blocks"]) == 3 and seen["adaptation"]["request"] == "Plus simple"
    # Le contenu d'origine ne change pas, et l'auteur n'a pas d'adaptation.
    assert len(seen["blocks"]) == 3 and seen["blocks"][1]["type"] == "function_plot"
    assert client.get(f"/api/lessons/{lesson_id}").json()["adaptation"] is None

    # Score sur la version adaptée (2 exercices) accepté ; un autre total refusé.
    ok = reader.post(f"/api/lessons/{lesson_id}/progress", json={"correct": 2, "total": 2})
    assert ok.status_code == 200
    bad = reader.post(f"/api/lessons/{lesson_id}/progress", json={"correct": 1, "total": 5})
    assert bad.status_code == 422

    # Leçon réécrite par l'auteur : l'adaptation, faite sur l'ancien contenu, disparaît.
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{lesson_id}/generate?force=true")
    assert reader.get(f"/api/lessons/{lesson_id}").json()["adaptation"] is None

    # Échec de l'IA : visible, puis retour à l'original.
    reader.post(f"/api/lessons/{lesson_id}/adapt", json={})
    failed = reader.get(f"/api/lessons/{lesson_id}").json()["adaptation"]
    assert failed["status"] == "failed" and "plus de réponse" in failed["error"]
    assert reader.delete(f"/api/lessons/{lesson_id}/adapt").status_code == 204
    assert reader.get(f"/api/lessons/{lesson_id}").json()["adaptation"] is None


def test_only_written_lessons_can_be_adapted(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course(client, fake_provider)
    lessons = course["levels"][0]["modules"][1]["lessons"]
    assert client.post(f"/api/lessons/{lessons[0]['id']}/adapt", json={}).status_code == 409
    test_id = next(le["id"] for le in lessons if le["kind"] == "test")
    assert client.post(f"/api/lessons/{test_id}/adapt", json={}).status_code == 422
