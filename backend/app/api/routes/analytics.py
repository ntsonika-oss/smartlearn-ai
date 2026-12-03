from fastapi import APIRouter, Depends, Query

from app.core.security import AuthenticatedUser, get_current_user, get_db
from app.schemas.analytics import AnalyticsResponse, WeaknessReportResponse
from app.services.analytics.aggregator import build_analytics_data
from app.services.firestore_repo import list_docs
from app.services.weakness.analyzer import analyze_weaknesses

router = APIRouter(prefix="/analytics", tags=["Performance Analytics & Weakness Detection"])


@router.get("", response_model=AnalyticsResponse)
def get_analytics(
    days: int = Query(default=14, ge=7, le=90),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    return build_analytics_data(db, current_user.uid, days=days)


@router.get("/weakness", response_model=WeaknessReportResponse)
def get_weakness_report(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    subjects = list_docs(db, current_user.uid, "subjects")
    topics = list_docs(db, current_user.uid, "topics")
    attempts = list_docs(db, current_user.uid, "quiz_attempts")
    revisions = list_docs(db, current_user.uid, "revision_history")
    return analyze_weaknesses(subjects, topics, attempts, revisions)
