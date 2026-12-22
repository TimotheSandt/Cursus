"""Partage d'un cours par copie (SHR-04) : accord du receveur, copie à lui, mise à jour des
seuls documents ajoutés ou retirés à chaque nouveau partage."""

from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models import CoachSession, CourseLevel, Lesson, Module
from tests.conftest import CHAPTER_PLAN, PLAN, FakeProvider
from tests.test_course_format import _chapter, _create_chapters


def _upload(client: TestClient, name: str) -> int:
    response = client.post(
        "/api/documents", files={"file": (name, f"# {name}\n\nDu texte sur {name}.".encode())}
    )
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


def _docs(client: TestClient, course_id: int) -> list[str]:
    return sorted(
        d["filename"] for d in client.get(f"/api/courses/{course_id}").json()["documents"]
    )


def _cours(client: TestClient, fake: FakeProvider, *docs: str) -> dict[str, Any]:
    course = _create_chapters(client, fake, "Le cercle chromatique", "Les contrastes")
    ids = [_upload(client, d) for d in docs]
    put = client.put(f"/api/courses/{course['id']}/documents", json={"document_ids": ids})
    assert put.status_code == 200, put.text
    return course


def _the_offer(other: TestClient) -> dict[str, Any]:
    offers = other.get("/api/offers").json()
    assert len(offers) == 1, offers
    return offers[0]  # type: ignore[no-any-return]


def test_a_cours_is_shared_as_a_copy_once_the_receiver_accepts(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _cours(client, fake_provider, "a.md")
    other = new_client("ami@example.com")
    shared = client.post(
        f"/api/courses/{course['id']}/sharing/accounts", json={"email": "ami@example.com"}
    ).json()
    assert shared["by_copy"] is True
    assert shared["readers"] == [
        {"id": 2, "email": "ami@example.com", "via": "account", "state": "pending"}
    ]
    # Rien tant qu'il n'a pas accepté : ni le cours d'origine, ni de copie.
    assert other.get(f"/api/courses/{course['id']}").status_code == 404
    assert other.get("/api/courses").json() == []

    offer = _the_offer(other)
    assert offer["title"] == course["title"] and offer["copy_id"] is None
    assert offer["author_email"] == "eleve@example.com" and offer["documents"] == 1
    copy = other.post(f"/api/offers/{offer['id']}/accept").json()
    assert copy["id"] != course["id"] and copy["role"] == "owner"
    assert [lv["title"] for lv in copy["levels"]] == [lv["title"] for lv in course["levels"]]
    assert _docs(other, copy["id"]) == ["a.md"]
    assert other.get("/api/offers").json() == []
    # L'original n'a pas bougé ; la copie est à lui, l'auteur n'y a pas accès.
    assert client.get(f"/api/courses/{copy['id']}").status_code == 404
    state = client.get(f"/api/courses/{course['id']}/sharing").json()["readers"][0]["state"]
    assert state == "accepted"
    # Déjà répondu : plus rien à accepter.
    assert other.post(f"/api/offers/{offer['id']}/accept").status_code == 404


def test_resharing_adds_and_removes_only_the_changed_documents(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _cours(client, fake_provider, "a.md", "b.md")
    other = new_client("ami@example.com")
    client.post(f"/api/courses/{course['id']}/sharing/accounts", json={"email": "ami@example.com"})
    copy = other.post(f"/api/offers/{_the_offer(other)['id']}/accept").json()

    # Le receveur change sa copie : il ajoute son document et retire « b ».
    mine = _upload(other, "mien.md")
    a_copy = next(d["id"] for d in copy["documents"] if d["filename"] == "a.md")
    other.put(f"/api/courses/{copy['id']}/documents", json={"document_ids": [a_copy, mine]})

    # L'auteur retire « a », ajoute « c », puis repartage.
    own = {
        d["filename"]: d["id"]
        for d in client.get(f"/api/courses/{course['id']}").json()["documents"]
    }
    c = _upload(client, "c.md")
    client.put(f"/api/courses/{course['id']}/documents", json={"document_ids": [own["b.md"], c]})
    assert client.post(f"/api/courses/{course['id']}/sharing/reshare").json() == {"receivers": 1}

    # Chaque partage attend son accord : la copie ne change pas avant.
    assert _docs(other, copy["id"]) == ["a.md", "mien.md"]
    offer = _the_offer(other)
    assert offer["copy_id"] == copy["id"]
    assert offer["added"] == ["c.md"] and offer["removed"] == ["a.md"]
    assert other.post(f"/api/offers/{offer['id']}/accept").json()["id"] == copy["id"]
    # « c » arrive, « a » part ; « b » qu'il avait retiré ne revient pas ; « mien » reste.
    assert _docs(other, copy["id"]) == ["c.md", "mien.md"]
    # La copie de « a », utilisée nulle part ailleurs, est effacée ; « mien » est gardé.
    names = sorted(d["filename"] for d in other.get("/api/documents").json())
    assert names == ["b.md", "c.md", "mien.md"]


def test_each_share_can_be_declined_and_a_link_also_needs_an_answer(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _cours(client, fake_provider, "a.md")
    other = new_client("ami@example.com")
    token = client.post(f"/api/courses/{course['id']}/sharing/link").json()["link_token"]
    opened = other.post(f"/api/shared/{token}").json()
    assert opened["course"] is None
    assert opened["offer"]["via"] == "link" and opened["offer"]["author_email"] is None
    # Rouvrir le lien remplace l'offre en attente au lieu d'en empiler.
    other.post(f"/api/shared/{token}")
    offer = _the_offer(other)
    assert other.post(f"/api/offers/{offer['id']}/decline").status_code == 204
    assert other.get("/api/offers").json() == [] and other.get("/api/courses").json() == []
    # Refusé : le repartage ne le vise pas (il n'a jamais accepté).
    assert client.post(f"/api/courses/{course['id']}/sharing/reshare").json() == {"receivers": 0}
    # L'auteur qui ouvre son propre lien retrouve simplement son cours.
    assert client.post(f"/api/shared/{token}").json()["course"]["id"] == course["id"]
    # Lien coupé : l'offre en attente tombe.
    other.post(f"/api/shared/{token}")
    client.delete(f"/api/courses/{course['id']}/sharing/link")
    assert other.get("/api/offers").json() == []


def test_a_cours_is_never_published(client: TestClient, fake_provider: FakeProvider) -> None:
    course = _cours(client, fake_provider)
    response = client.post(f"/api/courses/{course['id']}/publish")
    assert response.status_code == 422 and "partage" in response.json()["detail"]


def test_only_the_owner_and_the_receiver_act_on_a_share(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _cours(client, fake_provider, "a.md")
    other = new_client("ami@example.com")
    intruder = new_client("intrus@example.com")
    client.post(f"/api/courses/{course['id']}/sharing/accounts", json={"email": "ami@example.com"})
    offer = _the_offer(other)
    assert intruder.get("/api/offers").json() == []
    assert intruder.post(f"/api/offers/{offer['id']}/accept").status_code == 404
    assert intruder.post(f"/api/offers/{offer['id']}/decline").status_code == 404
    assert intruder.post(f"/api/courses/{course['id']}/sharing/reshare").status_code == 404
    assert (
        intruder.put(
            f"/api/courses/{course['id']}/documents", json={"document_ids": []}
        ).status_code
        == 404
    )
    # On ne rattache que ses propres documents.
    theirs = _upload(intruder, "secret.md")
    put = client.put(f"/api/courses/{course['id']}/documents", json={"document_ids": [theirs]})
    assert put.status_code == 404
    # Un parcours ne change pas de documents ni ne se repartage.
    fake_provider.responses.extend(PLAN)
    parcours = client.post("/api/courses", json={"topic": "électricité"}).json()
    assert (
        client.put(
            f"/api/courses/{parcours['id']}/documents", json={"document_ids": []}
        ).status_code
        == 409
    )
    assert client.post(f"/api/courses/{parcours['id']}/sharing/reshare").status_code == 409


def test_a_document_removed_before_acceptance_comes_back_when_re_added(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    course = _cours(client, fake_provider, "a.md", "b.md")
    other = new_client("ami@example.com")
    client.post(f"/api/courses/{course['id']}/sharing/accounts", json={"email": "ami@example.com"})
    own = {
        d["filename"]: d["id"]
        for d in client.get(f"/api/courses/{course['id']}").json()["documents"]
    }
    # L'auteur retire « b » avant que l'ami accepte : il ne le reçoit pas.
    client.put(f"/api/courses/{course['id']}/documents", json={"document_ids": [own["a.md"]]})
    copy = other.post(f"/api/offers/{_the_offer(other)['id']}/accept").json()
    assert _docs(other, copy["id"]) == ["a.md"]
    # Il le remet et repartage : « b » arrive cette fois.
    client.put(f"/api/courses/{course['id']}/documents", json={"document_ids": list(own.values())})
    client.post(f"/api/courses/{course['id']}/sharing/reshare")
    offer = _the_offer(other)
    assert offer["added"] == ["b.md"] and offer["removed"] == []
    other.post(f"/api/offers/{offer['id']}/accept")
    assert _docs(other, copy["id"]) == ["a.md", "b.md"]


SECTION = {
    "title": "Les complémentaires",
    "objectives": ["Reconnaître deux couleurs complémentaires"],
    "lessons": [{"title": "Paires", "summary": "Rouge et vert, bleu et orange."}],
}


def _titles(course: dict[str, Any]) -> list[list[str]]:
    return [
        [lv["title"], *[m["title"] for m in lv["modules"] if m["kind"] == "module"]]
        for lv in course["levels"]
    ]


def test_an_added_document_can_add_a_chapter_or_retouch_the_structure(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _cours(client, fake_provider)
    before = _titles(client.get(f"/api/courses/{course['id']}").json())
    doc = _upload(client, "annales.md")
    fake_provider.responses.extend(
        [
            {
                "new_sections": [{"chapter": 1, "section": SECTION}],
                "renames": [
                    {"chapter": 2, "section": None, "title": "Les contrastes et l'harmonie"}
                ],
                "new_chapters": ["La lumière"],
                "note": "Les annales ajoutent les complémentaires et la lumière.",
            },
            {**_chapter("La lumière"), "part": "approfondi"},
            CHAPTER_PLAN,
        ]
    )
    put = client.put(f"/api/courses/{course['id']}/documents", json={"document_ids": [doc]})
    assert put.status_code == 200, put.text
    assert (
        "annales" in fake_provider.prompts[-3]
        and "Le cercle chromatique" in fake_provider.prompts[-3]
    )
    after = _titles(client.get(f"/api/courses/{course['id']}").json())
    assert after[0] == [*before[0], "Les complémentaires"]  # ajouté à la fin, rien retiré
    assert after[1][0] == "Les contrastes et l'harmonie" and after[1][1:] == before[1][1:]
    assert after[2][0] == "La lumière" and len(after[2]) > 1
    # Le nouveau grand chapitre vient à la suite des autres, écrit en les connaissant.
    assert "Le cercle chromatique" in fake_provider.prompts[-2]
    assert "La lumière" in fake_provider.prompts[-2]

    # Retirer un document ne demande rien à l'IA.
    asked = len(fake_provider.prompts)
    client.put(f"/api/courses/{course['id']}/documents", json={"document_ids": []})
    assert len(fake_provider.prompts) == asked


def test_an_added_document_can_move_and_merge_chapters_without_losing_anything(
    client: TestClient, fake_provider: FakeProvider, session_factory: sessionmaker[Session]
) -> None:
    course = _cours(client, fake_provider)
    shown = client.get(f"/api/courses/{course['id']}").json()
    assert _titles(shown) == [
        ["Le cercle chromatique", "Essentiel", "Détails"],
        ["Les contrastes", "Essentiel", "Détails"],
    ]
    first, second = shown["levels"]
    details_1 = next(m["id"] for m in first["modules"] if m["title"] == "Détails")
    essential_2 = next(m["id"] for m in second["modules"] if m["title"] == "Essentiel")
    me = client.get("/api/auth/me").json()["id"]
    with session_factory() as db:
        lessons = db.scalar(
            select(func.count())
            .select_from(Lesson)
            .join(Module)
            .where(Module.course_id == course["id"])
        )
        moved = CoachSession(
            user_id=me, course_id=course["id"], level_id=first["id"], module_id=details_1
        )
        merged = CoachSession(
            user_id=me, course_id=course["id"], level_id=second["id"], module_id=essential_2
        )
        whole = CoachSession(user_id=me, course_id=course["id"], level_id=first["id"])
        db.add_all([moved, merged, whole])
        db.commit()
        ids = moved.id, merged.id, whole.id

    # Les numéros sont ceux du plan d'avant : le déplacement ne décale pas la fusion.
    fake_provider.responses.append(
        {
            "moves": [{"chapter": 1, "section": 2, "to_chapter": 2}],
            "merges": [{"chapter": 2, "section": 1, "into_chapter": 2, "into_section": 2}],
        }
    )
    doc = _upload(client, "annales.md")
    client.put(f"/api/courses/{course['id']}/documents", json={"document_ids": [doc]})
    assert "1.2 Détails" in fake_provider.prompts[-1]  # le plan numéroté donné à l'IA
    shown = client.get(f"/api/courses/{course['id']}").json()
    assert shown["error"] is None
    assert _titles(shown) == [
        ["Le cercle chromatique", "Essentiel"],
        ["Les contrastes", "Détails", "Détails"],
    ]
    with session_factory() as db:
        assert db.get(CoachSession, ids[0]).level_id == second["id"]  # type: ignore[union-attr]
        kept = db.get(CoachSession, ids[1])
        assert kept is not None and kept.module_id != essential_2 and kept.level_id == second["id"]

    # Un grand chapitre entier fondu dans un autre : il disparaît, tout passe dans l'autre.
    fake_provider.responses.append({"merges": [{"chapter": 1, "into_chapter": 2}]})
    other = _upload(client, "fiche.md")
    client.put(f"/api/courses/{course['id']}/documents", json={"document_ids": [doc, other]})
    shown = client.get(f"/api/courses/{course['id']}").json()
    assert _titles(shown) == [["Les contrastes", "Détails", "Détails", "Essentiel"]]
    with session_factory() as db:
        assert db.get(CoachSession, ids[2]).level_id == second["id"]  # type: ignore[union-attr]
        assert lessons == db.scalar(
            select(func.count())
            .select_from(Lesson)
            .join(Module)
            .where(Module.course_id == course["id"])
        )
        places = db.scalars(select(Module.position).where(Module.level_id == second["id"])).all()
        assert len(set(places)) == len(places)


def test_a_chapter_without_plan_survives_an_added_document(
    client: TestClient, fake_provider: FakeProvider, session_factory: sessionmaker[Session]
) -> None:
    course = _cours(client, fake_provider)
    with session_factory() as db:
        failed = CourseLevel(
            course_id=course["id"], position=9, title="Sans plan", level="avance", status="failed"
        )
        db.add(failed)
        db.commit()
        failed_id = failed.id
    first = client.get(f"/api/courses/{course['id']}").json()["levels"][0]
    # L'IA fond un petit chapitre ailleurs : seul le chapitre vidé ici peut partir.
    fake_provider.responses.append(
        {"merges": [{"chapter": 1, "section": 2, "into_chapter": 2, "into_section": 1}]}
    )
    client.put(
        f"/api/courses/{course['id']}/documents",
        json={"document_ids": [_upload(client, "annales.md")]},
    )
    ids = [lv["id"] for lv in client.get(f"/api/courses/{course['id']}").json()["levels"]]
    assert failed_id in ids and first["id"] in ids


def test_a_failed_new_chapter_is_shown_on_the_course(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _cours(client, fake_provider)
    doc = _upload(client, "annales.md")
    fake_provider.responses.append({"new_chapters": ["La lumière"]})  # puis plus de réponse
    client.put(f"/api/courses/{course['id']}/documents", json={"document_ids": [doc]})
    shown = client.get(f"/api/courses/{course['id']}").json()
    assert shown["error"].startswith("Rangement des documents ajoutés")
    assert "La lumière" not in [lv["title"] for lv in shown["levels"]]


def test_resharing_sends_the_chapters_the_author_added(
    client: TestClient,
    fake_provider: FakeProvider,
    new_client: Callable[[str], TestClient],
    session_factory: sessionmaker[Session],
) -> None:
    course = _cours(client, fake_provider)
    other = new_client("ami@example.com")
    client.post(f"/api/courses/{course['id']}/sharing/accounts", json={"email": "ami@example.com"})
    copy = other.post(f"/api/offers/{_the_offer(other)['id']}/accept").json()
    received = _titles(other.get(f"/api/courses/{copy['id']}").json())
    assert received == _titles(client.get(f"/api/courses/{course['id']}").json())

    # L'auteur ajoute un grand chapitre, et un petit chapitre (avec un document).
    doc = _upload(client, "annales.md")
    second = {**SECTION, "title": "Les analogues"}
    fake_provider.responses.extend(
        [
            {
                "new_sections": [
                    {"chapter": 1, "section": SECTION},
                    {"chapter": 1, "section": second},
                ],
                "new_chapters": ["la lumière"],
            },
            {**_chapter("La lumière"), "part": "approfondi"},
            CHAPTER_PLAN,
        ]
    )
    client.put(f"/api/courses/{course['id']}/documents", json={"document_ids": [doc]})
    # Pas de repartage : rien n'arrive.
    assert other.get("/api/offers").json() == []
    client.post(f"/api/courses/{course['id']}/sharing/reshare")
    offer = _the_offer(other)
    assert offer["new_chapters"] == [
        "Le cercle chromatique › Les complémentaires",
        "Le cercle chromatique › Les analogues",
        "La lumière",
    ]
    assert offer["added"] == ["annales.md"]
    other.post(f"/api/offers/{offer['id']}/accept")
    shown = other.get(f"/api/courses/{copy['id']}").json()
    now, now_ids = _titles(shown), [lv["id"] for lv in shown["levels"]]
    assert now[0] == [*received[0], "Les complémentaires", "Les analogues"]
    with session_factory() as db:  # pas deux fois la même place dans le grand chapitre
        places = db.scalars(select(Module.position).where(Module.level_id == now_ids[0])).all()
    assert len(set(places)) == len(places)
    assert now[-1][0] == "La lumière" and len(now[-1]) > 1
    assert now[1:-1] == received[1:]
    # Un second repartage sans changement n'ajoute rien de plus.
    client.post(f"/api/courses/{course['id']}/sharing/reshare")
    offer = _the_offer(other)
    assert offer["new_chapters"] == [] and offer["added"] == []
    other.post(f"/api/offers/{offer['id']}/accept")
    assert _titles(other.get(f"/api/courses/{copy['id']}").json()) == now
