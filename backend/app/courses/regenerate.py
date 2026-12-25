"""Régénérer un cours (CAD-06..08) : ce que l'on garde de l'ancien, ce que chacun en avait déjà
fait, et les pages web dont le contenu a changé depuis la création."""

import asyncio
import re
from collections.abc import Iterable
from typing import Any, Literal

from pydantic import BaseModel

from app.documents.extract import ExtractionError, chunk_pages
from app.documents.web import fetch_page
from app.models import Course, Document, Module

# « parts » : l'IA garde telles quelles les parties qui servent encore, et reprend des idées ;
# « ideas » : tout est réécrit, en reprenant ce qui était bon ; « none » : de zéro.
Keep = Literal["parts", "ideas", "none"]

# Part des modules d'un niveau déjà faits dans l'ancienne version pour dire qu'on le connaît.
SEEN_RATIO = 0.8

# Exercices et illustrations d'une leçon, nommés pour l'IA (le reste est du texte).
BLOCK_NAMES = {
    "function_plot": "graphique à manipuler",
    "quiz": "quiz",
    "ordering": "remise en ordre",
    "numeric": "réponse numérique",
    "fill_blank": "texte à trous",
    "image": "vraie image",
    "open_answer": "question ouverte corrigée par l'IA",
    "diagram": "schéma",
    "scene3d": "scène 3D",
    "simulation": "simulation",
    "sandbox": "atelier interactif",
}


def block_names(module: Module) -> list[str]:
    """Exercices et illustrations déjà présents dans un module."""
    found = {b.get("type") for le in module.lessons for b in le.blocks or []}
    return [name for kind, name in BLOCK_NAMES.items() if kind in found]


# --- Ce que chacun avait déjà fait dans l'ancienne version ---------------------------------
# Course.regeneration : {"keep", "modernize", "parts": [{"n", "title", "lessons"}],
# "done": {id du compte: [n…]}}. `parts` : modules de l'ancien cours faits par quelqu'un.


def seen_parts(course: Course, user_id: int) -> set[int]:
    """Numéros des parties de l'ancien cours que ce compte avait faites."""
    done: dict[str, list[int]] = (course.regeneration or {}).get("done", {})
    return set(done.get(str(user_id), []))


def was_seen(module: Module, seen: set[int]) -> bool:
    """Ce module reprend presque à l'identique des parties déjà faites par le compte."""
    return bool(module.similar_to) and set(module.similar_to or []) <= seen


def old_parts(modules: Iterable[tuple[Module, set[int]]]) -> dict[str, Any]:
    """Souvenir des modules qui vont disparaître ; pour chacun, les comptes qui l'ont fait."""
    parts: list[dict[str, Any]] = []
    done: dict[str, list[int]] = {}
    for module, users in modules:
        if not users:
            continue
        n = len(parts) + 1
        lessons = [le.title for le in module.lessons if le.kind == "lesson"]
        parts.append({"n": n, "title": module.title, "lessons": lessons})
        for user_id in sorted(users):
            done.setdefault(str(user_id), []).append(n)
    return {"parts": parts, "done": done}


def known_numbers(course: Course, numbers: list[int]) -> list[int] | None:
    """Numéros donnés par l'IA, sans ceux qui n'existent pas (None : aucun)."""
    known = {p["n"] for p in (course.regeneration or {}).get("parts", [])}
    return [n for n in dict.fromkeys(numbers) if n in known] or None


# --- Pages web du cours : ont-elles changé ? -----------------------------------------------

SourceState = Literal["same", "changed", "very_different", "unreachable"]
SAME_RATIO = 0.95
CLOSE_RATIO = 0.6
_SHINGLE = 4
_MAX_AT_ONCE = 4


class SourceCheck(BaseModel):
    document_id: int
    filename: str
    url: str
    state: SourceState


def _shingles(text: str) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", text.casefold())
    return {tuple(words[i : i + _SHINGLE]) for i in range(max(1, len(words) - _SHINGLE + 1))}


def compare_texts(old: str, new: str) -> SourceState:
    """Suites de mots communes aux deux versions d'une page."""
    a, b = _shingles(old), _shingles(new)
    ratio = len(a & b) / len(a | b)
    if ratio >= SAME_RATIO:
        return "same"
    return "changed" if ratio >= CLOSE_RATIO else "very_different"


async def check_sources(documents: list[Document]) -> list[SourceCheck]:
    """Relit les pages web du cours (https public seulement, comme à l'import) et les compare au
    texte gardé. Rien n'est enregistré."""
    pages = [
        (d.id, d.filename, d.source_url, "\n".join(c.text for c in d.chunks))
        for d in documents
        if d.source_url
    ]
    gate = asyncio.Semaphore(_MAX_AT_ONCE)

    async def check(doc_id: int, name: str, url: str, old: str) -> SourceCheck:
        async with gate:
            try:
                page = await fetch_page(url)
                # Même découpage qu'à l'import, pour comparer la même chose.
                pieces = await asyncio.to_thread(chunk_pages, page.pages)
                state = compare_texts(old, "\n".join(p.text for p in pieces))
            except ExtractionError:
                state = "unreachable"
        return SourceCheck(document_id=doc_id, filename=name, url=url, state=state)

    return list(await asyncio.gather(*(check(*p) for p in pages)))
