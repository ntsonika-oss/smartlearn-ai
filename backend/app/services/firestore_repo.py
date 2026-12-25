from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from google.cloud.firestore_v1 import Client as FirestoreClient


def user_doc(db: FirestoreClient, uid: str):
    return db.collection("users").document(uid)


def user_subcollection(db: FirestoreClient, uid: str, name: str):
    return user_doc(db, uid).collection(name)


def doc_to_dict(snapshot) -> Dict[str, Any]:
    data = snapshot.to_dict() or {}
    data["id"] = snapshot.id
    return data


def list_docs(
    db: FirestoreClient,
    uid: str,
    collection_name: str,
    limit: Optional[int] = None,
) -> List[Dict[str, Any]]:
    query = user_subcollection(db, uid, collection_name)
    if limit is not None:
        query = query.limit(limit)
    return [doc_to_dict(doc) for doc in query.stream()]


def get_owned_doc(
    db: FirestoreClient,
    uid: str,
    collection_name: str,
    doc_id: str,
) -> Optional[Dict[str, Any]]:
    snap = user_subcollection(db, uid, collection_name).document(doc_id).get()
    if not snap.exists:
        return None
    return doc_to_dict(snap)


def ensure_user_profile(
    db: FirestoreClient,
    uid: str,
    email: str,
    full_name: str,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    ref = user_doc(db, uid)
    snap = ref.get()
    now = datetime.now(timezone.utc)
    if snap.exists:
        data = snap.to_dict() or {}
        updates: Dict[str, Any] = {}
        if extra:
            for k, v in extra.items():
                if v is not None and not data.get(k):
                    updates[k] = v
        if email and data.get("email") != email:
            updates["email"] = email
        if updates:
            updates["updated_at"] = now
            ref.set(updates, merge=True)
            data.update(updates)
        data["uid"] = uid
        return data

    profile = {
        "uid": uid,
        "email": email,
        "full_name": full_name or "Student",
        "institution": (extra or {}).get("institution"),
        "major": (extra or {}).get("major"),
        "semester": (extra or {}).get("semester"),
        "academic_year": (extra or {}).get("academic_year"),
        "learning_goal": None,
        "daily_study_goal_minutes": 60,
        "preferred_difficulty": "medium",
        "created_at": now,
        "updated_at": now,
    }
    ref.set(profile)
    return profile


def parse_dt(value: Any) -> Optional[datetime]:
    """Normalize Firestore Timestamp / ISO string / datetime to UTC-aware datetime."""
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)
    if isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except ValueError:
            return None
    return None


def parse_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None
