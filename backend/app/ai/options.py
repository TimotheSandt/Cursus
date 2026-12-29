"""Choix d'IA envoyés par l'interface : rôle (connexion + modèle) et paramètres avancés
d'un cours. Sans dépendance aux routes, pour être utilisés par les schémas des cours."""

from pydantic import BaseModel, Field, model_validator

from app.ai.roles import (
    LEVELS,
    MAX_REVIEW_ITERATIONS,
    GenerationUnit,
    LevelName,
    ReviewScope,
)


class RoleIn(BaseModel):
    connection_id: int
    model: str | None = Field(default=None, max_length=200, pattern=r"^\S*$")


def check_levels(start: str | None, end: str | None) -> None:
    if start is not None and end is not None and LEVELS.index(end) < LEVELS.index(start):
        raise ValueError("le niveau de fin doit être au moins le niveau de début")


class CourseAIOptions(BaseModel):
    """Paramètres avancés d'un cours : remplacent les réglages du compte pour ce cours.
    Un champ absent (None) reprend le réglage du compte."""

    # Cours écrit depuis l'app Claude de l'élève (voir app/claude_app), pas par le serveur.
    claude_app: bool | None = None
    main: RoleIn | None = None
    light: RoleIn | None = None
    review: RoleIn | None = None
    # False : pas d'IA économique (ou pas de relecture) pour ce cours.
    use_light: bool | None = None
    use_review: bool | None = None
    light_min_level: LevelName | None = None
    light_max_level: LevelName | None = None
    light_auto: bool | None = None
    review_auto: bool | None = None
    review_iterations: int | None = Field(default=None, ge=0, le=MAX_REVIEW_ITERATIONS)
    review_scope: ReviewScope | None = None
    generation_unit: GenerationUnit | None = None

    @model_validator(mode="after")
    def _check_range(self) -> "CourseAIOptions":
        check_levels(self.light_min_level, self.light_max_level)
        return self
