"""Cartes de mémorisation (M10) : répétition espacée, génération, séances, isolation."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.cards import rules
from app.cards import service as cards_service
from app.cards.routes import cards_provider
from app.learning import service as learning
from app.main import app
from app.models import Course, Flashcard, FlashcardState
from tests.conftest import LESSON, PLAN, FakeProvider

# --- Règles pures ------------------------------------------------------------------------


def test_new_card_known_comes_back_in_four_days_then_grows() -> None:
    first = rules.schedule(rules.CardMemory(), "good")
    assert (first.days, first.memory.reps) == (4, 1)
    second = rules.schedule(first.memory, "good")
    assert second.days == 10  # 4 × 2,5
    third = rules.schedule(second.memory, "good")
    assert third.days == 25 and rules.status_of(third.memory) == "known"


def test_forgotten_card_comes_back_in_the_session_then_tomorrow() -> None:
    known = rules.CardMemory(interval=10, ease=2.5, reps=2)
    again = rules.schedule(known, "again")
    assert again.minutes == 1 and again.days == 0
    assert again.memory == rules.CardMemory(interval=0, ease=2.3, reps=0, lapses=1, seen=True)
    assert rules.schedule(again.memory, "good").days == 1  # réapprise : demain
    # Une nouvelle carte ratée n'est pas un oubli.
    assert rules.schedule(rules.CardMemory(), "again").memory.lapses == 0


def test_hesitant_means_tomorrow_or_a_bit_later_and_lowers_ease() -> None:
    assert rules.schedule(rules.CardMemory(), "hard").days == 1
    later = rules.schedule(rules.CardMemory(interval=10, ease=2.5, reps=2), "hard")
    assert later.days == 12 and later.memory.ease == pytest.approx(2.35)
    assert rules.schedule(rules.CardMemory(interval=1, ease=1.3), "hard").days == 2
    low = rules.schedule(rules.CardMemory(interval=1, ease=1.3), "again").memory
    assert low.ease == rules.EASE_MIN


def test_statuses_and_button_previews() -> None:
    assert rules.status_of(None) == "new"
    assert rules.status_of(rules.CardMemory(interval=3)) == "learning"
    shown = rules.previews(None)
    assert (shown["again"].minutes, shown["hard"].days, shown["good"].days) == (1, 1, 4)
    assert rules.schedule(rules.CardMemory(interval=300, ease=2.5, reps=9), "good").days == 365


# --- API ---------------------------------------------------------------------------------

CARDS = {
    "cards": [
        {"lesson": 1, "front": "Unité du courant ?", "back": "L'ampère (A)", "notion": "courant"},
        {"lesson": 1, "front": "Symbole de l'intensité ?", "back": "$I$", "hint": "Une lettre"},
        {"lesson": 1, "front": "Instrument qui mesure le courant ?", "back": "L'ampèremètre"},
    ]
}


def _at(monkeypatch: pytest.MonkeyPatch, day: int, hour: int = 12, minute: int = 0) -> None:
    moment = datetime(2026, 12, day, hour, minute, tzinfo=UTC)
    monkeypatch.setattr(learning, "now", lambda: moment)


def _course_with_lesson(client: TestClient, fake: FakeProvider) -> tuple[int, int]:
    fake.responses.extend(PLAN)
    course_id = client.post("/api/courses", json={"topic": "électricité"}).json()["id"]
    course = client.get(f"/api/courses/{course_id}").json()
    lesson_id = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    fake.responses.append(LESSON)
    assert client.post(f"/api/lessons/{lesson_id}/generate").status_code in (200, 202)
    return course_id, lesson_id


@pytest.fixture
def cards_ai(fake_provider: FakeProvider) -> FakeProvider:
    app.dependency_overrides[cards_provider] = lambda: fake_provider
    return fake_provider


def test_cards_are_written_from_lessons_then_reviewed(
    client: TestClient, cards_ai: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    _at(monkeypatch, 1)
    course_id, lesson_id = _course_with_lesson(client, cards_ai)
    deck = client.get(f"/api/courses/{course_id}/cards").json()
    assert (deck["lessons_written"], deck["lessons_without_cards"], deck["cards"]) == (1, 1, [])

    cards_ai.responses.append(CARDS)
    started = client.post(f"/api/courses/{course_id}/cards/generate")
    assert started.status_code == 202, started.text
    assert "Pourquoi une ampoule" in cards_ai.prompts[-1]  # le texte de la leçon est lu
    deck = client.get(f"/api/courses/{course_id}/cards").json()
    assert deck["generating"] is False and deck["error"] is None
    assert [c["front"] for c in deck["cards"]][0] == "Unité du courant ?"
    assert deck["cards"][0]["lesson_id"] == lesson_id
    assert deck["cards"][1]["notion"] is None  # notion inconnue de la leçon : ignorée
    assert deck["counts"] == {"new": 3, "learning": 0, "known": 0}
    assert (deck["due"], deck["new_in_session"], deck["lessons_without_cards"]) == (0, 3, 0)
    # Plus rien à générer.
    assert client.post(f"/api/courses/{course_id}/cards/generate").status_code == 409

    session = client.get(f"/api/courses/{course_id}/cards/session").json()["cards"]
    assert len(session) == 3
    first, second = session[0]["id"], session[1]["id"]
    known = client.post(f"/api/cards/{first}/review", json={"grade": "good"}).json()
    assert (known["practice"], known["xp"], known["card"]["status"]) == (False, 1, "learning")
    assert known["card"]["due_at"].startswith("2026-12-04T23:00:00Z") or known["card"][
        "due_at"
    ].startswith("2026-12-04T23:00:00+00:00")  # minuit à Paris, J+4
    forgot = client.post(f"/api/cards/{second}/review", json={"grade": "again"}).json()
    assert forgot["card"]["next"]["good"] == {"minutes": 0, "days": 1}
    # Revue de nouveau dans la séance : programmée, mais pas d'XP une 2e fois le même jour.
    again = client.post(f"/api/cards/{second}/review", json={"grade": "good"}).json()
    assert (again["practice"], again["xp"]) == (False, 0)
    # En avance : simple entraînement.
    early = client.post(f"/api/cards/{first}/review", json={"grade": "again"}).json()
    assert early["practice"] is True and early["card"]["status"] == "learning"
    assert client.get("/api/learning").json()["total_xp"] == 2  # 1 XP par carte et par jour


def test_generation_failure_is_shown_and_can_be_retried(
    client: TestClient, cards_ai: FakeProvider
) -> None:
    course_id, _ = _course_with_lesson(client, cards_ai)
    bad = {"cards": [{"lesson": 1, "front": "Une seule ?", "back": "oui"}]}
    cards_ai.responses.extend([bad, bad])
    client.post(f"/api/courses/{course_id}/cards/generate")
    deck = client.get(f"/api/courses/{course_id}/cards").json()
    assert "3 à 8 cartes par leçon" in deck["error"] and deck["cards"] == []
    cards_ai.responses.append(CARDS)
    assert client.post(f"/api/courses/{course_id}/cards/generate").status_code == 202
    assert len(client.get(f"/api/courses/{course_id}/cards").json()["cards"]) == 3


def test_due_cards_come_first_and_show_in_the_top_bar(
    client: TestClient, cards_ai: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    _at(monkeypatch, 1)
    course_id, _ = _course_with_lesson(client, cards_ai)
    cards_ai.responses.append(CARDS)
    client.post(f"/api/courses/{course_id}/cards/generate")
    ids = [c["id"] for c in client.get(f"/api/courses/{course_id}/cards").json()["cards"]]
    client.post(f"/api/cards/{ids[2]}/review", json={"grade": "hard"})  # demain
    _at(monkeypatch, 2, 9)
    assert client.get("/api/learning").json()["cards_due"] == 1
    session = client.get(f"/api/courses/{course_id}/cards/session").json()["cards"]
    assert [c["id"] for c in session] == [ids[2], ids[0], ids[1]]
    deck = client.get(f"/api/courses/{course_id}/cards").json()
    assert deck["due"] == 1
    decks = client.get("/api/cards").json()
    assert decks["due"] == 1 and decks["decks"][0]["total"] == 3


def test_author_cards_belong_to_the_course_reader_cards_stay_personal(
    client: TestClient,
    cards_ai: FakeProvider,
    new_client: Callable[[str], TestClient],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _at(monkeypatch, 1)
    course_id, _ = _course_with_lesson(client, cards_ai)
    mine = client.post(
        f"/api/courses/{course_id}/cards", json={"front": " Loi d'Ohm ? ", "back": "$U = RI$"}
    ).json()
    assert (mine["front"], mine["mine"], mine["editable"], mine["origin"]) == (
        "Loi d'Ohm ?",
        False,
        True,
        "user",
    )
    stranger = new_client("intrus@example.com")
    assert stranger.get(f"/api/courses/{course_id}/cards").status_code == 404
    assert (
        stranger.post(f"/api/cards/{mine['id']}/review", json={"grade": "good"}).status_code == 404
    )
    assert (
        stranger.put(f"/api/cards/{mine['id']}", json={"front": "x", "back": "y"}).status_code
        == 404
    )

    token = client.post(f"/api/courses/{course_id}/sharing/link").json()["link_token"]
    reader = new_client("lecteur@example.com")
    assert reader.post(f"/api/shared/{token}").status_code in (200, 201)
    deck: dict[str, Any] = reader.get(f"/api/courses/{course_id}/cards").json()
    assert [c["front"] for c in deck["cards"]] == ["Loi d'Ohm ?"]
    assert deck["cards"][0]["editable"] is False
    assert reader.delete(f"/api/cards/{mine['id']}").status_code == 403
    personal = reader.post(
        f"/api/courses/{course_id}/cards", json={"front": "Ma question", "back": "Ma réponse"}
    ).json()
    assert personal["mine"] and personal["editable"]
    # Chacun sa programmation : le lecteur révise la carte du cours, l'auteur ne bouge pas.
    reader.post(f"/api/cards/{mine['id']}/review", json={"grade": "good"})
    assert client.get(f"/api/courses/{course_id}/cards").json()["counts"]["new"] == 1
    assert [c["front"] for c in client.get(f"/api/courses/{course_id}/cards").json()["cards"]] == [
        "Loi d'Ohm ?"
    ]
    # Le lecteur génère ses propres cartes (personnelles) pour la leçon.
    cards_ai.responses.append(CARDS)
    assert reader.post(f"/api/courses/{course_id}/cards/generate").status_code == 202
    assert len(reader.get(f"/api/courses/{course_id}/cards").json()["cards"]) == 5
    assert len(client.get(f"/api/courses/{course_id}/cards").json()["cards"]) == 1
    edited = reader.put(
        f"/api/cards/{personal['id']}", json={"front": "Q2", "back": "R2", "hint": "h"}
    ).json()
    assert (edited["front"], edited["hint"]) == ("Q2", "h")
    assert reader.delete(f"/api/cards/{personal['id']}").status_code == 204
    assert client.delete(f"/api/cards/{mine['id']}").status_code == 204
    assert (
        client.post(f"/api/courses/{course_id}/cards", json={"front": " ", "back": "x"}).status_code
        == 422
    )


def test_redoing_the_course_drops_the_cards_of_its_old_lessons(
    client: TestClient, cards_ai: FakeProvider
) -> None:
    course_id, _ = _course_with_lesson(client, cards_ai)
    cards_ai.responses.append(CARDS)
    client.post(f"/api/courses/{course_id}/cards/generate")
    client.post(f"/api/courses/{course_id}/cards", json={"front": "À moi", "back": "Gardée"})
    # L'IA ne garde aucune partie écrite, puis refait le plan.
    cards_ai.responses.extend([{"keep": [], "reason": "Tout change."}, *PLAN])
    assert client.post(f"/api/courses/{course_id}/reorient", json={"brief": "Autre"}).status_code
    fronts = [c["front"] for c in client.get(f"/api/courses/{course_id}/cards").json()["cards"]]
    assert fronts == ["À moi"]  # les cartes tirées des anciennes leçons partent avec elles


def test_visitor_of_a_public_course_must_follow_it_to_make_cards(
    client: TestClient,
    cards_ai: FakeProvider,
    new_client: Callable[[str], TestClient],
    session_factory: sessionmaker[Session],
) -> None:
    course_id, _ = _course_with_lesson(client, cards_ai)
    with session_factory() as s:
        found = s.get(Course, course_id)
        assert found is not None
        found.visibility = "public"
        s.commit()
    visitor = new_client("visiteur@example.com")
    assert visitor.get(f"/api/courses/{course_id}/cards").json()["role"] == "visitor"
    card = {"front": "Q", "back": "R"}
    assert visitor.post(f"/api/courses/{course_id}/cards", json=card).status_code == 403
    assert visitor.post(f"/api/courses/{course_id}/cards/generate").status_code == 403
    assert cards_ai.responses == []  # l'IA n'a pas été appelée


def test_two_answers_at_once_to_a_new_card_do_not_fail(
    client: TestClient,
    cards_ai: FakeProvider,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _at(monkeypatch, 1)
    course_id, _ = _course_with_lesson(client, cards_ai)
    card_id = client.post(
        f"/api/courses/{course_id}/cards", json={"front": "Q", "back": "R"}
    ).json()["id"]
    assert client.post(f"/api/cards/{card_id}/review", json={"grade": "good"}).status_code == 200
    user_id = client.get("/api/auth/me").json()["id"]
    with session_factory() as s:
        card = s.get(Flashcard, card_id)
        assert card is not None
        real_get = s.get
        calls: list[int] = []

        def first_sees_nothing(model: Any, key: Any) -> Any:
            # La requête concurrente a déjà créé l'état, mais celle-ci ne l'a pas encore vu.
            if model is FlashcardState and not calls:
                calls.append(1)
                return None
            return real_get(model, key)

        monkeypatch.setattr(s, "get", first_sees_nothing)
        state, practice, xp = cards_service.review(s, user_id, card, "again")
    assert practice and xp == 0 and state is not None and state.interval == 4
