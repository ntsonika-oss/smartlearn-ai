"""
Verify live Firebase Authentication, Cloud Firestore, Cloud Storage,
and Frontend Web SDK configuration for SmartLearn AI.
"""

import json
from pathlib import Path
import re
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from firebase_admin import auth as firebase_auth  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.firebase import get_firestore_client, get_storage_bucket, init_firebase  # noqa: E402


def _is_placeholder(val: str | None) -> bool:
    if not val:
        return True
    lower = val.strip().lower()
    return lower.startswith("your-") or lower.startswith("your_") or lower == ""


def check_frontend_env(expected_project_id: str | None) -> list[str]:
    issues: list[str] = []
    env_js = REPO_ROOT / "frontend" / "js" / "config" / "env.js"
    if not env_js.exists():
        issues.append(
            f"Missing {env_js}. Copy frontend/js/config/env.example.js to frontend/js/config/env.js and fill in your Firebase Web App credentials."
        )
        return issues

    content = env_js.read_text(encoding="utf-8")
    required_keys = ["apiKey", "authDomain", "projectId", "storageBucket", "messagingSenderId", "appId"]
    parsed: dict[str, str] = {}
    for key in required_keys:
        match = re.search(rf'{key}\s*:\s*["\']([^"\']*)["\']', content)
        val = match.group(1).strip() if match else ""
        parsed[key] = val
        if _is_placeholder(val):
            issues.append(f"frontend/js/config/env.js has missing/placeholder value for '{key}'.")

    if expected_project_id and parsed.get("projectId") and parsed["projectId"] != expected_project_id:
        issues.append(
            f"Project mismatch: frontend projectId '{parsed['projectId']}' != backend FIREBASE_PROJECT_ID '{expected_project_id}'."
        )
    return issues


def main() -> int:
    get_settings.cache_clear()
    settings = get_settings()
    failures: list[str] = []

    env_file = BACKEND_DIR / ".env"
    if not env_file.exists():
        failures.append(f"Missing {env_file}. Copy backend/.env.example to backend/.env.")

    if _is_placeholder(settings.FIREBASE_PROJECT_ID):
        failures.append("FIREBASE_PROJECT_ID is missing or placeholder in backend/.env.")
    if _is_placeholder(settings.FIREBASE_STORAGE_BUCKET):
        failures.append("FIREBASE_STORAGE_BUCKET is missing or placeholder in backend/.env.")

    sa_path = settings.resolve_service_account_path()
    if not settings.FIREBASE_SERVICE_ACCOUNT_JSON:
        if not sa_path or not sa_path.exists():
            failures.append(
                f"Service account JSON not found (expected {sa_path or 'backend/firebase-service-account.json'})."
            )
        else:
            try:
                sa_data = json.loads(sa_path.read_text(encoding="utf-8"))
                if "private_key" not in sa_data or "client_email" not in sa_data:
                    failures.append(f"{sa_path} is not a valid Firebase service account key JSON.")
            except json.JSONDecodeError as exc:
                failures.append(f"{sa_path} contains invalid JSON: {exc}")

    failures.extend(check_frontend_env(settings.FIREBASE_PROJECT_ID))

    if failures:
        print("CONFIGURATION CHECK FAILED:")
        for item in failures:
            print(" -", item)
        return 1

    print("[1/4] Configuration files look valid. Testing live Firebase Admin connections...")
    try:
        init_firebase()
        firebase_auth.list_users(max_results=1)
        print("[2/4] Firebase Authentication Admin SDK: OK")
    except Exception as exc:
        print(f"[2/4] Firebase Authentication check FAILED: {exc}")
        return 1

    try:
        db = get_firestore_client()
        probe_ref = db.collection("_smartlearn_healthcheck").document("connection_probe")
        probe_ref.set({"status": "ok"})
        snap = probe_ref.get()
        if not snap.exists:
            raise RuntimeError("Firestore probe document was written but not readable.")
        probe_ref.delete()
        print("[3/4] Cloud Firestore read/write/delete probe: OK")
    except Exception as exc:
        print(f"[3/4] Cloud Firestore check FAILED: {exc}")
        return 1

    try:
        bucket = get_storage_bucket()
        if not bucket.exists():
            msg = (
                f"Bucket '{bucket.name}' does not exist yet (Firebase Storage requires upgrading "
                "the project to the Blaze billing plan)."
            )
            if settings.STORAGE_FALLBACK_LOCAL:
                print(f"[4/4] Firebase Cloud Storage: NOT PROVISIONED ({msg})")
                print("      -> STORAGE_FALLBACK_LOCAL=true is active (PDF uploads work locally + Firestore chunks).")
            else:
                print(f"[4/4] Firebase Cloud Storage check FAILED: {msg}")
                return 1
        else:
            blob = bucket.blob("_smartlearn_healthcheck/probe.txt")
            blob.upload_from_string(b"smartlearn-storage-ok", content_type="text/plain")
            blob.delete()
            print("[4/4] Firebase Cloud Storage upload/delete probe: OK")
    except Exception as exc:
        print(f"[4/4] Firebase Cloud Storage check FAILED: {exc}")
        return 1

    print("\nALL FIREBASE SERVICES CONNECTED AND VERIFIED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
