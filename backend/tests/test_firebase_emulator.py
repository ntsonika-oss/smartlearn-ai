import os
import pytest

from app.core.firebase import get_firestore_client


@pytest.mark.skipif(
    not os.getenv("FIRESTORE_EMULATOR_HOST"),
    reason="Set FIRESTORE_EMULATOR_HOST (e.g. 127.0.0.1:8080) to run Firebase Emulator integration tests.",
)
def test_firestore_emulator_roundtrip():
    db = get_firestore_client()
    ref = db.collection("users").document("emulator_test_user").collection("subjects").document("sub_1")
    ref.set({"name": "Emulator Test Subject", "color": "#1e3a8a"})
    snap = ref.get()
    assert snap.exists
    assert snap.to_dict()["name"] == "Emulator Test Subject"
    ref.delete()
