"""Niveau du compte et quêtes du jour (MEC-11, MEC-12)."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.cards import rules as card_rules
from app.learning import rules
from tests.conftest import LESSON, FakeProvider
from tests.test_learning import _at, _create, _generate

# --- Règles pures ------------------------------------------------------------------------


def test_player_level_grows_by_50_more_xp_each_level() -> None:
    assert rules.player_level(0) == rules.PlayerLevel(1, "Curieux", 0, 50)
    assert rules.player_level(49).level == 1
    assert rules.player_level(50) == rules.PlayerLevel(2, "Curieux", 0, 100)
    assert rules.player_level(160) == rules.PlayerLevel(3, "Curieux", 10, 150)
    assert rules.player_level(rules.player_level_start(5)).title == "Apprenti"
    assert rules.player_level(rules.player_level_start(10)).title == "Explorateur"
    assert rules.player_level(rules.player_level_start(40) + 1).title == "Sage"


def test_daily_quests_always_ask_two_steps_and_change_every_day() -> None:
    day = date(2026, 12, 1)
    seen: set[tuple[str, ...]] = set()
    for i in range(3):
        quests = rules.daily_quests(day + timedelta(days=i))
        assert len(quests) == 3 and quests[0].code == "etapes"
        assert quests == rules.daily_quests(day + timedelta(days=i))  # stable dans la journée
        seen.add(tuple(q.code for q in quests))
    assert len(seen) == 3  # chaque autre quête est laissée de côté un jour sur trois


def test_quest_progress_counts_the_gains_of_the_day() -> None:
    steps, perfect, reviews, culture = rules.QUESTS
    events: list[tuple[str, int | None]] = [
        ("lesson", 1),
        ("exercises", 1),
        ("perfect", 1),
        ("replay", 2),
        ("replay", 2),
        ("mistake_review", 3),
        ("card_review", 4),
    ]
    assert rules.quest_progress(steps, events) == 2  # deux étapes différentes
    assert rules.quest_progress(perfect, events) == 1
    assert rules.quest_progress(reviews, events) == 2
    assert rules.quest_progress(culture, events) == 0


def test_badges_for_quests_and_player_level() -> None:
    earned = rules.earned_badges({"quest_days": 1, "player_level": 10})
    assert {"quetes", "niveau-10"} <= earned and "quetes-7" not in earned


# --- Par l'API ---------------------------------------------------------------------------


def test_two_lessons_finish_the_step_quest_once(
    client: TestClient, fake_provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    _at(monkeypatch, 1)
    course = _create(client, fake_provider)
    lessons = course["levels"][0]["modules"][1]["lessons"]
    start = client.get("/api/learning").json()
    assert start["player"] == {"level": 1, "title": "Curieux", "into": 0, "needed": 50}
    assert [q["code"] for q in start["quests"]][0] == "etapes"
    assert all(q["progress"] == 0 and not q["done"] for q in start["quests"])

    wrong = {"correct": 0, "total": 1, "answers": [{"index": 2, "correct": False}]}
    rewards = []
    for lesson in lessons[:2]:
        _generate(client, fake_provider, lesson["id"], LESSON)
        out = client.post(f"/api/lessons/{lesson['id']}/progress", json=wrong).json()
        rewards.append(out["reward"])
    first, second = rewards
    assert first["quests_completed"] == [] and first["quest_xp"] == 0
    assert first["quests"][0]["progress"] == 1
    assert second["quests_completed"] == ["etapes"] and second["quest_xp"] == rules.QUEST_XP
    assert second["quests"][0] == {
        "code": "etapes",
        "title": "Terminer 2 étapes",
        "icon": "🧭",
        "target": 2,
        "progress": 2,
        "done": True,
        "xp": rules.QUEST_XP,
    }
    # Les XP de quête comptent dans le total, mais pas dans les XP de l'étape.
    assert second["total_xp"] == first["xp"] + second["xp"] + rules.QUEST_XP

    # Refaire une étape le même jour ne redonne pas la quête.
    again = client.post(f"/api/lessons/{lessons[0]['id']}/progress", json=wrong).json()["reward"]
    assert again["quests_completed"] == [] and again["quest_xp"] == 0


def test_level_up_is_reported_once(
    client: TestClient, fake_provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    _at(monkeypatch, 1)
    course = _create(client, fake_provider)
    lessons = course["levels"][0]["modules"][1]["lessons"]
    # Juste sous le niveau 2 : la prochaine étape le fait passer.
    monkeypatch.setattr(rules, "PLAYER_STEP", 4)
    right = {"correct": 1, "total": 1, "answers": [{"index": 2, "correct": True}]}
    _generate(client, fake_provider, lessons[0]["id"], LESSON)
    reward = client.post(f"/api/lessons/{lessons[0]['id']}/progress", json=right).json()["reward"]
    assert reward["level_up"] is True and reward["player"]["level"] >= 2
    # Le même jour, refaire l'étape rapporte peu : pas de nouveau niveau.
    monkeypatch.setattr(rules, "PLAYER_STEP", 1000)
    again = client.post(f"/api/lessons/{lessons[0]['id']}/progress", json=right).json()["reward"]
    assert again["level_up"] is False


def test_finishing_all_quests_opens_the_chest_once_and_earns_the_badge(
    client: TestClient, fake_provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    _at(monkeypatch, 1)
    # Deux quêtes ce jour-là : deux leçons sans faute suffisent à les finir toutes.
    quests = [rules.QUEST_BY_CODE["etapes"], rules.QUEST_BY_CODE["sans-faute"]]
    monkeypatch.setattr(rules, "daily_quests", lambda day: quests)
    course = _create(client, fake_provider)
    lessons = course["levels"][0]["modules"][1]["lessons"]
    right = {"correct": 1, "total": 1, "answers": [{"index": 2, "correct": True}]}
    rewards = []
    for lesson in lessons[:2]:
        _generate(client, fake_provider, lesson["id"], LESSON)
        out = client.post(f"/api/lessons/{lesson['id']}/progress", json=right).json()
        rewards.append(out["reward"])
    first, second = rewards
    assert first["quests_completed"] == ["sans-faute"] and first["quest_xp"] == rules.QUEST_XP
    assert second["quests_completed"] == ["etapes"]
    assert second["quest_xp"] == rules.QUEST_XP + rules.QUESTS_ALL_XP
    assert "quetes" in [b["code"] for b in second["new_badges"]]
    assert (
        second["total_xp"] == first["xp"] + second["xp"] + 2 * rules.QUEST_XP + rules.QUESTS_ALL_XP
    )

    again = client.post(f"/api/lessons/{lessons[0]['id']}/progress", json=right).json()["reward"]
    assert again["quest_xp"] == 0 and again["quests_completed"] == []
    assert again["total_xp"] == second["total_xp"] + again["xp"]


def test_card_reviews_finish_the_review_quest(
    client: TestClient, fake_provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    _at(monkeypatch, 1)
    monkeypatch.setattr(rules, "daily_quests", lambda day: [rules.QUEST_BY_CODE["revisions"]])
    course_id = _create(client, fake_provider)["id"]
    ids = [
        client.post(f"/api/courses/{course_id}/cards", json={"front": f"Q{i}", "back": "R"}).json()[
            "id"
        ]
        for i in range(3)
    ]
    before = client.get("/api/learning").json()
    for card_id in ids:
        assert (
            client.post(f"/api/cards/{card_id}/review", json={"grade": "good"}).status_code == 200
        )
    after = client.get("/api/learning").json()
    assert after["quests"][0]["progress"] == 3 and after["quests"][0]["done"] is True
    # 3 cartes revues, la quête et le coffre (seule quête du jour).
    gained = after["total_xp"] - before["total_xp"]
    assert gained == 3 * card_rules.XP_CARD + rules.QUEST_XP + rules.QUESTS_ALL_XP
    assert "quetes" in [
        b["code"] for b in client.get("/api/learning/badges").json()["badges"] if b["earned_at"]
    ]
