from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

Difficulty = Literal["easy", "medium", "hard"]
TaskType = Literal["learn", "revision", "mcq", "practice"]
PreferredTiming = Literal["morning", "afternoon", "evening", "night", "flexible"]


class ExtractedTopic(BaseModel):
    unit: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=2, max_length=220)
    difficulty: Difficulty = "medium"
    estimated_minutes: int = Field(default=60, ge=15, le=240)


class ExtractedSubject(BaseModel):
    code: str = Field(default="", max_length=32)
    name: str = Field(min_length=2, max_length=180)
    credits: Optional[float] = Field(default=None, ge=0, le=10)
    topics: List[ExtractedTopic] = Field(default_factory=list)


class SyllabusParseResponse(BaseModel):
    draft_id: str
    filename: str
    page_count: int
    subjects: List[ExtractedSubject]
    source_note: str = "Extracted strictly from uploaded PDF. Please review and edit before generating your timetable."


class StudyPlanGenerateRequest(BaseModel):
    draft_id: Optional[str] = None
    subjects: List[ExtractedSubject] = Field(min_length=1)
    exam_date: str = Field(min_length=10, max_length=10)  # YYYY-MM-DD
    daily_hours: float = Field(ge=0.5, le=14.0)
    preferred_timing: PreferredTiming = "evening"
    priority_codes: List[str] = Field(default_factory=list)


class StudyPlanTask(BaseModel):
    id: str
    day_index: int
    date: str
    time_slot: str
    subject_code: str = ""
    subject_name: str
    unit: str
    title: str
    task_type: TaskType
    difficulty: Difficulty
    estimated_minutes: int
    completed: bool = False
    priority: bool = False
    rescheduled: bool = False


class StudyPlanTaskUpdate(BaseModel):
    completed: Optional[bool] = None
    date: Optional[str] = Field(default=None, min_length=10, max_length=10)
    estimated_minutes: Optional[int] = Field(default=None, ge=10, le=300)


class StudyPlanResponse(BaseModel):
    id: str = "active"
    exam_date: str
    daily_hours: float
    preferred_timing: PreferredTiming
    priority_codes: List[str] = Field(default_factory=list)
    total_tasks: int
    completed_tasks: int
    pending_tasks: int
    total_topics: int
    completed_topics: int
    completion_percent: float
    exam_readiness_score: float
    days_remaining: int
    tasks: List[StudyPlanTask] = Field(default_factory=list)
    updated_at: Optional[datetime] = None
