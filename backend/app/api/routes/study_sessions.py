from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.security import AuthenticatedUser, get_current_user, get_db
from app.schemas.learning import StudySessionCreate, StudySessionResponse
from app.services.firestore_repo import (
    get_owned_doc,
    list_docs,
    parse_dt,
    user_subcollection,
)
from app.services.retention.service import compute_topic_retention
from app.services.revision.planner import sync_revision_schedule

router = APIRouter(prefix="/study-sessions", tags=["Study Sessions"])


@router.get("", response_model=List[StudySessionResponse])
def list_study_sessions(
    topic_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    subjects = {s["id"]: s.get("name", "General") for s in list_docs(db, current_user.uid, "subjects")}
    topics = {t["id"]: t for t in list_docs(db, current_user.uid, "topics")}
    sessions = list_docs(db, current_user.uid, "study_sessions")
    if topic_id:
        sessions = [s for s in sessions if s.get("topic_id") == topic_id]

    sessions_sorted = sorted(
        sessions,
        key=lambda s: parse_dt(s.get("studied_at")) or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    results: List[StudySessionResponse] = []
    for s in sessions_sorted[:limit]:
        t = topics.get(s.get("topic_id", ""), {})
        sid = s.get("subject_id") or t.get("subject_id", "")
        results.append(
            StudySessionResponse(
                id=s["id"],
                topic_id=s.get("topic_id", ""),
                subject_id=sid,
                topic_title=t.get("title", s.get("topic_title", "Topic")),
                subject_name=subjects.get(sid, "General"),
                studied_at=parse_dt(s.get("studied_at")) or datetime.now(timezone.utc),
                duration_minutes=int(s.get("duration_minutes", 0)),
                focus_rating=int(s.get("focus_rating", 4)),
                notes=s.get("notes"),
                created_at=parse_dt(s.get("created_at")),
            )
        )
    return results


@router.post("", response_model=StudySessionResponse, status_code=status.HTTP_201_CREATED)
def log_study_session(
    payload: StudySessionCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    topic = get_owned_doc(db, current_user.uid, "topics", payload.topic_id)
    if not topic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")

    subject_id = topic.get("subject_id", "")
    subject = get_owned_doc(db, current_user.uid, "subjects", subject_id)
    subject_name = subject.get("name", "General") if subject else "General"

    now = datetime.now(timezone.utc)
    studied_at = payload.studied_at or now
    if studied_at.tzinfo is None:
        studied_at = studied_at.replace(tzinfo=timezone.utc)

    ref = user_subcollection(db, current_user.uid, "study_sessions").document()
    session_doc = {
        "topic_id": payload.topic_id,
        "subject_id": subject_id,
        "topic_title": topic.get("title", "Topic"),
        "studied_at": studied_at,
        "duration_minutes": payload.duration_minutes,
        "focus_rating": payload.focus_rating,
        "notes": payload.notes.strip() if payload.notes else None,
        "created_at": now,
    }
    ref.set(session_doc)

    # Update topic counters & last_studied_at
    prev_last = parse_dt(topic.get("last_studied_at"))
    new_last = max(prev_last, studied_at) if prev_last else studied_at
    new_minutes = int(topic.get("total_study_minutes", 0)) + payload.duration_minutes
    new_sessions = int(topic.get("total_study_sessions", 0)) + 1
    new_status = topic.get("status", "not_started")
    if new_status == "not_started":
        new_status = "in_progress"

    topic_updates = {
        "last_studied_at": new_last,
        "total_study_minutes": new_minutes,
        "total_study_sessions": new_sessions,
        "status": new_status,
        "updated_at": now,
    }
    user_subcollection(db, current_user.uid, "topics").document(payload.topic_id).set(
        topic_updates, merge=True
    )
    topic.update(topic_updates)

    compute_topic_retention(
        db=db,
        uid=current_user.uid,
        topic=topic,
        subject_name=subject_name,
        persist=True,
    )
    sync_revision_schedule(db, current_user.uid, recalculate_predictions=False)

    return StudySessionResponse(
        id=ref.id,
        topic_id=payload.topic_id,
        subject_id=subject_id,
        topic_title=topic.get("title", "Topic"),
        subject_name=subject_name,
        studied_at=studied_at,
        duration_minutes=payload.duration_minutes,
        focus_rating=payload.focus_rating,
        notes=session_doc["notes"],
        created_at=now,
    )
