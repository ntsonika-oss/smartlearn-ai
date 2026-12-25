from functools import lru_cache
import os
from pathlib import Path
from typing import List, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=(str(BACKEND_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "SmartLearn AI"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    CORS_ORIGINS: str = (
        "https://smartlearn-ai-77581.web.app,"
        "https://smartlearn-ai-77581.firebaseapp.com,"
        "http://localhost:5500,http://127.0.0.1:5500,"
        "http://localhost:8080,http://127.0.0.1:8080,"
        "http://localhost:3000"
    )

    # Firebase configuration
    FIREBASE_SERVICE_ACCOUNT_PATH: Optional[str] = None
    FIREBASE_SERVICE_ACCOUNT_JSON: Optional[str] = None
    FIREBASE_SERVICE_ACCOUNT: Optional[str] = None
    FIREBASE_PROJECT_ID: Optional[str] = None
    FIREBASE_STORAGE_BUCKET: Optional[str] = None

    # Google Gemini API (server-side only)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"
    GEMINI_MAX_RETRIES: int = 3
    GEMINI_RETRY_BASE_DELAY: float = 1.0

    # Redis Rate Limiter
    REDIS_URL: str = "redis://127.0.0.1:6379/0"
    RATE_LIMIT_AI_PER_MINUTE: int = 20
    RATE_LIMIT_FAIL_OPEN: bool = True

    # PDF, Storage & OCR Settings
    MAX_UPLOAD_SIZE_MB: int = 15
    MAX_REQUEST_BODY_MB: int = 20
    STORAGE_FALLBACK_LOCAL: bool = True
    LOCAL_STORAGE_DIR: str = "./uploads"
    OCR_ENABLED: bool = True
    OCR_DPI: int = 200

    RETENTION_MODEL_BACKEND: str = "explainable_v1"
    ACADEMIC_YEAR: Optional[str] = None

    @property
    def current_academic_year(self) -> str:
        if self.ACADEMIC_YEAR and self.ACADEMIC_YEAR.strip():
            return self.ACADEMIC_YEAR.strip()
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc)
        start_year = now.year if now.month >= 6 else now.year - 1
        return f"{start_year}-{str(start_year + 1)[-2:]}"

    @property
    def cors_origin_list(self) -> List[str]:
        return [
            origin.strip().rstrip("/")
            for origin in self.CORS_ORIGINS.split(",")
            if origin.strip()
        ]

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def max_request_bytes(self) -> int:
        return self.MAX_REQUEST_BODY_MB * 1024 * 1024

    @property
    def is_gemini_configured(self) -> bool:
        return bool(self.GEMINI_API_KEY and not self.GEMINI_API_KEY.startswith("your-"))

    def resolve_service_account_path(self) -> Optional[Path]:
        if not self.FIREBASE_SERVICE_ACCOUNT_PATH:
            return None
        candidate = Path(self.FIREBASE_SERVICE_ACCOUNT_PATH)
        if candidate.exists():
            return candidate
        backend_relative = BACKEND_DIR / self.FIREBASE_SERVICE_ACCOUNT_PATH
        if backend_relative.exists():
            return backend_relative
        return candidate

    @property
    def local_storage_path(self) -> Path:
        raw = Path(self.LOCAL_STORAGE_DIR)
        resolved = raw if raw.is_absolute() else (BACKEND_DIR / raw)
        resolved.mkdir(parents=True, exist_ok=True)
        return resolved.resolve()

    @property
    def service_account_json_str(self) -> Optional[str]:
        return self.FIREBASE_SERVICE_ACCOUNT_JSON or self.FIREBASE_SERVICE_ACCOUNT

    @property
    def is_firebase_configured(self) -> bool:
        if self.service_account_json_str:
            return True
        sa_path = self.resolve_service_account_path()
        if sa_path and sa_path.exists():
            return True
        if os.getenv("FIRESTORE_EMULATOR_HOST") or os.getenv("FIREBASE_AUTH_EMULATOR_HOST"):
            return True
        return False


@lru_cache
def get_settings() -> Settings:
    return Settings()
