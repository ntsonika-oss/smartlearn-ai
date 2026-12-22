from datetime import date, timedelta

import pymupdf


def _make_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def test_health_and_profile_endpoints(client):
    health = client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert "gemini_model" in body

    sync = client.post(
        "/api/v1/auth/sync",
        json={"full_name": "Aarav Verma", "institution": "IIT Delhi", "major": "CSE", "semester": "Sem 5"},
    )
    assert sync.status_code == 200
    assert sync.json()["full_name"] == "Aarav Verma"

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["institution"] == "IIT Delhi"

    upd = client.patch(
        "/api/v1/auth/me",
        json={"daily_study_goal_minutes": 90, "preferred_difficulty": "hard", "learning_goal": "Ace GATE"},
    )
    assert upd.status_code == 200
    assert upd.json()["daily_study_goal_minutes"] == 90
    assert upd.json()["preferred_difficulty"] == "hard"
    assert upd.json()["learning_goal"] == "Ace GATE"


def test_tutor_materials_summarize_and_revision_reschedule(client, monkeypatch):
    sub = client.post("/api/v1/subjects", json={"name": "Signals & Systems", "code": "EE201"}).json()
    topic = client.post(
        "/api/v1/topics",
        json={"subject_id": sub["id"], "chapter": "Fourier", "title": "Fourier Transform", "difficulty": "hard"},
    ).json()

    # Study session + revision sync + reschedule
    sess = client.post(
        "/api/v1/study-sessions",
        json={"topic_id": topic["id"], "duration_minutes": 40, "focus_rating": 5, "notes": "Properties"},
    )
    assert sess.status_code == 201
    sessions_list = client.get("/api/v1/study-sessions").json()
    assert len(sessions_list) == 1

    plan = client.post("/api/v1/revision/sync").json()
    all_tasks = plan["daily_tasks"] + plan["weekly_tasks"] + plan["overdue_tasks"]
    assert len(all_tasks) >= 1
    task_id = all_tasks[0]["id"]

    next_week = (date.today() + timedelta(days=4)).isoformat()
    resched = client.post(f"/api/v1/revision/tasks/{task_id}/reschedule", json={"new_date": next_week})
    assert resched.status_code == 200
    assert resched.json()["scheduled_date"] == next_week

    # Material upload + summarize + explain (with mocked Storage & Gemini)
    monkeypatch.setattr(
        "app.api.routes.materials.upload_pdf_to_storage",
        lambda uid, filename, _bytes: (f"users/{uid}/materials/{filename}", "firebase_storage"),
    )
    monkeypatch.setattr("app.services.pdf.processor.embed_texts", lambda texts: [None for _ in texts])
    monkeypatch.setattr(
        "app.api.routes.materials.generate_document_summaries",
        lambda title, page_excerpts: (f"Summary of {title}", "Section 1: Fourier integral basics."),
    )
    monkeypatch.setattr(
        "app.api.routes.materials.answer_from_document",
        lambda title, question, retrieved_chunks: f"Grounded explanation for {title} (Page 1).",
    )

    pdf_bytes = _make_pdf_bytes("Fourier Transform converts time-domain signals into frequency domain.")
    mat = client.post(
        "/api/v1/materials/upload",
        data={"subject_id": sub["id"], "topic_id": topic["id"], "title": "Fourier Notes"},
        files={"file": ("fourier.pdf", pdf_bytes, "application/pdf")},
    ).json()

    summ = client.post(f"/api/v1/materials/{mat['id']}/summarize")
    assert summ.status_code == 200
    assert summ.json()["has_summary"] is True
    assert "Summary of Fourier Notes" in summ.json()["ai_summary"]

    pages_resp = client.get(f"/api/v1/materials/{mat['id']}/pages")
    assert pages_resp.status_code == 200
    assert pages_resp.json()["page_count"] == 1
    assert "Fourier Transform" in pages_resp.json()["pages"][0]["text"]

    explain = client.post(
        f"/api/v1/materials/{mat['id']}/explain",
        json={"concept": "Frequency spectrum"},
    )
    assert explain.status_code == 200
    assert "Page 1" in explain.json()["answer"]

    # Tutor chat + conversation history + delete
    monkeypatch.setattr(
        "app.api.routes.tutor.generate_tutor_response",
        lambda user_prompt, mode, history, student_context, document_context: (
            f"Tutor[{mode}] reply with {len(history)} prior msg(s)"
        ),
    )

    chat1 = client.post(
        "/api/v1/tutor/chat",
        json={
            "prompt": "Explain Parseval theorem",
            "mode": "explain",
            "topic_id": topic["id"],
            "material_id": mat["id"],
        },
    )
    assert chat1.status_code == 200
    conv = chat1.json()
    assert len(conv["messages"]) == 2
    assert "Tutor[explain]" in conv["messages"][1]["content"]

    chat2 = client.post(
        "/api/v1/tutor/chat",
        json={
            "prompt": "Give a quick example",
            "mode": "practice",
            "conversation_id": conv["id"],
            "topic_id": topic["id"],
        },
    )
    assert chat2.status_code == 200
    assert len(chat2.json()["messages"]) == 4

    convs = client.get("/api/v1/tutor/conversations").json()
    assert len(convs) == 1

    del_conv = client.delete(f"/api/v1/tutor/conversations/{conv['id']}")
    assert del_conv.status_code == 204
    assert client.get("/api/v1/tutor/conversations").json() == []
