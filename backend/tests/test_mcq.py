"""Indices involontaires dans les QCM écrits par une IA."""

import pytest

from app.courses import prompts
from app.courses.blocks import LessonContent, QuizBlock
from app.culture import generate
from app.mcq import (
    RULES,
    aside_problems,
    cue_problems,
    display_orders,
    lone_aside,
    longest,
)

LONG = [
    "Le Soleil",
    "La Lune",
    "La gravité de la Lune et, dans une moindre mesure, celle du Soleil",
    "Le vent",
]


def test_longest_answer_is_a_cue_only_when_it_is_a_habit() -> None:
    assert longest(LONG) == 2
    # Une fois, la plus longue peut être la bonne réponse, comme les parenthèses.
    assert cue_problems(LONG, 2) == []
    assert aside_problems([(LONG, 2)]) == []
    # Une fausse réponse est parfois la plus longue : ça compte pour le hasard.
    assert aside_problems([(LONG, 2), (LONG, 0), (LONG, 1), (LONG, 3)]) == []
    # Toujours la plus longue : c'est l'habitude qui trahit.
    assert aside_problems([(LONG, 2), (LONG, 2)])
    # La même longueur pour tous : rien à redire.
    balanced = [
        "L'attraction de la Lune",
        "La rotation de la Terre",
        "Les vents dominants en mer",
        "La chaleur du Soleil",
    ]
    assert longest(balanced) is None
    # Choix courts (nombres, noms) : la longueur ne trahit rien.
    assert longest(["7", "12", "1 024", "3"]) is None


def test_lone_aside() -> None:
    assert lone_aside(["Canberra (capitale fédérale)", "Sydney", "Melbourne", "Perth"]) == 0
    assert lone_aside(["Canberra", "Sydney (ville)", "Melbourne (ville)", "Perth (ville)"]) == 0
    assert lone_aside(["Canberra (ACT)", "Sydney (NSW)", "Melbourne (VIC)", "Perth (WAA)"]) is None
    assert (
        lone_aside(["Canberra (depuis 1913)", "Sydney (la plus peuplée)", "Melbourne", "Perth"])
        is None
    )
    assert lone_aside(["Vrai (oui)", "Faux"]) is None
    # Abréviations courtes : précisions comme les autres.
    assert lone_aside(["Canberra (AC)", "Sydney (NS)", "Melbourne (VI)", "Perth (WA)"]) is None


def test_parentheses_may_mark_the_answer_only_as_often_as_chance() -> None:
    """Parenthèses permises ; le choix seul avec (ou sans) peut être la bonne réponse de temps
    en temps, mais pas plus souvent que le hasard sur l'ensemble des QCM."""
    right = (["Canberra (ACT)", "Sydney", "Melbourne", "Perth"], 0)
    wrong = (["Canberra", "Sydney (NSW)", "Melbourne", "Perth"], 0)
    plain = (["Canberra", "Sydney", "Melbourne", "Perth"], 0)
    # Une fois, cela peut arriver ; un distracteur seul commenté ne trahit rien.
    assert cue_problems(*right) == []
    assert aside_problems([right]) == []
    assert aside_problems([right, wrong, wrong, wrong, plain]) == []
    # Deux fois sur deux, ou deux fois sur quatre : c'est une habitude qui trahit.
    assert aside_problems([right, right])
    assert aside_problems([right, right, wrong, wrong])
    assert aside_problems([right, right, wrong, wrong, wrong, wrong, wrong, wrong]) == []


def test_lesson_with_parentheses_always_on_the_answer_is_refused() -> None:
    def quiz(i: int, right: bool) -> dict[str, object]:
        choices = ["Paris", f"Lyon {i}", f"Nice {i}", f"Lille {i}"]
        choices[0 if right else 1] += " (sud)"
        return {
            "type": "quiz",
            "question": f"Question {i} ?",
            "choices": choices,
            "correct_index": 0,
            "explanation": "…",
        }

    intro = {"type": "text", "markdown": "Intro"}
    with pytest.raises(ValueError, match="parenthèses"):
        LessonContent.model_validate({"blocks": [intro, quiz(1, True), quiz(2, True)]})
    LessonContent.model_validate({"blocks": [intro, quiz(1, True), quiz(2, False)]})


def test_notations_are_not_asides() -> None:
    """Maths et code : f(x), cos(x), print("a") ne sont pas des précisions."""
    assert cue_problems(["cos(x)", "-sin(x)", "tan x", "1/x"], 1) == []
    assert cue_problems(["O(n log n)", "n²", "2^n", "log n"], 0) == []
    assert cue_problems(["(a+b)²", "a² + b²", "a² - b²", "2ab"], 0) == []
    # Groupes mathématiques : pas des précisions, même avec un mot dedans.
    assert lone_aside(["(sin x)²", "sin x cos x", "cos 2x", "2 sin x"]) is None
    assert (
        cue_problems(['print("bonjour")', "echo bonjour", "puts bonjour", "say bonjour"], 0) == []
    )


def test_all_or_none_of_the_above_is_refused() -> None:
    choices = ["Le fer", "Le cuivre", "L'or", "Toutes les réponses"]
    assert cue_problems(choices, 3)
    assert cue_problems(["Oui", "Non", "A et B", "Peut-être"], 0)
    # Des lettres dans un vrai contenu (points, vecteurs) ne sont pas « A et B ».
    points = ["Les points C et D", "Les points A et E", "Les points B et F", "Les points A et D"]
    assert cue_problems(points, 0) == []
    assert cue_problems(["a et b sont nuls", "a est nul", "b est nul", "ni a ni b"], 3) == []


def test_course_quiz_with_a_cue_is_sent_back_to_the_ai() -> None:
    choices = ["Le vent", "La gravité de la Lune (et, un peu, celle du Soleil)", "La pluie"]
    tide = {
        "type": "quiz",
        "question": "Pourquoi la mer monte-t-elle ?",
        "choices": choices,
        "correct_index": 1,
        "explanation": "Les marées viennent surtout de l'attraction de la Lune.",
    }
    # Seule, une bonne réponse plus longue (ou seule avec une précision) est permise.
    QuizBlock.model_validate(tide)
    with pytest.raises(ValueError, match="trahit sa réponse"):
        QuizBlock.model_validate({**tide, "choices": [*choices, "Toutes ces réponses"]})
    # C'est l'habitude qui trahit : dans une leçon, toujours la plus longue est refusée.
    text = {"type": "text", "markdown": "Les marées."}
    with pytest.raises(ValueError, match="nettement le plus long"):
        LessonContent.model_validate({"blocks": [text, tide, tide]})


def test_rules_are_given_to_every_ai_that_writes_a_quiz() -> None:
    for system in (prompts.LESSON_SYSTEM, prompts.TEST_SYSTEM, prompts.RECAP_SYSTEM):
        assert RULES in system
    assert RULES in generate.WRITE_SYSTEM
    assert "se devine sans connaître le sujet" in prompts.REVIEW_SYSTEM
    assert "se devine sans connaître le sujet" in generate.CHECK_SYSTEM


def test_math_quiz_block_is_accepted() -> None:
    """Les leçons de maths passent la validation des blocs (QuizBlock appelle cue_problems)."""
    from app.courses.blocks import QuizBlock

    QuizBlock(
        type="quiz",
        question="Dérivée de cos(x) ?",
        choices=["cos(x)", "-sin(x)", "tan x", "sin(x)"],
        correct_index=1,
        explanation="(cos x)' = -sin x",
    )


@pytest.mark.parametrize("correct", range(4))
def test_right_answers_are_spread_over_the_places(correct: int) -> None:
    """Même quand l'IA écrit toujours la bonne réponse au même endroit, ou avec des dates."""
    game = [(["1914", "1918", "1939", "1945"], correct)] * 10
    total = [0] * 4
    for n in range(1000):
        orders = display_orders(game, seed=f"partie {n}")
        assert all(sorted(order) == [0, 1, 2, 3] for order in orders)
        places = [order.index(correct) for order in orders]
        counts = [places.count(p) for p in range(4)]
        assert max(counts) - min(counts) <= 2
        total = [t + c for t, c in zip(total, counts, strict=True)]
    assert all(abs(t / 10_000 - 0.25) < 0.02 for t in total)


def test_display_order_is_stable_and_keeps_true_before_false() -> None:
    game = [(["a", "b", "c", "d"], 0), (["Faux", "Vrai"], 0), (["Vrai", "Faux"], 1)]
    orders = display_orders(game, seed="x")
    assert orders == display_orders(game, seed="x")
    assert orders[1:] == [[1, 0], [0, 1]]
