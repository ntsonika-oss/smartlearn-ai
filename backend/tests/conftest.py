import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("APP_ENV", "test")

from app.core.security import AuthenticatedUser, get_current_user, get_db  # noqa: E402
from app.main import app  # noqa: E402
from tests.fake_firestore import FakeFirestoreClient  # noqa: E402


@pytest.fixture()
def fake_db():
    return FakeFirestoreClient()


@pytest.fixture()
def active_user_holder():
    return {
        "user": AuthenticatedUser(
            uid="student_a",
            email="student_a@example.com",
            name="Student A",
            email_verified=True,
        )
    }


@pytest.fixture()
def client(fake_db, active_user_holder):
    def _override_db():
        return fake_db

    def _override_user():
        return active_user_holder["user"]

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = _override_user
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
