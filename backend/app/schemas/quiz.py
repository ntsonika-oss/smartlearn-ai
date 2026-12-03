from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class QuizGenerateRequest(BaseModel):
    topic_id: str = Field(min_length=1)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    num_questions: int = Field(default=5, ge=3, le=10)
    material_id: Optional[str] = None
    focus_concepts: Optional[List[str]] = None


class QuizQuestionPublic(BaseModel):
    id: str
    question_text: str
    options: List[str]
    concept_tag: str


class QuizQuestionReview(QuizQuestionPublic):
    correct_option_index: int
    selected_option_index: int
    is_correct: bool
    explanation: str


class QuizGeneratedResponse(BaseModel):
    quiz_id: str
    topic_id: str
    topic_title: str
    subject_name: str
    title: str
    difficulty: str
    num_questions: int
    source_model: str
    questions: List[QuizQuestionPublic]
    created_at: datetime


class QuizAnswerInput(BaseModel):
    question_id: str = Field(min_length=1)
    selected_option_index: int = Field(ge=0, le=3)


class QuizSubmitRequest(BaseModel):
    answers: List[QuizAnswerInput] = Field(min_length=1)
    time_taken_seconds: Optional[int] = Field(default=None, ge=1, le=7200)


class QuizAttemptResultResponse(BaseModel):
    attempt_id: str
    quiz_id: str
    topic_id: str
    topic_title: str
    subject_name: str
    score_percent: float
    correct_count: int
    total_questions: int
    time_taken_seconds: Optional[int] = None
    weak_concepts: List[str]
    reviews: List[QuizQuestionReview]
    completed_at: datetime


class QuizHistoryItem(BaseModel):
    attempt_id: str
    quiz_id: str
    quiz_title: str
    topic_id: str
    topic_title: str
    subject_name: str
    difficulty: str
    score_percent: float
    correct_count: int
    total_questions: int
    weak_concepts: List[str]
    completed_at: datetime
