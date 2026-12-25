from typing import Dict, List, Optional

from pydantic import BaseModel


class WeeklyActivityPoint(BaseModel):
    date: str
    label: str
    study_minutes: int
    revisions_completed: int
    quizzes_taken: int


class SubjectScorePoint(BaseModel):
    subject_id: str
    subject_name: str
    subject_code: Optional[str] = None
    color: str
    average_quiz_score: Optional[float] = None
    average_retention_score: Optional[float] = None
    topics_total: int
    topics_completed: int
    study_minutes: int


class TopicPerformancePoint(BaseModel):
    topic_id: str
    topic_title: str
    subject_id: str
    subject_name: str
    difficulty: str
    status: str
    average_quiz_score: Optional[float] = None
    quiz_attempts: int
    revision_count: int
    study_minutes: int
    estimated_retention_score: Optional[float] = None
    risk_level: Optional[str] = None


class QuizTrendPoint(BaseModel):
    attempt_id: str
    date: str
    topic_title: str
    subject_name: str
    score_percent: float


class WeaknessTopicItem(BaseModel):
    topic_id: str
    topic_title: str
    subject_name: str
    difficulty: str
    attempts_count: int
    average_score: float
    recent_trend: float
    revision_count: int
    improvement_after_revision: Optional[float] = None
    repeated_weak_concepts: List[str]
    recommendation: str


class WeaknessReportResponse(BaseModel):
    minimum_attempts_threshold: int
    strong_topics: List[WeaknessTopicItem]
    weak_topics: List[WeaknessTopicItem]
    topics_requiring_practice: List[WeaknessTopicItem]
    insufficient_data_topics_count: int
    summary_recommendation: str


class AnalyticsResponse(BaseModel):
    overall_quiz_accuracy: Optional[float] = None
    total_study_minutes: int
    total_revisions: int
    total_quiz_attempts: int
    subject_scores: List[SubjectScorePoint]
    topic_performance: List[TopicPerformancePoint]
    quiz_trends: List[QuizTrendPoint]
    weekly_progress: List[WeeklyActivityPoint]
    weakness_report: WeaknessReportResponse


class AttendanceSubjectSummary(BaseModel):
    subject_id: str
    subject_name: str
    subject_code: Optional[str] = None
    classes_attended: int = 0
    classes_total: int = 0
    percentage: float = 0.0
    target_percent: float = 75.0
    status: str = "no_data"


class AttendanceSummary(BaseModel):
    overall_percentage: Optional[float] = None
    total_attended: int = 0
    total_classes: int = 0
    low_attendance_count: int = 0
    subjects: List[AttendanceSubjectSummary] = []


class DashboardStudentProfile(BaseModel):
    full_name: str = "Student"
    email: str = ""
    major: Optional[str] = None
    semester: Optional[str] = None
    academic_year: Optional[str] = None
    institution: Optional[str] = None


class DashboardResponse(BaseModel):
    total_subjects: int
    total_topics: int
    completed_topics: int
    in_progress_topics: int
    overall_progress_percent: float
    total_study_minutes_7d: int
    average_quiz_score: Optional[float] = None
    average_retention_score: Optional[float] = None
    high_risk_count: int
    risk_breakdown: Dict[str, int]
    topics_requiring_attention: List[TopicPerformancePoint]
    upcoming_revision_count: int
    subject_performance: List[SubjectScorePoint]
    recent_quizzes: List[QuizTrendPoint]
    weekly_activity: List[WeeklyActivityPoint]
    recent_activity: List[Dict[str, str]]
    student_profile: Optional[DashboardStudentProfile] = None
    attendance_summary: Optional[AttendanceSummary] = None
    resource_counts: Dict[str, int] = {}
    materials_count: int = 0
