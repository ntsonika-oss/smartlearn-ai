from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from google.cloud.firestore_v1 import Client as FirestoreClient

from app.schemas.retention import (
    MemoryMapSubjectGroup,
    MemoryMapTopicNode,
    RetentionOverviewResponse,
    RetentionPredictionResponse,
)
from app.services.firestore_repo import get_owned_doc, list_docs, parse_dt, user_subcollection
from app.services.retention.predictor import (
    SCIENTIFIC_DISCLAIMER,
    RetentionInputFeatures,
    get_retention_predictor,
)


def compute_topic_retention(
    db: FirestoreClient,
    uid: str,
    topic: Dict[str, Any],
    subject_name: str,
    attempts_for_topic: Optional[List[Dict[str, Any]]] = None,
    revisions_count_override: Optional[int] = None,
    persist: bool = True,
) -> RetentionPredictionResponse:
    """Compute (and optionally persist) an explainable retention prediction for one topic."""
    now = datetime.now(timezone.utc)
    topic_id = topic["id"]

    if attempts_for_topic is None:
        all_attempts = list_docs(db, uid, "quiz_attempts")
        attempts_for_topic = [a for a in all_attempts if a.get("topic_id") == topic_id]

    attempts_sorted = sorted(
        attempts_for_topic,
        key=lambda a: parse_dt(a.get("completed_at")) or now,
    )
    quiz_scores = [float(a.get("score_percent", 0.0)) for a in attempts_sorted]

    last_studied = parse_dt(topic.get("last_studied_at"))
    last_revised = parse_dt(topic.get("last_revised_at"))
    reference_dt = max(
        [dt for dt in (last_studied, last_revised) if dt is not None],
        default=None,
    )
    has_studied = reference_dt is not None or int(topic.get("total_study_sessions", 0)) > 0

    if reference_dt is not None:
        days_since = max(0.0, (now - reference_dt).total_seconds() / 86400.0)
    else:
        created_dt = parse_dt(topic.get("created_at")) or now
        days_since = max(0.0, (now - created_dt).total_seconds() / 86400.0)

    revision_count = (
        revisions_count_override
        if revisions_count_override is not None
        else int(topic.get("revision_count", 0))
    )
    total_study_minutes = int(topic.get("total_study_minutes", 0))
    total_study_sessions = int(topic.get("total_study_sessions", 0))

    features = RetentionInputFeatures(
        topic_id=topic_id,
        topic_title=topic.get("title", "Untitled Topic"),
        difficulty_level=topic.get("difficulty", "medium"),
        days_since_last_study=round(days_since, 2),
        quiz_scores=quiz_scores,
        revision_count=revision_count,
        total_study_sessions=total_study_sessions,
        total_study_minutes=total_study_minutes,
        has_studied=has_studied,
    )

    predictor = get_retention_predictor()
    output = predictor.predict(features, now=now)

    prediction_id = f"latest_{topic_id}"
    if persist:
        doc_payload = {
            "topic_id": topic_id,
            "subject_id": topic.get("subject_id", ""),
            "model_version": output.model_version,
            "input_features": {
                "days_since_last_study": features.days_since_last_study,
                "avg_quiz_score": output.avg_quiz_score,
                "recent_quiz_score": output.recent_quiz_score,
                "revision_count": features.revision_count,
                "difficulty_level": features.difficulty_level,
                "performance_trend": output.performance_trend,
                "total_study_minutes": features.total_study_minutes,
                "has_studied": features.has_studied,
            },
            "estimated_retention_score": output.estimated_retention_score,
            "risk_score": output.risk_score,
            "risk_level": output.risk_level,
            "stability_days": output.stability_days,
            "recommended_interval_days": output.recommended_interval_days,
            "next_recommended_revision": output.next_recommended_revision.isoformat(),
            "factor_contributions": output.factor_contributions,
            "reasons": output.reasons,
            "explanation": output.explanation,
            "predicted_at": now,
        }
        # Save historical snapshot and latest cached values on topic
        ref = user_subcollection(db, uid, "retention_predictions").document()
        ref.set(doc_payload)
        prediction_id = ref.id

        user_subcollection(db, uid, "topics").document(topic_id).set(
            {
                "latest_retention_score": output.estimated_retention_score,
                "latest_risk_level": output.risk_level,
                "updated_at": now,
            },
            merge=True,
        )

    return RetentionPredictionResponse(
        id=prediction_id,
        topic_id=topic_id,
        topic_title=topic.get("title", "Untitled Topic"),
        subject_id=topic.get("subject_id", ""),
        subject_name=subject_name,
        chapter=topic.get("chapter", "General"),
        difficulty_level=features.difficulty_level,
        model_version=output.model_version,
        days_since_last_study=features.days_since_last_study,
        avg_quiz_score=output.avg_quiz_score,
        recent_quiz_score=output.recent_quiz_score,
        quiz_scores_history=[round(s, 1) for s in quiz_scores],
        revision_count=revision_count,
        total_study_sessions=total_study_sessions,
        total_study_minutes=total_study_minutes,
        performance_trend=output.performance_trend,
        estimated_retention_score=output.estimated_retention_score,
        risk_score=output.risk_score,
        risk_level=output.risk_level,  # type: ignore[arg-type]
        stability_days=output.stability_days,
        recommended_interval_days=output.recommended_interval_days,
        next_recommended_revision=output.next_recommended_revision,
        last_studied_at=last_studied or last_revised,
        factor_contributions=output.factor_contributions,
        reasons=output.reasons,
        explanation=output.explanation,
        predicted_at=now,
    )


def compute_all_retention(
    db: FirestoreClient,
    uid: str,
    persist: bool = False,
) -> RetentionOverviewResponse:
    """Compute live retention predictions and Knowledge Memory Map for all student topics."""
    subjects = list_docs(db, uid, "subjects")
    topics = list_docs(db, uid, "topics")
    attempts = list_docs(db, uid, "quiz_attempts")

    subject_map = {s["id"]: s for s in subjects}
    attempts_by_topic: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for attempt in attempts:
        tid = attempt.get("topic_id")
        if tid:
            attempts_by_topic[tid].append(attempt)

    predictions: List[RetentionPredictionResponse] = []
    topics_by_subject: Dict[str, List[MemoryMapTopicNode]] = defaultdict(list)
    risk_counts = {"low": 0, "medium": 0, "high": 0}

    for topic in topics:
        sid = topic.get("subject_id", "")
        subj = subject_map.get(sid, {})
        subj_name = subj.get("name", "General")
        pred = compute_topic_retention(
            db=db,
            uid=uid,
            topic=topic,
            subject_name=subj_name,
            attempts_for_topic=attempts_by_topic.get(topic["id"], []),
            persist=persist,
        )
        predictions.append(pred)
        risk_counts[pred.risk_level] = risk_counts.get(pred.risk_level, 0) + 1
        topics_by_subject[sid].append(
            MemoryMapTopicNode(
                topic_id=topic["id"],
                title=topic.get("title", "Untitled"),
                chapter=topic.get("chapter", "General"),
                difficulty=topic.get("difficulty", "medium"),
                status=topic.get("status", "not_started"),
                estimated_retention_score=pred.estimated_retention_score,
                risk_level=pred.risk_level,
                last_studied_at=pred.last_studied_at,
                latest_quiz_score=pred.recent_quiz_score,
                revision_count=pred.revision_count,
            )
        )

    predictions.sort(key=lambda p: p.estimated_retention_score)

    memory_map: List[MemoryMapSubjectGroup] = []
    for subj in subjects:
        sid = subj["id"]
        nodes = topics_by_subject.get(sid, [])
        avg_ret = round(
            sum(n.estimated_retention_score for n in nodes) / len(nodes), 1
        ) if nodes else 0.0
        memory_map.append(
            MemoryMapSubjectGroup(
                subject_id=sid,
                subject_name=subj.get("name", "Untitled"),
                color=subj.get("color", "#1e3a8a"),
                average_retention=avg_ret,
                topics=sorted(nodes, key=lambda n: n.estimated_retention_score),
            )
        )

    avg_overall = (
        round(sum(p.estimated_retention_score for p in predictions) / len(predictions), 1)
        if predictions
        else 0.0
    )

    return RetentionOverviewResponse(
        disclaimer=SCIENTIFIC_DISCLAIMER,
        model_version=get_retention_predictor().model_version,
        average_estimated_retention=avg_overall,
        risk_counts=risk_counts,
        memory_map=memory_map,
        predictions=predictions,
    )


def get_topic_retention_detail(
    db: FirestoreClient,
    uid: str,
    topic_id: str,
) -> Optional[RetentionPredictionResponse]:
    topic = get_owned_doc(db, uid, "topics", topic_id)
    if not topic:
        return None
    subj = get_owned_doc(db, uid, "subjects", topic.get("subject_id", ""))
    subj_name = subj.get("name", "General") if subj else "General"
    return compute_topic_retention(
        db=db,
        uid=uid,
        topic=topic,
        subject_name=subj_name,
        persist=False,
    )
