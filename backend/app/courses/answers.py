"""Correction des exercices à réponse fermée (QCM, texte à trous, valeur numérique).

Même règles que `frontend/src/lib/answers.ts` (à garder synchronisés) : sert quand un score
compte (XP, meilleur score) et ne doit pas être pris au client.
"""

import math
import re
import unicodedata

from app.courses.blocks import FillBlankBlock, NumericBlock, QuizBlock

_PUNCT = re.compile(r"[\s.,;:!?'\"’«»()-]+")


def normalize_text(value: str) -> str:
    """Casse, accents et ponctuation ignorés."""
    plain = "".join(c for c in unicodedata.normalize("NFD", value) if not unicodedata.combining(c))
    return _PUNCT.sub(" ", plain.lower()).strip()


def parse_number(value: str) -> float | None:
    """Accepte la virgule décimale française ; None si ce n'est pas un nombre fini."""
    cleaned = re.sub(r"\s", "", value.strip()).replace(",", ".", 1)
    if not cleaned or "_" in cleaned:
        return None
    try:
        number = float(cleaned)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def check_fill_blank(given: str, answers: list[str]) -> bool:
    plain = normalize_text(given)
    return bool(plain) and any(normalize_text(a) == plain for a in answers)


def check_numeric(given: str, answer: float, tolerance: float, unit: str | None = None) -> bool:
    text = given.strip()
    # L'interface envoie « valeur unité » quand la question a une unité.
    if unit and text.endswith(unit.strip()):
        text = text[: len(text) - len(unit.strip())]
    value = parse_number(text)
    if value is None:
        return False
    # Petite marge pour les erreurs d'arrondi flottant.
    return abs(value - answer) <= tolerance + 1e-9 * max(1.0, abs(answer))


def answer_is_right(block: QuizBlock | FillBlankBlock | NumericBlock, given: str) -> bool:
    """Vrai si `given` (le texte du choix pour un QCM) est une bonne réponse au bloc."""
    if isinstance(block, QuizBlock):
        return given == block.choices[block.correct_index]
    if isinstance(block, FillBlankBlock):
        return check_fill_blank(given, block.answers)
    return check_numeric(given, block.answer, block.tolerance, block.unit)
