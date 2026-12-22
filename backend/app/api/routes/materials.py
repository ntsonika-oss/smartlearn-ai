from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status

from app.core.security import AuthenticatedUser, get_current_user, get_db
from app.middleware.rate_limit import enforce_ai_rate_limit
from app.schemas.material import (
    MaterialAskRequest,
    MaterialAskResponse,
    MaterialExplainRequest,
    MaterialPagesResponse,
    MaterialPageText,
    RetrievedSourceRef,
    StudyMaterialResponse,
)
from app.services.firestore_repo import (
    get_owned_doc,
    list_docs,
    parse_dt,
    user_subcollection,
)
from app.services.gemini.client import answer_from_document, generate_document_summaries
from app.services.pdf.processor import (
    delete_pdf_from_storage,
    extract_pdf_pages_and_chunks,
    retrieve_relevant_chunks,
    store_material_chunks,
    upload_pdf_to_storage,
    validate_pdf_upload,
)

router = APIRouter(prefix="/materials", tags=["AI PDF Intelligence"])


def _to_material_response(
    m: dict,
    subject_name: str,
    topic_title: Optional[str],
) -> StudyMaterialResponse:
    return StudyMaterialResponse(
        id=m["id"],
        subject_id=m.get("subject_id", ""),
        subject_name=subject_name,
        topic_id=m.get("topic_id"),
        topic_title=topic_title,
        title=m.get("title", m.get("original_filename", "Material")),
        original_filename=m.get("original_filename", "document.pdf"),
        storage_path=m.get("storage_path", ""),
        storage_backend=m.get("storage_backend", "firebase_storage"),
        file_size_bytes=int(m.get("file_size_bytes", 0)),
        page_count=int(m.get("page_count", 0)),
        ocr_pages_count=int(m.get("ocr_pages_count", 0)),
        chunk_count=int(m.get("chunk_count", 0)),
        has_summary=bool(m.get("ai_summary")),
        ai_summary=m.get("ai_summary"),
        chapter_summaries=m.get("chapter_summaries"),
        summary_generated_at=parse_dt(m.get("summary_generated_at")),
        created_at=parse_dt(m.get("created_at")),
    )


@router.get("", response_model=List[StudyMaterialResponse])
def list_materials(
    subject_id: Optional[str] = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    subjects = {s["id"]: s.get("name", "General") for s in list_docs(db, current_user.uid, "subjects")}
    topics = {t["id"]: t.get("title", "") for t in list_docs(db, current_user.uid, "topics")}
    materials = list_docs(db, current_user.uid, "study_materials")
    if subject_id:
        materials = [m for m in materials if m.get("subject_id") == subject_id]
    materials_sorted = sorted(
        materials,
        key=lambda m: parse_dt(m.get("created_at")) or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return [
        _to_material_response(
            m,
            subjects.get(m.get("subject_id", ""), "General"),
            topics.get(m.get("topic_id", "")) if m.get("topic_id") else None,
        )
        for m in materials_sorted
    ]


@router.post("/upload", response_model=StudyMaterialResponse, status_code=status.HTTP_201_CREATED)
async def upload_material(
    subject_id: str = Form(...),
    title: str = Form(...),
    topic_id: Optional[str] = Form(default=None),
    file: UploadFile = File(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    subject = get_owned_doc(db, current_user.uid, "subjects", subject_id)
    if not subject:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")

    topic_title: Optional[str] = None
    if topic_id:
        topic = get_owned_doc(db, current_user.uid, "topics", topic_id)
        if not topic:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")
        topic_title = topic.get("title")

    pdf_bytes = await file.read()
    filename = file.filename or "document.pdf"
    validate_pdf_upload(filename, pdf_bytes)

    page_count, pages, chunks, ocr_pages_count = extract_pdf_pages_and_chunks(pdf_bytes)
    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not extract readable text from this PDF (even after OCR).",
        )

    try:
        storage_path, storage_backend = upload_pdf_to_storage(current_user.uid, filename, pdf_bytes)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Study material storage failed: {exc}",
        ) from exc

    now = datetime.now(timezone.utc)
    mat_ref = user_subcollection(db, current_user.uid, "study_materials").document()
    mat_doc = {
        "subject_id": subject_id,
        "topic_id": topic_id or None,
        "title": title.strip(),
        "original_filename": filename,
        "storage_path": storage_path,
        "storage_backend": storage_backend,
        "file_size_bytes": len(pdf_bytes),
        "page_count": page_count,
        "ocr_pages_count": ocr_pages_count,
        "chunk_count": 0,
        "ai_summary": None,
        "chapter_summaries": None,
        "summary_generated_at": None,
        "created_at": now,
        "updated_at": now,
    }
    mat_ref.set(mat_doc)

    stored_count = store_material_chunks(db, current_user.uid, mat_ref.id, chunks)
    mat_ref.set({"chunk_count": stored_count}, merge=True)
    mat_doc["id"] = mat_ref.id
    mat_doc["chunk_count"] = stored_count

    return _to_material_response(mat_doc, subject.get("name", "General"), topic_title)


@router.get("/{material_id}/pages", response_model=MaterialPagesResponse)
def get_material_pages(
    material_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    material = get_owned_doc(db, current_user.uid, "study_materials", material_id)
    if not material:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Material not found.")

    chunks_col = (
        user_subcollection(db, current_user.uid, "study_materials")
        .document(material_id)
        .collection("chunks")
    )
    chunks = sorted(
        [s.to_dict() or {} for s in chunks_col.stream()],
        key=lambda c: int(c.get("chunk_index", 0)),
    )

    pages_map: dict[int, dict] = {}
    for ch in chunks:
        pnum = int(ch.get("page_number", 1))
        entry = pages_map.setdefault(pnum, {"parts": [], "ocr_used": False})
        txt = str(ch.get("text", "")).strip()
        if txt:
            if not entry["parts"]:
                entry["parts"].append(txt)
            else:
                prev = entry["parts"][-1]
                # Deduplicate 150-char chunk overlap when reconstructing page text
                overlap = 0
                max_ol = min(len(prev), len(txt), 180)
                for k in range(max_ol, 15, -1):
                    if prev.endswith(txt[:k]):
                        overlap = k
                        break
                entry["parts"].append(txt[overlap:] if overlap else f" {txt}")
        if ch.get("ocr_used"):
            entry["ocr_used"] = True

    pages = [
        MaterialPageText(
            page_number=pnum,
            text="".join(info["parts"]).strip(),
            ocr_used=info["ocr_used"],
        )
        for pnum, info in sorted(pages_map.items())
    ]
    return MaterialPagesResponse(
        material_id=material_id,
        title=material.get("title", "Study Material"),
        page_count=int(material.get("page_count", len(pages))),
        pages=pages,
    )


@router.post("/{material_id}/summarize", response_model=StudyMaterialResponse)
def summarize_material(
    material_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    enforce_ai_rate_limit(current_user.uid)
    material = get_owned_doc(db, current_user.uid, "study_materials", material_id)
    if not material:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Material not found.")

    chunks_col = (
        user_subcollection(db, current_user.uid, "study_materials")
        .document(material_id)
        .collection("chunks")
    )
    chunks = sorted(
        [s.to_dict() or {} for s in chunks_col.stream()],
        key=lambda c: int(c.get("chunk_index", 0)),
    )
    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No extracted chunks available to summarize.",
        )

    overall_summary, chapter_summaries = generate_document_summaries(
        title=material.get("title", "Document"),
        page_excerpts=chunks,
    )
    now = datetime.now(timezone.utc)
    updates = {
        "ai_summary": overall_summary,
        "chapter_summaries": chapter_summaries,
        "summary_generated_at": now,
        "updated_at": now,
    }
    user_subcollection(db, current_user.uid, "study_materials").document(material_id).set(
        updates, merge=True
    )
    material.update(updates)

    subj = get_owned_doc(db, current_user.uid, "subjects", material.get("subject_id", ""))
    topic = (
        get_owned_doc(db, current_user.uid, "topics", material["topic_id"])
        if material.get("topic_id")
        else None
    )
    return _to_material_response(
        material,
        subj.get("name", "General") if subj else "General",
        topic.get("title") if topic else None,
    )


@router.post("/{material_id}/ask", response_model=MaterialAskResponse)
def ask_material(
    material_id: str,
    payload: MaterialAskRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    enforce_ai_rate_limit(current_user.uid)
    material = get_owned_doc(db, current_user.uid, "study_materials", material_id)
    if not material:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Material not found.")

    chunks = retrieve_relevant_chunks(
        db=db,
        uid=current_user.uid,
        material_id=material_id,
        query=payload.question,
        top_k=5,
    )
    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No text chunks found for this material.",
        )

    answer = answer_from_document(
        title=material.get("title", "Study Material"),
        question=payload.question.strip(),
        retrieved_chunks=chunks,
    )
    return MaterialAskResponse(
        material_id=material_id,
        question=payload.question.strip(),
        answer=answer,
        sources=[
            RetrievedSourceRef(
                chunk_index=c["chunk_index"],
                page_number=c["page_number"],
                excerpt=c["text"][:220] + ("..." if len(c["text"]) > 220 else ""),
                score=c["score"],
            )
            for c in chunks
        ],
    )


@router.post("/{material_id}/explain", response_model=MaterialAskResponse)
def explain_material_concept(
    material_id: str,
    payload: MaterialExplainRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    return ask_material(
        material_id=material_id,
        payload=MaterialAskRequest(
            question=f"Explain the concept '{payload.concept}' in clear detail using examples from this document."
        ),
        current_user=current_user,
        db=db,
    )


@router.delete("/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_material(
    material_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    material = get_owned_doc(db, current_user.uid, "study_materials", material_id)
    if not material:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Material not found.")

    if material.get("storage_path"):
        delete_pdf_from_storage(material["storage_path"])

    mat_ref = user_subcollection(db, current_user.uid, "study_materials").document(material_id)
    batch = db.batch()
    writes = 0
    for chunk_snap in mat_ref.collection("chunks").stream():
        batch.delete(chunk_snap.reference)
        writes += 1
        if writes >= 400:
            batch.commit()
            batch = db.batch()
            writes = 0
    batch.delete(mat_ref)
    batch.commit()
    return None
