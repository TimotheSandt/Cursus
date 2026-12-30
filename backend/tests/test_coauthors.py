"""Cours à plusieurs auteurs (COA-*) : invitations, droits, tour des IA, leçons d'avance."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.ai import pool
from app.ai.roles import AISet
from app.models import AIGrant, AITurn, AIUsage, CoachSession, Lesson, User
from tests.conftest import CHAPTER_PLAN, LEVEL_CONTENT, OUTLINE, PLAN, FakeProvider
from tests.test_ai_sharing import connect
from tests.test_coach import _step

CHAPTERS = [OUTLINE, CHAPTER_PLAN]
REVIEW_OK = {
    "verdict": "bon",
    "summary": "Rien à redire.",
    "issues": [],
    "suggestions": [],
    "exercise_ideas": [],
}


@dataclass
class World:
    """Timothe (administrateur), Léa et Max ; leurs IA factices lisent la même file de réponses,
    et chacune garde les demandes qu'elle a reçues."""

    clients: dict[str, TestClient]
    ais: dict[str, FakeProvider]
    responses: list[Any] = field(default_factory=list)
    review: dict[str, FakeProvider] = field(default_factory=dict)

    def __getitem__(self, name: str) -> TestClient:
        return self.clients[name]

    def id(self, name: str) -> int:
        return int(self[name].get("/api/auth/me").json()["id"])

    def calls(self) -> dict[str, int]:
        return {name: len(ai.prompts) for name, ai in self.ais.items() if ai.prompts}

    def reset(self) -> None:
        for ai in self.ais.values():
            ai.prompts.clear()


@pytest.fixture
def world(new_client: Callable[[str], TestClient], monkeypatch: pytest.MonkeyPatch) -> World:
    names = ("timothe", "lea", "max")
    clients = {name: new_client(f"{name}@example.com") for name in names}
    for name, client in clients.items():
        assert client.put("/api/auth/username", json={"username": name}).status_code == 200
    out = World(clients, {name: FakeProvider() for name in names})
    for ai in out.ais.values():
        ai.responses = out.responses

    def fake_set(
        session: Session, user: User, connections: dict[int, Any], *_: Any
    ) -> AISet | None:
        if not connections or user.username is None:
            return None
        return AISet(
            main=out.ais[user.username],
            review=out.review.get(user.username),
            review_auto=user.username in out.review,
            review_scope="niveau",
        )

    # Vraies connexions, vrais accords et vraies limites ; seul l'appel au fournisseur est faux.
    monkeypatch.setattr(pool, "build_set", fake_set)
    monkeypatch.setattr("app.ai.routes.build_set", fake_set)
    return out


def new_course(w: World, format_: str = "parcours") -> dict[str, Any]:
    w.responses.extend(PLAN)
    sent = w["timothe"].post("/api/courses", json={"topic": "électricité", "format": format_})
    assert sent.status_code == 201, sent.text
    course = w["timothe"].get(f"/api/courses/{sent.json()['id']}").json()
    assert course["status"] == "ready", course["error"]
    w.reset()
    return course  # type: ignore[no-any-return]


def join(
    w: World, course_id: int, name: str = "lea", *, lends: bool = True, limit: float | None = None
) -> None:
    sent = w["timothe"].post(f"/api/courses/{course_id}/authors", json={"username": name})
    assert sent.status_code == 201, sent.text
    body = {"lends": lends, "limit_usd": limit}
    done = w[name].post(f"/api/author-invitations/{course_id}/accept", json=body)
    assert done.status_code == 200, done.text
    assert done.json()["role"] == "author"


def steps(course: dict[str, Any], *kinds: str) -> list[int]:
    return [
        le["id"]
        for m in course["levels"][0]["modules"]
        for le in m["lessons"]
        if le["kind"] in (kinds or ("lesson",))
    ]


def write(w: World, name: str, lesson_id: int, content: Any = LEVEL_CONTENT[1]) -> dict[str, Any]:
    w.responses.append(content)
    sent = w[name].post(f"/api/lessons/{lesson_id}/generate")
    assert sent.status_code in (200, 202), sent.text
    return w[name].get(f"/api/lessons/{lesson_id}").json()  # type: ignore[no-any-return]


def authors(w: World, course_id: int, name: str = "timothe") -> dict[str, Any]:
    sent = w[name].get(f"/api/courses/{course_id}/authors")
    assert sent.status_code == 200, sent.text
    return sent.json()  # type: ignore[no-any-return]


def spend(factory: sessionmaker[Session], w: World, course_id: int, name: str, usd: float) -> None:
    with factory() as s:
        s.add(
            AIUsage(
                user_id=w.id("timothe"),
                paid_by_id=w.id(name),
                context_kind="course",
                context_id=course_id,
                provider_kind="openai",
                connection="clé",
                model="gpt-6.2-sol",
                purpose="lesson",
                input_tokens=1,
                output_tokens=1,
                cost_usd=usd,
                cost_source="price",
            )
        )
        s.commit()


# --- Invitations et droits ------------------------------------------------------------------


def test_invitation_gives_nothing_until_accepted(world: World) -> None:
    connect(world["timothe"])
    course = new_course(world)
    url = f"/api/courses/{course['id']}"
    assert world["lea"].get(url).status_code == 404

    invite = f"{url}/authors"
    assert world["timothe"].post(invite, json={"username": "LÉA"}).status_code == 201
    assert world["timothe"].post(invite, json={"username": "lea"}).status_code == 409
    assert world["timothe"].post(invite, json={"username": "timothe"}).status_code == 422
    assert world["timothe"].post(invite, json={"username": "personne"}).status_code == 404

    assert world["lea"].get(url).status_code == 404  # invitée, pas encore auteure
    [item] = world["lea"].get("/api/author-invitations").json()
    assert (item["title"], item["creator"], item["levels"]) == (course["title"], "timothe", 1)
    assert world["max"].get("/api/author-invitations").json() == []
    accept = f"/api/author-invitations/{course['id']}/accept"
    assert world["max"].post(accept, json={"lends": False}).status_code == 404

    # Prêter son IA sans en avoir : refusé, et l'invitation reste en attente.
    assert world["lea"].post(accept, json={"lends": True}).status_code == 409
    assert world["lea"].get(url).status_code == 404
    assert world["lea"].post(accept, json={"lends": False}).json()["role"] == "author"
    assert world["lea"].post(accept, json={"lends": False}).status_code == 404
    assert [c["id"] for c in world["lea"].get("/api/courses").json()] == [course["id"]]


def test_declined_invitation_disappears(world: World) -> None:
    course = new_course_without_key(world)
    world["timothe"].post(f"/api/courses/{course}/authors", json={"username": "lea"})
    assert world["lea"].post(f"/api/author-invitations/{course}/decline").status_code == 204
    assert world["lea"].get("/api/author-invitations").json() == []
    assert len(authors(world, course)["authors"]) == 1


def new_course_without_key(w: World) -> int:
    conn = connect(w["timothe"])
    course = new_course(w)
    w["timothe"].delete(f"/api/settings/connections/{conn}")
    return int(course["id"])


def test_only_authors_write_and_only_the_creator_manages(world: World) -> None:
    connect(world["timothe"])
    connect(world["lea"])
    course = new_course(world)
    url = f"/api/courses/{course['id']}"
    join(world, course["id"])
    lesson = steps(course)[0]

    # Un lecteur ne voit pas les auteurs et ne fait rien écrire.
    world["timothe"].post(f"{url}/sharing/accounts", json={"email": "max@example.com"})
    assert world["max"].get(url).json()["role"] == "reader"
    assert world["max"].get(f"{url}/authors").status_code == 403
    assert world["max"].post(f"{url}/authors/ahead", json={}).status_code == 403
    assert world["max"].put(f"{url}/authors/me", json={"lends": True}).status_code == 403
    assert world["max"].post(f"/api/lessons/{lesson}/generate").status_code == 403
    lea, tim = world.id("lea"), world.id("timothe")
    assert world["max"].delete(f"{url}/authors/{lea}").status_code == 403

    # La co-auteure écrit, mais n'invite pas, ne partage pas et ne supprime pas.
    assert write(world, "lea", lesson)["blocks"]
    assert world["lea"].post(f"{url}/authors", json={"username": "max"}).status_code == 403
    assert world["lea"].get(f"{url}/sharing").status_code == 403
    assert world["lea"].delete(url).status_code == 403
    assert world["lea"].delete(f"{url}/authors/{tim}").status_code == 403
    # Elle n'apparaît pas dans la liste des lecteurs du panneau « Partager ».
    readers = world["timothe"].get(f"{url}/sharing").json()["readers"]
    assert [r["email"] for r in readers] == ["max@example.com"]


def test_leaving_keeps_reading_and_stops_the_ai(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    connect(world["timothe"])
    connect(world["lea"])
    course = new_course(world)
    join(world, course["id"])
    url = f"/api/courses/{course['id']}"
    assert world["lea"].delete(f"{url}/authors/{world.id('lea')}").status_code == 204
    assert world["lea"].get(url).json()["role"] == "reader"
    assert world["lea"].post(f"/api/lessons/{steps(course)[0]}/generate").status_code == 403
    for lesson in steps(course)[:2]:
        write(world, "timothe", lesson)
    assert world.calls() == {"timothe": 2}

    assert world["timothe"].delete(url).status_code == 204
    with session_factory() as s:  # accords et tours effacés avec le cours
        assert s.query(AIGrant).count() == s.query(AITurn).count() == 0


@pytest.mark.parametrize("by", ["creator", "author"])
def test_losing_the_course_also_stops_the_ai(
    world: World, session_factory: sessionmaker[Session], by: str
) -> None:
    """Retiré comme un lecteur, ou parti par « Retirer de mes cours » : plus rien ne reste."""
    connect(world["timothe"])
    connect(world["lea"])
    course = new_course(world)
    join(world, course["id"])
    url = f"/api/courses/{course['id']}"
    if by == "creator":
        sent = world["timothe"].delete(f"{url}/sharing/readers/{world.id('lea')}")
        assert sent.status_code == 200
    else:
        assert world["lea"].delete(f"{url}/follow").status_code == 204
    assert world["lea"].get(url).status_code == 404
    assert [a["username"] for a in authors(world, course["id"])["authors"]] == ["timothe"]
    with session_factory() as s:
        assert [g.user_id for g in s.query(AIGrant)] == [world.id("timothe")]
    for lesson in steps(course)[:2]:
        write(world, "timothe", lesson)
    assert world.calls() == {"timothe": 2}


# --- Tour des IA ----------------------------------------------------------------------------


@pytest.mark.parametrize("opener", ["timothe", "lea"])
def test_ais_alternate_whoever_opens_the_lessons(world: World, opener: str) -> None:
    connect(world["timothe"])
    connect(world["lea"])
    course = new_course(world)
    join(world, course["id"])
    assert authors(world, course["id"])["turns"] == [world.id("timothe")]  # le plan
    writers = [write(world, opener, le)["written_by"] for le in steps(course)]
    assert writers == ["lea", "timothe", "lea"]
    view = authors(world, course["id"], "lea")
    assert [a["lessons"] for a in view["authors"]] == [1, 2]
    assert view["next_author_id"] == world.id("timothe")


def test_whole_level_is_shared_equally(world: World) -> None:
    connect(world["timothe"])
    connect(world["lea"])
    course = new_course(world)
    join(world, course["id"])
    world.responses.extend(LEVEL_CONTENT)
    level = course["levels"][0]["id"]
    sent = world["timothe"].post(f"/api/courses/{course['id']}/levels/{level}/generate")
    assert sent.status_code == 202
    done = world["timothe"].get(f"/api/courses/{course['id']}").json()
    assert done["lessons_generated"] == done["lessons_total"] == 7
    assert world.calls() == {"timothe": 3, "lea": 4}  # et le plan pour Timothe


def test_claude_subscription_only_serves_its_owner(world: World) -> None:
    connect(world["timothe"], "claude_subscription", "claude-sonnet-5-5")
    connect(world["lea"])
    course = new_course(world)
    join(world, course["id"])
    first, second, third = steps(course)
    # Léa ouvre deux leçons : jamais avec l'abonnement de Timothe.
    assert write(world, "lea", first)["written_by"] == "lea"
    assert write(world, "lea", second)["written_by"] == "lea"
    assert authors(world, course["id"], "lea")["next_author_id"] == world.id("lea")
    # Timothe ouvre la suivante : son abonnement a du retard, il la prend.
    assert authors(world, course["id"])["next_author_id"] == world.id("timothe")
    assert write(world, "timothe", third)["written_by"] == "timothe"


def test_limit_reached_hands_over_then_blocks(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    connect(world["timothe"], "claude_subscription", "claude-sonnet-5-5")
    connect(world["lea"])
    course = new_course(world)
    join(world, course["id"], limit=2)
    spend(session_factory, world, course["id"], "lea", 2.0)
    [_, lea] = authors(world, course["id"])["authors"]
    assert (lea["limit_reached"], lea["ready"], lea["spent_usd"]) == (True, False, 2.0)
    first, second, _ = steps(course)
    assert write(world, "timothe", first)["written_by"] == "timothe"

    # Léa ouvre : sa limite est atteinte, et l'abonnement de Timothe ne peut pas servir.
    world["lea"].post(f"/api/lessons/{second}/generate")
    lesson = world["lea"].get(f"/api/lessons/{second}").json()
    assert lesson["blocks"] is None and "Aucune IA des auteurs" in lesson["generation_error"]

    raised = world["lea"].put(
        f"/api/courses/{course['id']}/authors/me", json={"lends": True, "limit_usd": 5}
    )
    assert raised.json()["next_author_id"] == world.id("lea")
    assert write(world, "lea", second)["written_by"] == "lea"


def test_failed_ai_gives_its_turn_back(world: World) -> None:
    connect(world["timothe"])
    connect(world["lea"])
    course = new_course(world)
    join(world, course["id"])
    world.ais["lea"].responses = []  # l'IA de Léa est en panne
    before = authors(world, course["id"])["turns"]
    assert write(world, "lea", steps(course)[0])["written_by"] == "timothe"
    assert authors(world, course["id"])["turns"] == [*before, world.id("timothe")]


def test_coauthor_without_ai_uses_the_shared_one(world: World) -> None:
    connect(world["timothe"])
    course = new_course(world)
    join(world, course["id"], lends=False)
    assert write(world, "lea", steps(course)[0])["written_by"] == "timothe"
    # Plus personne ne prête : retour à l'IA de celui qui ouvre, et Léa n'en a pas.
    world["timothe"].put(f"/api/courses/{course['id']}/authors/me", json={"lends": False})
    assert world["lea"].post(f"/api/lessons/{steps(course)[1]}/generate").status_code == 503


def test_level_review_and_fixes_stay_with_each_writer(world: World) -> None:
    connect(world["timothe"])
    connect(world["lea"])
    course = new_course(world)
    join(world, course["id"])
    lesson = write(world, "timothe", steps(course)[0])
    assert lesson["written_by"] == "lea"
    world.review = {"lea": FakeProvider([REVIEW_OK]), "timothe": FakeProvider([REVIEW_OK])}
    sent = world["timothe"].post(f"/api/lessons/{lesson['id']}/review")
    assert sent.status_code == 202, sent.text
    assert len(world.review["lea"].prompts) == 1 and not world.review["timothe"].prompts


# --- Leçons écrites d'avance -----------------------------------------------------------------


def test_write_my_next_lessons_ahead(world: World) -> None:
    connect(world["timothe"], "claude_subscription", "claude-sonnet-5-5")
    connect(world["lea"])
    course = new_course(world)
    join(world, course["id"])
    url = f"/api/courses/{course['id']}/authors/ahead"
    assert authors(world, course["id"])["ahead"] == 5  # 3 leçons et 2 tests, pas l'examen
    world.responses.extend([LEVEL_CONTENT[1], LEVEL_CONTENT[2], LEVEL_CONTENT[3]])
    assert world["timothe"].post(url, json={"count": 3}).status_code == 202
    assert world.calls() == {"timothe": 3}
    # Léa les trouve prêtes, puis son IA rattrape, même quand Timothe ouvre.
    ready = steps(world["lea"].get(f"/api/courses/{course['id']}").json(), "lesson", "test")
    assert world["lea"].get(f"/api/lessons/{ready[0]}").json()["written_by"] == "timothe"
    assert write(world, "timothe", ready[3])["written_by"] == "lea"

    # Sans prêter son IA, on ne prend pas d'avance.
    world["lea"].put(f"/api/courses/{course['id']}/authors/me", json={"lends": False})
    assert world["lea"].post(url, json={}).status_code == 409
    assert world["timothe"].post(url, json={"count": 9}).status_code == 422


def test_ahead_stops_at_the_first_error_and_frees_the_lessons(world: World) -> None:
    connect(world["timothe"])
    course = new_course(world)
    join(world, course["id"], lends=False)
    url = f"/api/courses/{course['id']}"
    world.responses.append(LEVEL_CONTENT[1])
    assert world["timothe"].post(f"{url}/authors/ahead", json={"count": 3}).status_code == 202
    after = world["timothe"].get(url).json()
    states = [
        (le["generated"], le["generating"], bool(le["generation_error"]))
        for m in after["levels"][0]["modules"]
        for le in m["lessons"]
        if le["kind"] in ("lesson", "test")
    ]
    assert states[:3] == [(True, False, False), (False, False, True), (False, False, False)]


# --- Révision ---------------------------------------------------------------------------------


def test_revision_sessions_alternate_and_keep_their_ai(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    connect(world["timothe"])
    connect(world["lea"])
    course = new_course(world)
    join(world, course["id"])
    url = f"/api/courses/{course['id']}/coach"
    sessions = []
    for expected in ("lea", None, "lea"):
        world.responses.append(_step())
        sent = world["timothe"].post(url, json={})
        assert sent.status_code == 201, sent.text
        sessions.append(sent.json()["session"]["id"])
        assert sent.json()["session"]["ai_by"] == expected
    world.reset()
    world.responses.append(_step("Suite."))
    turn = {"message": "continue"}
    assert world["timothe"].post(f"/api/coach/{sessions[0]}/turns", json=turn).status_code == 200
    assert world.calls() == {"lea": 1}  # la même IA du début à la fin
    assert world["lea"].get(f"/api/coach/{sessions[0]}").status_code == 404  # séance privée

    # Léa retire son IA : la séance continue avec celle de Timothe.
    world["lea"].put(f"/api/courses/{course['id']}/authors/me", json={"lends": False})
    world.reset()
    world.responses.append(_step("Fin."))
    assert world["timothe"].post(f"/api/coach/{sessions[0]}/turns", json=turn).status_code == 200
    assert world.calls() == {"timothe": 1}
    with session_factory() as s:
        coach = s.get(CoachSession, sessions[0])
        assert coach is not None and coach.ai_payer_id == world.id("timothe")


def test_failed_session_gives_the_turn_back(world: World) -> None:
    connect(world["timothe"])
    connect(world["lea"])
    course = new_course(world)
    join(world, course["id"])
    world.ais["lea"].responses = []
    world.responses.append(_step())
    sent = world["lea"].post(f"/api/courses/{course['id']}/coach", json={})
    assert sent.status_code == 201, sent.text
    assert sent.json()["session"]["ai_by"] == "timothe"
    assert authors(world, course["id"])["turns"] == [world.id("timothe")] * 2
    assert len(world["lea"].get(f"/api/courses/{course['id']}/coach").json()) == 1


def test_course_without_coauthor_is_unchanged(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    connect(world["timothe"])
    course = new_course(world)
    lesson = write(world, "timothe", steps(course)[0])
    assert lesson["written_by"] is None
    with session_factory() as s:
        assert s.query(AITurn).count() == 0
        stored = s.get(Lesson, lesson["id"])
        assert stored is not None and stored.written_by_id == world.id("timothe")


def test_each_author_adds_documents_without_losing_the_others(world: World) -> None:
    connect(world["timothe"])
    connect(world["lea"])

    def upload(name: str) -> int:
        files = {"file": (f"{name}.txt", f"Notes de {name}. ".encode() * 30, "text/plain")}
        sent = world[name].post("/api/documents", files=files)
        assert sent.status_code == 201, sent.text
        return int(sent.json()["id"])

    mine, hers, other = upload("timothe"), upload("lea"), upload("max")
    world.responses.extend(CHAPTERS)
    body = {"topic": "électricité", "format": "cours", "document_ids": [mine]}
    course = world["timothe"].post("/api/courses", json=body).json()
    join(world, course["id"])
    url = f"/api/courses/{course['id']}/documents"
    kept = world["lea"].put(url, json={"document_ids": [mine, hers]})
    assert kept.status_code == 200, kept.text
    assert sorted(d["id"] for d in kept.json()["documents"]) == sorted([mine, hers])
    assert world["lea"].put(url, json={"document_ids": [mine, other]}).status_code == 404


def test_course_given_to_the_claude_app_stays_solo(world: World) -> None:
    owner = world.clients["timothe"]
    connect(owner)
    course_id = new_course(world)["id"]
    path = f"/api/courses/{course_id}"
    # Un cours confié à l'app Claude ne prend pas de co-auteur.
    assert owner.put(f"{path}/claude", json={"claude_app": True}).status_code == 200
    r = owner.post(f"{path}/authors", json={"username": "lea"})
    assert (r.status_code, "app Claude" in r.json()["detail"]) == (409, True)
    assert owner.post(f"{path}/authors/ahead", json={"count": 1}).status_code == 409
    # Un cours qui a déjà une invitation ne passe pas à l'app Claude.
    assert owner.put(f"{path}/claude", json={"claude_app": False}).status_code == 200
    assert owner.post(f"{path}/authors", json={"username": "lea"}).status_code == 201
    r = owner.put(f"{path}/claude", json={"claude_app": True})
    assert (r.status_code, "co-auteurs" in r.json()["detail"]) == (409, True)


def test_readers_never_spend_the_ai_lent_by_the_authors(world: World) -> None:
    for name in ("timothe", "lea"):
        connect(world[name])
    course_id = new_course(world)["id"]
    join(world, course_id)
    url = f"/api/courses/{course_id}/coach"
    world.responses.append(_step())
    started = world["lea"].post(url, json={}).json()["session"]
    assert started["ai_by"] is None  # son tour : sa propre IA
    world.responses.append(_step())
    started = world["lea"].post(url, json={}).json()["session"]
    assert started["ai_by"] == "timothe"

    # Retirée des auteurs, Léa finit sa séance avec sa propre IA.
    left = world["lea"].delete(f"/api/courses/{course_id}/authors/{world.id('lea')}")
    assert left.status_code == 204
    world.reset()
    world.responses.append(_step("Suite."))
    turn = {"message": "continue"}
    sent = world["lea"].post(f"/api/coach/{started['id']}/turns", json=turn)
    assert sent.json()["session"]["ai_by"] is None
    assert world.calls() == {"lea": 1}
    # Simple lectrice, ses nouvelles séances n'emploient plus jamais l'IA des auteurs.
    for _ in range(2):
        world.responses.append(_step())
        sent = world["lea"].post(url, json={})
        assert sent.json()["session"]["ai_by"] is None
    assert world.calls() == {"lea": 3}
