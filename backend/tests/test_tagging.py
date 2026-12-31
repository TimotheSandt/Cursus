"""Questions retirées et tags dans l'espace admin (CUL-30)."""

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
from app.culture import lots, rules, tagging
from app.main import app
from app.models import TriviaQuestion
from tests.test_culture import CultureFake

Factory = sessionmaker[Session]
NewClient = Callable[[str], TestClient]


class Fake(CultureFake):
    def __init__(self) -> None:
        super().__init__()
        self.batches: list[Any] = []
        self.prompts: list[str] = []
        self.meanwhile: Callable[[], None] = lambda: None

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        assert system == tagging.TAGS_SYSTEM
        self.prompts.append(prompt)
        self.meanwhile()
        out = self.batches.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


@pytest.fixture
def ai(client: TestClient) -> Iterator[Fake]:
    provider = Fake()
    app.dependency_overrides[_account_ai] = lambda: AISet(provider)
    with client:
        yield provider


def _add(factory: Factory, text: str, **values: Any) -> int:
    row: dict[str, Any] = {
        "theme": "sciences",
        "subject": "",
        "subject_key": "",
        "difficulty": 1,
        "kind": "qcm",
        "question": text,
        "choices": ["Vénus", "Mars", "Terre", "Lune"],
        "correct_index": 0,
        "explanation": "Oui.",
        "fingerprint": rules.fingerprint(text),
        "checked": True,
    }
    with factory() as s:
        question = TriviaQuestion(**(row | values))
        s.add(question)
        s.commit()
        return question.id


def _list(client: TestClient, **params: Any) -> dict[str, Any]:
    response = client.get("/api/admin/questions", params=params)
    assert response.status_code == 200, response.text
    page: dict[str, Any] = response.json()
    return page


def _state(client: TestClient) -> dict[str, Any]:
    state: dict[str, Any] = client.get("/api/admin/subjects").json()
    return state


def _wait(client: TestClient) -> dict[str, Any]:
    for _ in range(200):
        state = _state(client)
        if state["tagging"] is None or state["tagging"]["status"] != "running":
            return state
        time.sleep(0.02)
    raise AssertionError("Travail jamais fini")


def _tagged(numbers: range, tag: str) -> dict[str, Any]:
    return {"tagged": [{"number": n, "tags": [tag]} for n in numbers]}


def test_retired_questions_have_their_own_list(
    client: TestClient, session_factory: Factory
) -> None:
    empty = _list(client, hidden=True)
    assert (empty["total"], empty["active"], empty["hidden"]) == (0, 0, 0)
    # Même chose à deviner sous une autre forme : ce n'est pas elle qui explique le retrait.
    other = {"kind": "vrai_faux", "choices": ["Vrai", "Faux"], "served": 9}
    _add(session_factory, "Le jour de Vénus dure plus que son année.", fact="f", **other)
    kept = "Quelle planète a le jour le plus long ?"
    _add(session_factory, kept, fact="f", tags=["rotation"])
    retired = "Quelle planète a donc le jour le plus long ?"
    double = _add(session_factory, retired, fact="f", status="double")
    _add(session_factory, "Une question signalée ?", status="hidden")

    active, hidden = _list(client), _list(client, hidden=True)
    assert (active["total"], active["active"], active["hidden"]) == (2, 2, 2)
    assert (hidden["total"], hidden["active"], hidden["hidden"]) == (2, 2, 2)
    assert active["questions"][0]["tags"] == ["rotation"]
    twins = {q["question"]: q["twin"] for q in hidden["questions"]}
    assert twins == {retired: kept, "Une question signalée ?": None}
    # La recherche porte aussi sur les tags, et les deux nombres la suivent.
    found = _list(client, q="Rotation")
    assert (found["active"], found["hidden"]) == (1, 0)

    assert client.post(f"/api/admin/questions/{double}", json={"keep": True}).status_code == 204
    assert _list(client, hidden=True)["total"] == 1 and _list(client)["total"] == 3


def test_old_questions_get_tags_in_batches(
    client: TestClient, ai: Fake, session_factory: Factory
) -> None:
    for i in range(tagging.BATCH + 2):
        _add(session_factory, f"Question {i:02} ?")
    kept = _add(session_factory, "Déjà faite ?", tags=["lune"])
    _add(session_factory, "Retirée ?", status="hidden")
    assert _state(client)["untagged"] == tagging.BATCH + 2

    # Un numéro inventé par l'IA est ignoré.
    ai.batches = [_tagged(range(0, tagging.BATCH + 9), " Vénus "), _tagged(range(1, 3), "mars")]
    started = client.post("/api/admin/question-tags")
    assert started.status_code == 202 and started.json()["total"] == tagging.BATCH + 2
    state = _wait(client)
    assert state["tagging"] is None and state["untagged"] == 0
    assert len(ai.prompts) == 2 and "Déjà faite" not in "".join(ai.prompts)
    assert "Réponse : Vénus" in ai.prompts[0]
    with session_factory() as s:
        rows = s.scalars(select(TriviaQuestion).order_by(TriviaQuestion.id)).all()
        assert [r.tags for r in rows[: tagging.BATCH]] == [["vénus"]] * tagging.BATCH
        assert [r.tags for r in rows[tagging.BATCH : -2]] == [["mars"]] * 2
        assert {r.id: r.tags for r in rows}[kept] == ["lune"] and rows[-1].tags == []


def test_tags_given_while_the_ai_answers_are_kept(
    client: TestClient, ai: Fake, session_factory: Factory
) -> None:
    first, second = _add(session_factory, "Une ?"), _add(session_factory, "Deux ?")

    def meanwhile() -> None:
        with session_factory() as s:
            s.get_one(TriviaQuestion, first).tags = ["lune"]
            s.commit()

    ai.meanwhile = meanwhile
    ai.batches = [_tagged(range(1, 3), "mars")]
    client.post("/api/admin/question-tags")
    _wait(client)
    with session_factory() as s:
        tags = [s.get_one(TriviaQuestion, n).tags for n in (first, second)]
    assert tags == [["lune"], ["mars"]]


def test_failed_tagging_keeps_what_was_done_and_resumes(
    client: TestClient, ai: Fake, session_factory: Factory
) -> None:
    for i in range(tagging.BATCH + 1):
        _add(session_factory, f"Question {i:02} ?")
    down = [AIError("Plus de crédit.")] * (1 + lots.MAX_RETRIES)
    ai.batches = [_tagged(range(1, tagging.BATCH + 1), "vénus"), *down]
    client.post("/api/admin/question-tags")
    state = _wait(client)
    assert state["tagging"]["status"] == "failed" and "crédit" in state["tagging"]["error"]
    assert state["untagged"] == 1

    ai.batches = [_tagged(range(1, 2), "mars")]
    assert client.post("/api/admin/question-tags").json()["total"] == 1
    assert _wait(client)["untagged"] == 0


def test_only_an_admin_with_an_ai_gives_tags(client: TestClient, new_client: NewClient) -> None:
    other = new_client("autre@example.com")
    assert other.post("/api/admin/question-tags").status_code == 403
    assert other.get("/api/admin/questions", params={"hidden": True}).status_code == 403
    app.dependency_overrides[_account_ai] = lambda: None
    assert client.post("/api/admin/question-tags").status_code == 503
