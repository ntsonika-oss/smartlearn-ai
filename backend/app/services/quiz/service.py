from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from google.cloud.firestore_v1 import Client as FirestoreClient

from app.core.config import get_settings
from app.schemas.quiz import (
    QuizAttemptResultResponse,
    QuizGeneratedResponse,
    QuizGenerateRequest,
    QuizHistoryItem,
    QuizQuestionPublic,
    QuizQuestionReview,
    QuizSubmitRequest,
)
from app.services.firestore_repo import get_owned_doc, list_docs, parse_dt, user_subcollection
from app.services.gemini.client import generate_mcq_quiz
from app.services.pdf.processor import retrieve_relevant_chunks
from app.services.retention.service import compute_topic_retention
from app.services.revision.planner import sync_revision_schedule


def generate_and_store_quiz(
    db: FirestoreClient,
    uid: str,
    payload: QuizGenerateRequest,
) -> QuizGeneratedResponse:
    topic = get_owned_doc(db, uid, "topics", payload.topic_id)
    if not topic:
        raise LookupError("Topic not found.")

    subject = get_owned_doc(db, uid, "subjects", topic.get("subject_id", ""))
    subject_name = subject.get("name", "General") if subject else "General"

    context_excerpts: List[str] = []
    if payload.material_id:
        material = get_owned_doc(db, uid, "study_materials", payload.material_id)
        if not material:
            raise LookupError("Selected study material not found.")
        query = f"{topic.get('title', '')} {' '.join(payload.focus_concepts or [])}".strip()
        chunks = retrieve_relevant_chunks(
            db=db,
            uid=uid,
            material_id=payload.material_id,
            query=query or topic.get("title", ""),
            top_k=5,
        )
        context_excerpts = [
            f"[Page {c['page_number']}] {c['text']}" for c in chunks if c.get("text")
        ]

    generated = generate_mcq_quiz(
        topic_title=topic.get("title", "Topic"),
        subject_name=subject_name,
        difficulty=payload.difficulty,
        num_questions=payload.num_questions,
        topic_description=topic.get("description"),
        context_excerpts=context_excerpts,
        focus_concepts=payload.focus_concepts,
    )

    now = datetime.now(timezone.utc)
    settings = get_settings()

    stored_questions: List[Dict[str, Any]] = []
    public_questions: List[QuizQuestionPublic] = []

    for idx, q in enumerate(generated.questions):
        qid = f"q_{idx + 1}"
        stored_questions.append(
            {
                "id": qid,
                "question_text": q.question_text,
                "options": q.options,
                "correct_option_index": q.correct_option_index,
                "explanation": q.explanation,
                "concept_tag": q.concept_tag,
            }
        )
        public_questions.append(
            QuizQuestionPublic(
                id=qid,
                question_text=q.question_text,
                options=q.options,
                concept_tag=q.concept_tag,
            )
        )

    quiz_ref = user_subcollection(db, uid, "quizzes").document()
    quiz_doc = {
        "topic_id": payload.topic_id,
        "subject_id": topic.get("subject_id", ""),
        "subject_name": subject_name,
        "topic_title": topic.get("title", "Topic"),
        "material_id": payload.material_id,
        "title": generated.title or f"{topic.get('title', 'Topic')} ({payload.difficulty.title()})",
        "difficulty": payload.difficulty,
        "num_questions": len(stored_questions),
        "source_model": settings.GEMINI_MODEL,
        "questions": stored_questions,
        "created_at": now,
    }
    quiz_ref.set(quiz_doc)

    return QuizGeneratedResponse(
        quiz_id=quiz_ref.id,
        topic_id=payload.topic_id,
        topic_title=topic.get("title", "Topic"),
        subject_name=subject_name,
        title=quiz_doc["title"],
        difficulty=payload.difficulty,
        num_questions=len(public_questions),
        source_model=settings.GEMINI_MODEL,
        questions=public_questions,
        created_at=now,
    )


def evaluate_quiz_submission(
    db: FirestoreClient,
    uid: str,
    quiz_id: str,
    payload: QuizSubmitRequest,
) -> QuizAttemptResultResponse:
    quiz = get_owned_doc(db, uid, "quizzes", quiz_id)
    if not quiz:
        raise LookupError("Quiz not found.")

    questions: List[Dict[str, Any]] = quiz.get("questions", [])
    question_map = {q["id"]: q for q in questions}
    if not question_map:
        raise ValueError("Quiz has no stored questions.")

    answers_by_qid: Dict[str, int] = {}
    for ans in payload.answers:
        if ans.question_id not in question_map:
            raise ValueError(f"Invalid question_id '{ans.question_id}' for this quiz.")
        if ans.question_id in answers_by_qid:
            raise ValueError(f"Duplicate answer submitted for question '{ans.question_id}'.")
        answers_by_qid[ans.question_id] = ans.selected_option_index

    if len(answers_by_qid) != len(question_map):
        raise ValueError("Please answer every question in the quiz before submitting.")

    correct_count = 0
    weak_concepts_set = []
    reviews: List[QuizQuestionReview] = []
    stored_responses: List[Dict[str, Any]] = []

    for q in questions:
        qid = q["id"]
        selected = answers_by_qid[qid]
        correct_idx = int(q["correct_option_index"])
        is_correct = selected == correct_idx
        if is_correct:
            correct_count += 1
        else:
            tag = q.get("concept_tag", "Core Concept")
            if tag not in weak_concepts_set:
                weak_concepts_set.append(tag)

        reviews.append(
            QuizQuestionReview(
                id=qid,
                question_text=q["question_text"],
                options=q["options"],
                concept_tag=q.get("concept_tag", "Core Concept"),
                correct_option_index=correct_idx,
                selected_option_index=selected,
                is_correct=is_correct,
                explanation=q.get("explanation", ""),
            )
        )
        stored_responses.append(
            {
                "question_id": qid,
                "concept_tag": q.get("concept_tag", "Core Concept"),
                "selected_option_index": selected,
                "correct_option_index": correct_idx,
                "is_correct": is_correct,
            }
        )

    total_questions = len(questions)
    score_percent = round((correct_count / total_questions) * 100.0, 1)
    now = datetime.now(timezone.utc)

    topic_id = quiz.get("topic_id", "")
    subject_id = quiz.get("subject_id", "")
    topic_title = quiz.get("topic_title", "Topic")
    subject_name = quiz.get("subject_name", "General")

    attempt_ref = user_subcollection(db, uid, "quiz_attempts").document()
    attempt_ref.set(
        {
            "quiz_id": quiz_id,
            "quiz_title": quiz.get("title", topic_title),
            "topic_id": topic_id,
            "subject_id": subject_id,
            "topic_title": topic_title,
            "subject_name": subject_name,
            "difficulty": quiz.get("difficulty", "medium"),
            "score_percent": score_percent,
            "correct_count": correct_count,
            "total_questions": total_questions,
            "time_taken_seconds": payload.time_taken_seconds,
            "weak_concepts": weak_concepts_set,
            "responses": stored_responses,
            "completed_at": now,
        }
    )

    # Update topic latest quiz score and status if needed
    topic = get_owned_doc(db, uid, "topics", topic_id)
    if topic:
        topic_updates: Dict[str, Any] = {
            "latest_quiz_score": score_percent,
            "updated_at": now,
        }
        if topic.get("last_studied_at") is None:
            topic_updates["last_studied_at"] = now
        if score_percent < 60.0:
            topic_updates["status"] = "needs_revision"
        elif topic.get("status") == "not_started":
            topic_updates["status"] = "in_progress"
        user_subcollection(db, uid, "topics").document(topic_id).set(topic_updates, merge=True)
        topic.update(topic_updates)

        # Recalculate retention prediction and revision plan after quiz submission
        compute_topic_retention(
            db=db,
            uid=uid,
            topic=topic,
            subject_name=subject_name,
            persist=True,
        )
        sync_revision_schedule(db, uid, recalculate_predictions=False)

    return QuizAttemptResultResponse(
        attempt_id=attempt_ref.id,
        quiz_id=quiz_id,
        topic_id=topic_id,
        topic_title=topic_title,
        subject_name=subject_name,
        score_percent=score_percent,
        correct_count=correct_count,
        total_questions=total_questions,
        time_taken_seconds=payload.time_taken_seconds,
        weak_concepts=weak_concepts_set,
        reviews=reviews,
        completed_at=now,
    )


def get_quiz_history(db: FirestoreClient, uid: str, limit: int = 30) -> List[QuizHistoryItem]:
    attempts = list_docs(db, uid, "quiz_attempts")
    attempts_sorted = sorted(
        attempts,
        key=lambda a: parse_dt(a.get("completed_at")) or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    items: List[QuizHistoryItem] = []
    for a in attempts_sorted[:limit]:
        items.append(
            QuizHistoryItem(
                attempt_id=a["id"],
                quiz_id=a.get("quiz_id", ""),
                quiz_title=a.get("quiz_title", a.get("topic_title", "Quiz")),
                topic_id=a.get("topic_id", ""),
                topic_title=a.get("topic_title", "Topic"),
                subject_name=a.get("subject_name", "General"),
                difficulty=a.get("difficulty", "medium"),
                score_percent=float(a.get("score_percent", 0.0)),
                correct_count=int(a.get("correct_count", 0)),
                total_questions=int(a.get("total_questions", 0)),
                weak_concepts=list(a.get("weak_concepts", [])),
                completed_at=parse_dt(a.get("completed_at")) or datetime.now(timezone.utc),
            )
        )
    return items
