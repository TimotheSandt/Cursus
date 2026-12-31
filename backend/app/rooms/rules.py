"""Règles des salons de quiz (SAL-*) : fonctions pures, testées sans base."""

import secrets
from collections.abc import Sequence

# Sans 0/O, 1/I/L : un code se dicte et se recopie sans erreur.
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 6

MIN_PLAYERS, MAX_PLAYERS = 2, 12
MIN_QUESTIONS, MAX_QUESTIONS = 3, 30

READY_SECONDS = 4.0  # compte à rebours avant la première question
# Questions prêtes aussitôt : la partie part du clic de l'hôte. Au-delà (une IA a écrit), il
# la commence lui-même : personne n'est pris par surprise.
QUICK_START_SECONDS = 3.0
# Une réponse envoyée juste à temps peut arriver un peu tard (réseau).
ANSWER_GRACE = 0.7

# Sans nouvelles depuis ce délai, un joueur est montré absent et on ne l'attend plus.
PRESENT_SECONDS = 10.0
# Salon où plus personne n'est passé depuis ce temps : plus proposé sur les autres pages.
ACTIVE_SECONDS = 600.0
# Il joue la partie qui démarre s'il était là depuis moins longtemps que cela.
JOINS_GAME_SECONDS = 60.0

POINTS_CORRECT = 100
POINTS_SPEED = 50  # au plus, pour une réponse immédiate
FULL_SPEED_SECONDS = 2.0  # le temps de lire : bonus entier jusque-là

XP_WIN = 5  # salon gagné, en plus des XP d'une partie de culture G


def new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def clean_code(code: str) -> str:
    """Code tapé à la main : majuscules, sans espace ni tiret."""
    return code.strip().upper().replace(" ", "").replace("-", "")


def points(correct: bool, picked: float, validated: float, seconds: int) -> int:
    """Points d'une réponse validée : 100 si elle est juste, plus jusqu'à 50 selon la vitesse.
    La vitesse est la moyenne de deux moments : le clic sur la réponse et sa validation. Cliquer
    vite au hasard puis valider tard ne rapporte donc pas le bonus entier."""
    if not correct:
        return 0
    elapsed = (picked + validated) / 2
    late = max(0.0, elapsed - FULL_SPEED_SECONDS) / (seconds - FULL_SPEED_SECONDS)
    return POINTS_CORRECT + round(POINTS_SPEED * (1 - min(1.0, late)))


def ranks(scores: Sequence[int]) -> list[int]:
    """Place de chaque score (1 = premier) ; à égalité, même place."""
    return [1 + sum(1 for other in scores if other > s) for s in scores]
