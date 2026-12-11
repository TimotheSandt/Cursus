"""Routes HTTP des documents."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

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
    chunk_count: int
    characters: int
    created_at: datetime


def _out(doc: Document) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        filename=doc.filename,
        kind=doc.kind,
        size=doc.size,
        page_count=doc.page_count,
        chunk_count=len(doc.chunks),
        characters=sum(len(c.text) for c in doc.chunks),
        created_at=doc.created_at,
    )


@router.get("", response_model=list[DocumentOut])
def list_documents(session: SessionDep) -> list[DocumentOut]:
    return [_out(d) for d in service.list_documents(session)]


@router.post("", response_model=DocumentOut, status_code=201)
async def upload_document(file: UploadFile, session: SessionDep) -> DocumentOut:
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Fichier trop volumineux (20 Mo au plus)")
    try:
        document = service.import_document(session, file.filename or "document", data)
    except ExtractionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _out(document)


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: int, session: SessionDep) -> Response:
    document = session.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document introuvable")
    session.delete(document)
    session.commit()
    return Response(status_code=204)
