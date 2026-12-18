"""Schémas des plans produits par l'IA : découpage du cours en niveaux, puis plan d'un niveau."""

from typing import ClassVar

from pydantic import BaseModel, Field, model_validator

from app.courses.schemas import LEVEL_ORDER, Level

# Étapes intermédiaires possibles en plus d'une étape par niveau de base.
MAX_EXTRA_STEPS = 3


class LevelOutline(BaseModel):
    """Une étape du cours : niveau de base, titre et notions qui lui sont propres."""

    level: Level
    title: str
    description: str
    notions: list[str] = Field(min_length=2)


class CourseOutline(BaseModel):
    """Découpage du cours en niveaux bien séparés, du plus simple au plus difficile."""

    # Plage demandée, fixée par `for_range` (aucune contrainte sur la classe de base).
    REQUIRED: ClassVar[tuple[str, ...]] = ()

    title: str
    description: str
    levels: list[LevelOutline]

    @model_validator(mode="after")
    def _check(self) -> "CourseOutline":
        if not self.levels:
            raise ValueError("le cours doit contenir au moins un niveau")
        ranks = [LEVEL_ORDER.index(lv.level) for lv in self.levels]
        if ranks != sorted(ranks):
            raise ValueError("les niveaux doivent aller du plus simple au plus difficile")
        if self.REQUIRED:
            found = {lv.level for lv in self.levels}
            outside = found - set(self.REQUIRED)
            if outside:
                raise ValueError(f"niveaux hors de la plage demandée : {sorted(outside)}")
            missing = [lv for lv in self.REQUIRED if lv not in found]
            if missing:
                raise ValueError(f"il manque une étape pour les niveaux : {missing}")
            if len(self.levels) > len(self.REQUIRED) + MAX_EXTRA_STEPS:
                raise ValueError(
                    f"au plus {len(self.REQUIRED) + MAX_EXTRA_STEPS} étapes "
                    f"({len(self.levels)} trouvées)"
                )
        return self

    @classmethod
    def for_range(cls, start: str, end: str) -> type["CourseOutline"]:
        """Variante qui exige une étape par niveau de `start` à `end`, et rien en dehors."""
        required = tuple(LEVEL_ORDER[LEVEL_ORDER.index(start) : LEVEL_ORDER.index(end) + 1])
        return type("CourseOutline", (cls,), {"REQUIRED": required, "__module__": __name__})


class LessonPlan(BaseModel):
    title: str
    summary: str
    notions: list[str] = Field(
        default_factory=list,
        description="Notions de l'étape travaillées dans cette leçon, recopiées telles quelles "
        "depuis la liste des notions de l'étape (1 à 3).",
    )


class ModulePlan(BaseModel):
    title: str
    objectives: list[str]
    lessons: list[LessonPlan]
    # Assez simple pour être écrit par une IA moins puissante (voir ai/roles.py).
    simple: bool = Field(
        default=False,
        description="true si ce module est assez simple pour être bien écrit par une IA moins "
        "puissante et moins chère ; false s'il demande de la finesse ou de la rigueur.",
    )


class LevelPlan(BaseModel):
    """Plan d'un niveau : ses modules et leçons (tests, résumé et examen ajoutés à part)."""

    modules: list[ModulePlan]

    @model_validator(mode="after")
    def _check(self) -> "LevelPlan":
        if not self.modules:
            raise ValueError("le niveau doit contenir au moins un module")
        if any(not m.lessons for m in self.modules):
            raise ValueError("chaque module doit contenir au moins une leçon")
        return self
