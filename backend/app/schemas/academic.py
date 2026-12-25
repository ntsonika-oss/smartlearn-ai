from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

ResourceCategory = Literal["notes", "pyq", "important_questions", "assignment"]
ResourceStatus = Literal["pending", "in_progress", "completed"]


class AttendanceUpsertRequest(BaseModel):
    classes_attended: int = Field(ge=0, le=500)
    classes_total: int = Field(ge=0, le=500)
    target_percent: float = Field(default=75.0, ge=1.0, le=100.0)


class AttendanceRecordResponse(BaseModel):
    subject_id: str
    subject_name: str
    subject_code: Optional[str] = None
    classes_attended: int = 0
    classes_total: int = 0
    percentage: float = 0.0
    target_percent: float = 75.0
    status: Literal["safe", "warning", "no_data"] = "no_data"
    updated_at: Optional[datetime] = None


class AcademicResourceCreate(BaseModel):
    subject_id: str = Field(min_length=1)
    category: ResourceCategory
    title: str = Field(min_length=2, max_length=180)
    description: Optional[str] = Field(default=None, max_length=2000)
    exam_year: Optional[str] = Field(default=None, max_length=20)
    due_date: Optional[str] = Field(default=None, max_length=32)
    url: Optional[str] = Field(default=None, max_length=1000)
    status: ResourceStatus = "pending"


class AcademicResourceUpdate(BaseModel):
    category: Optional[ResourceCategory] = None
    title: Optional[str] = Field(default=None, min_length=2, max_length=180)
    description: Optional[str] = Field(default=None, max_length=2000)
    exam_year: Optional[str] = Field(default=None, max_length=20)
    due_date: Optional[str] = Field(default=None, max_length=32)
    url: Optional[str] = Field(default=None, max_length=1000)
    status: Optional[ResourceStatus] = None


class AcademicResourceResponse(BaseModel):
    id: str
    subject_id: str
    subject_name: str
    category: ResourceCategory
    title: str
    description: Optional[str] = None
    exam_year: Optional[str] = None
    due_date: Optional[str] = None
    url: Optional[str] = None
    status: ResourceStatus = "pending"
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
