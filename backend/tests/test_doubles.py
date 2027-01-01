"""« Chercher les doubles » entre questions déjà en banque (CUL-31)."""

import time
from collections.abc import Callable, Iterator
from itertools import pairwise
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.base import AIError
from app.ai.roles import AISet
from app.ai.routes import _account_ai
from app.culture import doubles, pairs, tagging, twins
from app.main import app
from app.models import TriviaDaily, TriviaQuestion, TriviaRating, TriviaTwin, User
from tests.test_culture import CultureFake
from tests.test_tagging import _add, _list, _state

Factory = sessionmaker[Session]
NewClient = Callable[[str], TestClient]
Answer = Callable[[list[str]], dict[str, Any]]

SLOW = "Quelle planète tourne sur elle-même le plus lentement ?"
ROTATION = "Quelle planète du système solaire a la rotation la moins rapide ?"
LONG = "Un jour de Vénus dure plus longtemps que son année."


class Fake(CultureFake):
    """Donne le tag « vénus » à tout, et compare selon `judge` (lignes numérotées)."""

    def __init__(self) -> None:
        super().__init__()
        self.judge: Answer = lambda lines: {}
        self.prompts: list[str] = []
        self.tagged = 0
        self.fail_at: int | None = None

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        lines = [line for line in prompt.split("À comparer")[0].splitlines() if line[:1].isdigit()]
        if system == tagging.TAGS_SYSTEM:
            self.tagged += len(lines)
            return {"tagged": [{"number": n + 1, "tags": ["vénus"]} for n in range(len(lines))]}
        assert system == twins.TWINS_SYSTEM
        self.prompts.append(prompt)
        if self.fail_at and len(self.prompts) >= self.fail_at:
            raise AIError("Plus de crédit.")
        return self.judge(lines)


@pytest.fixture
def ai(client: TestClient) -> Iterator[Fake]:
    provider = Fake()
    app.dependency_overrides[_account_ai] = lambda: AISet(provider)
    with client:
        yield provider


def _pair(one: str, two: str, identical: bool, confidence: int = 95) -> Answer:
    """L'IA relie deux textes, quand elle les voit tous les deux."""

    def judge(lines: list[str]) -> dict[str, Any]:
        n = [next((i for i, x in enumerate(lines, 1) if t in x), 0) for t in (one, two)]
        pair = {"number": n[0], "same_as": n[1], "identical": identical}
        return {"pairs": [pair | {"confidence": confidence}]}

    return judge


def _run(client: TestClient) -> dict[str, Any]:
    response = client.post("/api/admin/question-doubles")
    assert response.status_code == 202, response.text
    for _ in range(300):
        state = _state(client)
        if state["doubles"]["status"] != "running":
            return state
        time.sleep(0.02)
    raise AssertionError("Travail jamais fini")


def _rows(factory: Factory) -> dict[str, TriviaQuestion]:
    with factory() as s:
        return {q.question: q for q in s.scalars(select(TriviaQuestion))}


def test_identical_old_questions_keep_the_most_played(
    client: TestClient, ai: Fake, session_factory: Factory
) -> None:
    _add(session_factory, SLOW, served=1)
    _add(session_factory, ROTATION, served=5)
    ai.judge = _pair(SLOW, ROTATION, identical=True)
    assert _state(client)["uncompared"] == 2
    state = _run(client)
    assert (state["doubles"]["retired"], state["doubles"]["linked"]) == (1, 0)
    assert (state["uncompared"], state["untagged"], ai.tagged) == (0, 0, 2)
    rows = _rows(session_factory)
    assert (rows[SLOW].status, rows[ROTATION].status) == ("double", "active")
    [retired] = _list(client, hidden=True)["questions"]
    assert (retired["question"], retired["twin"]) == (SLOW, ROTATION)
    assert retired["confidence"] == 95

    # Déjà comparées : relancer ne coûte rien, et une question remise le reste.
    client.post(f"/api/admin/questions/{retired['id']}", json={"keep": True})
    assert _run(client)["doubles"]["retired"] == 0 and len(ai.prompts) == 1
    assert _rows(session_factory)[SLOW].status == "active"


def test_same_fact_in_another_form_is_kept_but_linked(
    client: TestClient, ai: Fake, session_factory: Factory
) -> None:
    _add(session_factory, SLOW)
    _add(session_factory, LONG, kind="vrai_faux", choices=["Vrai", "Faux"])
    # Dit « identiques » à tort : la forme change, les deux restent.
    ai.judge = _pair(SLOW, LONG, identical=True)
    state = _run(client)
    assert (state["doubles"]["retired"], state["doubles"]["linked"]) == (0, 1)
    rows = _rows(session_factory)
    assert rows[SLOW].fact and rows[SLOW].fact == rows[LONG].fact
    assert {r.status for r in rows.values()} == {"active"}
    assert twins.apart(rows.values()) == [next(iter(rows.values()))]


def test_restored_double_is_not_retired_again(
    client: TestClient, ai: Fake, session_factory: Factory
) -> None:
    # Mise de côté au démarrage, puis remise par l'administrateur.
    _add(session_factory, SLOW, fact="f")
    double = _add(session_factory, ROTATION, fact="f", status="double")
    client.post(f"/api/admin/questions/{double}", json={"keep": True})
    ai.judge = _pair(SLOW, ROTATION, identical=True)
    assert _run(client)["doubles"]["retired"] == 0
    assert not ai.prompts and _rows(session_factory)[ROTATION].status == "active"


def test_only_asked_pairs_count(client: TestClient, ai: Fake, session_factory: Factory) -> None:
    _add(session_factory, SLOW, tags=["vénus"])
    _add(session_factory, ROTATION, tags=["vénus", "tennis"])
    _add(session_factory, "Quel sport se joue à Wimbledon ?", tags=["tennis"])
    ai.judge = lambda lines: {
        "pairs": [
            {"number": 1, "same_as": 3, "identical": True, "confidence": 99},
            {"number": 1, "same_as": 99, "identical": True, "confidence": 99},
        ]
    }
    assert _run(client)["doubles"]["retired"] == 0
    assert {r.status for r in _rows(session_factory).values()} == {"active"}


def test_failure_keeps_what_was_done_and_resumes(
    client: TestClient, ai: Fake, session_factory: Factory
) -> None:
    for i in range(doubles.BATCH + 5):
        _add(session_factory, f"Question {i:02} ?")
    ai.fail_at = 2
    state = _run(client)
    assert state["doubles"]["status"] == "failed" and "crédit" in state["doubles"]["error"]
    # L'avancement se lit sur toute la banque, pas sur le reste à faire.
    assert (state["in_service"], state["uncompared"]) == (doubles.BATCH + 5, 5)
    ai.fail_at = None
    state = _run(client)
    assert (state["doubles"]["status"], state["doubles"]["total"]) == ("done", 5)
    assert state["uncompared"] == 0 and ai.tagged == doubles.BATCH + 5


def test_questions_without_neighbours_cost_nothing(
    client: TestClient, ai: Fake, session_factory: Factory
) -> None:
    _add(session_factory, SLOW, tags=["vénus"])
    _add(session_factory, "Quel sport se joue à Wimbledon ?", tags=["tennis"], choices=["Tennis"])
    state = _run(client)
    assert state["uncompared"] == 0 and not ai.prompts


def test_only_an_admin_with_an_ai_compares(client: TestClient, new_client: NewClient) -> None:
    other = new_client("autre@example.com")
    assert other.post("/api/admin/question-doubles").status_code == 403
    app.dependency_overrides[_account_ai] = lambda: None
    assert client.post("/api/admin/question-doubles").status_code == 503
    app.dependency_overrides[_account_ai] = lambda: AISet(Fake())
    tagging.current.job = tagging.TaggingJob(total=1)
    assert client.post("/api/admin/question-doubles").status_code == 409
    tagging.current.job = None
    doubles.current.job = doubles.DoublesJob(total=1)
    assert client.post("/api/admin/question-tags").status_code == 409


# --- Confiance, liste à décider, suppression ------------------------------------------------


def _pairs(client: TestClient) -> list[dict[str, Any]]:
    page = client.get("/api/admin/question-pairs").json()
    assert page["total"] == len(page["groups"]) == _state(client)["pairs_waiting"]
    text = {q["id"]: q["question"] for g in page["groups"] for q in g["questions"]}
    return [
        p | {"double": text[p["double_id"]], "kept": text[p["kept_id"]]}
        for g in page["groups"]
        for p in g["pairs"]
    ]


def _decide(
    client: TestClient, decision: str, ids: list[int] | None = None, question: int | None = None
) -> None:
    body = {"ids": ids, "decision": decision, "question_id": question}
    assert client.post("/api/admin/question-pairs", json=body).status_code == 204


def _unsure(client: TestClient, ai: Fake, factory: Factory, identical: bool = True) -> int:
    """Une paire dont l'IA n'est sûre qu'à 60 % ; renvoie son numéro."""
    _add(factory, SLOW, served=1)
    _add(factory, ROTATION, served=5)
    ai.judge = _pair(SLOW, ROTATION, identical, confidence=60)
    done = _run(client)["doubles"]
    assert (done["retired"], done["linked"], done["waiting"]) == (0, 0, 1)
    [pair] = _pairs(client)
    assert (pair["confidence"], pair["identical"]) == (60, identical)
    assert (pair["double"], pair["kept"]) == (SLOW, ROTATION)
    # Rien n'a bougé avant la décision.
    rows = _rows(factory)
    assert {(r.status, r.fact) for r in rows.values()} == {("active", "")}
    found: int = pair["id"]
    return found


@pytest.mark.parametrize(
    ("decision", "slow", "rotation", "linked"),
    [
        ("accept", "double", "active", True),
        ("retire double_id", "double", "active", True),
        ("retire kept_id", "active", "double", True),
        ("link", "active", "active", True),
        ("apart", "active", "active", False),
    ],
)
def test_unsure_pair_waits_for_the_admin(
    client: TestClient,
    ai: Fake,
    session_factory: Factory,
    decision: str,
    slow: str,
    rotation: str,
    linked: bool,
) -> None:
    pair = _unsure(client, ai, session_factory)
    name, _, side = decision.partition(" ")
    _decide(client, name, [pair], _pairs(client)[0][side] if side else None)
    rows = _rows(session_factory)
    assert (rows[SLOW].status, rows[ROTATION].status) == (slow, rotation)
    assert bool(rows[SLOW].fact and rows[SLOW].fact == rows[ROTATION].fact) == linked
    assert _pairs(client) == []
    hidden = _list(client, hidden=True)["questions"]
    if hidden:
        assert hidden[0]["twin"] in (SLOW, ROTATION) and hidden[0]["confidence"] == 60


def _several(factory: Factory, *found: tuple[int, int, int]) -> list[int]:
    """Quatre questions, et des paires (place, place, confiance) à décider."""
    ids = [_add(factory, f"Question {name} ?") for name in "ABCD"]
    with factory() as s:
        for one, two, sure in found:
            pair = TriviaTwin(question_id=ids[one], kept_id=ids[two], confidence=sure)
            pair.identical, pair.status = True, "waiting"
            s.add(pair)
        s.commit()
    return ids


def _left(client: TestClient) -> list[set[str]]:
    return [{p["double"][9], p["kept"][9]} for p in _pairs(client)]


def test_three_questions_are_decided_together(client: TestClient, session_factory: Factory) -> None:
    a, _, c, _ = _several(session_factory, (0, 1, 70), (2, 1, 60), (0, 2, 50))
    [group] = client.get("/api/admin/question-pairs").json()["groups"]
    assert (len(group["questions"]), len(group["pairs"])) == (3, 3)
    ids = [p["id"] for p in group["pairs"]]
    # A retirée : A-B et A-C n'ont plus lieu d'être, B-C reste.
    _decide(client, "retire", ids, a)
    assert _left(client) == [{"B", "C"}]
    # A remise : sa paire avec C redevient utile.
    client.post(f"/api/admin/questions/{a}", json={"keep": True})
    assert _left(client) == [{"B", "C"}, {"A", "C"}]
    _decide(client, "apart", ids, c)
    assert _left(client) == []


def test_pair_never_judged_is_shown_when_its_link_goes(
    client: TestClient, session_factory: Factory
) -> None:
    # L'IA a relié A à B et A à C, sans parler de B et C.
    a, b, c, _ = _several(session_factory, (0, 1, 70), (0, 2, 60))
    _decide(client, "retire", None, a)
    [pair] = _pairs(client)
    assert ({pair["double_id"], pair["kept_id"]}, pair["confidence"]) == ({b, c}, 60)


def test_pairs_judged_in_one_batch_are_not_doubled(
    client: TestClient, ai: Fake, session_factory: Factory
) -> None:
    # A est retirée d'office ; B-C est jugée dans la même réponse, après elle.
    for name, served in (("A", 0), ("B", 2), ("C", 1)):
        _add(session_factory, f"Question {name} ?", served=served)

    def judge(lines: list[str]) -> dict[str, Any]:
        n = {x[x.index(" ?") - 1]: i for i, x in enumerate(lines, 1)}
        found = [("A", "C", 60, True), ("A", "B", 91, True), ("B", "C", 95, False)]
        return {
            "pairs": [
                {"number": n[a], "same_as": n[b], "confidence": sure, "identical": same}
                for a, b, sure, same in found
            ]
        }

    ai.judge = judge
    done = _run(client)["doubles"]
    assert (done["status"], done["retired"], done["linked"]) == ("done", 1, 1)
    assert _pairs(client) == []


def test_accepting_everything_leaves_one_of_each_group(
    client: TestClient, session_factory: Factory
) -> None:
    _several(session_factory, (0, 1, 70), (0, 2, 60))
    _decide(client, "accept")
    rows = _rows(session_factory)
    assert sorted(r.status for r in rows.values()) == ["active", "active", "double", "double"]
    assert _pairs(client) == []


def test_a_group_stays_readable(session_factory: Factory) -> None:
    ids = [_add(session_factory, f"Question {n} ?") for n in range(9)]
    with session_factory() as s:
        for one, two in pairwise(ids):
            pair = TriviaTwin(question_id=one, kept_id=two, confidence=60)
            pair.identical, pair.status = True, "waiting"
            s.add(pair)
        s.commit()
        found = pairs.groups(s)
    assert max(len(g.questions) for g in found) == pairs.MAX_GROUP
    assert sum(len(g.pairs) for g in found) == 8


# Paires données par une vraie IA à 60 % (Timothe, 2026-12-31) : même domaine, rien d'autre.
UNRELATED = [
    (
        ("À quel architecte doit-on la conception de la Sagrada Família ?", "Antoni Gaudí"),
        ("Quel architecte a conçu la pyramide de verre du Louvre ?", "Ieoh Ming Pei"),
    ),
    (
        ("Quel compositeur a écrit « La Flûte enchantée » ?", "Wolfgang Amadeus Mozart"),
        ("Quel compositeur a écrit « Les Quatre Saisons » ?", "Vivaldi"),
    ),
    (
        ("Au volley-ball en salle, combien de joueurs par équipe sur le terrain ?", "6"),
        ("Sous quel nom le volley-ball a-t-il été présenté en 1895 ?", "Mintonette"),
    ),
]


@pytest.mark.parametrize(("one", "two"), UNRELATED)
def test_same_domain_is_not_a_pair(
    client: TestClient,
    ai: Fake,
    session_factory: Factory,
    one: tuple[str, str],
    two: tuple[str, str],
) -> None:
    ids = [
        _add(session_factory, text, tags=["domaine"], choices=[right, "Autre"])
        for text, right in (one, two)
    ]
    ai.judge = _pair(one[0], two[0], identical=False, confidence=60)
    assert _run(client)["doubles"]["waiting"] == 0 and len(ai.prompts) == 1
    assert _pairs(client) == []
    # Déjà en attente avec l'ancienne règle : écartée au démarrage, sans IA.
    with session_factory() as s:
        pair = TriviaTwin(question_id=ids[0], kept_id=ids[1], confidence=60)
        pair.identical, pair.status = False, "waiting"
        s.add(pair)
        s.commit()
        assert (pairs.drop_unlikely(s), pairs.drop_unlikely(s)) == (1, 0)
    assert len(ai.prompts) == 1


def test_different_answers_can_be_the_same_fact(session_factory: Factory) -> None:
    _add(session_factory, SLOW)
    _add(session_factory, LONG, kind="vrai_faux", choices=["Vrai", "Faux"])
    # Posée à l'envers : la réponse de l'une est dans l'énoncé de l'autre.
    _add(session_factory, "Où est la Sagrada Família de Gaudí ?", choices=["Barcelone"])
    _add(session_factory, "Quel architecte a marqué Barcelone ?", choices=["Antoni Gaudí"])
    rows = _rows(session_factory)
    slow, long, where, who = rows.values()
    assert twins.likely(slow, long, 55) and twins.likely(where, who, 55)
    assert not twins.likely(slow, who, 79) and twins.likely(slow, who, twins.UNLIKELY)


def test_accepting_everything_only_links_other_forms(
    client: TestClient, ai: Fake, session_factory: Factory
) -> None:
    _unsure(client, ai, session_factory, identical=False)
    _decide(client, "accept")
    rows = _rows(session_factory)
    assert {r.status for r in rows.values()} == {"active"} and rows[SLOW].fact


@pytest.mark.parametrize(("level", "confidence", "auto"), [(0, 1, True), (None, 100, False)])
def test_always_and_never(
    client: TestClient,
    ai: Fake,
    session_factory: Factory,
    level: int | None,
    confidence: int,
    auto: bool,
) -> None:
    assert _state(client)["doubles_auto"] == 90
    saved = client.put("/api/admin/question-pairs/auto", json={"confidence": level})
    assert saved.status_code == 200 and saved.json()["doubles_auto"] == level
    _add(session_factory, SLOW)
    _add(session_factory, ROTATION)
    ai.judge = _pair(SLOW, ROTATION, identical=True, confidence=confidence)
    done = _run(client)["doubles"]
    assert (done["retired"], done["waiting"]) == ((1, 0) if auto else (0, 1))


def test_never_also_holds_at_startup(client: TestClient, session_factory: Factory) -> None:
    client.put("/api/admin/question-pairs/auto", json={"confidence": None})
    _add(session_factory, "Quelle planète a le jour le plus long ?")
    _add(session_factory, "Quelle planète a donc le jour le plus long ?")
    with session_factory() as s:
        assert twins.set_aside(s) == 0
    client.put("/api/admin/question-pairs/auto", json={"confidence": 90})
    with session_factory() as s:
        assert twins.set_aside(s) == 1


def test_pair_is_not_asked_again(client: TestClient, ai: Fake, session_factory: Factory) -> None:
    _decide(client, "apart", [_unsure(client, ai, session_factory)])
    with session_factory() as s:
        for q in s.scalars(select(TriviaQuestion)):
            q.compared = False
        s.commit()
    assert _run(client)["doubles"]["waiting"] == 0 and len(ai.prompts) == 1


def test_deleted_question_is_gone_unless_it_was_played(
    client: TestClient, session_factory: Factory
) -> None:
    never = _add(session_factory, "Jamais jouée ?", status="double")
    played = _add(session_factory, "Déjà jouée ?", status="double")
    active = _add(session_factory, "En service ?")
    with session_factory() as s:
        user = s.scalars(select(User.id)).one()
        s.add(TriviaRating(user_id=user, question_id=played, rating="interessant"))
        s.commit()
    body = {"ids": [never, played, active]}
    assert client.post("/api/admin/question-deletions", json=body).status_code == 204
    rows = _rows(session_factory)
    assert set(rows) == {"Déjà jouée ?", "En service ?"} and rows["Déjà jouée ?"].deleted
    assert (_list(client)["active"], _list(client)["hidden"]) == (1, 0)
    tree = client.get("/api/admin/subjects").json()
    assert sum(t["hidden"] for t in [*tree["themes"], *tree["subjects"]]) == 0
    # Plus de retour possible.
    back = client.post(f"/api/admin/questions/{played}", json={"keep": True})
    assert back.status_code == 404


def test_question_in_a_past_quiz_is_kept_readable(
    client: TestClient, session_factory: Factory
) -> None:
    near = _add(session_factory, "Presque le même numéro ?", status="double")
    listed = _add(session_factory, "Dans un défi ?", status="double")
    served = _add(session_factory, "Déjà servie ?", status="double")
    with session_factory() as s:
        ids = [listed, int(f"{near}00")]
        s.add(TriviaDaily(day="2026-12-30", question_ids=ids, seen_by=[]))
        s.get_one(TriviaQuestion, served).served = 1
        s.commit()
    client.post("/api/admin/question-deletions", json={"ids": [near, listed, served]})
    rows = _rows(session_factory)
    assert set(rows) == {"Dans un défi ?", "Déjà servie ?"}
    assert all(r.deleted for r in rows.values())


@pytest.mark.filterwarnings("error::sqlalchemy.exc.SADeprecationWarning")
def test_only_served_questions_are_deleted(client: TestClient, session_factory: Factory) -> None:
    served = _add(session_factory, "Déjà servie ?", status="double")
    with session_factory() as s:
        s.get_one(TriviaQuestion, served).served = 1
        s.commit()
    gone = client.post("/api/admin/question-deletions", json={"ids": [served]})
    assert gone.status_code == 204 and _rows(session_factory)["Déjà servie ?"].deleted


def test_only_an_admin_decides(client: TestClient, new_client: NewClient) -> None:
    other = new_client("autre@example.com")
    assert other.get("/api/admin/question-pairs").status_code == 403
    body = {"ids": None, "decision": "accept"}
    assert other.post("/api/admin/question-pairs", json=body).status_code == 403
    auto = other.put("/api/admin/question-pairs/auto", json={"confidence": 0})
    assert auto.status_code == 403
    gone = other.post("/api/admin/question-deletions", json={"ids": [1]})
    assert gone.status_code == 403
