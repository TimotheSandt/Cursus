"""Remplir la banque de questions à la demande (CUL-15)."""

import asyncio
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.culture import bank, service, similar
from app.culture.routes import CultureAI, culture_ai
from app.main import app
from tests.test_culture import CultureFake, batch


class BankFake(CultureFake):
    """IA de test : rapprochement des sujets préparé (`related`), questions gardées par
    `fits`. `gate` : retient l'écriture jusqu'à l'ouverture."""

    def __init__(self, responses: list[Any] | None = None) -> None:
        super().__init__(responses)
        self.related: dict[str, Any] = {}
        self.fits: Callable[[str], bool] = lambda line: True
        self.related_prompts: list[str] = []
        self.fit_prompts: list[str] = []
        self.gate: threading.Event | None = None

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        if system == similar.RELATED_SYSTEM:
            self.related_prompts.append(prompt)
            return self.related
        if system == similar.FIT_SYSTEM:
            self.fit_prompts.append(prompt)
            lines = [line for line in prompt.splitlines() if line[:1].isdigit()]
            return {"fitting": [n for n, line in enumerate(lines, 1) if self.fits(line)]}
        while self.gate is not None and not self.gate.is_set():
            await asyncio.sleep(0.005)
        return await super().complete_json(system, prompt, schema)


@pytest.fixture
def ai(client: TestClient) -> Iterator[BankFake]:
    provider = BankFake()
    app.dependency_overrides[culture_ai] = lambda: CultureAI(provider, None)
    # Garde la même boucle asyncio d'une requête à l'autre, comme le vrai serveur.
    with client:
        yield provider


def _fill(client: TestClient, **body: Any) -> dict[str, Any]:
    response = client.post("/api/culture/bank", json=body)
    assert response.status_code == 202, response.text
    return _wait(client)


def _wait(client: TestClient) -> dict[str, Any]:
    for _ in range(400):
        job: dict[str, Any] = client.get("/api/culture/bank").json()["job"]
        if job["status"] != "running":
            return job
        time.sleep(0.01)
    raise AssertionError("le remplissage ne finit pas")


def _subjects(client: TestClient) -> dict[str, int]:
    return {s["subject"]: s["questions"] for s in client.get("/api/culture").json()["subjects"]}


def test_general_bank_serves_every_account(
    client: TestClient, ai: BankFake, new_client: Callable[[str], TestClient]
) -> None:
    ai.responses = [batch("histoire"), batch("nature")]
    job = _fill(client, kind="general", count=24)
    assert (job["status"], job["added"], job["reused"]) == ("done", 24, 0)
    # Rien à rapprocher sans sujet précis ; un autre compte sans IA joue le défi avec.
    assert ai.related_prompts == []
    other = new_client("autre@example.com")
    app.dependency_overrides[culture_ai] = lambda: CultureAI(None, None)
    assert other.get("/api/culture/bank").json() == {"options": [], "job": None}
    assert other.post("/api/culture/quizzes", json={"kind": "daily"}).status_code == 201


def test_theme_bank(client: TestClient, ai: BankFake) -> None:
    ai.responses = [batch("sport")]
    assert _fill(client, kind="theme", theme="sport", count=12)["added"] == 12
    themes = {t["code"]: t["available"] for t in client.get("/api/culture").json()["themes"]}
    assert themes["sport"] == 12
    assert client.post("/api/culture/bank", json={"kind": "theme", "theme": "x"}).status_code == 422


def test_subject_takes_fitting_questions_then_writes_the_rest(
    client: TestClient, ai: BankFake
) -> None:
    ai.responses = [batch("nature")]
    _fill(client, kind="subject", subject="Les volcans", count=12)
    ai.related = {"related": [1], "keywords": []}
    ai.fits = lambda line: int(line.split(".")[0]) <= 8
    ai.responses = [batch("nature")]
    job = _fill(client, kind="subject", subject="Les éruptions célèbres", count=12)
    # 8 reprises : il en manque 4, un lot suffit.
    assert (job["reused"], job["added"], job["sources"]) == (8, 12, ["Les volcans"])
    assert "1. Les volcans" in ai.related_prompts[-1]
    # Les questions reprises servent aux deux sujets, et l'IA ne doit pas les réécrire.
    assert _subjects(client) == {"Les volcans": 12, "Les éruptions célèbres": 20}
    assert "déjà posées" in ai.prompts[-1]
    # Relancé : les mêmes ne sont pas reprises deux fois.
    ai.fits = lambda line: True
    again = _fill(client, kind="subject", subject="les éruptions celebres", count=12)
    assert (again["reused"], again["subject"]) == (4, "Les éruptions célèbres")


def test_nothing_is_written_when_the_bank_is_enough(client: TestClient, ai: BankFake) -> None:
    ai.responses = [batch("nature")]
    _fill(client, kind="subject", subject="Les volcans", count=12)
    ai.related = {"related": [1]}
    job = _fill(client, kind="subject", subject="La lave", count=12)
    assert (job["status"], job["reused"], job["added"]) == ("done", 12, 0)
    quiz = client.post("/api/culture/quizzes", json={"kind": "subject", "subject": "La lave"})
    assert quiz.status_code == 201 and quiz.json()["title"] == "La lave"


def test_same_subject_under_another_name_is_completed(client: TestClient, ai: BankFake) -> None:
    ai.responses = [batch("nature"), batch("nature")]
    _fill(client, kind="subject", subject="Les volcans", count=12)
    ai.related = {"same": 1}
    job = _fill(client, kind="subject", subject="Volcanologie", count=12)
    assert (job["subject"], job["added"]) == ("Les volcans", 12)
    assert _subjects(client) == {"Les volcans": 24}


def test_general_questions_are_found_by_keyword(client: TestClient, ai: BankFake) -> None:
    lot = batch("nature")
    lot["questions"][0]["question"] = "Quel volcan a enseveli Pompéi ?"
    ai.responses = [lot, batch("nature")]
    _fill(client, kind="theme", theme="nature", count=12)
    ai.related = {"keywords": ["volcans"]}
    job = _fill(client, kind="subject", subject="Le magma", count=12)
    assert job["reused"] == 1
    assert "Pompéi" in ai.fit_prompts[-1] and "2. " not in ai.fit_prompts[-1]


def test_refused_subject_writes_and_links_nothing(client: TestClient, ai: BankFake) -> None:
    ai.related = {"refused": "personne privée"}
    job = _fill(client, kind="subject", subject="Mon voisin", count=12)
    assert job["status"] == "failed" and "personne privée" in job["error"]
    assert ai.prompts == [] and _subjects(client) == {}


def test_failure_keeps_the_batches_already_checked(client: TestClient, ai: BankFake) -> None:
    ai.responses = [batch("histoire")]  # puis l'IA échoue
    job = _fill(client, kind="general", count=24)
    assert (job["status"], job["added"]) == ("failed", 12)
    assert "plus de réponse" in job["error"]
    # Bilan lu : il ne revient plus.
    assert client.delete("/api/culture/bank/report").status_code == 204
    assert client.get("/api/culture/bank").json()["job"] is None


def test_stop_and_isolation(
    client: TestClient, ai: BankFake, new_client: Callable[[str], TestClient]
) -> None:
    ai.gate = threading.Event()
    ai.responses = [batch("histoire"), batch("histoire")]
    body = {"kind": "general", "count": 12}
    assert client.post("/api/culture/bank", json=body).status_code == 202
    assert client.post("/api/culture/bank", json=body).status_code == 409
    # Un autre compte ne voit ni n'arrête ce remplissage, et le bilan d'un travail en cours reste.
    other = new_client("autre@example.com")
    assert other.get("/api/culture/bank").json()["job"] is None
    assert other.post("/api/culture/bank/stop").status_code == 404
    client.delete("/api/culture/bank/report")
    assert client.get("/api/culture/bank").json()["job"]["status"] == "running"

    stopped = client.post("/api/culture/bank/stop").json()
    assert (stopped["status"], stopped["added"]) == ("stopped", 0)
    ai.gate.set()
    assert _fill(client, **body)["added"] == 12


def test_silent_ai_is_stopped(
    client: TestClient, ai: BankFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bank, "STEP_LIMIT", 0.05)
    ai.gate = threading.Event()
    job = _fill(client, kind="general", count=12)
    assert job["status"] == "failed" and "trop de temps" in job["error"]


def test_limits_and_cost(client: TestClient, ai: BankFake) -> None:
    assert (
        client.post("/api/culture/bank", json={"kind": "general", "count": 500}).status_code == 422
    )
    assert (
        client.post("/api/culture/bank", json={"kind": "subject", "subject": "?"}).status_code
        == 422
    )
    assert [o["count"] for o in client.get("/api/culture/bank").json()["options"]] == [12, 24, 48]
    app.dependency_overrides[culture_ai] = lambda: CultureAI(None, None)
    assert client.post("/api/culture/bank", json={"kind": "general"}).status_code == 503


def test_word_search_and_numbers_from_the_ai() -> None:
    assert similar.word_score("L'éruption du volcan", similar.stems(["Volcans", "de"])) == 1
    assert similar._numbers([0, 2, 2, 9], 3) == [1]


def test_blocked_account_cannot_fill_the_common_bank(
    client: TestClient, ai: BankFake, new_client: Callable[[str], TestClient]
) -> None:
    other = new_client("autre@example.com")
    client.put("/api/admin/accounts/2", json={"sharing_blocked": True})
    assert other.post("/api/culture/bank", json={"kind": "general"}).status_code == 403
    assert ai.prompts == []


def test_no_new_fill_while_the_stopped_one_is_still_ending(
    client: TestClient, ai: BankFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Une IA lente à rendre la main : pas deux remplissages en même temps."""
    monkeypatch.setattr(bank, "STOP_WAIT", 0.01)
    release = threading.Event()

    async def stubborn(*_: Any, **__: Any) -> int:
        while not release.is_set():
            try:
                await asyncio.sleep(0.005)
            except asyncio.CancelledError:
                continue
        return 0

    monkeypatch.setattr(service, "fill_bank", stubborn)
    body = {"kind": "general", "count": 12}
    client.post("/api/culture/bank", json=body)
    client.get("/api/culture/bank")  # laisse la tâche démarrer
    assert client.post("/api/culture/bank/stop").json()["status"] == "stopped"
    assert client.post("/api/culture/bank", json=body).status_code == 409
    # Lire le bilan n'ouvre pas la porte à un second remplissage.
    client.delete("/api/culture/bank/report")
    assert client.post("/api/culture/bank", json=body).status_code == 409
    release.set()
    for _ in range(200):
        if client.post("/api/culture/bank", json=body).status_code == 202:
            return
        time.sleep(0.01)
    raise AssertionError("le remplissage arrêté ne finit pas")


def test_subject_made_of_reused_questions_shows_to_its_author_only(
    client: TestClient, ai: BankFake, new_client: Callable[[str], TestClient]
) -> None:
    """« Quiz prêts » : un sujet rempli par un seul compte reste à lui (règle de CUL-16)."""
    ai.responses = [batch("nature")]
    _fill(client, kind="subject", subject="Les volcans", count=12)
    ai.related = {"related": [1]}
    other = new_client("autre@example.com")
    job = _fill(other, kind="subject", subject="La lave", count=12)
    assert (job["reused"], job["added"]) == (12, 0)
    assert "La lave" in _subjects(other)
    assert "La lave" not in _subjects(client)
