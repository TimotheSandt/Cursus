"""Import des documents et recherche de passages."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.documents.extract import chunk_pages, extract_pages, file_kind
from app.documents.search import bm25
from app.models import Chunk, Document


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

    def source(self, excerpt_length: int = 300) -> dict[str, object]:
        excerpt = (
            self.text if len(self.text) <= excerpt_length else self.text[:excerpt_length] + "…"
        )
        return {
            "document_id": self.document_id,
            "filename": self.filename,
            "page": self.page,
            "excerpt": excerpt,
        }


def _passages(session: Session, document_ids: list[int]) -> list[Passage]:
    if not document_ids:
        return []
    stmt = (
        select(Chunk, Document.filename)
        .join(Document)
        .where(Chunk.document_id.in_(document_ids))
        .order_by(Chunk.document_id, Chunk.position)
    )
    return [Passage(c.document_id, name, c.page, c.text) for c, name in session.execute(stmt)]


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


def format_passages(passages: list[Passage]) -> str:
    """Extraits numérotés [S1], [S2]… à insérer dans une consigne."""
    return "\n\n".join(
        f"[S{i}] {p.filename}{f', page {p.page}' if p.page else ''}\n{p.text}"
        for i, p in enumerate(passages, start=1)
    )
