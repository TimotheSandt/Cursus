"""Règles de la culture générale : fonctions pures, testées sans base."""

import hashlib
import math
import random
import re
import unicodedata
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

QUIZ_SIZE = 10
MIN_LEVEL, MAX_LEVEL = 1, 3
LEVEL_LABELS = {1: "Facile", 2: "Moyen", 3: "Difficile"}
# Difficulté choisie au lancement (CUL-24) : une seule du début à la fin, ou « croissante ».
# « niveau » : adaptée au niveau du compte dans le thème.
FIXED = {"facile": 1, "moyen": 2, "difficile": 3}
RISING, BY_LEVEL = "croissante", "niveau"
# Fin d'une partie de thème : au moins UP bonnes réponses fait monter, au plus DOWN descendre.
LEVEL_UP, LEVEL_DOWN = 8, 4

XP_QUIZ = 5  # partie terminée
XP_PER_CORRECT = 2  # bonne réponse
XP_PERFECT = 5  # 10 sur 10
XP_DAILY = 10  # défi du jour terminé

# Signalements de comptes différents qui retirent une question pour tous.
REPORTS_TO_HIDE = 2

# Notes d'intérêt d'une question (CUL-13) et leur poids.
RATING_WEIGHT = {"interessant": 1, "moyen": 0, "pas_interessant": -1}


def interest(ratings: Sequence[str]) -> float | None:
    """Intérêt moyen, de -1 (rien ne plaît) à 1 (tout plaît) ; None sans note."""
    if not ratings:
        return None
    return sum(RATING_WEIGHT[r] for r in ratings) / len(ratings)


def by_interest(
    candidates: Sequence[tuple[int, str, str]],
    themes: dict[str, float],
    topics: dict[str, float],
) -> list[int]:
    """Ordonne des questions (id, thème, sujet de cours normalisé) : d'abord celles des thèmes
    et sujets qui plaisent, en dernier celles qui ne plaisent pas. L'ordre reçu (mélangé)
    départage les égalités ; l'intérêt est arrondi pour que de petits écarts n'y touchent pas."""

    def score(item: tuple[int, str, str]) -> float:
        _, theme, topic = item
        return round(themes.get(theme, 0.0) + 2 * topics.get(topic or "", 0.0), 1)

    return [qid for qid, _, _ in sorted(candidates, key=score, reverse=True)]


def normalize(text: str) -> str:
    """Minuscules, sans accents ni ponctuation, espaces simples."""
    plain = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain).split())


def fingerprint(question: str) -> str:
    """Empreinte d'une question : écarte les doublons qui ne diffèrent que par la forme
    (texte normalisé complet, haché : 64 caractères)."""
    text = normalize(question)
    # Vide pour un texte sans lettres ni chiffres : `store` l'écarte.
    return hashlib.sha256(text.encode()).hexdigest() if text else ""


def level_mix(level: int) -> dict[int, int]:
    """Nombre de questions par difficulté dans une partie de thème au niveau `level` :
    6 au niveau, 2 en dessous, 2 au-dessus (reportées au niveau quand elles n'existent pas)."""
    mix = {level: QUIZ_SIZE - 4}
    for other in (level - 1, level + 1):
        if MIN_LEVEL <= other <= MAX_LEVEL:
            mix[other] = 2
        else:
            mix[level] += 2
    return mix


def rising_mix(size: int = QUIZ_SIZE) -> dict[int, int]:
    """Du plus facile au plus difficile : 3 faciles, 4 moyennes et 3 difficiles sur 10."""
    ends = (size * 3 + 5) // 10
    return {1: ends, 2: size - 2 * ends, 3: ends}


def quiz_mix(difficulty: str, size: int = QUIZ_SIZE) -> dict[int, int]:
    """Nombre de questions par difficulté pour la difficulté choisie."""
    return {FIXED[difficulty]: size} if difficulty in FIXED else rising_mix(size)


def only_level(wanted: dict[int, int]) -> int | None:
    """La difficulté demandée quand il n'y en a qu'une."""
    return next(iter(wanted)) if len(wanted) == 1 else None


def rest_of(wanted: dict[int, int], have: Counter[int]) -> dict[int, int]:
    """Ce qu'il reste à prendre par difficulté quand `have` est déjà choisi. Trop d'une
    difficulté : c'est la plus demandée qui cède la place."""
    left = {d: max(0, n - have[d]) for d, n in wanted.items()}
    for _ in range(sum(left.values()) - max(0, sum(wanted.values()) - have.total())):
        left[max(left, key=lambda d: left[d])] -= 1
    return left


def insert_rising(ids: Sequence[int], levels: dict[int, int], new: int) -> list[int]:
    """Ajoute une question avant la première qui est plus difficile, sans toucher à l'ordre
    des autres."""
    at = next((i for i, q in enumerate(ids) if levels[q] > levels[new]), len(ids))
    return [*ids[:at], new, *ids[at:]]


def to_write(
    have: Counter[int], wanted: dict[int, int], need: int, *, balance: bool = True
) -> int | None:
    """Ce qu'il manque pour prendre `need` questions en suivant `wanted`, sachant qu'on en a
    `have` par difficulté : None (rien), une difficulté, ou 0 (de toutes). Avec `balance`, il
    manque aussi quelque chose quand une difficulté qui compte (un quart des questions ou plus)
    n'a pas la moitié de ce qu'il en faut."""
    only = only_level(wanted)
    if only is not None:
        return only if have[only] < need else None
    if have.total() < need:
        return 0
    if not balance:
        return None
    size = sum(wanted.values())
    short = [d for d, n in wanted.items() if 4 * n >= size and have[d] < (min(n, need) + 1) // 2]
    if not short:
        return None
    return short[0] if len(short) == 1 else 0


def max_batches(size: int, batch: int) -> int:
    """Lots à écrire au plus pour une partie : un de plus que nécessaire, car la vérification
    écarte des questions."""
    return math.ceil(size / batch) + 1


def rising_order(levels: dict[int, int], rates: dict[int, tuple[int, int]]) -> dict[int, int]:
    """Questions (id → difficulté) de la plus facile à la plus difficile ; à difficulté égale,
    celles que les joueurs trouvent le plus souvent d'abord. `rates` : (justes, réponses) ;
    peu de réponses pèsent peu, comme si 3 joueurs sur 5 avaient déjà trouvé."""

    def key(qid: int) -> tuple[int, float]:
        good, count = rates.get(qid, (0, 0))
        return levels[qid], -(good + 3) / (count + 5)

    return {qid: levels[qid] for qid in sorted(levels, key=key)}


def pick(
    candidates: Sequence[tuple[int, int]], wanted: dict[int, int], size: int = QUIZ_SIZE
) -> list[int]:
    """Choisit `size` questions parmi `candidates` (id, difficulté), dans l'ordre donné
    (les préférées d'abord), en suivant `wanted` ; il en manque d'une difficulté : on prend
    les plus proches. Renvoie les ids, mélangés par difficulté croissante."""
    chosen: list[tuple[int, int]] = []
    used: set[int] = set()
    for difficulty, count in wanted.items():
        for qid, d in candidates:
            if count == 0:
                break
            if d == difficulty and qid not in used:
                chosen.append((qid, d))
                used.add(qid)
                count -= 1
    if len(chosen) < size:
        center = sum(d * n for d, n in wanted.items()) / max(1, sum(wanted.values()))
        rest = sorted(
            ((qid, d) for qid, d in candidates if qid not in used),
            key=lambda c: abs(c[1] - center),
        )
        chosen += rest[: size - len(chosen)]
    return [qid for qid, _ in sorted(chosen[:size], key=lambda c: c[1])]


def depth_weight(depth: int) -> float:
    """Part des questions prises à chaque niveau de sujets (ordre de grandeur donné par Timothe) :
    80 % au niveau choisi, 15 % juste en dessous, 3 % ensuite, puis de moins en moins."""
    return 80.0 if depth == 0 else 15.0 / 5 ** (depth - 1)


def draw_depths(available: Sequence[bool], rng: random.Random, size: int = QUIZ_SIZE) -> list[int]:
    """Nombre de questions à prendre par niveau : tiré au sort question par question, car
    arrondir sur 10 questions ne prendrait jamais rien aux niveaux profonds."""
    counts = [0] * len(available)
    weights = [depth_weight(d) if ok else 0.0 for d, ok in enumerate(available)]
    if any(weights):
        for depth in rng.choices(range(len(available)), weights, k=size):
            counts[depth] += 1
    return counts


def next_level(level: int, correct: int, total: int = QUIZ_SIZE) -> int:
    """Niveau du thème après une partie de thème."""
    if total < QUIZ_SIZE:
        return level
    if correct >= LEVEL_UP:
        return min(MAX_LEVEL, level + 1)
    if correct <= LEVEL_DOWN:
        return max(MIN_LEVEL, level - 1)
    return level


def quiz_xp(correct: int, total: int, daily: bool) -> list[tuple[str, int]]:
    """XP d'une partie terminée, par raison."""
    gains = [("culture", XP_QUIZ)]
    if correct:
        gains.append(("culture_answers", XP_PER_CORRECT * correct))
    if total and correct == total:
        gains.append(("culture_perfect", XP_PERFECT))
    if daily:
        gains.append(("culture_daily", XP_DAILY))
    return gains


@dataclass(frozen=True)
class Ranking:
    players: int
    average: float
    # Part des autres joueurs qui ont fait moins bien (0 à 100), None si personne d'autre.
    beaten: int | None


def ranking(mine: int, others: Sequence[int]) -> Ranking:
    """Place d'un score parmi ceux des autres joueurs du défi du jour."""
    scores = [mine, *others]
    beaten = round(100 * sum(1 for s in others if s < mine) / len(others)) if others else None
    return Ranking(players=len(scores), average=sum(scores) / len(scores), beaten=beaten)
