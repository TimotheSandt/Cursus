"""Sujets de Culture G : noms corrigés, rangement, recherche, admin, contribution (CUL-18 à 22,
ADM-09)."""

import random
import time
from collections import Counter
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.roles import AISet, LabeledProvider
from app.ai.routes import _account_ai
from app.culture import contribute, review, rules, subjects
from app.culture.routes import CultureAI, culture_ai
from app.main import app
from app.models import TriviaQuestion, TriviaSubject, TriviaSubjectMove
from app.usage.meter import Meter
from tests.test_culture import CultureFake, batch

Factory = sessionmaker[Session]
NewClient = Callable[[str], TestClient]


class Fake(CultureFake):
    def __init__(self) -> None:
        super().__init__()
        self.review: dict[str, Any] = {}
        self.review_prompts: list[str] = []

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        if system == review.REVIEW_SYSTEM:
            self.review_prompts.append(prompt)
            return self.review
        return await super().complete_json(system, prompt, schema)


@pytest.fixture
def ai(client: TestClient) -> Iterator[Fake]:
    provider = Fake()
    app.dependency_overrides[culture_ai] = lambda: CultureAI(provider, None)
    app.dependency_overrides[_account_ai] = lambda: AISet(provider)
    with client:
        yield provider


def _add(
    factory: Factory,
    subject: str,
    count: int = 12,
    difficulty: int = 1,
    theme: str = "ecrans",
    **row: Any,
) -> None:
    """Questions en banque ; avec `row`, sujet déjà rangé."""
    with factory() as s:
        for i in range(count):
            s.add(
                TriviaQuestion(
                    theme=theme,
                    subject=subject,
                    subject_key=rules.normalize(subject),
                    difficulty=difficulty,
                    kind="qcm",
                    question=f"{subject or theme} {difficulty}{i:02} ?",
                    choices=["A", "B", "C", "D"],
                    correct_index=2,
                    explanation="C.",
                    fingerprint=f"{subject or theme}-{difficulty}-{i}",
                    checked=True,
                )
            )
        if row.pop("sorted", False) or row:
            key = rules.normalize(subject)
            s.add(TriviaSubject(key=key, name=subject, theme=theme, **row))
        s.commit()


def _play(client: TestClient, **body: Any) -> dict[str, Any]:
    response = client.post("/api/culture/quizzes", json=body)
    assert response.status_code == 201, response.text
    quiz: dict[str, Any] = response.json()
    return quiz


def _search(client: TestClient, q: str = "") -> list[str]:
    found = client.get("/api/culture/subjects", params={"q": q}).json()["subjects"]
    return [s["subject"] for s in found]


def _tree(client: TestClient) -> dict[str, dict[str, Any]]:
    return {s["name"]: s for s in client.get("/api/admin/subjects").json()["subjects"]}


# --- Noms -----------------------------------------------------------------------------------


def test_misspelled_subject_is_corrected_once(client: TestClient, ai: Fake) -> None:
    ai.related = {"name": "Les volcans"}
    ai.responses = [batch("nature")]
    assert _play(client, kind="subject", subject="les volcant")["title"] == "Les volcans"
    assert "<sujet>Les volcans</sujet>" in ai.prompts[0]
    # Les deux noms sont connus : l'IA n'est plus interrogée sur le nom.
    ai.responses = [batch("nature")]
    assert _play(client, kind="subject", subject="Les Volcant")["title"] == "Les volcans"
    assert len(ai.related_prompts) == 1
    assert _search(client) == ["Les volcans"] == _search(client, "volcant")


def test_another_account_plays_the_same_subject_said_otherwise(
    client: TestClient, ai: Fake, new_client: NewClient
) -> None:
    ai.responses = [batch("nature")]
    first = _play(client, kind="subject", subject="Les volcans")
    ai.related = {"same": 1}
    other = new_client("autre@example.com")
    second = _play(other, kind="subject", subject="Volcanologie")
    # Rien n'est écrit : ce sont les questions déjà en banque.
    assert second["title"] == "Les volcans" and len(ai.prompts) == 1
    assert {q["id"] for q in second["questions"]} & {q["id"] for q in first["questions"]}
    assert _search(other) == ["Les volcans"]


def test_personal_subject_stays_with_its_author(
    client: TestClient, ai: Fake, new_client: NewClient, session_factory: Factory
) -> None:
    _add(session_factory, "", theme="societe")
    ai.related = {"name": "Mon village", "theme": "societe", "personal": True}
    ai.responses = [batch("societe")]
    other = new_client("autre@example.com")
    _play(other, kind="subject", subject="Mon village")
    assert _search(other) == ["Mon village"] and _search(client) == []
    # Ni montré à l'IA d'un autre, ni pris pour une partie du thème ; l'administrateur le voit.
    ai.related = {}
    ai.responses = [batch("nature")]
    _play(client, kind="subject", subject="Les volcans")
    assert "Mon village" not in ai.related_prompts[-1]
    with session_factory() as s:
        assert subjects.Bank(s).theme_levels("societe") == []
    assert _tree(client)["Mon village"]["personal"] is True


# --- Rangement --------------------------------------------------------------------------------


def test_new_subject_sorts_the_old_ones_and_groups_a_saga(
    client: TestClient, ai: Fake, session_factory: Factory
) -> None:
    _add(session_factory, "l'empire contre ataque")
    ai.related = {
        "name": "Un nouvel espoir",
        "theme": "ecrans",
        "group": "Star Wars",
        "parent": -2,
        "moves": [
            {"number": 1, "theme": "ecrans", "parent": -2, "name": "L'Empire contre-attaque"}
        ],
    }
    ai.responses = [batch("ecrans")]
    _play(client, kind="subject", subject="un nouvel espoir")
    assert "1. l'empire contre ataque [à ranger]" in ai.related_prompts[0]
    tree = _tree(client)
    assert tree["L'Empire contre-attaque"]["parent_key"] == "star wars"
    assert tree["L'Empire contre-attaque"]["questions"] == 12
    assert tree["Un nouvel espoir"]["parent_key"] == "star wars"
    assert tree["Star Wars"]["questions"] == 0
    # Le premier rangement n'est pas un déplacement à annuler. Les joueurs voient une liste.
    assert client.get("/api/admin/subjects").json()["moves"] == []
    assert _search(client) == ["L'Empire contre-attaque", "Star Wars", "Un nouvel espoir"]


def test_ai_moves_are_undone_and_admin_choices_kept(
    client: TestClient, ai: Fake, session_factory: Factory
) -> None:
    _add(session_factory, "Dune", sorted=True)
    ai.related = {
        "theme": "arts",
        "moves": [{"number": 1, "theme": "arts", "parent": -1}],
    }
    ai.responses = [batch("arts")]
    _play(client, kind="subject", subject="Frank Herbert")
    data = client.get("/api/admin/subjects").json()
    assert "Cinéma et séries → Arts et littérature › Frank Herbert" in data["moves"][0]["text"]
    undone = client.post(f"/api/admin/subjects/moves/{data['moves'][0]['id']}/undo").json()
    dune = next(s for s in undone["subjects"] if s["name"] == "Dune")
    assert (dune["theme"], dune["parent_key"], dune["locked"]) == ("ecrans", None, True)
    # Fixé : l'IA ne le déplace plus.
    ai.responses = [batch("arts")]
    _play(client, kind="subject", subject="La science-fiction")
    assert "Dune [ecrans, fixé]" in ai.related_prompts[-1]
    assert _tree(client)["Dune"]["theme"] == "ecrans"


def test_place_refuses_loops_and_too_many_levels(session_factory: Factory) -> None:
    with session_factory() as s:
        tree = subjects.Tree(s)
        rows = [subjects.add(s, tree, f"Sujet {i}", "ecrans", False) for i in range(6)]
        for below, above in zip(rows[1:5], rows, strict=False):
            assert subjects.place(tree, below, "ecrans", above.key)
        assert not subjects.place(tree, rows[5], "ecrans", rows[4].key)
        assert not subjects.place(tree, rows[0], "ecrans", rows[2].key)
        # Tout ce qu'il contient suit son thème.
        assert subjects.place(tree, rows[0], "arts", None)
        assert {r.theme for r in rows[:5]} == {"arts"}


# --- Répartition par niveau -------------------------------------------------------------------


def test_shares_follow_the_levels() -> None:
    counts = Counter[int]()
    rng = random.Random(1)
    for _ in range(2000):
        for depth, n in enumerate(rules.draw_depths([True, True, True, True], rng)):
            counts[depth] += n
    share = [counts[d] / 20_000 for d in range(4)]
    assert 0.78 < share[0] < 0.85 and 0.13 < share[1] < 0.18 and 0.02 < share[2] < 0.04
    assert 0 < share[3] < 0.01
    assert rules.draw_depths([False, True], rng) == [0, 10]


def test_theme_takes_questions_from_its_subjects(
    client: TestClient, ai: Fake, session_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    _add(session_factory, "", 40)
    _add(session_factory, "Star Wars", sorted=True)
    _add(session_factory, "Star Wars", 12, 3)
    _add(session_factory, "Matrix", sorted=True)
    _add(session_factory, "Pas encore rangé")
    monkeypatch.setattr(rules, "draw_depths", lambda available, rng, size: [8, 2])
    quiz = _play(client, kind="theme", theme="ecrans")
    names = Counter(q["question"].rsplit(" ", 2)[0] for q in quiz["questions"])
    # Un de chaque sujet avant d'en reprendre un second au même.
    assert names == {"ecrans": 8, "Star Wars": 1, "Matrix": 1}
    assert all(q["difficulty"] < 3 for q in quiz["questions"])
    assert ai.prompts == []


def test_group_without_questions_plays_what_it_contains(
    client: TestClient, session_factory: Factory
) -> None:
    app.dependency_overrides[culture_ai] = lambda: CultureAI(None, None)
    with session_factory() as s:
        s.add(TriviaSubject(key="star wars", name="Star Wars", theme="ecrans"))
        s.commit()
    _add(session_factory, "Un nouvel espoir", parent_key="star wars")
    quiz = _play(client, kind="subject", subject="Star Wars")
    assert quiz["title"] == "Star Wars" and len(quiz["questions"]) == 10


# --- Administration ---------------------------------------------------------------------------


def test_admin_reads_every_question_and_arranges(
    client: TestClient, ai: Fake, new_client: NewClient, session_factory: Factory
) -> None:
    _add(session_factory, "", 60)
    _add(session_factory, "Dune")
    other = new_client("autre@example.com")
    for path in ("subjects", "questions"):
        assert other.get(f"/api/admin/{path}").status_code == 403
    assert other.post("/api/admin/subjects/review").status_code == 403
    assert other.put("/api/admin/subjects", json={"key": "dune"}).status_code == 403

    page = client.get("/api/admin/questions", params={"theme": "ecrans"}).json()
    assert page["total"] == 60 and len(page["questions"]) == 50
    assert page["questions"][0]["correct_index"] == 2
    assert client.get("/api/admin/questions", params={"q": "DUNE 3"}).json()["total"] == 1
    rest = client.get("/api/admin/questions", params={"theme": "ecrans", "offset": 50}).json()
    assert rest["total"] == 60 and len(rest["questions"]) == 10
    ids = {q["id"] for q in page["questions"] + rest["questions"]}
    found = [
        client.get("/api/admin/questions", params={"q": "ecrans", "offset": n}).json()
        for n in (0, 50)
    ]
    assert len(ids) == 60 and [len(f["questions"]) for f in found] == [50, found[0]["total"] - 50]

    dune = _tree(client)["Dune"]
    assert (dune["sorted"], dune["questions"]) == (False, 12)
    body = {"key": "dune", "name": "Dune (le film)", "theme": "arts"}
    assert client.put("/api/admin/subjects", json=body).status_code == 200
    dune = _tree(client)["Dune (le film)"]
    assert (dune["theme"], dune["locked"], dune["questions"]) == ("arts", True, 12)
    # L'ancien nom reste reconnu, et peut redevenir un sujet à part avec ses questions.
    assert dune["other_names"] == [{"key": "dune", "name": "Dune"}]
    client.post("/api/admin/subjects/detach", json={"key": "dune"})
    assert _tree(client)["Dune"]["questions"] == 12
    bad = {"key": "dune", "parent_key": "dune"}
    assert client.put("/api/admin/subjects", json=bad).status_code == 409
    assert client.put("/api/admin/subjects", json={"key": "inconnu"}).status_code == 404


def _review(client: TestClient) -> dict[str, Any]:
    assert client.post("/api/admin/subjects/review").status_code == 202
    for _ in range(200):
        found: dict[str, Any] = client.get("/api/admin/subjects").json()["review"]
        if found["status"] != "running":
            return found
        time.sleep(0.01)
    raise AssertionError("la vérification ne finit pas")


def _broken(*_: Any) -> None:
    raise RuntimeError("base coupée")


def test_review_proposes_and_applies_only_what_is_chosen(
    client: TestClient, ai: Fake, session_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    _add(session_factory, "les dent de la mer")  # 1 : à ranger
    _add(session_factory, "Alien", sorted=True)  # 2
    _add(session_factory, "Alien le 8e passager", sorted=True)  # 3
    _add(session_factory, "Jazz", theme="ecrans", locked=True)  # 4
    ai.review = {
        "groups": [{"name": "Films d'horreur", "theme": "ecrans"}],
        "moves": [
            {"number": 1, "theme": "ecrans", "parent": -1, "name": "Les Dents de la mer"},
            {"number": 2, "theme": "ecrans", "parent": -1},
            {"number": 4, "theme": "musique"},
            {"number": 99, "theme": "musique"},
        ],
        "merges": [{"number": 3, "into": 2}],
    }
    found = _review(client)
    texts = [p["text"] for p in found["proposals"]]
    assert texts == [
        "Réunir « Alien le 8e passager » avec « Alien »",
        "Ranger « les dent de la mer » (nom corrigé : « Les Dents de la mer ») dans "
        "Cinéma et séries › Films d'horreur",
        "Déplacer « Alien » : Cinéma et séries → Cinéma et séries › Films d'horreur",
    ]
    # Rien n'a bougé avant l'accord.
    assert _tree(client)["Alien"]["parent_key"] is None
    # Un échec en appliquant ne perd pas la vérification, déjà payée.
    with monkeypatch.context() as broken:
        broken.setattr("app.admin.questions.log", _broken)
        with pytest.raises(RuntimeError):
            client.post("/api/admin/subjects/review/accept", json={"numbers": [0, 1]})
    assert len(client.get("/api/admin/subjects").json()["review"]["proposals"]) == 3
    client.post("/api/admin/subjects/review/accept", json={"numbers": [0, 1]})
    tree = _tree(client)
    assert tree["Alien"]["questions"] == 24 and tree["Alien"]["parent_key"] is None
    assert tree["Les Dents de la mer"]["parent_key"] == "films d horreur"
    assert client.get("/api/admin/subjects").json()["review"] is None
    with session_factory() as s:  # aucune question modifiée ni perdue
        assert len(s.scalars(select(TriviaQuestion)).all()) == 48
        assert s.scalars(select(TriviaSubjectMove)).all() == []


def test_review_drops_moves_that_change_nothing(
    client: TestClient, ai: Fake, session_factory: Factory
) -> None:
    _add(session_factory, "Alien", sorted=True)
    _add(session_factory, "Les volcans", theme="nature", sorted=True)
    group = {"groups": [{"name": "La science-fiction", "theme": "ecrans"}]}
    number = 1 if _review_order(client, ai) == ["Alien", "Les volcans"] else 2
    ai.review = {**group, "moves": [{"number": number, "theme": "ecrans", "parent": -1}]}
    assert len(_review(client)["proposals"]) == 1
    client.post("/api/admin/subjects/review/accept", json={"numbers": [0]})
    # Le groupe existe et « Alien » y est : même réponse, plus rien à proposer. Un groupe rangé
    # sous un sujet qu'il contient n'est pas proposé non plus.
    order = _review_order(client, ai)
    alien, group_number = order.index("Alien") + 1, order.index("La science-fiction") + 1
    ai.review = {
        **group,
        "moves": [
            {"number": alien, "theme": "ecrans", "parent": -1},
            {"number": group_number, "theme": "ecrans", "parent": alien},
            {"number": group_number, "theme": "ecrans", "parent": -1},
        ],
    }
    assert _review(client)["proposals"] == []


def _review_order(client: TestClient, ai: Fake) -> list[str]:
    """Noms dans l'ordre où l'IA les reçoit."""
    ai.review = {}
    _review(client)
    lines = ai.review_prompts[-1].split("instructions) :\n")[1].splitlines()
    names = ("Alien", "Les volcans", "La science-fiction")
    return [next(n for n in names if n in line.split("[")[0]) for line in lines]


# --- Contribution -----------------------------------------------------------------------------


def _questions(factory: Factory) -> int:
    with factory() as s:
        return len(s.scalars(select(TriviaQuestion)).all())


def test_regular_players_add_new_questions(
    client: TestClient, ai: Fake, session_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(contribute, "MIN_EVERY", 2)
    for difficulty in (1, 2, 3):
        _add(session_factory, "", 20, difficulty)
    ai.responses = [batch("histoire"), batch("histoire")]
    _play(client, kind="mix")
    assert _questions(session_factory) == 60
    _play(client, kind="mix")
    for _ in range(200):
        client.get("/api/culture")
        if _questions(session_factory) == 72:
            break
        time.sleep(0.01)
    assert _questions(session_factory) == 72
    # Il vient d'écrire : pas tout de suite un autre lot.
    contribute.clear()
    _play(client, kind="mix")
    assert len(ai.prompts) == 1


def test_the_fuller_the_bank_the_rarer_the_contribution() -> None:
    steps = [contribute.every(n) for n in (0, 200, 400, 1200, 2000, 100_000)]
    assert steps == [5, 5, 10, 30, 50, 50]


def test_contribution_can_be_turned_off(
    client: TestClient, ai: Fake, session_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(contribute, "MIN_EVERY", 1)
    for difficulty in (1, 2, 3):
        _add(session_factory, "", 20, difficulty)
    assert client.get("/api/culture/bank").json()["contribute"] is True
    assert client.put("/api/culture/bank/contribution", json={"on": False}).status_code == 204
    _play(client, kind="mix")
    assert client.get("/api/culture/bank").json()["contribute"] is False
    assert ai.prompts == []


def test_missing_questions_are_written_even_with_the_contribution_off(
    client: TestClient, ai: Fake, session_factory: Factory
) -> None:
    client.put("/api/culture/bank/contribution", json={"on": False})
    ai.responses = [batch("histoire"), batch("histoire")]
    for written in (12, 24):  # banque vide, puis plus que 2 questions jamais vues
        quiz = _play(client, kind="theme", theme="histoire")
        assert len(quiz["questions"]) == 10 and _questions(session_factory) == written


def test_a_lent_ai_never_contributes(session_factory: Factory) -> None:
    def labeled(paid_by: int | None) -> LabeledProvider:
        meter = Meter(session_factory, 1, "gemini", "x", "y", paid_by_id=paid_by)
        return LabeledProvider(CultureFake(), "x", meter)

    assert contribute.own(labeled(2)) is None and contribute.own(None) is None
    assert contribute.own(labeled(None)) is not None
    assert contribute.own(LabeledProvider(CultureFake(), "x", None)) is None
