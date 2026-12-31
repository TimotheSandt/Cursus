"""Défi du lendemain préparé, questions écrites à la main, rôle de rédacteur (CUL-25/26, ADM-10)."""

import time
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.culture import rules
from app.culture.routes import CultureAI, culture_ai
from app.learning import service as learning
from app.main import app
from app.models import TriviaDaily, TriviaQuestion, TriviaSubject
from tests.test_culture import CultureFake, _new, _play, batch

Make = Callable[[str], TestClient]
URL = "/api/culture/editor"
START = datetime(2027, 1, 10, 12, tzinfo=UTC)
DRAFT: dict[str, Any] = {
    "theme": "sciences",
    "difficulty": 2,
    "kind": "qcm",
    "question": "Quel métal est liquide à 20 °C ?",
    "choices": ["Le fer", "Le plomb", "Le mercure", "L'étain"],
    "correct_index": 2,
    "explanation": "Le mercure fond à -39 °C : il est donc liquide à température ambiante.",
}


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[datetime]:
    """Heure du serveur, à avancer dans le test."""
    now = [START]
    monkeypatch.setattr(learning, "now", lambda: now[0])
    return now


@pytest.fixture
def ai(client: TestClient, clock: list[datetime]) -> Iterator[CultureFake]:
    provider = CultureFake()
    app.dependency_overrides[culture_ai] = lambda: CultureAI(provider, None)
    # Garde la même boucle asyncio d'une requête à l'autre, comme le vrai serveur.
    with client:
        yield provider


def _get(client: TestClient) -> dict[str, Any]:
    data: dict[str, Any] = client.get(URL).json()
    return data


def _run(client: TestClient, path: str, **body: Any) -> dict[str, Any]:
    """Lance un travail et attend sa fin."""
    response = client.post(f"{URL}{path}", json=body)
    assert response.status_code == 202, response.text
    for _ in range(400):
        data = _get(client)
        if data["job"]["status"] != "running":
            return data
        time.sleep(0.01)
    raise AssertionError("le travail ne finit pas")


def _bank(client: TestClient, ai: CultureFake, theme: str = "histoire") -> list[int]:
    """Un lot de l'IA dans la banque ; renvoie ses questions."""
    ai.responses.append(batch(theme))
    return [q["id"] for q in _run(client, "/write", theme=theme)["job"]["questions"]]


def _verdict(answer: int, **changes: Any) -> dict[str, Any]:
    v = {"number": 1, "answer": answer, "explained": answer, "clear": True, "keep": True}
    return {"verdicts": [{**v, **changes}]}


# --- Règles pures -------------------------------------------------------------------------


def test_rest_of_the_mix() -> None:
    mix = rules.rising_mix()
    assert rules.rest_of(mix, Counter()) == mix
    assert rules.rest_of(mix, Counter({1: 2, 3: 1})) == {1: 1, 2: 4, 3: 2}
    # 6 faciles déjà choisies : 4 places seulement, prises sur les plus demandées.
    left = rules.rest_of(mix, Counter({1: 6}))
    assert (left[1], sum(left.values())) == (0, 4)


def test_new_question_goes_before_the_harder_ones() -> None:
    levels = {1: 1, 2: 2, 3: 3, 9: 2}
    assert rules.insert_rising([1, 2, 3], levels, 9) == [1, 2, 9, 3]
    assert rules.insert_rising([3, 1], levels, 9) == [9, 3, 1]


# --- Rôle ---------------------------------------------------------------------------------


def test_only_the_admin_and_chosen_accounts_get_in(
    client: TestClient, ai: CultureFake, new_client: Make
) -> None:
    other = new_client("ami@example.com")
    calls: list[tuple[str, str, dict[str, Any] | None]] = [
        ("GET", "", None),
        ("PUT", "/daily", {"day": "2027-01-11", "before": [], "question_ids": []}),
        ("POST", "/daily/questions", {"day": "2027-01-11", "question_ids": [1]}),
        ("POST", "/daily/draw", {"day": "2027-01-11"}),
        ("POST", "/write", {}),
        ("POST", "/assist", {"kind": "fix", "draft": DRAFT}),
        ("POST", "/save", {"draft": DRAFT}),
        ("DELETE", "/job", None),
        ("GET", "/questions", None),
        ("GET", "/categories", None),
    ]
    for method, path, body in calls:
        assert other.request(method, URL + path, json=body).status_code == 403, path
    assert other.get("/api/auth/me").json()["quiz_editor"] is False
    assert client.get("/api/auth/me").json()["quiz_editor"] is True

    rows = client.put("/api/admin/accounts/2", json={"quiz_editor": True}).json()
    assert next(a for a in rows if a["id"] == 2)["quiz_editor"] is True
    assert other.get("/api/auth/me").json()["quiz_editor"] is True
    assert other.get(URL).status_code == 200
    # Le rôle n'ouvre rien d'autre dans l'administration.
    assert other.get("/api/admin/accounts").status_code == 403
    assert other.get("/api/admin/questions").status_code == 403
    # Partage bloqué : ses questions iraient à tout le monde.
    client.put("/api/admin/accounts/2", json={"sharing_blocked": True})
    assert other.get(URL).status_code == 403
    client.put("/api/admin/accounts/2", json={"sharing_blocked": False, "quiz_editor": False})
    assert other.get(URL).status_code == 403


def test_editors_do_not_see_nor_change_each_others_work(
    client: TestClient, ai: CultureFake, new_client: Make
) -> None:
    other = new_client("ami@example.com")
    client.put("/api/admin/accounts/2", json={"quiz_editor": True})
    [mine] = _run(client, "/save", draft=DRAFT)["job"]["questions"]
    assert _get(other)["job"] is None
    assert other.get(f"{URL}/questions?mine=true").json()["total"] == 0
    [seen] = other.get(f"{URL}/questions").json()["questions"]
    assert (seen["id"], seen["editable"]) == (mine["id"], False)
    body = {"draft": DRAFT, "edits": mine["id"]}
    assert other.post(f"{URL}/save", json=body).status_code == 404


# --- Questions écrites à la main ----------------------------------------------------------


def test_handwritten_question_is_checked_then_marked_as_human(
    client: TestClient, ai: CultureFake, session_factory: sessionmaker[Session]
) -> None:
    ids = _bank(client, ai)
    [q] = _run(client, "/save", draft=DRAFT)["job"]["questions"]
    assert q["human"] and "Quel métal" in ai.check_prompts[-1]
    # La vérification ne voit pas la réponse enregistrée.
    assert "bonne réponse" not in ai.check_prompts[-1].casefold()
    assert client.get(f"{URL}/questions?mine=true").json()["total"] == 1
    with session_factory() as s:
        assert s.get_one(TriviaQuestion, q["id"]).checked
        # 9 autres questions en banque : une partie de 10 prend forcément la sienne.
        s.execute(
            update(TriviaQuestion).where(TriviaQuestion.id.in_(ids[9:])).values(status="hidden")
        )
        s.commit()
    app.dependency_overrides[culture_ai] = lambda: CultureAI(None, None)
    quiz = _new(client, kind="mix")
    shown = {x["id"]: x["human"] for x in quiz["questions"]}
    assert shown == {**dict.fromkeys(ids[:9], False), q["id"]: True}


@pytest.mark.parametrize(
    ("verdict", "reason"),
    [
        (_verdict(0), "« Le fer »"),
        (_verdict(2, keep=False, reason="Le gallium fond à 30 °C."), "gallium"),
        (_verdict(2, explained=-1, clear=False), "ne démontre pas"),
    ],
)
def test_refused_question_comes_back_with_the_reason(
    client: TestClient, ai: CultureFake, verdict: dict[str, Any], reason: str
) -> None:
    ai.checks = [verdict]
    job = _run(client, "/save", draft=DRAFT)["job"]
    assert job["status"] == "failed" and reason in job["error"]
    assert job["draft"]["question"] == DRAFT["question"]
    assert client.get(f"{URL}/questions").json()["total"] == 0


@pytest.mark.parametrize(
    "change",
    [
        {"question": "Quoi ?"},
        {"choices": ["Le fer", "", "Le mercure", "L'étain"]},
        {"choices": ["Le fer", "le fer", "Le mercure", "L'étain"]},
        {"explanation": "Voilà."},
        {"choices": ["Le fer", "Le plomb", "Le mercure", "Aucune des réponses"]},
    ],
)
def test_incomplete_question_costs_nothing(
    client: TestClient, ai: CultureFake, change: dict[str, Any]
) -> None:
    response = client.post(f"{URL}/save", json={"draft": {**DRAFT, **change}})
    assert response.status_code == 422 and response.json()["detail"]
    assert ai.check_prompts == []


def test_question_filled_by_the_ai_is_not_human(client: TestClient, ai: CultureFake) -> None:
    written = {
        **DRAFT,
        "question": "Autre énoncé inventé ?",
        "choices": ["Le cuivre", "Le zinc", "Le mercure", "L'or"],
        "topic": "Les métaux",
    }
    ai.responses = [{"questions": [written]}]
    sketch = {**DRAFT, "choices": ["", "", "Le mercure", ""], "explanation": ""}
    draft = _run(client, "/assist", kind="complete", draft=sketch)["job"]["draft"]
    # L'énoncé du rédacteur est gardé ; le reste est rempli.
    assert draft["question"] == DRAFT["question"] and "" not in draft["choices"]
    assert draft["ai_helped"] and draft["choices"][draft["correct_index"]] == "Le mercure"
    [q] = _run(client, "/save", draft=draft)["job"]["questions"]
    assert q["human"] is False and q["topic"] == "Les métaux"


@pytest.mark.parametrize(
    "change",
    [
        {"kind": "vrai_faux", "choices": ["Vrai", "Faux"], "correct_index": 0},
        {"choices": ["Le cuivre", "Le zinc", "Le nickel", "L'or"]},
        {"correct_index": 0},
    ],
    ids=["forme", "choix", "réponse"],
)
def test_ai_cannot_change_what_the_editor_wrote(
    client: TestClient, ai: CultureFake, change: dict[str, Any]
) -> None:
    written = {**DRAFT, "topic": "Les métaux", **change}
    ai.responses = [{"questions": [written]}, {"questions": [written]}]
    sketch = {**DRAFT, "choices": ["", "", "Le mercure", ""], "explanation": ""}
    job = _run(client, "/assist", kind="complete", draft=sketch)["job"]
    assert job["status"] == "failed" and "réessaie" in job["error"]
    assert job["draft"]["kind"] == "qcm" and job["draft"]["choices"] == sketch["choices"]


def test_small_corrections_keep_it_human(client: TestClient, ai: CultureFake) -> None:
    typed = {**DRAFT, "question": "Quel métal es liquide à 20 °C ?"}
    texts = [DRAFT["question"], "Une toute autre explication, sans rapport.", *DRAFT["choices"]]
    ai.responses = [{"texts": texts}]
    draft = _run(client, "/assist", kind="fix", draft=typed)["job"]["draft"]
    assert draft["question"] == DRAFT["question"]
    # Réécrite au lieu d'être corrigée : le texte de l'auteur reste.
    assert draft["explanation"] == DRAFT["explanation"]
    assert not draft["ai_helped"]
    assert _run(client, "/save", draft=draft)["job"]["questions"][0]["human"] is True


def test_correction_never_changes_a_fact(client: TestClient, ai: CultureFake) -> None:
    kept = "Le mercure ne gèle pas à 0 °C, il fond à -39 °C : il est donc liquide chez soi."
    for wrong in (
        kept.replace("39", "38"),
        kept.replace("-39", "39"),
        kept.replace("ne gèle pas", "gèle"),
    ):
        ai.responses = [{"texts": [DRAFT["question"], wrong, *DRAFT["choices"]]}]
        typed = {**DRAFT, "explanation": kept}
        draft = _run(client, "/assist", kind="fix", draft=typed)["job"]["draft"]
        assert draft["explanation"] == kept


def test_editing_a_played_question_makes_a_new_one(
    client: TestClient, ai: CultureFake, session_factory: sessionmaker[Session]
) -> None:
    [q] = _run(client, "/save", draft=DRAFT)["job"]["questions"]
    # Jamais jouée : modifiée sur place.
    easier = {**DRAFT, "choices": ["Le fer", "L'or", "Le mercure", "L'étain"]}
    [same] = _run(client, "/save", draft=easier, edits=q["id"])["job"]["questions"]
    assert (same["id"], same["choices"][1], same["human"]) == (q["id"], "L'or", True)
    with session_factory() as s:
        s.execute(update(TriviaQuestion).values(served=3))
        s.commit()
    # Jouée : même énoncé et autres choix refusé, nouvel énoncé = nouvelle question.
    response = client.post(f"{URL}/save", json={"draft": DRAFT, "edits": q["id"]})
    assert response.status_code == 409 and "déjà été jouée" in response.json()["detail"]
    reworded = {**DRAFT, "question": "Lequel de ces métaux coule à 20 °C ?"}
    [new] = _run(client, "/save", draft=reworded, edits=q["id"])["job"]["questions"]
    assert new["id"] != q["id"] and new["human"]
    # Déjà dans la banque.
    assert client.post(f"{URL}/save", json={"draft": easier}).status_code == 409


def test_editing_an_ai_question_does_not_make_it_human(client: TestClient, ai: CultureFake) -> None:
    ids = _bank(client, ai)
    [q] = _run(client, "/save", draft=DRAFT, edits=ids[0])["job"]["questions"]
    assert (q["id"], q["question"], q["human"]) == (ids[0], DRAFT["question"], False)


# --- Défi du lendemain --------------------------------------------------------------------


def test_prepared_challenge_is_played_the_next_day(
    client: TestClient, ai: CultureFake, new_client: Make, clock: list[datetime]
) -> None:
    ids = _bank(client, ai)
    _bank(client, ai, "nature")
    day = _get(client)["day"]
    assert day == "2027-01-11"
    data = _run(client, "/save", draft=DRAFT, day=day)
    [mine] = data["questions"]
    data = client.post(
        f"{URL}/daily/questions", json={"day": day, "question_ids": [ids[11], ids[0]]}
    ).json()
    # Rangées de la plus facile à la plus difficile.
    assert [q["id"] for q in data["questions"]] == [ids[0], mine["id"], ids[11]]
    # Aujourd'hui : le défi ordinaire.
    player = new_client("ami@example.com")
    assert player.post("/api/culture/quizzes", json={"kind": "daily"}).status_code == 201

    clock[0] += timedelta(days=1)
    quiz = _new(player, kind="daily")
    played = [q["id"] for q in quiz["questions"]]
    assert len(set(played)) == 10 and {ids[0], mine["id"], ids[11]} <= set(played)
    assert [q["difficulty"] for q in quiz["questions"]] == [1] * 3 + [2] * 4 + [3] * 3
    assert [q["human"] for q in quiz["questions"]].count(True) == 1
    assert _play(player, quiz)["result"]["ranking"]["players"] == 1

    # Qui l'a préparé joue les mêmes questions, hors classement.
    theirs = _new(client, kind="daily")
    assert [q["id"] for q in theirs["questions"]] == played
    assert _play(client, theirs)["result"]["ranking"] is None
    third = new_client("tiers@example.com")
    assert _play(third, _new(third, kind="daily"))["result"]["ranking"]["players"] == 2
    board = client.get("/api/leaderboard?board=daily").json()
    assert next(r for r in board["rows"] if r["is_me"])["value"] == 0


def test_started_challenge_is_frozen_and_the_next_one_is_offered(
    client: TestClient, ai: CultureFake, new_client: Make, clock: list[datetime]
) -> None:
    ids = _bank(client, ai)
    client.put(
        "/api/learning/settings",
        json={"daily_goal": 50, "timezone": "America/Toronto"},
    )
    body = {"day": "2027-01-11", "question_ids": ids[:2]}
    assert client.post(f"{URL}/daily/questions", json=body).status_code == 200
    # 23 h 30 à Paris, puis minuit et demi : encore le 10 à Toronto.
    clock[0] = datetime(2027, 1, 10, 23, 30, tzinfo=UTC)
    assert _get(client)["day"] == "2027-01-11"
    assert _get(client)["opens_at"].startswith("2027-01-10T23:00")
    _new(new_client("ami@example.com"), kind="daily")
    assert _get(client)["day"] == "2027-01-12" and _get(client)["questions"] == []
    arrange = {"day": "2027-01-11", "before": ids[:2], "question_ids": ids[:1]}
    assert client.put(f"{URL}/daily", json=arrange).status_code == 409


def test_order_removal_and_replacement(client: TestClient, ai: CultureFake) -> None:
    ids = _bank(client, ai)
    day = _get(client)["day"]
    add = f"{URL}/daily/questions"
    client.post(add, json={"day": day, "question_ids": ids[:10]})
    assert client.post(add, json={"day": day, "question_ids": [ids[10]]}).status_code == 409
    data = client.post(add, json={"day": day, "question_ids": [ids[10]], "replace": ids[4]}).json()
    now = [q["id"] for q in data["questions"]]
    assert now == [*ids[:4], ids[10], *ids[5:10]]
    # Une page restée ouverte ne défait pas ce changement.
    stale = {"day": day, "before": ids[:10], "question_ids": ids[:9]}
    assert client.put(f"{URL}/daily", json=stale).status_code == 409
    swapped = [now[1], now[0], *now[2:9]]
    fresh = {"day": day, "before": now, "question_ids": swapped}
    assert [q["id"] for q in client.put(f"{URL}/daily", json=fresh).json()["questions"]] == swapped
    empty = {"day": day, "before": swapped, "question_ids": []}
    assert client.put(f"{URL}/daily", json=empty).json()["questions"] == []


def test_draw_completes_what_was_chosen(client: TestClient, ai: CultureFake) -> None:
    ids = _bank(client, ai)
    _bank(client, ai, "nature")
    day = _get(client)["day"]
    client.post(f"{URL}/daily/questions", json={"day": day, "question_ids": [ids[5]]})
    data = _run(client, "/daily/draw", day=day)
    assert data["job"]["status"] == "done" and len(data["questions"]) == 10
    assert ids[5] in {q["id"] for q in data["questions"]}


def test_ai_writes_on_a_precise_subject(client: TestClient, ai: CultureFake) -> None:
    ai.responses = [batch("nature", 3)]
    data = _run(client, "/write", subject="Les volcans", difficulty=3)
    proposed = data["job"]["questions"]
    assert len(proposed) == 12 and {q["subject"] for q in proposed} == {"Les volcans"}
    assert "toutes de difficulté 3" in ai.prompts[-1] and not any(q["human"] for q in proposed)
    body = {"day": data["day"], "question_ids": [proposed[0]["id"]]}
    assert len(client.post(f"{URL}/daily/questions", json=body).json()["questions"]) == 1
    assert client.delete(f"{URL}/job").status_code == 204 and _get(client)["job"] is None


def test_personal_subjects_stay_out(
    client: TestClient, ai: CultureFake, session_factory: sessionmaker[Session]
) -> None:
    ai.responses = [batch("nature")]
    data = _run(client, "/write", subject="Mon village")
    with session_factory() as s:
        s.scalars(select(TriviaSubject)).one().personal = True
        s.commit()
    assert client.get(f"{URL}/questions").json()["total"] == 0
    body = {"day": data["day"], "question_ids": [data["job"]["questions"][0]["id"]]}
    assert client.post(f"{URL}/daily/questions", json=body).status_code == 404
    assert "personnel" in _run(client, "/write", subject="Mon village")["job"]["error"]
    # Écrite à la main non plus : refusée avant de payer la vérification, brouillon gardé.
    paid = len(ai.check_prompts)
    draft = {**DRAFT, "subject": "Mon village"}
    job = _run(client, "/save", draft=draft, day=data["day"])["job"]
    assert "personnel" in job["error"] and job["draft"]["question"] == DRAFT["question"]
    assert len(ai.check_prompts) == paid and _get(client)["questions"] == []
    assert _categories(client, "village") == []


def _categories(client: TestClient, query: str = "") -> list[str]:
    found = client.get(f"{URL}/categories", params={"q": query}).json()["categories"]
    return [c["subject"] for c in found]


def test_existing_categories_are_found_even_misspelled(client: TestClient, ai: CultureFake) -> None:
    ai.responses = [batch("nature"), batch("nature")]
    _run(client, "/write", subject="Les volcans")
    _run(client, "/write", subject="Les volcans d'Italie")
    assert set(_categories(client)) == {"Les volcans", "Les volcans d'Italie"}
    assert _categories(client, "volcans italie") == ["Les volcans d'Italie"]
    # Le nom exact d'abord ; une faute de frappe retrouve aussi ce qui existe.
    found = client.get(f"{URL}/categories", params={"q": "LES VOLCANS"}).json()
    assert found["exact"] and found["categories"][0]["subject"] == "Les volcans"
    assert found["categories"][0]["theme"] == "nature" and found["categories"][0]["questions"]
    found = client.get(f"{URL}/categories", params={"q": "volquans"}).json()
    assert not found["exact"] and len(found["categories"]) == 2
    assert _categories(client, "échecs") == []


def test_new_category_is_sorted_and_gives_its_theme(client: TestClient, ai: CultureFake) -> None:
    ai.related = {"name": "Les métaux", "theme": "sciences"}
    draft = {**DRAFT, "theme": "", "subject": "les metaus"}
    [q] = _run(client, "/save", draft=draft)["job"]["questions"]
    assert (q["subject"], q["theme"], q["human"]) == ("Les métaux", "sciences", True)
    # Le même nom, bien ou mal écrit, retombe ensuite sur cette catégorie.
    for typed in ("Les métaux", "les metaus"):
        found = client.get(f"{URL}/categories", params={"q": typed}).json()
        assert found["exact"] and found["categories"][0]["subject"] == "Les métaux"


def test_same_category_said_otherwise_is_not_created_twice(
    client: TestClient, ai: CultureFake
) -> None:
    ai.responses = [batch("nature")]
    _run(client, "/write", subject="Les volcans")
    ai.related = {"same": 1}
    day = _get(client)["day"]
    draft = {**DRAFT, "theme": "", "subject": "Volcanologie"}
    data = _run(client, "/save", draft=draft, day=day)
    assert data["job"]["questions"][0]["subject"] == "Les volcans"
    assert [q["theme"] for q in data["questions"]] == ["nature"]
    assert _categories(client) == ["Les volcans"]


def test_a_category_is_needed(client: TestClient, ai: CultureFake) -> None:
    response = client.post(f"{URL}/save", json={"draft": {**DRAFT, "theme": ""}})
    assert response.status_code == 422 and "catégorie" in response.json()["detail"]
    # Modifiée sans thème : refusée, jamais rangée d'office en Histoire.
    [q] = _run(client, "/save", draft={**DRAFT, "subject": "Les métaux"})["job"]["questions"]
    lost = {**DRAFT, "theme": "", "subject": "Les métaux"}
    job = _run(client, "/save", draft=lost, edits=q["id"])["job"]
    assert job["status"] == "failed" and "thème" in job["error"]
    # L'IA qui remplit la question choisit le thème s'il manque.
    ai.responses = [{"questions": [{**DRAFT, "topic": "Les métaux"}]}]
    sketch = {**DRAFT, "theme": "", "explanation": ""}
    draft = _run(client, "/assist", kind="complete", draft=sketch)["job"]["draft"]
    assert draft["theme"] == "sciences"


def test_chosen_questions_are_not_shown_before_the_day(
    client: TestClient, ai: CultureFake, new_client: Make
) -> None:
    ids = _bank(client, ai)
    _bank(client, ai, "nature")
    _bank(client, ai, "sport")
    day = _get(client)["day"]
    client.post(f"{URL}/daily/questions", json={"day": day, "question_ids": ids[:10]})
    player = new_client("ami@example.com")
    quiz = _new(player, kind="mix")
    assert not set(ids[:10]) & {q["id"] for q in quiz["questions"]}


def test_tomorrows_questions_are_not_drawn_today(client: TestClient, ai: CultureFake) -> None:
    ids = _bank(client, ai) + _bank(client, ai, "sport")
    day = _get(client)["day"]
    # Jamais servies : sans réserve, elles auraient autant de chances que les autres.
    body = {"day": day, "question_ids": ids[:10]}
    assert client.post(f"{URL}/daily/questions", json=body).status_code == 200
    today = {q["id"] for q in _new(client, kind="daily")["questions"]}
    assert len(today) == 10 and not today & set(ids[:10])


def test_question_removed_from_the_bank_is_replaced(
    client: TestClient,
    ai: CultureFake,
    clock: list[datetime],
    session_factory: sessionmaker[Session],
) -> None:
    ids = _bank(client, ai)
    _bank(client, ai, "nature")
    day = _get(client)["day"]
    client.post(f"{URL}/daily/questions", json={"day": day, "question_ids": ids[:10]})
    client.post(f"/api/admin/questions/{ids[3]}", json={"keep": False})
    assert len(_get(client)["questions"]) == 9
    clock[0] += timedelta(days=1)
    played = [q["id"] for q in _new(client, kind="daily")["questions"]]
    assert len(played) == 10 and ids[3] not in played
    with session_factory() as s:
        assert s.get_one(TriviaDaily, day).question_ids == played


def test_without_ai_the_bank_still_serves(client: TestClient, ai: CultureFake) -> None:
    ids = _bank(client, ai)
    app.dependency_overrides[culture_ai] = lambda: CultureAI(None, None)
    data = _get(client)
    assert data["has_ai"] is False
    body = {"day": data["day"], "question_ids": ids[:3]}
    assert client.post(f"{URL}/daily/questions", json=body).status_code == 200
    assert len(_run(client, "/daily/draw", day=data["day"])["questions"]) == 10
    assert client.post(f"{URL}/save", json={"draft": DRAFT}).status_code == 503
