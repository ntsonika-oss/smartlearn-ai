from fastapi.testclient import TestClient

from app.core.security import AuthenticatedUser, get_db
from app.main import app


def test_unauthenticated_request_rejected(fake_db):
    app.dependency_overrides[get_db] = lambda: fake_db
    with TestClient(app) as unauth_client:
        resp = unauth_client.get("/api/v1/subjects")
        assert resp.status_code == 401
        resp2 = unauth_client.get("/api/v1/dashboard")
        assert resp2.status_code == 401
    app.dependency_overrides.clear()


def test_invalid_bearer_token_rejected(fake_db, monkeypatch):
    def _bad_verify(_token):
        raise ValueError("Invalid token")

    monkeypatch.setattr("app.core.security.verify_firebase_id_token", _bad_verify)
    app.dependency_overrides[get_db] = lambda: fake_db
    with TestClient(app) as unauth_client:
        resp = unauth_client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer fake-invalid-token"},
        )
        assert resp.status_code == 401
    app.dependency_overrides.clear()


def test_student_data_isolation_between_users(client, active_user_holder):
    # Student A creates a subject and topic
    sub_resp = client.post("/api/v1/subjects", json={"name": "Operating Systems", "code": "CS401"})
    assert sub_resp.status_code == 201
    subject_id = sub_resp.json()["id"]

    topic_resp = client.post(
        "/api/v1/topics",
        json={"subject_id": subject_id, "chapter": "Memory", "title": "Virtual Memory", "difficulty": "hard"},
    )
    assert topic_resp.status_code == 201
    topic_id = topic_resp.json()["id"]

    # Switch authenticated user to Student B
    active_user_holder["user"] = AuthenticatedUser(
        uid="student_b",
        email="student_b@example.com",
        name="Student B",
    )

    assert client.get("/api/v1/subjects").json() == []
    assert client.get("/api/v1/topics").json() == []
    assert client.patch(f"/api/v1/subjects/{subject_id}", json={"name": "Hijacked"}).status_code == 404
    assert client.delete(f"/api/v1/topics/{topic_id}").status_code == 404
    assert client.get(f"/api/v1/retention/topics/{topic_id}").status_code == 404
