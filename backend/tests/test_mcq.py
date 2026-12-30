"""Indices involontaires dans les QCM écrits par une IA."""

import asyncio
import re
from typing import Any

import pytest

from app.ai.base import AIError
from app.ai.base import generate as ask
from app.courses import prompts
from app.courses.blocks import LessonContent, QuizBlock, rank_defects
from app.culture import generate
from app.mcq import (
    RULES,
    aside_problems,
    cue_problems,
    display_orders,
    lone_aside,
    longest,
    rank_problems,
    rank_prompt,
    spread_ranks,
    value_rank,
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


YEARS = ["1914", "1918", "1939", "1945"]


def test_value_rank() -> None:
    assert [value_rank(YEARS, i) for i in range(4)] == [0, 1, 2, 3]
    assert value_rank(["12", "10", "16", "14"], 1) == 0
    assert value_rank(["42,195 km", "40 km", "45 km", "41,5 km"], 0) == 2
    assert value_rank(["1 200 habitants", "950 habitants", "10 000 habitants"], 2) == 2
    assert value_rank(["1 million", "3 millions", "2 millions"], 0) == 0
    assert value_rank(["En 1789", "En 1799", "En 1804"], 2) == 2
    assert value_rank(["-5 °C", "0 °C", "5 °C"], 0) == 0
    # Pas comparables, ou pas des nombres.
    assert value_rank(["3 étapes", "3D", "2 jours", "2 mois"], 0) is None
    assert value_rank(["Paris", "Rome", "Lima"], 0) is None
    assert value_rank(["10^2", "10^3", "10^4"], 0) is None
    assert value_rank(["12", "14"], 0) is None


def test_right_value_always_in_the_middle_is_a_cue() -> None:
    assert rank_problems([(YEARS, 1), (YEARS, 2)]) == []  # trop peu pour juger
    assert "entre deux autres" in rank_problems([(YEARS, 1), (YEARS, 2), (YEARS, 1)])[0]
    assert "même rang" in rank_problems([(YEARS, 0)] * 3)[0]
    assert rank_problems([(YEARS, r) for r in (3, 1, 0, 2)]) == []
    # Les autres QCM ne comptent pas.
    assert rank_problems([(["a", "b", "c", "d"], 1)] * 5) == []


def test_drawn_ranks_are_spread_and_never_refused() -> None:
    for _ in range(300):
        found = re.search(r": ([\d, ]+)\. N'en", rank_prompt())
        assert found
        ranks = [int(r) for r in found[1].split(", ")]
        assert all(ranks.count(r) == 5 for r in range(4))
        # Une IA qui suit les rangs demandés n'est jamais reprise, quel que soit le nombre de QCM.
        assert all(rank_problems([(YEARS, r) for r in ranks[:n]]) == [] for n in range(21))


def test_stored_questions_with_a_middle_value_do_not_dominate() -> None:
    letters = (["a", "b", "c", "d"], 1)
    bank = [(YEARS, 1), (YEARS, 2), letters, (YEARS, 1), (YEARS, 0), (YEARS, 2)]
    out = spread_ranks(bank, lambda q: q)
    assert out == [(YEARS, 1), letters, (YEARS, 0), (YEARS, 2), (YEARS, 2), (YEARS, 1)]


class _Scripted:
    name = "script"

    def __init__(self, *answers: Any) -> None:
        self.answers = list(answers)
        self.prompts: list[str] = []

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        self.prompts.append(prompt)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def _numbers_lesson(*ranks: int) -> dict[str, Any]:
    return {
        "blocks": [
            {
                "type": "quiz",
                "question": f"Question {n} ?",
                "choices": YEARS,
                "correct_index": rank,
                "explanation": "Parce que.",
            }
            for n, rank in enumerate(ranks)
        ]
    }


def test_a_lesson_with_guessable_numbers_is_corrected_once_but_never_lost() -> None:
    def run(ai: _Scripted) -> list[int]:
        out = asyncio.run(ask(ai, "s", "p", LessonContent, wish=rank_defects))
        return [b.correct_index for b in out.blocks if isinstance(b, QuizBlock)]

    good = _Scripted(_numbers_lesson(0, 1, 3))
    assert run(good) == [0, 1, 3] and len(good.prompts) == 1
    fixed = _Scripted(_numbers_lesson(1, 2, 1), _numbers_lesson(1, 3, 0))
    assert run(fixed) == [1, 3, 0] and "entre deux autres" in fixed.prompts[1]
    # La correction échoue (réponse invalide, panne) : la première version, valide, est gardée.
    assert run(_Scripted(_numbers_lesson(1, 2, 1), {"blocks": []})) == [1, 2, 1]
    assert run(_Scripted(_numbers_lesson(1, 2, 1), AIError("panne"))) == [1, 2, 1]
