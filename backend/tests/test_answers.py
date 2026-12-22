"""Correction côté serveur : mêmes cas que `frontend/src/lib/answers.test.ts`."""

from app.courses.answers import (
    answer_is_right,
    check_fill_blank,
    check_numeric,
    normalize_text,
    parse_number,
)
from app.courses.blocks import FillBlankBlock, NumericBlock, QuizBlock


def test_text_ignores_case_accents_and_punctuation() -> None:
    assert normalize_text("  Électron ! ") == "electron"
    assert normalize_text("loi d'Ohm") == "loi d ohm"
    assert check_fill_blank("electrons", ["Électrons", "les électrons"])
    assert check_fill_blank("Les électrons.", ["Électrons", "les électrons"])
    assert not check_fill_blank("", ["a"])
    assert not check_fill_blank("protons", ["électrons"])


def test_numbers_accept_the_french_comma_and_a_tolerance() -> None:
    assert parse_number("3,5") == 3.5
    assert parse_number("1 000") == 1000
    assert parse_number("abc") is None
    assert parse_number("") is None
    assert parse_number("inf") is None and parse_number("1_000") is None
    assert check_numeric("9,8", 9.81, 0.05)
    assert not check_numeric("9.7", 9.81, 0.05)
    assert check_numeric("0.3", 0.1 + 0.2, 0)
    assert not check_numeric("x", 1, 10)
    # L'interface ajoute l'unité à la réponse donnée.
    assert check_numeric("5,05 V", 5, 0.1, "V")
    assert not check_numeric("V", 5, 0.1, "V")


def test_each_kind_of_question_is_corrected() -> None:
    quiz = QuizBlock(
        type="quiz",
        question="Unité de la tension ?",
        choices=["Volt", "Ohm", "Ampère"],
        correct_index=0,
        explanation="Le volt.",
    )
    assert answer_is_right(quiz, "Volt") and not answer_is_right(quiz, "Ohm")
    assert not answer_is_right(quiz, "")
    blank = FillBlankBlock(
        type="fill_blank", prompt="En ___.", answers=["volts"], explanation="Le volt."
    )
    assert answer_is_right(blank, "Volts") and not answer_is_right(blank, "ohms")
    numeric = NumericBlock(
        type="numeric", prompt="U ?", answer=5, tolerance=0, unit=None, explanation="5."
    )
    assert answer_is_right(numeric, "5") and not answer_is_right(numeric, "6")
