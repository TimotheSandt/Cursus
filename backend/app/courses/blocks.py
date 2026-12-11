"""Schéma des blocs d'une leçon.

L'IA produit ces blocs (sortie structurée), le backend les valide, le front a un composant
par type. Les blocs sont des données : rien n'est exécuté côté serveur.
"""

import re
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, model_validator

IDENT = re.compile(r"^[a-zA-Z]\w*$")


class TextBlock(BaseModel):
    type: Literal["text"]
    markdown: str = Field(description="Explication courte en Markdown, formules en $...$.")


class MathBlock(BaseModel):
    type: Literal["math"]
    latex: str = Field(description="Formule LaTeX affichée en bloc, sans $.")
    caption: str | None = None


class PlotParam(BaseModel):
    name: str = Field(description="Nom de variable utilisé dans les expressions, ex. a.")
    label: str
    min: float
    max: float
    step: float
    default: float

    @model_validator(mode="after")
    def _check(self) -> "PlotParam":
        if not IDENT.match(self.name) or self.name == "x":
            raise ValueError(f"nom de paramètre invalide : {self.name!r}")
        if not self.min < self.max:
            raise ValueError(f"paramètre {self.name} : min doit être < max")
        if self.step <= 0:
            raise ValueError(f"paramètre {self.name} : step doit être > 0")
        if not self.min <= self.default <= self.max:
            raise ValueError(f"paramètre {self.name} : default hors de [min, max]")
        return self


class PlotCurve(BaseModel):
    expr: str = Field(description="Expression math.js en x et en paramètres, ex. a*sin(b*x).")
    label: str


class FunctionPlotBlock(BaseModel):
    type: Literal["function_plot"]
    title: str
    curves: list[PlotCurve]
    x_min: float
    x_max: float
    y_min: float | None = None
    y_max: float | None = None
    params: list[PlotParam] = Field(description="Curseurs que l'élève manipule.")
    caption: str = Field(description="Ce que l'élève doit observer en bougeant les curseurs.")

    @model_validator(mode="after")
    def _check(self) -> "FunctionPlotBlock":
        if not self.curves:
            raise ValueError("graphique sans courbe")
        if not self.x_min < self.x_max:
            raise ValueError("x_min doit être < x_max")
        if self.y_min is not None and self.y_max is not None and not self.y_min < self.y_max:
            raise ValueError("y_min doit être < y_max")
        return self


class QuizBlock(BaseModel):
    type: Literal["quiz"]
    question: str
    choices: list[str]
    correct_index: int = Field(description="Index (à partir de 0) de la bonne réponse.")
    explanation: str

    @model_validator(mode="after")
    def _check(self) -> "QuizBlock":
        if len(self.choices) < 2:
            raise ValueError("un QCM demande au moins 2 choix")
        if not 0 <= self.correct_index < len(self.choices):
            raise ValueError("correct_index hors des choix")
        return self


class OrderingBlock(BaseModel):
    type: Literal["ordering"]
    prompt: str
    items: list[str] = Field(description="Éléments dans le BON ordre ; le front les mélange.")
    explanation: str

    @model_validator(mode="after")
    def _check(self) -> "OrderingBlock":
        if len(self.items) < 2:
            raise ValueError("il faut au moins 2 éléments à ordonner")
        if len(set(self.items)) != len(self.items):
            raise ValueError("éléments à ordonner en double")
        return self


class NumericBlock(BaseModel):
    type: Literal["numeric"]
    prompt: str
    answer: float
    tolerance: float = Field(description="Écart absolu accepté, 0 pour une valeur exacte.")
    unit: str | None = None
    explanation: str

    @model_validator(mode="after")
    def _check(self) -> "NumericBlock":
        if self.tolerance < 0:
            raise ValueError("tolerance doit être >= 0")
        return self


class FillBlankBlock(BaseModel):
    type: Literal["fill_blank"]
    prompt: str = Field(description="Phrase contenant exactement un trou noté ___.")
    answers: list[str] = Field(description="Réponses acceptées (casse et accents ignorés).")
    explanation: str

    @model_validator(mode="after")
    def _check(self) -> "FillBlankBlock":
        if self.prompt.count("___") != 1:
            raise ValueError("le texte à trous doit contenir exactement un ___")
        if not self.answers:
            raise ValueError("au moins une réponse acceptée")
        return self


class DiagramBlock(BaseModel):
    type: Literal["diagram"]
    mermaid: str = Field(description="Code Mermaid (flowchart, sequenceDiagram, mindmap...).")
    caption: str | None = None


Block = Annotated[
    TextBlock
    | MathBlock
    | FunctionPlotBlock
    | QuizBlock
    | OrderingBlock
    | NumericBlock
    | FillBlankBlock
    | DiagramBlock,
    Field(discriminator="type"),
]

INTERACTIVE_TYPES = {"function_plot", "quiz", "ordering", "numeric", "fill_blank"}
EXERCISE_TYPES = {"quiz", "ordering", "numeric", "fill_blank"}


def exercise_count(blocks: list[dict[str, Any]]) -> int:
    """Nombre d'exercices notés dans des blocs stockés (JSON)."""
    return sum(1 for b in blocks if b.get("type") in EXERCISE_TYPES)


class LessonContent(BaseModel):
    """Contenu complet d'une leçon, tel que l'IA doit le produire."""

    blocks: list[Block]

    @model_validator(mode="after")
    def _check(self) -> "LessonContent":
        if len(self.blocks) < 3:
            raise ValueError("une leçon doit contenir au moins 3 blocs")
        if not any(b.type in INTERACTIVE_TYPES for b in self.blocks):
            raise ValueError("une leçon doit contenir au moins un bloc interactif")
        return self
