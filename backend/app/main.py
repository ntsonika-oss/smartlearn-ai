import logging

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import (
    academic,
    analytics,
    auth,
    dashboard,
    materials,
    quizzes,
    retention,
    revision,
    study_sessions,
    subjects,
    syllabus_planner,
    topics,
    tutor,
)
from app.core.config import get_settings
from app.middleware.rate_limit import RequestSizeLimitMiddleware, check_redis_health
from app.services.gemini.client import (
    AIServiceError,
    AIServiceTransientError,
    AIServiceUnavailableError,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("smartlearn")

settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="SmartLearn AI - Knowledge Retention & Personalized Learning Platform API",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(RequestSizeLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(AIServiceUnavailableError)
async def ai_unavailable_handler(_request: Request, exc: AIServiceUnavailableError):
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": str(exc)},
    )


@app.exception_handler(AIServiceTransientError)
async def ai_transient_handler(_request: Request, exc: AIServiceTransientError):
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        headers={"Retry-After": "10"},
        content={"detail": str(exc)},
    )


@app.exception_handler(AIServiceError)
async def ai_error_handler(_request: Request, exc: AIServiceError):
    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content={"detail": str(exc)},
    )


@app.exception_handler(LookupError)
async def lookup_error_handler(_request: Request, exc: LookupError):
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc)},
    )


@app.exception_handler(ValueError)
async def value_error_handler(_request: Request, exc: ValueError):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": str(exc)},
    )


@app.get("/health", tags=["Health"])
def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "firebase_configured": settings.is_firebase_configured,
        "firebase_project_id": settings.FIREBASE_PROJECT_ID,
        "gemini_configured": settings.is_gemini_configured,
        "gemini_model": settings.GEMINI_MODEL,
        "redis_connected": check_redis_health(),
        "ocr_enabled": settings.OCR_ENABLED,
    }


prefix = settings.API_V1_PREFIX
app.include_router(auth.router, prefix=prefix)
app.include_router(dashboard.router, prefix=prefix)
app.include_router(subjects.router, prefix=prefix)
app.include_router(topics.router, prefix=prefix)
app.include_router(study_sessions.router, prefix=prefix)
app.include_router(retention.router, prefix=prefix)
app.include_router(revision.router, prefix=prefix)
app.include_router(quizzes.router, prefix=prefix)
app.include_router(tutor.router, prefix=prefix)
app.include_router(materials.router, prefix=prefix)
app.include_router(analytics.router, prefix=prefix)
app.include_router(academic.router, prefix=prefix)
app.include_router(syllabus_planner.router, prefix=prefix)
