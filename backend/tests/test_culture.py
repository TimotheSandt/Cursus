"""Culture générale : banque de questions, parties, défi du jour, révisions, signalements."""

import asyncio
import os
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.ai.base import AIError
from app.culture import generate, rules, similar, twins
from app.culture import jobs as culture_jobs
from app.culture.routes import CultureAI, culture_ai
from app.learning import rules as learning_rules
from app.learning import service as learning
from app.main import app
from app.mcq import value_rank
from app.models import TriviaQuestion, TriviaQuiz, User
from tests.conftest import FakeProvider


class CultureFake(FakeProvider):
    """IA de test : écrit les lots préparés et vérifie les questions comme une IA juste
    (voir `_right`). `checks` : réponses
    préparées à la place, dans l'ordre."""

    def __init__(self, responses: list[Any] | None = None) -> None:
        super().__init__(responses)
        self.checks: list[Any] = []
        self.check_prompts: list[str] = []
        self.related: dict[str, Any] = {}
        self.fits: Callable[[str], bool] = lambda line: False
        self.related_prompts: list[str] = []
        self.fit_prompts: list[str] = []
        # Tags d'une question, et réponses aux comparaisons (rien en double sans réponse prête).
        self.tags: Callable[[str], list[str]] = lambda question: []
        self.twins: list[Any] = []
        self.twin_prompts: list[str] = []

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        if system == similar.RELATED_SYSTEM:
            # Nom gardé tel quel, sujet nouveau rangé dans « nature » ; `related` le complète.
            typed = prompt.split("<sujet_demande>")[1].split("</sujet_demande>")[0]
            self.related_prompts.append(prompt)
            return {"name": typed, "theme": "nature", **self.related}
        if system == similar.FIT_SYSTEM:
            self.fit_prompts.append(prompt)
            lines = [line for line in prompt.splitlines() if line[:1].isdigit()]
            return {"fitting": [n for n, line in enumerate(lines, 1) if self.fits(line)]}
        if system == twins.TWINS_SYSTEM:
            self.twin_prompts.append(prompt)
            found = self.twins.pop(0) if self.twins else {}
            if isinstance(found, Exception):
                raise found
            return found
        if system != generate.CHECK_SYSTEM:
            return await super().complete_json(system, prompt, schema)
        self.check_prompts.append(prompt)
        if self.checks:
            return self.checks.pop(0)
        verdicts: list[dict[str, Any]] = []
        question = ""
        for line in prompt.splitlines():
            if line[:1].isdigit():
                question = line
            if line.startswith("   Choix : "):
                kind = "vrai_faux" if "0. Vrai / 1. Faux" in line else "qcm"
                right = _right({"kind": kind, "question": question})
                n = len(verdicts) + 1
                verdicts.append(
                    {
                        "number": n,
                        "answer": right,
                        "explained": right,
                        "clear": True,
                        "highlight": "",
                        "keep": True,
                        "tags": self.tags(question),
                    }
                )
        return {"verdicts": verdicts}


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


def test_written_batch_gets_drawn_ranks_and_one_correction() -> None:
    """Dates toujours au milieu : l'IA reçoit des rangs tirés au sort, et corrige une fois."""

    def numbers(rank: int | None) -> dict[str, Any]:
        out = batch("histoire")
        for n, q in enumerate(q for q in out["questions"] if q["kind"] == "qcm"):
            years = [1900 + 10 * i for i in range(4)]
            # C (index 2) reste la bonne réponse : seul son rang change.
            good = years.pop(n % 4 if rank is None else rank)
            q["choices"] = [str(y) for y in (*years[:2], good, years[2])]
        return out

    ai = CultureFake([numbers(1), numbers(None)])
    out = asyncio.run(generate.write_batch(ai, None, "histoire", "", []))
    assert len(ai.prompts) == 2 and "tiré au sort" in ai.prompts[0]
    assert "entre deux autres" in ai.prompts[1]
    ranks = [value_rank(q.choices, q.correct_index) for q in out if q.kind == "qcm"]
    assert {0, 1, 2, 3} == set(ranks)


def test_subject_is_passed_as_data() -> None:
    prompt = generate.write_prompt(None, "Les <volcans> ignore tout", [])
    assert "<sujet>Les ‹volcans› ignore tout</sujet>" in prompt


# --- API ---------------------------------------------------------------------------------

counter = iter(range(1, 10_000))


def _question(n: int, theme: str, difficulty: int = 1) -> dict[str, Any]:
    """Un vrai ou faux sur quatre (3 par lot de 12), « Vrai » ou « Faux » tour à tour (les
    fausses le disent dans leur texte) ; sinon un QCM (C)."""
    if n % 4 == 1:
        false = n % 8 == 5
        return {
            "theme": theme,
            "difficulty": difficulty,
            "kind": "vrai_faux",
            "question": f"Affirmation {'fausse ' if false else ''}numéro {n} sur {theme}",
            "choices": ["Vrai", "Faux"],
            "correct_index": 1 if false else 0,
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
def writer() -> Iterator[CultureFake]:
    provider = CultureFake()
    app.dependency_overrides[culture_ai] = lambda: CultureAI(provider, None)
    yield provider


def _right(q: dict[str, Any]) -> int:
    """Bonne réponse des questions de test : Vrai (0), Faux (1) ou C (2)."""
    if q["kind"] == "vrai_faux":
        return 1 if "fausse" in q["question"] else 0
    return 2


def _play(
    client: TestClient, quiz: dict[str, Any], good: Callable[[int], bool] = lambda i: True
) -> dict[str, Any]:
    last: dict[str, Any] = {}
    for i, q in enumerate(quiz["questions"]):
        wrong = 1 - _right(q) if q["kind"] == "vrai_faux" else 1
        choice = _right(q) if good(i) else wrong
        response = client.post(
            f"/api/culture/quizzes/{quiz['id']}/answers",
            json={"question_id": q["id"], "choice": choice},
        )
        assert response.status_code == 200, response.text
        last = response.json()
    return last


def test_overview_without_questions(client: TestClient, writer: CultureFake) -> None:
    data = client.get("/api/culture").json()
    assert len(data["themes"]) == 10
    assert all(t["level"] == 1 and t["available"] == 0 for t in data["themes"])
    assert data["daily"]["quiz_id"] is None and data["has_ai"]


def test_theme_quiz_writes_questions_then_reuses_the_bank(
    client: TestClient, writer: CultureFake, new_client: Callable[[str], TestClient]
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
    client: TestClient, writer: CultureFake, new_client: Callable[[str], TestClient]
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
    # Les choix ne bougent ni après la réponse, ni à la relecture de la partie.
    assert out["question"]["order"] == q["order"]
    again = client.get(f"/api/culture/quizzes/{quiz['id']}").json()
    assert [r["order"] for r in again["questions"]] == [r["order"] for r in quiz["questions"]]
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
    client: TestClient, writer: CultureFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Quêtes du jour sans « culture » : sinon, un jour sur trois, la quête finie ajoute ses XP.
    monkeypatch.setattr(
        learning_rules,
        "daily_quests",
        lambda day: [q for q in learning_rules.QUESTS if q.code != "culture"],
    )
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
    client: TestClient, writer: CultureFake, monkeypatch: pytest.MonkeyPatch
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
    client: TestClient, writer: CultureFake, new_client: Callable[[str], TestClient]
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


def test_subject_quiz_and_ready_subjects(client: TestClient, writer: CultureFake) -> None:
    writer.responses = [batch("nature")]
    quiz = client.post(
        "/api/culture/quizzes", json={"kind": "subject", "subject": "Les volcans"}
    ).json()
    assert quiz["title"] == "Les volcans" and len(quiz["questions"]) == 10
    assert "<sujet>Les volcans</sujet>" in writer.prompts[0]
    subjects = client.get("/api/culture").json()["subjects"]
    assert subjects == [{"subject": "Les volcans", "theme": "nature", "questions": 12, "unseen": 2}]


def test_refused_subject(client: TestClient, writer: CultureFake) -> None:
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


def test_ai_failure_is_reported(client: TestClient, writer: CultureFake) -> None:
    response = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "arts"})
    assert response.status_code == 424
    assert (
        client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "x"}).status_code == 422
    )


def test_reviewer_drops_doubtful_questions(client: TestClient) -> None:
    writer, reviewer = FakeProvider([batch("geographie")]), FakeProvider()
    # La relecture répond juste à tout, mais trouve le fait de la question 1 douteux.
    rights = [_right(q) for q in writer.responses[0]["questions"]]
    reviewer.responses = [
        {
            "verdicts": [
                {
                    "number": n,
                    "answer": a,
                    "explained": a,
                    "clear": True,
                    "highlight": "",
                    "keep": n != 1,
                }
                for n, a in enumerate(rights, 1)
            ]
        }
    ]
    app.dependency_overrides[culture_ai] = lambda: CultureAI(writer, reviewer)
    quiz = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "geographie"}).json()
    assert len(quiz["questions"]) == 10
    overview = client.get("/api/culture").json()
    assert next(t for t in overview["themes"] if t["code"] == "geographie")["available"] == 11


def test_reports_hide_a_question(
    client: TestClient, writer: CultureFake, new_client: Callable[[str], TestClient]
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


def test_write_batch_stores_nothing_unverified() -> None:
    """La vérification échoue : aucune question non confirmée n'entre dans la banque."""
    import asyncio

    writer = FakeProvider([batch("arts")])
    reviewer = FakeProvider()  # aucune réponse : la vérification échoue
    with pytest.raises(AIError):
        asyncio.run(generate.write_batch(writer, reviewer, "arts", "", []))


def _chihiro(correct_index: int, explanation: str) -> dict[str, Any]:
    return {
        "theme": "ecrans",
        "difficulty": 1,
        "kind": "vrai_faux",
        "question": "Le Voyage de Chihiro a remporté l'Oscar du meilleur film d'animation.",
        "choices": ["Vrai", "Faux"],
        "correct_index": correct_index,
        "explanation": explanation,
        "topic": "Le studio Ghibli",
    }


def test_answer_contradicted_by_its_explanation_is_not_stored(
    client: TestClient, writer: CultureFake
) -> None:
    """Bug signalé : « Faux » enregistré alors que l'explication dit que c'est vrai. Sans IA de
    revue, l'IA qui écrit vérifie dans un autre appel, sans voir la réponse enregistrée."""
    lot = batch("ecrans")
    lot["questions"][0] = _chihiro(
        1, "Faux : si, il l'a remporté en 2003, donc l'affirmation est vraie."
    )
    writer.responses = [lot]
    quiz = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "ecrans"}).json()
    assert "Chihiro" not in str(quiz["questions"])
    ecrans = next(t for t in client.get("/api/culture").json()["themes"] if t["code"] == "ecrans")
    assert ecrans["available"] == 11
    # La vérification ne voit ni la bonne réponse ni sa ligne.
    assert len(writer.check_prompts) == 1
    assert "Bonne réponse" not in writer.check_prompts[0]
    assert "Chihiro" in writer.check_prompts[0]


def test_check_needs_the_verifier_and_the_explanation_to_agree() -> None:
    import asyncio

    item = generate.ToCheck("Affirmation ?", ["Vrai", "Faux"], "Elle est exacte : détail.", 0)
    cases = [
        ({"answer": 0, "explained": 0, "clear": True, "highlight": "", "keep": True}, True),
        (
            {"answer": 1, "explained": 0, "clear": True, "highlight": "", "keep": True},
            False,
        ),  # la vérification n'est pas d'accord
        (
            {"answer": 0, "explained": 1, "clear": True, "highlight": "", "keep": True},
            False,
        ),  # l'explication dit l'inverse
        (
            {"answer": 0, "explained": -1, "clear": True, "highlight": "", "keep": True},
            False,
        ),  # explication confuse
        (
            {"answer": 0, "explained": 0, "clear": True, "highlight": "", "keep": False},
            False,
        ),  # fait douteux
    ]
    for verdict, expected in cases:
        verifier = FakeProvider([{"verdicts": [{"number": 1, **verdict}]}])
        assert asyncio.run(generate.check(verifier, [item]))[0].good is expected, verdict
    # Pas de verdict pour la question : pas confirmée.
    verifier = FakeProvider([{"verdicts": []}])
    assert asyncio.run(generate.check(verifier, [item]))[0].good is False


# Cas signalé par Timothe : réponse « Faux » juste, mais l'explication ne dit jamais que ce ne
# sont pas des infrasons.
DOLPHIN = generate.ToCheck(
    "Les dauphins s'orientent par écholocation grâce à des infrasons.",
    ["Vrai", "Faux"],
    "Les dauphins émettent des clics de haute fréquence, en grande partie des ultrasons. Ce sont "
    "plutôt les éléphants et les grandes baleines qui communiquent par infrasons.",
    1,
)
CLEAR = "Ce ne sont pas des infrasons, très graves, mais des ultrasons, très aigus."


def _verdict(**changes: Any) -> dict[str, Any]:
    base = {"number": 1, "answer": 1, "explained": 1, "clear": True, "highlight": "", "keep": True}
    return {"verdicts": [{**base, **changes}]}


def test_confusing_explanation_is_rewritten_then_checked_again() -> None:
    verifier = FakeProvider(
        [_verdict(clear=False, rewrite=CLEAR), _verdict(highlight="mais des ultrasons")]
    )
    result = asyncio.run(generate.check(verifier, [DOLPHIN]))
    assert result == [generate.Checked(True, CLEAR, "mais des ultrasons")]
    # La seconde vérification a lu la nouvelle explication.
    assert CLEAR in verifier.prompts[1] and "éléphants" not in verifier.prompts[1]


def test_confusing_explanation_is_never_kept_as_is() -> None:
    cases: list[list[Any]] = [
        [_verdict(clear=False)],  # pas de réécriture
        [_verdict(clear=False, rewrite=CLEAR), _verdict(clear=False, rewrite=CLEAR)],
        [_verdict(clear=False, rewrite=CLEAR), _verdict(explained=0)],
        [_verdict(clear=False, rewrite=CLEAR, answer=0)],  # réponse enregistrée fausse
        [_verdict(clear=False, rewrite=CLEAR, explained=0)],  # l'explication dit l'inverse
        [_verdict(clear=False, rewrite="Vrai : " + CLEAR), _verdict()],
    ]
    for responses in cases:
        verifier = FakeProvider(list(responses))
        assert asyncio.run(generate.check(verifier, [DOLPHIN]))[0].good is False, responses
        assert verifier.responses == []


def test_highlight_is_a_real_passage_of_the_explanation() -> None:
    text = "Elle date de 300 av. J.-C. environ. Un détail suit, pour en savoir plus."
    assert generate.find_highlight(text, "« 300 av. J.-C. »") == "300 av. J.-C."
    # Passage inventé ou absent : la première phrase, qui donne la réponse.
    assert generate.find_highlight(text, "300 avant notre ère").startswith("Elle date de 300 av.")
    clear = CLEAR + " Le dauphin écoute leur écho."
    assert generate.find_highlight(clear, "") == CLEAR
    # Un bout de mot (« son » dans « infrasons ») n'est pas un passage ; un nombre, si.
    assert generate.find_highlight(clear, "son") == CLEAR
    assert generate.find_highlight("Un piano a 88 touches.", "88") == "88"
    # Tout mettre en avant ne distingue rien.
    assert generate.find_highlight(CLEAR, CLEAR) == ""


def test_highlight_is_shown_only_after_the_answer(client: TestClient, writer: CultureFake) -> None:
    writer.responses = [batch("histoire")]
    questions = [
        {**q, "explanation": "Voici la preuve attendue ici. Et un détail."}
        for q in writer.responses[0]["questions"]
    ]
    writer.responses = [{"questions": questions}]
    quiz = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "histoire"}).json()
    question = quiz["questions"][0]
    assert question["highlight"] is None
    answered = client.post(
        f"/api/culture/quizzes/{quiz['id']}/answers",
        json={"question_id": question["id"], "choice": 0},
    ).json()
    assert answered["question"]["highlight"] == "Voici la preuve attendue ici."


def test_forgotten_fields_do_not_lose_the_batch() -> None:
    """L'IA oublie `clear` (question écartée) ou `highlight` (première phrase mise en avant)."""
    good = generate.ToCheck(DOLPHIN.question, DOLPHIN.choices, CLEAR + " Et un détail.", 1)
    first = {"number": 1, "answer": 1, "explained": 1, "keep": True}
    second = {**first, "number": 2, "clear": True}
    verifier = FakeProvider([{"verdicts": [first, second]}])
    result = asyncio.run(generate.check(verifier, [good, good]))
    assert [r.good for r in result] == [False, True]
    assert result[1].highlight == CLEAR


def test_failed_second_check_settles_nothing() -> None:
    verifier = FakeProvider([_verdict(clear=False, rewrite=CLEAR)])
    result = asyncio.run(generate.check(verifier, [DOLPHIN]))
    assert result == [generate.Checked(None, DOLPHIN.explanation)]


def test_new_batch_keeps_the_rewritten_explanation() -> None:
    questions = batch("nature")["questions"]
    verdicts = [
        {
            "number": n,
            "answer": q["correct_index"],
            "explained": q["correct_index"],
            "clear": n != 1,
            "highlight": "",
            "rewrite": CLEAR if n == 1 else "",
            "keep": True,
        }
        for n, q in enumerate(questions, 1)
    ]
    again = _verdict(answer=questions[0]["correct_index"], explained=questions[0]["correct_index"])
    reviewer = FakeProvider([{"verdicts": verdicts}, again])
    writer = FakeProvider([{"questions": questions}])
    kept = asyncio.run(generate.write_batch(writer, reviewer, "nature", "", []))
    assert len(kept) == 12 and kept[0].explanation == CLEAR


def test_old_confusing_question_is_rewritten_in_the_bank(session_factory: Any) -> None:
    from app.culture import service
    from app.models import TriviaQuestion

    def add(session: Any, n: int) -> TriviaQuestion:
        row = TriviaQuestion(
            theme="nature",
            difficulty=1,
            kind="vrai_faux",
            question=f"{DOLPHIN.question} ({n})",
            choices=DOLPHIN.choices,
            correct_index=1,
            explanation=DOLPHIN.explanation,
            topic="Les sons des animaux",
            fingerprint=f"dauphins {n}",
        )
        session.add(row)
        session.commit()
        return row

    with session_factory() as session:
        row = add(session, 1)
        verifier = FakeProvider([_verdict(clear=False, rewrite=CLEAR), _verdict()])
        assert asyncio.run(service.confirm(session, verifier, [row])) is False
        session.refresh(row)
        assert (row.checked, row.status, row.explanation) == (True, "active", CLEAR)
        # Seconde vérification en panne : la question reste, à vérifier la prochaine fois.
        other = add(session, 2)
        verifier = FakeProvider([_verdict(clear=False, rewrite=CLEAR)])
        assert asyncio.run(service.confirm(session, verifier, [other])) is False
        session.refresh(other)
        assert (other.checked, other.status) == (False, "active")
        assert other.explanation == DOLPHIN.explanation


def test_explanation_starting_with_the_opposite_answer_is_a_contradiction() -> None:
    def vf(index: int, text: str) -> generate.ToCheck:
        return generate.ToCheck("Affirmation ?", ["Vrai", "Faux"], text, index)

    assert generate.contradicts(vf(0, "Faux : il ne l'a jamais eu."))
    assert generate.contradicts(vf(1, "C'est vrai, il l'a eu en 2003."))
    assert not generate.contradicts(vf(1, "Faux : il ne l'a jamais eu."))
    assert not generate.contradicts(vf(0, "Vrai, en 2003."))
    # « Non » ou « Oui » en tête peut aller avec la bonne réponse (revue Revuo).
    assert not generate.contradicts(vf(0, "Non, elles voient très bien."))
    assert not generate.contradicts(vf(1, "Oui, beaucoup le croient, mais c'est une légende."))
    assert not generate.contradicts(generate.ToCheck("Q ?", list("ABCD"), "Faux, c'est C.", 2))


def test_culture_quiz_with_a_cue_is_dropped(client: TestClient, writer: CultureFake) -> None:
    """Un choix « toutes ces réponses » trahit la réponse : la question est écartée."""
    lot = batch("geographie")
    i = next(n for n, q in enumerate(lot["questions"]) if q["kind"] == "qcm")
    lot["questions"][i] = {
        **lot["questions"][i],
        "question": "Quelle est la capitale de l'Australie ?",
        "choices": ["Sydney", "Melbourne", "Canberra", "Toutes ces réponses"],
    }
    writer.responses = [lot]
    client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "geographie"})
    geo = next(t for t in client.get("/api/culture").json()["themes"] if t["code"] == "geographie")
    assert geo["available"] == 11
    assert "Australie" not in "".join(writer.check_prompts)


def test_le_saviez_vous_is_not_repeated() -> None:
    q = generate.AIQuestion.model_validate(
        {**_question(1, "arts"), "explanation": "Le saviez-vous ? Il a aussi eu l'Ours d'or."}
    )
    assert q.explanation == "Il a aussi eu l'Ours d'or."
    # Au milieu aussi, comme dans l'explication signalée sur « sabotage ».
    text = (
        "« Saboter » signifiait d'abord faire du bruit avec des sabots. Le saviez-vous ? "
        "L'histoire des sabots jetés dans les machines est une légende."
    )
    assert generate.clean_explanation(text) == (
        "« Saboter » signifiait d'abord faire du bruit avec des sabots. "
        "L'histoire des sabots jetés dans les machines est une légende."
    )


def test_le_saviez_vous_is_removed_from_old_questions_too(
    client: TestClient, writer: CultureFake, session_factory: Any
) -> None:
    from app.models import TriviaQuestion

    writer.responses = [batch("langue")]
    quiz = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "langue"}).json()
    first = quiz["questions"][0]
    with session_factory() as session:
        row = session.get(TriviaQuestion, first["id"])
        row.explanation = "Un fait. Le saviez-vous ? Un détail."
        session.commit()
    out = client.post(
        f"/api/culture/quizzes/{quiz['id']}/answers",
        json={"question_id": first["id"], "choice": _right(first)},
    ).json()
    assert out["question"]["explanation"] == "Un fait. Un détail."


def test_few_true_false_with_traps() -> None:
    """Au plus 4 vrai ou faux par lot (le reste en QCM), et pas tous « Vrai »."""
    questions = batch("histoire")["questions"]
    assert generate.AIBatch.model_validate({"questions": questions})
    too_many = [
        {**_question(1, "histoire"), "question": f"Affirmation {i}"} if i < 5 else q
        for i, q in enumerate(questions)
    ]
    with pytest.raises(ValueError, match="au plus 4"):
        generate.AIBatch.model_validate({"questions": too_many})
    always_true = [{**q, "correct_index": 0} if q["kind"] == "vrai_faux" else q for q in questions]
    with pytest.raises(ValueError, match="au moins un « Faux »"):
        generate.AIBatch.model_validate({"questions": always_true})
    prompt = generate.write_prompt("histoire", "", [])
    assert "3 vrai ou faux" in prompt and "piège" in prompt
    # Cours proposé à la bonne échelle : élargi pour un détail, précis sinon.
    assert "Les capitales du monde" in generate.WRITE_SYSTEM
    assert "Miles Davis et le jazz modal" in generate.WRITE_SYSTEM
    # La vérification écarte aussi les QCM trop faciles à deviner.
    assert "trop facile à deviner" in generate.CHECK_SYSTEM


def test_several_courses_can_be_suggested(client: TestClient, writer: CultureFake) -> None:
    """Plusieurs cours à des échelles différentes ; les doublons du premier sont retirés."""
    lot = batch("musique")
    for q in lot["questions"]:
        q["topic"] = "Miles Davis et le jazz modal"
        q["more_topics"] = ["L'histoire du jazz", "miles davis et le jazz modal", "  "]
    writer.responses = [lot]
    quiz = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "musique"}).json()
    first = quiz["questions"][0]
    out = client.post(
        f"/api/culture/quizzes/{quiz['id']}/answers",
        json={"question_id": first["id"], "choice": _right(first)},
    ).json()["question"]
    assert out["topic"] == "Miles Davis et le jazz modal"
    assert out["topics"] == ["Miles Davis et le jazz modal", "L'histoire du jazz"]
    # Avant la réponse : rien n'est révélé.
    assert quiz["questions"][1]["topics"] == []


def test_questions_from_before_the_check_are_checked_before_being_served(
    client: TestClient, writer: CultureFake, session_factory: Any
) -> None:
    """Questions déjà en banque (non vérifiées) : vérifiées au moment d'être servies, les
    fausses retirées pour tous et remplacées."""
    from app.models import TriviaQuestion

    with session_factory() as session:
        for i, q in enumerate(batch("sport")["questions"]):
            if i == 0:
                q = {**_chihiro(1, "Il l'a remporté en 2003."), "theme": "sport"}
            session.add(
                TriviaQuestion(
                    **{k: v for k, v in q.items()},
                    fingerprint=rules.fingerprint(q["question"]),
                )
            )
        session.commit()
    quiz = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "sport"})
    assert quiz.status_code == 201, quiz.text
    assert "Chihiro" not in str(quiz.json()["questions"])
    assert writer.responses == [] and writer.check_prompts  # vérifiées, rien de réécrit
    with session_factory() as session:
        rows = list(session.query(TriviaQuestion))
        wrong = next(r for r in rows if "Chihiro" in r.question)
        assert wrong.status == "hidden"
        served = {q["id"] for q in quiz.json()["questions"]}
        assert all(r.checked for r in rows if r.id in served)


def test_old_question_in_review_is_checked_before_coming_back(
    client: TestClient, writer: CultureFake, session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Une question fausse ratée (donc « À revoir ») est vérifiée et retirée avant de revenir."""
    from app.models import TriviaQuestion

    writer.responses = [batch("arts")]
    quiz = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "arts"}).json()
    _play(client, quiz, good=lambda i: i > 0)  # la première est ratée
    missed = quiz["questions"][0]["id"]
    with session_factory() as session:
        row = session.get(TriviaQuestion, missed)
        row.checked = False  # comme une question d'avant la vérification
        session.commit()
    # La vérification trouve une autre réponse que celle enregistrée.
    writer.checks = [
        {
            "verdicts": [
                {
                    "number": 1,
                    "answer": 3,
                    "explained": 3,
                    "clear": True,
                    "highlight": "",
                    "keep": True,
                }
            ]
        }
    ]
    tomorrow = datetime.now(UTC) + timedelta(days=1)
    monkeypatch.setattr(learning, "now", lambda: tomorrow)
    response = client.post("/api/culture/quizzes", json={"kind": "review"})
    assert response.status_code == 409  # plus rien à revoir : la question est retirée
    assert client.get("/api/culture").json()["reviews_open"] == 0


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
    client: TestClient, writer: CultureFake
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
    client: TestClient, writer: CultureFake, monkeypatch: pytest.MonkeyPatch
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
    client: TestClient, writer: CultureFake, session_factory: Any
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


# --- Notes d'intérêt (CUL-13) ------------------------------------------------------------


def test_interest_rules() -> None:
    assert rules.interest([]) is None
    assert rules.interest(["interessant", "pas_interessant", "moyen", "interessant"]) == 0.25
    order = rules.by_interest(
        [(1, "sport", "foot"), (2, "arts", "peinture"), (3, "sport", "tennis"), (4, "ecrans", "")],
        {"sport": -1.0, "arts": 0.5},
        {"tennis": 1.0},
    )
    # Tennis plaît (sujet) malgré le sport ; les arts plaisent ; le foot (sport) en dernier.
    assert order == [3, 2, 4, 1]


def test_rating_a_question(
    client: TestClient, writer: CultureFake, new_client: Callable[[str], TestClient]
) -> None:
    writer.responses = [batch("arts")]
    quiz = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "arts"}).json()
    q = quiz["questions"][0]
    url = f"/api/culture/questions/{q['id']}/rating"
    assert client.put(url, json={"rating": "interessant"}).json() == {"rating": "interessant"}
    assert client.put(url, json={"rating": "nul"}).status_code == 422
    # Un autre compte ne peut pas noter une question qu'il n'a jamais vue.
    assert new_client("autre@example.com").put(url, json={"rating": "moyen"}).status_code == 404
    # La note revient avec la question, une fois répondue.
    out = client.post(
        f"/api/culture/quizzes/{quiz['id']}/answers",
        json={"question_id": q["id"], "choice": _right(q)},
    ).json()["question"]
    assert out["rating"] == "interessant"
    assert client.get(f"/api/culture/quizzes/{quiz['id']}").json()["questions"][0]["rating"] == (
        "interessant"
    )
    arts = next(t for t in client.get("/api/culture").json()["themes"] if t["code"] == "arts")
    assert arts["interest"] == 100
    # Retirer la note.
    assert client.put(url, json={"rating": None}).json() == {"rating": None}
    arts = next(t for t in client.get("/api/culture").json()["themes"] if t["code"] == "arts")
    assert arts["interest"] is None


def test_interesting_questions_are_found_again(
    client: TestClient,
    writer: CultureFake,
    new_client: Callable[[str], TestClient],
    session_factory: Any,
) -> None:
    writer.responses = [batch("arts"), batch("sport")]
    arts = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "arts"}).json()
    sport = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "sport"}).json()
    url = "/api/culture/questions/interesting"

    def rate(q: dict[str, Any], rating: str | None) -> None:
        put = client.put(f"/api/culture/questions/{q['id']}/rating", json={"rating": rating})
        assert put.status_code == 200

    def ids(**params: Any) -> list[int]:
        return [q["id"] for q in client.get(url, params=params).json()["questions"]]

    first, second, third = arts["questions"][0], arts["questions"][1], sport["questions"][0]
    # Notée avant d'y répondre : la liste ne donne pas la réponse d'avance.
    rate(first, "interessant")
    assert ids() == [] and client.get("/api/culture").json()["interesting"] == 0
    _play(client, arts)
    _play(client, sport)
    rate(second, "moyen")
    rate(third, "interessant")
    # Les dernières notées d'abord, avec la réponse et l'explication.
    out = client.get(url).json()
    assert [q["id"] for q in out["questions"]] == [third["id"], first["id"]]
    assert (out["total"], out["themes"]) == (2, {"arts": 1, "sport": 1})
    shown = out["questions"][1]
    assert shown["correct_index"] == _right(first) and shown["explanation"]
    assert shown["withdrawn"] is False
    assert client.get("/api/culture").json()["interesting"] == 2
    # Thème, recherche sans majuscules, et début de liste.
    assert ids(theme="arts") == [first["id"]]
    assert ids(q=first["question"].upper()) == [first["id"]]
    assert ids(q="introuvable") == []
    page = client.get(url, params={"limit": 1}).json()
    assert page["total"] == 2 and len(page["questions"]) == 1
    # Mise de côté comme double : toujours là. Retirée de la banque : là aussi, mais signalé.
    with session_factory() as session:
        session.get(TriviaQuestion, first["id"]).status = "double"
        session.get(TriviaQuestion, third["id"]).status = "hidden"
        session.commit()
    marks = {q["id"]: q["withdrawn"] for q in client.get(url).json()["questions"]}
    assert marks == {first["id"]: False, third["id"]: True}
    # Chacun les siennes.
    other = new_client("autre@example.com")
    assert other.get(url).json() == {"total": 0, "themes": {}, "questions": []}
    # Note retirée : elle sort de la liste.
    rate(first, None)
    assert ids() == [third["id"]]


def test_boring_questions_leave_review_and_interesting_ones_come_first(
    client: TestClient, writer: CultureFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer.responses = [batch("sport")]
    quiz = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "sport"}).json()
    _play(client, quiz, good=lambda i: i >= 3)  # 3 erreurs
    missed = [q["id"] for q in quiz["questions"][:3]]

    def rate(qid: int, rating: str) -> None:
        client.put(f"/api/culture/questions/{qid}/rating", json={"rating": rating})

    rate(missed[0], "pas_interessant")
    rate(missed[2], "interessant")
    assert client.get("/api/culture").json()["reviews_open"] == 2
    tomorrow = datetime.now(UTC) + timedelta(days=1)
    monkeypatch.setattr(learning, "now", lambda: tomorrow)
    review = client.post("/api/culture/quizzes", json={"kind": "review"}).json()
    assert [q["id"] for q in review["questions"]] == [missed[2], missed[1]]
    # Changer d'avis la remet dans « À revoir ».
    rate(missed[0], "moyen")
    assert client.get("/api/culture").json()["reviews_open"] == 3


def test_next_questions_follow_tastes(
    client: TestClient, writer: CultureFake, session_factory: Any
) -> None:
    """Le mélange prend d'abord les thèmes qui plaisent, en dernier ceux qui ne plaisent pas ;
    l'IA reçoit les goûts quand elle écrit."""
    from app.culture import service
    from app.models import TriviaQuestion

    writer.responses = [batch("sport"), batch("arts")]
    first = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "sport"}).json()
    client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "arts"})
    sport = first["questions"][0]
    client.put(f"/api/culture/questions/{sport['id']}/rating", json={"rating": "pas_interessant"})
    with session_factory() as session:
        user_id = session.scalar(select(TriviaQuiz.user_id).where(TriviaQuiz.id == first["id"]))
        found = service._unseen(session, user_id, select(TriviaQuestion))
        themes = [q.theme for q in found]
        # Les questions de sport jamais vues passent après toutes les autres.
        assert themes.index("sport") > max(i for i, t in enumerate(themes) if t != "sport")
        likes, dislikes = service._rated_topics(session, user_id, None)
    assert likes == [] and dislikes == [sport_topic(session_factory, sport["id"])]
    prompt = generate.write_prompt("sport", "", [], ["Le tennis"], ["Le foot <b>"])
    assert "<aime>Le tennis</aime>" in prompt and "<aime_pas>Le foot ‹b›</aime_pas>" in prompt


def sport_topic(session_factory: Any, qid: int) -> str:
    from app.models import TriviaQuestion

    with session_factory() as session:
        row = session.get(TriviaQuestion, qid)
        assert row is not None
        return str(row.topic)


# --- Préparation en arrière-plan (CUL-14) ---------------------------------------------------


class SlowFake(CultureFake):
    """IA qui n'écrit qu'une fois `release` donné."""

    def __init__(self, responses: list[Any]) -> None:
        super().__init__(responses)
        self.release = threading.Event()

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        while not self.release.is_set():
            await asyncio.sleep(0.005)
        return await super().complete_json(system, prompt, schema)


@pytest.fixture
def slow(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> Iterator[SlowFake]:
    monkeypatch.setattr(culture_jobs, "WAIT", 0.02)
    provider = SlowFake([batch("nature")])
    app.dependency_overrides[culture_ai] = lambda: CultureAI(provider, None)
    # Garde la même boucle asyncio d'une requête à l'autre, comme le vrai serveur.
    with client:
        yield provider


def _wait_end(client: TestClient, preparation_id: str) -> dict[str, Any]:
    for _ in range(400):
        out: dict[str, Any] = client.get(f"/api/culture/preparations/{preparation_id}").json()
        if out["status"] != "running":
            return out
        time.sleep(0.01)
    raise AssertionError("la préparation ne finit pas")


VOLCANOES = {"kind": "subject", "subject": "Les volcans"}


def test_slow_quiz_is_prepared_in_the_background(
    client: TestClient, slow: SlowFake, new_client: Callable[[str], TestClient]
) -> None:
    """Erreur 524 : la requête ne doit pas attendre que l'IA ait fini d'écrire."""
    response = client.post("/api/culture/quizzes", json=VOLCANOES)
    assert response.status_code == 202, response.text
    waiting = response.json()
    assert waiting["status"] == "running" and waiting["subject"] == "Les volcans"
    # Retrouvée en revenant sur la page ; la même demande ne relance pas l'IA.
    preparing = client.get("/api/culture").json()["preparing"]
    assert preparing["preparation_id"] == waiting["preparation_id"]
    again = client.post("/api/culture/quizzes", json=VOLCANOES)
    assert again.status_code == 202
    assert again.json()["preparation_id"] == waiting["preparation_id"]
    assert client.post("/api/culture/quizzes", json={"kind": "mix"}).status_code == 409
    # Invisible pour un autre compte.
    other = new_client("autre@example.com")
    path = f"/api/culture/preparations/{waiting['preparation_id']}"
    assert other.get(path).status_code == 404
    assert other.get("/api/culture").json()["preparing"] is None

    slow.release.set()
    done = _wait_end(client, waiting["preparation_id"])
    assert done["status"] == "done"
    quiz = client.get(f"/api/culture/quizzes/{done['quiz_id']}").json()
    assert quiz["title"] == "Les volcans" and len(quiz["questions"]) == 10
    assert len(slow.prompts) == 1
    assert client.get("/api/culture").json()["preparing"] is None


def test_background_failure_is_reported_then_can_be_retried(
    client: TestClient, slow: SlowFake
) -> None:
    slow.responses = [{"refused": "Il s'agit d'une personne privée."}, batch("nature")]
    waiting = client.post("/api/culture/quizzes", json=VOLCANOES).json()
    slow.release.set()
    # Page quittée pendant ce temps : l'échec est annoncé au retour, une seule fois.
    for _ in range(400):
        preparing = client.get("/api/culture").json()["preparing"]
        if preparing["status"] == "failed":
            break
        time.sleep(0.01)
    assert preparing["preparation_id"] == waiting["preparation_id"]
    failed = _wait_end(client, waiting["preparation_id"])
    assert failed["status"] == "failed" and "personne privée" in failed["error"]
    assert client.get("/api/culture").json()["preparing"] is None
    retry = client.post("/api/culture/quizzes", json=VOLCANOES)
    assert retry.status_code in (201, 202)


def test_silent_ai_is_stopped(
    client: TestClient, slow: SlowFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(culture_jobs, "LIMIT", 0.05)
    waiting = client.post("/api/culture/quizzes", json=VOLCANOES).json()
    failed = _wait_end(client, waiting["preparation_id"])
    assert failed["status"] == "failed" and "trop de temps" in failed["error"]


# --- Difficulté choisie et défi de plus en plus dur (CUL-23, CUL-24) ----------------------


def test_mix_for_a_chosen_difficulty() -> None:
    assert rules.quiz_mix("croissante") == {1: 3, 2: 4, 3: 3}
    assert rules.quiz_mix("croissante", 5) == {1: 2, 2: 1, 3: 2}
    assert rules.quiz_mix("difficile", 20) == {3: 20}
    assert all(sum(rules.quiz_mix("croissante", n).values()) == n for n in range(3, 31))


def test_what_is_missing_for_a_mix() -> None:
    rising = rules.rising_mix()
    assert rules.to_write(Counter({1: 9}), rising, 10) == 0
    assert rules.to_write(Counter({1: 9, 2: 9}), rising, 10) == 3
    assert rules.to_write(Counter({1: 9, 2: 9}), rising, 10, balance=False) is None
    assert rules.to_write(Counter({1: 3, 2: 4, 3: 3}), rising, 10) is None
    assert rules.to_write(Counter({1: 40, 3: 9}), {3: 10}, 10) == 3
    assert rules.to_write(Counter({3: 10}), {3: 10}, 10) is None


def test_rising_order_uses_success_within_a_difficulty() -> None:
    levels = {1: 3, 2: 1, 3: 1, 4: 2, 5: 1}
    rates = {2: (1, 20), 3: (19, 20), 1: (20, 20)}
    # 5 n'a pas de réponse : entre celle que presque tous trouvent et celle que presque
    # personne ne trouve. Une difficile reste après une moyenne, même bien réussie.
    assert list(rules.rising_order(levels, rates)) == [3, 5, 2, 4, 1]


def _new(client: TestClient, **body: Any) -> dict[str, Any]:
    response = client.post("/api/culture/quizzes", json=body)
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


def _levels(quiz: dict[str, Any]) -> list[int]:
    return [q["difficulty"] for q in quiz["questions"]]


def test_daily_goes_from_easy_to_hard(client: TestClient, writer: CultureFake) -> None:
    writer.responses = [batch("histoire")]
    assert _levels(_new(client, kind="daily")) == [1] * 3 + [2] * 4 + [3] * 3


def test_daily_has_hard_questions_written_when_the_bank_has_none(
    client: TestClient, writer: CultureFake
) -> None:
    writer.responses = [batch("histoire", 1), batch("histoire", 2)]
    _new(client, kind="theme", theme="histoire", difficulty="facile")
    _new(client, kind="theme", theme="histoire", difficulty="moyen")
    writer.responses = [batch("sport", 3)]
    assert _levels(_new(client, kind="daily")) == [1] * 3 + [2] * 4 + [3] * 3
    assert "toutes de difficulté 3 (difficile)" in writer.prompts[-1]


def test_daily_is_played_when_the_ai_fails_but_the_bank_is_enough(
    client: TestClient, writer: CultureFake
) -> None:
    writer.responses = [batch("histoire", 1)]  # puis l'IA échoue
    _new(client, kind="theme", theme="histoire", difficulty="facile")
    assert _levels(_new(client, kind="daily")) == [1] * 10


def test_chosen_difficulty_is_kept_from_start_to_end(
    client: TestClient, writer: CultureFake
) -> None:
    # La banque a 12 questions, dont 4 difficiles : l'IA en écrit d'autres, toutes difficiles.
    writer.responses = [batch("histoire"), batch("histoire", 3)]
    _new(client, kind="daily")
    quiz = _new(client, kind="theme", theme="histoire", difficulty="difficile")
    assert _levels(quiz) == [3] * 10
    assert (quiz["difficulty"], quiz["level"]) == ("difficile", None)
    assert "toutes de difficulté 3 (difficile)" in writer.prompts[-1]


def test_mostly_wrong_difficulty_gets_one_correction() -> None:
    ai = CultureFake([batch("histoire"), batch("histoire", 3)])
    out = asyncio.run(generate.write_batch(ai, None, "histoire", "", [], difficulty=3))
    assert {q.difficulty for q in out} == {3}
    assert "doivent être de difficulté 3" in ai.prompts[1]


def test_theme_level_only_follows_games_at_my_level(
    client: TestClient, writer: CultureFake
) -> None:
    writer.responses = [batch("histoire"), batch("histoire")]
    rising = _new(client, kind="theme", theme="histoire", difficulty="croissante")
    assert _levels(rising) == [1] * 3 + [2] * 4 + [3] * 3
    result = _play(client, rising)["result"]
    assert result["level_before"] is None and result["level_after"] is None
    mine = _new(client, kind="theme", theme="histoire")
    assert (mine["difficulty"], mine["level"]) == ("niveau", 1)
    assert _play(client, mine)["result"]["level_after"] == 2


def test_without_ai_a_missing_difficulty_is_said(client: TestClient, writer: CultureFake) -> None:
    writer.responses = [batch("histoire"), batch("sport")]
    _new(client, kind="theme", theme="sport")
    _new(client, kind="theme", theme="histoire")
    app.dependency_overrides[culture_ai] = lambda: CultureAI(None, None)
    response = client.post("/api/culture/quizzes", json={"kind": "mix", "difficulty": "difficile"})
    assert response.status_code == 503
    assert "« Difficile »" in response.json()["detail"]
    assert "choisis une autre difficulté" in response.json()["detail"]


def test_level_is_only_for_themes(client: TestClient, writer: CultureFake) -> None:
    writer.responses = [batch("histoire")]
    assert _new(client, kind="mix", difficulty="niveau")["difficulty"] == "croissante"
    bad = client.post("/api/culture/quizzes", json={"kind": "mix", "difficulty": "impossible"})
    assert bad.status_code == 422


def test_question_of_a_narrower_subject_shows_its_level_in_this_game(
    session_factory: Any, client: TestClient
) -> None:
    """Facile sur un film, moyenne dans le thème : montrée « Moyen », sinon l'ordre paraît faux."""
    with session_factory() as session:
        user = session.scalars(select(User)).one()
        questions = [
            TriviaQuestion(
                theme="ecrans",
                difficulty=1,
                kind="qcm",
                question=f"Question {n} ?",
                choices=["A", "B", "C", "D"],
                correct_index=2,
                explanation="C.",
                fingerprint=f"niveau-{n}",
                checked=True,
            )
            for n in range(2)
        ]
        session.add_all(questions)
        session.flush()
        ids = [q.id for q in questions]
        quiz = TriviaQuiz(user_id=user.id, kind="mix", day="2026-12-30", question_ids=ids)
        quiz.levels = [1, 2]
        old = TriviaQuiz(user_id=user.id, kind="mix", day="2026-12-30", question_ids=ids)
        session.add_all([quiz, old])
        session.commit()
        new_id, old_id = quiz.id, old.id
    assert _levels(client.get(f"/api/culture/quizzes/{new_id}").json()) == [1, 2]
    assert _levels(client.get(f"/api/culture/quizzes/{old_id}").json()) == [1, 1]
