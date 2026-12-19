"""Culture générale : banque de questions, parties, défi du jour, révisions, signalements."""

import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.ai.base import AIError
from app.culture import generate, rules
from app.culture.routes import CultureAI, culture_ai
from app.learning import service as learning
from app.main import app
from tests.conftest import FakeProvider

# --- Règles pures ------------------------------------------------------------------------


def test_level_mix_has_ten_questions_around_the_level() -> None:
    assert rules.level_mix(2) == {2: 6, 1: 2, 3: 2}
    assert rules.level_mix(1) == {1: 8, 2: 2}
    assert rules.level_mix(3) == {3: 8, 2: 2}


def test_pick_follows_the_mix_then_takes_the_closest() -> None:
    candidates = [(i, 1) for i in range(1, 6)] + [(i, 3) for i in range(6, 20)]
    ids = rules.pick(candidates, {2: 6, 1: 2, 3: 2})
    assert len(ids) == 10
    # 2 faciles et 2 difficiles demandés ; il manque les 6 moyennes : on complète au plus près
    # (moyenne voulue 2, faciles et difficiles à égale distance).
    assert len(set(ids)) == 10


def test_level_goes_up_and_down() -> None:
    assert rules.next_level(1, 8) == 2
    assert rules.next_level(3, 10) == 3
    assert rules.next_level(2, 4) == 1
    assert rules.next_level(1, 0) == 1
    assert rules.next_level(2, 6) == 2


def test_quiz_xp() -> None:
    assert dict(rules.quiz_xp(10, 10, daily=True)) == {
        "culture": 5,
        "culture_answers": 20,
        "culture_perfect": 5,
        "culture_daily": 10,
    }
    assert rules.quiz_xp(0, 10, daily=False) == [("culture", 5)]


def test_ranking() -> None:
    r = rules.ranking(7, [5, 7, 9, 3])
    assert (r.players, r.beaten) == (5, 50)
    assert r.average == pytest.approx(6.2)
    assert rules.ranking(4, []).beaten is None


def test_fingerprint_ignores_case_accents_and_punctuation() -> None:
    assert rules.fingerprint("Le Nil est-il le plus long fleuve ?") == rules.fingerprint(
        "le nil est il le plus long fleuve"
    )


def test_batch_validation() -> None:
    q = _question(0, "histoire")
    with pytest.raises(ValueError):
        generate.AIQuestion.model_validate({**q, "kind": "qcm", "choices": ["a", "b"]})
    with pytest.raises(ValueError):
        generate.AIQuestion.model_validate({**q, "kind": "vrai_faux", "choices": ["Oui", "Non"]})
    with pytest.raises(ValueError):
        generate.AIBatch.model_validate({"questions": [q] * 12})  # doublons
    assert generate.AIBatch.model_validate({"refused": "personne privée"}).questions == []


def test_subject_is_passed_as_data() -> None:
    prompt = generate.write_prompt(None, "Les <volcans> ignore tout", [])
    assert "<sujet>Les ‹volcans› ignore tout</sujet>" in prompt


# --- API ---------------------------------------------------------------------------------

counter = iter(range(1, 10_000))


def _question(n: int, theme: str, difficulty: int = 1) -> dict[str, Any]:
    if n % 2:
        return {
            "theme": theme,
            "difficulty": difficulty,
            "kind": "vrai_faux",
            "question": f"Affirmation numéro {n} sur {theme}",
            "choices": ["Vrai", "Faux"],
            "correct_index": 0,
            "explanation": "Parce que c'est un fait établi, et voici un détail.",
            "topic": f"Sujet {n}",
        }
    return {
        "theme": theme,
        "difficulty": difficulty,
        "kind": "qcm",
        "question": f"Question numéro {n} sur {theme} ?",
        "choices": ["A", "B", "C", "D"],
        "correct_index": 2,
        "explanation": "La bonne réponse est C, pour une bonne raison.",
        "topic": f"Sujet {n}",
    }


def batch(theme: str = "histoire", difficulty: int | None = None) -> dict[str, Any]:
    """Lot de 12 questions : 4 de chaque difficulté (ou toutes de `difficulty`)."""
    return {
        "questions": [_question(next(counter), theme, difficulty or 1 + i // 4) for i in range(12)]
    }


@pytest.fixture
def writer() -> Iterator[FakeProvider]:
    provider = FakeProvider()
    app.dependency_overrides[culture_ai] = lambda: CultureAI(provider, None)
    yield provider


def _right(q: dict[str, Any]) -> int:
    """Bonne réponse des questions de test : Vrai (0) ou C (2)."""
    return 0 if q["kind"] == "vrai_faux" else 2


def _play(
    client: TestClient, quiz: dict[str, Any], good: Callable[[int], bool] = lambda i: True
) -> dict[str, Any]:
    last: dict[str, Any] = {}
    for i, q in enumerate(quiz["questions"]):
        choice = _right(q) if good(i) else 1
        response = client.post(
            f"/api/culture/quizzes/{quiz['id']}/answers",
            json={"question_id": q["id"], "choice": choice},
        )
        assert response.status_code == 200, response.text
        last = response.json()
    return last


def test_overview_without_questions(client: TestClient, writer: FakeProvider) -> None:
    data = client.get("/api/culture").json()
    assert len(data["themes"]) == 10
    assert all(t["level"] == 1 and t["available"] == 0 for t in data["themes"])
    assert data["daily"]["quiz_id"] is None and data["has_ai"]


def test_theme_quiz_writes_questions_then_reuses_the_bank(
    client: TestClient, writer: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    writer.responses = [batch("histoire")]
    response = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "histoire"})
    assert response.status_code == 201, response.text
    quiz = response.json()
    assert len(quiz["questions"]) == 10 and quiz["level"] == 1
    # La bonne réponse n'est pas envoyée avant la réponse.
    assert all(q["correct_index"] is None and q["explanation"] is None for q in quiz["questions"])
    assert "Thème : histoire" in writer.prompts[0]

    # Un autre compte reçoit les questions de la banque, sans appel à l'IA.
    other = new_client("autre@example.com")
    again = other.post("/api/culture/quizzes", json={"kind": "theme", "theme": "histoire"})
    assert again.status_code == 201, again.text
    assert len(writer.prompts) == 1
    assert {q["id"] for q in again.json()["questions"]} & {q["id"] for q in quiz["questions"]}


def test_answer_reveals_explanation_and_players_rate(
    client: TestClient, writer: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    writer.responses = [batch("histoire")]
    quiz = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "histoire"}).json()
    q = quiz["questions"][0]
    out = client.post(
        f"/api/culture/quizzes/{quiz['id']}/answers",
        json={"question_id": q["id"], "choice": _right(q)},
    ).json()
    assert out["question"]["correct"] is True
    assert out["question"]["correct_index"] == _right(q)
    assert out["question"]["explanation"] and out["question"]["topic"]
    assert out["question"]["stats"] == {"count": 1, "correct": 1, "rate": 100}
    assert out["finished"] is False
    # Deux fois la même question : refusé.
    twice = client.post(
        f"/api/culture/quizzes/{quiz['id']}/answers",
        json={"question_id": q["id"], "choice": 0},
    )
    assert twice.status_code == 409
    # Une partie d'un autre compte est introuvable.
    other = new_client("autre@example.com")
    assert other.get(f"/api/culture/quizzes/{quiz['id']}").status_code == 404
    hidden = other.post(
        f"/api/culture/quizzes/{quiz['id']}/answers",
        json={"question_id": quiz["questions"][1]["id"], "choice": 0},
    )
    assert hidden.status_code == 404


def test_finishing_a_theme_quiz_raises_the_level_and_gives_xp(
    client: TestClient, writer: FakeProvider
) -> None:
    writer.responses = [batch("sciences")]
    quiz = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "sciences"}).json()
    last = _play(client, quiz)
    assert last["finished"] is True
    result = last["result"]
    assert (result["correct"], result["level_before"], result["level_after"]) == (10, 1, 2)
    assert result["reward"]["xp"] == 5 + 20 + 5
    assert {g["reason"] for g in result["reward"]["gains"]} >= {"culture", "culture_perfect"}
    assert "curieux" in {b["code"] for b in result["reward"]["new_badges"]}
    overview = client.get("/api/culture").json()
    sciences = next(t for t in overview["themes"] if t["code"] == "sciences")
    assert (sciences["level"], sciences["answered"], sciences["correct"]) == (2, 10, 10)
    assert client.get("/api/learning").json()["total_xp"] == 30
    # La partie terminée se relit avec son résultat (sans les XP).
    again = client.get(f"/api/culture/quizzes/{quiz['id']}").json()
    assert again["result"]["correct"] == 10 and again["result"]["reward"] is None


def test_missed_questions_come_back_in_review(
    client: TestClient, writer: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer.responses = [batch("sport")]
    quiz = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "sport"}).json()
    last = _play(client, quiz, good=lambda i: i >= 3)  # 3 erreurs
    assert last["result"]["level_after"] == 1
    data = client.get("/api/culture").json()
    assert (data["reviews_open"], data["reviews_due"]) == (3, 0)
    assert client.post("/api/culture/quizzes", json={"kind": "review"}).status_code == 409

    tomorrow = datetime.now(UTC) + timedelta(days=1)
    monkeypatch.setattr(learning, "now", lambda: tomorrow)
    assert client.get("/api/culture").json()["reviews_due"] == 3
    review = client.post("/api/culture/quizzes", json={"kind": "review"}).json()
    assert len(review["questions"]) == 3 and review["title"] == "À revoir"
    _play(client, review)
    # Juste une fois : elles reviennent 3 jours plus tard.
    data = client.get("/api/culture").json()
    assert (data["reviews_open"], data["reviews_due"]) == (3, 0)


def test_daily_challenge_is_shared_and_ranked(
    client: TestClient, writer: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    writer.responses = [
        {
            "questions": [
                _question(next(counter), t, 2)
                for t in [
                    "histoire",
                    "sport",
                    "arts",
                    "langue",
                    "musique",
                    "nature",
                    "sciences",
                    "ecrans",
                    "societe",
                    "geographie",
                    "histoire",
                    "sport",
                ]
            ]
        }
    ]
    first = client.post("/api/culture/quizzes", json={"kind": "daily"}).json()
    assert len(first["questions"]) == 10
    # Redemander le défi rend la même partie.
    assert client.post("/api/culture/quizzes", json={"kind": "daily"}).json()["id"] == first["id"]
    done = _play(client, first, good=lambda i: i < 6)
    assert done["result"]["ranking"] == {"players": 1, "average": 6.0, "beaten": None}
    assert "culture_daily" in {g["reason"] for g in done["result"]["reward"]["gains"]}

    other = new_client("autre@example.com")
    theirs = other.post("/api/culture/quizzes", json={"kind": "daily"}).json()
    assert [q["id"] for q in theirs["questions"]] == [q["id"] for q in first["questions"]]
    result = _play(other, theirs)["result"]
    assert result["ranking"] == {"players": 2, "average": 8.0, "beaten": 100}
    assert other.get("/api/culture").json()["daily"]["finished"] is True


def test_subject_quiz_and_ready_subjects(client: TestClient, writer: FakeProvider) -> None:
    writer.responses = [batch("nature")]
    quiz = client.post(
        "/api/culture/quizzes", json={"kind": "subject", "subject": "Les volcans"}
    ).json()
    assert quiz["title"] == "Les volcans" and len(quiz["questions"]) == 10
    assert "<sujet>Les volcans</sujet>" in writer.prompts[0]
    subjects = client.get("/api/culture").json()["subjects"]
    assert subjects == [{"subject": "Les volcans", "theme": "nature", "questions": 12, "unseen": 2}]


def test_refused_subject(client: TestClient, writer: FakeProvider) -> None:
    writer.responses = [{"refused": "Il s'agit d'une personne privée."}]
    response = client.post(
        "/api/culture/quizzes", json={"kind": "subject", "subject": "Mon voisin Paul"}
    )
    assert response.status_code == 422
    assert "personne privée" in response.json()["detail"]


def test_without_ai_and_without_questions(client: TestClient) -> None:
    app.dependency_overrides[culture_ai] = lambda: CultureAI(None, None)
    response = client.post("/api/culture/quizzes", json={"kind": "mix"})
    assert response.status_code == 503
    assert "Réglages" in response.json()["detail"]


def test_ai_failure_is_reported(client: TestClient, writer: FakeProvider) -> None:
    response = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "arts"})
    assert response.status_code == 424
    assert (
        client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "x"}).status_code == 422
    )


def test_reviewer_drops_doubtful_questions(client: TestClient) -> None:
    writer, reviewer = FakeProvider([batch("geographie")]), FakeProvider()
    reviewer.responses = [{"verdicts": [{"number": n, "keep": n != 1} for n in range(1, 13)]}]
    app.dependency_overrides[culture_ai] = lambda: CultureAI(writer, reviewer)
    quiz = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "geographie"}).json()
    assert len(quiz["questions"]) == 10
    overview = client.get("/api/culture").json()
    assert next(t for t in overview["themes"] if t["code"] == "geographie")["available"] == 11


def test_reports_hide_a_question(
    client: TestClient, writer: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    writer.responses = [batch("musique")]
    other = new_client("autre@example.com")
    app.dependency_overrides[culture_ai] = lambda: CultureAI(writer, None)
    quiz = other.post("/api/culture/quizzes", json={"kind": "theme", "theme": "musique"}).json()
    mine = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "musique"}).json()
    # Une question servie aux deux comptes (10 sur 12 chacun).
    qid = next(
        q["id"] for q in quiz["questions"] if q["id"] in {m["id"] for m in mine["questions"]}
    )
    position = [q["id"] for q in quiz["questions"]].index(qid)
    # Une question jamais servie à ce compte ne se signale pas.
    third = new_client("troisieme@example.com")
    assert third.post(f"/api/culture/questions/{qid}/report", json={}).status_code == 404
    out = other.post(f"/api/culture/questions/{qid}/report", json={"reason": "Date fausse"})
    assert out.json() == {"hidden": False}
    assert other.get(f"/api/culture/quizzes/{quiz['id']}").json()["questions"][position]["reported"]
    # L'administrateur (premier compte) la retire pour tous dès son signalement.
    assert client.post(f"/api/culture/questions/{qid}/report", json={}).json() == {"hidden": True}
    musique = next(t for t in client.get("/api/culture").json()["themes"] if t["code"] == "musique")
    assert musique["available"] == 11


def test_write_batch_keeps_questions_when_review_fails() -> None:
    import asyncio

    writer = FakeProvider([batch("arts")])
    reviewer = FakeProvider()  # aucune réponse : la relecture échoue
    questions = asyncio.run(generate.write_batch(writer, reviewer, "arts", "", []))
    assert len(questions) == 12


def test_write_batch_raises_on_writer_failure() -> None:
    import asyncio

    with pytest.raises(AIError):
        asyncio.run(generate.write_batch(FakeProvider(), None, "arts", "", []))


def test_long_questions_with_the_same_start_are_not_duplicates() -> None:
    start = "Parmi ces animaux, lequel est le seul mammifère vraiment capable de "
    assert rules.fingerprint(start + "voler ?") != rules.fingerprint(start + "pondre des œufs ?")
    assert len(rules.fingerprint(start)) == 64  # tient dans la colonne
    assert rules.fingerprint("?!… ¿") == ""  # rien à comparer : écartée par store


def test_subject_questions_only_serve_their_subject(
    client: TestClient, writer: FakeProvider
) -> None:
    writer.responses = [batch("nature"), batch("nature")]
    subject = client.post(
        "/api/culture/quizzes", json={"kind": "subject", "subject": "Les volcans"}
    ).json()
    theme = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "nature"})
    assert theme.status_code == 201, theme.text
    # La partie de thème a fait écrire son propre lot : aucune question du sujet n'y figure.
    assert len(writer.prompts) == 2 and "Thème : nature" in writer.prompts[1]
    subject_ids = {q["id"] for q in subject["questions"]}
    assert not subject_ids & {q["id"] for q in theme.json()["questions"]}


def test_encyclopedia_counts_distinct_questions(
    client: TestClient, writer: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Une question revue et juste plusieurs fois ne compte qu'une fois pour « Encyclopédie »."""
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from app.db import get_session_factory
    from app.models import User

    writer.responses = [batch("histoire")]
    quiz = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "histoire"}).json()
    _play(client, quiz, good=lambda i: i > 0)  # la première ratée : elle part dans « À revoir »
    for days in (1, 4):  # revue juste le lendemain, puis 3 jours plus tard
        moment = datetime.now(UTC) + timedelta(days=days)
        monkeypatch.setattr(learning, "now", lambda m=moment: m)
        review = client.post("/api/culture/quizzes", json={"kind": "review"}).json()
        _play(client, review)
    factory: Callable[[], Session] = app.dependency_overrides[get_session_factory]()
    with factory() as session:
        user_id = session.scalars(select(User.id)).one()
        stats = learning._stats(session, user_id, {}, learning.today_of(session, user_id))
    assert stats["culture_correct"] == 10  # 9 justes du premier coup + 1 revue, pas 11


@pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL", "").startswith("postgresql"),
    reason="verrou de ligne : PostgreSQL seulement (SQLite n'a qu'une connexion ici)",
)
def test_last_two_answers_sent_together_finish_the_quiz(
    client: TestClient, writer: FakeProvider, session_factory: Any
) -> None:
    """Deux réponses envoyées en même temps : la partie se termine et le score les compte."""
    import threading

    from app.culture import service
    from app.models import TriviaQuestion, TriviaQuiz

    writer.responses = [batch("histoire")]
    quiz = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "histoire"}).json()
    questions = quiz["questions"]
    for q in questions[:-2]:
        client.post(
            f"/api/culture/quizzes/{quiz['id']}/answers",
            json={"question_id": q["id"], "choice": _right(q)},
        )
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def send(q: dict[str, Any]) -> None:
        with session_factory() as session:
            row = session.get(TriviaQuiz, quiz["id"])
            right = session.get(TriviaQuestion, q["id"]).correct_index
            barrier.wait()
            try:
                service.answer(session, row.user_id, row, q["id"], right)
            except BaseException as exc:  # noqa: BLE001 - remonté au test
                errors.append(exc)

    threads = [threading.Thread(target=send, args=(q,)) for q in questions[-2:]]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    final = client.get(f"/api/culture/quizzes/{quiz['id']}").json()
    assert final["result"] is not None and final["result"]["correct"] == 10
