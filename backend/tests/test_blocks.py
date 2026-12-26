import json
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from app.ai.base import to_json_schema
from app.coach.extras import MiniBlock
from app.coach.service import CoachBlock
from app.courses.blocks import LessonContent, Scene3DBlock, exercise_count
from tests.conftest import LESSON


def _lesson_with(block: dict[str, Any]) -> dict[str, Any]:
    return {"blocks": [*LESSON["blocks"], block]}


def test_valid_lesson_parses() -> None:
    content = LessonContent.model_validate(LESSON)
    assert [b.type for b in content.blocks] == ["text", "function_plot", "quiz"]


@pytest.mark.parametrize(
    ("block", "message"),
    [
        (
            {
                "type": "quiz",
                "question": "?",
                "choices": ["a", "b"],
                "correct_index": 2,
                "explanation": "",
            },
            "correct_index",
        ),
        ({"type": "ordering", "prompt": "?", "items": ["a"], "explanation": ""}, "au moins 2"),
        ({"type": "fill_blank", "prompt": "sans trou", "answers": ["x"], "explanation": ""}, "___"),
        (
            {"type": "numeric", "prompt": "?", "answer": 1, "tolerance": -1, "explanation": ""},
            "tolerance",
        ),
        ({"type": "inconnu"}, "does not match"),
    ],
)
def test_invalid_blocks_are_rejected(block: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        LessonContent.model_validate(_lesson_with(block))


def test_plot_param_default_must_be_in_range() -> None:
    lesson = json.loads(json.dumps(LESSON))
    lesson["blocks"][1]["params"][0]["default"] = 500
    with pytest.raises(ValidationError, match="default"):
        LessonContent.model_validate(lesson)


def test_lesson_needs_an_interactive_block() -> None:
    text = {"type": "text", "markdown": "a"}
    with pytest.raises(ValidationError, match="interactif"):
        LessonContent.model_validate({"blocks": [text, text, text]})


def test_json_schema_has_no_refs_and_closed_objects() -> None:
    schema = to_json_schema(LessonContent)
    dumped = json.dumps(schema)
    assert "$ref" not in dumped and "oneOf" not in dumped and "discriminator" not in dumped
    variants = schema["properties"]["blocks"]["items"]["anyOf"]
    assert len(variants) == 13
    assert all(v["additionalProperties"] is False for v in variants)


SCENE = {
    "type": "scene3d",
    "title": "Orbite",
    "objects": [
        {
            "shape": "sphere",
            "position": ["0", "0", "0"],
            "rotation": ["0", "0", "0"],
            "scale": ["1", "1", "1"],
            "color": "#f59e0b",
            "label": "Soleil",
            "opacity": 1,
        },
        {
            "shape": "sphere",
            "position": ["r*cos(t)", "0", "r*sin(t)"],
            "rotation": ["0", "0", "0"],
            "scale": ["0.3", "0.3", "0.3"],
            "color": "#3b82f6",
            "label": "Terre",
            "opacity": 1,
        },
    ],
    "params": [{"name": "r", "label": "Rayon", "min": 2, "max": 6, "step": 0.5, "default": 4}],
    "animate": True,
    "camera": [0, 6, 10],
    "caption": "Change le rayon de l'orbite.",
}

SURFACE = {
    "expr": "a*(x^2+z^2)",
    "x_min": -3,
    "x_max": 3,
    "z_min": -3,
    "z_max": 3,
    "color_low": "#22c55e",
    "color_high": "#ef4444",
    "label": "Perte",
    "opacity": 1,
}


def test_scene_with_a_real_surface() -> None:
    a = {"name": "a", "label": "Creux", "min": 0.1, "max": 1, "step": 0.1, "default": 0.3}
    only = {**SCENE, "objects": [], "surfaces": [SURFACE], "params": [a]}
    assert Scene3DBlock.model_validate(only).surfaces[0].label == "Perte"
    rich = {**SURFACE, "expr": "a*sin(2x) + 1e-1*exp (-z^2)*pi/SQRT2 + LN2*sqrt(abs(t))"}
    Scene3DBlock.model_validate({**only, "surfaces": [rich]})
    assert Scene3DBlock.model_validate(SCENE).surfaces == []  # scènes d'avant : inchangées
    for bad in (
        {**only, "surfaces": []},
        {**only, "surfaces": [{**SURFACE, "x_max": -3}]},
        {**only, "surfaces": [SURFACE] * 5},
        {**only, "params": [{**a, "name": "z"}]},
        {**only, "surfaces": [{**SURFACE, "expr": "k*x^2"}]},  # k n'est pas un curseur
    ):
        with pytest.raises(ValidationError):
            Scene3DBlock.model_validate(bad)


SIMULATION = {
    "type": "simulation",
    "title": "Pendule",
    "variables": [
        {"name": "th", "label": "Angle", "initial": "th0", "derivative": "w"},
        {"name": "w", "label": "Vitesse angulaire", "initial": "0", "derivative": "-g/L*sin(th)"},
    ],
    "params": [
        {"name": "g", "label": "g", "min": 1, "max": 20, "step": 0.1, "default": 9.81},
        {"name": "L", "label": "Longueur", "min": 0.5, "max": 3, "step": 0.1, "default": 1},
        {"name": "th0", "label": "Angle initial", "min": 0.1, "max": 3, "step": 0.1, "default": 1},
    ],
    "duration": 10,
    "plot": ["th"],
    "trajectory": ["L*sin(th)", "-L*cos(th)"],
    "caption": "Allonge le fil : la période augmente.",
}

SANDBOX = {
    "type": "sandbox",
    "title": "Mélange de couleurs",
    "html": "<button onclick=\"parent.postMessage({type:'cursus:result',correct:true},'*')\">"
    "OK</button>",
    "height": 300,
    "is_exercise": True,
    "instructions": "Clique sur OK.",
}


@pytest.mark.parametrize("block", [SCENE, SIMULATION, SANDBOX])
def test_new_interactive_blocks_parse(block: dict[str, Any]) -> None:
    text = {"type": "text", "markdown": "a"}
    content = LessonContent.model_validate({"blocks": [text, text, block]})
    assert content.blocks[2].type == block["type"]


def _broken(base: dict[str, Any], **changes: Any) -> dict[str, Any]:
    block: dict[str, Any] = json.loads(json.dumps(base))
    for path, value in changes.items():
        target: Any = block
        *parents, last = path.split("__")
        for key in parents:
            target = target[int(key)] if key.isdigit() else target[key]
        target[last] = value
    return block


@pytest.mark.parametrize(
    ("block", "message"),
    [
        (_broken(SCENE, objects__0__position=["0", "0"]), "3 expressions"),
        (_broken(SCENE, camera=[1, 2]), "camera"),
        (_broken(SCENE, objects=[]), "sans objet"),
        (_broken(SCENE, params__0__name="t"), "réservés"),
        (_broken(SIMULATION, plot=["inconnue"]), "inconnues"),
        (_broken(SIMULATION, params__0__name="th"), "réservés"),
        (_broken(SIMULATION, duration=0), "duration"),
        (_broken(SIMULATION, trajectory=["x"]), "trajectory"),
        (_broken(SIMULATION, plot=[], trajectory=None), "au moins un tracé"),
        (_broken(SANDBOX, html="<p>pas de résultat</p>"), "cursus:result"),
        (_broken(SANDBOX, height=50), "height"),
    ],
)
def test_new_blocks_are_validated(block: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        LessonContent.model_validate(_lesson_with(block))


def test_exercise_count_includes_sandbox_challenges() -> None:
    blocks: list[dict[str, Any]] = [
        {"type": "quiz"},
        {"type": "text"},
        {"type": "sandbox", "is_exercise": True},
        {"type": "sandbox", "is_exercise": False},
    ]
    assert exercise_count(blocks) == 2


def _check_required_props(node: object) -> None:
    if isinstance(node, dict):
        if node.get("type") == "object":
            props = node.get("properties", {})
            missing = set(node.get("required", [])) - set(props)
            assert not missing, f"requis sans propriété : {missing}"
        for value in node.values():
            _check_required_props(value)
    elif isinstance(node, list):
        for value in node:
            _check_required_props(value)


def test_schema_keeps_fields_named_like_dropped_keywords() -> None:
    """Un champ « title » est une propriété, pas le mot-clé de schéma à retirer."""
    from app.courses.plan import CourseOutline, LevelPlan

    for model in (CourseOutline.for_range("debutant", "expert"), LevelPlan, LessonContent):
        schema = to_json_schema(model)
        _check_required_props(schema)
    outline = to_json_schema(CourseOutline.for_range("debutant", "avance"))
    assert "title" in outline["properties"]
    assert "title" in outline["properties"]["levels"]["items"]["properties"]
    plan = to_json_schema(LevelPlan)
    assert "title" in plan["properties"]["modules"]["items"]["properties"]


def test_recap_is_a_condensed_lesson_ending_with_a_sheet() -> None:
    from app.courses.blocks import RecapContent

    quiz = {
        "type": "quiz",
        "question": "?",
        "choices": ["a", "b"],
        "correct_index": 0,
        "explanation": ".",
    }
    sheet = {"type": "text", "markdown": "- À retenir"}
    intro = {"type": "text", "markdown": "En accéléré."}
    RecapContent.model_validate({"blocks": [intro, quiz, sheet]})  # plus de test obligatoire
    with pytest.raises(ValidationError, match="fiche de rappel"):
        RecapContent.model_validate({"blocks": [sheet, quiz, quiz, quiz, quiz]})  # à la fin
    with pytest.raises(ValidationError, match="interactif"):
        RecapContent.model_validate({"blocks": [intro, intro, sheet]})  # comme une leçon


def test_outline_must_cover_the_requested_levels_in_order() -> None:
    from app.courses.plan import CourseOutline

    def step(level: str) -> dict[str, object]:
        return {"level": level, "title": level, "description": ".", "notions": ["a", "b"]}

    model = CourseOutline.for_range("debutant", "avance")
    ok = ["debutant", "intermediaire", "intermediaire", "avance"]  # étape intermédiaire en plus
    model.model_validate({"title": "t", "description": "d", "levels": [step(lv) for lv in ok]})
    cases = {
        "il manque": ["debutant", "avance"],
        "hors de la plage": ["debutant", "intermediaire", "avance", "expert"],
        "plus simple au plus difficile": ["intermediaire", "debutant", "avance"],
        "au plus 6": ["debutant"] * 4 + ["intermediaire", "avance", "avance"],
    }
    for message, levels in cases.items():
        with pytest.raises(ValidationError, match=message):
            model.model_validate(
                {"title": "t", "description": "d", "levels": [step(lv) for lv in levels]}
            )


def test_notions_drop_source_markers() -> None:
    """Les notions s'affichent sur la carte : sans les renvois [S1] aux extraits de documents."""
    from app.courses.plan import LessonPlan, LevelOutline

    level = LevelOutline(
        level="debutant",
        title="Bases",
        description="d",
        notions=[
            "Installer avec install.sh [S1]",
            "Une scène : start et update [S4] [S2]",
            "Vulkan [S1, S3]",
        ],
    )
    assert level.notions == ["Installer avec install.sh", "Une scène : start et update", "Vulkan"]
    plan = LessonPlan(title="t", summary="s", notions=["Vulkan [S1]"])
    assert plan.notions == ["Vulkan"]


def test_type_named_after_its_field_is_corrected() -> None:
    """Vu avec Gemini : {"type": "markdown", "markdown": …} faisait refaire toute la leçon."""
    blocks = [
        {"type": "markdown", "markdown": "Intro"},
        {"type": "mermaid", "mermaid": "flowchart LR; A-->B"},
        {"type": "latex", "latex": "E = mc^2"},
    ]
    content = LessonContent.model_validate({"blocks": [*blocks, *LESSON["blocks"]]})
    assert [b.type for b in content.blocks[:3]] == ["text", "diagram", "math"]
    assert content.model_dump()["blocks"][0] == {"type": "text", "markdown": "Intro"}
    # Sans le champ du même nom, on ne devine pas.
    with pytest.raises(ValidationError, match="does not match"):
        LessonContent.model_validate(_lesson_with({"type": "markdown", "text": "Intro"}))


@pytest.mark.parametrize("union", [MiniBlock, CoachBlock])
def test_coach_blocks_correct_the_type_too(union: Any) -> None:
    block: Any = TypeAdapter(union).validate_python({"type": "markdown", "markdown": "a"})
    assert block.type == "text"
