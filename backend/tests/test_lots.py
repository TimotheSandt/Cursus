"""Travaux d'IA par lots (CUL-32) : relance d'une IA trop lente, puis IA de secours."""

import asyncio
from collections.abc import Sequence
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.ai.base import AIError, AITooSlow, Provider
from app.ai.fallback import FallbackProvider
from app.ai.roles import AISet, LabeledProvider
from app.ai.routes import _account_ai
from app.culture import lots
from app.main import app
from tests.test_doubles import ROTATION, SLOW, Fake, _pair, _rows, _run
from tests.test_tagging import _add


class Reader:
    """Lit `prompt` éléments ; ne répond jamais au-delà de `most`."""

    name = "lecteur"

    def __init__(self, most: int, error: AIError | None = None) -> None:
        self.most, self.error = most, error
        self.sizes: list[int] = []

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        self.sizes.append(int(prompt))
        if self.error is not None:
            raise self.error
        if int(prompt) > self.most:
            await asyncio.sleep(30)
        return {}


class Job:
    done = 0
    note: str | None = None


def _chain(first: Reader, second: Reader) -> FallbackProvider:
    return FallbackProvider(
        LabeledProvider(first, "A"), [("B", lambda: LabeledProvider(second, "B"))]
    )


def _do(ai: Provider, count: int, size: int, job: Job) -> list[int]:
    finished: list[int] = []

    async def work(lot: Sequence[int]) -> None:
        await ai.complete_json("", str(len(lot)), {})
        finished.extend(lot)

    asyncio.run(lots.run(range(count), size, ai, work, job))
    return finished


@pytest.fixture(autouse=True)
def _quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lots, "CALL_LIMIT", 0.05)
    monkeypatch.setattr(lots, "PAUSE", 0.0)


def test_slow_ai_gets_smaller_lots_before_a_backup() -> None:
    first, second, job = Reader(most=4), Reader(most=99), Job()
    assert _do(_chain(first, second), 20, 8, job) == list(range(20))
    assert first.sizes == [8, 4, 4, 4, 4, 4] and second.sizes == []
    assert (job.done, job.note) == (20, lots.SMALLER)


def test_backup_takes_over_for_good_when_still_too_slow(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.ai.fallback.RETRY_PRIMARY_AFTER", 0.0)
    first, second, job = Reader(most=0), Reader(most=99), Job()
    assert _do(_chain(first, second), 16, 8, job) == list(range(16))
    assert first.sizes == [8, 4] and second.sizes == [4, 4, 4, 4]
    assert job.note == "« A » ne répondait pas : « B » a pris le relais."


def test_other_failure_goes_straight_to_the_backup() -> None:
    first, second, job = Reader(0, AIError("Plus de crédit.")), Reader(most=99), Job()
    assert _do(_chain(first, second), 8, 8, job) == list(range(8))
    assert (first.sizes, second.sizes) == ([8], [8])


def test_retries_are_limited_and_counted_in_the_cost() -> None:
    first, second, job = Reader(most=0), Reader(most=0), Job()
    with pytest.raises(AITooSlow):
        _do(_chain(first, second), 80, 8, job)
    assert (first.sizes, second.sizes, job.done) == ([8, 4, 2], [4, 2], 0)
    assert [lots.calls(n, 8) for n in (0, 1, 8, 9, 800)] == [0, 3, 3, 4, 112]


def test_pairs_of_a_slow_lot_are_asked_again(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    class SlowOnce(Fake):
        async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
            out = await super().complete_json(system, prompt, schema)
            if len(self.prompts) == 1:
                await asyncio.sleep(30)
            return out

    _add(session_factory, SLOW, tags=["vénus"], served=1)
    _add(session_factory, ROTATION, tags=["vénus"], served=5)
    ai = SlowOnce()
    ai.judge = _pair(SLOW, ROTATION, identical=True)
    app.dependency_overrides[_account_ai] = lambda: AISet(LabeledProvider(ai, "A"))
    with client:
        state = _run(client)
    assert (state["doubles"]["status"], state["doubles"]["retired"]) == ("done", 1)
    assert state["doubles"]["note"] == lots.SMALLER and len(ai.prompts) == 2
    assert _rows(session_factory)[SLOW].status == "double"
