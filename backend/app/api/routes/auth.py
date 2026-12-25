from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from app.core.config import get_settings
from app.core.security import AuthenticatedUser, get_current_user, get_db
from app.schemas.auth import (
    ProfileSyncRequest,
    UserProfileResponse,
    UserProfileUpdateRequest,
)
from app.services.firestore_repo import ensure_user_profile, parse_dt, user_doc

router = APIRouter(prefix="/auth", tags=["Authentication & Profile"])


def _to_profile_response(data: dict, user: AuthenticatedUser) -> UserProfileResponse:
    settings = get_settings()
    return UserProfileResponse(
        uid=user.uid,
        email=data.get("email") or user.email,
        full_name=data.get("full_name") or user.name,
        institution=data.get("institution"),
        major=data.get("major"),
        semester=data.get("semester"),
        academic_year=data.get("academic_year") or settings.current_academic_year,
        learning_goal=data.get("learning_goal"),
        daily_study_goal_minutes=int(data.get("daily_study_goal_minutes", 60)),
        preferred_difficulty=data.get("preferred_difficulty", "medium"),
        created_at=parse_dt(data.get("created_at")),
        updated_at=parse_dt(data.get("updated_at")),
    )


@router.post("/sync", response_model=UserProfileResponse)
def sync_profile(
    payload: ProfileSyncRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    profile = ensure_user_profile(
        db=db,
        uid=current_user.uid,
        email=current_user.email,
        full_name=payload.full_name or current_user.name,
        extra={
            "institution": payload.institution,
            "major": payload.major,
            "semester": payload.semester,
            "academic_year": payload.academic_year or get_settings().current_academic_year,
        },
    )
    return _to_profile_response(profile, current_user)


@router.get("/me", response_model=UserProfileResponse)
def get_me(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    profile = ensure_user_profile(
        db=db,
        uid=current_user.uid,
        email=current_user.email,
        full_name=current_user.name,
    )
    return _to_profile_response(profile, current_user)


@router.patch("/me", response_model=UserProfileResponse)
def update_me(
    payload: UserProfileUpdateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    ensure_user_profile(
        db=db,
        uid=current_user.uid,
        email=current_user.email,
        full_name=current_user.name,
    )
    updates = {
        k: (v.strip() if isinstance(v, str) else v)
        for k, v in payload.model_dump(exclude_unset=True).items()
    }
    updates["updated_at"] = datetime.now(timezone.utc)
    ref = user_doc(db, current_user.uid)
    ref.set(updates, merge=True)
    updated = ref.get().to_dict() or {}
    return _to_profile_response(updated, current_user)
