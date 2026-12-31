"""Questions qui font deviner la même chose (CUL-27) : quasi identiques, une seule est gardée ;
sous une autre forme, gardées mais jamais dans la même partie."""

import asyncio
import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.base import AIError
from app.culture import rules, service, twins
from app.culture.generate import VerifiedQuestion
from app.culture.routes import CultureAI, culture_ai
from app.main import app
from app.models import TriviaDaily, TriviaQuestion, TriviaReview, User
from tests.test_culture import CultureFake, _question, batch

# Les quatre questions vues par Timothe dans une seule partie (2026-12-31).
TOUR = "Vénus met plus de temps à faire un tour sur elle-même qu'à faire le tour du Soleil."
FOIS = "Vénus met plus de temps à tourner une fois sur elle-même qu'à faire le tour du Soleil."
COURT = "Vénus met plus de temps à tourner sur elle-même qu'à faire le tour du Soleil."
QCM = (
    "Quelle planète met plus de temps à tourner une fois sur elle-même qu'à faire le tour du "
    "Soleil ?"
)
PLANETS = ["Mercure", "Mars", "Vénus", "Neptune"]


def _row(question: str, choices: list[str] | None = None, right: int = 0, **more: Any) -> Any:
    """Question de la banque, vrai ou faux (vraie) sans `choices`."""
    values: dict[str, Any] = {
        "theme": "sciences",
        "subject": "",
        "subject_key": "",
        "difficulty": 2,
        "kind": "qcm" if choices else "vrai_faux",
        "question": question,
        "choices": choices or ["Vrai", "Faux"],
        "correct_index": right,
        "explanation": "Vénus tourne sur elle-même en 243 jours, contre 225 pour son orbite.",
        "fingerprint": question[:64],
        "checked": True,
        "served": 0,
        "status": "active",
        "tags": [],
        "fact": "",
        **more,
    }
    return TriviaQuestion(**values)


def _venus() -> list[Any]:
    return [
        _row(TOUR),
        _row(FOIS, fingerprint="b"),
        _row(QCM, PLANETS, 2),
        _row(COURT, difficulty=3, fingerprint="d"),
    ]


def _new(question: str, **more: Any) -> VerifiedQuestion:
    return VerifiedQuestion.model_validate(
        {
            "theme": "sciences",
            "difficulty": 1,
            "kind": "vrai_faux",
            "question": question,
            "choices": ["Vrai", "Faux"],
            "correct_index": 0,
            "explanation": "Une explication assez longue pour être valide.",
            "topic": "Les planètes",
            **more,
        }
    )


@pytest.fixture
def ai(client: TestClient) -> Iterator[CultureFake]:
    provider = CultureFake()
    app.dependency_overrides[culture_ai] = lambda: CultureAI(provider, None)
    yield provider


@pytest.fixture
def session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    with session_factory() as s:
        yield s


def _fill(session: Session, count: int, first: int = 50_000) -> None:
    """Des questions sans rapport entre elles."""
    for n in range(first, first + count):
        q = _question(n, "sciences", 1 + n % 3)
        session.add(_row(**{**q, "right": q.pop("correct_index")}, fingerprint=str(n)))
    session.commit()


def _venus_count(quiz: dict[str, Any]) -> int:
    return sum("tour du Soleil" in q["question"] for q in quiz["questions"])


# --- Ressemblance, sans IA ------------------------------------------------------------------


def test_the_four_venus_questions_are_the_same_fact() -> None:
    rows = _venus()
    assert twins.apart(rows) == rows[:1]
    assert twins.identical(rows[0], rows[1]) and twins.identical(rows[1], rows[3])
    # Autre forme : pareille à deviner, mais pas un double.
    assert twins.alike(rows[0], rows[2]) and not twins.identical(rows[0], rows[2])


@pytest.mark.parametrize(
    ("one", "two"),
    [
        (_row(TOUR), _row(TOUR.replace("Vénus", "Mercure"), right=1)),
        (
            _row("Quelle est la capitale du Canada ?", ["Ottawa", "Toronto", "a", "b"]),
            _row("Quelle est la capitale de l'Australie ?", ["Canberra", "Sydney", "a", "b"]),
        ),
        (
            _row("Qui a gagné la Coupe du monde de football en 1998 ?", ["La France", "a"]),
            _row("Qui a gagné la Coupe du monde de football en 2018 ?", ["La France", "a"]),
        ),
        (
            _row("Quel est le plus grand os du corps humain ?", ["Le fémur", "a"]),
            _row("Quel est le plus petit os du corps humain ?", ["L'étrier", "a"]),
        ),
        (_row(TOUR), _row("Vénus est la planète la plus chaude du système solaire.")),
    ],
)
def test_different_facts_stay_apart(one: Any, two: Any) -> None:
    assert not twins.alike(one, two)


def test_same_fact_asked_backwards() -> None:
    capital = _row("Quelle est la capitale du Canada ?", ["Ottawa", "Toronto", "a", "b"])
    country = _row("De quel pays Ottawa est-elle la capitale ?", ["Le Canada", "a", "b", "c"])
    assert twins.alike(capital, country) and not twins.identical(capital, country)


# --- Entrée dans la banque ------------------------------------------------------------------


def test_only_questions_sharing_a_tag_are_shown_to_the_ai(session: Session) -> None:
    session.add_all(
        [
            _row(TOUR, tags=["vénus", "rotation"], difficulty=3),
            _row("Le jour dure 243 jours sur cette planète.", tags=["Rotations", "durée"]),
            _row("Le poulpe a trois cœurs.", tags=["poulpe"]),
        ]
    )
    session.commit()
    ai = CultureFake()
    ai.twins = [{"pairs": [{"number": 1, "same_as": 3, "identical": True}]}]
    new = [
        _new("Sur Vénus, une journée est plus longue qu'une année.", tags=["rotation"]),
        _new("Jupiter est la plus grosse planète.", tags=["jupiter"]),
    ]
    kept = asyncio.run(twins.only_new(session, ai, new))
    assert [q.question for q in kept] == [new[1].question]
    [prompt] = ai.twin_prompts
    assert TOUR in prompt and "243 jours" in prompt and "poulpe" not in prompt
    assert "- 1 avec 3, 4" in prompt or "- 1 avec 4, 3" in prompt


def test_no_neighbour_no_call(session: Session) -> None:
    session.add(_row("Le poulpe a trois cœurs.", tags=["poulpe"]))
    session.commit()
    ai = CultureFake()
    assert len(asyncio.run(twins.only_new(session, ai, [_new(TOUR, tags=["vénus"])]))) == 1
    assert ai.twin_prompts == []


def test_same_fact_in_another_form_is_kept_and_linked(session: Session) -> None:
    old = _row("Sur Vénus, un jour dure plus qu'une année.", tags=["vénus"])
    session.add(old)
    session.commit()
    ai = CultureFake()
    # Même marquée identique, une autre forme n'est pas un double.
    ai.twins = [{"pairs": [{"number": 1, "same_as": 2, "identical": True}]}]
    qcm = _new(QCM, kind="qcm", choices=PLANETS, correct_index=2, tags=["vénus"])
    assert asyncio.run(twins.only_new(session, ai, [qcm])) == [qcm]
    session.refresh(old)
    assert qcm.fact and qcm.fact == old.fact
    assert not twins.alike(old, qcm) and twins.apart([old, qcm]) == [old]


def test_twins_inside_one_batch_and_joined_groups(session: Session) -> None:
    a = _row("Fait A.", tags=["vénus"], fact="a")
    b = _row("Fait B.", tags=["vénus"], fact="b")
    session.add_all([a, b])
    session.commit()
    ai = CultureFake()
    ai.twins = [
        {
            "pairs": [
                {"number": 1, "same_as": 2, "identical": True},
                {"number": 1, "same_as": 3},
                {"number": 1, "same_as": 4},
                {"number": 1, "same_as": 99, "identical": True},
            ]
        }
    ]
    new = [_new(TOUR, tags=["vénus"]), _new(FOIS, tags=["vénus"])]
    assert asyncio.run(twins.only_new(session, ai, new)) == new[:1]
    session.refresh(a)
    session.refresh(b)
    assert a.fact == b.fact == new[0].fact != ""


def test_old_questions_get_tags(session: Session) -> None:
    old = _row(TOUR)
    session.add(old)
    session.commit()
    ai = CultureFake()
    ai.twins = [{"tags": [{"number": 2, "tags": ["Vénus", "rotation", "vénus"]}]}]
    asyncio.run(twins.only_new(session, ai, [_new(COURT)]))
    assert "[sans tags]" in ai.twin_prompts[0]
    session.refresh(old)
    assert old.tags == ["vénus", "rotation"]


def test_words_decide_when_the_ai_fails(session: Session) -> None:
    old = _row(TOUR)
    session.add(old)
    session.commit()
    ai = CultureFake()
    ai.twins = [AIError("panne")]
    qcm = _new(QCM, kind="qcm", choices=PLANETS, correct_index=2)
    assert asyncio.run(twins.only_new(session, ai, [_new(COURT), qcm])) == [qcm]
    session.refresh(old)
    assert not qcm.compared  # à comparer plus tard (CUL-31)
    assert qcm.fact == old.fact != ""


def test_batch_written_for_a_quiz_is_compared(
    client: TestClient, ai: CultureFake, session: Session
) -> None:
    written = batch("sciences")
    true_false = [q for q in written["questions"] if q["kind"] == "vrai_faux"]
    texts = (TOUR, COURT, "Affirmation fausse numéro 1 sur autre chose")
    for q, text in zip(true_false, texts, strict=True):
        q |= {"question": text, "correct_index": int("fausse" in text)}
    first, second = (written["questions"].index(q) + 1 for q in true_false[:2])
    ai.responses = [written]
    ai.tags = lambda question: ["vénus"] if "Vénus" in question else ["autre " + question]
    ai.twins = [{"pairs": [{"number": second, "same_as": first, "identical": True}]}]
    response = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "sciences"})
    assert response.status_code == 201, response.text
    stored = session.scalars(
        select(TriviaQuestion).where(TriviaQuestion.question.contains("Soleil"))
    )
    assert [(q.question, q.tags, q.compared) for q in stored] == [(TOUR, ["vénus"], True)]


# --- Parties --------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["theme", "mix", "daily"])
def test_never_twice_in_the_same_quiz(client: TestClient, session: Session, kind: str) -> None:
    """Questions déjà en banque, sans tags, de difficultés différentes."""
    session.add_all(_venus())
    _fill(session, 9)
    body = {"kind": kind, "theme": "sciences"} if kind == "theme" else {"kind": kind}
    response = client.post("/api/culture/quizzes", json=body)
    assert response.status_code == 201, response.text
    assert len(response.json()["questions"]) == 10
    assert _venus_count(response.json()) == 1


def test_never_twice_with_questions_of_a_wider_subject(
    client: TestClient, session: Session
) -> None:
    rows = _venus()
    for q in rows[1:]:
        q.subject, q.subject_key, q.difficulty = "Vénus", "venus", 1
    session.add_all(rows)
    _fill(session, 9)
    response = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "sciences"})
    assert response.status_code == 201, response.text
    assert _venus_count(response.json()) <= 1


def test_another_batch_is_written_rather_than_a_repeat(
    client: TestClient, ai: CultureFake, session: Session
) -> None:
    session.add_all(_venus())
    _fill(session, 8)  # 12 questions, mais 9 faits seulement
    ai.responses = [batch("sciences")]
    response = client.post("/api/culture/quizzes", json={"kind": "theme", "theme": "sciences"})
    assert response.status_code == 201, response.text
    assert len(ai.prompts) == 1 and _venus_count(response.json()) <= 1


def test_revision_keeps_the_repeat_for_next_time(
    client: TestClient, session: Session, ai: CultureFake
) -> None:
    rows = _venus()
    session.add_all(rows)
    session.flush()
    user = session.scalars(select(User)).one()
    for q in rows:
        session.add(TriviaReview(user_id=user.id, question_id=q.id, due="2020-01-01"))
    session.commit()
    quiz = client.post("/api/culture/quizzes", json={"kind": "review"}).json()
    assert len(quiz["questions"]) == 1


def test_editor_cannot_put_the_same_fact_twice(client: TestClient, session: Session) -> None:
    rows = _venus()
    session.add_all(rows)
    session.commit()
    day = client.get("/api/culture/editor").json()["day"]
    first = client.post(
        "/api/culture/editor/daily/questions", json={"day": day, "question_ids": [rows[0].id]}
    )
    assert first.status_code in (200, 204), first.text
    again = client.post(
        "/api/culture/editor/daily/questions", json={"day": day, "question_ids": [rows[2].id]}
    )
    assert again.status_code == 409 and "déjà deviner" in again.json()["detail"]
    session.expire_all()
    assert session.scalars(select(TriviaDaily)).one().question_ids == [rows[0].id]


DRAFT = {
    "theme": "sciences",
    "difficulty": 2,
    "kind": "vrai_faux",
    "choices": ["Vrai", "Faux"],
    "correct_index": 0,
    "explanation": "Vénus tourne sur elle-même en 243 jours, contre 225 pour son orbite.",
}


def _save(client: TestClient, question: str, **body: Any) -> dict[str, Any]:
    draft = {**DRAFT, "question": question}
    sent = client.post("/api/culture/editor/save", json={"draft": draft, **body})
    assert sent.status_code == 202, sent.text
    for _ in range(400):
        job: dict[str, Any] = client.get("/api/culture/editor").json()["job"]
        if job["status"] != "running":
            return job
        time.sleep(0.01)
    raise AssertionError("le travail ne finit pas")


def test_editor_saves_a_question_only_once(client: TestClient, ai: CultureFake) -> None:
    ai.twins = [{"pairs": [{"number": 1, "same_as": 2, "identical": True}]}]
    with client:
        assert _save(client, TOUR)["status"] == "done"
        job = _save(client, COURT)
    assert job["status"] == "failed" and TOUR in job["error"]


def test_editing_only_the_explanation_keeps_the_link(
    client: TestClient, ai: CultureFake, session: Session
) -> None:
    row = _row(TOUR, fact="venus", tags=["vénus"], fingerprint=rules.fingerprint(TOUR))
    session.add_all([row, _row(QCM, PLANETS, 2, fact="venus")])
    session.commit()
    with client:
        assert _save(client, TOUR, edits=row.id)["status"] == "done"
        session.refresh(row)
        assert (row.fact, row.tags) == ("venus", ["vénus"])
        assert row.explanation == DRAFT["explanation"] and ai.twin_prompts == []
        # Un autre fait : l'ancien lien ne vaut plus.
        assert _save(client, "Le poulpe a trois cœurs.", edits=row.id)["status"] == "done"
    session.refresh(row)
    assert row.fact == ""


# --- Questions d'avant ----------------------------------------------------------------------


def test_old_doubles_are_set_aside_not_deleted(session: Session) -> None:
    rows = _venus()
    rows[1].served = 7
    session.add_all(rows)
    session.commit()
    assert twins.set_aside(session) == 2
    # La plus jouée reste ; le QCM aussi, sous une autre forme.
    assert [q.status for q in rows] == ["double", "active", "active", "double"]
    # Remise en service par l'administrateur : elle le reste.
    rows[0].status = "active"
    session.commit()
    assert twins.set_aside(session) == 0
    assert service.active_only(session, [rows[0].id]) == [rows[0].id]


def test_question_put_back_by_the_admin_stays(client: TestClient, session: Session) -> None:
    """Même si elle est quasi identique à deux questions qui ne le sont pas entre elles."""
    common = "Le vieux moulin blanc tourne grâce au vent venu"
    rows = [
        _row(f"{common} nord froid."),
        _row(f"{common} colline verte."),
        _row(f"{common}."),
    ]
    rows[0].served, rows[1].served = 9, 8
    session.add_all(rows)
    session.commit()
    assert not twins.identical(rows[0], rows[1])
    assert twins.identical(rows[2], rows[0]) and twins.identical(rows[2], rows[1])
    assert twins.set_aside(session) == 1 and rows[2].status == "double"
    sent = client.post(f"/api/admin/questions/{rows[2].id}", json={"keep": True})
    assert sent.status_code == 204, sent.text
    session.refresh(rows[2])
    assert rows[2].status == "active"
    assert twins.set_aside(session) == 0
