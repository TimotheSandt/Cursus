"""Schémas des plans produits par l'IA : découpage du cours en niveaux, puis plan d'un niveau."""

import re
import unicodedata
from typing import ClassVar, Literal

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


# Nombre de chapitres d'un cours en chapitres, au découpage (hors « aller plus loin »).
MIN_CHAPTERS = 2
MAX_CHAPTERS = 10
# Cours fait de plusieurs documents : chapitres possibles par document.
CHAPTERS_PER_DOCUMENT = 6
# Sujets « pour aller plus loin » proposés au découpage.
MAX_FURTHER = 3

# Mini-niveaux d'un cours en chapitres, dans l'ordre.
Part = Literal["bases", "coeur", "approfondi"]
PART_ORDER: list[str] = ["bases", "coeur", "approfondi"]
# Partie facultative, hors du cours.
FURTHER = "plus_loin"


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


class CoreChapter(ChapterOutline):
    """Chapitre du cours lui-même, rangé dans un mini-niveau."""

    part: Part = Field(
        description="Mini-niveau du chapitre : « bases » (fondamentaux), « coeur » (le cœur "
        "du cours) ou « approfondi » (pour aller au bout du sujet)."
    )
    document: str = Field(
        default="",
        description="Nom du document dont vient le chapitre (cours fait de plusieurs "
        "documents) ; vide sinon.",
    )


class NewChapter(ChapterOutline):
    """Chapitre ajouté à un cours : son mini-niveau est choisi par l'IA."""

    part: Part = Field(description="Mini-niveau : « bases », « coeur » ou « approfondi ».")


class ChaptersOutline(BaseModel):
    """Découpage d'un cours en chapitres, dans l'ordre d'un cours classique (un seul niveau),
    plus quelques sujets « pour aller plus loin », hors du cours."""

    # Documents du cours, fixés par `for_documents` (aucun pour la classe de base).
    DOCUMENTS: ClassVar[tuple[str, ...]] = ()

    title: str
    description: str
    domain: Domain = Field(default="autre", description="Grand domaine du sujet (liste fixe).")
    discipline: str = Field(
        default="",
        description="Discipline du sujet dans ce domaine, en un ou deux mots "
        "(« Mathématiques », « Physique », « Python », « Anglais », « Histoire »…).",
    )
    chapters: list[CoreChapter]
    further: list[ChapterOutline] = Field(
        default_factory=list,
        description="1 à 3 sujets pour aller plus loin, qui sortent du cours.",
    )

    @model_validator(mode="after")
    def _check(self) -> "ChaptersOutline":
        most = max(MAX_CHAPTERS, CHAPTERS_PER_DOCUMENT * len(self.DOCUMENTS))
        if not MIN_CHAPTERS <= len(self.chapters) <= most:
            raise ValueError(
                f"le cours doit contenir de {MIN_CHAPTERS} à {most} chapitres "
                f"({len(self.chapters)} trouvés)"
            )
        if len(self.further) > MAX_FURTHER:
            raise ValueError(f"au plus {MAX_FURTHER} sujets pour aller plus loin")
        if len(self.DOCUMENTS) < 2:
            _check_parts(self.chapters)
            return self
        # Plusieurs documents : chacun garde ses chapitres, à la suite, dans l'ordre donné.
        names = [document_label(ch.document) for ch in self.chapters]
        unknown = sorted({n for n in names if n not in self.DOCUMENTS})
        if unknown:
            raise ValueError(
                f"`document` doit être le nom exact d'un des documents : {list(self.DOCUMENTS)} "
                f"(reçu : {unknown})"
            )
        groups = list(dict.fromkeys(names))
        if groups != [d for d in self.DOCUMENTS if d in groups]:
            raise ValueError("les chapitres suivent l'ordre des documents, document par document")
        missing = [d for d in self.DOCUMENTS if d not in groups]
        if missing:
            raise ValueError(f"aucun chapitre pour les documents : {missing}")
        for name in groups:
            _check_parts([ch for ch, n in zip(self.chapters, names, strict=True) if n == name])
        return self

    @classmethod
    def for_documents(cls, names: list[str]) -> type["ChaptersOutline"]:
        """Variante qui garde le découpage de chaque document (au moins deux)."""
        found = tuple(dict.fromkeys(document_label(n) for n in names))
        return type("ChaptersOutline", (cls,), {"DOCUMENTS": found, "__module__": __name__})


def document_label(text: str) -> str:
    """Nom de document tel que l'IA le voit et doit le renvoyer : une ligne, sans chevrons."""
    return " ".join(text.replace("<", "‹").replace(">", "›").split())[:200]


def _check_parts(chapters: list[CoreChapter]) -> None:
    ranks = [PART_ORDER.index(ch.part) for ch in chapters]
    if ranks != sorted(ranks):
        raise ValueError("les chapitres vont des bases à l'approfondissement (champ `part`)")


# Chapitres d'une révision : un cours entier, découpé comme lui.
MAX_REVISION_CHAPTERS = 12
# Révision : modules de l'essentiel et des détails d'un chapitre.
MAX_ESSENTIALS = 2
MAX_DETAILS = 3


class RevisionOutline(BaseModel):
    """Révision d'examen : niveau du cours révisé (choisi par l'IA), chapitres dans l'ordre du
    cours, et quelques sujets « pour aller plus loin » (connaissances plus pointues)."""

    title: str
    description: str
    level: Level = Field(
        description="Niveau du cours révisé, d'après le sujet et les documents : "
        "« debutant », « intermediaire », « avance » ou « expert »."
    )
    domain: Domain = Field(default="autre", description="Grand domaine du sujet (liste fixe).")
    discipline: str = Field(
        default="",
        description="Discipline du sujet dans ce domaine, en un ou deux mots.",
    )
    chapters: list[ChapterOutline]
    further: list[ChapterOutline] = Field(
        default_factory=list,
        description="0 à 3 sujets pour aller plus loin : connaissances plus pointues, hors de "
        "l'essentiel à réviser.",
    )

    @model_validator(mode="after")
    def _check(self) -> "RevisionOutline":
        if not MIN_CHAPTERS <= len(self.chapters) <= MAX_REVISION_CHAPTERS:
            raise ValueError(
                f"la révision contient de {MIN_CHAPTERS} à {MAX_REVISION_CHAPTERS} chapitres "
                f"({len(self.chapters)} trouvés)"
            )
        if len(self.further) > MAX_FURTHER:
            raise ValueError(f"au plus {MAX_FURTHER} sujets pour aller plus loin")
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

    difficulty: Literal["facile", "moyen", "difficile"] = Field(
        default="moyen",
        description="Difficulté du module par rapport aux autres modules de l'étape : "
        "« facile », « moyen » ou « difficile ».",
    )

    @field_validator("difficulty", mode="before")
    @classmethod
    def _clean_difficulty(cls, value: object) -> str:
        """« Difficile. » → « difficile » ; valeur inconnue → « moyen » (ne sert qu'aux XP)."""
        text = re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", str(value or "")).lower())
        return text if text in ("facile", "moyen", "difficile") else "moyen"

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


class RevisionPlan(BaseModel):
    """Plan d'un chapitre de révision : l'essentiel (rapide), puis les détails (facultatifs).
    Ni branche ni résumé express ; tests et examen ajoutés à part."""

    essentials: list[ModulePlan] = Field(
        description="1 à 2 modules courts : tout ce qu'il faut savoir du chapitre pour l'examen."
    )
    details: list[ModulePlan] = Field(
        default_factory=list,
        description="0 à 3 modules facultatifs : précisions utiles, cas particuliers, "
        "approfondissements ; jamais l'essentiel.",
    )

    @model_validator(mode="after")
    def _check(self) -> "RevisionPlan":
        if not 1 <= len(self.essentials) <= MAX_ESSENTIALS:
            raise ValueError(f"l'essentiel tient en 1 à {MAX_ESSENTIALS} modules")
        if len(self.details) > MAX_DETAILS:
            raise ValueError(f"au plus {MAX_DETAILS} modules de détails")
        if any(not m.lessons for m in self.essentials + self.details):
            raise ValueError("chaque module doit contenir au moins une leçon")
        # Pas de branche dans une révision : tout le monde révise la même chose.
        for m in self.essentials + self.details:
            m.branch = None
        return self
