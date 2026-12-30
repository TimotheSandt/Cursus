"""Indices involontaires dans les QCM écrits par une IA (CUL-12, EXO-xx).

Les IA ont des tics qui trahissent la bonne réponse : elle est la plus longue, la seule
avec une précision entre parenthèses, ou un choix « toutes les réponses ». Le dernier est
refusé à chaque QCM ; les deux premiers sont permis de temps en temps (une fausse réponse
est parfois la plus longue, ou la seule avec une précision) et vérifiés sur un ensemble de
QCM : c'est l'habitude qui trahit. La position de la bonne réponse est, elle, tirée au sort
et équilibrée à l'affichage (`display_orders`, `quizOrders` côté web).
Les autres biais (mots repris de l'énoncé, nuances seulement sur la bonne réponse,
distracteurs absurdes…) sont décrits à l'IA dans `RULES`.
"""

import math
import random
import re
from collections.abc import Callable, Sequence
from statistics import mean

# Consignes communes aux IA qui écrivent des QCM.
RULES = """QCM sans indice involontaire : on ne doit pas pouvoir trouver la bonne réponse sans
connaître le sujet.
- Tous les choix ont la même forme (même nature, même construction grammaticale, accordés
  avec l'énoncé) et des longueurs proches. Comme pour les parenthèses : la bonne réponse
  peut être la plus longue de temps en temps, mais pas plus souvent que le hasard ; une
  fausse réponse est aussi parfois la plus longue ou la plus précise.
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
    """Indices qui trahissent la bonne réponse à coup sûr, dans un seul QCM (vide si aucun).
    La longueur et les parenthèses se vérifient sur un ensemble : `aside_problems`."""
    if len(choices) < 3 or not 0 <= correct_index < len(choices):
        return []
    problems = []
    if any(_ALL_OR_NONE.search(c) for c in choices):
        problems.append("pas de choix « toutes les réponses », « aucune » ou « A et B »")
    return problems


def longest(choices: list[str]) -> int | None:
    """Index du choix nettement plus long que les autres (None sinon, avec moins de 3 choix,
    ou pour des choix courts : nombres, dates, noms)."""
    if len(choices) < 3:
        return None
    sizes = [len(c.strip()) for c in choices]
    top = max(range(len(sizes)), key=lambda i: sizes[i])
    others = [s for i, s in enumerate(sizes) if i != top]
    if sizes[top] > SHORT and sizes[top] > max(others) and sizes[top] > LONGER * mean(others):
        return top
    return None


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


def _habit(
    quizzes: Sequence[tuple[list[str], int]], find: Callable[[list[str]], int | None]
) -> tuple[int, int] | None:
    """(fois, sur combien) quand le choix repéré par `find` est la bonne réponse plus souvent
    que le hasard ; None sinon. Une fois de temps en temps est permise."""
    marked = [(at, i, len(c)) for c, i in quizzes if (at := find(c)) is not None]
    hits = sum(1 for at, i, _ in marked if at == i)
    allowed = math.ceil(sum(1 / n for _, _, n in marked) - 1e-9)
    return (hits, len(marked)) if hits > allowed else None


def aside_problems(quizzes: Sequence[tuple[list[str], int]]) -> list[str]:
    """Sur un ensemble de QCM (choix, bonne réponse) : le choix seul avec (ou seul sans)
    parenthèses, et le choix nettement le plus long, ne doivent pas être la bonne réponse
    plus souvent que le hasard. Une fois de temps en temps est permise ; c'est l'habitude
    qui trahit."""
    problems = []
    if found := _habit(quizzes, lone_aside):
        problems.append(
            f"le choix seul avec (ou seul sans) parenthèses est la bonne réponse {found[0]} "
            f"fois sur {found[1]} : c'est un indice ; mets aussi des précisions sur des "
            "distracteurs, ou retire-les"
        )
    if found := _habit(quizzes, longest):
        problems.append(
            f"le choix nettement le plus long est la bonne réponse {found[0]} fois sur "
            f"{found[1]} : c'est un indice ; rapproche les longueurs, ou fais parfois d'une "
            "fausse réponse la plus longue"
        )
    return problems


def display_orders(quizzes: Sequence[tuple[list[str], int]], seed: str) -> list[list[int]]:
    """Ordre d'affichage des choix de chaque QCM (choix, bonne réponse) d'une partie : indices
    des choix, dans l'ordre où les montrer.

    La place de la bonne réponse est tirée au sort parmi celles qui ont le moins servi depuis
    le début de la partie (à une près) : aucune place ne domine, et rien n'est prévisible.
    « Vrai » passe toujours avant « Faux ». Même `seed`, même partie : mêmes ordres."""
    orders = []
    used: dict[int, list[int]] = {}
    for number, (choices, correct) in enumerate(quizzes):
        labels = [c.strip().casefold() for c in choices]
        if sorted(labels) == ["faux", "vrai"]:
            orders.append([labels.index("vrai"), labels.index("faux")])
            continue
        # La bonne réponse entre dans la graine : l'ordre ne se recalcule pas sans la connaître.
        rng = random.Random(f"{seed}/{number}/{correct}/{choices}")
        counts = used.setdefault(len(choices), [0] * len(choices))
        least = min(counts)
        place = rng.choice([p for p, n in enumerate(counts) if n <= least + 1])
        counts[place] += 1
        order = [i for i in range(len(choices)) if i != correct]
        rng.shuffle(order)
        order.insert(place, correct)
        orders.append(order)
    return orders
