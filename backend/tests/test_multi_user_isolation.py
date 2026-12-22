import pymupdf

from app.core.config import Settings
from app.core.security import AuthenticatedUser
from app.services.gemini.client import GeneratedMCQSchema, GeneratedQuizPayload


def _sample_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def test_cors_origin_list_normalizes_trailing_slashes():
    cfg = Settings(
        CORS_ORIGINS="https://smartlearn.vercel.app/, http://127.0.0.1:5500/ , https://example.web.app"
    )
    assert cfg.cors_origin_list == [
        "https://smartlearn.vercel.app",
        "http://127.0.0.1:5500",
        "https://example.web.app",
    ]


def test_default_cors_includes_firebase_hosting_origins():
    cfg = Settings(_env_file=None)
    assert "https://smartlearn-ai-77581.web.app" in cfg.cors_origin_list
    assert "https://smartlearn-ai-77581.firebaseapp.com" in cfg.cors_origin_list


def test_firebase_service_account_alias_supported():
    cfg = Settings(_env_file=None, FIREBASE_SERVICE_ACCOUNT='{"project_id":"demo-proj"}')
    assert cfg.service_account_json_str == '{"project_id":"demo-proj"}'
    assert cfg.is_firebase_configured is True


def test_multi_user_registration_dashboard_and_ai_isolation(client, active_user_holder, monkeypatch):
    monkeypatch.setattr(
        "app.api.routes.materials.upload_pdf_to_storage",
        lambda uid, filename, _bytes: (f"users/{uid}/materials/{filename}", "firebase_storage"),
    )
    monkeypatch.setattr("app.services.pdf.processor.embed_texts", lambda texts: [None for _ in texts])
    monkeypatch.setattr(
        "app.api.routes.tutor.generate_tutor_response",
        lambda user_prompt, mode, history, student_context, document_context: (
            f"Reply({mode}): {user_prompt}"
        ),
    )
    monkeypatch.setattr(
        "app.services.quiz.service.generate_mcq_quiz",
        lambda **kwargs: GeneratedQuizPayload(
            title=f"{kwargs['topic_title']} Quiz",
            questions=[
                GeneratedMCQSchema(
                    question_text="Which data structure provides LIFO ordering?",
                    options=["Stack", "Queue", "Heap", "Graph"],
                    correct_option_index=0,
                    explanation="A stack pops the most recently pushed item first.",
                    concept_tag="LIFO",
                )
            ],
        ),
    )

    # User 1 registers/syncs and creates study data
    active_user_holder["user"] = AuthenticatedUser(
        uid="user_alice",
        email="alice@university.edu",
        name="Alice",
        email_verified=True,
    )
    assert client.post("/api/v1/auth/sync", json={"full_name": "Alice Rao", "major": "CS"}).status_code == 200
    sub1 = client.post("/api/v1/subjects", json={"name": "Data Structures"}).json()
    top1 = client.post(
        "/api/v1/topics",
        json={"subject_id": sub1["id"], "title": "Stacks", "difficulty": "easy"},
    ).json()
    assert (
        client.post(
            "/api/v1/study-sessions",
            json={"topic_id": top1["id"], "duration_minutes": 50, "focus_rating": 5},
        ).status_code
        == 201
    )
    mat1 = client.post(
        "/api/v1/materials/upload",
        data={"subject_id": sub1["id"], "topic_id": top1["id"], "title": "Alice Notes"},
        files={"file": ("alice.pdf", _sample_pdf("Stacks follow LIFO."), "application/pdf")},
    )
    assert mat1.status_code == 201
    assert client.post("/api/v1/tutor/chat", json={"prompt": "Explain stack push", "mode": "explain"}).status_code == 200
    q1 = client.post("/api/v1/quizzes/generate", json={"topic_id": top1["id"], "num_questions": 3}).json()
    assert (
        client.post(
            f"/api/v1/quizzes/{q1['quiz_id']}/submit",
            json={"answers": [{"question_id": q1["questions"][0]["id"], "selected_option_index": 0}]},
        ).status_code
        == 200
    )

    alice_dash = client.get("/api/v1/dashboard").json()
    assert alice_dash["total_subjects"] == 1
    assert alice_dash["total_topics"] == 1
    assert alice_dash["total_study_minutes_7d"] == 50

    # User 2 independently registers/syncs and must see an empty, isolated dashboard
    active_user_holder["user"] = AuthenticatedUser(
        uid="user_bob",
        email="bob@university.edu",
        name="Bob",
        email_verified=True,
    )
    bob_profile = client.post("/api/v1/auth/sync", json={"full_name": "Bob Nair", "major": "ECE"})
    assert bob_profile.status_code == 200
    assert bob_profile.json()["uid"] == "user_bob"
    assert bob_profile.json()["full_name"] == "Bob Nair"

    bob_dash = client.get("/api/v1/dashboard").json()
    assert bob_dash["total_subjects"] == 0
    assert bob_dash["total_topics"] == 0
    assert bob_dash["total_study_minutes_7d"] == 0
    assert bob_dash["recent_quizzes"] == []
    assert client.get("/api/v1/materials").json() == []
    assert client.get("/api/v1/tutor/conversations").json() == []
    assert client.get("/api/v1/quizzes/history").json() == []
    assert client.get("/api/v1/analytics").json()["total_quiz_attempts"] == 0

    # User 2 creates their own subject & sees only their own dashboard metrics
    sub2 = client.post("/api/v1/subjects", json={"name": "Digital Electronics"}).json()
    top2 = client.post(
        "/api/v1/topics",
        json={"subject_id": sub2["id"], "title": "Flip-Flops", "difficulty": "medium"},
    ).json()
    assert (
        client.post(
            "/api/v1/study-sessions",
            json={"topic_id": top2["id"], "duration_minutes": 30, "focus_rating": 4},
        ).status_code
        == 201
    )

    bob_dash_after = client.get("/api/v1/dashboard").json()
    assert bob_dash_after["total_subjects"] == 1
    assert bob_dash_after["total_topics"] == 1
    assert bob_dash_after["total_study_minutes_7d"] == 30
    assert bob_dash_after["subject_performance"][0]["subject_name"] == "Digital Electronics"
