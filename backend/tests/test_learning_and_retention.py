from datetime import datetime, timedelta, timezone

from app.services.retention.predictor import ExplainableRetentionModelV1, RetentionInputFeatures


def test_explainable_retention_model_behavior():
    model = ExplainableRetentionModelV1()
    now = datetime.now(timezone.utc)

    fresh_good = model.predict(
        RetentionInputFeatures(
            topic_id="t1",
            topic_title="Binary Trees",
            difficulty_level="medium",
            days_since_last_study=0.5,
            quiz_scores=[80.0, 90.0],
            revision_count=2,
            total_study_sessions=3,
            total_study_minutes=120,
            has_studied=True,
        ),
        now=now,
    )
    stale_hard = model.predict(
        RetentionInputFeatures(
            topic_id="t2",
            topic_title="Dynamic Programming",
            difficulty_level="hard",
            days_since_last_study=14.0,
            quiz_scores=[45.0, 40.0],
            revision_count=0,
            total_study_sessions=1,
            total_study_minutes=30,
            has_studied=True,
        ),
        now=now,
    )

    assert fresh_good.estimated_retention_score > stale_hard.estimated_retention_score
    assert fresh_good.risk_level == "low"
    assert stale_hard.risk_level == "high"
    assert stale_hard.recommended_interval_days == 1
    assert len(stale_hard.reasons) >= 2


def test_subject_topic_study_session_and_revision_flow(client):
    # Create subject & chapter
    sub = client.post("/api/v1/subjects", json={"name": "Algorithms", "code": "CS302"}).json()
    chap = client.post(f"/api/v1/subjects/{sub['id']}/chapters", json={"chapter_name": "Graphs"})
    assert chap.status_code == 200
    assert "Graphs" in chap.json()["chapters"]

    # Create topic
    topic = client.post(
        "/api/v1/topics",
        json={
            "subject_id": sub["id"],
            "chapter": "Graphs",
            "title": "Dijkstra Shortest Path",
            "difficulty": "hard",
        },
    ).json()

    # Log study session 10 days ago to simulate forgetting decay
    old_date = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
    sess = client.post(
        "/api/v1/study-sessions",
        json={
            "topic_id": topic["id"],
            "duration_minutes": 50,
            "focus_rating": 4,
            "studied_at": old_date,
        },
    )
    assert sess.status_code == 201

    # Retention overview & Memory Map
    ret = client.get("/api/v1/retention")
    assert ret.status_code == 200
    ret_data = ret.json()
    assert len(ret_data["memory_map"]) == 1
    assert ret_data["predictions"][0]["risk_level"] == "high"
    assert "not scientifically measured" in ret_data["disclaimer"].lower()

    # Revision plan should prioritize this high-risk topic
    plan = client.get("/api/v1/revision/plan")
    assert plan.status_code == 200
    plan_data = plan.json()
    tasks = plan_data["daily_tasks"] + plan_data["overdue_tasks"]
    assert len(tasks) >= 1
    task_id = tasks[0]["id"]

    # Complete revision task
    done = client.post(
        f"/api/v1/revision/tasks/{task_id}/complete",
        json={"duration_minutes": 30, "confidence_rating": 5, "notes": "Reviewed priority queue proof"},
    )
    assert done.status_code == 200
    assert done.json()["status"] == "completed"

    # Dashboard reflects updated topic & study data
    dash = client.get("/api/v1/dashboard")
    assert dash.status_code == 200
    assert dash.json()["total_subjects"] == 1
    assert dash.json()["total_topics"] == 1
