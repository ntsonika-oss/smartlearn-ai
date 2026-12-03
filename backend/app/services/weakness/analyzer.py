from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.schemas.analytics import WeaknessReportResponse, WeaknessTopicItem
from app.services.firestore_repo import parse_dt

# Minimum observation threshold so a topic is never labeled weak from one small data point
MIN_ATTEMPTS_FOR_WEAKNESS = 2


def analyze_weaknesses(
    subjects: List[Dict[str, Any]],
    topics: List[Dict[str, Any]],
    quiz_attempts: List[Dict[str, Any]],
    revision_history: List[Dict[str, Any]],
) -> WeaknessReportResponse:
    subject_map = {s["id"]: s for s in subjects}
    attempts_by_topic: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for att in quiz_attempts:
        tid = att.get("topic_id")
        if tid:
            attempts_by_topic[tid].append(att)

    revisions_by_topic: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for rev in revision_history:
        tid = rev.get("topic_id")
        if tid:
            revisions_by_topic[tid].append(rev)

    all_scores = [float(a.get("score_percent", 0.0)) for a in quiz_attempts]
    global_avg = (sum(all_scores) / len(all_scores)) if all_scores else 70.0

    strong_topics: List[WeaknessTopicItem] = []
    weak_topics: List[WeaknessTopicItem] = []
    topics_requiring_practice: List[WeaknessTopicItem] = []
    insufficient_data_count = 0

    for topic in topics:
        tid = topic["id"]
        subj_name = subject_map.get(topic.get("subject_id", ""), {}).get("name", "General")
        topic_attempts = sorted(
            attempts_by_topic.get(tid, []),
            key=lambda a: parse_dt(a.get("completed_at")) or datetime.min.replace(tzinfo=timezone.utc),
        )
        if len(topic_attempts) < MIN_ATTEMPTS_FOR_WEAKNESS:
            insufficient_data_count += 1
            continue

        scores = [float(a.get("score_percent", 0.0)) for a in topic_attempts]
        avg_score = round(sum(scores) / len(scores), 1)
        earlier_avg = sum(scores[:-1]) / len(scores[:-1])
        trend = round(scores[-1] - earlier_avg, 1)

        # Count concepts missed repeatedly (at least 2 times or across multiple attempts)
        concept_counts: Counter[str] = Counter()
        for att in topic_attempts:
            for concept in att.get("weak_concepts", []):
                concept_counts[concept] += 1
        repeated_concepts = [c for c, cnt in concept_counts.most_common(5) if cnt >= 2]
        if not repeated_concepts:
            repeated_concepts = [c for c, _ in concept_counts.most_common(3)]

        # Measure improvement after revision if revisions occurred between quiz attempts
        topic_revs = sorted(
            revisions_by_topic.get(tid, []),
            key=lambda r: parse_dt(r.get("revised_at")) or datetime.min.replace(tzinfo=timezone.utc),
        )
        improvement_after_rev: Optional[float] = None
        if topic_revs:
            first_rev_dt = parse_dt(topic_revs[0].get("revised_at"))
            if first_rev_dt:
                before = [
                    float(a.get("score_percent", 0.0))
                    for a in topic_attempts
                    if (parse_dt(a.get("completed_at")) or first_rev_dt) <= first_rev_dt
                ]
                after = [
                    float(a.get("score_percent", 0.0))
                    for a in topic_attempts
                    if (parse_dt(a.get("completed_at")) or first_rev_dt) > first_rev_dt
                ]
                if before and after:
                    improvement_after_rev = round(
                        (sum(after) / len(after)) - (sum(before) / len(before)), 1
                    )

        rev_count = int(topic.get("revision_count", len(topic_revs)))
        concept_hint = (
            f" Focus on {', '.join(repeated_concepts[:2])}."
            if repeated_concepts
            else ""
        )

        if avg_score >= 78.0 and trend >= -5.0:
            rec = (
                f"Strong mastery in {topic.get('title')} ({avg_score:.0f}% average across "
                f"{len(topic_attempts)} attempts). Maintain via spaced revision."
            )
            item = WeaknessTopicItem(
                topic_id=tid,
                topic_title=topic.get("title", "Topic"),
                subject_name=subj_name,
                difficulty=topic.get("difficulty", "medium"),
                attempts_count=len(topic_attempts),
                average_score=avg_score,
                recent_trend=trend,
                revision_count=rev_count,
                improvement_after_revision=improvement_after_rev,
                repeated_weak_concepts=repeated_concepts,
                recommendation=rec,
            )
            strong_topics.append(item)
        elif avg_score < 65.0 or (avg_score < global_avg - 10.0 and scores[-1] < 70.0):
            rec = (
                f"You averaged {avg_score:.0f}% in {topic.get('title')} ({subj_name}) across "
                f"{len(topic_attempts)} quizzes.{concept_hint} Complete a focused revision and a follow-up practice quiz."
            )
            item = WeaknessTopicItem(
                topic_id=tid,
                topic_title=topic.get("title", "Topic"),
                subject_name=subj_name,
                difficulty=topic.get("difficulty", "medium"),
                attempts_count=len(topic_attempts),
                average_score=avg_score,
                recent_trend=trend,
                revision_count=rev_count,
                improvement_after_revision=improvement_after_rev,
                repeated_weak_concepts=repeated_concepts,
                recommendation=rec,
            )
            weak_topics.append(item)
        else:
            rec = (
                f"Moderate performance ({avg_score:.0f}%) in {topic.get('title')}.{concept_hint} "
                "One targeted practice quiz can push this into strong mastery."
            )
            item = WeaknessTopicItem(
                topic_id=tid,
                topic_title=topic.get("title", "Topic"),
                subject_name=subj_name,
                difficulty=topic.get("difficulty", "medium"),
                attempts_count=len(topic_attempts),
                average_score=avg_score,
                recent_trend=trend,
                revision_count=rev_count,
                improvement_after_revision=improvement_after_rev,
                repeated_weak_concepts=repeated_concepts,
                recommendation=rec,
            )
            topics_requiring_practice.append(item)

    weak_topics.sort(key=lambda i: i.average_score)
    strong_topics.sort(key=lambda i: -i.average_score)
    topics_requiring_practice.sort(key=lambda i: i.average_score)

    if weak_topics:
        top = weak_topics[0]
        summary_rec = top.recommendation
    elif topics_requiring_practice:
        top = topics_requiring_practice[0]
        summary_rec = top.recommendation
    elif strong_topics:
        summary_rec = (
            "All assessed topics with sufficient quiz history are currently performing well. "
            "Continue your spaced revision schedule."
        )
    else:
        summary_rec = (
            f"Complete at least {MIN_ATTEMPTS_FOR_WEAKNESS} quizzes per topic so SmartLearn AI "
            "can reliably detect weak concepts without single-attempt bias."
        )

    return WeaknessReportResponse(
        minimum_attempts_threshold=MIN_ATTEMPTS_FOR_WEAKNESS,
        strong_topics=strong_topics,
        weak_topics=weak_topics,
        topics_requiring_practice=topics_requiring_practice,
        insufficient_data_topics_count=insufficient_data_count,
        summary_recommendation=summary_rec,
    )
