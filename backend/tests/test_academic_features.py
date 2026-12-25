from fastapi.testclient import TestClient

from app.core.security import AuthenticatedUser, get_current_user, get_db
from app.main import app


def test_academic_attendance_resources_and_dashboard_profile(fake_db):
    current = {"user": AuthenticatedUser(uid="ece_student_1", email="ece1@example.com", name="ECE Student")}
    app.dependency_overrides[get_db] = lambda: fake_db
    app.dependency_overrides[get_current_user] = lambda: current["user"]

    try:
        client = TestClient(app)

        prof = client.post(
            "/api/v1/auth/sync",
            json={
                "full_name": "ECE Student",
                "major": "Electronics and Communication Engineering (ECE)",
                "semester": "5th Semester",
            },
        )
        assert prof.status_code == 200
        prof_data = prof.json()
        assert prof_data["major"] == "Electronics and Communication Engineering (ECE)"
        assert prof_data["semester"] == "5th Semester"
        assert prof_data["academic_year"]

        subj = client.post("/api/v1/subjects", json={"name": "Sample Subject", "code": "SUB501"})
        assert subj.status_code == 201
        sid = subj.json()["id"]

        # Reject attended > total
        bad_att = client.put(
            f"/api/v1/academic/attendance/{sid}",
            json={"classes_attended": 12, "classes_total": 10, "target_percent": 75},
        )
        assert bad_att.status_code == 400

        # Valid warning attendance (<75%)
        att = client.put(
            f"/api/v1/academic/attendance/{sid}",
            json={"classes_attended": 14, "classes_total": 20, "target_percent": 75},
        )
        assert att.status_code == 200
        assert att.json()["percentage"] == 70.0
        assert att.json()["status"] == "warning"

        # Add PYQ, important questions, and assignment
        pyq = client.post(
            "/api/v1/academic/resources",
            json={
                "subject_id": sid,
                "category": "pyq",
                "title": "2024 Question Paper",
                "exam_year": "2024",
                "url": "https://example.com/paper.pdf",
            },
        )
        assert pyq.status_code == 201
        rid = pyq.json()["id"]

        bad_url = client.post(
            "/api/v1/academic/resources",
            json={
                "subject_id": sid,
                "category": "notes",
                "title": "Bad Link",
                "url": "javascript:alert(1)",
            },
        )
        assert bad_url.status_code == 400

        patched = client.patch(f"/api/v1/academic/resources/{rid}", json={"status": "completed"})
        assert patched.status_code == 200
        assert patched.json()["status"] == "completed"

        dash = client.get("/api/v1/dashboard")
        assert dash.status_code == 200
        d = dash.json()
        assert d["student_profile"]["major"] == "Electronics and Communication Engineering (ECE)"
        assert d["student_profile"]["semester"] == "5th Semester"
        assert d["student_profile"]["academic_year"]
        assert d["attendance_summary"]["overall_percentage"] == 70.0
        assert d["attendance_summary"]["low_attendance_count"] == 1
        assert d["resource_counts"]["pyq"] == 1

        # Isolation: second user cannot see or delete first user's resource
        current["user"] = AuthenticatedUser(uid="ece_student_2", email="ece2@example.com", name="Other")
        assert client.get("/api/v1/academic/resources").json() == []
        assert client.delete(f"/api/v1/academic/resources/{rid}").status_code == 404

        # Owner cleanup
        current["user"] = AuthenticatedUser(uid="ece_student_1", email="ece1@example.com", name="ECE Student")
        assert client.delete(f"/api/v1/academic/resources/{rid}").status_code == 204
    finally:
        app.dependency_overrides.clear()


def test_vtu_ece_5th_catalog_and_idempotent_seed(fake_db):
    current = {"user": AuthenticatedUser(uid="vtu_student_1", email="vtu1@example.com", name="VTU Student")}
    app.dependency_overrides[get_db] = lambda: fake_db
    app.dependency_overrides[get_current_user] = lambda: current["user"]

    try:
        client = TestClient(app)

        cat = client.get("/api/v1/academic/vtu-ece-5-catalog")
        assert cat.status_code == 200
        cat_data = cat.json()
        assert cat_data["scheme"] == "VTU 2022 Scheme (CBCS)"
        codes = {s["code"] for s in cat_data["subjects"]}
        assert {"BEC501", "BEC502", "BEC503", "BECL504"}.issubset(codes)

        seed1 = client.post("/api/v1/academic/vtu-ece-5-seed", json={})
        assert seed1.status_code == 200
        assert set(seed1.json()["created_subjects"]) == {"BEC502", "BEC503", "BECL504", "BEC501"}
        assert seed1.json()["created_topics"] == 18

        # Running seed a second time must be idempotent (no duplicates)
        seed2 = client.post("/api/v1/academic/vtu-ece-5-seed", json={})
        assert seed2.status_code == 200
        assert seed2.json()["created_subjects"] == []
        assert len(seed2.json()["skipped_subjects"]) == 4
    finally:
        app.dependency_overrides.clear()
