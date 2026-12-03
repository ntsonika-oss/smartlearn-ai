from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.security import AuthenticatedUser, get_current_user, get_db
from app.schemas.learning import TopicCreate, TopicResponse, TopicUpdate
from app.services.firestore_repo import (
    get_owned_doc,
    list_docs,
    parse_dt,
    user_subcollection,
)
from app.services.retention.service import compute_topic_retention

router = APIRouter(prefix="/topics", tags=["Topics"])


def _to_topic_response(t: dict, subject_name: str) -> TopicResponse:
    return TopicResponse(
        id=t["id"],
        subject_id=t.get("subject_id", ""),
        subject_name=subject_name,
        chapter=t.get("chapter", "General"),
        title=t.get("title", ""),
        description=t.get("description"),
        difficulty=t.get("difficulty", "medium"),
        status=t.get("status", "not_started"),
        notes=t.get("notes"),
        estimated_minutes=int(t.get("estimated_minutes", 45)),
        last_studied_at=parse_dt(t.get("last_studied_at")),
        last_revised_at=parse_dt(t.get("last_revised_at")),
        total_study_minutes=int(t.get("total_study_minutes", 0)),
        total_study_sessions=int(t.get("total_study_sessions", 0)),
        revision_count=int(t.get("revision_count", 0)),
        latest_quiz_score=t.get("latest_quiz_score"),
        latest_retention_score=t.get("latest_retention_score"),
        latest_risk_level=t.get("latest_risk_level"),
        created_at=parse_dt(t.get("created_at")),
        updated_at=parse_dt(t.get("updated_at")),
    )


@router.get("", response_model=List[TopicResponse])
def list_topics(
    subject_id: Optional[str] = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    subjects = {s["id"]: s.get("name", "General") for s in list_docs(db, current_user.uid, "subjects")}
    topics = list_docs(db, current_user.uid, "topics")
    if subject_id:
        topics = [t for t in topics if t.get("subject_id") == subject_id]
    topics_sorted = sorted(
        topics,
        key=lambda t: parse_dt(t.get("created_at")) or datetime.min.replace(tzinfo=timezone.utc),
    )
    return [_to_topic_response(t, subjects.get(t.get("subject_id", ""), "General")) for t in topics_sorted]


@router.post("", response_model=TopicResponse, status_code=status.HTTP_201_CREATED)
def create_topic(
    payload: TopicCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    subject = get_owned_doc(db, current_user.uid, "subjects", payload.subject_id)
    if not subject:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent subject not found.")

    now = datetime.now(timezone.utc)
    chapter_name = payload.chapter.strip()
    chapters = list(subject.get("chapters", []))
    if chapter_name not in chapters:
        chapters.append(chapter_name)
        user_subcollection(db, current_user.uid, "subjects").document(payload.subject_id).set(
            {"chapters": chapters, "updated_at": now},
            merge=True,
        )

    ref = user_subcollection(db, current_user.uid, "topics").document()
    doc = {
        "subject_id": payload.subject_id,
        "chapter": chapter_name,
        "title": payload.title.strip(),
        "description": payload.description.strip() if payload.description else None,
        "difficulty": payload.difficulty,
        "status": payload.status,
        "notes": payload.notes,
        "estimated_minutes": payload.estimated_minutes,
        "last_studied_at": now if payload.status in ("in_progress", "completed") else None,
        "last_revised_at": None,
        "total_study_minutes": 0,
        "total_study_sessions": 0,
        "revision_count": 0,
        "latest_quiz_score": None,
        "latest_retention_score": None,
        "latest_risk_level": None,
        "created_at": now,
        "updated_at": now,
    }
    ref.set(doc)
    doc["id"] = ref.id

    pred = compute_topic_retention(
        db=db,
        uid=current_user.uid,
        topic=doc,
        subject_name=subject.get("name", "General"),
        attempts_for_topic=[],
        persist=True,
    )
    doc["latest_retention_score"] = pred.estimated_retention_score
    doc["latest_risk_level"] = pred.risk_level
    return _to_topic_response(doc, subject.get("name", "General"))


@router.patch("/{topic_id}", response_model=TopicResponse)
def update_topic(
    topic_id: str,
    payload: TopicUpdate,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    existing = get_owned_doc(db, current_user.uid, "topics", topic_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")

    now = datetime.now(timezone.utc)
    updates = {
        k: (v.strip() if isinstance(v, str) and k != "notes" else v)
        for k, v in payload.model_dump(exclude_unset=True).items()
    }
    if updates.get("status") in ("in_progress", "completed") and existing.get("last_studied_at") is None:
        updates["last_studied_at"] = now
    updates["updated_at"] = now

    user_subcollection(db, current_user.uid, "topics").document(topic_id).set(updates, merge=True)
    existing.update(updates)

    subject = get_owned_doc(db, current_user.uid, "subjects", existing.get("subject_id", ""))
    subject_name = subject.get("name", "General") if subject else "General"
    pred = compute_topic_retention(
        db=db,
        uid=current_user.uid,
        topic=existing,
        subject_name=subject_name,
        persist=True,
    )
    existing["latest_retention_score"] = pred.estimated_retention_score
    existing["latest_risk_level"] = pred.risk_level
    return _to_topic_response(existing, subject_name)


@router.delete("/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_topic(
    topic_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    existing = get_owned_doc(db, current_user.uid, "topics", topic_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")

    tasks = [t for t in list_docs(db, current_user.uid, "revision_tasks") if t.get("topic_id") == topic_id]
    batch = db.batch()
    for task in tasks:
        batch.delete(user_subcollection(db, current_user.uid, "revision_tasks").document(task["id"]))
    batch.delete(user_subcollection(db, current_user.uid, "topics").document(topic_id))
    batch.commit()
    return None
