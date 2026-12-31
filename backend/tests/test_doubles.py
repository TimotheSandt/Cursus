"""« Chercher les doubles » entre questions déjà en banque (CUL-31)."""

import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.base import AIError
from app.ai.roles import AISet
from app.ai.routes import _account_ai
from app.culture import doubles, tagging, twins
from app.main import app
from app.models import TriviaDaily, TriviaQuestion, TriviaRating, User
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
    assert state["uncompared"] == 5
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
    assert page["total"] == len(page["pairs"]) == _state(client)["pairs_waiting"]
    found: list[dict[str, Any]] = page["pairs"]
    return found


def _decide(client: TestClient, decision: str, ids: list[int] | None = None) -> None:
    body = {"ids": ids, "decision": decision}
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
    assert (pair["double"]["question"], pair["kept"]["question"]) == (SLOW, ROTATION)
    # Rien n'a bougé avant la décision.
    rows = _rows(factory)
    assert {(r.status, r.fact) for r in rows.values()} == {("active", "")}
    found: int = pair["id"]
    return found


@pytest.mark.parametrize(
    ("decision", "slow", "rotation", "linked"),
    [
        ("accept", "double", "active", True),
        ("retire_double", "double", "active", True),
        ("retire_kept", "active", "double", True),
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
    _decide(client, decision, [pair])
    rows = _rows(session_factory)
    assert (rows[SLOW].status, rows[ROTATION].status) == (slow, rotation)
    assert bool(rows[SLOW].fact and rows[SLOW].fact == rows[ROTATION].fact) == linked
    assert _pairs(client) == []
    hidden = _list(client, hidden=True)["questions"]
    if hidden:
        assert hidden[0]["twin"] in (SLOW, ROTATION) and hidden[0]["confidence"] == 60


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
