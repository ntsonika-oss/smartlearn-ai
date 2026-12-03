from datetime import date, datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class RetentionPredictionResponse(BaseModel):
    id: str
    topic_id: str
    topic_title: str
    subject_id: str
    subject_name: str
    chapter: str
    difficulty_level: str
    model_version: str
    days_since_last_study: float
    avg_quiz_score: Optional[float] = None
    recent_quiz_score: Optional[float] = None
    quiz_scores_history: List[float] = Field(default_factory=list)
    revision_count: int
    total_study_sessions: int
    total_study_minutes: int
    performance_trend: float
    estimated_retention_score: float
    risk_score: float
    risk_level: Literal["low", "medium", "high"]
    stability_days: float
    recommended_interval_days: int
    next_recommended_revision: Optional[date] = None
    last_studied_at: Optional[datetime] = None
    factor_contributions: Dict[str, float]
    reasons: List[str]
    explanation: str
    predicted_at: datetime


class MemoryMapTopicNode(BaseModel):
    topic_id: str
    title: str
    chapter: str
    difficulty: str
    status: str
    estimated_retention_score: float
    risk_level: Literal["low", "medium", "high"]
    last_studied_at: Optional[datetime] = None
    latest_quiz_score: Optional[float] = None
    revision_count: int


class MemoryMapSubjectGroup(BaseModel):
    subject_id: str
    subject_name: str
    color: str
    average_retention: float
    topics: List[MemoryMapTopicNode]


class RetentionOverviewResponse(BaseModel):
    disclaimer: str
    model_version: str
    average_estimated_retention: float
    risk_counts: Dict[str, int]
    memory_map: List[MemoryMapSubjectGroup]
    predictions: List[RetentionPredictionResponse]


class RevisionTaskResponse(BaseModel):
    id: str
    topic_id: str
    topic_title: str
    subject_id: str
    subject_name: str
    difficulty: str
    scheduled_date: date
    recommended_interval_days: int
    priority_score: float
    priority_label: Literal["high", "medium", "low"]
    risk_level: Literal["low", "medium", "high"]
    reason: str
    status: Literal["pending", "completed", "overdue", "skipped"]
    completed_at: Optional[datetime] = None


class RevisionCompleteRequest(BaseModel):
    duration_minutes: int = Field(default=20, ge=5, le=300)
    confidence_rating: int = Field(default=4, ge=1, le=5)
    notes: Optional[str] = Field(default=None, max_length=1000)


class RevisionRescheduleRequest(BaseModel):
    new_date: date


class RevisionPlanResponse(BaseModel):
    daily_tasks: List[RevisionTaskResponse]
    weekly_tasks: List[RevisionTaskResponse]
    overdue_tasks: List[RevisionTaskResponse]
    completed_tasks: List[RevisionTaskResponse]
    ai_strategy_tip: Optional[str] = None
