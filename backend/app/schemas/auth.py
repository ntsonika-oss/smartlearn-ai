from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class ProfileSyncRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    institution: Optional[str] = Field(default=None, max_length=160)
    major: Optional[str] = Field(default=None, max_length=120)
    semester: Optional[str] = Field(default=None, max_length=40)
    academic_year: Optional[str] = Field(default=None, max_length=20)


class UserProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    institution: Optional[str] = Field(default=None, max_length=160)
    major: Optional[str] = Field(default=None, max_length=120)
    semester: Optional[str] = Field(default=None, max_length=40)
    academic_year: Optional[str] = Field(default=None, max_length=20)
    learning_goal: Optional[str] = Field(default=None, max_length=300)
    daily_study_goal_minutes: Optional[int] = Field(default=None, ge=15, le=720)
    preferred_difficulty: Optional[Literal["easy", "medium", "hard"]] = None


class UserProfileResponse(BaseModel):
    uid: str
    email: str
    full_name: str
    institution: Optional[str] = None
    major: Optional[str] = None
    semester: Optional[str] = None
    academic_year: Optional[str] = None
    learning_goal: Optional[str] = None
    daily_study_goal_minutes: int = 60
    preferred_difficulty: str = "medium"
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
