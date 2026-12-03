from app.services.gemini.client import GeneratedMCQSchema, GeneratedQuizPayload


def test_quiz_generation_evaluation_and_weakness_thresholds(client, monkeypatch):
    sub = client.post("/api/v1/subjects", json={"name": "Computer Networks"}).json()
    topic = client.post(
        "/api/v1/topics",
        json={"subject_id": sub["id"], "chapter": "Transport", "title": "TCP Congestion Control", "difficulty": "medium"},
    ).json()

    def _mock_generate_mcq_quiz(**_kwargs):
        return GeneratedQuizPayload(
            title="TCP Congestion Control Quiz",
            questions=[
                GeneratedMCQSchema(
                    question_text="What does AIMD stand for in TCP congestion control?",
                    options=[
                        "Additive Increase Multiplicative Decrease",
                        "Adaptive Input Maximum Delay",
                        "Automatic Interval Message Delivery",
                        "Active Interface Multiplexing Design",
                    ],
                    correct_option_index=0,
                    explanation="TCP increases cwnd additively and halves it on loss.",
                    concept_tag="AIMD",
                ),
                GeneratedMCQSchema(
                    question_text="When does TCP enter Fast Recovery?",
                    options=[
                        "On RTO timeout",
                        "On receiving 3 duplicate ACKs",
                        "At connection handshake",
                        "When FIN flag is set",
                    ],
                    correct_option_index=1,
                    explanation="Three duplicate ACKs trigger Fast Retransmit and Fast Recovery.",
                    concept_tag="Fast Recovery",
                ),
                GeneratedMCQSchema(
                    question_text="During Slow Start, how does cwnd grow per RTT without loss?",
                    options=["Linearly", "Exponentially", "Logarithmically", "Remains constant"],
                    correct_option_index=1,
                    explanation="Slow start doubles cwnd each RTT until ssthresh.",
                    concept_tag="Slow Start",
                ),
            ],
        )

    monkeypatch.setattr("app.services.quiz.service.generate_mcq_quiz", _mock_generate_mcq_quiz)

    # 1. Generate quiz and verify answers/explanations are NOT leaked beforehand
    gen = client.post(
        "/api/v1/quizzes/generate",
        json={"topic_id": topic["id"], "difficulty": "medium", "num_questions": 3},
    )
    assert gen.status_code == 200
    quiz = gen.json()
    assert len(quiz["questions"]) == 3
    for q in quiz["questions"]:
        assert "correct_option_index" not in q
        assert "explanation" not in q

    # 2. Submit invalid question id -> 400
    bad_sub = client.post(
        f"/api/v1/quizzes/{quiz['quiz_id']}/submit",
        json={"answers": [{"question_id": "unknown_q", "selected_option_index": 0}]},
    )
    assert bad_sub.status_code == 400

    # 3. Submit 1st attempt with low score (1/3 = 33.3%)
    sub1 = client.post(
        f"/api/v1/quizzes/{quiz['quiz_id']}/submit",
        json={
            "answers": [
                {"question_id": quiz["questions"][0]["id"], "selected_option_index": 0},
                {"question_id": quiz["questions"][1]["id"], "selected_option_index": 0},
                {"question_id": quiz["questions"][2]["id"], "selected_option_index": 0},
            ]
        },
    )
    assert sub1.status_code == 200
    assert sub1.json()["score_percent"] == 33.3
    assert "Fast Recovery" in sub1.json()["weak_concepts"]

    # After only 1 attempt, topic must NOT be classified weak (minimum threshold = 2)
    weak1 = client.get("/api/v1/analytics/weakness").json()
    assert weak1["minimum_attempts_threshold"] == 2
    assert len(weak1["weak_topics"]) == 0
    assert weak1["insufficient_data_topics_count"] == 1

    # 4. Generate and submit 2nd low-score attempt -> now detected as weak
    quiz2 = client.post(
        "/api/v1/quizzes/generate",
        json={"topic_id": topic["id"], "difficulty": "medium", "num_questions": 3},
    ).json()
    sub2 = client.post(
        f"/api/v1/quizzes/{quiz2['quiz_id']}/submit",
        json={
            "answers": [
                {"question_id": quiz2["questions"][0]["id"], "selected_option_index": 1},
                {"question_id": quiz2["questions"][1]["id"], "selected_option_index": 0},
                {"question_id": quiz2["questions"][2]["id"], "selected_option_index": 1},
            ]
        },
    )
    assert sub2.status_code == 200

    analytics = client.get("/api/v1/analytics").json()
    assert analytics["total_quiz_attempts"] == 2
    assert len(analytics["weakness_report"]["weak_topics"]) == 1
    assert "Fast Recovery" in analytics["weakness_report"]["weak_topics"][0]["repeated_weak_concepts"]
