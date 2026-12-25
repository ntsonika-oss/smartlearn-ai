from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from google.cloud.firestore_v1 import Client as FirestoreClient

from app.core.config import get_settings
from app.schemas.analytics import (
    AnalyticsResponse,
    AttendanceSubjectSummary,
    AttendanceSummary,
    DashboardResponse,
    DashboardStudentProfile,
    QuizTrendPoint,
    SubjectScorePoint,
    TopicPerformancePoint,
    WeeklyActivityPoint,
)
from app.services.firestore_repo import list_docs, parse_date, parse_dt, user_doc
from app.services.retention.service import compute_all_retention
from app.services.weakness.analyzer import analyze_weaknesses


def _build_weekly_activity(
    study_sessions: List[Dict[str, Any]],
    revision_history: List[Dict[str, Any]],
    quiz_attempts: List[Dict[str, Any]],
    days: int = 7,
) -> List[WeeklyActivityPoint]:
    today = datetime.now(timezone.utc).date()
    start_date = today - timedelta(days=days - 1)

    study_by_day: Dict[str, int] = defaultdict(int)
    rev_by_day: Dict[str, int] = defaultdict(int)
    quiz_by_day: Dict[str, int] = defaultdict(int)

    for s in study_sessions:
        dt = parse_dt(s.get("studied_at"))
        if dt and dt.date() >= start_date:
            study_by_day[dt.date().isoformat()] += int(s.get("duration_minutes", 0))

    for r in revision_history:
        dt = parse_dt(r.get("revised_at"))
        if dt and dt.date() >= start_date:
            rev_by_day[dt.date().isoformat()] += 1

    for q in quiz_attempts:
        dt = parse_dt(q.get("completed_at"))
        if dt and dt.date() >= start_date:
            quiz_by_day[dt.date().isoformat()] += 1

    points: List[WeeklyActivityPoint] = []
    for offset in range(days):
        d = start_date + timedelta(days=offset)
        key = d.isoformat()
        points.append(
            WeeklyActivityPoint(
                date=key,
                label=d.strftime("%a %d"),
                study_minutes=study_by_day[key],
                revisions_completed=rev_by_day[key],
                quizzes_taken=quiz_by_day[key],
            )
        )
    return points


def _build_subject_and_topic_stats(
    subjects: List[Dict[str, Any]],
    topics: List[Dict[str, Any]],
    quiz_attempts: List[Dict[str, Any]],
    predictions_by_topic: Dict[str, Any],
) -> tuple[List[SubjectScorePoint], List[TopicPerformancePoint]]:
    subject_map = {s["id"]: s for s in subjects}
    attempts_by_topic: Dict[str, List[float]] = defaultdict(list)
    attempts_by_subject: Dict[str, List[float]] = defaultdict(list)

    for att in quiz_attempts:
        score = float(att.get("score_percent", 0.0))
        tid = att.get("topic_id")
        sid = att.get("subject_id")
        if tid:
            attempts_by_topic[tid].append(score)
        if sid:
            attempts_by_subject[sid].append(score)

    topic_points: List[TopicPerformancePoint] = []
    topics_by_subject: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    ret_by_subject: Dict[str, List[float]] = defaultdict(list)

    for t in topics:
        tid = t["id"]
        sid = t.get("subject_id", "")
        topics_by_subject[sid].append(t)
        subj_name = subject_map.get(sid, {}).get("name", "General")
        scores = attempts_by_topic.get(tid, [])
        avg_score = round(sum(scores) / len(scores), 1) if scores else None
        pred = predictions_by_topic.get(tid)
        est_ret = pred.estimated_retention_score if pred else None
        risk_lvl = pred.risk_level if pred else None
        if est_ret is not None:
            ret_by_subject[sid].append(est_ret)

        topic_points.append(
            TopicPerformancePoint(
                topic_id=tid,
                topic_title=t.get("title", "Untitled"),
                subject_id=sid,
                subject_name=subj_name,
                difficulty=t.get("difficulty", "medium"),
                status=t.get("status", "not_started"),
                average_quiz_score=avg_score,
                quiz_attempts=len(scores),
                revision_count=int(t.get("revision_count", 0)),
                study_minutes=int(t.get("total_study_minutes", 0)),
                estimated_retention_score=est_ret,
                risk_level=risk_lvl,
            )
        )

    subject_points: List[SubjectScorePoint] = []
    for s in subjects:
        sid = s["id"]
        sub_topics = topics_by_subject.get(sid, [])
        sub_scores = attempts_by_subject.get(sid, [])
        sub_ret = ret_by_subject.get(sid, [])
        subject_points.append(
            SubjectScorePoint(
                subject_id=sid,
                subject_name=s.get("name", "Subject"),
                subject_code=s.get("code"),
                color=s.get("color", "#1e3a8a"),
                average_quiz_score=round(sum(sub_scores) / len(sub_scores), 1) if sub_scores else None,
                average_retention_score=round(sum(sub_ret) / len(sub_ret), 1) if sub_ret else None,
                topics_total=len(sub_topics),
                topics_completed=sum(1 for t in sub_topics if t.get("status") == "completed"),
                study_minutes=sum(int(t.get("total_study_minutes", 0)) for t in sub_topics),
            )
        )

    return subject_points, topic_points


def build_dashboard_data(db: FirestoreClient, uid: str) -> DashboardResponse:
    subjects = list_docs(db, uid, "subjects")
    topics = list_docs(db, uid, "topics")
    study_sessions = list_docs(db, uid, "study_sessions")
    revision_history = list_docs(db, uid, "revision_history")
    quiz_attempts = list_docs(db, uid, "quiz_attempts")
    revision_tasks = list_docs(db, uid, "revision_tasks")

    retention_overview = compute_all_retention(db, uid, persist=False)
    pred_map = {p.topic_id: p for p in retention_overview.predictions}

    subject_points, topic_points = _build_subject_and_topic_stats(
        subjects, topics, quiz_attempts, pred_map
    )

    total_topics = len(topics)
    completed_topics = sum(1 for t in topics if t.get("status") == "completed")
    in_progress_topics = sum(1 for t in topics if t.get("status") == "in_progress")
    overall_progress = round((completed_topics / total_topics) * 100.0, 1) if total_topics else 0.0

    weekly = _build_weekly_activity(study_sessions, revision_history, quiz_attempts, days=7)
    study_7d = sum(w.study_minutes for w in weekly)

    all_scores = [float(a.get("score_percent", 0.0)) for a in quiz_attempts]
    avg_quiz = round(sum(all_scores) / len(all_scores), 1) if all_scores else None

    attempts_sorted = sorted(
        quiz_attempts,
        key=lambda a: parse_dt(a.get("completed_at")) or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    recent_quizzes = [
        QuizTrendPoint(
            attempt_id=a["id"],
            date=(parse_dt(a.get("completed_at")) or datetime.now(timezone.utc)).strftime("%b %d"),
            topic_title=a.get("topic_title", "Topic"),
            subject_name=a.get("subject_name", "General"),
            score_percent=float(a.get("score_percent", 0.0)),
        )
        for a in attempts_sorted[:8]
    ]

    attention = sorted(
        [tp for tp in topic_points if tp.risk_level in ("high", "medium")],
        key=lambda tp: tp.estimated_retention_score if tp.estimated_retention_score is not None else 100.0,
    )[:6]

    today = datetime.now(timezone.utc).date()
    upcoming_rev_count = sum(
        1
        for task in revision_tasks
        if task.get("status") in ("pending", "overdue")
        and (parse_date(task.get("scheduled_date")) or today) <= today + timedelta(days=7)
    )

    # Recent activity feed combining real study sessions, revisions, and quizzes
    activity_events: List[tuple[datetime, Dict[str, str]]] = []
    topic_map = {t["id"]: t for t in topics}
    for s in study_sessions:
        dt = parse_dt(s.get("studied_at"))
        if dt:
            t_title = topic_map.get(s.get("topic_id", ""), {}).get("title", "Topic")
            activity_events.append(
                (
                    dt,
                    {
                        "type": "study",
                        "title": f"Studied {t_title}",
                        "detail": f"{s.get('duration_minutes', 0)} min (Focus {s.get('focus_rating', 4)}/5)",
                        "timestamp": dt.isoformat(),
                    },
                )
            )
    for r in revision_history:
        dt = parse_dt(r.get("revised_at"))
        if dt:
            t_title = topic_map.get(r.get("topic_id", ""), {}).get("title", "Topic")
            activity_events.append(
                (
                    dt,
                    {
                        "type": "revision",
                        "title": f"Revised {t_title}",
                        "detail": f"Confidence {r.get('confidence_rating', 3)}/5 • {r.get('duration_minutes', 0)} min",
                        "timestamp": dt.isoformat(),
                    },
                )
            )
    for a in quiz_attempts:
        dt = parse_dt(a.get("completed_at"))
        if dt:
            activity_events.append(
                (
                    dt,
                    {
                        "type": "quiz",
                        "title": f"Quiz: {a.get('topic_title', 'Topic')}",
                        "detail": f"Scored {float(a.get('score_percent', 0)):.0f}% ({a.get('correct_count', 0)}/{a.get('total_questions', 0)})",
                        "timestamp": dt.isoformat(),
                    },
                )
            )

    activity_events.sort(key=lambda item: item[0], reverse=True)
    recent_activity = [item[1] for item in activity_events[:8]]

    # Profile summary (uses stored values + configured academic year)
    settings = get_settings()
    profile_snap = user_doc(db, uid).get()
    profile_data = (profile_snap.to_dict() or {}) if getattr(profile_snap, "exists", False) else {}
    student_profile = DashboardStudentProfile(
        full_name=profile_data.get("full_name") or "Student",
        email=profile_data.get("email") or "",
        major=profile_data.get("major"),
        semester=profile_data.get("semester"),
        academic_year=profile_data.get("academic_year") or settings.current_academic_year,
        institution=profile_data.get("institution"),
    )

    # Attendance summary per subject
    attendance_docs = list_docs(db, uid, "attendance")
    att_map = {a["id"]: a for a in attendance_docs}
    att_items: List[AttendanceSubjectSummary] = []
    total_attended = 0
    total_classes = 0
    low_attendance_count = 0
    for s in subjects:
        rec = att_map.get(s["id"], {})
        attended = int(rec.get("classes_attended", 0))
        total = int(rec.get("classes_total", 0))
        target = float(rec.get("target_percent", 75.0))
        pct = round((attended / total) * 100.0, 1) if total > 0 else 0.0
        total_attended += attended
        total_classes += total
        if total == 0:
            att_status = "no_data"
        elif pct >= target:
            att_status = "safe"
        else:
            att_status = "warning"
            low_attendance_count += 1
        att_items.append(
            AttendanceSubjectSummary(
                subject_id=s["id"],
                subject_name=s.get("name", "Subject"),
                subject_code=s.get("code"),
                classes_attended=attended,
                classes_total=total,
                percentage=pct,
                target_percent=target,
                status=att_status,
            )
        )
    attendance_summary = AttendanceSummary(
        overall_percentage=round((total_attended / total_classes) * 100.0, 1) if total_classes > 0 else None,
        total_attended=total_attended,
        total_classes=total_classes,
        low_attendance_count=low_attendance_count,
        subjects=att_items,
    )

    # Study materials & academic resource counts
    materials_docs = list_docs(db, uid, "materials")
    academic_resources = list_docs(db, uid, "academic_resources")
    resource_counts: Dict[str, int] = {
        "notes": len(materials_docs),
        "pyq": 0,
        "important_questions": 0,
        "assignment": 0,
    }
    for res in academic_resources:
        cat = res.get("category", "notes")
        resource_counts[cat] = resource_counts.get(cat, 0) + 1

    return DashboardResponse(
        total_subjects=len(subjects),
        total_topics=total_topics,
        completed_topics=completed_topics,
        in_progress_topics=in_progress_topics,
        overall_progress_percent=overall_progress,
        total_study_minutes_7d=study_7d,
        average_quiz_score=avg_quiz,
        average_retention_score=retention_overview.average_estimated_retention if topics else None,
        high_risk_count=retention_overview.risk_counts.get("high", 0),
        risk_breakdown=retention_overview.risk_counts,
        topics_requiring_attention=attention,
        upcoming_revision_count=upcoming_rev_count,
        subject_performance=subject_points,
        recent_quizzes=list(reversed(recent_quizzes)),
        weekly_activity=weekly,
        recent_activity=recent_activity,
        student_profile=student_profile,
        attendance_summary=attendance_summary,
        resource_counts=resource_counts,
        materials_count=len(materials_docs),
    )


def build_analytics_data(
    db: FirestoreClient,
    uid: str,
    days: int = 14,
) -> AnalyticsResponse:
    subjects = list_docs(db, uid, "subjects")
    topics = list_docs(db, uid, "topics")
    study_sessions = list_docs(db, uid, "study_sessions")
    revision_history = list_docs(db, uid, "revision_history")
    quiz_attempts = list_docs(db, uid, "quiz_attempts")

    retention_overview = compute_all_retention(db, uid, persist=False)
    pred_map = {p.topic_id: p for p in retention_overview.predictions}

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    filtered_attempts = [
        a for a in quiz_attempts if (parse_dt(a.get("completed_at")) or cutoff) >= cutoff
    ]

    subject_points, topic_points = _build_subject_and_topic_stats(
        subjects, topics, filtered_attempts, pred_map
    )

    all_scores = [float(a.get("score_percent", 0.0)) for a in filtered_attempts]
    overall_accuracy = round(sum(all_scores) / len(all_scores), 1) if all_scores else None

    attempts_sorted = sorted(
        filtered_attempts,
        key=lambda a: parse_dt(a.get("completed_at")) or datetime.min.replace(tzinfo=timezone.utc),
    )
    quiz_trends = [
        QuizTrendPoint(
            attempt_id=a["id"],
            date=(parse_dt(a.get("completed_at")) or datetime.now(timezone.utc)).strftime("%b %d"),
            topic_title=a.get("topic_title", "Topic"),
            subject_name=a.get("subject_name", "General"),
            score_percent=float(a.get("score_percent", 0.0)),
        )
        for a in attempts_sorted
    ]

    weekly = _build_weekly_activity(study_sessions, revision_history, quiz_attempts, days=min(days, 30))
    weakness_report = analyze_weaknesses(subjects, topics, quiz_attempts, revision_history)

    total_study_minutes = sum(int(s.get("duration_minutes", 0)) for s in study_sessions)

    return AnalyticsResponse(
        overall_quiz_accuracy=overall_accuracy,
        total_study_minutes=total_study_minutes,
        total_revisions=len(revision_history),
        total_quiz_attempts=len(quiz_attempts),
        subject_scores=subject_points,
        topic_performance=topic_points,
        quiz_trends=quiz_trends,
        weekly_progress=weekly,
        weakness_report=weakness_report,
    )
