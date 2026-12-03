import pymupdf

from app.core.config import get_settings


def _build_sample_pdf_bytes(text_pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for page_text in text_pages:
        page = doc.new_page()
        page.insert_text((72, 72), page_text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_pdf_upload_validation_and_retrieval(client, monkeypatch):
    sub = client.post("/api/v1/subjects", json={"name": "Database Systems"}).json()

    # 1. Reject non-PDF file extension
    bad_ext = client.post(
        "/api/v1/materials/upload",
        data={"subject_id": sub["id"], "title": "Bad File"},
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert bad_ext.status_code == 400

    # 2. Reject fake PDF without %PDF- magic bytes
    bad_magic = client.post(
        "/api/v1/materials/upload",
        data={"subject_id": sub["id"], "title": "Fake PDF"},
        files={"file": ("fake.pdf", b"NOT A REAL PDF", "application/pdf")},
    )
    assert bad_magic.status_code == 400

    # 3. Valid PDF upload with mocked Firebase Storage & Gemini Q&A
    monkeypatch.setattr(
        "app.api.routes.materials.upload_pdf_to_firebase_storage",
        lambda uid, filename, _bytes: f"users/{uid}/materials/mock_{filename}",
    )
    monkeypatch.setattr(
        "app.services.pdf.processor.embed_texts",
        lambda texts: [None for _ in texts],
    )
    monkeypatch.setattr(
        "app.api.routes.materials.answer_from_document",
        lambda title, question, retrieved_chunks: (
            f"B-Trees maintain balanced height O(log n) (Page {retrieved_chunks[0]['page_number']})."
        ),
    )

    sample_pdf = _build_sample_pdf_bytes(
        [
            "Page 1 introduces relational algebra and SQL query execution.",
            "Page 2 explains B-Tree indexing, balanced tree height, and O(log n) lookup complexity.",
        ]
    )

    up = client.post(
        "/api/v1/materials/upload",
        data={"subject_id": sub["id"], "title": "DBMS Indexing Notes"},
        files={"file": ("indexing.pdf", sample_pdf, "application/pdf")},
    )
    assert up.status_code == 201
    mat = up.json()
    assert mat["page_count"] == 2
    assert mat["chunk_count"] >= 2

    ask = client.post(
        f"/api/v1/materials/{mat['id']}/ask",
        json={"question": "How do B-Tree indexes achieve O(log n) lookup?"},
    )
    assert ask.status_code == 200
    ask_data = ask.json()
    assert "Page 2" in ask_data["answer"]
    assert ask_data["sources"][0]["page_number"] == 2


def test_ai_service_error_when_gemini_key_missing(client, monkeypatch):
    sub = client.post("/api/v1/subjects", json={"name": "AI Engineering"}).json()
    topic = client.post(
        "/api/v1/topics",
        json={"subject_id": sub["id"], "title": "Transformers"},
    ).json()

    settings = get_settings()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")

    resp = client.post(
        "/api/v1/quizzes/generate",
        json={"topic_id": topic["id"], "difficulty": "medium", "num_questions": 3},
    )
    assert resp.status_code == 503
    assert "GEMINI_API_KEY" in resp.json()["detail"]

    tutor_resp = client.post(
        "/api/v1/tutor/chat",
        json={"prompt": "Explain self-attention", "mode": "explain"},
    )
    assert tutor_resp.status_code == 503
