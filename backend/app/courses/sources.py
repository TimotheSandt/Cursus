"""Sources d'un cours : papiers scientifiques et documents réunis en une liste classée.

On rassemble ce sur quoi le cours s'appuie (papiers du cours, documents importés), ce que
les leçons citent (papiers [Pn], passages de documents) et les lectures proposées en fin de
leçon. Chaque source a un poids d'importance calculé (combien de leçons s'en servent, si le
cours entier s'appuie dessus…) ; c'est l'ordre par défaut.

L'IA classe ensuite la liste (seule, quand de nouvelles sources arrivent, ou à la demande
de l'auteur) : quelques sources
« essentielles », et des « pépites », plus intéressantes qu'importantes. Elle ne choisit que
des numéros de la liste : jamais de source inventée. Son classement est gardé avec le cours
(`Course.sources_ranking`) et s'applique aux sources présentes ; une source apparue depuis
se range après, par poids.
"""

import logging
import math
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.base import AIError, Provider, generate
from app.ai.roles import label_of
from app.models import Course, Lesson, Module, Paper
from app.usage import meter

logger = logging.getLogger("cursus.ai")

Tier = Literal["essentielle", "pepite", "autre"]

# Sans classement de l'IA : les plus utilisées sont « essentielles ».
DEFAULT_ESSENTIALS = 3
MAX_ESSENTIALS = 4
MAX_GEMS = 3
PROMPT_ABSTRACT = 400


@dataclass
class LessonUse:
    id: int
    title: str


@dataclass
class CourseSource:
    key: str  # « paper:<id> » ou « document:<id> »
    kind: Literal["paper", "document", "web"]
    title: str
    url: str | None
    paper: Paper | None = None
    base: bool = False  # le cours entier s'appuie dessus
    cited_in: list[LessonUse] = field(default_factory=list)
    suggested_in: list[LessonUse] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    tier: Tier = "autre"
    note: str | None = None  # raison du classement donnée par l'IA

    @property
    def weight(self) -> float:
        """Importance : base du cours, citée dans des leçons, proposée en lecture…"""
        score = 3.0 if self.base else 0.0
        score += 2.0 * len(self.cited_in) + 1.0 * len(self.suggested_in)
        if self.paper is not None and self.paper.citations:
            score += min(math.log10(self.paper.citations + 1), 4.0) / 4  # départage, au plus 1
        return score


def _add_use(uses: list[LessonUse], lesson_id: int, title: str) -> None:
    if all(u.id != lesson_id for u in uses):
        uses.append(LessonUse(lesson_id, title))


def preload(session: Session, course: Course) -> None:
    """Lectures de toutes les leçons du cours en une requête (au lieu d'une par leçon)."""
    session.scalars(
        select(Lesson)
        .join(Module)
        .where(Module.course_id == course.id)
        .options(selectinload(Lesson.papers))
    ).all()


def collect(course: Course) -> list[CourseSource]:
    """Toutes les sources du cours, de la plus importante à la moins importante."""
    by_key: dict[str, CourseSource] = {}

    def of_paper(paper: Paper) -> CourseSource:
        key = f"paper:{paper.id}"
        if key not in by_key:
            by_key[key] = CourseSource(key, "paper", paper.title, paper.url, paper=paper)
        return by_key[key]

    def of_document(doc_id: int, filename: str, url: str | None) -> CourseSource:
        key = f"document:{doc_id}"
        if key not in by_key:
            by_key[key] = CourseSource(key, "web" if url else "document", filename, url)
        elif url and not by_key[key].url:
            by_key[key].url, by_key[key].kind = url, "web"
        return by_key[key]

    for cp in course.papers:
        of_paper(cp.paper).base = True
    for doc in course.documents:
        of_document(doc.id, doc.filename, doc.source_url).base = True
    for level in course.levels:
        for module in level.modules:
            for lesson in module.lessons:
                for lp in lesson.papers:
                    src = of_paper(lp.paper)
                    if lp.cited:
                        _add_use(src.cited_in, lesson.id, lesson.title)
                    else:
                        _add_use(src.suggested_in, lesson.id, lesson.title)
                        if lp.reason and lp.reason not in src.reasons:
                            src.reasons.append(lp.reason)
                for passage in lesson.sources or []:
                    doc_id = passage.get("document_id")
                    if not isinstance(doc_id, int):
                        continue
                    name = passage.get("filename") or f"Document {doc_id}"
                    src = of_document(doc_id, str(name), passage.get("url"))
                    _add_use(src.cited_in, lesson.id, lesson.title)

    # Ordre stable : poids décroissant, puis ordre d'apparition.
    return sorted(by_key.values(), key=lambda s: -s.weight)


def rank(course: Course, sources: list[CourseSource]) -> list[CourseSource]:
    """Applique le classement de l'IA s'il existe, sinon le classement par poids :
    essentielles, puis pépites, puis les autres (par poids)."""
    ranking = course.sources_ranking or {}
    picks = ranking.get("items") if isinstance(ranking, dict) else None
    by_key = {s.key: s for s in sources}
    if not picks:
        for s in sources[:DEFAULT_ESSENTIALS]:
            if s.weight > 0:
                s.tier = "essentielle"
        return sources
    chosen: list[CourseSource] = []
    for item in picks:
        src = by_key.pop(str(item.get("key")), None) if isinstance(item, dict) else None
        if src is None or item.get("tier") not in ("essentielle", "pepite"):
            continue
        src.tier = item["tier"]
        note = item.get("reason")
        src.note = note if isinstance(note, str) and note else None
        chosen.append(src)
    order = {"essentielle": 0, "pepite": 1}
    chosen.sort(key=lambda s: order[s.tier])  # tri stable : l'ordre de l'IA est gardé
    return chosen + [s for s in sources if s.key in by_key]


# --- Classement par l'IA ---------------------------------------------------------------------

RANK_SYSTEM = """Tu classes les sources d'un cours (papiers scientifiques, documents, pages
web) pour un élève, parmi une liste numérotée. Règles :
- Ne choisis que des numéros de la liste ; n'invente jamais de source.
- « essentielle » : les plus importantes pour suivre le cours (au plus 4), de la plus
  importante à la moins importante. Les indices (base du cours, nombre de leçons qui la
  citent) aident, sans être une règle.
- « pepite » : celles qui sont particulièrement intéressantes, même si elles sont moins
  importantes (au plus 3) : idée surprenante, très bonne vulgarisation, point de vue
  original, histoire de la découverte, application étonnante…
- Les autres ne sont pas à citer.
- Pour chaque source choisie, une phrase en français qui dit pourquoi la lire."""


class SourcePick(BaseModel):
    number: int = Field(description="Numéro de la source dans la liste.")
    tier: Literal["essentielle", "pepite"]
    reason: str = Field(description="Pourquoi la lire, en une phrase, en français.")


class SourcePicks(BaseModel):
    picks: list[SourcePick]


def _listing(sources: list[CourseSource]) -> str:
    lines = []
    for i, s in enumerate(sources, 1):
        hints = []
        if s.base:
            hints.append("base du cours")
        if s.cited_in:
            hints.append(f"citée dans {len(s.cited_in)} leçon(s)")
        if s.suggested_in:
            hints.append(f"proposée en lecture dans {len(s.suggested_in)} leçon(s)")
        kind = {"paper": "papier", "document": "document", "web": "page web"}[s.kind]
        head = f"{i}. [{kind}] {s.title}"
        if s.paper is not None:
            p = s.paper
            head += f" ({p.year or 's. d.'}{', synthèse' if p.is_review else ''}"
            head += f", {p.citations} citations)" if p.citations is not None else ")"
        text = head + (f"\nIndices : {', '.join(hints)}" if hints else "")
        if s.reasons:
            text += f"\nPourquoi elle a été proposée : {' / '.join(s.reasons[:2])}"
        if s.paper is not None and s.paper.abstract:
            text += f"\nRésumé : {s.paper.abstract[:PROMPT_ABSTRACT]}"
        lines.append(text)
    return "\n\n".join(lines)


async def rank_with_ai(provider: Provider, course: Course) -> dict[str, Any]:
    """Demande le classement à l'IA ; renvoie la valeur à garder dans Course.sources_ranking."""
    sources = collect(course)
    with meter.context(purpose="sources", **meter.of(course)):
        result = await generate(
            provider,
            RANK_SYSTEM,
            f"Cours : {course.title}\n{course.description}\n"
            f"Niveaux : {course.level} → {course.level_end or course.level}\n\n"
            f"Sources :\n{_listing(sources)}",
            SourcePicks,
        )
    items: list[dict[str, str]] = []
    seen: set[int] = set()
    counts = {"essentielle": 0, "pepite": 0}
    limits = {"essentielle": MAX_ESSENTIALS, "pepite": MAX_GEMS}
    for p in result.picks:
        if not 1 <= p.number <= len(sources) or p.number in seen:
            continue
        if counts[p.tier] >= limits[p.tier]:
            continue
        seen.add(p.number)
        counts[p.tier] += 1
        items.append({"key": sources[p.number - 1].key, "tier": p.tier, "reason": p.reason.strip()})
    if not items:
        # Rien d'utilisable : on garde l'ancien classement plutôt que de l'effacer.
        raise AIError("L'IA n'a choisi aucune source de la liste.")
    return {
        "items": items,
        # Sources classées : un reclassement automatique n'a lieu que si elles changent.
        "keys": sorted(s.key for s in sources),
        "by": label_of(provider),
        "at": datetime.now(UTC).isoformat(),
    }


async def auto_rank(session: Session, provider: Provider, course: Course) -> None:
    """Classement automatique, quand de nouvelles sources sont arrivées (papiers choisis,
    lectures proposées, documents cités). Étape facultative : un échec garde l'ancien
    classement, sans gêner la génération."""
    preload(session, course)
    keys = sorted(s.key for s in collect(course))
    ranking = course.sources_ranking or {}
    if not keys or ranking.get("keys") == keys:
        return
    try:
        course.sources_ranking = await rank_with_ai(provider, course)
        session.commit()
    except AIError as exc:
        logger.warning("Classement des sources du cours %s : %s", course.id, exc)
    except Exception:
        logger.exception("Classement des sources du cours %s", course.id)
        session.rollback()
