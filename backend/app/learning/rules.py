"""Règles des mécaniques d'apprentissage : fonctions pures, testées sans base.

Pas de chrono, rien qui punit l'erreur : une erreur ne coûte jamais d'XP.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

# --- XP --------------------------------------------------------------------------------

XP_BASE = 10  # étape terminée pour la première fois
XP_PER_CORRECT = 5  # exercice juste du premier coup
XP_PERFECT = 10  # leçon sans faute (au moins un exercice)
XP_PASSED = 20  # test ou examen réussi pour la première fois
XP_REPLAY = 1  # étape refaite (une fois par jour et par étape) : bien moins que la 1re fois
XP_PER_IMPROVED = 1  # exercice de plus juste en refaisant une étape (au lieu de 5)
XP_LEVEL = 50  # niveau validé pour la première fois
XP_MISTAKE_REVIEW = 2  # erreur revue juste
XP_MISTAKE_FIXED = 10  # erreur corrigée (juste deux fois de suite)

# Une étape rapporte plus quand son niveau est élevé et son module difficile.
Difficulty = Literal["facile", "moyen", "difficile"]
DIFFICULTIES: tuple[Difficulty, ...] = ("facile", "moyen", "difficile")
# Niveau : de ×0,25 (débutant) à ×2 (expert), doublé à chaque niveau.
LEVEL_XP_FACTOR = {"debutant": 0.25, "intermediaire": 0.5, "avance": 1.0, "expert": 2.0}
DIFFICULTY_XP_FACTOR = {"facile": 0.8, "moyen": 1.0, "difficile": 1.25}
# Gains qui dépendent du travail de l'étape : multipliés. Les révisions d'erreurs et de
# cartes gardent leur barème.
SCALED_REASONS = frozenset({"lesson", "exercises", "perfect", "passed", "replay", "improved"})


def xp_factor(level: str | None, difficulty: str | None) -> float:
    """Multiplicateur d'une étape : niveau (×0,25 à ×2) fois difficulté du module (×0,8 à ×1,25)."""
    return LEVEL_XP_FACTOR.get(level or "", 1.0) * DIFFICULTY_XP_FACTOR.get(
        difficulty or "moyen", 1.0
    )


def scale_gains(gains: list[tuple[str, int]], factor: float) -> list[tuple[str, int]]:
    """Applique le multiplicateur aux gains de l'étape (arrondi, jamais moins de 1 XP)."""
    return [
        (r, max(1, int(a * factor + 0.5)) if r in SCALED_REASONS and a > 0 else a) for r, a in gains
    ]


def level_bonus(level: str | None) -> int:
    """Bonus de niveau validé : plus grand pour un niveau élevé."""
    return int(XP_LEVEL * LEVEL_XP_FACTOR.get(level or "", 1.0) + 0.5)


REASON_LABELS = {
    "lesson": "Étape terminée",
    "exercises": "Exercices justes",
    "perfect": "Bonus « sans faute »",
    "passed": "Réussi",
    "replay": "Étape refaite",
    "improved": "Meilleur score",
    "level": "Niveau validé",
    "mistake_review": "Erreur revue",
    "mistake_fixed": "Erreur corrigée",
    "culture": "Partie de culture G",
    "culture_answers": "Bonnes réponses",
    "culture_perfect": "Bonus « sans faute »",
    "culture_daily": "Défi du jour",
    "room_win": "Salon gagné",
    "card_review": "Carte revue",
    "quests_all": "Toutes les quêtes du jour",
}


def lesson_xp(
    *,
    correct: int,
    total: int,
    passed: bool | None,
    first_time: bool,
    previous_correct: int | None,
    previously_passed: bool,
    replayed_today: bool,
) -> list[tuple[str, int]]:
    """Gains d'une étape (leçon, test, résumé, examen), par raison.

    Première fois : base + exercices justes (+ sans faute, + réussite). Ensuite (refaire une
    section déjà faite, retenter un test) : bien moins, 1 XP par exercice gagné par rapport
    au meilleur score précédent et 1 XP de révision une fois par jour ; la première réussite
    d'un test rapporte toujours son bonus.
    """
    gains: list[tuple[str, int]] = []
    if first_time:
        gains.append(("lesson", XP_BASE))
        if correct:
            gains.append(("exercises", XP_PER_CORRECT * correct))
        if total and correct == total:
            gains.append(("perfect", XP_PERFECT))
    else:
        better = correct - (previous_correct or 0)
        if better > 0:
            gains.append(("improved", XP_PER_IMPROVED * better))
        if not replayed_today:
            gains.append(("replay", XP_REPLAY))
    if passed and not previously_passed:
        gains.append(("passed", XP_PASSED))
    return gains


# --- Niveau du joueur -------------------------------------------------------------------

# Passer du niveau n au niveau n + 1 demande 50 × n XP : 50, 100, 150… (de plus en plus long,
# mais chaque niveau reste à portée de quelques leçons).
PLAYER_STEP = 50
PLAYER_TITLES: tuple[tuple[int, str], ...] = (
    (1, "Curieux"),
    (5, "Apprenti"),
    (10, "Explorateur"),
    (15, "Chercheur"),
    (20, "Savant"),
    (30, "Érudit"),
    (40, "Sage"),
)


@dataclass(frozen=True)
class PlayerLevel:
    level: int
    title: str
    # XP déjà faits dans le niveau, et XP qu'il demande en tout.
    into: int
    needed: int


def player_level_start(level: int) -> int:
    """XP total qu'il faut pour atteindre un niveau (niveau 1 : 0)."""
    return PLAYER_STEP * level * (level - 1) // 2


def player_level(total_xp: int) -> PlayerLevel:
    """Niveau du compte d'après ses XP en tout (jamais en baisse : une erreur ne coûte rien)."""
    level = 1
    while player_level_start(level + 1) <= total_xp:
        level += 1
    title = next(t for lv, t in reversed(PLAYER_TITLES) if level >= lv)
    start = player_level_start(level)
    return PlayerLevel(level, title, total_xp - start, player_level_start(level + 1) - start)


# --- Quêtes du jour ----------------------------------------------------------------------

QUEST_XP = 10  # chaque quête finie
QUESTS_ALL_XP = 20  # les trois quêtes du jour finies (le « coffre »)


@dataclass(frozen=True)
class Quest:
    code: str
    title: str
    icon: str
    target: int


QUESTS: tuple[Quest, ...] = (
    Quest("etapes", "Terminer 2 étapes", "🧭", 2),
    Quest("sans-faute", "Finir une leçon sans faute", "🎯", 1),
    Quest("revisions", "Revoir 3 erreurs ou cartes", "🔁", 3),
    Quest("culture", "Jouer une partie de culture G", "🧠", 1),
)
QUEST_BY_CODE = {q.code: q for q in QUESTS}


def quest_reason(code: str) -> str:
    return f"quest_{code}"


def daily_quests(day: date) -> list[Quest]:
    """Les trois quêtes d'un jour : toujours « terminer 2 étapes », puis deux autres qui
    changent chaque jour (les mêmes toute la journée)."""
    others = QUESTS[1:]
    skipped = day.toordinal() % len(others)
    return [QUESTS[0], *(q for i, q in enumerate(others) if i != skipped)]


def quest_progress(quest: Quest, events: list[tuple[str, int | None]]) -> int:
    """Avancement d'une quête d'après les gains d'XP du jour (raison, étape)."""
    if quest.code == "etapes":
        return len({lesson for reason, lesson in events if reason in ("lesson", "replay")})
    if quest.code == "sans-faute":
        return sum(1 for reason, _ in events if reason == "perfect")
    if quest.code == "revisions":
        return sum(1 for reason, _ in events if reason in ("mistake_review", "card_review"))
    if quest.code == "culture":
        return sum(1 for reason, _ in events if reason == "culture")
    return 0


# --- Série de jours ---------------------------------------------------------------------

STREAK_FREEZE_EVERY = 7  # un gel gagné tous les 7 jours d'affilée
STREAK_FREEZE_MAX = 2


@dataclass(frozen=True)
class Streak:
    current: int
    best: int
    freezes: int  # gels en réserve
    active_today: bool
    frozen_days: int  # jours manqués couverts par un gel (série en cours)


def streak(days: Iterable[date], today: date) -> Streak:
    """Série de jours d'affilée avec au moins un gain d'XP.

    Un gel protège un jour manqué (la série ne monte pas, mais ne casse pas). On en gagne
    un tous les 7 jours d'affilée, jusqu'à 2 en réserve. Aujourd'hui n'est pas encore
    manqué tant que la journée n'est pas finie.
    """
    active = {d for d in days if d <= today}
    if not active:
        return Streak(0, 0, 0, False, 0)
    current = best = freezes = frozen = 0
    day = min(active)
    while day <= today:
        if day in active:
            current += 1
            best = max(best, current)
            if current % STREAK_FREEZE_EVERY == 0:
                freezes = min(STREAK_FREEZE_MAX, freezes + 1)
        elif day != today:
            if current and freezes:
                freezes -= 1
                frozen += 1
            else:
                current = 0
                frozen = 0
        day += timedelta(days=1)
    return Streak(current, best, freezes, today in active, frozen)


# --- Carnet d'erreurs -------------------------------------------------------------------

FIX_STREAK = 2  # juste deux fois de suite : corrigée
FIRST_DELAY = 1  # une erreur revient le lendemain
AFTER_RIGHT_DELAY = 3  # juste une fois : elle revient trois jours plus tard


@dataclass(frozen=True)
class Review:
    status: Literal["open", "fixed"]
    streak: int
    due: date


def review_mistake(streak_before: int, correct: bool, today: date) -> Review:
    """Nouvel état d'une erreur après une révision (ou un nouvel essai dans la leçon)."""
    if not correct:
        return Review("open", 0, today + timedelta(days=FIRST_DELAY))
    after = streak_before + 1
    if after >= FIX_STREAK:
        return Review("fixed", after, today)
    return Review("open", after, today + timedelta(days=AFTER_RIGHT_DELAY))


# --- Maîtrise par notion ----------------------------------------------------------------

Mastery = Literal["a_venir", "decouverte", "competent", "maitrise"]
MASTERY_ORDER: tuple[Mastery, ...] = ("a_venir", "decouverte", "competent", "maitrise")
PASS_RATIO = 0.7

_STOP = set(
    "dans avec pour sans sous plus moins entre leur leurs cette ces des les une un du de la le "
    "et ou en au aux sur par".split()
)


def _words(text: str) -> set[str]:
    plain = unicodedata.normalize("NFD", text.lower())
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    # Racine grossière : 5 premières lettres (« dérivées » ≈ « dérivation »).
    return {w[:5] for w in re.findall(r"[a-z0-9]+", plain) if len(w) > 3 and w not in _STOP}


def notions_of_text(notions: list[str], text: str) -> list[str]:
    """Notions dont un mot significatif apparaît dans `text` (cours d'avant le jalon)."""
    found = _words(text)
    return [n for n in notions if _words(n) & found]


def match_notions(proposed: list[str], level_notions: list[str]) -> list[str]:
    """Rattache les notions proposées par l'IA à celles de l'étape (même nom ou mots communs)."""
    by_key = {n.casefold().strip(): n for n in level_notions}
    found: list[str] = []
    for name in proposed:
        exact = by_key.get(name.casefold().strip())
        matches = [exact] if exact else notions_of_text(level_notions, name)
        for n in matches:
            if n not in found:
                found.append(n)
    return found


@dataclass(frozen=True)
class StepResult:
    """Ce qu'on sait d'une étape (leçon ou test) liée à une notion."""

    done: bool
    correct: int = 0
    total: int = 0
    passed: bool | None = None  # test : réussi ou non ; leçon : None


def mastery(
    lessons: list[StepResult],
    tests: list[StepResult],
    *,
    level_validated: bool,
    open_mistakes: int,
) -> Mastery:
    """Niveau de maîtrise d'une notion (comme Khan Academy, sans perte de points).

    - à venir : rien de fait sur cette notion ;
    - découverte : au moins une leçon de la notion faite ;
    - compétent : toutes ses leçons faites, avec au moins 70 % d'exercices justes ;
    - maîtrisé : compétent et test du module réussi (ou niveau validé), sans erreur à revoir.
    Un niveau validé par son résumé express ou son examen rend ses notions maîtrisées, sauf
    erreur encore à revoir (alors compétent).
    """
    if level_validated:
        return "competent" if open_mistakes else "maitrise"
    if not lessons:
        # Notion sans leçon reconnue : on ne sait pas, elle attend la validation du niveau.
        return "a_venir"
    done = [s for s in lessons if s.done]
    if not done:
        return "a_venir"
    if len(done) < len(lessons):
        return "decouverte"
    correct = sum(s.correct for s in done)
    total = sum(s.total for s in done)
    if total and correct < PASS_RATIO * total:
        return "decouverte"
    if tests and all(t.passed for t in tests) and not open_mistakes:
        return "maitrise"
    return "competent"


# --- Badges -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Badge:
    code: str
    title: str
    description: str
    icon: str
    stat: str
    threshold: int


BADGES: tuple[Badge, ...] = (
    Badge("premiers-pas", "Premiers pas", "Terminer une première leçon.", "👣", "lessons", 1),
    Badge("assidu", "Assidu", "Terminer 25 leçons.", "📚", "lessons", 25),
    Badge("sans-faute", "Sans faute", "Une leçon sans aucune erreur.", "🎯", "perfect", 1),
    Badge("precision", "Main sûre", "10 leçons sans faute.", "🏹", "perfect", 10),
    Badge("serie-3", "Ça chauffe", "3 jours d'affilée.", "🔥", "best_streak", 3),
    Badge("serie-7", "Une semaine", "7 jours d'affilée.", "🗓️", "best_streak", 7),
    Badge("serie-30", "Un mois", "30 jours d'affilée.", "🌋", "best_streak", 30),
    Badge("objectif", "Objectif atteint", "Atteindre l'objectif du jour.", "☀️", "goal_days", 1),
    Badge("objectif-7", "Régulier", "Atteindre l'objectif 7 jours.", "🌞", "goal_days", 7),
    Badge("premier-boss", "Premier boss vaincu", "Valider un niveau.", "🏰", "levels", 1),
    Badge("explorateur", "Explorateur", "Finir tout un cours.", "🧭", "courses", 1),
    Badge("rattrapage", "Rattrapage", "Corriger une erreur du carnet.", "🩹", "fixed", 1),
    Badge("resilient", "Se tromper pour apprendre", "Corriger 10 erreurs.", "💪", "fixed", 10),
    Badge("notion", "Première notion", "Maîtriser une notion.", "⭐", "notions", 1),
    Badge("notions-10", "Constellation", "Maîtriser 10 notions.", "🌌", "notions", 10),
    Badge("curieux", "Curieux", "Finir une partie de culture G.", "🧠", "culture_quizzes", 1),
    Badge(
        "encyclopedie",
        "Encyclopédie",
        "200 questions de culture G différentes trouvées.",
        "📜",
        "culture_correct",
        200,
    ),
    Badge("xp-1000", "Mille points", "Gagner 1 000 XP.", "💎", "xp", 1000),
    Badge("quetes", "Aventurier", "Finir les trois quêtes d'un jour.", "🗝️", "quest_days", 1),
    Badge("quetes-7", "Chasseur de quêtes", "Finir les quêtes 7 jours.", "🏆", "quest_days", 7),
    Badge("niveau-10", "Explorateur confirmé", "Atteindre le niveau 10.", "🎖️", "player_level", 10),
)

BADGE_BY_CODE = {b.code: b for b in BADGES}


def earned_badges(stats: dict[str, int]) -> set[str]:
    """Codes des badges dont le seuil est atteint."""
    return {b.code for b in BADGES if stats.get(b.stat, 0) >= b.threshold}
