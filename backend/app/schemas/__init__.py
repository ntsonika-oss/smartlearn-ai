from app.schemas.analytics import (
    AnalyticsResponse,
    DashboardResponse,
    QuizTrendPoint,
    SubjectScorePoint,
    TopicPerformancePoint,
    WeaknessReportResponse,
    WeaknessTopicItem,
    WeeklyActivityPoint,
)
from app.schemas.auth import (
    ProfileSyncRequest,
    UserProfileResponse,
    UserProfileUpdateRequest,
)
from app.schemas.learning import (
    ChapterCreate,
    StudySessionCreate,
    StudySessionResponse,
    SubjectCreate,
    SubjectResponse,
    SubjectUpdate,
    TopicCreate,
    TopicResponse,
    TopicUpdate,
)
from app.schemas.material import (
    MaterialAskRequest,
    MaterialAskResponse,
    MaterialExplainRequest,
    RetrievedSourceRef,
    StudyMaterialResponse,
    TutorChatRequest,
    TutorConversationResponse,
    TutorMessageResponse,
)
from app.schemas.quiz import (
    QuizAttemptResultResponse,
    QuizGeneratedResponse,
    QuizGenerateRequest,
    QuizHistoryItem,
    QuizSubmitRequest,
)
from app.schemas.retention import (
    MemoryMapSubjectGroup,
    MemoryMapTopicNode,
    RetentionOverviewResponse,
    RetentionPredictionResponse,
    RevisionCompleteRequest,
    RevisionPlanResponse,
    RevisionRescheduleRequest,
    RevisionTaskResponse,
)
