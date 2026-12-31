"""Suggestion acceptée → la partie concernée de la leçon est mise à jour (PRF-08)."""

import copy
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.courses.jobs import jobs as course_jobs
from app.models import Lesson, Suggestion, Workshop
from app.profile.apply import BlockChange, edited
from app.profile.jobs import jobs
from tests.conftest import LESSON, FakeProvider
from tests.test_profile import _lesson, _review

NEW_PLOT = {**LESSON["blocks"][1], "title": "Loi d'Ohm en relief"}  # type: ignore[dict-item]
TEXT = {"type": "text", "markdown": "Une phrase de plus."}


@pytest.fixture
def db_session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    with session_factory() as session:
        yield session


def _edits(*changes: tuple[str, int, Any], summary: str = "Le graphique a changé.") -> Any:
    return {
        "changes": [{"action": a, "block": b, "content": c} for a, b, c in changes],
        "summary": summary,
    }


def _send(client: TestClient, lesson_id: int, text: str = "Un vrai relief") -> dict[str, Any]:
    body = {"kind": "content", "text": text, "lesson_id": lesson_id}
    response = client.post("/api/suggestions", json=body)
    assert response.status_code == 202, response.text
    found: dict[str, Any] = client.get(f"/api/suggestions?lesson_id={lesson_id}").json()[0]
    return found


def _get(client: TestClient, lesson_id: int) -> dict[str, Any]:
    found: dict[str, Any] = client.get(f"/api/lessons/{lesson_id}").json()
    return found


def test_accepted_suggestion_changes_only_the_targeted_block(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    lesson_id = _lesson(client, fake_provider)
    before = _get(client, lesson_id)["blocks"]
    fake_provider.responses += [_review("accepted"), _edits(("replace", 2, NEW_PLOT))]
    done = _send(client, lesson_id)
    assert (done["apply_status"], done["apply_note"]) == ("applied", "Le graphique a changé.")
    lesson = _get(client, lesson_id)
    assert lesson["blocks"][1]["title"] == "Loi d'Ohm en relief"
    assert [lesson["blocks"][0], lesson["blocks"][2]] == [before[0], before[2]]
    assert lesson["updating"] is False and lesson["generating"] is False
    assert lesson["updated"] is False  # une retouche, pas une nouvelle leçon à refaire
    prompt = fake_provider.prompts[-1]
    assert "« Un vrai relief »" in prompt and '[2] {"type": "function_plot"' in prompt
    # Déjà appliquée : pas deux fois.
    assert client.post(f"/api/suggestions/{done['id']}/apply").status_code == 409


def test_partial_is_applied_and_rejected_is_not(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    lesson_id = _lesson(client, fake_provider)
    fake_provider.responses += [_review("partial"), _edits(("insert_after", 1, TEXT))]
    assert _send(client, lesson_id)["apply_status"] == "applied"
    assert "acceptée EN PARTIE" in fake_provider.prompts[-1]
    assert len(_get(client, lesson_id)["blocks"]) == 4
    fake_provider.responses.append(_review("rejected"))
    refused = _send(client, lesson_id)
    assert refused["apply_status"] is None and refused["can_apply"] is False
    assert client.post(f"/api/suggestions/{refused['id']}/apply").status_code == 409


def test_block_type_invented_by_gemini_is_corrected(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    """Comme pour une leçon entière (AIP-18) : « markdown » est un bloc « text »."""
    lesson_id = _lesson(client, fake_provider)
    named = {**TEXT, "type": "markdown"}
    fake_provider.responses += [_review("accepted"), _edits(("insert_after", 1, named))]
    assert _send(client, lesson_id)["apply_status"] == "applied"
    assert _get(client, lesson_id)["blocks"][1]["type"] == "text"


def test_nothing_to_change_says_so(client: TestClient, fake_provider: FakeProvider) -> None:
    lesson_id = _lesson(client, fake_provider)
    fake_provider.responses += [_review("accepted"), _edits(summary="C'est déjà dit au début.")]
    done = _send(client, lesson_id)
    assert (done["apply_status"], done["apply_note"]) == ("unchanged", "C'est déjà dit au début.")


def test_failed_update_keeps_the_lesson_and_can_be_retried(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    lesson_id = _lesson(client, fake_provider)
    before = _get(client, lesson_id)["blocks"]
    # Changements invalides deux fois : bloc inexistant, puis leçon trop courte.
    fake_provider.responses += [
        _review("accepted"),
        _edits(("delete", 9, None)),
        _edits(("delete", 1, None)),
    ]
    failed = _send(client, lesson_id)
    assert failed["status"] == "accepted" and failed["apply_status"] == "failed"
    assert "le bloc 9 n'existe pas" in fake_provider.prompts[-1]
    assert _get(client, lesson_id)["blocks"] == before and failed["can_apply"] is True
    fake_provider.responses.append(_edits(("replace", 2, NEW_PLOT)))
    assert client.post(f"/api/suggestions/{failed['id']}/apply").status_code == 202
    assert client.get("/api/suggestions").json()[0]["apply_status"] == "applied"


def test_suggestion_accepted_before_this_feature_can_be_applied(
    client: TestClient, fake_provider: FakeProvider, db_session: Session
) -> None:
    lesson_id = _lesson(client, fake_provider)
    fake_provider.responses.append(_review("accepted"))
    old = db_session.get(Suggestion, _send(client, lesson_id)["id"])
    assert old is not None
    old.apply_status = old.apply_note = None
    db_session.commit()
    assert client.get("/api/suggestions").json()[0]["can_apply"] is True
    fake_provider.responses.append(_edits(("replace", 2, NEW_PLOT)))
    client.post(f"/api/suggestions/{old.id}/apply")
    assert _get(client, lesson_id)["blocks"][1]["title"] == "Loi d'Ohm en relief"


def test_running_update_is_shown_then_interrupted_after_a_restart(
    client: TestClient, fake_provider: FakeProvider, db_session: Session
) -> None:
    lesson_id = _lesson(client, fake_provider)
    fake_provider.responses.append(_review("accepted"))
    found = db_session.get(Suggestion, _send(client, lesson_id)["id"])
    assert found is not None
    found.apply_status, found.apply_note = "running", None
    db_session.commit()
    jobs.reviews.add(found.id)
    try:
        lesson = _get(client, lesson_id)
        assert lesson["updating"] is True and lesson["blocks"] is not None  # reste lisible
        assert client.post(f"/api/suggestions/{found.id}/apply").status_code == 409
    finally:
        jobs.reviews.discard(found.id)
    after = client.get("/api/suggestions").json()[0]
    assert after["apply_status"] == "failed" and "Interrompu" in after["apply_note"]
    assert _get(client, lesson_id)["updating"] is False


def test_reader_suggestion_never_changes_the_lesson(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    lesson_id = _lesson(client, fake_provider)
    before = _get(client, lesson_id)["blocks"]
    course_id = _get(client, lesson_id)["course_id"]
    token = client.post(f"/api/courses/{course_id}/sharing/link").json()["link_token"]
    reader = new_client("ami@example.com")
    reader.post(f"/api/shared/{token}")
    fake_provider.responses.append(_review("accepted"))
    calls = len(fake_provider.prompts)
    sent = _send(reader, lesson_id)
    assert sent["status"] == "accepted" and len(fake_provider.prompts) == calls + 1
    assert sent["apply_status"] is None and sent["can_apply"] is False
    assert reader.post(f"/api/suggestions/{sent['id']}/apply").status_code == 409
    assert client.post(f"/api/suggestions/{sent['id']}/apply").status_code == 404
    assert _get(client, lesson_id)["blocks"] == before


def test_public_course_is_not_changed(
    client: TestClient, fake_provider: FakeProvider, db_session: Session
) -> None:
    lesson_id = _lesson(client, fake_provider)
    lesson = db_session.get(Lesson, lesson_id)
    assert lesson is not None
    lesson.module.course.visibility = "public"
    db_session.commit()
    fake_provider.responses.append(_review("accepted"))
    assert _send(client, lesson_id)["can_apply"] is False


def test_adapted_version_of_the_author_is_updated_too(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    lesson_id = _lesson(client, fake_provider)
    adapted = copy.deepcopy(LESSON)
    adapted["blocks"][0]["markdown"] = "Version à moi."  # type: ignore[index]
    fake_provider.responses.append(adapted)
    client.post(f"/api/lessons/{lesson_id}/adapt", json={"request": ""})
    change = _edits(("replace", 2, NEW_PLOT))
    fake_provider.responses += [_review("accepted"), change, change]
    _send(client, lesson_id)
    lesson = _get(client, lesson_id)
    mine = lesson["adaptation"]["blocks"]
    assert mine[0]["markdown"] == "Version à moi."
    assert mine[1]["title"] == lesson["blocks"][1]["title"] == "Loi d'Ohm en relief"


def test_adapted_version_that_cannot_follow_is_said(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    lesson_id = _lesson(client, fake_provider)
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{lesson_id}/adapt", json={"request": ""})
    # Plus de réponse pour la version adaptée : la leçon, elle, est bien mise à jour.
    fake_provider.responses += [_review("accepted"), _edits(("replace", 2, NEW_PLOT))]
    done = _send(client, lesson_id)
    assert done["apply_status"] == "applied"
    assert done["apply_note"].startswith("Le graphique a changé. Ta version adaptée n'a pas pu")
    assert _get(client, lesson_id)["blocks"][1]["title"] == "Loi d'Ohm en relief"


def test_failure_after_the_verdict_does_not_leave_an_update_running(
    client: TestClient, fake_provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    lesson_id = _lesson(client, fake_provider)

    def broken(*_: Any, **__: Any) -> None:
        raise RuntimeError("base indisponible")

    monkeypatch.setattr("app.profile.service.add_note", broken)
    fake_provider.responses.append(_review("accepted", "Une note."))
    done = _send(client, lesson_id)
    assert done["status"] == "failed" and done["apply_status"] is None


def test_a_suggestion_is_claimed_once() -> None:
    try:
        assert jobs.claim(987) is True
        assert jobs.claim(987) is False
    finally:
        jobs.reviews.discard(987)


def test_review_and_workshops_follow_the_moved_blocks(
    client: TestClient, fake_provider: FakeProvider, db_session: Session
) -> None:
    lesson_id = _lesson(client, fake_provider)
    lesson = db_session.get(Lesson, lesson_id)
    assert lesson is not None
    user_id = lesson.module.course.user_id
    lesson.review = {
        "verdict": "a_ameliorer",
        "issues": [
            {"severity": "mineur", "block": b, "problem": "p", "fix": "f"} for b in (1, 2, 3, None)
        ],
    }
    db_session.add_all(
        Workshop(
            lesson_id=lesson_id, user_id=user_id, block_index=i, reason="r", estimate={}, steps=[]
        )
        for i in (0, 1, 2)
    )
    db_session.commit()
    fake_provider.responses += [
        _review("accepted"),
        _edits(("insert_after", 0, TEXT), ("replace", 2, NEW_PLOT)),
    ]
    assert _send(client, lesson_id)["apply_status"] == "applied"
    issues = _get(client, lesson_id)["review"]["issues"]
    assert [i["block"] for i in issues] == [2, None, 4, None]
    db_session.expire_all()
    indexes = [w.block_index for w in db_session.query(Workshop).order_by(Workshop.id)]
    assert indexes == [1, 3]
    assert len(course_jobs.locks) == 0


def test_edits_use_the_original_numbers() -> None:
    blocks = [{"type": "text", "markdown": str(i)} for i in range(1, 4)]
    changes = [
        BlockChange.model_validate({"action": a, "block": b, "content": c})
        for a, b, c in (
            ("delete", 1, None),
            ("insert_after", 1, {"type": "text", "markdown": "a"}),
            ("insert_after", 3, {"type": "text", "markdown": "b"}),
            ("replace", 3, {"type": "text", "markdown": "c"}),
        )
    ]
    result, origins = edited(blocks, changes)
    assert [b["markdown"] for b in result] == ["a", "2", "c", "b"]
    assert origins == [None, 1, None, None]
    with pytest.raises(ValueError, match="deux fois"):
        edited(blocks, [changes[0], changes[0]])
    with pytest.raises(ValueError, match="nouveau bloc"):
        BlockChange.model_validate({"action": "replace", "block": 1, "content": None})
