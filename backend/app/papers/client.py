"""Recherche de vrais papiers scientifiques : Semantic Scholar, puis arXiv en secours.

Les papiers viennent toujours de ces bases, jamais de l'IA : un modèle laissé seul invente
volontiers des références plausibles qui n'existent pas. L'IA ne fait que formuler la requête
et choisir parmi les résultats (voir service.py).

Semantic Scholar marche sans clé (quota partagé, parfois saturé : réponse 429) ; une clé
gratuite (SEMANTIC_SCHOLAR_API_KEY dans backend/.env) donne un quota propre. arXiv ne demande
rien mais ne couvre que la physique, les maths, l'informatique et quelques domaines voisins.
"""

import logging
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx2

logger = logging.getLogger(__name__)

S2_URL = "https://api.semanticscholar.org/graph/v1/paper/search"
S2_FIELDS = (
    "title,authors,year,abstract,externalIds,url,openAccessPdf,citationCount,venue,publicationTypes"
)
ARXIV_URL = "https://export.arxiv.org/api/query"
_ATOM = {"a": "http://www.w3.org/2005/Atom"}
_TIMEOUT = httpx2.Timeout(20.0, connect=10.0)
MAX_ABSTRACT = 2500


class PaperSearchError(Exception):
    """Aucune base n'a répondu (message montré à l'utilisateur)."""


@dataclass
class FoundPaper:
    source: str  # « semantic_scholar » ou « arxiv »
    external_id: str
    title: str
    authors: list[str]
    year: int | None
    abstract: str
    url: str
    pdf_url: str | None = None
    doi: str | None = None
    venue: str | None = None
    citations: int | None = None
    is_review: bool = False
    extra: dict[str, Any] = field(default_factory=dict)


# Remplacé dans les tests par un client qui répond sans réseau.
ClientFactory = Callable[[], httpx2.AsyncClient]


def _default_client() -> httpx2.AsyncClient:
    return httpx2.AsyncClient(timeout=_TIMEOUT, follow_redirects=True)


client_factory: ClientFactory = _default_client


def _clean(text: str | None) -> str:
    return " ".join((text or "").split())


def _web(url: str | None) -> str | None:
    """Adresse http(s) seulement : elle finit en lien dans la page (pas de « javascript: »)."""
    url = (url or "").strip()
    return url if url.startswith(("https://", "http://")) else None


async def _semantic_scholar(
    http: httpx2.AsyncClient, query: str, limit: int, reviews: bool, api_key: str | None
) -> list[FoundPaper]:
    params: dict[str, Any] = {"query": query, "limit": limit, "fields": S2_FIELDS}
    if reviews:
        params["publicationTypes"] = "Review"
    headers = {"x-api-key": api_key} if api_key else {}
    response = await http.get(S2_URL, params=params, headers=headers)
    response.raise_for_status()
    found = []
    for item in response.json().get("data") or []:
        title = _clean(item.get("title"))
        abstract = _clean(item.get("abstract"))
        if not title or not abstract:
            continue  # sans résumé, ni l'IA ni l'élève ne peuvent juger le papier
        ids = item.get("externalIds") or {}
        pdf = (item.get("openAccessPdf") or {}).get("url") or None
        doi = ids.get("DOI")
        found.append(
            FoundPaper(
                source="semantic_scholar",
                external_id=str(item.get("paperId") or ""),
                title=title,
                authors=[a["name"] for a in item.get("authors") or [] if a.get("name")],
                year=item.get("year"),
                abstract=abstract[:MAX_ABSTRACT],
                url=f"https://doi.org/{doi}" if doi else _web(item.get("url")) or "",
                pdf_url=_web(pdf),
                doi=doi,
                venue=_clean(item.get("venue")) or None,
                citations=item.get("citationCount"),
                is_review="Review" in (item.get("publicationTypes") or []),
            )
        )
    return [p for p in found if p.external_id and p.url]


async def _arxiv(http: httpx2.AsyncClient, query: str, limit: int) -> list[FoundPaper]:
    params: dict[str, str | int] = {
        "search_query": f"all:{query}",
        "max_results": limit,
        "sortBy": "relevance",
    }
    response = await http.get(ARXIV_URL, params=params)
    response.raise_for_status()
    # Flux Atom simple : aucune déclaration DOCTYPE ni entité attendue. Refusées avant l'analyse
    # (entités externes, expansion d'entités en chaîne).
    if re.search(r"<!(DOCTYPE|ENTITY)", response.text, re.IGNORECASE):
        raise ET.ParseError("DOCTYPE ou entité refusé dans la réponse d'arXiv")
    root = ET.fromstring(response.text)
    found = []
    for entry in root.findall("a:entry", _ATOM):
        raw_id = _clean(entry.findtext("a:id", "", _ATOM))
        title = _clean(entry.findtext("a:title", "", _ATOM))
        abstract = _clean(entry.findtext("a:summary", "", _ATOM))
        if not raw_id or not title or not abstract:
            continue
        arxiv_id = raw_id.rsplit("/abs/", 1)[-1]
        if not re.fullmatch(r"[\w./-]+", arxiv_id):
            continue
        pdf = next(
            (
                link.get("href")
                for link in entry.findall("a:link", _ATOM)
                if link.get("title") == "pdf"
            ),
            None,
        )
        published = entry.findtext("a:published", "", _ATOM)
        found.append(
            FoundPaper(
                source="arxiv",
                external_id=arxiv_id,
                title=title,
                authors=[
                    _clean(a.findtext("a:name", "", _ATOM))
                    for a in entry.findall("a:author", _ATOM)
                ],
                year=int(published[:4]) if published[:4].isdigit() else None,
                abstract=abstract[:MAX_ABSTRACT],
                url=f"https://arxiv.org/abs/{arxiv_id}",
                pdf_url=_web(pdf),
                venue="arXiv",
            )
        )
    return found


async def search(
    query: str, limit: int = 10, *, reviews: bool = False, api_key: str | None = None
) -> list[FoundPaper]:
    """Papiers pour une requête (de préférence en anglais). Synthèses seulement avec `reviews`,
    élargi à tous les papiers s'il n'y en a pas assez."""
    query = _clean(query)[:300]
    if not query:
        return []
    async with client_factory() as http:
        try:
            papers = await _semantic_scholar(http, query, limit, reviews, api_key)
        except (httpx2.HTTPError, ValueError) as exc:
            logger.warning("Semantic Scholar indisponible (%s) : repli sur arXiv", exc)
            papers = []
        else:
            if reviews and len(papers) < 3:
                try:
                    papers += await _semantic_scholar(http, query, limit, False, api_key)
                except (httpx2.HTTPError, ValueError) as exc:
                    # Élargissement raté (quota) : les synthèses déjà trouvées restent.
                    logger.warning("Semantic Scholar, recherche élargie : %s", exc)
        if papers:
            return _unique(papers)[:limit]
        try:
            return _unique(await _arxiv(http, query, limit))[:limit]
        except (httpx2.HTTPError, ET.ParseError) as exc:
            logger.warning("arXiv indisponible : %s", exc)
            raise PaperSearchError(
                "Les bases de papiers scientifiques ne répondent pas pour le moment : réessaie "
                "dans quelques minutes."
            ) from exc


def _unique(papers: list[FoundPaper]) -> list[FoundPaper]:
    seen: set[str] = set()
    out = []
    for p in papers:
        key = p.doi or p.title.lower()
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out
