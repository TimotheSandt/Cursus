"""Schéma du plan de cours produit par l'IA."""

from pydantic import BaseModel, model_validator

from app.courses.schemas import Level


class LessonPlan(BaseModel):
    title: str
    summary: str


class ModulePlan(BaseModel):
    title: str
    # Niveau visé par le module, dans la plage demandée.
    level: Level
    objectives: list[str]
    lessons: list[LessonPlan]


class CoursePlan(BaseModel):
    title: str
    description: str
    modules: list[ModulePlan]

    @model_validator(mode="after")
    def _check(self) -> "CoursePlan":
        if not self.modules:
            raise ValueError("le plan doit contenir au moins un module")
        if any(not m.lessons for m in self.modules):
            raise ValueError("chaque module doit contenir au moins une leçon")
        return self
