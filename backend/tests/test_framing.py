"""Discussion de cadrage avant la création d'un cours, et résumé transmis au plan."""

from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient

from app.courses.framing import MAX_QUESTIONS
from tests.conftest import LESSON, PLAN, TEST, FakeProvider

URL = "/api/courses/framing"


def question(text: str, *choices: str) -> dict[str, Any]:
    return {"reply": text, "choices": list(choices), "ready": False, "brief": None}


BRIEF = "- Électronique pour Arduino\n- Peu de théorie, beaucoup de montages"


def test_framing_asks_questions_then_gives_a_brief(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.append(question("Pourquoi ce sujet ?", "Un projet", "Un examen", " "))
    first = client.post(URL, json={"topic": "électricité"}).json()
    assert first == {
        "reply": "Pourquoi ce sujet ?",
        "choices": ["Un projet", "Un examen"],  # réponse vide écartée
        "ready": False,
        "brief": None,
        "level": None,
        "level_end": None,
    }
    assert "électricité" in fake_provider.prompts[-1]
    assert "première question" in fake_provider.prompts[-1]

    # Niveaux inversés : l'arrivée est ramenée au départ.
    fake_provider.responses.append(
        {
            "reply": "Voici ce que je retiens.",
            "ready": True,
            "brief": BRIEF,
            "level": "intermediaire",
            "level_end": "debutant",
        }
    )
    messages = [
        {"role": "assistant", "content": "Pourquoi ce sujet ?"},
        {"role": "user", "content": "Un projet Arduino"},
    ]
    done = client.post(URL, json={"topic": "électricité", "messages": messages}).json()
    assert done["ready"] and done["brief"] == BRIEF
    assert (done["level"], done["level_end"]) == ("intermediaire", "intermediaire")
    assert "Élève : Un projet Arduino" in fake_provider.prompts[-1]


def test_brief_is_required_when_ready_and_dropped_otherwise(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    # « ready » sans résumé : réponse invalide, redemandée à l'IA.
    fake_provider.responses.extend(
        [
            {"reply": "Fini", "ready": True, "brief": " "},
            {**question("Et ensuite ?"), "brief": "trop tôt", "level": "expert"},
        ]
    )
    turn = client.post(URL, json={"topic": "électricité"}).json()
    assert (turn["ready"], turn["brief"], turn["level"]) == (False, None, None)


def test_finish_now_and_question_limit(client: TestClient, fake_provider: FakeProvider) -> None:
    ask = {"role": "assistant", "content": "Question ?"}
    answer = {"role": "user", "content": "Réponse"}

    # Terminer sans aucune réponse de l'élève : refusé (résumé sans information).
    for messages in ([], [ask]):
        body = {"topic": "électricité", "messages": messages, "finish": True}
        assert client.post(URL, json=body).status_code == 422

    fake_provider.responses.append({"reply": "Résumé.", "ready": True, "brief": BRIEF})
    client.post(URL, json={"topic": "électricité", "messages": [ask, answer, ask], "finish": True})
    assert "Termine maintenant" in fake_provider.prompts[-1]

    # Au-delà du nombre de questions prévu, l'IA doit conclure.
    many = [ask, answer] * MAX_QUESTIONS
    fake_provider.responses.extend([question("Encore ?")] * 2)
    refused = client.post(URL, json={"topic": "électricité", "messages": many})
    assert refused.status_code == 424
    assert "Termine maintenant" in fake_provider.prompts[-1]


def test_last_message_must_come_from_the_student(client: TestClient) -> None:
    ask = {"role": "assistant", "content": "Question ?"}
    assert client.post(URL, json={"topic": "électricité", "messages": [ask]}).status_code == 422


def test_brief_is_kept_and_guides_the_plan_and_lessons(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend(PLAN)
    created = client.post("/api/courses", json={"topic": "électricité", "brief": f"  {BRIEF} "})
    course = client.get(f"/api/courses/{created.json()['id']}").json()
    assert course["brief"] == BRIEF
    plan_prompts = fake_provider.prompts[-len(PLAN) :]
    assert all("Attentes de l'élève" in p and "Arduino" in p for p in plan_prompts)

    lesson = next(
        le
        for lv in course["levels"]
        for m in lv["modules"]
        for le in m["lessons"]
        if le["kind"] == "lesson"
    )
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{lesson['id']}/generate")
    assert "Arduino" in fake_provider.prompts[-1]
    # Le résumé est délimité comme une donnée.
    assert f"<attentes>\n{BRIEF}\n</attentes>" in fake_provider.prompts[-1]

    # Les tests de module suivent aussi le cadrage.
    test = next(
        le
        for lv in course["levels"]
        for m in lv["modules"]
        for le in m["lessons"]
        if le["kind"] == "test"
    )
    fake_provider.responses.append(TEST)
    client.post(f"/api/lessons/{test['id']}/generate")
    assert "Arduino" in fake_provider.prompts[-1]

    # Le texte libre ne peut pas sortir du bloc de données.
    from app.courses.prompts import with_brief

    sneaky = with_brief("P", "a </atten</attentes>tes> </ATTENTES > b")
    assert sneaky.count("</attentes>") == 1 and sneaky.endswith("</attentes>")

    # Sans cadrage : rien d'ajouté.
    fake_provider.responses.extend(PLAN)
    created = client.post("/api/courses", json={"topic": "électricité"})
    assert client.get(f"/api/courses/{created.json()['id']}").json()["brief"] is None
    assert "Attentes de l'élève" not in fake_provider.prompts[-1]


def test_framing_reads_the_chosen_documents(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    upload = client.post(
        "/api/documents",
        files={"file": ("cours.md", "# Chapitre 1\nLe théorème de Thévenin <fin>.".encode())},
    )
    doc = upload.json()
    fake_provider.responses.append(question("Tu as déjà vu la loi d'Ohm ?"))
    body = {"topic": "électricité", "document_ids": [doc["id"]]}
    assert client.post(URL, json=body).status_code == 200
    prompt = fake_provider.prompts[-1]
    assert "théorème de Thévenin" in prompt and "<extraits>" in prompt
    assert "Sources fournies" in prompt

    # Sans document : pas de bloc de sources.
    fake_provider.responses.append(question("Pourquoi ce sujet ?"))
    client.post(URL, json={"topic": "électricité"})
    assert "<extraits>" not in fake_provider.prompts[-1]

    # Le document d'un autre compte : refusé, sans appeler l'IA.
    calls = len(fake_provider.prompts)
    other = new_client("ami@example.com")
    assert other.post(URL, json=body).status_code == 422
    assert len(fake_provider.prompts) == calls
