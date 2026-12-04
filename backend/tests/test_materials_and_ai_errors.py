import io

from PIL import Image, ImageDraw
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


def _build_scanned_image_pdf_bytes(text: str) -> bytes:
    """Create a true image-only PDF with zero embedded text layer to test OCR."""
    img = Image.new("RGB", (900, 260), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((40, 80), text, fill=(0, 0, 0), font_size=36)
    img_buf = io.BytesIO()
    img.save(img_buf, format="PNG")

    doc = pymupdf.open()
    page = doc.new_page(width=900, height=260)
    page.insert_image(page.rect, stream=img_buf.getvalue())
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
        "app.api.routes.materials.upload_pdf_to_storage",
        lambda uid, filename, _bytes: (f"users/{uid}/materials/mock_{filename}", "firebase_storage"),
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


def test_scanned_image_only_pdf_ocr(client, monkeypatch):
    sub = client.post("/api/v1/subjects", json={"name": "Digital Logic"}).json()

    scanned_pdf = _build_scanned_image_pdf_bytes("KARNAUGH MAP BOOLEAN MINIMIZATION")
    # Confirm there is no native text layer before OCR runs
    doc = pymupdf.open(stream=scanned_pdf, filetype="pdf")
    assert doc.load_page(0).get_text("text").strip() == ""
    doc.close()

    monkeypatch.setattr(
        "app.api.routes.materials.upload_pdf_to_storage",
        lambda uid, filename, _bytes: (f"users/{uid}/materials/ocr_{filename}", "firebase_storage"),
    )
    monkeypatch.setattr(
        "app.services.pdf.processor.embed_texts",
        lambda texts: [None for _ in texts],
    )

    up = client.post(
        "/api/v1/materials/upload",
        data={"subject_id": sub["id"], "title": "Scanned Lecture Notes"},
        files={"file": ("scanned.pdf", scanned_pdf, "application/pdf")},
    )
    assert up.status_code == 201
    mat = up.json()
    assert mat["page_count"] == 1
    assert mat["ocr_pages_count"] == 1
    assert mat["chunk_count"] >= 1


def test_local_storage_fallback_when_firebase_bucket_missing(client, tmp_path, monkeypatch):
    sub = client.post("/api/v1/subjects", json={"name": "Networks"}).json()
    pdf_bytes = _build_sample_pdf_bytes(["Packet switching uses store-and-forward routing."])

    settings = get_settings()
    monkeypatch.setattr(settings, "STORAGE_FALLBACK_LOCAL", True)
    monkeypatch.setattr(settings, "LOCAL_STORAGE_DIR", str(tmp_path))

    def _missing_bucket(_uid, _filename, _bytes):
        raise RuntimeError("404 The specified bucket does not exist.")

    monkeypatch.setattr(
        "app.services.pdf.processor.upload_pdf_to_firebase_storage",
        _missing_bucket,
    )
    monkeypatch.setattr("app.services.pdf.processor.embed_texts", lambda texts: [None for _ in texts])

    up = client.post(
        "/api/v1/materials/upload",
        data={"subject_id": sub["id"], "title": "Packet Switching"},
        files={"file": ("packets.pdf", pdf_bytes, "application/pdf")},
    )
    assert up.status_code == 201
    mat = up.json()
    assert mat["storage_backend"] == "local_fallback"
    assert mat["storage_path"].startswith("local://users/")
    stored_files = list(tmp_path.rglob("*.pdf"))
    assert len(stored_files) == 1

    # Deleting material removes the local fallback file cleanly
    del_resp = client.delete(f"/api/v1/materials/{mat['id']}")
    assert del_resp.status_code == 204
    assert list(tmp_path.rglob("*.pdf")) == []

