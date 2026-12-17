"""Choix de papiers par l'IA parmi de vrais résultats de recherche, et leur enregistrement.

L'IA formule la requête (en anglais, la langue de la plupart des papiers) puis choisit parmi
les résultats renvoyés par client.search ; elle ne peut citer qu'un numéro de cette liste.
"""

import logging
import re

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.base import Provider, generate
from app.config import get_settings
from app.models import Course, CoursePaper, Lesson, LessonPaper, Paper
from app.papers import client
from app.papers.client import FoundPaper
from app.usage import meter

logger = logging.getLogger(__name__)

# Débutant et intermédiaire : articles de synthèse d'abord ; ensuite, recherche primaire.
REVIEW_LEVELS = {"debutant", "intermediaire"}
COURSE_PAPERS = 6
LESSON_PAPERS = 3
PROMPT_ABSTRACT = 1200
_CITATION = re.compile(r"\[P(\d+)\]")

QUERY_SYSTEM = """Tu prépares une recherche dans une base de publications scientifiques
(Semantic Scholar). Donne une requête courte en anglais (3 à 8 mots-clés, termes techniques
du domaine, sans guillemets ni opérateurs) qui trouvera des papiers utiles sur le sujet."""

PICK_SYSTEM = """Tu choisis des lectures scientifiques pour un élève, parmi une liste de VRAIS
papiers numérotés (titre, année, résumé). Règles :
- Ne choisis que des numéros de la liste ; n'invente jamais de papier.
- Choisis ceux qui aident vraiment pour le sujet et le niveau : pour un débutant, des
  synthèses (reviews) ou des papiers fondateurs lisibles ; plus le niveau monte, plus la
  recherche récente et pointue a sa place.
- Écarte les papiers hors sujet, même s'il en reste moins que demandé (liste vide possible).
- Pour chaque papier choisi, une phrase en français : ce que l'élève y trouvera."""


class PaperQuery(BaseModel):
    query: str = Field(description="Requête en anglais, 3 à 8 mots-clés.")


class PaperPick(BaseModel):
    number: int = Field(description="Numéro du papier dans la liste.")
    reason: str = Field(description="Ce que l'élève y trouvera, en une phrase, en français.")


class PaperPicks(BaseModel):
    picks: list[PaperPick]


def _listing(found: list[FoundPaper]) -> str:
    return "\n\n".join(
        f"{i}. {p.title} ({p.year or 's. d.'}{', synthèse' if p.is_review else ''})\n"
        f"Résumé : {p.abstract[:PROMPT_ABSTRACT]}"
        for i, p in enumerate(found, 1)
    )


async def search_query(provider: Provider, subject: str) -> str:
    with meter.context(purpose="papers"):
        result = await generate(provider, QUERY_SYSTEM, f"Sujet :\n{subject}", PaperQuery)
    return result.query


async def find(provider: Provider, query: str, level: str) -> list[FoundPaper]:
    return await client.search(
        query,
        reviews=level in REVIEW_LEVELS,
        api_key=get_settings().semantic_scholar_api_key,
    )


async def pick(
    provider: Provider, subject: str, level: str, found: list[FoundPaper], k: int
) -> list[tuple[FoundPaper, str]]:
    """Les `k` meilleurs papiers de `found` pour ce sujet et ce niveau, avec la raison."""
    if not found:
        return []
    with meter.context(purpose="papers"):
        result = await generate(
            provider,
            PICK_SYSTEM,
            f"Sujet : {subject}\nNiveau de l'élève : {level}\nNombre voulu : {k} au plus\n\n"
            f"Papiers :\n{_listing(found)}",
            PaperPicks,
        )
    chosen: list[tuple[FoundPaper, str]] = []
    seen: set[int] = set()
    for p in result.picks:
        if 1 <= p.number <= len(found) and p.number not in seen and len(chosen) < k:
            seen.add(p.number)
            chosen.append((found[p.number - 1], p.reason.strip()))
    return chosen


def store(session: Session, found: FoundPaper) -> Paper:
    """Papier en base (créé ou mis à jour : citations, PDF libre…)."""
    for _ in range(2):
        try:
            with session.begin_nested():  # un conflit n'annule que cet enregistrement
                paper = session.scalars(
                    select(Paper).where(
                        Paper.source == found.source, Paper.external_id == found.external_id
                    )
                ).first()
                if paper is None:
                    paper = Paper(source=found.source, external_id=found.external_id)
                    session.add(paper)
                paper.title, paper.authors, paper.year = found.title, found.authors, found.year
                paper.abstract, paper.url = found.abstract, found.url
                paper.pdf_url, paper.doi = found.pdf_url, found.doi
                paper.venue, paper.citations = found.venue, found.citations
                paper.is_review = found.is_review
            return paper
        except IntegrityError:
            continue  # même papier enregistré au même moment par une autre requête
    # Même traitement qu'une base injoignable : les papiers sont facultatifs partout.
    raise client.PaperSearchError("enregistrement du papier impossible")


def _set_lesson_papers(
    session: Session, lesson: Lesson, entries: list[tuple[Paper, str, bool]]
) -> None:
    """Remplace les lectures de la leçon (anciennes lignes supprimées d'abord)."""
    lesson.papers.clear()
    session.flush()
    seen: set[int] = set()
    for paper, reason, cited in entries:
        if paper.id in seen:
            continue
        seen.add(paper.id)
        lesson.papers.append(
            LessonPaper(paper=paper, position=len(seen) - 1, reason=reason, cited=cited)
        )


# --- Cours appuyé sur des papiers -------------------------------------------------------------


async def attach_to_course(session: Session, provider: Provider, course: Course) -> None:
    """Choisit les papiers du cours avant le plan. Sans résultat, le cours se fait sans."""
    subject = course.topic
    level = course.level_end or course.level
    with meter.context(**meter.of(course)):
        query = await search_query(provider, subject)
        found = await find(provider, query, level)
        chosen = await pick(provider, subject, level, found, COURSE_PAPERS)
    course.papers.clear()
    session.flush()
    for i, (f, _) in enumerate(chosen):
        course.papers.append(CoursePaper(paper=store(session, f), position=i))
    session.commit()


def format_for_prompt(course: Course) -> str:
    """Papiers du cours numérotés [P1]… pour les prompts du plan et des leçons."""
    return "\n\n".join(
        f"[P{i}] {cp.paper.title} ({', '.join(cp.paper.authors[:3])}"
        f"{' et al.' if len(cp.paper.authors) > 3 else ''}, {cp.paper.year or 's. d.'})\n"
        f"Résumé : {cp.paper.abstract[:PROMPT_ABSTRACT]}"
        for i, cp in enumerate(course.papers, 1)
    )


def record_citations(session: Session, lesson: Lesson, course: Course) -> None:
    """Papiers du cours cités [Pn] dans la leçon : en tête de ses lectures (« cité »)."""
    numbers = sorted({int(n) for n in _CITATION.findall(str(lesson.blocks or ""))})
    cited = [course.papers[n - 1].paper for n in numbers if 1 <= n <= len(course.papers)]
    others = [(lp.paper, lp.reason, False) for lp in lesson.papers if not lp.cited]
    _set_lesson_papers(
        session, lesson, [(p, "Cité dans cette leçon.", True) for p in cited] + others
    )


# --- Lectures d'une leçon et suggestions du tuteur ---------------------------------------------


async def suggest_for_lesson(session: Session, provider: Provider, lesson: Lesson) -> None:
    """« Pour aller plus loin » : quelques papiers choisis pour la leçon (remplace les anciens
    suggérés ; ceux cités dans la leçon restent)."""
    module = lesson.module
    course = module.course
    level = module.level or course.level
    subject = f"{course.title} — {module.title} — {lesson.title} : {lesson.summary}"
    with meter.context(**meter.of(course, module.course_level)):
        query = await search_query(provider, subject)
        found = await find(provider, query, level)
        cited = [(lp.paper, lp.reason, True) for lp in lesson.papers if lp.cited]
        cited_ids = {p.external_id for p, _, _ in cited}
        found = [f for f in found if f.external_id not in cited_ids]
        chosen = await pick(provider, subject, level, found, LESSON_PAPERS)
    stored = [(store(session, f), reason, False) for f, reason in chosen]
    _set_lesson_papers(session, lesson, cited + stored)
    session.commit()


async def for_chat(provider: Provider, query: str, level: str) -> list[Paper]:
    """Papiers trouvés pour le tuteur (non enregistrés : simple affichage)."""
    found = await find(provider, query, level)
    return [_unsaved(f) for f in found[:LESSON_PAPERS]]


def _unsaved(f: FoundPaper) -> Paper:
    return Paper(
        source=f.source,
        external_id=f.external_id,
        title=f.title,
        authors=f.authors,
        year=f.year,
        abstract=f.abstract,
        url=f.url,
        pdf_url=f.pdf_url,
        doi=f.doi,
        venue=f.venue,
        citations=f.citations,
        is_review=f.is_review,
    )
