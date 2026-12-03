from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security import AuthenticatedUser, get_current_user, get_db
from app.schemas.retention import RetentionOverviewResponse, RetentionPredictionResponse
from app.services.retention.service import compute_all_retention, get_topic_retention_detail
from app.services.revision.planner import sync_revision_schedule

router = APIRouter(prefix="/retention", tags=["Retention & Memory Map"])


@router.get("", response_model=RetentionOverviewResponse)
def get_retention_overview(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    return compute_all_retention(db, current_user.uid, persist=False)


@router.post("/recalculate", response_model=RetentionOverviewResponse)
def recalculate_retention(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    overview = compute_all_retention(db, current_user.uid, persist=True)
    sync_revision_schedule(db, current_user.uid, recalculate_predictions=False)
    return overview


@router.get("/topics/{topic_id}", response_model=RetentionPredictionResponse)
def get_topic_retention(
    topic_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    detail = get_topic_retention_detail(db, current_user.uid, topic_id)
    if not detail:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")
    return detail
