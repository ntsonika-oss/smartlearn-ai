# SmartLearn AI — System Architecture

## 1. High-Level Overview

SmartLearn AI follows a strict client–server separation with zero secrets in frontend code:

- **Frontend (`frontend/`)**: Multi-page HTML5, CSS3, and Vanilla ES6+ JavaScript application using Chart.js, Lucide icons, Fetch API, and Firebase Web Authentication SDK.
- **Backend (`backend/`)**: FastAPI REST API (`v1`) using Pydantic v2 schemas, Firebase Admin SDK (`firebase-admin`), PyMuPDF (`pymupdf`), and Google Gen AI SDK (`google-genai`).
- **Cloud Data & Identity**:
  - **Firebase Authentication**: Identity management (`email/password`, password reset emails). Frontend sends Firebase ID tokens in `Authorization: Bearer <token>`.
  - **Cloud Firestore**: Scoped strictly under `users/{uid}/...` subcollections. Every backend operation derives `uid` exclusively from the verified Firebase ID token.
  - **Firebase Cloud Storage**: Stores uploaded PDF files under `users/{uid}/materials/{uuid}_{filename}`.

## 2. Five Official Project Objectives Mapping

1. **Understand Knowledge Retention Concepts**: Implemented via `ExplainableRetentionModelV1` (`backend/app/services/retention/predictor.py`) using an adapted Ebbinghaus forgetting curve modulated by stability, quiz accuracy, revision frequency, difficulty, and performance trend, paired with an explicit scientific disclaimer.
2. **Analyse Learner Study Behaviour**: Tracked via `subjects`, `topics`, `study_sessions`, and `revision_history` collections, aggregated into weekly activity, focus ratings, and topic engagement.
3. **Apply AI for Personalized Revision**: Implemented in `backend/app/services/revision/planner.py` prioritizing high-risk topics, scheduling spaced intervals, tracking overdue tasks, and dynamically recalculating after quizzes or completed revisions.
4. **Develop Intelligent Learning Assessments**: Implemented in `backend/app/services/quiz/service.py` using Gemini structured JSON output, backend-only answer storage before submission, strict answer evaluation, and `backend/app/services/weakness/analyzer.py` (enforcing minimum observation thresholds).
5. **Evaluate Learning System Performance**: Tracked via logged `retention_predictions` snapshots, `quiz_attempts`, post-revision improvement analytics, and Chart.js visualizations.

## 3. Firestore Collection Hierarchy

```text
users/{uid}
├── subjects/{subjectId}
├── topics/{topicId}
├── study_sessions/{sessionId}
├── revision_history/{revisionId}
├── quizzes/{quizId}
├── quiz_attempts/{attemptId}
├── retention_predictions/{predictionId}
├── revision_tasks/{taskId}
├── study_materials/{materialId}
│   └── chunks/{chunkId}
└── conversations/{conversationId}
    └── messages/{messageId}
```

## 4. Extensible Retention Model Architecture

`RetentionPredictorProtocol` defines the prediction contract (`predict(features, now) -> RetentionOutput`). `ExplainableRetentionModelV1` can be swapped out for a trained scikit-learn or neural survival model via `RETENTION_MODEL_BACKEND` without altering API routes or frontend code.
