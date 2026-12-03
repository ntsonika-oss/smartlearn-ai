from fastapi import APIRouter, Depends

from app.core.security import AuthenticatedUser, get_current_user, get_db
from app.schemas.analytics import DashboardResponse
from app.services.analytics.aggregator import build_dashboard_data

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("", response_model=DashboardResponse)
def get_dashboard(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    return build_dashboard_data(db, current_user.uid)
