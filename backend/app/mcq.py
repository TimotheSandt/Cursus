"""Indices involontaires dans les QCM écrits par une IA (CUL-12, EXO-xx).

Les IA ont des tics qui trahissent la bonne réponse : elle est la plus longue, la seule
avec une précision entre parenthèses, ou un choix « toutes les réponses ». Ces règles sont
vérifiées à la validation (l'IA corrige alors sa réponse) ; la position de la bonne réponse
est, elle, mélangée à l'affichage. Les autres biais (mots repris de l'énoncé, nuances
seulement sur la bonne réponse, distracteurs absurdes…) sont décrits à l'IA dans `RULES`.
"""

import math
import re
from collections.abc import Sequence
from statistics import mean

# Consignes communes aux IA qui écrivent des QCM.
RULES = """QCM sans indice involontaire : on ne doit pas pouvoir trouver la bonne réponse sans
connaître le sujet.
- Tous les choix ont à peu près la même longueur et la même forme (même nature, même
  construction grammaticale, accordés avec l'énoncé) ; la bonne réponse n'est pas la plus
  longue ni la plus précise.
- Les précisions entre parenthèses sont permises, mais ne doivent pas signaler la bonne
  réponse : mets-en aussi sur des distracteurs, avec des commentaires aussi crédibles. Quand
  un seul choix a une précision (ou un seul n'en a pas), ce n'est la bonne réponse que de
  temps en temps, pas plus souvent que le hasard (1 fois sur 4 avec 4 choix). Les
  notations comme f(x) ou O(n) ne comptent pas.
- Pas de « toutes les réponses », « aucune de ces réponses », « A et B ».
- Les nuances (« souvent », « en général ») et les mots absolus (« toujours », « jamais »)
  sont répartis entre bonne réponse et distracteurs, pas réservés à l'une ou aux autres.
- La bonne réponse ne reprend pas un mot de l'énoncé que les distracteurs n'ont pas.
- Distracteurs plausibles (erreurs fréquentes), jamais absurdes ni drôles.
- L'ordre des choix est mélangé à l'affichage : ne compte pas sur la position."""

# Choix courts (nombres, dates, noms) : la longueur ne trahit rien.
SHORT = 15
# La bonne réponse est trop longue si elle dépasse la moyenne des autres de 50 %.
LONGER = 1.5

# Précision entre parenthèses, « Paris (capitale depuis 508) » : en fin de choix, précédée
# d'un espace et contenant au moins deux lettres de suite (« (WA) » compte). Les notations
# (f(x), cos(x), (sin x)², print("a")) ne comptent pas.
_ASIDE = re.compile(r"\s\([^()]*[^\W\d_]{2}[^()]*\)\s*[.?!]?\s*$")

_ALL_OR_NONE = re.compile(
    r"\b(toutes? (les|ces) (réponses|propositions)|aucune (des|de ces) (réponses|propositions)"
    r")\b"
    # « A et B » seulement quand c'est tout le choix : « Les points C et D » reste permis.
    r"|^\s*(les (réponses|propositions) )?[a-d] et [a-d]\s*\.?\s*$",
    re.IGNORECASE,
)


def cue_problems(choices: list[str], correct_index: int) -> list[str]:
    """Indices qui trahissent la bonne réponse (vide si aucun)."""
    if len(choices) < 3 or not 0 <= correct_index < len(choices):
        return []
    sizes = [len(c.strip()) for c in choices]
    right = sizes[correct_index]
    others = [s for i, s in enumerate(sizes) if i != correct_index]
    problems = []
    if right > SHORT and right > max(others) and right > LONGER * mean(others):
        problems.append(
            "la bonne réponse est nettement plus longue que les autres choix : donne-leur "
            "à peu près la même longueur"
        )
    if any(_ALL_OR_NONE.search(c) for c in choices):
        problems.append("pas de choix « toutes les réponses », « aucune » ou « A et B »")
    return problems


def lone_aside(choices: list[str]) -> int | None:
    """Index du choix qui est seul à avoir une précision entre parenthèses, ou seul à ne pas
    en avoir (None sinon, ou avec moins de 3 choix)."""
    if len(choices) < 3:
        return None
    aside = [bool(_ASIDE.search(c)) for c in choices]
    for flag in (True, False):
        if aside.count(flag) == 1:
            return aside.index(flag)
    return None


def aside_problems(quizzes: Sequence[tuple[list[str], int]]) -> list[str]:
    """Sur un ensemble de QCM (choix, bonne réponse) : le choix seul avec (ou seul sans)
    parenthèses ne doit pas être la bonne réponse plus souvent que le hasard. Une fois de
    temps en temps est permise ; c'est l'habitude qui trahit."""
    lone = [(lone_aside(c), i, len(c)) for c, i in quizzes]
    lone = [(at, i, n) for at, i, n in lone if at is not None]
    hits = sum(1 for at, i, _ in lone if at == i)
    allowed = math.ceil(sum(1 / n for _, _, n in lone) - 1e-9)
    if hits > allowed:
        return [
            f"le choix seul avec (ou seul sans) parenthèses est la bonne réponse {hits} fois "
            f"sur {len(lone)} : c'est un indice ; mets aussi des précisions sur des "
            "distracteurs, ou retire-les"
        ]
    return []
