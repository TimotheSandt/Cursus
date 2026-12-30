"""Règles des mots de passe choisis par les élèves (ACC-08)."""

import re

from zxcvbn import zxcvbn

# Longueur demandée, et celle qui reste quand l'administrateur autorise les mots de passe faibles.
MIN_LENGTH = 12
WEAK_MIN_LENGTH = 4
MAX_LENGTH = 200

# Note de zxcvbn, de 0 à 4. À partir de 3 : plus de 10^8 essais pour le deviner.
_MIN_SCORE = 3
# zxcvbn refuse les textes plus longs ; le début suffit pour juger.
_SCORED_LENGTH = 72
# Mots trop attendus ici et absents de ses listes, surtout anglaises.
_COMMON = (
    "cursus motdepasse mdp azerty azertyuiop qsdfgh qsdfghjklm wxcvbn bonjour salut bienvenue "
    "soleil doudou loulou chouchou jetaime chocolat marseille paris france coucou secret"
).split()


class WeakPassword(Exception):
    """Mot de passe refusé ; le message dit pourquoi."""


def min_length(allow_weak: bool) -> int:
    return WEAK_MIN_LENGTH if allow_weak else MIN_LENGTH


def check(password: str, allow_weak: bool, *personal: str | None) -> None:
    """Refuse un mot de passe trop court ou facile à deviner. `personal` : e-mail et pseudo du
    compte, que quelqu'un essaierait en premier. Lève WeakPassword."""
    shortest = min_length(allow_weak)
    if len(password) < shortest:
        raise WeakPassword(f"Mot de passe trop court : {shortest} caractères au moins.")
    if allow_weak:
        return
    words = [w for text in personal if text for w in re.split(r"[\W_]+", text) if len(w) > 2]
    whole = [text for text in personal if text]
    result = zxcvbn(password[:_SCORED_LENGTH], user_inputs=[*_COMMON, *words, *whole])
    if result["score"] < _MIN_SCORE:
        raise WeakPassword(
            "Mot de passe trop facile à deviner : évite les mots seuls, les suites, les dates, "
            "ton pseudo et ton e-mail. Quatre mots sans rapport font un bon mot de passe."
        )
