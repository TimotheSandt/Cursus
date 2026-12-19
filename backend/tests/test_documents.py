import io

import pytest
from docx import Document as DocxDocument
from fastapi.testclient import TestClient

from app.documents.extract import ExtractionError, Page, chunk_pages, extract_pages
from app.documents.search import bm25, tokenize
from tests.conftest import LESSON, PLAN, FakeProvider


def make_pdf(pages: list[str]) -> bytes:
    """Petit PDF valide avec une ligne de texte par page (Helvetica)."""
    objects: list[bytes] = []
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(len(pages)))
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode())
    font = 3 + 2 * len(pages)
    for i, text in enumerate(pages):
        content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {4 + 2 * i} 0 R "
            f"/Resources << /Font << /F1 {font} 0 R >> >> >>".encode()
        )
        objects.append(b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = io.BytesIO(b"%PDF-1.4\n")
    offsets = []
    for n, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % n + body + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for off in offsets:
        out.write(b"%010d 00000 n \n" % off)
    out.write(
        b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, xref)
    )
    return out.getvalue()


def make_docx(paragraphs: list[str]) -> bytes:
    doc = DocxDocument()
    for p in paragraphs:
        doc.add_paragraph(p)
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def test_extract_pdf_keeps_page_numbers() -> None:
    pages = extract_pages("cours.pdf", make_pdf(["La loi de Ohm", "Les condensateurs"]))
    assert [(p.number, p.text) for p in pages] == [(1, "La loi de Ohm"), (2, "Les condensateurs")]


def test_extract_docx_and_text() -> None:
    assert "Thermodynamique" in extract_pages("notes.docx", make_docx(["Thermodynamique"]))[0].text
    assert extract_pages("notes.md", b"# Titre\n\nTexte") == [Page(None, "# Titre\n\nTexte")]


@pytest.mark.parametrize(
    ("name", "data", "message"),
    [
        ("image.png", b"x", "non pris en charge"),
        ("vide.txt", b"   ", "Aucun texte"),
        ("abime.pdf", b"%PDF-1.4 n'importe quoi", "Impossible de lire"),
    ],
)
def test_extract_errors(name: str, data: bytes, message: str) -> None:
    with pytest.raises(ExtractionError, match=message):
        extract_pages(name, data)


def test_chunks_overlap_and_cover_the_text() -> None:
    text = " ".join(f"Phrase numéro {i}." for i in range(400))
    chunks = chunk_pages([Page(3, text)], size=500, overlap=100)
    assert len(chunks) > 5
    assert all(len(c.text) <= 500 and c.number == 3 for c in chunks)
    assert chunks[0].text.endswith(".")
    assert "Phrase numéro 399." in chunks[-1].text


def test_bm25_finds_the_relevant_passage() -> None:
    passages = [
        "La résistance électrique se mesure en ohms.",
        "Le condensateur stocke des charges électriques.",
        "La photosynthèse produit de l'oxygène.",
    ]
    hits = bm25("Comment mesurer une résistance ?", passages)
    assert hits[0].index == 0
    assert all(h.index != 2 for h in hits)
    assert bm25("le la les", passages) == []
    assert tokenize("Électriques, électrique") == ["electriqu", "electriqu"]


def _upload(client: TestClient, name: str, data: bytes) -> dict:  # type: ignore[type-arg]
    response = client.post("/api/documents", files={"file": (name, data)})
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def test_upload_list_delete(client: TestClient) -> None:
    doc = _upload(client, "cours.pdf", make_pdf(["Ohm", "Kirchhoff"]))
    assert doc["page_count"] == 2 and doc["chunk_count"] == 2
    assert [d["filename"] for d in client.get("/api/documents").json()] == ["cours.pdf"]
    assert client.delete(f"/api/documents/{doc['id']}").status_code == 204
    assert client.get("/api/documents").json() == []


def test_upload_rejects_unreadable_file(client: TestClient) -> None:
    response = client.post("/api/documents", files={"file": ("photo.jpg", b"...")})
    assert response.status_code == 422
    assert "non pris en charge" in response.json()["detail"]


def test_course_from_documents_uses_extracts_and_records_sources(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    doc = _upload(
        client,
        "electricite.md",
        "La loi d'Ohm : U = R I.\n\nLe courant se mesure avec un ampèremètre.".encode(),
    )
    fake_provider.responses.extend(PLAN)
    created = client.post(
        "/api/courses", json={"topic": "mon cours", "document_ids": [doc["id"]]}
    ).json()
    course = client.get(f"/api/courses/{created['id']}").json()
    assert course["documents"] == [{"id": doc["id"], "filename": "electricite.md"}]
    assert "[S1] electricite.md" in fake_provider.prompts[0]

    lesson_id = course["levels"][0]["modules"][2]["lessons"][0]["id"]  # « U = RI »
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{lesson_id}/generate")
    lesson = client.get(f"/api/lessons/{lesson_id}").json()
    assert "loi d'Ohm" in fake_provider.prompts[1]
    assert lesson["sources"][0]["filename"] == "electricite.md"


def test_course_with_unknown_document_is_rejected(client: TestClient) -> None:
    response = client.post("/api/courses", json={"topic": "x y", "document_ids": [42]})
    assert response.status_code == 422
    assert "introuvables" in response.json()["detail"]


def test_deleting_a_document_keeps_the_course(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    doc = _upload(client, "a.txt", b"Contenu du document.")
    fake_provider.responses.extend(PLAN)
    course = client.post("/api/courses", json={"topic": "x y", "document_ids": [doc["id"]]}).json()
    client.delete(f"/api/documents/{doc['id']}")
    assert client.get(f"/api/courses/{course['id']}").json()["documents"] == []


def test_list_counts_the_courses_using_each_document(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    used = _upload(client, "a.txt", b"Contenu du document.")
    free = _upload(client, "b.txt", b"Autre contenu.")
    fake_provider.responses.extend(PLAN)
    client.post("/api/courses", json={"topic": "x y", "document_ids": [used["id"]]})
    counts = {d["filename"]: d["course_count"] for d in client.get("/api/documents").json()}
    assert counts == {"a.txt": 1, "b.txt": 0}
    assert free["course_count"] == 0
