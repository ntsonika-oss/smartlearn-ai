# Deployment Guide

SmartLearn AI is configured for split cloud deployment (recommended) or Docker Compose.

## Recommended Production Platforms

- **Frontend**: **Vercel** or **Firebase Hosting** (static HTML/CSS/ES6+ JS)
- **Backend**: **Render** or **Railway** (Dockerized FastAPI + Uvicorn)
- **Database, Auth & File Storage**: **Firebase** (Cloud Firestore + Firebase Auth + Cloud Storage)

## 1. Deploying Backend to Render / Railway

1. Connect your GitHub repository and set the root directory to `backend/` (using `backend/Dockerfile`, which automatically binds to `${PORT:-8000}`).
2. Configure production environment variables in your host dashboard:
   - `APP_ENV=production`
   - `DEBUG=false`
   - `CORS_ORIGINS=https://your-frontend-domain.vercel.app`
   - `FIREBASE_PROJECT_ID=your-firebase-project-id`
   - `FIREBASE_STORAGE_BUCKET=your-firebase-project-id.firebasestorage.app`
   - `FIREBASE_SERVICE_ACCOUNT_JSON=<paste single-line JSON of service account>`
   - `GEMINI_API_KEY=<your-gemini-api-key>`
   - `GEMINI_MODEL=gemini-3.5-flash-lite`
   - `GEMINI_EMBEDDING_MODEL=gemini-embedding-001`
   - `REDIS_URL=<managed-redis-url>`
   - `RATE_LIMIT_AI_PER_MINUTE=20`
   - `RATE_LIMIT_FAIL_OPEN=false`
   - `STORAGE_FALLBACK_LOCAL=false` *(set `true` only if you have not enabled Firebase Storage Blaze bucket yet and accept ephemeral local disk for raw PDFs)*
   - `OCR_ENABLED=true`
3. Verify `/health` returns `{"status": "ok", "firebase_configured": true, "gemini_configured": true, "redis_connected": true}`.

## 2. Deploying Frontend to Vercel or Firebase Hosting

1. Since `frontend/js/config/env.js` is gitignored, generate it at build time in CI/CD (or set `window.__SMARTLEARN_CONFIG__` / `<meta name="smartlearn-api-base-url">`):
   - Set environment variables in your frontend host: `API_BASE_URL` (e.g. `https://smartlearn-api.onrender.com/api/v1`), `FIREBASE_WEB_API_KEY`, `FIREBASE_WEB_AUTH_DOMAIN`, `FIREBASE_WEB_PROJECT_ID`, `FIREBASE_WEB_STORAGE_BUCKET`, `FIREBASE_WEB_MESSAGING_SENDER_ID`, `FIREBASE_WEB_APP_ID`.
   - Build command (from repo root): `node scripts/generate-frontend-env.mjs --strict` with output directory `frontend`.
   - **If deploying via Firebase Hosting CLI from your local machine**: back up your local `frontend/js/config/env.js`, run `node scripts/generate-frontend-env.mjs --strict` with the production `API_BASE_URL` (so `127.0.0.1` / `localhost` is never uploaded), run `firebase deploy --only hosting,firestore:rules,firestore:indexes`, then restore your local `env.js` for local dev.
2. Add your production frontend domain(s) to **Firebase Console > Authentication > Settings > Authorized domains** (`*.web.app` and `*.firebaseapp.com` are authorized automatically for Firebase Hosting).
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
