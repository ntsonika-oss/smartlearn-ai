import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.core.config import get_settings
from app.core.security import AuthenticatedUser, get_current_user, get_db
from app.schemas.syllabus_planner import (
    StudyPlanGenerateRequest,
    StudyPlanResponse,
    StudyPlanTaskUpdate,
    SyllabusParseResponse,
)
from app.services.firestore_repo import parse_dt, user_subcollection
from app.services.syllabus_planner import (
    build_weighted_timetable,
    compute_plan_metrics,
    extract_pdf_text,
    parse_syllabus_with_gemini,
    reschedule_missed_tasks,
)

router = APIRouter(prefix="/syllabus-planner", tags=["AI Syllabus Study Planner"])


def _to_plan_response(plan_data: dict) -> StudyPlanResponse:
    metrics = compute_plan_metrics(plan_data)
    return StudyPlanResponse(
        id=plan_data.get("id", "active"),
        exam_date=plan_data["exam_date"],
        daily_hours=float(plan_data.get("daily_hours", 3.0)),
        preferred_timing=plan_data.get("preferred_timing", "evening"),
        priority_codes=plan_data.get("priority_codes", []),
        tasks=plan_data.get("tasks", []),
        updated_at=parse_dt(plan_data.get("updated_at")),
        **metrics,
    )


@router.post("/parse-pdf", response_model=SyllabusParseResponse)
async def parse_syllabus_pdf(
    file: UploadFile = File(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    filename = file.filename or "syllabus.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please upload a valid PDF file.")

    pdf_bytes = await file.read()
    settings = get_settings()
    if len(pdf_bytes) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded PDF file is empty.")
    if len(pdf_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"PDF exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    text, page_count = extract_pdf_text(pdf_bytes)
    subjects = parse_syllabus_with_gemini(text)

    draft_id = uuid.uuid4().hex[:12]
    now = datetime.now(timezone.utc)
    user_subcollection(db, current_user.uid, "syllabus_drafts").document(draft_id).set(
        {
            "filename": filename,
            "page_count": page_count,
            "subjects": [s.model_dump() for s in subjects],
            "created_at": now,
        }
    )

    return SyllabusParseResponse(
        draft_id=draft_id,
        filename=filename,
        page_count=page_count,
        subjects=subjects,
    )


@router.post("/generate", response_model=StudyPlanResponse)
def generate_study_plan(
    payload: StudyPlanGenerateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    tasks = build_weighted_timetable(payload)
    now = datetime.now(timezone.utc)
    plan_data = {
        "id": "active",
        "exam_date": payload.exam_date,
        "daily_hours": payload.daily_hours,
        "preferred_timing": payload.preferred_timing,
        "priority_codes": payload.priority_codes,
        "tasks": [t.model_dump() for t in tasks],
        "created_at": now,
        "updated_at": now,
    }
    user_subcollection(db, current_user.uid, "study_plans").document("active").set(plan_data)
    return _to_plan_response(plan_data)


@router.get("/active", response_model=StudyPlanResponse)
def get_active_study_plan(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    snap = user_subcollection(db, current_user.uid, "study_plans").document("active").get()
    if not snap.exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No active syllabus study plan yet.")
    data = snap.to_dict() or {}
    data["id"] = snap.id
    return _to_plan_response(data)


@router.patch("/tasks/{task_id}", response_model=StudyPlanResponse)
def update_study_plan_task(
    task_id: str,
    payload: StudyPlanTaskUpdate,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    ref = user_subcollection(db, current_user.uid, "study_plans").document("active")
    snap = ref.get()
    if not snap.exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No active syllabus study plan found.")
    data = snap.to_dict() or {}
    tasks = list(data.get("tasks", []))
    found = False
    for t in tasks:
        if t.get("id") == task_id:
            if payload.completed is not None:
                t["completed"] = payload.completed
            if payload.date is not None:
                t["date"] = payload.date
                t["rescheduled"] = True
            if payload.estimated_minutes is not None:
                t["estimated_minutes"] = payload.estimated_minutes
            found = True
            break
    if not found:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found in study plan.")

    now = datetime.now(timezone.utc)
    data["tasks"] = tasks
    data["updated_at"] = now
    data["id"] = snap.id
    ref.set({"tasks": tasks, "updated_at": now}, merge=True)
    return _to_plan_response(data)


@router.post("/reschedule-missed", response_model=StudyPlanResponse)
def reschedule_missed(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    ref = user_subcollection(db, current_user.uid, "study_plans").document("active")
    snap = ref.get()
    if not snap.exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No active syllabus study plan found.")
    data = snap.to_dict() or {}
    updated_tasks, _count = reschedule_missed_tasks(data)
    now = datetime.now(timezone.utc)
    data["tasks"] = updated_tasks
    data["updated_at"] = now
    data["id"] = snap.id
    ref.set({"tasks": updated_tasks, "updated_at": now}, merge=True)
    return _to_plan_response(data)


@router.delete("/active", status_code=status.HTTP_204_NO_CONTENT)
def delete_active_study_plan(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    user_subcollection(db, current_user.uid, "study_plans").document("active").delete()
    return None
