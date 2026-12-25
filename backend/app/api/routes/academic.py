from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.security import AuthenticatedUser, get_current_user, get_db
from app.schemas.academic import (
    AcademicResourceCreate,
    AcademicResourceResponse,
    AcademicResourceUpdate,
    AttendanceRecordResponse,
    AttendanceUpsertRequest,
    ResourceCategory,
)
from app.services.firestore_repo import (
    get_owned_doc,
    list_docs,
    parse_dt,
    user_subcollection,
)

router = APIRouter(prefix="/academic", tags=["Academic Resources & Attendance"])


def _safe_url(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Resource URL must start with http:// or https://",
        )
    return cleaned


def _build_attendance_response(subject: dict, record: Optional[dict]) -> AttendanceRecordResponse:
    attended = int((record or {}).get("classes_attended", 0))
    total = int((record or {}).get("classes_total", 0))
    target = float((record or {}).get("target_percent", 75.0))
    pct = round((attended / total) * 100.0, 1) if total > 0 else 0.0
    if total == 0:
        att_status = "no_data"
    elif pct >= target:
        att_status = "safe"
    else:
        att_status = "warning"
    return AttendanceRecordResponse(
        subject_id=subject["id"],
        subject_name=subject.get("name", "Subject"),
        subject_code=subject.get("code"),
        classes_attended=attended,
        classes_total=total,
        percentage=pct,
        target_percent=target,
        status=att_status,
        updated_at=parse_dt((record or {}).get("updated_at")),
    )


def _to_resource_response(doc: dict, subject_map: dict) -> AcademicResourceResponse:
    sid = doc.get("subject_id", "")
    subj = subject_map.get(sid, {})
    return AcademicResourceResponse(
        id=doc["id"],
        subject_id=sid,
        subject_name=subj.get("name", doc.get("subject_name", "Subject")),
        category=doc.get("category", "notes"),
        title=doc.get("title", "Untitled"),
        description=doc.get("description"),
        exam_year=doc.get("exam_year"),
        due_date=doc.get("due_date"),
        url=doc.get("url"),
        status=doc.get("status", "pending"),
        created_at=parse_dt(doc.get("created_at")),
        updated_at=parse_dt(doc.get("updated_at")),
    )


@router.get("/attendance", response_model=List[AttendanceRecordResponse])
def list_attendance(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    subjects = list_docs(db, current_user.uid, "subjects")
    records = list_docs(db, current_user.uid, "attendance")
    rec_map = {r["id"]: r for r in records}
    return [_build_attendance_response(s, rec_map.get(s["id"])) for s in subjects]


@router.put("/attendance/{subject_id}", response_model=AttendanceRecordResponse)
def upsert_attendance(
    subject_id: str,
    payload: AttendanceUpsertRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    subject = get_owned_doc(db, current_user.uid, "subjects", subject_id)
    if not subject:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")
    if payload.classes_attended > payload.classes_total:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Classes attended cannot exceed total classes.",
        )

    now = datetime.now(timezone.utc)
    doc_data = {
        "subject_id": subject_id,
        "classes_attended": payload.classes_attended,
        "classes_total": payload.classes_total,
        "target_percent": payload.target_percent,
        "updated_at": now,
    }
    user_subcollection(db, current_user.uid, "attendance").document(subject_id).set(doc_data, merge=True)
    return _build_attendance_response(subject, doc_data)


@router.get("/resources", response_model=List[AcademicResourceResponse])
def list_resources(
    subject_id: Optional[str] = Query(default=None),
    category: Optional[ResourceCategory] = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    subjects = list_docs(db, current_user.uid, "subjects")
    subject_map = {s["id"]: s for s in subjects}
    docs = list_docs(db, current_user.uid, "academic_resources")
    filtered = []
    for d in docs:
        if subject_id and d.get("subject_id") != subject_id:
            continue
        if category and d.get("category") != category:
            continue
        filtered.append(d)
    filtered.sort(
        key=lambda d: parse_dt(d.get("created_at")) or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return [_to_resource_response(d, subject_map) for d in filtered]


@router.post("/resources", response_model=AcademicResourceResponse, status_code=status.HTTP_201_CREATED)
def create_resource(
    payload: AcademicResourceCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    subject = get_owned_doc(db, current_user.uid, "subjects", payload.subject_id)
    if not subject:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")

    now = datetime.now(timezone.utc)
    doc_data = {
        "subject_id": payload.subject_id,
        "subject_name": subject.get("name", "Subject"),
        "category": payload.category,
        "title": payload.title.strip(),
        "description": payload.description.strip() if payload.description else None,
        "exam_year": payload.exam_year.strip() if payload.exam_year else None,
        "due_date": payload.due_date.strip() if payload.due_date else None,
        "url": _safe_url(payload.url),
        "status": payload.status,
        "created_at": now,
        "updated_at": now,
    }
    col = user_subcollection(db, current_user.uid, "academic_resources")
    doc_ref = col.document()
    doc_ref.set(doc_data)
    doc_data["id"] = doc_ref.id
    return _to_resource_response(doc_data, {subject["id"]: subject})


@router.patch("/resources/{resource_id}", response_model=AcademicResourceResponse)
def update_resource(
    resource_id: str,
    payload: AcademicResourceUpdate,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    existing = get_owned_doc(db, current_user.uid, "academic_resources", resource_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found.")

    updates = payload.model_dump(exclude_unset=True)
    if "url" in updates:
        updates["url"] = _safe_url(updates["url"])
    for k in ("title", "description", "exam_year", "due_date"):
        if k in updates and isinstance(updates[k], str):
            updates[k] = updates[k].strip() or None
    updates["updated_at"] = datetime.now(timezone.utc)

    ref = user_subcollection(db, current_user.uid, "academic_resources").document(resource_id)
    ref.set(updates, merge=True)
    existing.update(updates)
    subjects = list_docs(db, current_user.uid, "subjects")
    return _to_resource_response(existing, {s["id"]: s for s in subjects})


@router.delete("/resources/{resource_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resource(
    resource_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    existing = get_owned_doc(db, current_user.uid, "academic_resources", resource_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found.")
    user_subcollection(db, current_user.uid, "academic_resources").document(resource_id).delete()
    return None
