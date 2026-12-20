"""Mécaniques d'apprentissage : XP, série, objectif, badges, maîtrise, carnet d'erreurs."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.learning import rules
from app.learning import service as learning
from tests.conftest import LESSON, LEVEL_PLAN, PLAN, TEST, FakeProvider, outline

D = date(2026, 12, 1)


# --- Règles pures ------------------------------------------------------------------------


def test_first_time_lesson_xp_with_perfect_bonus() -> None:
    gains = rules.lesson_xp(
        correct=5,
        total=5,
        passed=None,
        first_time=True,
        previous_correct=None,
        previously_passed=False,
        replayed_today=False,
    )
    assert dict(gains) == {"lesson": 10, "exercises": 25, "perfect": 10}


def test_replay_gives_only_improvement_and_one_small_bonus_a_day() -> None:
    args: dict[str, Any] = {
        "total": 5,
        "passed": True,
        "first_time": False,
        "previous_correct": 2,
        "previously_passed": False,
    }
    assert dict(rules.lesson_xp(correct=4, replayed_today=False, **args)) == {
        "improved": 2,  # 1 XP par exercice gagné (5 la première fois)
        "replay": 1,
        "passed": 20,
    }
    assert rules.lesson_xp(correct=1, replayed_today=True, **{**args, "passed": False}) == []


def test_xp_grows_with_the_level_and_the_module_difficulty() -> None:
    # Niveau : ×0,25 (débutant), ×0,5, ×1, ×2 (expert).
    assert rules.xp_factor("debutant", "moyen") == 0.25
    assert rules.xp_factor("intermediaire", "moyen") == 0.5
    assert rules.xp_factor("avance", "moyen") == 1.0
    assert rules.xp_factor("expert", "difficile") == 2.5
    assert rules.xp_factor("debutant", "facile") == 0.2
    assert rules.xp_factor(None, None) == 1.0  # cours d'avant : barème de base
    gains = [("lesson", 10), ("exercises", 5), ("mistake_review", 2), ("perfect", 0)]
    assert rules.scale_gains(gains, 1.875) == [
        ("lesson", 19),
        ("exercises", 9),
        ("mistake_review", 2),  # les révisions gardent leur barème
        ("perfect", 0),
    ]
    assert rules.scale_gains([("replay", 1)], 0.8) == [("replay", 1)]  # jamais 0
    assert rules.scale_gains([("lesson", 10), ("exercises", 5)], 0.2) == [
        ("lesson", 2),
        ("exercises", 1),
    ]
    assert rules.level_bonus("debutant") == 13 and rules.level_bonus("expert") == 100


def test_streak_counts_consecutive_days_and_today_is_not_missed_yet() -> None:
    days = [D, D + timedelta(1), D + timedelta(2)]
    s = rules.streak(days, D + timedelta(3))
    assert (s.current, s.best, s.active_today) == (3, 3, False)
    assert rules.streak(days, D + timedelta(4)).current == 0  # un jour manqué, pas de gel


def test_streak_freeze_is_earned_every_seven_days_and_covers_a_missed_day() -> None:
    days = [D + timedelta(i) for i in range(7)] + [D + timedelta(8)]  # le 8e jour manqué
    s = rules.streak(days, D + timedelta(8))
    assert s.current == 8 and s.freezes == 0 and s.active_today


def test_mistake_comes_back_tomorrow_then_three_days_then_is_fixed() -> None:
    first = rules.review_mistake(0, False, D)
    assert first == rules.Review("open", 0, D + timedelta(1))
    once = rules.review_mistake(0, True, D + timedelta(1))
    assert once == rules.Review("open", 1, D + timedelta(4))
    assert rules.review_mistake(1, True, D + timedelta(4)).status == "fixed"
    assert rules.review_mistake(1, False, D + timedelta(4)) == rules.Review(
        "open", 0, D + timedelta(5)
    )


def test_mastery_levels() -> None:
    done = rules.StepResult(done=True, correct=4, total=5)
    todo = rules.StepResult(done=False)
    passed = rules.StepResult(done=True, correct=5, total=5, passed=True)
    kw: dict[str, Any] = {"level_validated": False, "open_mistakes": 0}
    assert rules.mastery([todo], [], **kw) == "a_venir"
    assert rules.mastery([], [], **kw) == "a_venir"
    assert rules.mastery([done, todo], [], **kw) == "decouverte"
    assert rules.mastery([done], [], **kw) == "competent"
    assert rules.mastery([done], [passed], **kw) == "maitrise"
    assert rules.mastery([done], [passed], **{**kw, "open_mistakes": 1}) == "competent"
    weak = rules.StepResult(done=True, correct=1, total=5)
    assert rules.mastery([weak], [passed], **kw) == "decouverte"
    assert rules.mastery([], [], **{**kw, "level_validated": True}) == "maitrise"


def test_notions_are_matched_by_name_or_shared_words() -> None:
    level = ["Loi d'Ohm", "courant électrique", "tension"]
    assert rules.match_notions(["loi d'ohm", "Le courant", "inconnu"], level) == [
        "Loi d'Ohm",
        "courant électrique",
    ]
    assert rules.notions_of_text(level, "Mesurer la tension aux bornes") == ["tension"]


def test_badges_by_threshold() -> None:
    assert rules.earned_badges({"lessons": 1, "best_streak": 3}) == {"premiers-pas", "serie-3"}


# --- API ---------------------------------------------------------------------------------


def _create(client: TestClient, fake: FakeProvider) -> dict[str, Any]:
    level_plan: dict[str, Any] = LEVEL_PLAN
    modules: list[Any] = level_plan["modules"]
    plan: list[Any] = [PLAN[0], {**level_plan}]
    plan[1]["modules"] = [
        {
            **modules[0],
            "lessons": [
                {"title": "Le courant", "summary": "…", "notions": ["courant"]},
                {"title": "La tension", "summary": "…", "notions": ["Tension"]},
            ],
        },
        {
            **modules[1],
            "lessons": [{"title": "U = RI", "summary": "…", "notions": ["loi d'Ohm"]}],
        },
    ]
    fake.responses.extend(plan)
    created = client.post("/api/courses", json={"topic": "électricité"}).json()
    return client.get(f"/api/courses/{created['id']}").json()  # type: ignore[no-any-return]


def _generate(client: TestClient, fake: FakeProvider, lesson_id: int, content: Any) -> None:
    fake.responses.append(content)
    client.post(f"/api/lessons/{lesson_id}/generate")


def _at(monkeypatch: pytest.MonkeyPatch, day: int) -> None:
    moment = datetime(2026, 12, day, 12, tzinfo=UTC)
    monkeypatch.setattr(learning, "now", lambda: moment)


def test_plan_stores_lesson_notions(client: TestClient, fake_provider: FakeProvider) -> None:
    course = _create(client, fake_provider)
    module = course["levels"][0]["modules"][1]
    assert [le["notions"] for le in module["lessons"]] == [
        ["courant"],
        ["tension"],
        ["courant", "tension"],  # le test reprend les notions de ses leçons
    ]
    assert [s["mastery"] for s in course["levels"][0]["mastery"]] == ["a_venir"] * 3


def test_lesson_gives_xp_streak_badge_and_notes_mistakes(
    client: TestClient, fake_provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    _at(monkeypatch, 1)
    course = _create(client, fake_provider)
    first = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    _generate(client, fake_provider, first, LESSON)

    out = client.post(
        f"/api/lessons/{first}/progress",
        json={
            "correct": 0,
            "total": 1,
            "answers": [{"index": 2, "correct": False, "given": "Volt"}],
        },
    ).json()
    reward = out["reward"]
    # Cours débutant : 10 XP de base × 0,25.
    assert reward["xp"] == 3 and reward["streak"]["current"] == 1
    assert reward["streak_extended"] is True
    assert reward["new_mistakes"] == 1
    assert [b["code"] for b in reward["new_badges"]] == ["premiers-pas"]
    assert reward["notions"] == [{"notion": "courant", "mastery": "decouverte"}]

    stats = client.get("/api/learning").json()
    assert stats["total_xp"] == 3 and stats["today"] == {
        "day": "2026-12-01",
        "xp": 3,
        "goal": 50,
        "reached": False,
    }
    assert stats["mistakes_open"] == 1 and stats["mistakes_due"] == 0

    # Le lendemain : l'erreur est à revoir.
    _at(monkeypatch, 2)
    book = client.get("/api/mistakes").json()
    assert len(book["due"]) == 1
    mistake = book["due"][0]
    assert mistake["given"] == "Volt" and mistake["block"]["type"] == "quiz"
    assert mistake["notions"] == ["courant"] and mistake["lesson_title"] == "Le courant"

    done = client.post(f"/api/mistakes/{mistake['id']}/review", json={"correct": True}).json()
    assert done["practice"] is False and done["mistake"]["due"] == "2026-12-05"
    assert done["reward"]["xp"] == 2 and done["reward"]["streak"]["current"] == 2
    # Pas encore à revoir : entraînement sans effet.
    again = client.post(f"/api/mistakes/{mistake['id']}/review", json={"correct": True}).json()
    assert again["practice"] is True and again["reward"] is None

    _at(monkeypatch, 5)
    fixed = client.post(f"/api/mistakes/{mistake['id']}/review", json={"correct": True}).json()
    assert fixed["mistake"]["status"] == "fixed"
    assert fixed["reward"]["mistakes_fixed"] == 1
    assert "rattrapage" in [b["code"] for b in fixed["reward"]["new_badges"]]
    assert client.get("/api/mistakes").json()["fixed_total"] == 1


def test_replaying_a_lesson_with_right_answer_reviews_a_due_mistake(
    client: TestClient, fake_provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    _at(monkeypatch, 1)
    course = _create(client, fake_provider)
    first = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    _generate(client, fake_provider, first, LESSON)
    wrong = {"correct": 0, "total": 1, "answers": [{"index": 2, "correct": False}]}
    client.post(f"/api/lessons/{first}/progress", json=wrong)
    _at(monkeypatch, 2)
    right = {"correct": 1, "total": 1, "answers": [{"index": 2, "correct": True}]}
    reward = client.post(f"/api/lessons/{first}/progress", json=right).json()["reward"]
    assert {g["reason"] for g in reward["gains"]} == {"improved", "replay", "mistake_review"}
    assert client.get("/api/mistakes").json()["later"][0]["streak"] == 1


def test_answers_must_match_the_score_and_the_exercises(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    first = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    _generate(client, fake_provider, first, LESSON)
    url = f"/api/lessons/{first}/progress"
    wrong = {"index": 2, "correct": False}
    # Score annoncé juste, mais réponse fausse : refusé (pas d'XP « sans faute » volés).
    assert client.post(url, json={"correct": 1, "total": 1, "answers": [wrong]}).status_code == 422
    # Réponse sur un bloc de texte, ou hors des blocs : refusé.
    for index in (0, 9):
        body = {"correct": 0, "total": 1, "answers": [{"index": index, "correct": False}]}
        assert client.post(url, json=body).status_code == 422
    # Deux fois le même exercice : refusé.
    body = {"correct": 0, "total": 1, "answers": [wrong, wrong]}
    assert client.post(url, json=body).status_code == 422
    assert client.post(url, json={"correct": 0, "total": 1, "answers": [wrong]}).status_code == 200


def test_wrong_answer_on_a_planned_mistake_brings_it_back_tomorrow(
    client: TestClient, fake_provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    _at(monkeypatch, 1)
    course = _create(client, fake_provider)
    first = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    _generate(client, fake_provider, first, LESSON)
    url = f"/api/lessons/{first}/progress"
    wrong = {"correct": 0, "total": 1, "answers": [{"index": 2, "correct": False}]}
    right = {"correct": 1, "total": 1, "answers": [{"index": 2, "correct": True}]}
    client.post(url, json=wrong)
    _at(monkeypatch, 2)
    client.post(url, json=right)  # revue juste : revient le 5
    mistake = client.get("/api/mistakes").json()["later"][0]
    assert (mistake["due"], mistake["streak"]) == ("2026-12-05", 1)
    # Refaite fausse avant l'échéance : pas encore sue, elle revient dès demain.
    _at(monkeypatch, 3)
    client.post(url, json=wrong)
    mistake = client.get("/api/mistakes").json()["later"][0]
    assert (mistake["due"], mistake["streak"], mistake["times_wrong"]) == ("2026-12-04", 0, 2)
    # Refaite juste avant l'échéance : rien ne change (seule une révision due compte).
    client.post(url, json=right)
    assert client.get("/api/mistakes").json()["later"][0]["streak"] == 0


def test_passing_the_module_test_masters_its_notions(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    first, second, test = (le["id"] for le in course["levels"][0]["modules"][1]["lessons"])
    for lesson_id in (first, second):
        _generate(client, fake_provider, lesson_id, LESSON)
        client.post(f"/api/lessons/{lesson_id}/progress", json={"correct": 1, "total": 1})
    _generate(client, fake_provider, test, TEST)
    answers = [{"index": i, "correct": True} for i in range(1, 6)]
    reward = client.post(
        f"/api/lessons/{test}/progress", json={"correct": 5, "total": 5, "answers": answers}
    ).json()["reward"]
    assert {g["reason"] for g in reward["gains"]} >= {"passed", "perfect"}
    assert reward["notions"] == [
        {"notion": "courant", "mastery": "maitrise"},
        {"notion": "tension", "mastery": "maitrise"},
    ]
    assert client.get("/api/learning").json()["notions_mastered"] is None  # appel léger
    stats = client.get("/api/learning/badges").json()
    assert stats["notions_mastered"] == 2
    earned = {b["code"] for b in stats["badges"] if b["earned_at"]}
    assert {"premiers-pas", "sans-faute", "notion"} <= earned


def test_daily_goal_and_timezone_settings(
    client: TestClient, fake_provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert client.get("/api/learning/settings").json() == {
        "daily_goal": 50,
        "timezone": "Europe/Paris",
    }
    bad = client.put("/api/learning/settings", json={"daily_goal": 20, "timezone": "Mars/Base"})
    assert bad.status_code == 422
    ok = client.put(
        "/api/learning/settings", json={"daily_goal": 20, "timezone": "Pacific/Auckland"}
    )
    assert ok.status_code == 200
    # 12 h UTC le 1er décembre = 1 h du matin le 2 décembre à Auckland.
    _at(monkeypatch, 1)
    course = _create(client, fake_provider)
    lessons = course["levels"][0]["modules"][1]["lessons"]
    rewards = []
    for lesson in lessons[:2]:  # cours débutant : 7 XP par leçon sans faute
        _generate(client, fake_provider, lesson["id"], LESSON)
        right = {"correct": 1, "total": 1, "answers": [{"index": 2, "correct": True}]}
        out = client.post(f"/api/lessons/{lesson['id']}/progress", json=right)
        rewards.append(out.json()["reward"])
    assert rewards[1]["today"]["day"] == "2026-12-02"
    assert [r["goal_just_reached"] for r in rewards] == [False, True]


def test_mistakes_are_private_to_each_account(
    client: TestClient,
    fake_provider: FakeProvider,
    new_client: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _at(monkeypatch, 1)
    course = _create(client, fake_provider)
    first = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    _generate(client, fake_provider, first, LESSON)
    client.post(
        f"/api/lessons/{first}/progress",
        json={"correct": 0, "total": 1, "answers": [{"index": 2, "correct": False}]},
    )
    _at(monkeypatch, 2)
    mistake = client.get("/api/mistakes").json()["due"][0]
    other = new_client("autre@example.com")
    assert other.get("/api/mistakes").json()["due"] == []
    assert other.get("/api/learning").json()["total_xp"] == 0
    review = other.post(f"/api/mistakes/{mistake['id']}/review", json={"correct": True})
    assert review.status_code == 404


def test_adapted_answers_need_an_adaptation(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    first = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    _generate(client, fake_provider, first, LESSON)
    response = client.post(
        f"/api/lessons/{first}/progress", json={"correct": 1, "total": 1, "adapted": True}
    )
    assert response.status_code == 422


def test_lessons_without_notions_are_matched_by_their_words(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend(PLAN)  # plan sans notions par leçon
    created = client.post("/api/courses", json={"topic": "électricité"}).json()
    course = client.get(f"/api/courses/{created['id']}").json()
    lessons = [le for m in course["levels"][0]["modules"] for le in m["lessons"]]
    by_title = {le["title"]: le["notions"] for le in lessons}
    assert by_title["Le courant"] == ["courant"]
    assert by_title["U = RI"] == ["courant", "tension"]  # « Relier tension et courant. »


def test_score_without_answers_gives_no_exercise_xp(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    first = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    _generate(client, fake_provider, first, LESSON)
    # Ancien client : score sans le détail des réponses, accepté mais pas recoupé.
    reward = client.post(f"/api/lessons/{first}/progress", json={"correct": 1, "total": 1}).json()[
        "reward"
    ]
    assert {g["reason"] for g in reward["gains"]} == {"lesson"}


def test_hard_module_of_an_advanced_level_gives_more_xp(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    modules: list[Any] = LEVEL_PLAN["modules"]
    plan = {"modules": [{**modules[0], "difficulty": "difficile"}, modules[1]]}
    fake_provider.responses.extend([outline("avance"), plan])
    created = client.post("/api/courses", json={"topic": "circuits", "level": "avance"}).json()
    course = client.get(f"/api/courses/{created['id']}").json()
    found = {m["title"]: m for m in course["levels"][0]["modules"]}
    assert found["Les bases"]["difficulty"] == "difficile"
    assert found["La loi d'Ohm"]["difficulty"] == "moyen"
    exam = [m for m in course["levels"][0]["modules"] if m["kind"] == "exam"]
    assert [m["difficulty"] for m in exam] == ["difficile"]

    first = found["Les bases"]["lessons"][0]["id"]
    _generate(client, fake_provider, first, LESSON)
    reward = client.post(
        f"/api/lessons/{first}/progress",
        json={"correct": 1, "total": 1, "answers": [{"index": 2, "correct": True}]},
    ).json()["reward"]
    # Avancé ×1 et difficile ×1,25 : 10 + 5 + 10 devient 13 + 6 + 13.
    assert reward["factor"] == {"value": 1.25, "level": "avance", "difficulty": "difficile"}
    assert {g["reason"]: g["amount"] for g in reward["gains"]} == {
        "lesson": 13,
        "exercises": 6,
        "perfect": 13,
    }
    assert reward["xp"] == 32


def test_daily_goal_can_go_beyond_200(client: TestClient) -> None:
    ok = client.put("/api/learning/settings", json={"daily_goal": 750, "timezone": "Europe/Paris"})
    assert ok.status_code == 200
    assert client.get("/api/learning/settings").json()["daily_goal"] == 750
    for bad in (0, 100_001):
        r = client.put("/api/learning/settings", json={"daily_goal": bad, "timezone": "UTC"})
        assert r.status_code == 422


def test_timezone_search_by_city(client: TestClient) -> None:
    found = client.get("/api/learning/timezones", params={"q": "chicoutimi"}).json()
    assert found[0] == {
        "city": "Chicoutimi",
        "country": "CA",
        "timezone": "America/Toronto",
        "reference": "Montréal",
    }
    # Sans accent ; la plus grande ville de sa région renvoie à la plus grande du fuseau.
    montreal = client.get("/api/learning/timezones", params={"q": "Montreal"}).json()[0]
    assert (montreal["city"], montreal["reference"]) == ("Montréal", "Toronto")
    paris = client.get("/api/learning/timezones", params={"q": "par"}).json()[0]
    assert (paris["city"], paris["timezone"], paris["reference"]) == (
        "Paris",
        "Europe/Paris",
        None,
    )
    # Un autre nom (alternatif) marche aussi : « Londres ».
    londres = client.get("/api/learning/timezones", params={"q": "Londres"}).json()
    assert londres[0]["timezone"] == "Europe/London"
    assert client.get("/api/learning/timezones", params={"q": "x"}).json() == []
    assert len(client.get("/api/learning/timezones", params={"q": "san"}).json()) == 8


def test_timezone_search_needs_an_account(anonymous_client: TestClient) -> None:
    assert anonymous_client.get("/api/learning/timezones?q=paris").status_code == 401
