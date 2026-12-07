from fastapi.testclient import TestClient
from firebase_admin import auth as firebase_auth

from app.core import firebase as firebase_core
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


def test_bearer_token_verification_handles_expired_invalid_and_clock_skew(fake_db, monkeypatch):
    captured = {}

    def _fake_verify_id_token(token, check_revoked=False, clock_skew_seconds=0):
        captured["token"] = token
        captured["check_revoked"] = check_revoked
        captured["clock_skew_seconds"] = clock_skew_seconds
        if token == "expired-token":
            raise firebase_auth.ExpiredIdTokenError("Token expired", cause=None)
        if token == "invalid-token":
            raise firebase_auth.InvalidIdTokenError("Bad audience")
        if token == "token-user-1":
            return {"uid": "uid_1", "email": "u1@example.com", "name": "User One"}
        if token == "token-user-2":
            return {"uid": "uid_2", "email": "u2@example.com", "name": "User Two"}
        raise firebase_auth.InvalidIdTokenError("Unknown")

    monkeypatch.setattr(firebase_core, "init_firebase", lambda: None)
    monkeypatch.setattr(firebase_core.firebase_auth, "verify_id_token", _fake_verify_id_token)

    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        with TestClient(app) as api_client:
            # Expired token -> 401 with WWW-Authenticate
            exp_resp = api_client.get(
                "/api/v1/subjects",
                headers={"Authorization": "Bearer expired-token"},
            )
            assert exp_resp.status_code == 401
            assert exp_resp.headers.get("www-authenticate") == "Bearer"
            assert captured["clock_skew_seconds"] == 10
            assert captured["check_revoked"] is False

            # Invalid token -> 401
            inv_resp = api_client.get(
                "/api/v1/subjects",
                headers={"Authorization": "Bearer invalid-token"},
            )
            assert inv_resp.status_code == 401

            # User 1 creates a subject using real get_current_user dependency
            create_resp = api_client.post(
                "/api/v1/subjects",
                headers={"Authorization": "Bearer token-user-1"},
                json={"name": "Thermodynamics", "code": "ME201"},
            )
            assert create_resp.status_code == 201

            u1_subjects = api_client.get(
                "/api/v1/subjects",
                headers={"Authorization": "Bearer token-user-1"},
            )
            assert u1_subjects.status_code == 200
            assert len(u1_subjects.json()) == 1

            # User 2 with valid token sees only their own empty list
            u2_subjects = api_client.get(
                "/api/v1/subjects",
                headers={"Authorization": "Bearer token-user-2"},
            )
            assert u2_subjects.status_code == 200
            assert u2_subjects.json() == []
    finally:
        app.dependency_overrides.clear()
