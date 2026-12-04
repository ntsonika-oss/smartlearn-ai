# Gemini AI & Backend API Setup

## 1. Obtain a Google Gemini API Key

1. Visit [Google AI Studio](https://aistudio.google.com/).
2. Create an API key for the Gemini API.
3. Add it to `backend/.env`:
   ```env
   GEMINI_API_KEY=your-actual-gemini-api-key
   GEMINI_MODEL=gemini-3.5-flash-lite
   GEMINI_EMBEDDING_MODEL=gemini-embedding-001
   ```
4. Never place `GEMINI_API_KEY` in `frontend/` files. All AI requests run exclusively through FastAPI.

## 2. Interactive API Documentation

Once FastAPI is running (`uvicorn app.main:app --reload`), open:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- Health Check: `http://localhost:8000/health`

## 3. Core API Endpoints (`/api/v1`)

| Module | Endpoints |
| :--- | :--- |
| Auth & Profile | `POST /auth/sync`, `GET /auth/me`, `PATCH /auth/me` |
| Dashboard | `GET /dashboard` |
| Subjects & Chapters | `GET/POST /subjects`, `PATCH/DELETE /subjects/{id}`, `POST /subjects/{id}/chapters` |
| Topics | `GET/POST /topics`, `PATCH/DELETE /topics/{id}` |
| Study Sessions | `GET/POST /study-sessions` |
| Retention & Memory Map | `GET /retention`, `POST /retention/recalculate`, `GET /retention/topics/{topic_id}` |
| Revision Planner | `GET /revision/plan`, `POST /revision/sync`, `POST /revision/tasks/{id}/complete`, `POST /revision/tasks/{id}/reschedule` |
| AI Quizzes | `POST /quizzes/generate`, `POST /quizzes/{id}/submit`, `GET /quizzes/history` |
| AI Tutor | `GET /tutor/conversations`, `GET /tutor/conversations/{id}`, `POST /tutor/chat`, `DELETE /tutor/conversations/{id}` |
| PDF Intelligence | `GET /materials`, `POST /materials/upload`, `POST /materials/{id}/summarize`, `POST /materials/{id}/ask`, `POST /materials/{id}/explain`, `DELETE /materials/{id}` |
| Analytics & Weakness | `GET /analytics`, `GET /analytics/weakness` |
