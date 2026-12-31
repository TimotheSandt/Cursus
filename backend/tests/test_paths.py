"""Parcours qui se sépare en chemins après un tronc commun (NIV-07), et parcours qui va
toujours des bases au niveau expert, sans niveau à choisir (NIV-08)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.courses.plan import CourseOutline
from app.models import Lesson
from tests.conftest import (
    LESSON,
    LEVEL_CONTENT,
    LEVEL_PLAN,
    OUTLINE,
    FakeProvider,
    outline,
)

IMAGES, TEXT = "Génération d'images", "Génération de texte"


def _step(level: str, path: str = "", *notions: str) -> dict[str, Any]:
    return {
        "level": level,
        "title": f"{path or 'Tronc'} {level}",
        "description": "…",
        "notions": list(notions) or ["a", "b"],
        "path": path.split("/") if path else [],
    }


def _split(*steps: dict[str, Any]) -> dict[str, Any]:
    return {**OUTLINE, "levels": list(steps)}


# Un niveau de tronc commun, puis deux chemins d'un niveau.
SMALL = _split(
    _step("debutant"),
    _step("intermediaire", IMAGES, "pixel", "bruit"),
    _step("intermediaire", TEXT, "jeton", "attention"),
)
FULL = [_step("debutant"), _step("intermediaire")]


def _create(client: TestClient, fake: FakeProvider, plan: Any = LEVEL_PLAN) -> Any:
    fake.responses.extend([SMALL, *[plan] * 3])
    body = {"topic": "IA", "level": "debutant", "level_end": "intermediaire"}
    created = client.post("/api/courses", json=body).json()
    return _get(client, created["id"])


def _get(client: TestClient, course_id: int) -> Any:
    return client.get(f"/api/courses/{course_id}").json()


def _write(client: TestClient, fake: FakeProvider, course: Any) -> Any:
    fake.responses.extend(LEVEL_CONTENT * 3)
    assert client.post(f"/api/courses/{course['id']}/generate").status_code == 202
    return _get(client, course["id"])


def _pass(client: TestClient, level: dict[str, Any]) -> Any:
    """Passe un niveau vite : résumé express ouvert, puis examen réussi."""
    client.post(f"/api/lessons/{level['recap_lesson_id']}/seen")
    done = client.post(
        f"/api/lessons/{level['exam_lesson_id']}/progress", json={"correct": 10, "total": 10}
    )
    assert done.status_code == 200, done.text
    return done.json()


def _locked(client: TestClient, level: dict[str, Any]) -> bool:
    return bool(client.get(f"/api/lessons/{level['recap_lesson_id']}").json()["locked"])


def test_outline_with_paths_is_checked_route_by_route() -> None:
    model = CourseOutline.for_range("debutant", "expert")
    good = _split(
        *FULL,
        _step("avance", IMAGES),
        _step("expert", IMAGES),
        _step("avance", f"  {TEXT} "),
        _step("expert", TEXT),
    )
    parsed = model.model_validate(good)
    assert [lv.path for lv in parsed.levels] == [[], [], [IMAGES], [IMAGES], [TEXT], [TEXT]]
    # Tolérance : null ou un nom seul au lieu d'une liste.
    steps = good["levels"]
    loose = _split({**steps[0], "path": None}, steps[1], {**steps[2], "path": IMAGES}, *steps[3:])
    assert model.model_validate(loose).levels[2].path == [IMAGES]

    bad = {
        "un chemin s'arrête avant l'expert": [
            *FULL,
            _step("avance", IMAGES),
            _step("expert", IMAGES),
            _step("avance", TEXT),
        ],
        "pas de tronc commun": [_step("debutant", IMAGES), _step("debutant", TEXT)],
        "un seul chemin": [*FULL, _step("avance", IMAGES), _step("expert", IMAGES)],
        "chemin éparpillé": [
            *FULL,
            _step("avance", IMAGES),
            _step("avance", TEXT),
            _step("expert", IMAGES),
            _step("expert", TEXT),
        ],
        "tronc après un chemin": [
            *FULL,
            _step("avance", IMAGES),
            _step("avance"),
            _step("expert", TEXT),
        ],
        "trop de chemins": [
            *FULL,
            *[_step(lv, f"c{i}") for i in range(7) for lv in ("avance", "expert")],
        ],
        "trop d'étapes": [
            *FULL,
            *[_step(lv, f"c{i}") for i in range(6) for lv in ("avance",) * 3 + ("expert",)],
        ],
    }
    texts = [*FULL, _step("avance", IMAGES), _step("expert", IMAGES), _step("avance", "Texte")]
    ends = [_step("expert", "Texte/Agents"), _step("expert", "Texte/Code")]
    assert model.model_validate(_split(*texts, *ends))
    bad |= {
        "une seule suite": [*texts, ends[0]],
        "suite avant les étapes de son chemin": [*FULL, *ends, *texts[2:]],
        "suite loin de son chemin": [*FULL, texts[4], *texts[2:4], *ends],
        "suite qui ne va pas à l'expert": [*texts, ends[0], _step("avance", "Texte/Code")],
        "trop de séparations": [
            *texts,
            *ends,
            *[_step("expert", f"Texte/Code/{p}") for p in ("a", "a/b", "a/b/c", "a/b/d", "e")],
        ],
    }
    for why, steps in bad.items():
        with pytest.raises(ValidationError):
            model.model_validate(_split(*steps))
            pytest.fail(why)


def test_trunk_then_the_chosen_path(client: TestClient, fake_provider: FakeProvider) -> None:
    course = _write(client, fake_provider, _create(client, fake_provider))
    trunk, images, text = course["levels"]
    assert [lv["path"] for lv in course["levels"]] == [[], [IMAGES], [TEXT]]
    assert course["paths"] == [[IMAGES], [TEXT]]
    assert (course["chosen_path"], course["path_choice"]) == ([], False)
    # Sans choix : le tronc commun et un seul chemin comptent.
    assert course["levels_total"] == 2
    assert course["steps_total"] == 2 * len(LEVEL_CONTENT)
    assert course["lessons_total"] == 3 * len(LEVEL_CONTENT)
    assert _locked(client, images) and _locked(client, text)

    # Fin du tronc : on choisit son chemin, rien n'est imposé.
    end = _pass(client, trunk)
    assert (end["next_lesson_id"], end["choose_path"]) == (None, True)
    course = _get(client, course["id"])
    assert (course["chosen_path"], course["path_choice"]) == ([], True)
    assert not _locked(client, images) and not _locked(client, text)

    # Le second chemin d'abord, sans passer par le premier.
    first = text["modules"][1]["lessons"][0]
    client.post(f"/api/lessons/{first['id']}/progress", json={"correct": 1, "total": 1})
    course = _get(client, course["id"])
    assert (course["chosen_path"], course["path_choice"]) == ([TEXT], False)
    assert course["next_lesson_id"] == text["modules"][1]["lessons"][1]["id"]

    # Un chemin fini suffit : rien d'autre n'est proposé, l'autre chemin reste ouvert.
    end = _pass(client, text)
    assert (end["next_lesson_id"], end["choose_path"]) == (None, False)
    course = _get(client, course["id"])
    assert (course["levels_validated"], course["levels_total"]) == (2, 2)
    assert not _locked(client, images)

    # Commencer l'autre : il devient le chemin en cours, et compte à son tour.
    first = images["modules"][1]["lessons"][0]
    client.post(f"/api/lessons/{first['id']}/progress", json={"correct": 1, "total": 1})
    course = _get(client, course["id"])
    assert course["chosen_path"] == [IMAGES]
    assert (course["levels_validated"], course["levels_total"]) == (2, 3)
    assert course["next_lesson_id"] == images["modules"][1]["lessons"][1]["id"]


def test_steps_of_a_path_do_not_lead_to_the_other(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    trunk, images, text = course["levels"]
    last_of_images = client.get(f"/api/lessons/{images['exam_lesson_id']}").json()
    assert (last_of_images["next_lesson_id"], last_of_images["choose_path"]) == (None, False)
    first_of_text = client.get(f"/api/lessons/{text['modules'][1]['lessons'][0]['id']}").json()
    assert first_of_text["previous_lesson_id"] == trunk["exam_lesson_id"]


def test_map_counts_the_followed_path_and_leads_to_the_choice(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _write(client, fake_provider, _create(client, fake_provider))
    _pass(client, course["levels"][0])
    domains = client.get("/api/map").json()["domains"]
    mapped = next(c for d in domains for x in d["disciplines"] for c in x["courses"])
    # Hors résumés express : 6 étapes par niveau, tronc commun et un chemin.
    assert mapped["lessons_total"] == 2 * (len(LEVEL_CONTENT) - 1)
    assert mapped["next_lesson_id"] is None


def test_ai_does_not_rely_on_the_other_path(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _create(client, fake_provider)
    outline_prompt, trunk_plan, _, text_plan = fake_provider.prompts[-4:]
    assert "plusieurs grandes directions" in outline_prompt
    assert "tronc commun. Ensuite" in trunk_plan and "jeton" in trunk_plan
    assert f"chemin « {TEXT} »" in text_plan and "ne suppose rien" in text_plan
    assert "pixel" not in text_plan  # notions de l'autre chemin : pas vues par l'élève
    assert "Mets `branch` à null partout" in text_plan

    lesson = course["levels"][2]["modules"][1]["lessons"][0]
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{lesson['id']}/generate")
    prompt = fake_provider.prompts[-1]
    assert "ne suppose rien" in prompt
    assert f"{IMAGES} intermediaire" not in prompt


def test_no_branch_inside_a_split_course(client: TestClient, fake_provider: FakeProvider) -> None:
    modules: list[Any] = LEVEL_PLAN["modules"]
    branched = {
        "modules": [modules[0], *({**modules[1], "title": b, "branch": b} for b in ("x", "y"))]
    }
    course = _create(client, fake_provider, branched)
    assert all(m["branch"] is None for lv in course["levels"] for m in lv["modules"])


def test_kept_module_goes_to_the_path_that_uses_it(
    client: TestClient, fake_provider: FakeProvider, session_factory: Any
) -> None:
    fake_provider.responses.extend([outline("intermediaire"), LEVEL_PLAN])
    created = client.post("/api/courses", json={"topic": "IA", "level": "intermediaire"}).json()
    course = _get(client, created["id"])
    lesson = course["levels"][0]["modules"][1]["lessons"][0]
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{lesson['id']}/generate")
    with session_factory() as session:
        found = session.get(Lesson, lesson["id"])
        found.title = "Le mécanisme d'attention"
        session.commit()
    fake_provider.responses.extend([{"keep": [1]}, SMALL, *[LEVEL_PLAN] * 3])
    body = {"brief": "Images ou texte", "level": "debutant", "level_end": "intermediaire"}
    assert client.post(f"/api/courses/{course['id']}/reorient", json=body).status_code < 300
    after = _get(client, course["id"])
    where = [
        lv["path"]
        for lv in after["levels"]
        for m in lv["modules"]
        for le in m["lessons"]
        if le["id"] == lesson["id"]
    ]
    assert where == [[TEXT]]


@pytest.mark.usefixtures("full_range")
def test_a_new_course_always_goes_from_the_basics_to_expert(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    every = outline("debutant", "intermediaire", "avance", "expert")
    fake_provider.responses.extend([every, *[LEVEL_PLAN] * 4])
    # Niveaux envoyés par un ancien client : ignorés.
    body = {"topic": "électricité", "level": "avance", "level_end": "avance"}
    course = _get(client, client.post("/api/courses", json=body).json()["id"])
    assert (course["level"], course["level_end"]) == ("debutant", "expert")
    assert [lv["level"] for lv in course["levels"]] == [
        "debutant",
        "intermediaire",
        "avance",
        "expert",
    ]

    # Réorienter : pareil.
    fake_provider.responses.extend([every, *[LEVEL_PLAN] * 4])
    new = {"brief": "Plus de pratique", "level": "expert"}
    assert client.post(f"/api/courses/{course['id']}/reorient", json=new).status_code < 300
    course = _get(client, course["id"])
    assert (course["level"], course["level_end"]) == ("debutant", "expert")


# Tronc, puis Images ou Texte ; Texte se sépare encore en Agents ou Code.
NESTED = _split(
    _step("debutant"),
    _step("intermediaire", "Images", "pixel", "bruit"),
    _step("debutant", "Texte", "jeton", "attention"),
    _step("intermediaire", "Texte/Agents", "outil", "boucle"),
    _step("intermediaire", "Texte/Code", "syntaxe", "test"),
)


def _nested(client: TestClient, fake: FakeProvider) -> Any:
    fake.responses.extend([NESTED, *[LEVEL_PLAN] * 5])
    body = {"topic": "IA", "level": "debutant", "level_end": "intermediaire"}
    created = client.post("/api/courses", json=body).json()
    fake.responses.extend(LEVEL_CONTENT * 5)
    assert client.post(f"/api/courses/{created['id']}/generate").status_code == 202
    return _get(client, created["id"])


def test_a_path_splits_again_further_on(client: TestClient, fake_provider: FakeProvider) -> None:
    course = _nested(client, fake_provider)
    trunk, images, text, agents, code = course["levels"]
    assert course["paths"] == [["Images"], ["Texte", "Agents"], ["Texte", "Code"]]
    assert course["levels_total"] == 2

    _pass(client, trunk)
    assert not _locked(client, text) and _locked(client, agents) and _locked(client, code)
    # Au bout de Texte : une nouvelle séparation, un nouveau choix.
    end = _pass(client, text)
    assert (end["next_lesson_id"], end["choose_path"]) == (None, True)
    course = _get(client, course["id"])
    assert (course["chosen_path"], course["path_choice"]) == (["Texte"], True)
    assert course["levels_total"] == 3
    assert not _locked(client, agents) and not _locked(client, code)

    end = _pass(client, code)
    assert (end["next_lesson_id"], end["choose_path"]) == (None, False)
    course = _get(client, course["id"])
    assert (course["chosen_path"], course["path_choice"]) == (["Texte", "Code"], False)
    assert (course["levels_validated"], course["levels_total"]) == (3, 3)
    # L'étape d'avant une suite est la fin de son chemin, pas l'autre suite.
    first = code["modules"][1]["lessons"][0]["id"]
    previous = client.get(f"/api/lessons/{first}").json()["previous_lesson_id"]
    assert previous == text["exam_lesson_id"]
    assert not _locked(client, images)


def test_two_paths_go_on_side_by_side(client: TestClient, fake_provider: FakeProvider) -> None:
    """Un chemin commencé n'en bloque aucun autre : chacun avance à son rythme."""
    course = _nested(client, fake_provider)
    trunk, images, text, agents, _ = course["levels"]
    _pass(client, trunk)

    def step(level: dict[str, Any], i: int) -> None:
        lesson = level["modules"][1]["lessons"][i]["id"]
        done = client.post(f"/api/lessons/{lesson}/progress", json={"correct": 1, "total": 1})
        assert done.status_code == 200, done.text

    step(images, 0)
    step(text, 0)  # Images n'est pas fini.
    now = _get(client, course["id"])
    assert now["chosen_path"] == ["Texte"]
    # Les deux comptent : tronc, Images, Texte et une de ses suites.
    assert now["levels_total"] == 4
    _pass(client, text)
    step(agents, 0)
    step(images, 1)  # Et retour sur Images, sans avoir fini Texte.
    now = _get(client, course["id"])
    assert now["chosen_path"] == ["Images"]
    states = {lv["id"]: lv for lv in now["levels"]}
    # Chaque chemin garde sa prochaine étape.
    assert states[images["id"]]["next_lesson_id"] == images["modules"][1]["lessons"][2]["id"]
    assert states[agents["id"]]["next_lesson_id"] == agents["modules"][1]["lessons"][1]["id"]
    # Finir l'un ramène à l'autre, encore en cours.
    _pass(client, images)
    assert _get(client, course["id"])["chosen_path"] == ["Texte", "Agents"]


def test_ai_knows_the_route_of_a_nested_path(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend([NESTED, *[LEVEL_PLAN] * 5])
    body = {"topic": "IA", "level": "debutant", "level_end": "intermediaire"}
    client.post("/api/courses", json=body)
    trunk, _, text, _, code = fake_provider.prompts[-5:]
    assert "« Images », « Texte »" in trunk and "syntaxe" in trunk
    assert "autres chemins (« Images »)" in text
    assert "se sépare en chemins (« Agents », « Code »)" in text
    assert "« Texte › Code »" in code
    assert "autres chemins (« Images », « Texte › Agents »)" in code
    assert "jeton" in code and "outil" not in code and "pixel" not in code
