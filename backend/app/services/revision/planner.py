from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from google.cloud.firestore_v1 import Client as FirestoreClient

from app.schemas.retention import (
    RevisionCompleteRequest,
    RevisionPlanResponse,
    RevisionTaskResponse,
)
from app.services.firestore_repo import (
    get_owned_doc,
    list_docs,
    parse_date,
    parse_dt,
    user_subcollection,
)
from app.services.retention.service import compute_all_retention, compute_topic_retention


def _priority_label(score: float) -> str:
    if score >= 65:
        return "high"
    if score >= 40:
        return "medium"
    return "low"


def _compute_priority_score(
    risk_score: float,
    difficulty: str,
    recent_quiz_score: Optional[float],
) -> float:
    diff_bonus = {"hard": 12.0, "medium": 5.0, "easy": 0.0}.get(difficulty, 5.0)
    quiz_penalty = max(0.0, (70.0 - recent_quiz_score) * 0.25) if recent_quiz_score is not None else 4.0
    return round(min(100.0, risk_score + diff_bonus + quiz_penalty), 1)


def sync_revision_schedule(
    db: FirestoreClient,
    uid: str,
    recalculate_predictions: bool = False,
) -> List[Dict[str, Any]]:
    """
    Ensure every active/studied topic has an up-to-date pending/overdue revision task
    reflecting its latest retention risk, difficulty, and quiz performance.
    """
    now = datetime.now(timezone.utc)
    today = now.date()

    overview = compute_all_retention(db, uid, persist=recalculate_predictions)
    existing_tasks = list_docs(db, uid, "revision_tasks")
    topics_list = list_docs(db, uid, "topics")
    topic_map = {t["id"]: t for t in topics_list}

    # Index active (pending/overdue) tasks by topic_id
    active_task_by_topic: Dict[str, Dict[str, Any]] = {}
    for task in existing_tasks:
        status = task.get("status", "pending")
        sched_date = parse_date(task.get("scheduled_date")) or today
        if status == "pending" and sched_date < today:
            task["status"] = "overdue"
            user_subcollection(db, uid, "revision_tasks").document(task["id"]).set(
                {"status": "overdue", "updated_at": now},
                merge=True,
            )
        if task.get("status") in ("pending", "overdue"):
            tid = task.get("topic_id")
            if tid and tid not in active_task_by_topic:
                active_task_by_topic[tid] = task

    batch = db.batch()
    writes = 0

    for pred in overview.predictions:
        topic = topic_map.get(pred.topic_id)
        if not topic:
            continue

        # Only auto-schedule topics that have been studied, quizzed, or explicitly marked for revision
        has_activity = (
            topic.get("last_studied_at") is not None
            or topic.get("last_revised_at") is not None
            or pred.recent_quiz_score is not None
            or topic.get("status") in ("in_progress", "completed", "needs_revision")
        )
        if not has_activity:
            continue

        priority_score = _compute_priority_score(
            risk_score=pred.risk_score,
            difficulty=pred.difficulty_level,
            recent_quiz_score=pred.recent_quiz_score,
        )
        target_date = pred.next_recommended_revision or today
        reason = (
            f"Risk: {pred.risk_level.upper()} ({pred.estimated_retention_score:.0f}% est. retention). "
            + (pred.reasons[0] if pred.reasons else "Scheduled by spaced repetition model.")
        )

        existing = active_task_by_topic.get(pred.topic_id)
        if existing:
            # Update priority, risk, and pull forward date if risk escalated to high
            existing_date = parse_date(existing.get("scheduled_date")) or today
            new_date = min(existing_date, target_date) if pred.risk_level == "high" else existing_date
            new_status = "overdue" if new_date < today else "pending"
            ref = user_subcollection(db, uid, "revision_tasks").document(existing["id"])
            batch.set(
                ref,
                {
                    "topic_title": pred.topic_title,
                    "subject_id": pred.subject_id,
                    "subject_name": pred.subject_name,
                    "difficulty": pred.difficulty_level,
                    "scheduled_date": new_date.isoformat(),
                    "recommended_interval_days": pred.recommended_interval_days,
                    "priority_score": priority_score,
                    "risk_level": pred.risk_level,
                    "reason": reason,
                    "status": new_status,
                    "updated_at": now,
                },
                merge=True,
            )
            writes += 1
        else:
            ref = user_subcollection(db, uid, "revision_tasks").document()
            batch.set(
                ref,
                {
                    "topic_id": pred.topic_id,
                    "topic_title": pred.topic_title,
                    "subject_id": pred.subject_id,
                    "subject_name": pred.subject_name,
                    "difficulty": pred.difficulty_level,
                    "scheduled_date": target_date.isoformat(),
                    "recommended_interval_days": pred.recommended_interval_days,
                    "priority_score": priority_score,
                    "risk_level": pred.risk_level,
                    "reason": reason,
                    "status": "pending",
                    "completed_at": None,
                    "created_at": now,
                    "updated_at": now,
                },
            )
            writes += 1

    if writes > 0:
        batch.commit()

    return list_docs(db, uid, "revision_tasks")


def _to_task_response(task: Dict[str, Any]) -> RevisionTaskResponse:
    sched_date = parse_date(task.get("scheduled_date")) or datetime.now(timezone.utc).date()
    priority_score = float(task.get("priority_score", 50.0))
    return RevisionTaskResponse(
        id=task["id"],
        topic_id=task.get("topic_id", ""),
        topic_title=task.get("topic_title", "Untitled Topic"),
        subject_id=task.get("subject_id", ""),
        subject_name=task.get("subject_name", "General"),
        difficulty=task.get("difficulty", "medium"),
        scheduled_date=sched_date,
        recommended_interval_days=int(task.get("recommended_interval_days", 3)),
        priority_score=priority_score,
        priority_label=_priority_label(priority_score),  # type: ignore[arg-type]
        risk_level=task.get("risk_level", "medium"),  # type: ignore[arg-type]
        reason=task.get("reason", "Scheduled for spaced repetition."),
        status=task.get("status", "pending"),  # type: ignore[arg-type]
        completed_at=parse_dt(task.get("completed_at")),
    )


def get_revision_plan(
    db: FirestoreClient,
    uid: str,
    sync_first: bool = True,
) -> RevisionPlanResponse:
    tasks_raw = sync_revision_schedule(db, uid) if sync_first else list_docs(db, uid, "revision_tasks")
    today = datetime.now(timezone.utc).date()
    week_end = today + timedelta(days=7)

    tasks = [_to_task_response(t) for t in tasks_raw]

    overdue_tasks = sorted(
        [t for t in tasks if t.status == "overdue" or (t.status == "pending" and t.scheduled_date < today)],
        key=lambda t: (-t.priority_score, t.scheduled_date),
    )
    daily_tasks = sorted(
        [t for t in tasks if t.status == "pending" and t.scheduled_date == today],
        key=lambda t: -t.priority_score,
    )
    weekly_tasks = sorted(
        [t for t in tasks if t.status == "pending" and today <= t.scheduled_date <= week_end],
        key=lambda t: (t.scheduled_date, -t.priority_score),
    )
    completed_tasks = sorted(
        [t for t in tasks if t.status == "completed"],
        key=lambda t: t.completed_at or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )[:20]

    return RevisionPlanResponse(
        daily_tasks=daily_tasks,
        weekly_tasks=weekly_tasks,
        overdue_tasks=overdue_tasks,
        completed_tasks=completed_tasks,
    )


def complete_revision_task(
    db: FirestoreClient,
    uid: str,
    task_id: str,
    payload: RevisionCompleteRequest,
) -> Optional[RevisionTaskResponse]:
    now = datetime.now(timezone.utc)
    task = get_owned_doc(db, uid, "revision_tasks", task_id)
    if not task:
        return None

    topic_id = task.get("topic_id", "")
    topic = get_owned_doc(db, uid, "topics", topic_id)
    if not topic:
        return None

    # 1. Mark task completed
    user_subcollection(db, uid, "revision_tasks").document(task_id).set(
        {
            "status": "completed",
            "completed_at": now,
            "updated_at": now,
        },
        merge=True,
    )

    # 2. Record revision history entry
    user_subcollection(db, uid, "revision_history").document().set(
        {
            "topic_id": topic_id,
            "subject_id": topic.get("subject_id", ""),
            "task_id": task_id,
            "revised_at": now,
            "duration_minutes": payload.duration_minutes,
            "confidence_rating": payload.confidence_rating,
            "notes": payload.notes,
            "created_at": now,
        }
    )

    # 3. Update topic revision counters and timestamps
    new_rev_count = int(topic.get("revision_count", 0)) + 1
    new_study_minutes = int(topic.get("total_study_minutes", 0)) + payload.duration_minutes
    topic_updates: Dict[str, Any] = {
        "last_revised_at": now,
        "revision_count": new_rev_count,
        "total_study_minutes": new_study_minutes,
        "updated_at": now,
    }
    if topic.get("status") == "needs_revision":
        topic_updates["status"] = "completed"
    user_subcollection(db, uid, "topics").document(topic_id).set(topic_updates, merge=True)

    topic.update(topic_updates)
    subj = get_owned_doc(db, uid, "subjects", topic.get("subject_id", ""))
    subj_name = subj.get("name", "General") if subj else "General"

    # 4. Recompute retention prediction and schedule next spaced repetition
    pred = compute_topic_retention(
        db=db,
        uid=uid,
        topic=topic,
        subject_name=subj_name,
        revisions_count_override=new_rev_count,
        persist=True,
    )
    next_date = max(
        now.date() + timedelta(days=1),
        pred.next_recommended_revision or (now.date() + timedelta(days=pred.recommended_interval_days)),
    )
    priority_score = _compute_priority_score(
        risk_score=pred.risk_score,
        difficulty=pred.difficulty_level,
        recent_quiz_score=pred.recent_quiz_score,
    )
    user_subcollection(db, uid, "revision_tasks").document().set(
        {
            "topic_id": topic_id,
            "topic_title": pred.topic_title,
            "subject_id": pred.subject_id,
            "subject_name": pred.subject_name,
            "difficulty": pred.difficulty_level,
            "scheduled_date": next_date.isoformat(),
            "recommended_interval_days": pred.recommended_interval_days,
            "priority_score": priority_score,
            "risk_level": pred.risk_level,
            "reason": f"Next spaced-repetition cycle after revision #{new_rev_count} (stability {pred.stability_days:.1f}d).",
            "status": "pending",
            "completed_at": None,
            "created_at": now,
            "updated_at": now,
        }
    )

    task["status"] = "completed"
    task["completed_at"] = now
    return _to_task_response(task)


def reschedule_revision_task(
    db: FirestoreClient,
    uid: str,
    task_id: str,
    new_date: date,
) -> Optional[RevisionTaskResponse]:
    now = datetime.now(timezone.utc)
    task = get_owned_doc(db, uid, "revision_tasks", task_id)
    if not task:
        return None
    new_status = "overdue" if new_date < now.date() else "pending"
    user_subcollection(db, uid, "revision_tasks").document(task_id).set(
        {
            "scheduled_date": new_date.isoformat(),
            "status": new_status,
            "updated_at": now,
        },
        merge=True,
    )
    task["scheduled_date"] = new_date.isoformat()
    task["status"] = new_status
    return _to_task_response(task)
