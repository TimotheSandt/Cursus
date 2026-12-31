"""Schéma des blocs d'une leçon.

L'IA produit ces blocs (sortie structurée), le backend les valide, le front a un composant
par type. Les blocs sont des données : rien n'est exécuté côté serveur.
"""

import re
from typing import Annotated, Any, ClassVar, Literal

from pydantic import BaseModel, BeforeValidator, Field, model_validator

from app.mcq import aside_problems, cue_problems, rank_problems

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
        problems = cue_problems(self.choices, self.correct_index)
        if problems:
            raise ValueError("QCM qui trahit sa réponse : " + " ; ".join(problems))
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


COMMONS_UPLOAD = "https://upload.wikimedia.org/"
COMMONS_PAGE = "https://commons.wikimedia.org/"


class ImageSpec(BaseModel):
    """Vraie image libre (Wikimedia Commons). L'IA donne les mots-clés ; le serveur cherche
    l'image, la fait choisir et décrire par une IA qui voit (si le compte en a une) et remplit
    le reste. Une adresse hors de Commons est refusée."""

    query: str = Field(description="Mots-clés pour chercher l'image sur Wikimedia Commons.")
    alt: str = Field(description="Ce que l'image doit montrer, pour l'élève qui ne la voit pas.")
    url: str | None = Field(default=None, description="Laisser vide : rempli par le serveur.")
    page_url: str | None = Field(default=None, description="Laisser vide.")
    author: str | None = Field(default=None, description="Laisser vide.")
    license: str | None = Field(default=None, description="Laisser vide.")
    license_url: str | None = Field(default=None, description="Laisser vide.")
    width: int | None = Field(default=None, description="Laisser vide.")
    height: int | None = Field(default=None, description="Laisser vide.")
    seen: str | None = Field(default=None, description="Laisser vide.")

    @model_validator(mode="after")
    def _check(self) -> "ImageSpec":
        if not self.query.strip():
            raise ValueError("image : mots-clés vides")
        if self.url is not None and not self.url.startswith(COMMONS_UPLOAD):
            raise ValueError("image : seules les images de Wikimedia Commons sont acceptées")
        for link in (self.page_url, self.license_url):
            if link is not None and not link.startswith("https://"):
                raise ValueError("image : lien invalide")
        return self


class ImageBlock(BaseModel):
    type: Literal["image"]
    image: ImageSpec
    caption: str = Field(description="Ce qu'il faut regarder sur l'image.")


class OpenAnswerBlock(BaseModel):
    """Question à réponse ouverte : l'élève écrit, l'IA corrige d'après les éléments attendus.

    Les éléments attendus ne sont pas une liste fermée : la correction juge aussi ce que
    l'élève trouve en plus, et dit où elle doute (voir `courses.grading`).
    """

    type: Literal["open_answer"]
    prompt: str = Field(description="Consigne en Markdown : quoi analyser ou expliquer.")
    expected: list[str] = Field(
        description="Éléments qu'une bonne réponse contient (2 à 12), un fait ou une idée chacun."
    )
    method: str = Field(description="Démarche attendue, en une ou deux phrases.")
    model_answer: str = Field(description="Réponse modèle en Markdown, montrée après correction.")
    image: ImageSpec | None = Field(
        default=None, description="Vraie image à analyser (photo, carte, document…), ou null."
    )
    deep_work: str | None = Field(
        default=None,
        description="Avec une image : si un bon corrigé demande d'examiner l'image avec des "
        "outils (zoom, métadonnées, contraste), dis pourquoi en une phrase ; sinon null.",
    )

    @model_validator(mode="after")
    def _check(self) -> "OpenAnswerBlock":
        if not 2 <= len(self.expected) <= 12:
            raise ValueError("une question ouverte attend 2 à 12 éléments")
        if any(not e.strip() for e in self.expected):
            raise ValueError("élément attendu vide")
        if not self.prompt.strip() or not self.model_answer.strip():
            raise ValueError("consigne et réponse modèle obligatoires")
        return self


class DiagramBlock(BaseModel):
    type: Literal["diagram"]
    mermaid: str = Field(description="Code Mermaid (flowchart, sequenceDiagram, mindmap...).")
    caption: str | None = None


# Listes de longueur fixe vérifiées par les validateurs (les tuples donnent des « prefixItems »
# que les fournisseurs gèrent mal dans les sorties structurées).
Vec3 = list[str]


class SceneObject(BaseModel):
    shape: Literal["box", "sphere", "cylinder", "cone", "torus", "plane", "arrow"]
    # Chaque coordonnée est une expression math.js : nombres, paramètres et t (temps en s).
    position: Vec3 = Field(description='Ex. ["0", "a*sin(t)", "0"].')
    rotation: Vec3 = Field(description="Angles en radians, expressions math.js.")
    scale: Vec3 = Field(description='Taille sur x, y, z, ex. ["1", "1", "1"].')
    color: str = Field(description="Couleur CSS, ex. #4f46e5.")
    label: str | None = Field(default=None, description="Étiquette affichée près de l'objet.")
    opacity: float = 1.0

    @model_validator(mode="after")
    def _check(self) -> "SceneObject":
        if not 0 < self.opacity <= 1:
            raise ValueError("opacity doit être dans ]0, 1]")
        for field in ("position", "rotation", "scale"):
            if len(getattr(self, field)) != 3:
                raise ValueError(f"{field} doit contenir 3 expressions (x, y, z)")
        return self


# Noms d'une expression math.js qui ne sont ni un nombre (1e3) ni une fonction (« sin( »).
_VARIABLE = re.compile(r"(?<![\w.])[A-Za-z_]\w*\b(?!\s*\()")
# Constantes et opérateurs de math.js écrits en lettres.
MATH_WORDS = set(
    "pi PI e E tau phi SQRT2 SQRT1_2 LN2 LN10 LOG2E LOG10E mod and or xor not true false".split()
)


class SceneSurface(BaseModel):
    """Vraie surface en relief y = f(x, z), dessinée avec une maille (y est la hauteur)."""

    expr: str = Field(
        description="Hauteur y, expression math.js en x, z, paramètres et t, ex. 0.3*(x^2+z^2)."
    )
    x_min: float
    x_max: float
    z_min: float
    z_max: float
    color_low: str = Field(description="Couleur CSS des points bas, ex. #22c55e.")
    color_high: str = Field(description="Couleur CSS des points hauts, ex. #ef4444.")
    label: str | None = Field(default=None, description="Nom de la surface dans la légende.")
    opacity: float = 1.0

    @model_validator(mode="after")
    def _check(self) -> "SceneSurface":
        if not self.expr.strip():
            raise ValueError("surface sans expression")
        if not (self.x_min < self.x_max and self.z_min < self.z_max):
            raise ValueError("surface : min doit être < max sur x et z")
        if not 0 < self.opacity <= 1:
            raise ValueError("opacity doit être dans ]0, 1]")
        return self


class Scene3DBlock(BaseModel):
    type: Literal["scene3d"]
    title: str
    objects: list[SceneObject]
    surfaces: list[SceneSurface] = Field(
        default_factory=list, description="Surfaces en relief (4 au plus) ; vide si inutile."
    )
    params: list[PlotParam] = Field(description="Curseurs ; utilisables dans les expressions.")
    animate: bool = Field(description="True si des expressions utilisent t (temps).")
    camera: list[float] = Field(description="Position de la caméra [x, y, z].")
    caption: str = Field(description="Ce qu'il faut observer ou manipuler.")

    @model_validator(mode="after")
    def _check(self) -> "Scene3DBlock":
        if not self.objects and not self.surfaces:
            raise ValueError("scène 3D sans objet ni surface")
        if len(self.surfaces) > 4:
            raise ValueError("scène 3D trop chargée (4 surfaces max)")
        if len(self.camera) != 3:
            raise ValueError("camera doit contenir 3 nombres")
        if len(self.objects) > 60:
            raise ValueError("scène 3D trop chargée (60 objets max)")
        known = {"x", "z", "t", *(p.name for p in self.params)} | MATH_WORDS
        for surface in self.surfaces:
            unknown = sorted(set(_VARIABLE.findall(surface.expr)) - known)
            if unknown:
                raise ValueError(f"surface : noms inconnus dans l'expression : {unknown}")
        _check_unique_names(self.params, reserved={"t", *(("x", "z") if self.surfaces else ())})
        return self


class SimVariable(BaseModel):
    name: str
    label: str
    initial: str = Field(description="Valeur initiale (expression math.js des paramètres).")
    derivative: str = Field(
        description="d(name)/dt, expression math.js des variables, paramètres et t."
    )


class SimulationBlock(BaseModel):
    """Système d'équations différentielles intégré dans le navigateur."""

    type: Literal["simulation"]
    title: str
    variables: list[SimVariable]
    params: list[PlotParam]
    duration: float = Field(description="Durée simulée en secondes (120 au plus).")
    plot: list[str] = Field(description="Noms des variables tracées en fonction du temps.")
    trajectory: list[str] | None = Field(
        default=None,
        description='Expressions [x, y] d\'un point animé en 2D, ex. ["L*sin(th)", "-L*cos(th)"].',
    )
    caption: str

    @model_validator(mode="after")
    def _check(self) -> "SimulationBlock":
        if not self.variables:
            raise ValueError("simulation sans variable")
        if not 0 < self.duration <= 120:
            raise ValueError("duration doit être dans ]0, 120]")
        names = {v.name for v in self.variables}
        for v in self.variables:
            if not IDENT.match(v.name) or v.name == "t":
                raise ValueError(f"nom de variable invalide : {v.name!r}")
        if len(names) != len(self.variables):
            raise ValueError("variables en double")
        _check_unique_names(self.params, reserved={"t", *names})
        unknown = [p for p in self.plot if p not in names]
        if unknown:
            raise ValueError(f"plot cite des variables inconnues : {unknown}")
        if self.trajectory is not None and len(self.trajectory) != 2:
            raise ValueError("trajectory doit contenir 2 expressions (x, y)")
        if not self.plot and self.trajectory is None:
            raise ValueError("il faut au moins un tracé (plot) ou une trajectoire")
        return self


class SandboxBlock(BaseModel):
    """Mini-jeu ou manipulation libre en HTML/JS, exécuté dans une iframe isolée."""

    type: Literal["sandbox"]
    title: str
    html: str = Field(
        description="Document HTML autonome (CSS et JS inline, aucune ressource externe). "
        "Pour un exercice, appeler parent.postMessage({type: 'cursus:result', correct: true}, '*')."
    )
    height: int = Field(description="Hauteur en pixels (200 à 800).")
    is_exercise: bool = Field(description="True si le jeu renvoie un résultat juste / faux.")
    instructions: str

    @model_validator(mode="after")
    def _check(self) -> "SandboxBlock":
        if not 200 <= self.height <= 800:
            raise ValueError("height doit être entre 200 et 800")
        if len(self.html) > 60_000:
            raise ValueError("html trop long (60 000 caractères max)")
        if self.is_exercise and "cursus:result" not in self.html:
            raise ValueError("un exercice sandbox doit envoyer un message cursus:result")
        return self


def _check_unique_names(params: list[PlotParam], reserved: set[str]) -> None:
    names = [p.name for p in params]
    if len(set(names)) != len(names):
        raise ValueError("paramètres en double")
    clash = reserved.intersection(names)
    if clash:
        raise ValueError(f"noms de paramètres réservés : {sorted(clash)}")


# Type inventé par une IA d'après le champ principal du bloc -> vrai type.
_TYPE_ALIASES = {"markdown": "text", "latex": "math", "mermaid": "diagram"}


def _real_type(value: Any) -> Any:
    """Bloc {"type": "markdown", "markdown": …} : c'est un bloc « text ». Le corriger évite de
    faire réécrire toute la leçon pour un nom ; le reste du bloc est validé comme d'habitude."""
    if isinstance(value, dict):
        name = value.get("type")
        if isinstance(name, str) and name in _TYPE_ALIASES and name in value:
            return {**value, "type": _TYPE_ALIASES[name]}
    return value


# À mettre sur chaque union de blocs écrite par une IA.
RealType = BeforeValidator(_real_type)

Block = Annotated[
    TextBlock
    | MathBlock
    | FunctionPlotBlock
    | QuizBlock
    | OrderingBlock
    | NumericBlock
    | FillBlankBlock
    | OpenAnswerBlock
    | ImageBlock
    | DiagramBlock
    | Scene3DBlock
    | SimulationBlock
    | SandboxBlock,
    Field(discriminator="type"),
    RealType,
]

INTERACTIVE_TYPES = {
    "function_plot",
    "quiz",
    "ordering",
    "numeric",
    "fill_blank",
    "open_answer",
    "scene3d",
    "simulation",
    "sandbox",
}
EXERCISE_TYPES = {"quiz", "ordering", "numeric", "fill_blank", "open_answer"}


def exercise_count(blocks: list[dict[str, Any]]) -> int:
    """Nombre d'exercices notés dans des blocs stockés (JSON)."""
    return sum(
        1
        for b in blocks
        if b.get("type") in EXERCISE_TYPES or (b.get("type") == "sandbox" and b.get("is_exercise"))
    )


def rank_defects(content: "LessonContent | TestContent") -> list[str]:
    """Bonne valeur devinable dans les QCM à nombres d'une leçon ou d'un test (BLK-13)."""
    return rank_problems(
        [(b.choices, b.correct_index) for b in content.blocks if isinstance(b, QuizBlock)]
    )


def _check_asides(blocks: list[Any]) -> None:
    """Parenthèses des QCM : vérifiées sur l'ensemble de la leçon ou du test (BLK-11)."""
    problems = aside_problems(
        [(b.choices, b.correct_index) for b in blocks if isinstance(b, QuizBlock)]
    )
    if problems:
        raise ValueError("QCM qui trahissent leur réponse : " + " ; ".join(problems))


class LessonContent(BaseModel):
    """Contenu complet d'une leçon, tel que l'IA doit le produire."""

    blocks: list[Block]

    @model_validator(mode="after")
    def _check(self) -> "LessonContent":
        if len(self.blocks) < 3:
            raise ValueError("une leçon doit contenir au moins 3 blocs")
        if not any(b.type in INTERACTIVE_TYPES for b in self.blocks):
            raise ValueError("une leçon doit contenir au moins un bloc interactif")
        _check_asides(self.blocks)
        return self


class TestContent(BaseModel):
    """Test de fin de module : des questions notées, avec une courte introduction."""

    MIN_EXERCISES: ClassVar[int] = 5

    blocks: list[Block]

    @model_validator(mode="after")
    def _check(self) -> "TestContent":
        found = exercise_count([b.model_dump() for b in self.blocks])
        if found < self.MIN_EXERCISES:
            raise ValueError(
                f"il faut au moins {self.MIN_EXERCISES} questions notées ({found} trouvées)"
            )
        _check_asides(self.blocks)
        return self


class ExamContent(TestContent):
    """Examen final : couvre tout le cours."""

    MIN_EXERCISES: ClassVar[int] = 10


class RecapContent(LessonContent):
    """Résumé express d'un niveau : une leçon condensée (tout le niveau, vite), qui finit par
    une fiche de rappel en texte, juste avant l'examen du niveau (c'est lui qui valide)."""

    @model_validator(mode="after")
    def _check_sheet(self) -> "RecapContent":
        if self.blocks[-1].type != "text":
            raise ValueError("le résumé doit finir par une fiche de rappel (bloc text)")
        return self
