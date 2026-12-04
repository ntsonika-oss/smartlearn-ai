from datetime import datetime, timezone
import logging
import math
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple
import uuid

import numpy as np
from PIL import Image
import pymupdf
from google.cloud.firestore_v1 import Client as FirestoreClient

from app.core.config import get_settings
from app.core.firebase import get_storage_bucket
from app.services.firestore_repo import user_subcollection
from app.services.gemini.client import embed_texts, extract_text_from_image_with_gemini

logger = logging.getLogger(__name__)

_SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")
_ocr_engine: Optional[Any] = None


def _get_ocr_engine():
    """Lazily initialize RapidOCR ONNX engine once per process."""
    global _ocr_engine
    if _ocr_engine is None:
        from rapidocr_onnxruntime import RapidOCR

        _ocr_engine = RapidOCR()
    return _ocr_engine


def _ocr_page_pixmap(page: pymupdf.Page, dpi: int = 200) -> str:
    """Render a scanned PDF page to an image and extract text via RapidOCR (+ Gemini Vision fallback)."""
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    if max(img.size) > 1500:
        scale = 1500.0 / max(img.size)
        img = img.resize(
            (max(1, int(img.width * scale)), max(1, int(img.height * scale))),
            Image.Resampling.LANCZOS,
        )

    ocr_text = ""
    try:
        engine = _get_ocr_engine()
        result, _ = engine(np.asarray(img))
        if not result and max(img.size) > 1000:
            scale2 = 1000.0 / max(img.size)
            small = img.resize(
                (max(1, int(img.width * scale2)), max(1, int(img.height * scale2))),
                Image.Resampling.LANCZOS,
            )
            result, _ = engine(np.asarray(small))
        if result:
            lines = [str(item[1]).strip() for item in result if len(item) >= 2 and str(item[1]).strip()]
            ocr_text = " ".join(lines)
    except Exception as exc:
        logger.warning("RapidOCR failed on page %s: %s", page.number + 1, exc)

    if len(ocr_text.strip()) < 15:
        png_bytes = pix.tobytes("png")
        vision_text = extract_text_from_image_with_gemini(png_bytes, mime_type="image/png")
        if len(vision_text.strip()) > len(ocr_text.strip()):
            ocr_text = vision_text

    return re.sub(r"\s+", " ", ocr_text).strip()


def sanitize_filename(filename: str) -> str:
    base = Path(filename).name
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    return cleaned or "document.pdf"


def validate_pdf_upload(filename: str, content: bytes) -> None:
    settings = get_settings()
    if not filename.lower().endswith(".pdf"):
        raise ValueError("Only .pdf files are allowed.")
    if not content:
        raise ValueError("Uploaded file is empty.")
    if len(content) > settings.max_upload_bytes:
        raise ValueError(
            f"PDF exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB."
        )
    if not content.lstrip().startswith(b"%PDF-"):
        raise ValueError("File content does not match a valid PDF header.")


def extract_pdf_pages_and_chunks(
    pdf_bytes: bytes,
    chunk_size: int = 900,
    overlap: int = 150,
) -> Tuple[int, List[Dict[str, Any]], List[Dict[str, Any]], int]:
    """
    Extract page-by-page text using PyMuPDF. For scanned image-only pages with
    little or no text layer, automatically run OCR (RapidOCR + Gemini Vision fallback).
    Returns (page_count, pages, chunks, ocr_pages_count).
    """
    settings = get_settings()
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        page_count = doc.page_count
        pages: List[Dict[str, Any]] = []
        chunks: List[Dict[str, Any]] = []
        chunk_idx = 0
        ocr_pages_count = 0

        for page_num in range(page_count):
            page = doc.load_page(page_num)
            raw_text = page.get_text("text") or ""
            cleaned = re.sub(r"\s+", " ", raw_text).strip()
            used_ocr = False

            if len(cleaned) < 20 and settings.OCR_ENABLED:
                ocr_cleaned = _ocr_page_pixmap(page, dpi=settings.OCR_DPI)
                if len(ocr_cleaned) > len(cleaned):
                    cleaned = ocr_cleaned
                    used_ocr = True
                    ocr_pages_count += 1

            if not cleaned:
                continue

            pages.append(
                {
                    "page_number": page_num + 1,
                    "text": cleaned,
                    "ocr_used": used_ocr,
                }
            )

            start = 0
            while start < len(cleaned):
                end = start + chunk_size
                chunk_text = cleaned[start:end].strip()
                if chunk_text:
                    chunks.append(
                        {
                            "chunk_index": chunk_idx,
                            "page_number": page_num + 1,
                            "text": chunk_text,
                            "ocr_used": used_ocr,
                        }
                    )
                    chunk_idx += 1
                if end >= len(cleaned):
                    break
                start = max(start + 1, end - overlap)
    finally:
        doc.close()

    return page_count, pages, chunks, ocr_pages_count


def upload_pdf_to_firebase_storage(
    uid: str,
    original_filename: str,
    pdf_bytes: bytes,
) -> str:
    """Upload PDF securely to Firebase Cloud Storage scoped under users/{uid}/materials/."""
    safe_name = sanitize_filename(original_filename)
    storage_path = f"users/{uid}/materials/{uuid.uuid4().hex}_{safe_name}"
    bucket = get_storage_bucket()
    blob = bucket.blob(storage_path)
    blob.upload_from_string(pdf_bytes, content_type="application/pdf")
    return storage_path


def upload_pdf_to_storage(
    uid: str,
    original_filename: str,
    pdf_bytes: bytes,
) -> Tuple[str, str]:
    """
    Upload PDF to Firebase Cloud Storage when the bucket is provisioned (Blaze plan).
    If the bucket is not provisioned on the Spark plan and STORAGE_FALLBACK_LOCAL=true,
    persist the validated PDF securely on local disk while keeping all chunks/indexes in Firestore.
    Returns (storage_path, storage_backend).
    """
    settings = get_settings()
    try:
        storage_path = upload_pdf_to_firebase_storage(uid, original_filename, pdf_bytes)
        return storage_path, "firebase_storage"
    except Exception as exc:
        err_msg = str(exc)
        bucket_missing = "404" in err_msg or "does not exist" in err_msg.lower() or "not configured" in err_msg.lower()
        if not settings.STORAGE_FALLBACK_LOCAL or not bucket_missing:
            raise
        logger.warning(
            "Firebase Cloud Storage bucket unavailable (%s). Using local PDF fallback while indexing chunks in Cloud Firestore.",
            err_msg,
        )
        safe_name = sanitize_filename(original_filename)
        rel_path = Path("users") / uid / "materials" / f"{uuid.uuid4().hex}_{safe_name}"
        base_dir = settings.local_storage_path
        dest = (base_dir / rel_path).resolve()
        if base_dir not in dest.parents:
            raise ValueError("Invalid local storage path.")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(pdf_bytes)
        return f"local://{rel_path.as_posix()}", "local_fallback"


def delete_pdf_from_firebase_storage(storage_path: str) -> None:
    try:
        bucket = get_storage_bucket()
        blob = bucket.blob(storage_path)
        if blob.exists():
            blob.delete()
    except Exception as exc:
        logger.warning("Failed to delete Firebase Storage blob %s: %s", storage_path, exc)


def delete_pdf_from_storage(storage_path: str) -> None:
    if not storage_path:
        return
    if storage_path.startswith("local://"):
        settings = get_settings()
        rel = storage_path[len("local://") :]
        base_dir = settings.local_storage_path
        target = (base_dir / rel).resolve()
        if base_dir in target.parents and target.exists():
            target.unlink()
        return
    delete_pdf_from_firebase_storage(storage_path)


def store_material_chunks(
    db: FirestoreClient,
    uid: str,
    material_id: str,
    chunks: List[Dict[str, Any]],
) -> int:
    """
    Generate optional Gemini embeddings and store chunks inside
    users/{uid}/study_materials/{materialId}/chunks subcollection.
    """
    if not chunks:
        return 0

    capped_chunks = chunks[:250]
    texts = [c["text"] for c in capped_chunks]
    embeddings = embed_texts(texts)

    chunks_col = (
        user_subcollection(db, uid, "study_materials")
        .document(material_id)
        .collection("chunks")
    )

    batch = db.batch()
    writes = 0
    for chunk, emb in zip(capped_chunks, embeddings):
        ref = chunks_col.document(f"chunk_{chunk['chunk_index']:04d}")
        payload: Dict[str, Any] = {
            "chunk_index": chunk["chunk_index"],
            "page_number": chunk["page_number"],
            "text": chunk["text"],
            "ocr_used": bool(chunk.get("ocr_used", False)),
        }
        if emb is not None:
            payload["embedding"] = emb
        batch.set(ref, payload)
        writes += 1
        if writes >= 400:
            batch.commit()
            batch = db.batch()
            writes = 0
    if writes > 0:
        batch.commit()

    return len(capped_chunks)


def _cosine_similarity(a: List[float], b: List[float]) -> float:
    va = np.asarray(a, dtype=np.float32)
    vb = np.asarray(b, dtype=np.float32)
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    if denom == 0.0:
        return 0.0
    return float(np.dot(va, vb) / denom)


def _lexical_score(query: str, text: str) -> float:
    q_tokens = set(re.findall(r"[a-zA-Z0-9]{3,}", query.lower()))
    if not q_tokens:
        return 0.0
    t_tokens = re.findall(r"[a-zA-Z0-9]{3,}", text.lower())
    if not t_tokens:
        return 0.0
    t_set = set(t_tokens)
    overlap = len(q_tokens & t_set)
    tf = sum(1 for tok in t_tokens if tok in q_tokens)
    return (overlap / len(q_tokens)) * 0.7 + min(1.0, tf / math.sqrt(len(t_tokens) + 1)) * 0.3


def retrieve_relevant_chunks(
    db: FirestoreClient,
    uid: str,
    material_id: str,
    query: str,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """Retrieve the top-k most relevant PDF chunks using hybrid embedding + lexical scoring."""
    chunks_col = (
        user_subcollection(db, uid, "study_materials")
        .document(material_id)
        .collection("chunks")
    )
    all_chunks = [snap.to_dict() or {} for snap in chunks_col.stream()]
    if not all_chunks:
        return []

    query_embs = embed_texts([query])
    query_vec = query_embs[0] if query_embs else None

    scored: List[Tuple[float, Dict[str, Any]]] = []
    for ch in all_chunks:
        lex = _lexical_score(query, ch.get("text", ""))
        emb = ch.get("embedding")
        if query_vec is not None and isinstance(emb, list) and len(emb) == len(query_vec):
            cos = max(0.0, _cosine_similarity(query_vec, emb))
            score = 0.75 * cos + 0.25 * lex
        else:
            score = lex
        scored.append((round(float(score), 4), ch))

    scored.sort(key=lambda item: item[0], reverse=True)
    results = []
    for score, ch in scored[:top_k]:
        results.append(
            {
                "chunk_index": int(ch.get("chunk_index", 0)),
                "page_number": int(ch.get("page_number", 1)),
                "text": ch.get("text", ""),
                "score": score,
            }
        )
    return results
