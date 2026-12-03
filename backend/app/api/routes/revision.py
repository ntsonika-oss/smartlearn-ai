from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security import AuthenticatedUser, get_current_user, get_db
from app.schemas.retention import (
    RevisionCompleteRequest,
    RevisionPlanResponse,
    RevisionRescheduleRequest,
    RevisionTaskResponse,
)
from app.services.gemini.client import generate_revision_tip
from app.services.revision.planner import (
    complete_revision_task,
    get_revision_plan,
    reschedule_revision_task,
)

router = APIRouter(prefix="/revision", tags=["Smart Revision Planner"])


@router.get("/plan", response_model=RevisionPlanResponse)
def fetch_revision_plan(
    include_ai_tip: bool = False,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    plan = get_revision_plan(db, current_user.uid, sync_first=True)
    if include_ai_tip:
        high_risk = [
            t.topic_title
            for t in (plan.overdue_tasks + plan.daily_tasks)
            if t.risk_level == "high"
        ]
        plan.ai_strategy_tip = generate_revision_tip(high_risk, len(plan.overdue_tasks))
    return plan


@router.post("/sync", response_model=RevisionPlanResponse)
def sync_plan(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    return get_revision_plan(db, current_user.uid, sync_first=True)


@router.post("/tasks/{task_id}/complete", response_model=RevisionTaskResponse)
def mark_task_completed(
    task_id: str,
    payload: RevisionCompleteRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    result = complete_revision_task(db, current_user.uid, task_id, payload)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Revision task or topic not found.",
        )
    return result


@router.post("/tasks/{task_id}/reschedule", response_model=RevisionTaskResponse)
def reschedule_task(
    task_id: str,
    payload: RevisionRescheduleRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    result = reschedule_revision_task(db, current_user.uid, task_id, payload.new_date)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Revision task not found.",
        )
    return result
