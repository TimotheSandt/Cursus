"""Extraction du texte des fichiers importés et découpage en passages."""

import io
import re
from dataclasses import dataclass

# Formats lus tels quels comme du texte (code, données, notes…), en plus de PDF et DOCX.
TEXT_KINDS = {
    "txt", "md", "markdown", "rst", "tex", "bib", "log", "csv", "tsv", "json", "jsonl",
    "xml", "yaml", "yml", "toml", "ini", "cfg", "conf", "env", "properties",
    "html", "htm", "css", "scss", "svg",
    "sql", "c", "h", "cpp", "cc", "cxx", "hpp", "hh", "hxx", "ino", "cs", "java", "kt",
    "kts", "scala", "groovy", "gradle", "py", "pyi", "r", "rmd", "jl", "m", "mat", "f90",
    "f", "for", "js", "mjs", "cjs", "jsx", "ts", "tsx", "vue", "svelte", "php", "rb", "go",
    "rs", "swift", "dart", "lua", "pl", "pm", "hs", "ml", "mli", "fs", "ex", "exs", "erl",
    "clj", "lisp", "scm", "rkt", "pro", "asm", "s", "v", "sv", "vhd", "vhdl", "sh", "bash",
    "zsh", "fish", "ps1", "bat", "cmd", "makefile", "mk", "cmake", "dockerfile", "tf",
    "proto", "graphql", "gql", "prisma", "sol", "nim", "zig", "pas", "adb", "ads", "cob",
    "st", "smt2", "lean", "coq", "agda", "pde", "glsl", "hlsl", "wgsl", "cu", "ipynb",
}  # fmt: skip
# Fichiers sans extension reconnus par leur nom.
NAMED_KINDS = {"makefile": "makefile", "dockerfile": "dockerfile", "cmakelists.txt": "cmake"}
SUPPORTED = {"pdf", "docx", *TEXT_KINDS}
# Texte suivi : espaces réduits, mots coupés recollés. Le reste (code…) est gardé tel quel.
PROSE_KINDS = {"pdf", "docx", "txt", "md", "markdown", "rst"}


class ExtractionError(ValueError):
    """Fichier illisible ou format non pris en charge."""


@dataclass(frozen=True)
class Page:
    number: int | None  # numéro de page (PDF) ou None
    text: str


def extension(filename: str) -> str:
    """Extension en minuscules (« cpp »), ou le type d'un fichier nommé (Makefile…), ou ""."""
    base = filename.replace("\\", "/").rsplit("/", 1)[-1].lower()
    if base in NAMED_KINDS:
        return NAMED_KINDS[base]
    return base.rsplit(".", 1)[-1] if "." in base else ""


def file_kind(filename: str) -> str:
    kind = extension(filename)
    if kind not in SUPPORTED:
        raise ExtractionError(
            f"Format non pris en charge : .{kind or '?'} (formats acceptés : PDF, DOCX, "
            "texte, Markdown, code source et données : .sql, .cpp, .py, .csv, .json…)"
        )
    return kind


def notebook_text(data: bytes) -> str:
    """Cellules d'un carnet Jupyter (.ipynb), dans l'ordre, sans les sorties."""
    import json

    try:
        cells = json.loads(data.decode("utf-8", errors="replace")).get("cells", [])
    except (ValueError, AttributeError):
        return data.decode("utf-8", errors="replace")
    parts: list[str] = []
    for cell in cells if isinstance(cells, list) else []:
        if not isinstance(cell, dict):
            continue
        source = cell.get("source", "")
        text = "".join(source) if isinstance(source, list) else str(source)
        label = "Code" if cell.get("cell_type") == "code" else "Texte"
        parts.append(f"[{label}]\n{text}")
    return "\n\n".join(parts)


def decode_text(data: bytes) -> str | None:
    """Texte d'un fichier s'il en est un (UTF-8, ou Latin-1 sans caractère de contrôle),
    None pour un fichier binaire."""
    if b"\x00" in data[:8192]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    text = data.decode("latin-1")
    controls = sum(1 for c in text[:8192] if ord(c) < 32 and c not in "\n\r\t\f")
    return None if controls > 8 else text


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
        elif kind == "ipynb":
            pages = [Page(None, notebook_text(data))]
        else:
            pages = [Page(None, data.decode("utf-8", errors="replace"))]
    except ExtractionError:
        raise
    except Exception as exc:  # les bibliothèques lèvent des erreurs variées sur un fichier abîmé
        raise ExtractionError(f"Impossible de lire {filename} : {exc}") from exc
    prose = kind in PROSE_KINDS
    pages = [Page(p.number, _clean(p.text) if prose else _clean_code(p.text)) for p in pages]
    if not any(p.text for p in pages):
        raise ExtractionError(
            f"Aucun texte trouvé dans {filename} (PDF scanné ? La reconnaissance de texte "
            "n'est pas encore prise en charge.)"
        )
    return pages


def _clean_code(text: str) -> str:
    """Code et données : indentation et espaces gardés (ils ont un sens)."""
    text = text.replace("\x00", "").replace("\r\n", "\n")
    return re.sub(r"\n{4,}", "\n\n\n", text).strip("\n")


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
