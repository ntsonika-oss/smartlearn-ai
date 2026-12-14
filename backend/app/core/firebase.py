import json
import logging
import os
from typing import Any, Dict, Optional

os.environ.setdefault("GRPC_DNS_RESOLVER", "native")

import firebase_admin
from firebase_admin import auth as firebase_auth
from firebase_admin import credentials, firestore, storage

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_firebase_app: Optional[firebase_admin.App] = None


def init_firebase() -> firebase_admin.App:
    """Initialize the Firebase Admin SDK idempotently."""
    global _firebase_app
    if _firebase_app is not None:
        return _firebase_app
    if firebase_admin._apps:
        _firebase_app = firebase_admin.get_app()
        return _firebase_app

    settings = get_settings()
    options: Dict[str, Any] = {}
    if settings.FIREBASE_PROJECT_ID:
        options["projectId"] = settings.FIREBASE_PROJECT_ID
    if settings.FIREBASE_STORAGE_BUCKET:
        options["storageBucket"] = settings.FIREBASE_STORAGE_BUCKET

    cred = None
    if settings.FIREBASE_SERVICE_ACCOUNT_JSON:
        info = json.loads(settings.FIREBASE_SERVICE_ACCOUNT_JSON.strip(), strict=False)
        if isinstance(info.get("private_key"), str) and "\\n" in info["private_key"]:
            info["private_key"] = info["private_key"].replace("\\n", "\n")
        if info.get("project_id") and "projectId" not in options:
            options["projectId"] = info["project_id"]
        cred = credentials.Certificate(info)
    else:
        sa_path = settings.resolve_service_account_path()
        if sa_path is not None:
            if sa_path.exists():
                cred = credentials.Certificate(str(sa_path))
            else:
                logger.warning(
                    "FIREBASE_SERVICE_ACCOUNT_PATH=%s does not exist; falling back to default credentials.",
                    sa_path,
                )

    if cred is not None:
        _firebase_app = firebase_admin.initialize_app(cred, options or None)
    elif os.getenv("FIRESTORE_EMULATOR_HOST") or os.getenv("FIREBASE_AUTH_EMULATOR_HOST"):
        if "projectId" not in options:
            options["projectId"] = "smartlearn-ai-dev"
        _firebase_app = firebase_admin.initialize_app(options=options)
    else:
        _firebase_app = firebase_admin.initialize_app(options=options or None)

    logger.info("Firebase Admin SDK initialized (projectId=%s)", options.get("projectId"))
    return _firebase_app


def get_firestore_client():
    """Return an initialized Firestore client."""
    app = init_firebase()
    return firestore.client(app=app)


def get_storage_bucket():
    """Return the configured Firebase Cloud Storage bucket."""
    settings = get_settings()
    app = init_firebase()
    bucket_name = settings.FIREBASE_STORAGE_BUCKET
    if not bucket_name:
        raise RuntimeError(
            "FIREBASE_STORAGE_BUCKET is not configured. Set it in backend/.env."
        )
    return storage.bucket(name=bucket_name, app=app)


def verify_firebase_id_token(id_token: str) -> Dict[str, Any]:
    """Verify a Firebase ID token and return decoded claims."""
    init_firebase()
    return firebase_auth.verify_id_token(
        id_token,
        check_revoked=False,
        clock_skew_seconds=10,
    )
