"""Salons de quiz : pseudo, invitations, partie en direct, isolation entre comptes."""

import os
import threading
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.culture.routes import CultureAI, culture_ai
from app.main import app
from app.models import QuizRoom, TriviaQuestion
from app.rooms import rules, service
from tests.conftest import PASSWORD
from tests.test_culture import CultureFake, _right, batch

REVEAL = 10  # correction par défaut
NewClient = Callable[[str], TestClient]


class Clock:
    """Horloge des salons, avancée à la main."""

    def __init__(self) -> None:
        self.at = datetime.now(UTC)

    def __call__(self) -> datetime:
        return self.at

    def forward(self, seconds: float) -> None:
        self.at += timedelta(seconds=seconds)


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    """Toujours figée : sur une machine lente, une préparation de plus de 3 s ne lance pas la
    partie d'elle-même (`QUICK_START_SECONDS`) et le test échouerait au hasard."""
    found = Clock()
    monkeypatch.setattr(service, "now", found)
    return found


@pytest.fixture
def writer() -> Iterator[CultureFake]:
    provider = CultureFake()
    app.dependency_overrides[culture_ai] = lambda: CultureAI(provider, None)
    service.preparing.clear()
    yield provider


@pytest.fixture
def ana(client: TestClient) -> Iterator[TestClient]:
    # `with` : une seule boucle asyncio, pour que la préparation continue entre deux requêtes.
    with client:
        _named(client, "Ana")
        yield client


@pytest.fixture
def bob(ana: TestClient, new_client: NewClient) -> TestClient:
    return _named(new_client("bob@example.com"), "Bob")


def _named(client: TestClient, username: str) -> TestClient:
    response = client.put("/api/auth/username", json={"username": username})
    assert response.status_code == 200, response.text
    return client


def _room(host: TestClient, *guests: TestClient, **settings: Any) -> str:
    response = host.post("/api/rooms", json=settings)
    assert response.status_code == 201, response.text
    code: str = response.json()["code"]
    for guest in guests:
        joined = guest.post(f"/api/rooms/{code}/join")
        assert joined.status_code == 200, joined.text
    return code


def _state(client: TestClient, code: str) -> dict[str, Any]:
    response = client.get(f"/api/rooms/{code}")
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()
    return data


def _start(host: TestClient, code: str) -> dict[str, Any]:
    response = host.post(f"/api/rooms/{code}/start")
    assert response.status_code == 200, response.text
    for _ in range(200):
        state = _state(host, code)
        if state["status"] != "preparing":
            return state
    raise AssertionError("la préparation ne finit pas")


def _question(clock: Clock, clients: list[TestClient], code: str) -> dict[str, Any]:
    """Passe le compte à rebours (ou la correction) ; renvoie la question posée."""
    clock.forward(max(rules.READY_SECONDS, REVEAL))
    states = [_state(c, code) for c in clients]
    assert states[-1]["phase"] == "question"
    question: dict[str, Any] = states[-1]["question"]
    return question


def _answer(
    client: TestClient, code: str, q: dict[str, Any], good: bool, validate: bool = True
) -> dict[str, Any]:
    wrong = 1 - _right(q) if q["kind"] == "vrai_faux" else 1
    response = client.post(
        f"/api/rooms/{code}/answers",
        json={
            "question_id": q["id"],
            "choice": _right(q) if good else wrong,
            "validate_choice": validate,
        },
    )
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()
    return data


def _player(state: dict[str, Any], name: str) -> dict[str, Any]:
    found: dict[str, Any] = next(p for p in state["players"] if p["username"] == name)
    return found


# --- Règles pures ------------------------------------------------------------------------


def test_points_reward_speed_after_reading_time() -> None:
    assert rules.points(False, 0, 0, 20) == 0
    assert rules.points(True, 1, 2, 20) == 150
    assert rules.points(True, 11, 11, 20) == 125
    # Cliqué aussitôt, validé à la fin : la moitié du bonus.
    assert rules.points(True, 2, 20, 20) == 125
    assert rules.points(True, 20.5, 20.5, 20) == 100


def test_ranks_share_a_tie() -> None:
    assert rules.ranks([150, 300, 150, 0]) == [2, 1, 2, 4]


def test_code_is_easy_to_dictate() -> None:
    code = rules.new_code()
    assert len(code) == 6 and not set(code) & set("01OIL")
    assert rules.clean_code(" ab3-d ef ") == "AB3DEF"


# --- Pseudo ------------------------------------------------------------------------------


def test_username_is_unique_without_case_or_accents(
    client: TestClient,
    new_client: NewClient,
    before_usernames: Callable[[TestClient], TestClient],
) -> None:
    # Un compte d'avant l'obligation se connecte toujours, et choisit son pseudo ensuite.
    before_usernames(client)
    login = {"email": "eleve@example.com", "password": PASSWORD}
    assert client.post("/api/auth/login", json=login).json()["username"] is None
    _named(client, "Timothé")
    assert client.get("/api/auth/me").json()["username"] == "Timothé"
    other = new_client("autre@example.com")
    taken = other.put("/api/auth/username", json={"username": "TIMOTHE"})
    assert taken.status_code == 409
    # Changer la casse de son propre pseudo reste possible.
    _named(client, "timothé")


@pytest.mark.parametrize("bad", ["ab", "a" * 21, "deux mots", "moi@ici", "_debut", "a\u200bbc"])
def test_bad_username_is_refused(client: TestClient, bad: str) -> None:
    assert client.put("/api/auth/username", json={"username": bad}).status_code == 422


def test_search_finds_a_player_by_the_start_of_the_name(ana: TestClient, bob: TestClient) -> None:
    assert ana.get("/api/players", params={"q": "BO"}).json() == ["Bob"]
    assert ana.get("/api/players", params={"q": "b"}).json() == []  # trop court
    assert ana.get("/api/players", params={"q": "ana"}).json() == []  # pas soi-même
    assert ana.get("/api/players", params={"q": "__"}).json() == []  # pas un joker SQL
    assert ana.get("/api/players", params={"q": "bob@example"}).json() == []


def test_username_chosen_at_registration(anonymous_client: TestClient) -> None:
    def register(email: str, username: str) -> Any:
        body = {"email": email, "password": PASSWORD, "username": username}
        return TestClient(app).post("/api/auth/register", json=body)

    assert register("a@example.com", "Léo").json()["username"] == "Léo"
    # Pseudo pris ou refusé : le compte n'est pas créé, on peut recommencer.
    assert register("b@example.com", "leo").status_code == 409
    assert register("b@example.com", "x").status_code == 422
    assert register("b@example.com", "Leo2").status_code == 201


@pytest.mark.parametrize(
    ("email", "username", "expected"),
    [("b@example.com", "Leo", "pseudo"), ("a@example.com", "Autre", "e-mail")],
)
def test_registration_race_is_a_conflict(
    anonymous_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    email: str,
    username: str,
    expected: str,
) -> None:
    """Pseudo ou e-mail pris entre la vérification et l'enregistrement : 409, pas une erreur."""
    first = {"email": "a@example.com", "password": PASSWORD, "username": "Leo"}
    assert TestClient(app).post("/api/auth/register", json=first).status_code == 201
    # L'autre inscription n'était pas encore visible quand on a vérifié.
    monkeypatch.setattr(Session, "scalar", lambda *_args, **_kwargs: None)
    body = {"email": email, "password": PASSWORD, "username": username}
    refused = TestClient(app).post("/api/auth/register", json=body)
    assert refused.status_code == 409 and expected in refused.json()["detail"]


# --- Entrer dans un salon ----------------------------------------------------------------


def test_a_username_is_needed(
    client: TestClient,
    writer: CultureFake,
    before_usernames: Callable[[TestClient], TestClient],
) -> None:
    refused = before_usernames(client).post("/api/rooms", json={})
    assert refused.status_code == 409 and "pseudo" in refused.json()["detail"]


def test_room_is_closed_to_those_who_did_not_join(ana: TestClient, bob: TestClient) -> None:
    code = _room(ana)
    assert bob.get(f"/api/rooms/{code}").status_code == 403
    for path, body in [
        ("start", {}),
        ("leave", {}),
        ("answers", {"question_id": 1, "choice": 0}),
        ("next", {"number": 1}),
        ("invites", {"username": "Ana"}),
    ]:
        assert bob.post(f"/api/rooms/{code}/{path}", json=body).status_code == 403, path
    assert bob.put(f"/api/rooms/{code}", json={}).status_code == 403
    assert bob.get("/api/rooms").json()["rooms"] == []
    assert bob.get("/api/rooms/ZZZZZZ").status_code == 404
    # Entré, il ne peut toujours ni régler ni lancer la partie.
    assert bob.post(f"/api/rooms/{code.lower()}/join").status_code == 200
    assert bob.post(f"/api/rooms/{code}/start").status_code == 403
    assert bob.put(f"/api/rooms/{code}", json={"kind": "mix"}).status_code == 403
    # Aucun e-mail n'est montré aux autres joueurs.
    assert "@" not in bob.get(f"/api/rooms/{code}").text


def test_invitation_by_username(ana: TestClient, bob: TestClient) -> None:
    code = _room(ana, kind="theme", theme="histoire")
    assert ana.post(f"/api/rooms/{code}/invites", json={"username": "perso"}).status_code == 404
    assert ana.post(f"/api/rooms/{code}/invites", json={"username": "bob"}).status_code == 204
    assert ana.get("/api/rooms").json()["invites"] == []
    assert bob.get("/api/rooms").json()["invites"] == [
        {"code": code, "title": "Histoire", "sender": "Ana", "players": 1}
    ]
    bob.post(f"/api/rooms/{code}/decline")
    assert bob.get("/api/rooms").json()["invites"] == []
    ana.post(f"/api/rooms/{code}/invites", json={"username": "bob"})
    bob.post(f"/api/rooms/{code}/join")
    data = bob.get("/api/rooms").json()
    assert data["invites"] == [] and data["rooms"][0]["players"] == 2
    assert data["recent_players"] == ["Ana"]


def test_host_leaving_hands_over_then_the_room_closes(ana: TestClient, bob: TestClient) -> None:
    code = _room(ana, bob)
    assert ana.post(f"/api/rooms/{code}/leave").status_code == 204
    state = _state(bob, code)
    assert state["is_host"] and state["host"] == "Bob"
    bob.post(f"/api/rooms/{code}/leave")
    assert ana.post(f"/api/rooms/{code}/join").status_code == 404


def test_full_room(ana: TestClient, bob: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rules, "MAX_PLAYERS", 1)
    assert bob.post(f"/api/rooms/{_room(ana)}/join").status_code == 409


# --- Partie ------------------------------------------------------------------------------


def test_one_player_is_not_enough(ana: TestClient, writer: CultureFake) -> None:
    assert ana.post(f"/api/rooms/{_room(ana)}/start").status_code == 409
    assert writer.prompts == []


def test_full_game(ana: TestClient, bob: TestClient, writer: CultureFake, clock: Clock) -> None:
    writer.responses = [batch("histoire")]
    code = _room(ana, bob)
    state = _start(ana, code)
    assert (state["status"], state["phase"], state["total"]) == ("running", "ready", 10)
    assert state["question"] is None and state["remaining_ms"] == 4000
    orders = {}
    for i in range(10):
        q = _question(clock, [ana, bob], code)
        assert q["correct_index"] is None and q["explanation"] is None
        # Les choix sont au même endroit pour tous les joueurs.
        orders[q["id"]] = q["order"]
        assert _state(ana, code)["question"]["order"] == q["order"]
        assert _state(bob, code)["question"]["order"] == q["order"]
        clock.forward(1)
        after = _answer(ana, code, q, good=True)
        # Ana a répondu : son choix est gardé, mais rien ne dit encore s'il est juste.
        assert after["phase"] == "question" and after["question"]["choice"] == _right(q)
        assert after["question"]["correct_index"] is None and after["question"]["correct"] is None
        for seen_by in (after, _state(bob, code)):
            assert _player(seen_by, "Ana")["answered"]
            assert _player(seen_by, "Ana")["score"] == 150 * i
            assert _player(seen_by, "Ana")["last_points"] is None
        again = ana.post(f"/api/rooms/{code}/answers", json={"question_id": q["id"], "choice": 0})
        assert again.status_code == 409
        # Tout le monde a répondu : la bonne réponse s'affiche sans attendre la fin du temps.
        after = _answer(bob, code, q, good=i < 4)
        assert after["phase"] == "reveal"
        assert after["question"]["correct_index"] == _right(q) and after["question"]["explanation"]
        assert _player(after, "Ana")["last_points"] == 150
        assert _player(after, "Ana")["last_choice"] == _right(q)
    clock.forward(REVEAL)
    end = _state(bob, code)
    assert end["status"] == "finished"
    first, second = _player(end, "Ana"), _player(end, "Bob")
    assert (first["rank"], first["score"], first["correct"]) == (1, 1500, 10)
    assert (second["rank"], second["score"], second["correct"]) == (2, 600, 4)
    # XP : partie (5), 2 par bonne réponse, sans faute (5), salon gagné (5) ; puis les quêtes
    # du jour, comptées à part.
    assert end["xp"] == 5 + 8
    assert _state(ana, code)["xp"] == 5 + 20 + 5 + 5

    # La partie se relit, seulement par son joueur ; les erreurs sont à revoir.
    quiz = bob.get(f"/api/culture/quizzes/{end['quiz_id']}").json()
    assert {q["id"]: q["order"] for q in quiz["questions"]} == orders
    assert quiz["result"]["correct"] == 4 and quiz["title"] == "Salon entre amis"
    assert ana.get(f"/api/culture/quizzes/{end['quiz_id']}").status_code == 404
    assert bob.get("/api/culture").json()["reviews_open"] == 6
    # La suivante a d'autres questions : l'IA en écrit, il n'en reste que 2 nouvelles.
    writer.responses = [batch("histoire")]
    ids = {q["id"] for q in quiz["questions"]}
    assert _start(ana, code)["phase"] == "ready"
    assert _question(clock, [ana, bob], code)["id"] not in ids
    assert _player(_state(ana, code), "Ana")["score"] == 0


def test_time_runs_out(ana: TestClient, bob: TestClient, writer: CultureFake, clock: Clock) -> None:
    writer.responses = [batch("histoire")]
    code = _room(ana, bob, seconds=10)
    _start(ana, code)
    q = _question(clock, [ana, bob], code)
    clock.forward(10.2)  # tout juste : le délai du réseau est toléré
    assert _player(_answer(ana, code, q, good=True), "Ana")["answered"]
    clock.forward(1)
    late = bob.post(f"/api/rooms/{code}/answers", json={"question_id": q["id"], "choice": 0})
    assert late.status_code == 409 and "Trop tard" in late.json()["detail"]
    state = _state(bob, code)
    assert state["phase"] == "reveal"
    assert state["question"]["choice"] is None
    assert state["question"]["correct_index"] == _right(q)
    assert _player(state, "Ana")["last_points"] == 100

    # L'hôte passe à la suite ; un double clic n'en saute pas deux.
    assert bob.post(f"/api/rooms/{code}/next", json={"number": 1}).status_code == 403
    for _ in range(2):
        state = ana.post(f"/api/rooms/{code}/next", json={"number": 1}).json()
        assert (state["number"], state["phase"]) == (2, "question")


@pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL", "").startswith("postgresql"),
    reason="verrou de ligne : PostgreSQL seulement (SQLite n'a qu'une connexion ici)",
)
def test_simultaneous_reads_advance_only_once(
    ana: TestClient,
    bob: TestClient,
    writer: CultureFake,
    clock: Clock,
    session_factory: sessionmaker[Session],
) -> None:
    writer.responses = [batch("histoire")]
    code = _room(ana, bob)
    _start(ana, code)
    barrier = threading.Barrier(6)

    def read(_: int) -> str:
        with session_factory() as session:
            room = service.find(session, code)
            barrier.wait()
            service.sync(session, room)
            return f"{room.position} {room.phase}"

    # Chacun a lu la même phase finie avant de verrouiller : une seule avancée à chaque fois.
    steps = [(rules.READY_SECONDS, "0 question"), (21, "0 reveal"), (REVEAL, "1 question")]
    for seconds, expected in steps:
        clock.forward(seconds)
        with ThreadPoolExecutor(6) as pool:
            assert set(pool.map(read, range(6))) == {expected}


def test_a_choice_can_change_until_it_is_validated(
    ana: TestClient, bob: TestClient, writer: CultureFake, clock: Clock
) -> None:
    writer.responses = [batch("histoire")]
    code = _room(ana, bob)
    _start(ana, code)
    q = _question(clock, [ana, bob], code)
    clock.forward(2)
    state = _answer(ana, code, q, good=False, validate=False)
    assert state["question"]["choice"] != _right(q) and not _player(state, "Ana")["answered"]
    assert _state(bob, code)["question"]["choice"] is None  # le choix d'Ana reste caché
    clock.forward(6)
    # Le changement repart de zéro ; recliquer sur le même choix n'y change rien.
    _answer(ana, code, q, good=True, validate=False)
    _state(bob, code)
    clock.forward(6)
    assert _answer(ana, code, q, good=True, validate=False)["phase"] == "question"
    state = _answer(ana, code, q, good=True)
    assert _player(state, "Ana")["answered"] and state["phase"] == "question"
    for validate in (False, True):
        body = {"question_id": q["id"], "choice": 0, "validate_choice": validate}
        assert ana.post(f"/api/rooms/{code}/answers", json=body).status_code == 409
    state = _answer(bob, code, q, good=True)
    assert state["phase"] == "reveal"
    # Choisi à 8 s, validé à 14 s : la vitesse de 11 s. Bob, tout à 14 s.
    assert _player(state, "Ana")["last_points"] == 125
    assert _player(state, "Bob")["last_points"] == 117


def test_a_choice_is_validated_at_the_end_of_the_time(
    ana: TestClient, bob: TestClient, writer: CultureFake, clock: Clock
) -> None:
    writer.responses = [batch("histoire")]
    code = _room(ana, bob)
    _start(ana, code)
    q = _question(clock, [ana, bob], code)
    clock.forward(2)
    _answer(ana, code, q, good=True, validate=False)
    clock.forward(19)
    state = _state(ana, code)
    assert state["phase"] == "reveal" and state["question"]["correct"] is True
    # Cliqué à 2 s, validé d'office à 20 s : la moitié du bonus. Bob n'a rien choisi.
    assert _player(state, "Ana")["last_points"] == 125 and _player(state, "Ana")["score"] == 125
    assert _player(state, "Bob")["last_points"] == 0
    assert _player(state, "Bob")["last_choice"] is None
    # La question suivante repart sans choix.
    assert _question(clock, [ana, bob], code)["choice"] is None


def test_host_moves_on_by_hand(
    ana: TestClient, bob: TestClient, writer: CultureFake, clock: Clock
) -> None:
    writer.responses = [batch("histoire")]
    code = _room(ana, bob, reveal_seconds=0)
    _start(ana, code)
    q = _question(clock, [ana, bob], code)
    _answer(ana, code, q, good=True)
    state = _answer(bob, code, q, good=True)
    assert (state["phase"], state["remaining_ms"], state["phase_ms"]) == ("reveal", None, None)
    clock.forward(3600)
    assert _state(ana, code)["phase"] == "reveal"
    # Bob ne peut pas prendre la main tant qu'Ana est là ; une fois absente, si.
    assert bob.post(f"/api/rooms/{code}/host").status_code == 409
    clock.forward(rules.PRESENT_SECONDS + 1)
    assert bob.post(f"/api/rooms/{code}/host").json()["is_host"]
    assert bob.post(f"/api/rooms/{code}/next", json={"number": 1}).json()["number"] == 2
    assert ana.post(f"/api/rooms/{code}/next", json={"number": 2}).status_code == 403


def test_host_starts_once_the_ai_has_written(
    ana: TestClient, bob: TestClient, writer: CultureFake, clock: Clock
) -> None:
    class Slow(CultureFake):
        async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
            clock.forward(5)
            return await super().complete_json(system, prompt, schema)

    slow = Slow([batch("histoire")])
    app.dependency_overrides[culture_ai] = lambda: CultureAI(slow, None)
    code = _room(ana, bob)
    assert ana.post(f"/api/rooms/{code}/begin").status_code == 409
    state = _start(ana, code)
    assert (state["status"], state["phase"], state["question"]) == ("prepared", None, None)
    clock.forward(30)
    assert _state(bob, code)["status"] == "prepared"  # rien ne part tout seul
    # Le temps se change encore ; changer les questions oblige à les préparer de nouveau.
    assert ana.put(f"/api/rooms/{code}", json={"seconds": 30}).json()["status"] == "prepared"
    assert bob.post(f"/api/rooms/{code}/begin").status_code == 403
    state = ana.post(f"/api/rooms/{code}/begin").json()
    assert (state["status"], state["phase"], state["seconds"]) == ("running", "ready", 30)


def test_new_questions_settings_drop_the_prepared_ones(
    ana: TestClient, bob: TestClient, session_factory: sessionmaker[Session]
) -> None:
    code = _room(ana, bob)
    with session_factory() as session:
        session.query(QuizRoom).one().status = "prepared"
        session.commit()
    changed = ana.put(f"/api/rooms/{code}", json={"kind": "theme", "theme": "sport"}).json()
    assert changed["status"] == "lobby"


def test_finished_game_cannot_be_answered_from_culture(
    ana: TestClient, bob: TestClient, writer: CultureFake, clock: Clock
) -> None:
    """Une question laissée sans réponse ne se rattrape pas après coup, correction sous les yeux."""
    writer.responses = [batch("histoire")]
    code = _room(ana, bob)
    _start(ana, code)
    missed = _question(clock, [ana, bob], code)
    _answer(bob, code, missed, good=True)
    clock.forward(21)
    assert _state(ana, code)["phase"] == "reveal"
    for _ in range(9):
        q = _question(clock, [ana, bob], code)
        _answer(ana, code, q, good=True)
        _answer(bob, code, q, good=True)
    clock.forward(REVEAL)
    end = _state(ana, code)
    xp = ana.get("/api/learning").json()["total_xp"]
    late = ana.post(
        f"/api/culture/quizzes/{end['quiz_id']}/answers",
        json={"question_id": missed["id"], "choice": _right(missed)},
    )
    assert late.status_code == 409
    assert ana.get("/api/learning").json()["total_xp"] == xp
    assert _player(_state(ana, code), "Ana")["correct"] == 9


def test_absent_player_is_not_awaited_and_gets_nothing(
    ana: TestClient, bob: TestClient, writer: CultureFake, clock: Clock
) -> None:
    writer.responses = [batch("histoire")]
    code = _room(ana, bob)
    _start(ana, code)
    clock.forward(rules.PRESENT_SECONDS + 1)  # Bob ne donne plus signe de vie
    for _ in range(10):
        q = _question(clock, [ana], code)
        assert _answer(ana, code, q, good=True)["phase"] == "reveal"
    clock.forward(REVEAL)
    end = _state(ana, code)
    assert end["status"] == "finished" and not _player(end, "Bob")["present"]
    assert end["xp"] == 30  # seul à jouer : pas de bonus « salon gagné »
    state = _state(bob, code)
    assert state["xp"] is None and state["quiz_id"] is None


def test_unfinished_game_cannot_be_read_elsewhere(
    ana: TestClient,
    bob: TestClient,
    writer: CultureFake,
    clock: Clock,
    session_factory: sessionmaker[Session],
) -> None:
    """Sans quoi l'élève verrait les questions suivantes, ou la correction avant les autres."""
    writer.responses = [batch("histoire")]
    code = _room(ana, bob)
    _start(ana, code)
    q = _question(clock, [ana, bob], code)
    with session_factory() as session:
        room = session.query(QuizRoom).one()
        quiz_id = service._members(session, room)[0][0].quiz_id
    assert ana.get(f"/api/culture/quizzes/{quiz_id}").status_code == 404
    body = {"question_id": q["id"], "choice": 0}
    assert ana.post(f"/api/culture/quizzes/{quiz_id}/answers", json=body).status_code == 404
    assert ana.get("/api/culture").json()["recent"] == []


def test_late_comer_waits_for_the_next_game(
    ana: TestClient,
    bob: TestClient,
    new_client: NewClient,
    writer: CultureFake,
    clock: Clock,
) -> None:
    writer.responses = [batch("histoire")]
    code = _room(ana, bob)
    _start(ana, code)
    zoe = _named(new_client("zoe@example.com"), "Zoé")
    zoe.post(f"/api/rooms/{code}/join")
    q = _question(clock, [ana, bob, zoe], code)
    assert not _player(_state(zoe, code), "Zoé")["playing"]
    body = {"question_id": q["id"], "choice": 0}
    assert zoe.post(f"/api/rooms/{code}/answers", json=body).status_code == 409


def test_interesting_question_left_unanswered_in_a_finished_room(
    ana: TestClient, bob: TestClient, writer: CultureFake, clock: Clock
) -> None:
    """Temps écoulé sans répondre : la question notée se retrouve une fois la partie finie."""
    writer.responses = [batch("sport")]
    code = _room(ana, bob, kind="theme", theme="sport")
    _start(ana, code)
    url = "/api/culture/questions/interesting"
    q = _question(clock, [ana, bob], code)
    rated = bob.put(f"/api/culture/questions/{q['id']}/rating", json={"rating": "interessant"})
    assert rated.status_code == 200 and bob.get(url).json()["total"] == 0
    # Il laisse passer le temps, puis répond aux autres : la partie va jusqu'au bout.
    clock.forward(60)
    assert _state(bob, code)["phase"] == "reveal"
    for _ in range(9):
        later = _question(clock, [ana, bob], code)
        _answer(ana, code, later, good=True)
        _answer(bob, code, later, good=True)
    clock.forward(REVEAL)
    assert _state(bob, code)["status"] == "finished"
    assert [found["id"] for found in bob.get(url).json()["questions"]] == [q["id"]]


def test_bank_is_enough_when_the_ai_fails(
    ana: TestClient,
    bob: TestClient,
    writer: CultureFake,
    clock: Clock,
    session_factory: sessionmaker[Session],
) -> None:
    writer.responses = [batch("sport")]
    code = _room(ana, bob, kind="theme", theme="sport")
    _start(ana, code)
    with session_factory() as session:
        room = session.query(QuizRoom).one()
        first = set(room.question_ids)
        room.status = "finished"
        session.commit()
    # Plus de réponse de l'IA : les 2 questions neuves, puis des questions déjà vues.
    assert _start(ana, code)["status"] == "running"
    with session_factory() as session:
        ids = session.query(QuizRoom).one().question_ids
        assert len(set(ids)) == 10 and len(set(ids) - first) == 2
        assert session.query(TriviaQuestion).count() == 12


def test_failed_preparation_is_explained(
    ana: TestClient, bob: TestClient, writer: CultureFake
) -> None:
    code = _room(ana, bob, kind="subject", subject="Les volcans")
    writer.responses = [{"refused": "personne privée", "questions": []}]
    state = _start(ana, code)
    assert state["status"] == "lobby" and "personne privée" in state["error"]
    app.dependency_overrides[culture_ai] = lambda: CultureAI(None, None)
    state = _start(ana, code)
    assert state["status"] == "lobby" and "Réglages" in state["error"]


def test_preparation_cut_by_a_restart(
    ana: TestClient, bob: TestClient, session_factory: sessionmaker[Session]
) -> None:
    code = _room(ana, bob)
    with session_factory() as session:
        session.query(QuizRoom).one().status = "preparing"
        session.commit()
    state = _state(ana, code)
    assert state["status"] == "lobby" and "interrompue" in state["error"]


def test_old_rooms_are_deleted(
    ana: TestClient, bob: TestClient, clock: Clock, session_factory: sessionmaker[Session]
) -> None:
    old = _room(ana)
    clock.forward(25 * 3600)
    _room(bob)
    assert ana.get(f"/api/rooms/{old}").status_code == 404


def test_settings_are_checked(ana: TestClient) -> None:
    assert ana.post("/api/rooms", json={"kind": "theme", "theme": "nope"}).status_code == 422
    assert ana.post("/api/rooms", json={"kind": "subject", "subject": " "}).status_code == 422
    assert ana.post("/api/rooms", json={"seconds": 1}).status_code == 422
    code = _room(ana)
    changed = ana.put(f"/api/rooms/{code}", json={"kind": "theme", "theme": "arts", "seconds": 30})
    assert (changed.json()["theme"], changed.json()["seconds"]) == ("arts", 30)


def test_a_room_stays_active_while_someone_is_there(
    ana: TestClient, bob: TestClient, clock: Clock
) -> None:
    """De quoi afficher « revenir au salon » sur les autres pages, sans la garder pour rien."""
    code = _room(ana, bob)

    def active(client: TestClient) -> list[bool]:
        return [r["active"] for r in client.get("/api/rooms").json()["rooms"]]

    clock.forward(400)
    _state(bob, code)
    clock.forward(400)
    assert active(ana) == [True]  # Bob y était il y a moins de 10 minutes
    clock.forward(400)
    assert active(ana) == active(bob) == [False]
    _state(ana, code)
    assert active(ana) == [True]
    ana.post(f"/api/rooms/{code}/leave")
    assert active(ana) == []


def test_early_close_validates_an_absent_player_now(
    ana: TestClient, bob: TestClient, writer: CultureFake, clock: Clock
) -> None:
    writer.responses = [batch("histoire")]
    code = _room(ana, bob)
    _start(ana, code)
    q = _question(clock, [ana, bob], code)
    clock.forward(2)
    _answer(bob, code, q, good=True, validate=False)
    clock.forward(rules.PRESENT_SECONDS + 1)  # Bob a disparu : Ana seule est attendue
    state = _answer(ana, code, q, good=True)
    assert state["phase"] == "reveal"
    # Validé à la fermeture (13 s), pas à la fin prévue (20 s).
    assert _player(state, "Bob")["last_points"] == rules.points(True, 2, 13, 20)
    assert rules.points(True, 2, 13, 20) > rules.points(True, 2, 20, 20)


def test_host_chooses_difficulty_and_number_of_questions(
    ana: TestClient, bob: TestClient, writer: CultureFake, clock: Clock
) -> None:
    writer.responses = [batch("histoire", 3), batch("sport", 3)]
    code = _room(ana, bob, difficulty="difficile", question_count=15)
    state = _start(ana, code)
    assert (state["difficulty"], state["question_count"], state["total"]) == ("difficile", 15, 15)
    assert len(writer.prompts) == 2 and "toutes de difficulté 3" in writer.prompts[0]
    assert _question(clock, [ana, bob], code)["difficulty"] == 3


def test_a_room_gets_harder_by_default(
    ana: TestClient, bob: TestClient, writer: CultureFake, session_factory: sessionmaker[Session]
) -> None:
    writer.responses = [batch("histoire")]
    code = _room(ana, bob, question_count=5)
    assert _start(ana, code)["total"] == 5
    with session_factory() as session:
        room = session.query(QuizRoom).one()
        assert room.difficulty == "croissante" and room.levels == [1, 1, 2, 3, 3]
        served = [session.get_one(TriviaQuestion, q).difficulty for q in room.question_ids]
        assert served == room.levels


def test_difficulty_or_count_drops_the_prepared_questions(
    ana: TestClient,
    bob: TestClient,
    writer: CultureFake,
    session_factory: sessionmaker[Session],
) -> None:
    code = _room(ana, bob)
    for change in ({"difficulty": "facile"}, {"difficulty": "facile", "question_count": 20}):
        with session_factory() as session:
            session.query(QuizRoom).one().status = "prepared"
            session.commit()
        state = ana.put(f"/api/rooms/{code}", json=change).json()
        assert state["status"] == "lobby"


def test_number_of_questions_has_limits(ana: TestClient) -> None:
    for count in (2, 31):
        assert ana.post("/api/rooms", json={"question_count": count}).status_code == 422


def test_seen_questions_of_the_difficulty_come_before_other_difficulties(
    ana: TestClient, bob: TestClient, writer: CultureFake
) -> None:
    """Sans IA : 10 difficiles déjà vues plutôt que des faciles nouvelles."""
    writer.responses = [batch("histoire", 3), batch("histoire", 1)]
    hard = ana.post("/api/culture/quizzes", json={"kind": "mix", "difficulty": "difficile"}).json()
    ana.post("/api/culture/quizzes", json={"kind": "mix", "difficulty": "facile"})
    app.dependency_overrides[culture_ai] = lambda: CultureAI(None, None)
    code = _room(ana, bob, difficulty="difficile")
    state = _start(ana, code)
    assert len(hard["questions"]) == state["total"] == 10 and state["error"] is None
    easy = _room(ana, bob, difficulty="moyen")
    assert "« Moyen »" in _start(ana, easy)["error"]
