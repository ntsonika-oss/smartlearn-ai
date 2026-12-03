from typing import List

from fastapi import APIRouter, Depends, Query

from app.core.security import AuthenticatedUser, get_current_user, get_db
from app.middleware.rate_limit import enforce_ai_rate_limit
from app.schemas.quiz import (
    QuizAttemptResultResponse,
    QuizGeneratedResponse,
    QuizGenerateRequest,
    QuizHistoryItem,
    QuizSubmitRequest,
)
from app.services.quiz.service import (
    evaluate_quiz_submission,
    generate_and_store_quiz,
    get_quiz_history,
)

router = APIRouter(prefix="/quizzes", tags=["AI Quiz Generator"])


@router.post("/generate", response_model=QuizGeneratedResponse)
def generate_quiz(
    payload: QuizGenerateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    enforce_ai_rate_limit(current_user.uid)
    return generate_and_store_quiz(db, current_user.uid, payload)


@router.post("/{quiz_id}/submit", response_model=QuizAttemptResultResponse)
def submit_quiz(
    quiz_id: str,
    payload: QuizSubmitRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    return evaluate_quiz_submission(db, current_user.uid, quiz_id, payload)


@router.get("/history", response_model=List[QuizHistoryItem])
def list_quiz_history(
    limit: int = Query(default=30, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    return get_quiz_history(db, current_user.uid, limit=limit)
