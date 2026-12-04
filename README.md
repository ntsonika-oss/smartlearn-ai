# AI-Powered Knowledge Retention and Personalized Learning Predictor (SmartLearn AI)

**SmartLearn AI** is a full-stack Generative AI educational platform designed to help engineering students understand forgetting patterns, predict knowledge retention risks, schedule personalized spaced repetition, take AI-generated assessments, and study interactively from uploaded PDF documents.

## Official Project Objectives

1. **Understand Knowledge Retention Concepts** — Transparent Ebbinghaus-inspired decay & stability model distinguishing estimated retention risk from scientifically measured biological memory.
2. **Analyse Learner Study Behaviour** — Tracks subjects, chapters, topics, difficulty, study sessions, focus ratings, and revision history.
3. **Apply AI for Personalized Revision** — Prioritized daily & weekly spaced-repetition planner that adapts when quizzes or revisions are completed.
4. **Develop Intelligent Learning Assessments** — Gemini-powered topic-wise and PDF-grounded MCQ generator with secure backend evaluation and weakness detection.
5. **Evaluate Learning System Performance** — Chart.js analytics for subject scores, accuracy improvement trends, study activity, and weakness diagnostics.

## Technology Stack

- **Frontend**: HTML5, CSS3, Vanilla JavaScript (ES6+ Modules), Chart.js, Lucide Icons, Fetch API, Firebase Web Authentication SDK
- **Backend**: Python, FastAPI, Pydantic v2, Firebase Admin SDK, PyMuPDF (`pymupdf`), RapidOCR (`rapidocr-onnxruntime`), Google Gen AI SDK (`google-genai`), Redis (`redis`)
- **Cloud & Storage**: Firebase Authentication, Cloud Firestore, Firebase Cloud Storage
- **Testing & DevOps**: Pytest, FakeRedis, Docker, Docker Compose (Backend + Frontend + Redis)

## Project Structure

```text
smartlearn-ai/
├── backend/
│   ├── app/
│   │   ├── api/routes/         # FastAPI v1 route modules
│   │   ├── core/               # Config, Firebase Admin init, Auth security
│   │   ├── middleware/         # Rate limiting & request size guards
│   │   ├── schemas/            # Pydantic request/response contracts
│   │   ├── services/           # Retention, Revision, Gemini, Quiz, PDF, Weakness, Analytics
│   │   └── main.py
│   ├── tests/                  # Pytest unit, isolation, and emulator tests
│   ├── Dockerfile
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── css/                    # Design tokens, global styles, layout, components
│   ├── js/
│   │   ├── charts/             # Chart.js helpers
│   │   ├── components/         # Sidebar/topbar shell, modals, badges, toasts
│   │   ├── config/             # env.example.js & Firebase config loader
│   │   ├── pages/              # Page controllers (dashboard, learning, memory-map, etc.)
│   │   ├── services/           # API Fetch client & Firebase Auth service
│   │   └── utils/              # Validation & formatting utilities
│   ├── pages/                  # Application HTML pages
│   ├── index.html
│   └── Dockerfile
├── firebase/
│   ├── firestore.rules
│   ├── firestore.indexes.json
│   └── storage.rules
├── docs/
│   ├── api-setup.md
│   ├── architecture.md
│   ├── deployment-guide.md
│   └── firebase-setup.md
├── docker-compose.yml
├── .gitignore
└── README.md
```

## Quick Start

### 1. Configure Firebase & Gemini

- Follow [docs/firebase-setup.md](docs/firebase-setup.md) to set up Firebase Authentication, Cloud Firestore, and Cloud Storage.
- Follow [docs/api-setup.md](docs/api-setup.md) to configure your server-side `GEMINI_API_KEY`.

### 2. Run Backend (FastAPI)

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your Firebase service account path, bucket, and GEMINI_API_KEY
uvicorn app.main:app --reload --port 8000
```

API docs will be available at `http://localhost:8000/docs`.

### 3. Run Frontend (Static HTML/CSS/ES6+)

```bash
cp frontend/js/config/env.example.js frontend/js/config/env.js
# Edit frontend/js/config/env.js with your Firebase Web App credentials
cd frontend
python -m http.server 5500
```

Open `http://localhost:5500` in your browser.

### 4. Run Automated Tests

```bash
cd backend
pytest -v
```

## Deployment & GitHub Readiness

See [docs/deployment-guide.md](docs/deployment-guide.md) for Vercel / Firebase Hosting (frontend) and Render / Railway (backend) instructions, as well as Docker Compose usage.

## Screenshots

*(Add screenshots of Dashboard, Knowledge Memory Map, Revision Planner, AI Quiz Generator, PDF Intelligence, and Analytics after running with your Firebase project.)*
