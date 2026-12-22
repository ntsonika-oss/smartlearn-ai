from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class StudyMaterialResponse(BaseModel):
    id: str
    subject_id: str
    subject_name: str = ""
    topic_id: Optional[str] = None
    topic_title: Optional[str] = None
    title: str
    original_filename: str
    storage_path: str
    storage_backend: str = "firebase_storage"
    file_size_bytes: int
    page_count: int
    ocr_pages_count: int = 0
    chunk_count: int
    has_summary: bool
    ai_summary: Optional[str] = None
    chapter_summaries: Optional[str] = None
    summary_generated_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class MaterialAskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)


class RetrievedSourceRef(BaseModel):
    chunk_index: int
    page_number: int
    excerpt: str
    score: float


class MaterialAskResponse(BaseModel):
    material_id: str
    question: str
    answer: str
    sources: List[RetrievedSourceRef]


class MaterialExplainRequest(BaseModel):
    concept: str = Field(min_length=2, max_length=500)


class MaterialPageText(BaseModel):
    page_number: int
    text: str
    ocr_used: bool = False


class MaterialPagesResponse(BaseModel):
    material_id: str
    title: str
    page_count: int
    pages: List[MaterialPageText]


TutorMode = Literal[
    "explain",
    "ask",
    "summary",
    "practice",
    "mistake_review",
    "study_plan",
]


class TutorChatRequest(BaseModel):
    prompt: str = Field(min_length=2, max_length=4000)
    mode: TutorMode = "ask"
    conversation_id: Optional[str] = None
    topic_id: Optional[str] = None
    material_id: Optional[str] = None


class TutorMessageResponse(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    mode: str
    content: str
    sources: List[RetrievedSourceRef] = Field(default_factory=list)
    created_at: datetime


class TutorConversationResponse(BaseModel):
    id: str
    title: str
    topic_id: Optional[str] = None
    material_id: Optional[str] = None
    updated_at: Optional[datetime] = None
    messages: List[TutorMessageResponse] = Field(default_factory=list)
