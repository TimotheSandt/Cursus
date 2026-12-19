from collections.abc import Callable

from fastapi.testclient import TestClient

from tests.conftest import LESSON, PLAN, FakeProvider


def _course_with_doc(client: TestClient, fake: FakeProvider) -> dict:  # type: ignore[type-arg]
    doc = client.post(
        "/api/documents",
        files={"file": ("ohm.txt", "La résistance se mesure en ohms avec un ohmmètre.".encode())},
    ).json()
    fake.responses.extend(PLAN)
    created = client.post(
        "/api/courses", json={"topic": "électricité", "document_ids": [doc["id"]]}
    ).json()
    return client.get(f"/api/courses/{created['id']}").json()  # type: ignore[no-any-return]


def test_chat_uses_lesson_and_documents_and_returns_cited_sources(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course_with_doc(client, fake_provider)
    lesson_id = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{lesson_id}/generate")

    fake_provider.responses.append({"answer": "En ohms, voir [S1].", "used_sources": [1, 7]})
    response = client.post(
        "/api/chat",
        json={
            "lesson_id": lesson_id,
            "messages": [
                {"role": "user", "content": "Bonjour"},
                {"role": "assistant", "content": "Bonjour !"},
                {"role": "user", "content": "Comment mesure-t-on une résistance ?"},
            ],
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["answer"] == "En ohms, voir [S1]."
    assert [s["filename"] for s in body["sources"]] == ["ohm.txt"]  # [S7] inexistant ignoré
    prompt = fake_provider.prompts[-1]
    assert "Leçon en cours : Le courant" in prompt
    assert "QCM : Unité de la résistance ? (réponse : Ohm)" in prompt
    assert "[S1] ohm.txt" in prompt
    assert "Tuteur : Bonjour !" in prompt


def test_chat_without_context(client: TestClient, fake_provider: FakeProvider) -> None:
    fake_provider.responses.append({"answer": "42", "used_sources": []})
    response = client.post("/api/chat", json={"messages": [{"role": "user", "content": "?"}]})
    assert response.json() == {"answer": "42", "sources": [], "papers": []}


def test_chat_validation(client: TestClient) -> None:
    last_is_assistant = {"messages": [{"role": "assistant", "content": "x"}]}
    assert client.post("/api/chat", json=last_is_assistant).status_code == 422
    unknown_lesson = {"lesson_id": 99, "messages": [{"role": "user", "content": "x"}]}
    assert client.post("/api/chat", json=unknown_lesson).status_code == 404
    assert client.post("/api/chat", json={"messages": []}).status_code == 422


def test_course_discussion_is_kept_apart_from_the_global_assistant(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _course_with_doc(client, fake_provider)
    fake_provider.responses.append({"answer": "En ohms.", "used_sources": []})
    question = {"role": "user", "content": "Unité de la résistance ?"}
    sent = client.post("/api/chat", json={"course_id": course["id"], "messages": [question]})
    assert sent.status_code == 200, sent.text

    history = client.get(f"/api/assistant?course_id={course['id']}").json()
    assert [(m["role"], m["content"]) for m in history] == [
        ("user", "Unité de la résistance ?"),
        ("assistant", "En ohms."),
    ]
    assert client.get("/api/assistant").json() == []  # discussion globale à part

    # Un autre compte ne voit ni n'efface la discussion de ce cours.
    other = new_client("ami@example.com")
    assert other.get(f"/api/assistant?course_id={course['id']}").status_code == 404
    assert other.delete(f"/api/assistant?course_id={course['id']}").status_code == 404
    assert len(client.get(f"/api/assistant?course_id={course['id']}").json()) == 2

    # Effacer la discussion du cours ne touche pas la discussion globale.
    fake_provider.responses.append({"answer": "Salut", "remember": []})
    client.post("/api/assistant", json={"content": "Bonjour"})
    assert client.delete(f"/api/assistant?course_id={course['id']}").status_code == 204
    assert client.get(f"/api/assistant?course_id={course['id']}").json() == []
    assert len(client.get("/api/assistant").json()) == 2
