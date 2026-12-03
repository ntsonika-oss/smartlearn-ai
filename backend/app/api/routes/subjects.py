from collections import defaultdict
from datetime import datetime, timezone
from typing import Dict, List

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security import AuthenticatedUser, get_current_user, get_db
from app.schemas.learning import (
    ChapterCreate,
    SubjectCreate,
    SubjectResponse,
    SubjectUpdate,
)
from app.services.firestore_repo import (
    get_owned_doc,
    list_docs,
    parse_dt,
    user_subcollection,
)

router = APIRouter(prefix="/subjects", tags=["Subjects"])


def _build_subject_response(sub: dict, topics_for_sub: list) -> SubjectResponse:
    chapters = list(sub.get("chapters", []))
    for t in topics_for_sub:
        ch = t.get("chapter")
        if ch and ch not in chapters:
            chapters.append(ch)
    return SubjectResponse(
        id=sub["id"],
        name=sub.get("name", ""),
        code=sub.get("code"),
        description=sub.get("description"),
        color=sub.get("color", "#1e3a8a"),
        target_hours=float(sub.get("target_hours", 10.0)),
        chapters=chapters,
        topic_count=len(topics_for_sub),
        completed_topic_count=sum(1 for t in topics_for_sub if t.get("status") == "completed"),
        created_at=parse_dt(sub.get("created_at")),
        updated_at=parse_dt(sub.get("updated_at")),
    )


@router.get("", response_model=List[SubjectResponse])
def list_subjects(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    subjects = list_docs(db, current_user.uid, "subjects")
    topics = list_docs(db, current_user.uid, "topics")
    topics_by_subject: Dict[str, list] = defaultdict(list)
    for t in topics:
        topics_by_subject[t.get("subject_id", "")].append(t)

    subjects_sorted = sorted(
        subjects,
        key=lambda s: parse_dt(s.get("created_at")) or datetime.min.replace(tzinfo=timezone.utc),
    )
    return [_build_subject_response(s, topics_by_subject[s["id"]]) for s in subjects_sorted]


@router.post("", response_model=SubjectResponse, status_code=status.HTTP_201_CREATED)
def create_subject(
    payload: SubjectCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    now = datetime.now(timezone.utc)
    ref = user_subcollection(db, current_user.uid, "subjects").document()
    doc = {
        "name": payload.name.strip(),
        "code": payload.code.strip() if payload.code else None,
        "description": payload.description.strip() if payload.description else None,
        "color": payload.color,
        "target_hours": payload.target_hours,
        "chapters": ["General"],
        "created_at": now,
        "updated_at": now,
    }
    ref.set(doc)
    doc["id"] = ref.id
    return _build_subject_response(doc, [])


@router.patch("/{subject_id}", response_model=SubjectResponse)
def update_subject(
    subject_id: str,
    payload: SubjectUpdate,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    existing = get_owned_doc(db, current_user.uid, "subjects", subject_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")

    updates = {
        k: (v.strip() if isinstance(v, str) else v)
        for k, v in payload.model_dump(exclude_unset=True).items()
    }
    updates["updated_at"] = datetime.now(timezone.utc)
    user_subcollection(db, current_user.uid, "subjects").document(subject_id).set(
        updates, merge=True
    )
    existing.update(updates)
    topics = [t for t in list_docs(db, current_user.uid, "topics") if t.get("subject_id") == subject_id]
    return _build_subject_response(existing, topics)


@router.post("/{subject_id}/chapters", response_model=SubjectResponse)
def add_chapter(
    subject_id: str,
    payload: ChapterCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    existing = get_owned_doc(db, current_user.uid, "subjects", subject_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")

    chapters = list(existing.get("chapters", []))
    chapter_name = payload.chapter_name.strip()
    if chapter_name not in chapters:
        chapters.append(chapter_name)
        user_subcollection(db, current_user.uid, "subjects").document(subject_id).set(
            {"chapters": chapters, "updated_at": datetime.now(timezone.utc)},
            merge=True,
        )
        existing["chapters"] = chapters

    topics = [t for t in list_docs(db, current_user.uid, "topics") if t.get("subject_id") == subject_id]
    return _build_subject_response(existing, topics)


@router.delete("/{subject_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_subject(
    subject_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    existing = get_owned_doc(db, current_user.uid, "subjects", subject_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")

    # Delete owned child topics and revision tasks associated with this subject
    topics = [t for t in list_docs(db, current_user.uid, "topics") if t.get("subject_id") == subject_id]
    tasks = [t for t in list_docs(db, current_user.uid, "revision_tasks") if t.get("subject_id") == subject_id]

    batch = db.batch()
    for t in topics:
        batch.delete(user_subcollection(db, current_user.uid, "topics").document(t["id"]))
    for task in tasks:
        batch.delete(user_subcollection(db, current_user.uid, "revision_tasks").document(task["id"]))
    batch.delete(user_subcollection(db, current_user.uid, "subjects").document(subject_id))
    batch.commit()
    return None
