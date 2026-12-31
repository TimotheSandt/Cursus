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
from app.models import TriviaQuestion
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
        if len(self.prompts) == self.fail_at:
            raise AIError("Plus de crédit.")
        return self.judge(lines)


@pytest.fixture
def ai(client: TestClient) -> Iterator[Fake]:
    provider = Fake()
    app.dependency_overrides[_account_ai] = lambda: AISet(provider)
    with client:
        yield provider


def _pair(one: str, two: str, identical: bool) -> Answer:
    """L'IA relie deux textes, quand elle les voit tous les deux."""

    def judge(lines: list[str]) -> dict[str, Any]:
        n = [next((i for i, x in enumerate(lines, 1) if t in x), 0) for t in (one, two)]
        return {"pairs": [{"number": n[0], "same_as": n[1], "identical": identical}]}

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
            {"number": 1, "same_as": 3, "identical": True},
            {"number": 1, "same_as": 99, "identical": True},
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
