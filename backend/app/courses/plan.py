"""Schémas des plans produits par l'IA : découpage du cours en niveaux, puis plan d'un niveau."""

import re
import unicodedata
from collections.abc import Sequence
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
# Parcours qui se sépare : chemins possibles à une séparation, séparations à la suite sur une
# même route, et étapes au plus en tout (tronc et chemins).
MAX_PATHS = 6
MAX_SPLITS = 3
MAX_SPLIT_STEPS = 24


def _clean_name(value: str | None) -> str | None:
    """« Énergie  » → « Énergie » ; vide ou espaces → tronc commun (None)."""
    return " ".join((value or "").split())[:100] or None


def _check_branches(names: list[str | None]) -> None:
    """Niveau : tronc commun d'abord, puis 2 à MAX_BRANCHES branches, chacune d'un seul tenant
    (ou aucune)."""
    if names[0] is not None:
        raise ValueError("commence par le tronc commun, avant toute branche séparée")
    runs = [n for i, n in enumerate(names) if i == 0 or names[i - 1] != n][1:]
    if None in runs:
        raise ValueError("le tronc commun vient en entier avant la première branche")
    found = [n for n in runs if n is not None]
    if len(set(found)) != len(found):
        raise ValueError("les modules d'une même branche doivent se suivre")
    if len(found) == 1:
        raise ValueError("une seule branche : mets tout dans le tronc commun")
    if len(found) > MAX_BRANCHES:
        raise ValueError(f"au plus {MAX_BRANCHES} branches, {len(found)} trouvées")


def route_label(path: Sequence[str]) -> str:
    """Route lisible : « Texte › Agents »."""
    return " › ".join(path)


def _check_paths(steps: list[tuple[str, ...]]) -> list[tuple[str, ...]]:
    """Arbre des chemins, dans l'ordre où on le dessine : le tronc commun, puis chaque chemin
    en entier (ses étapes, puis les chemins où il se sépare à son tour) avant le suivant.
    Renvoie les routes complètes, une par bout de chemin (vide : pas de séparation)."""
    runs = [p for i, p in enumerate(steps) if i == 0 or steps[i - 1] != p]
    if runs[0]:
        raise ValueError("commence par le tronc commun (`path` vide), avant tout chemin séparé")
    if len(set(runs)) != len(runs):
        raise ValueError("les étapes d'un même chemin doivent se suivre")
    children: dict[tuple[str, ...], int] = {}
    for before, path in zip(runs, runs[1:], strict=False):
        parent = path[:-1]
        if before[: len(parent)] != parent:
            raise ValueError(
                f"chemin « {route_label(path)} » mal placé : donne d'abord les étapes de "
                f"« {route_label(parent)} », puis tous les chemins qui en partent"
            )
        if len(path) > MAX_SPLITS:
            raise ValueError(f"au plus {MAX_SPLITS} séparations à la suite")
        children[parent] = children.get(parent, 0) + 1
    for parent, count in children.items():
        where = f"après « {route_label(parent)} »" if parent else "après le tronc commun"
        if count == 1:
            raise ValueError(f"un seul chemin {where} : ne le sépare pas")
        if count > MAX_PATHS:
            raise ValueError(f"au plus {MAX_PATHS} chemins {where}, {count} trouvés")
    return [p for p in runs if p and p not in children]


class LevelOutline(BaseModel):
    """Une étape du cours : niveau de base, titre et notions qui lui sont propres."""

    level: Level
    title: str
    description: str
    notions: list[str] = Field(
        min_length=2,
        description="Notions courtes (quelques mots chacune), sans renvoi aux sources [S1].",
    )
    path: list[str] = Field(
        default_factory=list,
        description="Vide pour une étape du tronc commun (ou un parcours sans séparation) ; "
        'sinon les noms courts des chemins pris pour y arriver, dans l\'ordre : ["Texte"], '
        'puis ["Texte", "Agents"] si ce chemin se sépare à son tour.',
    )

    @field_validator("notions")
    @classmethod
    def _clean(cls, notions: list[str]) -> list[str]:
        return _clean_notions(notions)

    @field_validator("path", mode="before")
    @classmethod
    def _clean_path(cls, value: object) -> object:
        """null → tronc commun ; un nom seul → un chemin ; noms sans espaces superflus."""
        names = [value] if isinstance(value, str) else [] if value is None else value
        if not isinstance(names, list):
            return names  # Refusé par le type du champ.
        return [n for v in names if (n := _clean_name(v) if isinstance(v, str) else v)]


class CourseOutline(BaseModel):
    """Découpage du cours en niveaux bien séparés, du plus simple au plus difficile : d'un seul
    tenant, ou un tronc commun puis plusieurs chemins qui vont chacun jusqu'au bout."""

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
        routes = _check_paths([tuple(lv.path) for lv in self.levels])
        if not routes:
            self._check_route(self.levels, "")
            return self
        if len(self.levels) > MAX_SPLIT_STEPS:
            raise ValueError(f"au plus {MAX_SPLIT_STEPS} étapes en tout, tous chemins compris")
        # Le tronc puis un chemin doit former un parcours complet, quel que soit le chemin.
        for path in routes:
            route = [lv for lv in self.levels if path[: len(lv.path)] == tuple(lv.path)]
            self._check_route(route, f" (tronc commun puis chemin « {route_label(path)} »)")
        return self

    def _check_route(self, levels: list[LevelOutline], where: str) -> None:
        """Étapes suivies par un élève, du début à la fin."""
        ranks = [LEVEL_ORDER.index(lv.level) for lv in levels]
        if ranks != sorted(ranks):
            raise ValueError(f"les niveaux doivent aller du plus simple au plus difficile{where}")
        if not self.REQUIRED:
            return
        found = {lv.level for lv in levels}
        outside = found - set(self.REQUIRED)
        if outside:
            raise ValueError(f"niveaux hors de la plage demandée : {sorted(outside)}")
        missing = [lv for lv in self.REQUIRED if lv not in found]
        if missing:
            raise ValueError(f"il manque une étape pour les niveaux : {missing}{where}")
        if len(levels) > len(self.REQUIRED) + MAX_EXTRA_STEPS:
            raise ValueError(
                f"au plus {len(self.REQUIRED) + MAX_EXTRA_STEPS} étapes "
                f"({len(levels)} trouvées){where}"
            )

    @classmethod
    def for_range(cls, start: str, end: str) -> type["CourseOutline"]:
        """Variante qui exige une étape par niveau de `start` à `end`, et rien en dehors."""
        required = tuple(LEVEL_ORDER[LEVEL_ORDER.index(start) : LEVEL_ORDER.index(end) + 1])
        return type("CourseOutline", (cls,), {"REQUIRED": required, "__module__": __name__})


# Nombre de chapitres d'un cours en chapitres, au découpage (hors « aller plus loin »).
MIN_CHAPTERS = 2
MAX_CHAPTERS = 12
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
    """Découpage d'un cours en chapitres, dans l'ordre d'un cours classique (un seul niveau,
    choisi par l'IA si l'élève ne l'a pas donné), plus quelques sujets « pour aller plus
    loin », hors du cours."""

    # Documents du cours, fixés par `for_documents` (aucun pour la classe de base).
    DOCUMENTS: ClassVar[tuple[str, ...]] = ()
    # Niveau choisi par l'IA : `level` est alors exigé (sinon nouvel essai de l'IA).
    LEVEL_REQUIRED: ClassVar[bool] = False

    title: str
    description: str
    level: Level | None = Field(
        default=None,
        description="Niveau du cours, d'après le sujet et les documents : « debutant », "
        "« intermediaire », « avance » ou « expert » (ignoré si le niveau est imposé).",
    )
    domain: Domain = Field(default="autre", description="Grand domaine du sujet (liste fixe).")
    discipline: str = Field(
        default="",
        description="Discipline du sujet dans ce domaine, en un ou deux mots "
        "(« Mathématiques », « Physique », « Python », « Anglais », « Histoire »…).",
    )
    chapters: list[CoreChapter]
    further: list[ChapterOutline] = Field(
        default_factory=list,
        description="0 à 3 sujets pour aller plus loin, qui sortent du cours.",
    )

    @model_validator(mode="after")
    def _check(self) -> "ChaptersOutline":
        if self.LEVEL_REQUIRED and self.level is None:
            raise ValueError("choisis le niveau du cours (`level`)")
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

    @classmethod
    def with_level(cls) -> type["ChaptersOutline"]:
        """Variante où l'IA doit donner le niveau du cours (niveau choisi par l'IA)."""
        return type("ChaptersOutline", (cls,), {"LEVEL_REQUIRED": True, "__module__": __name__})


def document_label(text: str) -> str:
    """Nom de document tel que l'IA le voit et doit le renvoyer : une ligne, sans chevrons."""
    return " ".join(text.replace("<", "‹").replace(">", "›").split())[:200]


def _check_parts(chapters: list[CoreChapter]) -> None:
    ranks = [PART_ORDER.index(ch.part) for ch in chapters]
    if ranks != sorted(ranks):
        raise ValueError("les chapitres vont des bases à l'approfondissement (champ `part`)")


# Chapitre d'un cours : modules de l'essentiel et des détails.
MAX_ESSENTIALS = 4
MAX_DETAILS = 3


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
        return _clean_name(value)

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

    like_old: list[int] = Field(
        default_factory=list,
        description="Seulement si la consigne liste des parties déjà faites de l'ancien cours : "
        "numéros de celles dont ce module reprend presque tout le contenu. Vide sinon.",
    )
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
        _check_branches([m.branch for m in self.modules])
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
