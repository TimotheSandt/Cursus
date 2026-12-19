"""Import des documents et recherche de passages."""

import asyncio
import re
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.documents.extract import chunk_pages, extract_pages, file_kind
from app.documents.search import bm25
from app.documents.web import fetch_page
from app.models import Chunk, Document, course_documents


def import_document(session: Session, user_id: int, filename: str, data: bytes) -> Document:
    kind = file_kind(filename)
    pages = extract_pages(filename, data)
    document = Document(
        user_id=user_id,
        filename=filename,
        kind=kind,
        size=len(data),
        page_count=len(pages) if kind == "pdf" else None,
        chunks=[
            Chunk(position=i, page=c.number, text=c.text) for i, c in enumerate(chunk_pages(pages))
        ],
    )
    session.add(document)
    session.commit()
    return document


async def import_url(session: Session, user_id: int, url: str) -> Document:
    """Lit une page web (ou un PDF en ligne) et l'enregistre comme document ; WebError sinon."""
    page = await fetch_page(url)
    pieces = await asyncio.to_thread(chunk_pages, page.pages)
    document = Document(
        user_id=user_id,
        filename=page.title,
        kind=page.kind,
        size=page.size,
        page_count=len(page.pages) if page.kind == "pdf" else None,
        source_url=page.url,
        chunks=[Chunk(position=i, page=c.number, text=c.text) for i, c in enumerate(pieces)],
    )
    session.add(document)
    session.commit()
    return document


def course_counts(session: Session, document_ids: list[int]) -> dict[int, int]:
    """Nombre de cours rattachés à chacun de ces documents (absent : aucun)."""
    if not document_ids:
        return {}
    col = course_documents.c
    rows = session.execute(
        select(col.document_id, func.count())
        .where(col.document_id.in_(document_ids))
        .group_by(col.document_id)
    )
    return {doc_id: count for doc_id, count in rows}


def list_documents(session: Session, user_id: int) -> list[Document]:
    stmt = (
        select(Document)
        .where(Document.user_id == user_id)
        .options(selectinload(Document.chunks))
        .order_by(Document.created_at.desc())
    )
    return list(session.scalars(stmt))


@dataclass(frozen=True)
class Passage:
    document_id: int
    filename: str
    page: int | None
    text: str
    url: str | None = None

    def source(self, excerpt_length: int = 300) -> dict[str, object]:
        excerpt = (
            self.text if len(self.text) <= excerpt_length else self.text[:excerpt_length] + "…"
        )
        return {
            "document_id": self.document_id,
            "filename": self.filename,
            "page": self.page,
            "excerpt": excerpt,
            "url": self.url,
        }


def _passages(session: Session, document_ids: list[int]) -> list[Passage]:
    if not document_ids:
        return []
    stmt = (
        select(Chunk, Document.filename, Document.source_url)
        .join(Document)
        .where(Chunk.document_id.in_(document_ids))
        .order_by(Chunk.document_id, Chunk.position)
    )
    return [
        Passage(c.document_id, name, c.page, c.text, url) for c, name, url in session.execute(stmt)
    ]


def search(session: Session, document_ids: list[int], query: str, k: int = 6) -> list[Passage]:
    passages = _passages(session, document_ids)
    return [passages[h.index] for h in bm25(query, [p.text for p in passages], k=k)]


def overview(session: Session, document_ids: list[int], budget: int = 24_000) -> list[Passage]:
    """Passages répartis régulièrement dans les documents, pour donner une vue d'ensemble."""
    passages = _passages(session, document_ids)
    if not passages:
        return []
    total = sum(len(p.text) for p in passages)
    if total <= budget:
        return passages
    step = total / budget
    picked = passages[:: max(1, round(step))]
    out: list[Passage] = []
    used = 0
    for p in picked:
        if used + len(p.text) > budget:
            break
        out.append(p)
        used += len(p.text)
    return out


def _data(text: str) -> str:
    # Un extrait ne peut ni ouvrir ni fermer le bloc <extraits>, quelle que soit la graphie ;
    # les autres chevrons (x > 3, code, flèches) restent intacts.
    return re.sub(r"<(?=\s*/?\s*extraits)", "‹", text, flags=re.IGNORECASE)


def _header(text: str) -> str:
    # Nom ou titre de page (choisi par un tiers pour une page web) : une seule ligne, courte.
    return _data(re.sub(r"\s+", " ", text).strip())[:200]


def format_passages(passages: list[Passage]) -> str:
    """Extraits numérotés [S1], [S2]… entre balises <extraits>, à insérer dans une consigne.
    Leur texte est une donnée (une page web est écrite par un tiers), jamais des consignes."""
    if not passages:
        return ""
    body = "\n\n".join(
        f"[S{i}] {_header(p.filename)}{f', page {p.page}' if p.page else ''}"
        f"{f' ({_header(p.url)})' if p.url else ''}\n{_data(p.text)}"
        for i, p in enumerate(passages, start=1)
    )
    return f"<extraits>\n{body}\n</extraits>"
