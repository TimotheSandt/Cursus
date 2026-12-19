"""Schémas des plans produits par l'IA : découpage du cours en niveaux, puis plan d'un niveau."""

import re
from typing import ClassVar

from pydantic import BaseModel, Field, field_validator, model_validator

from app.courses.classify import Domain
from app.courses.schemas import LEVEL_ORDER, Level

# Renvois aux extraits de documents ([S1], [S2, S3]…) : utiles dans une leçon, pas dans une notion.
_SOURCE_MARKER = re.compile(r"\s*\[S\d+(?:\s*,\s*S?\d+)*\]")


def _clean_notions(notions: list[str]) -> list[str]:
    """Notions sans renvois aux sources ni espaces superflus (affichées sur la carte du savoir)."""
    cleaned = [_SOURCE_MARKER.sub("", n).strip() for n in notions]
    return [n for n in cleaned if n]


# Étapes intermédiaires possibles en plus d'une étape par niveau de base.
MAX_EXTRA_STEPS = 3
# Spécialisations possibles à la fin d'un niveau, après le tronc commun.
MAX_BRANCHES = 3


class LevelOutline(BaseModel):
    """Une étape du cours : niveau de base, titre et notions qui lui sont propres."""

    level: Level
    title: str
    description: str
    notions: list[str] = Field(
        min_length=2,
        description="Notions courtes (quelques mots chacune), sans renvoi aux sources [S1].",
    )

    @field_validator("notions")
    @classmethod
    def _clean(cls, notions: list[str]) -> list[str]:
        return _clean_notions(notions)


class CourseOutline(BaseModel):
    """Découpage du cours en niveaux bien séparés, du plus simple au plus difficile."""

    # Plage demandée, fixée par `for_range` (aucune contrainte sur la classe de base).
    REQUIRED: ClassVar[tuple[str, ...]] = ()

    title: str
    description: str
    # Place du cours sur la carte du savoir.
    domain: Domain = Field(default="autre", description="Grand domaine du sujet (liste fixe).")
    discipline: str = Field(
        default="",
        description="Discipline du sujet dans ce domaine, en un ou deux mots "
        "(« Mathématiques », « Physique », « Python », « Anglais », « Histoire »…).",
    )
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


# Nombre de chapitres d'un cours en chapitres, au découpage.
MIN_CHAPTERS = 2
MAX_CHAPTERS = 10


class ChapterOutline(BaseModel):
    """Un chapitre d'un cours en chapitres : titre, ce qu'on sait faire à la fin, notions."""

    title: str
    description: str
    notions: list[str] = Field(
        min_length=2,
        description="Notions courtes (quelques mots chacune), sans renvoi aux sources [S1].",
    )

    @field_validator("notions")
    @classmethod
    def _clean(cls, notions: list[str]) -> list[str]:
        return _clean_notions(notions)


class ChaptersOutline(BaseModel):
    """Découpage d'un cours en chapitres, dans l'ordre d'un cours classique (un seul niveau)."""

    title: str
    description: str
    domain: Domain = Field(default="autre", description="Grand domaine du sujet (liste fixe).")
    discipline: str = Field(
        default="",
        description="Discipline du sujet dans ce domaine, en un ou deux mots "
        "(« Mathématiques », « Physique », « Python », « Anglais », « Histoire »…).",
    )
    chapters: list[ChapterOutline]

    @model_validator(mode="after")
    def _check(self) -> "ChaptersOutline":
        if not MIN_CHAPTERS <= len(self.chapters) <= MAX_CHAPTERS:
            raise ValueError(
                f"le cours doit contenir de {MIN_CHAPTERS} à {MAX_CHAPTERS} chapitres "
                f"({len(self.chapters)} trouvés)"
            )
        return self


class KeepChoice(BaseModel):
    """Réorientation : parties de l'ancien cours que l'IA garde telles quelles."""

    keep: list[int] = Field(
        default_factory=list,
        description="Numéros des parties à garder (vide : tout refaire).",
    )
    reason: str = Field(default="", description="En une phrase, pourquoi ces parties.")


class LessonPlan(BaseModel):
    title: str
    summary: str
    notions: list[str] = Field(
        default_factory=list,
        description="Notions de l'étape travaillées dans cette leçon, recopiées telles quelles "
        "depuis la liste des notions de l'étape (1 à 3).",
    )

    @field_validator("notions")
    @classmethod
    def _clean(cls, notions: list[str]) -> list[str]:
        return _clean_notions(notions)


class ModulePlan(BaseModel):
    title: str
    objectives: list[str]
    lessons: list[LessonPlan]
    # Assez simple pour être écrit par une IA moins puissante (voir ai/roles.py).
    branch: str | None = Field(
        default=None,
        description="null pour un module du tronc commun ; sinon le nom court de la "
        "spécialisation (branche) à laquelle il appartient.",
    )

    @field_validator("branch")
    @classmethod
    def _clean_branch(cls, value: str | None) -> str | None:
        """« Énergie  » → « Énergie » ; vide ou espaces → tronc commun (None)."""
        text = " ".join((value or "").split())[:100]
        return text or None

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
        branches = [m.branch for m in self.modules]
        trunk = [b is None for b in branches]
        if not trunk[0]:
            raise ValueError("le niveau commence par au moins un module du tronc commun")
        if any(trunk[i] and not trunk[i - 1] for i in range(1, len(trunk))):
            raise ValueError("les branches viennent après tout le tronc commun")
        names = list(dict.fromkeys(b for b in branches if b is not None))
        if len(names) == 1:
            raise ValueError("une seule branche : mets ses modules dans le tronc commun")
        if len(names) > MAX_BRANCHES:
            raise ValueError(f"au plus {MAX_BRANCHES} branches ({len(names)} trouvées)")
        # Modules d'une même branche groupés à la suite.
        seen: list[str] = []
        for b in branches:
            if b is not None and (not seen or seen[-1] != b):
                if b in seen:
                    raise ValueError(f"les modules de la branche « {b} » doivent se suivre")
                seen.append(b)
        return self
