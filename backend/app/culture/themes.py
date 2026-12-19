"""Thèmes de culture générale."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    code: str
    label: str
    icon: str
    # Ce que couvre le thème, donné à l'IA.
    scope: str


THEMES: tuple[Theme, ...] = (
    Theme("histoire", "Histoire", "🏛️", "faits, dates, personnages et époques historiques"),
    Theme("geographie", "Géographie", "🌍", "pays, capitales, reliefs, fleuves, populations"),
    Theme("sciences", "Sciences", "🔬", "physique, chimie, astronomie, corps humain, inventions"),
    Theme("nature", "Nature et animaux", "🦉", "animaux, plantes, écosystèmes, météo"),
    Theme("arts", "Arts et littérature", "🎨", "peinture, architecture, livres, auteurs"),
    Theme("ecrans", "Cinéma et séries", "🎬", "films, séries, réalisateurs, animation"),
    Theme("musique", "Musique", "🎵", "compositeurs, genres, instruments, chansons"),
    Theme("sport", "Sport", "⚽", "disciplines, règles, compétitions, records"),
    Theme("societe", "Société et économie", "💼", "institutions, économie, entreprises, usages"),
    Theme("langue", "Langue française", "📖", "vocabulaire, expressions, orthographe, étymologie"),
)

THEME_BY_CODE = {t.code: t for t in THEMES}
THEME_CODES: tuple[str, ...] = tuple(t.code for t in THEMES)
