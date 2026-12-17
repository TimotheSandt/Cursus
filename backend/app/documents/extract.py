"""Extraction du texte des fichiers importés et découpage en passages."""

import io
import re
from dataclasses import dataclass

SUPPORTED = {"pdf", "docx", "txt", "md"}


class ExtractionError(ValueError):
    """Fichier illisible ou format non pris en charge."""


@dataclass(frozen=True)
class Page:
    number: int | None  # numéro de page (PDF) ou None
    text: str


def file_kind(filename: str) -> str:
    kind = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if kind not in SUPPORTED:
        raise ExtractionError(
            f"Format non pris en charge : .{kind or '?'} (formats acceptés : PDF, DOCX, TXT, MD)"
        )
    return kind


def extract_pages(filename: str, data: bytes) -> list[Page]:
    kind = file_kind(filename)
    try:
        if kind == "pdf":
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data))
            pages = [Page(i + 1, page.extract_text() or "") for i, page in enumerate(reader.pages)]
        elif kind == "docx":
            from docx import Document

            doc = Document(io.BytesIO(data))
            pages = [Page(None, "\n\n".join(p.text for p in doc.paragraphs))]
        else:
            pages = [Page(None, data.decode("utf-8", errors="replace"))]
    except ExtractionError:
        raise
    except Exception as exc:  # les bibliothèques lèvent des erreurs variées sur un fichier abîmé
        raise ExtractionError(f"Impossible de lire {filename} : {exc}") from exc
    pages = [Page(p.number, _clean(p.text)) for p in pages]
    if not any(p.text for p in pages):
        raise ExtractionError(
            f"Aucun texte trouvé dans {filename} (PDF scanné ? La reconnaissance de texte "
            "n'est pas encore prise en charge.)"
        )
    return pages


def _clean(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"-\n(\w)", r"\1", text)  # mots coupés en fin de ligne
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_pages(pages: list[Page], size: int = 1200, overlap: int = 200) -> list[Page]:
    """Découpe en passages d'environ `size` caractères, coupés sur des fins de phrase."""
    chunks: list[Page] = []
    for page in pages:
        text = page.text
        start = 0
        while start < len(text):
            end = min(len(text), start + size)
            if end < len(text):
                window = text[start:end]
                cut = max(window.rfind("\n\n"), window.rfind(". "), window.rfind("\n"))
                if cut > size // 2:
                    end = start + cut + 1
            piece = text[start:end].strip()
            if piece:
                chunks.append(Page(page.number, piece))
            if end >= len(text):
                break
            start = max(end - overlap, start + 1)
    return chunks
