from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.core.security import AuthenticatedUser, get_current_user, get_db
from app.main import app


def test_syllabus_planner_weighted_schedule_reschedule_and_isolation(fake_db):
    current = {"user": AuthenticatedUser(uid="plan_user_1", email="p1@example.com", name="Student 1")}
    app.dependency_overrides[get_db] = lambda: fake_db
    app.dependency_overrides[get_current_user] = lambda: current["user"]

    try:
        client = TestClient(app)
        exam_date = (date.today() + timedelta(days=10)).isoformat()

        gen = client.post(
            "/api/v1/syllabus-planner/generate",
            json={
                "exam_date": exam_date,
                "daily_hours": 3.0,
                "preferred_timing": "morning",
                "priority_codes": ["BEC502"],
                "subjects": [
                    {
                        "code": "BEC502",
                        "name": "Digital Signal Processing",
                        "credits": 4,
                        "topics": [
                            {"unit": "Module 3", "title": "Radix-2 DIT/DIF FFT", "difficulty": "hard", "estimated_minutes": 90},
                            {"unit": "Module 1", "title": "Basic DT Signals", "difficulty": "easy", "estimated_minutes": 35},
                        ],
                    },
                    {
                        "code": "BEC501",
                        "name": "TIME",
                        "credits": 3,
                        "topics": [
                            {"unit": "Module 1", "title": "Functions of Management", "difficulty": "easy", "estimated_minutes": 30},
                        ],
                    },
                ],
            },
        )
        assert gen.status_code == 200
        plan = gen.json()
        assert plan["total_topics"] == 3
        assert plan["completed_topics"] == 0

        # Weighted duration check: hard priority topic > easy non-priority topic
        fft_task = next(t for t in plan["tasks"] if "FFT" in t["title"] and t["task_type"] == "learn")
        easy_task = next(t for t in plan["tasks"] if "Functions of Management" in t["title"] and t["task_type"] == "learn")
        assert fft_task["estimated_minutes"] > easy_task["estimated_minutes"]
        assert any(t["task_type"] == "revision" for t in plan["tasks"])
        assert any(t["task_type"] in ("mcq", "practice") for t in plan["tasks"])

        # Complete FFT task and push easy task to the past to simulate a missed task
        c1 = client.patch(f"/api/v1/syllabus-planner/tasks/{fft_task['id']}", json={"completed": True})
        assert c1.status_code == 200
        assert c1.json()["completed_topics"] == 1
        assert c1.json()["completion_percent"] > 0

        past_date = (date.today() - timedelta(days=2)).isoformat()
        client.patch(f"/api/v1/syllabus-planner/tasks/{easy_task['id']}", json={"date": past_date})

        resc = client.post("/api/v1/syllabus-planner/reschedule-missed", json={})
        assert resc.status_code == 200
        r_plan = resc.json()
        moved = next(t for t in r_plan["tasks"] if t["id"] == easy_task["id"])
        kept_done = next(t for t in r_plan["tasks"] if t["id"] == fft_task["id"])
        assert moved["date"] >= date.today().isoformat()
        assert moved["rescheduled"] is True
        assert kept_done["completed"] is True

        # Isolation: second student has no active study plan
        current["user"] = AuthenticatedUser(uid="plan_user_2", email="p2@example.com", name="Student 2")
        assert client.get("/api/v1/syllabus-planner/active").status_code == 404

        # Cleanup
        current["user"] = AuthenticatedUser(uid="plan_user_1", email="p1@example.com", name="Student 1")
        assert client.delete("/api/v1/syllabus-planner/active").status_code == 204
    finally:
        app.dependency_overrides.clear()
