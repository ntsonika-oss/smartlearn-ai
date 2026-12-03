from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


DifficultyLevel = Literal["easy", "medium", "hard"]
TopicStatus = Literal["not_started", "in_progress", "completed", "needs_revision"]


class SubjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=140)
    code: Optional[str] = Field(default=None, max_length=32)
    description: Optional[str] = Field(default=None, max_length=1000)
    color: str = Field(default="#1e3a8a", pattern=r"^#[0-9a-fA-F]{6}$")
    target_hours: float = Field(default=10.0, ge=0.5, le=500.0)


class SubjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=140)
    code: Optional[str] = Field(default=None, max_length=32)
    description: Optional[str] = Field(default=None, max_length=1000)
    color: Optional[str] = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    target_hours: Optional[float] = Field(default=None, ge=0.5, le=500.0)


class SubjectResponse(BaseModel):
    id: str
    name: str
    code: Optional[str] = None
    description: Optional[str] = None
    color: str
    target_hours: float
    chapters: List[str] = Field(default_factory=list)
    topic_count: int = 0
    completed_topic_count: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ChapterCreate(BaseModel):
    chapter_name: str = Field(min_length=1, max_length=140)


class TopicCreate(BaseModel):
    subject_id: str = Field(min_length=1)
    chapter: str = Field(default="General", min_length=1, max_length=140)
    title: str = Field(min_length=2, max_length=180)
    description: Optional[str] = Field(default=None, max_length=2000)
    difficulty: DifficultyLevel = "medium"
    status: TopicStatus = "not_started"
    notes: Optional[str] = Field(default=None, max_length=10000)
    estimated_minutes: int = Field(default=45, ge=5, le=600)


class TopicUpdate(BaseModel):
    chapter: Optional[str] = Field(default=None, min_length=1, max_length=140)
    title: Optional[str] = Field(default=None, min_length=2, max_length=180)
    description: Optional[str] = Field(default=None, max_length=2000)
    difficulty: Optional[DifficultyLevel] = None
    status: Optional[TopicStatus] = None
    notes: Optional[str] = Field(default=None, max_length=10000)
    estimated_minutes: Optional[int] = Field(default=None, ge=5, le=600)


class TopicResponse(BaseModel):
    id: str
    subject_id: str
    subject_name: str = ""
    chapter: str
    title: str
    description: Optional[str] = None
    difficulty: str
    status: str
    notes: Optional[str] = None
    estimated_minutes: int
    last_studied_at: Optional[datetime] = None
    last_revised_at: Optional[datetime] = None
    total_study_minutes: int = 0
    total_study_sessions: int = 0
    revision_count: int = 0
    latest_quiz_score: Optional[float] = None
    latest_retention_score: Optional[float] = None
    latest_risk_level: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class StudySessionCreate(BaseModel):
    topic_id: str = Field(min_length=1)
    duration_minutes: int = Field(ge=5, le=600)
    focus_rating: int = Field(default=4, ge=1, le=5)
    studied_at: Optional[datetime] = None
    notes: Optional[str] = Field(default=None, max_length=1000)


class StudySessionResponse(BaseModel):
    id: str
    topic_id: str
    subject_id: str
    topic_title: str = ""
    subject_name: str = ""
    studied_at: datetime
    duration_minutes: int
    focus_rating: int
    notes: Optional[str] = None
    created_at: Optional[datetime] = None
