"""Sujets populaires de la culture G (CUL-16)."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.culture import popular, rules
from app.culture.routes import CultureAI, culture_ai
from app.culture.themes import THEME_BY_CODE
from app.learning import service as learning
from app.main import app
from app.models import TriviaQuestion, TriviaQuiz

Factory = sessionmaker[Session]


def _bank(factory: Factory, subject: str, count: int = 10, status: str = "active") -> None:
    with factory() as s:
        for i in range(count):
            s.add(
                TriviaQuestion(
                    theme="nature",
                    subject=subject,
                    subject_key=rules.normalize(subject),
                    difficulty=1,
                    kind="qcm",
                    question=f"{subject} {i} ?",
                    choices=["A", "B", "C", "D"],
                    correct_index=2,
                    explanation="C.",
                    fingerprint=f"{subject}-{i}",
                    status=status,
                    checked=True,
                )
            )
        s.commit()


def _played(
    factory: Factory,
    user_id: int,
    subject: str,
    days_ago: int = 0,
    kind: str = "subject",
    finished: bool = True,
) -> None:
    with factory() as s:
        day = learning.today_of(s, user_id) - timedelta(days=days_ago)
        s.add(
            TriviaQuiz(
                user_id=user_id,
                kind=kind,
                subject=subject,
                day=day.isoformat(),
                question_ids=[],
                finished_at=datetime.now(UTC) if finished else None,
            )
        )
        s.commit()


def _names(items: list[dict[str, Any]]) -> list[str]:
    return [i["subject"] for i in items]


@pytest.fixture
def with_ai() -> None:
    app.dependency_overrides[culture_ai] = lambda: CultureAI(object(), None)  # type: ignore[arg-type]


@pytest.fixture
def users(client: TestClient, new_client: Callable[[str], TestClient]) -> tuple[int, int, int]:
    others = [new_client("b@example.com"), new_client("c@example.com")]
    a, b, c = (x.get("/api/auth/me").json()["id"] for x in (client, *others))
    return a, b, c


def test_rank_counts_accounts_before_games() -> None:
    plays = [
        ("Les volcans", 1, 1),
        ("les Volcans !", 2, 1),
        ("Le jazz", 1, 5),
        ("Le jazz", 2, 1),
        ("Les échecs", 1, 1),
        ("Les échecs", 2, 1),
        ("Les échecs", 3, 1),
        ("Mon secret", 1, 50),
    ]
    # « Mon secret », joué 50 fois par un seul compte, n'apparaît pas.
    assert popular.rank(plays) == ["les echecs", "le jazz", "les volcans"]


def test_ideas_change_with_the_day_and_have_a_known_theme() -> None:
    assert popular.ideas_of("2026-12-30") == popular.ideas_of("2026-12-30")
    assert popular.ideas_of("2026-12-30") != popular.ideas_of("2026-12-31")
    assert {theme for _, theme in popular.IDEAS} == set(THEME_BY_CODE)


def test_day_then_month(
    client: TestClient, users: tuple[int, int, int], session_factory: Factory, with_ai: None
) -> None:
    a, b, c = users
    for subject in ("Les volcans", "Le jazz", "Les échecs", "Les ponts", "Les chats"):
        _bank(session_factory, subject)
    # Aujourd'hui, l'un seul, l'autre dans un salon.
    _played(session_factory, a, "Les volcans")
    _played(session_factory, b, "les volcans", kind="room")
    # Ce mois-ci, par trois comptes.
    for uid in (a, b, c):
        _played(session_factory, uid, "Le jazz", days_ago=29)
    # Trop vieux, un seul compte, pas fini.
    _played(session_factory, a, "Les échecs", days_ago=30)
    _played(session_factory, b, "Les échecs", days_ago=30)
    _played(session_factory, c, "Les ponts")
    _played(session_factory, a, "Les chats")
    _played(session_factory, b, "Les chats", finished=False)

    data = client.get("/api/culture").json()["popular"]
    assert _names(data["today"]) == ["Les volcans"]
    # « Les volcans » compte aussi dans le mois, mais n'est pas répété.
    assert _names(data["month"]) == ["Le jazz"]
    assert len(data["ideas"]) == popular.FILL - 2
    assert not {"Les volcans", "Le jazz"} & set(_names(data["ideas"]))
    # Rien ne dit combien de comptes ont joué, ni lesquels.
    assert set(data["today"][0]) == {"subject", "theme", "questions", "unseen"}


def test_removed_questions_are_not_popular(
    client: TestClient, users: tuple[int, int, int], session_factory: Factory, with_ai: None
) -> None:
    _bank(session_factory, "Les ponts", status="hidden")
    for uid in users[:2]:
        _played(session_factory, uid, "Les ponts")
    data = client.get("/api/culture").json()["popular"]
    assert data["today"] == data["month"] == []


def test_without_ai_only_playable_subjects(
    client: TestClient, users: tuple[int, int, int], session_factory: Factory
) -> None:
    app.dependency_overrides[culture_ai] = lambda: CultureAI(None, None)
    assert client.get("/api/culture").json()["popular"] == {"today": [], "month": [], "ideas": []}
    _bank(session_factory, "Les volcans")
    assert _names(client.get("/api/culture").json()["popular"]["ideas"]) == ["Les volcans"]


def test_ready_subjects_need_two_accounts_or_be_mine(
    client: TestClient,
    new_client: Callable[[str], TestClient],
    session_factory: Factory,
    with_ai: None,
) -> None:
    other = new_client("b@example.com")
    a, b = (x.get("/api/auth/me").json()["id"] for x in (client, other))
    for subject in ("Mon village", "Les ponts", "Les volcans", "Les chats"):
        _bank(session_factory, subject)
    with session_factory() as s:  # questions écrites pour A, qui n'a pas encore joué
        for q in s.scalars(select(TriviaQuestion).where(TriviaQuestion.subject == "Les chats")):
            q.created_by = a
        s.commit()
    _played(session_factory, a, "Mon village", days_ago=90, finished=False)
    for uid in (a, b):
        _played(session_factory, uid, "Les ponts", days_ago=90)

    def ready(who: TestClient) -> set[str]:
        return set(_names(who.get("/api/culture").json()["subjects"]))

    # « Les volcans » : idée choisie d'avance, montrée à tous.
    assert ready(client) == {"Mon village", "Les ponts", "Les volcans", "Les chats"}
    assert ready(other) == {"Les ponts", "Les volcans"}
