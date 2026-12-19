"""Routes HTTP des documents."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.routes import UserDep
from app.db import get_session
from app.documents import service
from app.documents.extract import ExtractionError
from app.models import Document

router = APIRouter(prefix="/api/documents")
SessionDep = Annotated[Session, Depends(get_session)]

MAX_BYTES = 20 * 1024 * 1024


class DocumentOut(BaseModel):
    id: int
    filename: str
    kind: str
    size: int
    page_count: int | None
    source_url: str | None
    chunk_count: int
    characters: int
    created_at: datetime
    # Nombre de cours qui s'appuient déjà sur ce document (la création de cours les met de côté).
    course_count: int = 0


def _out(doc: Document, course_count: int = 0) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        filename=doc.filename,
        kind=doc.kind,
        size=doc.size,
        page_count=doc.page_count,
        source_url=doc.source_url,
        chunk_count=len(doc.chunks),
        characters=sum(len(c.text) for c in doc.chunks),
        created_at=doc.created_at,
        course_count=course_count,
    )


@router.get("", response_model=list[DocumentOut])
def list_documents(user: UserDep, session: SessionDep) -> list[DocumentOut]:
    docs = service.list_documents(session, user.id)
    counts = service.course_counts(session, [d.id for d in docs])
    return [_out(d, counts.get(d.id, 0)) for d in docs]


@router.post("", response_model=DocumentOut, status_code=201)
async def upload_document(file: UploadFile, user: UserDep, session: SessionDep) -> DocumentOut:
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Fichier trop volumineux (20 Mo au plus)")
    try:
        document = service.import_document(session, user.id, file.filename or "document", data)
    except ExtractionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _out(document)


class UrlIn(BaseModel):
    url: str = Field(min_length=4, max_length=2000)


@router.post("/url", response_model=DocumentOut, status_code=201)
async def import_url(body: UrlIn, user: UserDep, session: SessionDep) -> DocumentOut:
    """Importe le texte d'une page web (https publique) comme document."""
    try:
        document = await service.import_url(session, user.id, body.url)
    except ExtractionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _out(document)


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: int, user: UserDep, session: SessionDep) -> Response:
    document = session.get(Document, document_id)
    if document is None or document.user_id != user.id:
        raise HTTPException(status_code=404, detail="Document introuvable")
    session.delete(document)
    session.commit()
    return Response(status_code=204)
