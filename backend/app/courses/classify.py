"""Carte du savoir : grands domaines (liste fixe) ; la discipline est un texte libre."""

from typing import Literal

Domain = Literal[
    "sciences", "ingenierie", "programmation", "arts", "langues", "sciences_humaines", "autre"
]

DOMAINS: dict[str, str] = {
    "sciences": "Sciences",
    "ingenierie": "Ingénierie",
    "programmation": "Programmation",
    "arts": "Arts",
    "langues": "Langues",
    "sciences_humaines": "Sciences humaines",
    "autre": "Autres savoirs",
}


def clean_discipline(name: str | None) -> str | None:
    """« mathématiques » → « Mathématiques » ; vide → None."""
    text = " ".join((name or "").split())[:100]
    return text[:1].upper() + text[1:] if text else None
