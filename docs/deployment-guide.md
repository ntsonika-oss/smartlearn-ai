# Deployment Guide

SmartLearn AI is configured for split cloud deployment (recommended) or Docker Compose.

## Recommended Production Platforms

- **Frontend**: **Vercel** or **Firebase Hosting** (static HTML/CSS/ES6+ JS)
- **Backend**: **Render** or **Railway** (Dockerized FastAPI + Uvicorn)
- **Database, Auth & File Storage**: **Firebase** (Cloud Firestore + Firebase Auth + Cloud Storage)

## 1. Deploying Backend to Render / Railway

1. Connect your GitHub repository and set the root directory to `backend/` (using `backend/Dockerfile`).
2. Configure production environment variables in your host dashboard:
   - `APP_ENV=production`
   - `DEBUG=false`
   - `CORS_ORIGINS=https://your-frontend-domain.vercel.app`
   - `FIREBASE_PROJECT_ID=your-firebase-project-id`
   - `FIREBASE_STORAGE_BUCKET=your-firebase-project-id.firebasestorage.app`
   - `FIREBASE_SERVICE_ACCOUNT_JSON=<paste single-line JSON of service account>`
   - `GEMINI_API_KEY=<your-gemini-api-key>`
   - `GEMINI_MODEL=gemini-3.5-flash-lite`
   - `REDIS_URL=<managed-redis-url>`
   - `RATE_LIMIT_AI_PER_MINUTE=20`
   - `RATE_LIMIT_FAIL_OPEN=false`
   - `OCR_ENABLED=true`
3. Verify `/health` returns `{"status": "ok", "gemini_configured": true}`.

## 2. Deploying Frontend to Vercel or Firebase Hosting

1. Update `frontend/js/config/env.js` (or inject `window.__SMARTLEARN_CONFIG__` during CI/CD) so `API_BASE_URL` points to your deployed FastAPI URL (e.g. `https://smartlearn-api.onrender.com/api/v1`).
2. Add your production frontend domain to **Firebase Console > Authentication > Settings > Authorized domains**.
3. Deploy the `frontend/` directory as static files.

## 3. Running Locally with Docker Compose

1. Create `backend/.env` and `frontend/js/config/env.js` from their `.example` templates.
2. Place `firebase-service-account.json` inside `backend/` (or pass `FIREBASE_SERVICE_ACCOUNT_JSON` in `backend/.env`).
3. Run:
   ```bash
   docker compose up --build
   ```
   - Frontend: `http://localhost:5500`
   - Backend API: `http://localhost:8000/docs`
